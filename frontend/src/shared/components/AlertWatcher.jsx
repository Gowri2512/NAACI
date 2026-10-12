import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { getStockDetail } from '../../apps/markets/api/stocks';
import { getAlerts, markAlertTriggered } from '../../apps/markets/api/alerts';
import './AlertWatcher.css';

const CHECK_MS = 30000; // check live prices every 30 seconds
const TOAST_MS = 15000; // a notification disappears after 15 seconds

// Runs on EVERY page. Has no screen of its own, except the pop-up notifications.
function AlertWatcher() {
  const [toasts, setToasts] = useState([]);

  const dismiss = (id) => setToasts((prev) => prev.filter((t) => t.id !== id));

  useEffect(() => {
    let cancelled = false;

    const check = async () => {
      if (!localStorage.getItem('token')) return; // not logged in
      const active = getAlerts().filter((a) => !a.triggered);
      if (active.length === 0) return;

      const symbols = [...new Set(active.map((a) => a.symbol))];
      const results = await Promise.allSettled(symbols.map((s) => getStockDetail(s)));
      if (cancelled) return;

      const prices = {};
      results.forEach((result, index) => {
        if (
          result.status === 'fulfilled' &&
          result.value &&
          result.value.current_price != null
        ) {
          prices[symbols[index]] = result.value.current_price;
        }
      });

      const fired = [];
      active.forEach((a) => {
        const price = prices[a.symbol];
        if (price == null) return; // no price this time, so no decision

        const hit = a.condition === 'above' ? price >= a.targetPrice : price <= a.targetPrice;
        if (!hit) return;

        // Make sure the alert still exists (you may have removed it meanwhile)
        const stillThere = getAlerts().find((x) => x.id === a.id && !x.triggered);
        if (!stillThere) return;

        markAlertTriggered(a.id, price);
        fired.push({
          id: `${a.id}-${Date.now()}`,
          symbol: a.symbol,
          condition: a.condition,
          target: a.targetPrice,
          price,
        });
      });

      if (fired.length > 0) {
        setToasts((prev) => [...prev, ...fired]);
        fired.forEach((t) => {
          setTimeout(() => setToasts((prev) => prev.filter((x) => x.id !== t.id)), TOAST_MS);
        });
      }
    };

    check();
    const interval = setInterval(check, CHECK_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  if (toasts.length === 0) return null;

  return (
    <div className="alert-toast-stack">
      {toasts.map((t) => (
        <div key={t.id} className="alert-toast-wrap">
          <div className="alert-toast">
            <svg className="alert-toast-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
              <path d="M13.7 21a2 2 0 0 1-3.4 0" />
            </svg>
            <div className="alert-toast-body">
              <p className="alert-toast-title">Price alert: {t.symbol}</p>
              <p className="alert-toast-text">
                {t.symbol} is {t.condition} ${t.target.toFixed(2)} (now ${t.price.toFixed(2)})
              </p>
              <Link to={`/stock/${t.symbol}`} className="alert-toast-link" onClick={() => dismiss(t.id)}>
                View stock
              </Link>
            </div>
            <button className="alert-toast-close" onClick={() => dismiss(t.id)} aria-label="Close">
              ×
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

export default AlertWatcher;