import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { getStockDetail, getStockHistory } from '../api/stocks';
import { getWatchlist, addToWatchlist, removeFromWatchlist } from '../api/watchlist';
import PriceChart from '../components/PriceChart';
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
        setError('Failed to load stock data.');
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

  const isPositive = stock.price_change_percent >= 0;

  return (
    <div className="detail-page">
      <Link to="/dashboard" className="back-link">← Back</Link>

      <div className="detail-header">
        <div>
          <h1>{stock.symbol}</h1>
          <p className="detail-name">{stock.company_name}</p>
        </div>
        <div className="detail-price-block">
          <p className="detail-price">${stock.current_price.toFixed(2)}</p>
          <span className={`stock-change ${isPositive ? 'positive' : 'negative'}`}>
            {isPositive ? '+' : ''}{stock.price_change_percent.toFixed(2)}%
          </span>
        </div>
      </div>

      <button className="watchlist-btn" onClick={toggleWatchlist}>
        {isWatched ? '★ Remove from Watchlist' : '☆ Add to Watchlist'}
      </button>

      <PriceChart liveData={liveData} historyData={historyData} />
    </div>
  );
}

export default StockDetail;