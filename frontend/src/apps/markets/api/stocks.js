import api from './auth';

// The US stocks this app is built for (prices in dollars).
// If the backend adds other symbols (for example Indian stocks, priced in rupees),
// they are ignored here until the screens support them.
export const US_SYMBOLS = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'META', 'NVDA', 'NFLX', 'AMD', 'INTC'];

// Used only when the backend's symbol list can't be loaded
const FALLBACK_SYMBOLS = US_SYMBOLS;

export const getStockSymbols = async () => {
  const response = await api.get('/data/stocks');
  const list = response.data.stocks;
  if (!Array.isArray(list)) return US_SYMBOLS;
  return list.filter((symbol) => US_SYMBOLS.includes(symbol));
};

export const getStockDetail = async (symbol) => {
  const response = await api.get(`/data/stocks/${symbol}`);
  return response.data;
};

export const getStockHistory = async (symbol) => {
  const response = await api.get(`/data/stocks/${symbol}/history`);
  return response.data;
};

// Loads every stock. If one symbol fails, it is NOT dropped:
// it comes back as { symbol, unavailable: true, reason } so the dashboard
// can show a placeholder card. reason is 'loading' when the backend says
// "price not loaded yet" (503), otherwise 'error'.
export const getAllStocksWithDetails = async () => {
  let symbols;
  try {
    symbols = await getStockSymbols();
    if (!Array.isArray(symbols) || symbols.length === 0) symbols = FALLBACK_SYMBOLS;
  } catch (err) {
    // An expired login is a different problem: let the page show its normal error
    if (err.response && err.response.status === 401) throw err;
    symbols = FALLBACK_SYMBOLS;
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