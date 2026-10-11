import { useState } from 'react';
import { Link } from 'react-router-dom';
import { LineChart, Line, YAxis, ResponsiveContainer } from 'recharts';
import { getLogoUrl, getCompanyName } from '../api/companyLogos';
import './StockCard.css';

function StockCard({ stock, history = [], onRetry }) {
  const [logoFailed, setLogoFailed] = useState(false);
  const [retrying, setRetrying] = useState(false);

  const logoUrl = getLogoUrl(stock.symbol);
  const showLogo = logoUrl && !logoFailed;
  const companyName = getCompanyName(stock.symbol, stock.company_name);

  const logo = showLogo ? (
    <img
      className="stock-logo"
      src={logoUrl}
      alt={`${stock.symbol} logo`}
      onError={() => setLogoFailed(true)}
    />
  ) : (
    <span className="stock-logo-fallback">{stock.symbol.charAt(0)}</span>
  );

  // ---------- Placeholder card: this symbol failed to load ----------
  if (stock.unavailable) {
    const handleRetry = async () => {
      setRetrying(true);
      if (onRetry) await onRetry(stock.symbol);
      setRetrying(false);
    };

    return (
      <div className="stock-card-wrap unavailable">
        <div className="stock-card">
          <div className="stock-card-header">
            <div className="stock-id">
              {logo}
              <span className="stock-symbol">{stock.symbol}</span>
            </div>
            <span className="stock-change offline">OFFLINE</span>
          </div>
          <p className="stock-name">{companyName}</p>
          <div className="stock-bottom">
            <p className="stock-unavailable-text">Data unavailable</p>
            <button
              type="button"
              className="retry-btn"
              onClick={handleRetry}
              disabled={retrying}
            >
              {retrying ? 'Retrying...' : 'Retry'}
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ---------- Normal card ----------
  const isPositive = stock.price_change_percent >= 0;

  // Work out the up/down range of the mini-graph, with a little padding
  const prices = history.map((point) => point.price);
  const min = prices.length ? Math.min(...prices) : 0;
  const max = prices.length ? Math.max(...prices) : 0;
  const pad = (max - min) * 0.15 || max * 0.001;

  return (
    <Link to={`/stock/${stock.symbol}`} className="stock-card-wrap">
      <div className="stock-card">
        <div className="stock-card-header">
          <div className="stock-id">
            {logo}
            <span className="stock-symbol">{stock.symbol}</span>
          </div>
          <span className={`stock-change ${isPositive ? 'positive' : 'negative'}`}>
            {isPositive ? '+' : ''}{stock.price_change_percent.toFixed(2)}%
          </span>
        </div>

        <p className="stock-name">{companyName}</p>

        <div className="stock-bottom">
          <div className="stock-price-block">
            <p className="stock-price">${stock.current_price.toFixed(2)}</p>
            {stock.stale && <span className="stale-badge">DELAYED</span>}
          </div>

          <div className={`stock-spark ${isPositive ? 'positive' : 'negative'}`}>
            {history.length >= 2 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={history}>
                  <YAxis hide domain={[min - pad, max + pad]} />
                  <Line
                    type="monotone"
                    dataKey="price"
                    stroke={isPositive ? '#22c55e' : '#ff4d6d'}
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <span className="stock-spark-empty">building trend...</span>
            )}
          </div>
        </div>
      </div>
    </Link>
  );
}

export default StockCard;