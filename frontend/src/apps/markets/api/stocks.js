import api from './auth';

// The US stocks (prices in dollars).
export const US_SYMBOLS = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'META', 'NVDA', 'NFLX', 'AMD', 'INTC'];

// Used only when the backend's US symbol list can't be loaded
const FALLBACK_SYMBOLS = US_SYMBOLS;

// The US list: GET /data/stocks (only US symbols are kept)
export const getStockSymbols = async () => {
  const response = await api.get('/data/stocks');
  const list = response.data.stocks;
  if (!Array.isArray(list)) return US_SYMBOLS;
  return list.filter((symbol) => US_SYMBOLS.includes(symbol));
};

// The Indian (NSE) list: GET /data/stocks?market=NSE
// Returns [] if the backend doesn't offer Indian stocks (yet), which keeps the
// Indian tab hidden. If an older backend ignores ?market=NSE and sends back the
// US list, the US symbols are removed here, so nothing wrong can appear.
export const getNseSymbols = async () => {
  try {
    const response = await api.get('/data/stocks', { params: { market: 'NSE' } });
    const list = response.data?.stocks;
    if (!Array.isArray(list)) return [];
    return list.filter((symbol) => !US_SYMBOLS.includes(symbol));
  } catch {
    return [];
  }
};

export const getStockDetail = async (symbol) => {
  const response = await api.get(`/data/stocks/${symbol}`);
  return response.data;
};

export const getStockHistory = async (symbol) => {
  const response = await api.get(`/data/stocks/${symbol}/history`);
  return response.data;
};

// Loads every stock of one market ('US' or 'NSE'). If one symbol fails, it is
// NOT dropped: it comes back as { symbol, unavailable: true, reason } so the
// dashboard can show a placeholder card. reason is 'loading' when the backend
// says "price not loaded yet" (503), otherwise 'error'.
export const getAllStocksWithDetails = async (market = 'US') => {
  let symbols;

  if (market === 'NSE') {
    symbols = await getNseSymbols();
    if (symbols.length === 0) return [];
  } else {
    try {
      symbols = await getStockSymbols();
      if (!Array.isArray(symbols) || symbols.length === 0) symbols = FALLBACK_SYMBOLS;
    } catch (err) {
      // An expired login is a different problem: let the page show its normal error
      if (err.response && err.response.status === 401) throw err;
      symbols = FALLBACK_SYMBOLS;
    }
  }

  const results = await Promise.allSettled(
    symbols.map((symbol) => getStockDetail(symbol))
  );

  return results.map((result, index) => {
    if (result.status === 'fulfilled' && result.value && result.value.symbol) {
      return result.value;
    }
    const status = result.reason?.response?.status;
    return {
      symbol: symbols[index],
      unavailable: true,
      reason: status === 503 ? 'loading' : 'error',
    };
  });
};