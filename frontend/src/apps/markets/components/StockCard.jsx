import { useState } from 'react';
import { Link } from 'react-router-dom';
import { LineChart, Line, YAxis, ResponsiveContainer } from 'recharts';
import { getLogoUrl, getCompanyName } from '../api/companyLogos';
import { isMarketOpen, getAgeSeconds, formatAge } from '../../../shared/utils/marketStatus';
import { formatMoney, currencyOf, isNse } from '../../../shared/utils/currency';
import './StockCard.css';

function StockCard({ stock, history = [], onRetry }) {
  const [logoFailed, setLogoFailed] = useState(false);
  const [retrying, setRetrying] = useState(false);

  const logoUrl = getLogoUrl(stock.symbol);
  const showLogo = logoUrl && !logoFailed;
  const companyName = getCompanyName(stock.symbol, stock.company_name);
  const nse = isNse(stock);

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
    const isLoading = stock.reason === 'loading';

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
              <span className="stock-symbol" title={stock.symbol}>{stock.symbol}</span>
            </div>
            <span className="stock-change offline">{isLoading ? 'LOADING' : 'OFFLINE'}</span>
          </div>
          <p className="stock-name" title={companyName}>{companyName}</p>
          <div className="stock-bottom">
            <p className="stock-unavailable-text">
              {isLoading ? 'Price not loaded yet' : 'Data unavailable'}
            </p>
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
  const currency = currencyOf(stock);
  const percent = Math.abs(stock.price_change_percent).toFixed(2);

  // US: a price older than 45 minutes is normal while the market is closed,
  // so DELAYED is only shown while the market is open.
  // NSE: the backend tells us whether the market is open (market_open).
  const showDelayed =
    Boolean(stock.stale) && (nse ? stock.market_open !== false : isMarketOpen());
  const delayedLabel = nse ? 'FEED DELAYED' : 'DELAYED';
  const age = formatAge(getAgeSeconds(stock));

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
            <span className="stock-symbol" title={stock.symbol}>{stock.symbol}</span>
          </div>
          <span
            className={`stock-change ${isPositive ? 'positive' : 'negative'}`}
            aria-label={`${isPositive ? 'Up' : 'Down'} ${percent} percent`}
          >
            {isPositive ? '▲ +' : '▼ -'}{percent}%
          </span>
        </div>

        <p className="stock-name" title={companyName}>{companyName}</p>

        <div className="stock-bottom">
          <div className="stock-price-block">
            <p className="stock-price">{formatMoney(stock.current_price, currency)}</p>
            {showDelayed && <span className="stale-badge">{delayedLabel}</span>}
            {age && (
              <span style={{ fontSize: '11px', color: '#5a7ba8', whiteSpace: 'nowrap' }}>
                Updated {age}
              </span>
            )}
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