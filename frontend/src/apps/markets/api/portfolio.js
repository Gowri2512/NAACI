import { mockPortfolio } from './mockData';

const STORAGE_KEY = 'naaci_portfolio';

const round = (number, decimals) => {
  const factor = 10 ** decimals;
  return Math.round(number * factor) / factor;
};

// The saved holdings. The very first time, we start from the sample holdings.
export const getHoldings = () => {
  const stored = localStorage.getItem(STORAGE_KEY);
  if (stored) {
    try {
      return JSON.parse(stored);
    } catch {
      // damaged data: fall through to the sample holdings
    }
  }
  return mockPortfolio.map((holding) => ({ ...holding }));
};

const saveHoldings = (holdings) => {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(holdings));
  return holdings;
};

// Adds a holding. If you already own this stock, the two are merged
// and the buy price becomes the average, weighted by quantity.
export const addHolding = (symbol, quantity, avgBuyPrice) => {
  const qty = parseFloat(quantity);
  const price = parseFloat(avgBuyPrice);
  const current = getHoldings();
  const existing = current.find((h) => h.symbol === symbol);

  if (existing) {
    const totalQty = existing.quantity + qty;
    const blendedPrice =
      (existing.quantity * existing.avgBuyPrice + qty * price) / totalQty;

    return saveHoldings(
      current.map((h) =>
        h.symbol === symbol
          ? { ...h, quantity: round(totalQty, 4), avgBuyPrice: round(blendedPrice, 2) }
          : h
      )
    );
  }

  return saveHoldings([...current, { symbol, quantity: qty, avgBuyPrice: price }]);
};

export const removeHolding = (symbol) =>
  saveHoldings(getHoldings().filter((h) => h.symbol !== symbol));