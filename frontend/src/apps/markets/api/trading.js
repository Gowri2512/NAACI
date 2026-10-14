import api from './auth';
import { getStockDetail } from './stocks';
import { isMarketOpen, getAgeSeconds } from '../../../shared/utils/marketStatus';

// false = PRACTICE MODE: the account is saved in this browser and trades are
//         worked out here, using the same rules the backend will use.
// true  = REAL MODE: the backend's /user/portfolio and /user/trades do the work.
// Switch to true only when your teammate says both endpoints are live.
export const USE_BACKEND = false;

export const START_CASH = 100000;

// In practice mode, copy the backend rule: refuse a trade when the market is
// open but the price is more than 2 minutes old (a broken feed).
// Set LOCAL_REFUSE_STALE to false to skip that check.
const LOCAL_REFUSE_STALE = false;
const MAX_PRICE_AGE_SECONDS = 120;

const STORAGE_KEY = 'naaci_paper_account';

// An error with a status code and a message that is safe to show to the user
export class TradeError extends Error {
  constructor(status, message) {
    super(message);
    this.name = 'TradeError';
    this.status = status;
  }
}

// Turns any error (from axios or from our own code) into a TradeError
const toTradeError = (err) => {
  if (err instanceof TradeError) return err;

  const status = err.response?.status;
  const detail = err.response?.data?.detail;
  const text = typeof detail === 'string' ? detail : '';

  if (status === 400) return new TradeError(400, text || 'The order was refused.');
  if (status === 404) return new TradeError(404, 'Unknown stock symbol.');
  if (status === 422) return new TradeError(422, 'The order was not valid.');
  if (status === 503) {
    return new TradeError(503, text || 'The price is not loaded yet. Try again in a minute.');
  }
  if (status === 504) return new TradeError(504, 'The service timed out. Please try again.');
  return new TradeError(status || 0, 'Could not reach the server. Check your connection and try again.');
};

const round = (number, decimals) => {
  const factor = 10 ** decimals;
  return Math.round(number * factor) / factor;
};

// ---------- Practice mode: the account saved in this browser ----------
const loadAccount = () => {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      const parsed = JSON.parse(stored);
      if (
        typeof parsed.cash === 'number' &&
        Array.isArray(parsed.holdings) &&
        Array.isArray(parsed.trades)
      ) {
        return parsed;
      }
    }
  } catch {
    // damaged data: start fresh
  }
  return { cash: START_CASH, holdings: [], trades: [] };
};

const saveAccount = (account) =>
  localStorage.setItem(STORAGE_KEY, JSON.stringify(account));

// Practice mode only: back to $100,000 and nothing owned
export const resetPracticeAccount = () => localStorage.removeItem(STORAGE_KEY);

// ---------- What the screens use ----------

// -> { cash, holdings: [{ symbol, quantity, avgBuyPrice }] }
export const getAccount = async () => {
  if (!USE_BACKEND) {
    const { cash, holdings } = loadAccount();
    return { cash, holdings };
  }

  try {
    const { data } = await api.get('/user/portfolio');
    return {
      cash: Number(data.cash_balance),
      holdings: (data.holdings || []).map((h) => ({
        symbol: h.symbol,
        quantity: Number(h.quantity),
        avgBuyPrice: Number(h.avg_buy_price),
      })),
    };
  } catch (err) {
    throw toTradeError(err);
  }
};

// -> [{ id, timestamp, symbol, side, quantity, price, total }], newest first
export const getTrades = async () => {
  if (!USE_BACKEND) return [...loadAccount().trades].reverse();

  try {
    const { data } = await api.get('/user/trades');
    const list = Array.isArray(data) ? data : data.trades || [];
    return list
      .map((t, index) => ({
        id: t.id ?? `${t.timestamp}-${index}`,
        timestamp: t.timestamp,
        symbol: t.symbol,
        side: String(t.side).toLowerCase(),
        quantity: Number(t.quantity),
        price: Number(t.price),
        total: t.total != null ? Number(t.total) : Number(t.quantity) * Number(t.price),
      }))
      .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
  } catch (err) {
    throw toTradeError(err);
  }
};

// Places one order. side is 'buy' or 'sell'. You NEVER send a price:
// the order fills at the latest price on the server.
// -> { symbol, side, quantity, price, total, cash, marketOpen }
export const placeTrade = async (symbol, side, quantity) => {
  const qty = Number(quantity);
  if (!Number.isInteger(qty) || qty < 1) {
    throw new TradeError(400, 'Quantity must be a whole number of shares (1 or more).');
  }
  if (side !== 'buy' && side !== 'sell') {
    throw new TradeError(400, 'Choose buy or sell.');
  }

  // ----- Real mode: the backend does everything -----
  if (USE_BACKEND) {
    try {
      const { data } = await api.post('/user/trades', { symbol, side, quantity: qty });
      const price = Number(data.executed_price);
      return {
        symbol,
        side,
        quantity: qty,
        price,
        total: Number(data.total ?? qty * price),
        cash: data.cash_balance != null ? Number(data.cash_balance) : null,
        marketOpen: data.market_open !== false,
      };
    } catch (err) {
      throw toTradeError(err);
    }
  }

  // ----- Practice mode: same rules, worked out here -----
  let detail;
  try {
    detail = await getStockDetail(symbol);
  } catch (err) {
    throw toTradeError(err);
  }

  const price = Number(detail.current_price);
  if (!(price > 0)) {
    throw new TradeError(503, 'The price is not loaded yet. Try again in a minute.');
  }

  const marketOpen = isMarketOpen();
  const age = getAgeSeconds(detail);
  if (LOCAL_REFUSE_STALE && marketOpen && age != null && age > MAX_PRICE_AGE_SECONDS) {
    throw new TradeError(503, 'The price feed looks delayed, so trading is paused. Try again shortly.');
  }

  const account = loadAccount();
  const total = round(qty * price, 2);
  const existing = account.holdings.find((h) => h.symbol === symbol);
  const owned = existing ? existing.quantity : 0;
  let cash = account.cash;
  let holdings = account.holdings;

  if (side === 'buy') {
    if (total > cash) {
      throw new TradeError(
        400,
        `Not enough cash. This order costs $${total.toFixed(2)} but you have $${cash.toFixed(2)}.`
      );
    }
    cash = round(cash - total, 2);

    if (existing) {
      // Buying more of a stock you own: the average buy price is blended
      const newQty = existing.quantity + qty;
      const blended = (existing.quantity * existing.avgBuyPrice + qty * price) / newQty;
      holdings = holdings.map((h) =>
        h.symbol === symbol ? { ...h, quantity: newQty, avgBuyPrice: round(blended, 4) } : h
      );
    } else {
      holdings = [...holdings, { symbol, quantity: qty, avgBuyPrice: round(price, 4) }];
    }
  } else {
    if (qty > owned) {
      throw new TradeError(
        400,
        `You only own ${owned} share${owned === 1 ? '' : 's'} of ${symbol}.`
      );
    }
    cash = round(cash + total, 2);

    holdings =
      qty === owned
        ? holdings.filter((h) => h.symbol !== symbol)
        : holdings.map((h) => (h.symbol === symbol ? { ...h, quantity: owned - qty } : h));
  }

  const trade = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    timestamp: new Date().toISOString(),
    symbol,
    side,
    quantity: qty,
    price,
    total,
  };

  saveAccount({ cash, holdings, trades: [...account.trades, trade].slice(-200) });

  return { symbol, side, quantity: qty, price, total, cash, marketOpen };
};