const STORAGE_KEY = 'naaci_alerts';

// Other parts of the app listen for this event to know the alerts changed
export const ALERTS_CHANGED_EVENT = 'naaci-alerts-changed';

export const getAlerts = () => {
  const stored = localStorage.getItem(STORAGE_KEY);
  return stored ? JSON.parse(stored) : [];
};

// Saves the list, tells the rest of the app, and returns the list
const saveAlerts = (alerts) => {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(alerts));
  window.dispatchEvent(new Event(ALERTS_CHANGED_EVENT));
  return alerts;
};

export const addAlert = (symbol, targetPrice, condition) => {
  const newAlert = {
    id: Date.now(),
    symbol,
    targetPrice: parseFloat(targetPrice),
    condition, // 'above' or 'below'
    triggered: false,
  };
  return saveAlerts([...getAlerts(), newAlert]);
};

export const removeAlert = (id) =>
  saveAlerts(getAlerts().filter((a) => a.id !== id));

// Called when a live price crosses the target
export const markAlertTriggered = (id, price) =>
  saveAlerts(
    getAlerts().map((a) =>
      a.id === id
        ? { ...a, triggered: true, triggeredAt: new Date().toISOString(), triggeredPrice: price }
        : a
    )
  );

// Turns a triggered alert back on
export const resetAlert = (id) =>
  saveAlerts(
    getAlerts().map((a) =>
      a.id === id ? { ...a, triggered: false, triggeredAt: null, triggeredPrice: null } : a
    )
  );