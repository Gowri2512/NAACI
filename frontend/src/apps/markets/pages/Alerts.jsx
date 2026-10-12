import { useState, useEffect, useMemo } from 'react';
import { getStockDetail, getStockSymbols } from '../api/stocks';
import { getLogoUrl } from '../api/companyLogos';
import {
  getAlerts,
  addAlert,
  removeAlert,
  resetAlert,
  ALERTS_CHANGED_EVENT,
} from '../api/alerts';
import Navbar from '../../../shared/components/Navbar';
import './Alerts.css';

// Used until (or if) the backend's symbol list loads
const DEFAULT_SYMBOLS = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'META', 'NVDA', 'NFLX', 'AMD', 'INTC'];
const REFRESH_MS = 30000; // refresh prices every 30 seconds

const money = (n) => `$${Number(n).toFixed(2)}`;

// Small logo, with a letter badge if the image fails
function AlertLogo({ symbol }) {
  const [failed, setFailed] = useState(false);
  const url = getLogoUrl(symbol);

  if (!url || failed) {
    return <span className="alert-logo-fallback">{symbol.charAt(0)}</span>;
  }
  return (
    <img
      className="alert-logo"
      src={url}
      alt={`${symbol} logo`}
      onError={() => setFailed(true)}
    />
  );
}

function Alerts() {
  const [alerts, setAlerts] = useState(() => getAlerts());
  const [symbols, setSymbols] = useState(DEFAULT_SYMBOLS);
  const [symbol, setSymbol] = useState(DEFAULT_SYMBOLS[0]);
  const [targetPrice, setTargetPrice] = useState('');
  const [condition, setCondition] = useState('above');
  const [prices, setPrices] = useState({}); // { AAPL: 336.64, ... }

  // Try to load the real symbol list; keep the default list if it fails
  useEffect(() => {
    let cancelled = false;
    getStockSymbols()
      .then((list) => {
        if (!cancelled && Array.isArray(list) && list.length > 0) setSymbols(list);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  // When the background checker triggers an alert, refresh this list
  useEffect(() => {
    const reload = () => setAlerts(getAlerts());
    window.addEventListener(ALERTS_CHANGED_EVENT, reload);
    return () => window.removeEventListener(ALERTS_CHANGED_EVENT, reload);
  }, []);

  // Symbols we need live prices for: every alert's stock plus the one in the form
  const watchedSymbols = useMemo(
    () => [...new Set([...alerts.map((a) => a.symbol), symbol])],
    [alerts, symbol]
  );

  useEffect(() => {
    let cancelled = false;

    const loadPrices = async () => {
      const results = await Promise.allSettled(
        watchedSymbols.map((s) => getStockDetail(s))
      );
      if (cancelled) return;

      setPrices((prev) => {
        const next = { ...prev };
        results.forEach((result, index) => {
          if (
            result.status === 'fulfilled' &&
            result.value &&
            result.value.current_price != null
          ) {
            next[watchedSymbols[index]] = result.value.current_price;
          }
        });
        return next;
      });
    };

    loadPrices();
    const interval = setInterval(loadPrices, REFRESH_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [watchedSymbols]);

  const handleAddAlert = (e) => {
    e.preventDefault();
    if (!targetPrice || Number(targetPrice) <= 0) return;
    const updated = addAlert(symbol, targetPrice, condition);
    setAlerts(updated);
    setTargetPrice('');
  };

  const handleRemove = (id) => setAlerts(removeAlert(id));
  const handleReset = (id) => setAlerts(resetAlert(id));

  // Live hint under the form
  const currentPrice = prices[symbol];
  const target = parseFloat(targetPrice);
  const alreadyMet =
    currentPrice != null &&
    !Number.isNaN(target) &&
    (condition === 'above' ? currentPrice >= target : currentPrice <= target);

  const activeCount = alerts.filter((a) => !a.triggered).length;
  const triggeredCount = alerts.length - activeCount;
  const rows = [...alerts].reverse(); // newest first

  return (
    <div className="alerts-page">
      <Navbar />

      <div className="alerts-content">
        <div className="alerts-title-row">
          <h1>Price Alerts</h1>
          {alerts.length > 0 && (
            <span className="alerts-count">
              {activeCount} active · {triggeredCount} triggered
            </span>
          )}
        </div>

        <form className="alert-form" onSubmit={handleAddAlert}>
          <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            {symbols.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select value={condition} onChange={(e) => setCondition(e.target.value)}>
            <option value="above">Price goes above</option>
            <option value="below">Price goes below</option>
          </select>

          <input
            type="number"
            step="0.01"
            min="0.01"
            placeholder="Target price"
            value={targetPrice}
            onChange={(e) => setTargetPrice(e.target.value)}
            required
          />

          <button type="submit">Add Alert</button>
        </form>

        {currentPrice != null && (
          <p className="alert-hint">
            {symbol} is {money(currentPrice)} right now.
          </p>
        )}
        {alreadyMet && (
          <p className="alert-hint warn">
            {symbol} is already {condition} {money(target)}, so this alert will trigger
            within 30 seconds.
          </p>
        )}

        {rows.length > 0 ? (
          <ul className="alert-list">
            {rows.map((item) => {
              const price = prices[item.symbol];
              const gap =
                price == null
                  ? null
                  : item.condition === 'above'
                  ? item.targetPrice - price
                  : price - item.targetPrice;

              return (
                <li
                  key={item.id}
                  className={`alert-item-wrap ${item.triggered ? 'triggered' : ''}`}
                >
                  <div className="alert-item">
                    <div className="alert-main">
                      <div className="alert-line">
                        <AlertLogo symbol={item.symbol} />
                        <span className="alert-symbol-badge">{item.symbol}</span>
                        <span className="alert-condition">
                          {item.condition === 'above' ? 'goes above' : 'drops below'}
                        </span>
                        <span className="alert-target">{money(item.targetPrice)}</span>
                      </div>

                      <p className="alert-sub">
                        {item.triggered
                          ? `Triggered at ${new Date(item.triggeredAt).toLocaleTimeString([], {
                              hour12: false,
                            })} · price was ${money(item.triggeredPrice)}`
                          : price == null
                          ? 'Checking price...'
                          : gap > 0
                          ? `Now ${money(price)} · ${money(gap)} to go`
                          : `Now ${money(price)} · target reached, waiting for the next check`}
                      </p>
                    </div>

                    <div className="alert-actions">
                      <span className={`alert-status ${item.triggered ? 'triggered' : 'active'}`}>
                        {item.triggered ? 'TRIGGERED' : 'ACTIVE'}
                      </span>
                      {item.triggered && (
                        <button className="rearm-alert-btn" onClick={() => handleReset(item.id)}>
                          Re-arm
                        </button>
                      )}
                      <button className="remove-alert-btn" onClick={() => handleRemove(item.id)}>
                        Remove
                      </button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="no-results">No alerts set yet.</p>
        )}
      </div>
    </div>
  );
}

export default Alerts;