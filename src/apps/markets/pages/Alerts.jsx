import { useState, useEffect } from 'react';
import { mockStocks } from '../api/mockData';
import { getAlerts, addAlert, removeAlert } from '../api/alerts';
import Navbar from '../../../shared/components/Navbar';
import './Alerts.css';

function Alerts() {
  const [alerts, setAlerts] = useState([]);
  const [symbol, setSymbol] = useState(mockStocks[0].symbol);
  const [targetPrice, setTargetPrice] = useState('');
  const [condition, setCondition] = useState('above');

  useEffect(() => {
    setAlerts(getAlerts());
  }, []);

  const handleAddAlert = (e) => {
    e.preventDefault();
    if (!targetPrice) return;
    const updated = addAlert(symbol, targetPrice, condition);
    setAlerts(updated);
    setTargetPrice('');
  };

  const handleRemove = (id) => {
    const updated = removeAlert(id);
    setAlerts(updated);
  };

  return (
    <div className="alerts-page">
      <Navbar />

      <div className="alerts-content">
        <h1>Price Alerts</h1>

        <form className="alert-form" onSubmit={handleAddAlert}>
          <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            {mockStocks.map((s) => (
              <option key={s.symbol} value={s.symbol}>
                {s.symbol}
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
            placeholder="Target price"
            value={targetPrice}
            onChange={(e) => setTargetPrice(e.target.value)}
            required
          />

          <button type="submit">Add Alert</button>
        </form>

        {alerts.length > 0 ? (
          <ul className="alert-list">
            {alerts.map((alert) => (
              <li key={alert.id} className="alert-item">
                <span>
                  <span className="alert-symbol-badge">{alert.symbol}</span>
                  <span className="alert-condition">{alert.condition}</span>{' '}
                  <span className="alert-target">${alert.targetPrice.toFixed(2)}</span>
                </span>
                <button
                  className="remove-alert-btn"
                  onClick={() => handleRemove(alert.id)}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="no-results">No alerts set yet.</p>
        )}
      </div>
    </div>
  );
}

export default Alerts;