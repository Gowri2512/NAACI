import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { getStockDetail, getStockHistory } from '../api/stocks';
import { getWatchlist, addToWatchlist, removeFromWatchlist } from '../api/watchlist';
import PriceChart from '../components/PriceChart';
import TradePanel from '../components/TradePanel';
import MarketStatusBar from '../../../shared/components/MarketStatusBar';
import { isMarketOpen, getAgeSeconds, formatAge } from '../../../shared/utils/marketStatus';
import { formatMoney, currencyOf, isNse } from '../../../shared/utils/currency';
import './StockDetail.css';

const MAX_LIVE_POINTS = 120; // 120 points x 5 seconds = the last 10 minutes

// Turns a price into one chart point, labelled with the current time
const makeLivePoint = (price) => ({
  label: new Date().toLocaleTimeString([], { hour12: false }),
  price: Number(price),
});

function StockDetail() {
  const { symbol } = useParams();
  const [stock, setStock] = useState(null);
  const [historyData, setHistoryData] = useState([]);
  const [liveData, setLiveData] = useState([]);
  const [isWatched, setIsWatched] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const watchlist = getWatchlist();
    setIsWatched(watchlist.includes(symbol));
  }, [symbol]);

  // Runs once when the page opens (or when the symbol changes)
  useEffect(() => {
    setLiveData([]);
    setHistoryData([]);

    const fetchData = async () => {
      try {
        const detail = await getStockDetail(symbol);
        setStock(detail);
        // First point of the live chart, so it isn't empty
        setLiveData([makeLivePoint(detail.current_price)]);

        try {
          const history = await getStockHistory(symbol);
          const list = Array.isArray(history) ? history : [];
          setHistoryData(
            list.map((item) => ({ label: item.date, price: Number(item.price) }))
          );
        } catch (historyErr) {
          setHistoryData([]);
        }
      } catch (err) {
        // 503 means the backend has no price for this stock yet
        setError(
          err.response?.status === 503
            ? 'The price for this stock is not loaded yet. Please try again in a minute.'
            : 'Failed to load stock data.'
        );
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [symbol]);

  // Every 5 seconds: get the latest price and add a point to the live chart
  useEffect(() => {
    const interval = setInterval(async () => {
      try {
        const detail = await getStockDetail(symbol);
        setStock(detail);
        setLiveData((prev) =>
          [...prev, makeLivePoint(detail.current_price)].slice(-MAX_LIVE_POINTS)
        );
      } catch (err) {
        // silently ignore polling errors
      }
    }, 5000);

    return () => clearInterval(interval);
  }, [symbol]);

  const toggleWatchlist = () => {
    if (isWatched) {
      removeFromWatchlist(symbol);
      setIsWatched(false);
    } else {
      addToWatchlist(symbol);
      setIsWatched(true);
    }
  };

  if (loading) {
    return (
      <div className="detail-page">
        <p className="dashboard-status">Loading...</p>
      </div>
    );
  }

  if (error || !stock) {
    return (
      <div className="detail-page">
        <p className="dashboard-status error">{error || 'Stock not found.'}</p>
        <Link to="/dashboard">Back to Dashboard</Link>
      </div>
    );
  }

  const nse = isNse(stock);
  const currency = currencyOf(stock);
  const isPositive = stock.price_change_percent >= 0;
  const percent = Math.abs(stock.price_change_percent).toFixed(2);
  const change = stock.price_change != null ? Number(stock.price_change) : null;
  const age = formatAge(getAgeSeconds(stock));

  // US: a price older than 45 minutes is normal while the market is closed.
  // NSE: the backend tells us whether the market is open (market_open).
  const showDelayed =
    Boolean(stock.stale) && (nse ? stock.market_open !== false : isMarketOpen());

  return (
    <div className="detail-page">
      <Link to="/dashboard" className="back-link">← Back</Link>

      {nse ? (
        <MarketStatusBar flush market="NSE" open={stock.market_open} />
      ) : (
        <MarketStatusBar flush />
      )}

      <div className="detail-header">
        <div>
          <h1>{stock.symbol}</h1>
          <p className="detail-name">{stock.company_name}</p>
        </div>
        <div className="detail-price-block">
          <p className="detail-price">{formatMoney(stock.current_price, currency)}</p>
          <span
            className={`stock-change ${isPositive ? 'positive' : 'negative'}`}
            aria-label={`${isPositive ? 'Up' : 'Down'} ${percent} percent`}
          >
            {isPositive ? '▲ +' : '▼ -'}{percent}%
          </span>
          {showDelayed && (
            <span className="stale-badge">{nse ? 'FEED DELAYED' : 'DELAYED'}</span>
          )}
          {change != null && Number.isFinite(change) && (
            <p style={{ margin: '8px 0 0 0', fontSize: '13px', color: '#A8C5E0' }}>
              {change >= 0 ? '+' : '-'}{formatMoney(Math.abs(change), currency)} today
            </p>
          )}
          {age && (
            <p style={{ margin: '6px 0 0 0', fontSize: '12px', color: '#5a7ba8' }}>
              Updated {age}
            </p>
          )}
        </div>
      </div>

      <button className="watchlist-btn" onClick={toggleWatchlist}>
        {isWatched ? '★ Remove from Watchlist' : '☆ Add to Watchlist'}
      </button>

      <PriceChart liveData={liveData} historyData={historyData} currency={currency} />

      {nse ? (
        <div className="trade-frame">
          <div className="trade-panel">
            <h3 className="trade-title">Trading</h3>
            <p className="trade-note">
              Trading is available for US stocks in this demo. Indian stocks are view-only.
            </p>
          </div>
        </div>
      ) : (
        <TradePanel symbol={stock.symbol} price={stock.current_price} />
      )}
    </div>
  );
}

export default StockDetail;