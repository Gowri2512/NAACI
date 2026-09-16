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

export const getAllStocksWithDetails = async () => {
  const symbols = await getStockSymbols();
  const results = await Promise.allSettled(
    symbols.map((symbol) => getStockDetail(symbol))
  );
  return results
    .filter((r) => r.status === 'fulfilled' && r.value && r.value.symbol)
    .map((r) => r.value);
};
