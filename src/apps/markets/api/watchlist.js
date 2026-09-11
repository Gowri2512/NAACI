const STORAGE_KEY = 'naaci_watchlist';

export const getWatchlist = () => {
  const stored = localStorage.getItem(STORAGE_KEY);
  return stored ? JSON.parse(stored) : [];
};

export const addToWatchlist = (symbol) => {
  const current = getWatchlist();
  if (!current.includes(symbol)) {
    const updated = [...current, symbol];
    localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
    return updated;
  }
  return current;
};

export const removeFromWatchlist = (symbol) => {
  const updated = getWatchlist().filter((s) => s !== symbol);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  return updated;
};

export const mockPortfolio = [
  { symbol: 'AAPL', quantity: 10, avgBuyPrice: 210.00 },
  { symbol: 'TSLA', quantity: 5, avgBuyPrice: 260.00 },
  { symbol: 'NVDA', quantity: 20, avgBuyPrice: 95.00 },
];