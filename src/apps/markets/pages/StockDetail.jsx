import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { mockStocks, mockPriceHistory } from '../api/mockData';
import { getWatchlist, addToWatchlist, removeFromWatchlist } from '../api/watchlist';
import PriceChart from '../components/PriceChart';
import './StockDetail.css';
import Navbar from '../../../shared/components/Navbar';
function StockDetail() {
  const { symbol } = useParams();
  const stock = mockStocks.find((s) => s.symbol === symbol);
  const [isWatched, setIsWatched] = useState(false);

  useEffect(() => {
    const watchlist = getWatchlist();
    setIsWatched(watchlist.includes(symbol));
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

  if (!stock) {
    return (
      <div className="detail-page">
        <p>Stock not found.</p>
        <Link to="/dashboard">Back to Dashboard</Link>
      </div>
    );
  }

  const isPositive = stock.change >= 0;

  return (
    <div className="detail-page">
      <Navbar />
      <Link to="/dashboard" className="back-link">← Back</Link>

      <div className="detail-header">
        <div>
          <h1>{stock.symbol}</h1>
          <p className="detail-name">{stock.name}</p>
        </div>
        <div className="detail-price-block">
          <p className="detail-price">${stock.price.toFixed(2)}</p>
          <span className={`stock-change ${isPositive ? 'positive' : 'negative'}`}>
            {isPositive ? '+' : ''}{stock.change}%
          </span>
        </div>
      </div>

      <button className="watchlist-btn" onClick={toggleWatchlist}>
        {isWatched ? '★ Remove from Watchlist' : '☆ Add to Watchlist'}
      </button>

      <h3>Price History (Last 30 Days)</h3>
      <PriceChart data={mockPriceHistory} />
    </div>
  );
}

export default StockDetail;