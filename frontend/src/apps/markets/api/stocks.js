import api from './auth';

export const getStockSymbols = async () => {
  const response = await api.get('/data/stocks');
  return response.data.stocks;
};

export const getStockDetail = async (symbol) => {
  const response = await api.get(`/data/stocks/${symbol}`);
  return response.data;
};

export const getStockHistory = async (symbol) => {
  const response = await api.get(`/data/stocks/${symbol}/history`);
  return response.data;
};

// Loads every stock. If one symbol fails, it is NOT dropped any more:
// it comes back as { symbol, unavailable: true } so the dashboard can
// show a placeholder card for it.
export const getAllStocksWithDetails = async () => {
  const symbols = await getStockSymbols();
  const results = await Promise.allSettled(
    symbols.map((symbol) => getStockDetail(symbol))
  );
  return results.map((result, index) => {
    if (result.status === 'fulfilled' && result.value && result.value.symbol) {
      return result.value;
    }
    return { symbol: symbols[index], unavailable: true };
  });
};