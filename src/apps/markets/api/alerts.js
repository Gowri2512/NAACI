const STORAGE_KEY = 'naaci_alerts';

export const getAlerts = () => {
  const stored = localStorage.getItem(STORAGE_KEY);
  return stored ? JSON.parse(stored) : [];
};

export const addAlert = (symbol, targetPrice, condition) => {
  const current = getAlerts();
  const newAlert = {
    id: Date.now(),
    symbol,
    targetPrice: parseFloat(targetPrice),
    condition, // 'above' or 'below'
  };
  const updated = [...current, newAlert];
  localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  return updated;
};

export const removeAlert = (id) => {
  const updated = getAlerts().filter((a) => a.id !== id);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  return updated;
};