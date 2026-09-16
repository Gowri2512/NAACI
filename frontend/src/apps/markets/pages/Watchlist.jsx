import { useState, useEffect } from 'react';
import { mockStocks } from '../api/mockData';
import { getWatchlist } from '../api/watchlist';
import StockCard from '../components/StockCard';
import './Watchlist.css';
import Navbar from '../../../shared/components/Navbar';

function Watchlist() {
  const [watchedSymbols, setWatchedSymbols] = useState([]);

  useEffect(() => {
    setWatchedSymbols(getWatchlist());
  }, []);

  const watchedStocks = mockStocks.filter((stock) =>
    watchedSymbols.includes(stock.symbol)
  );

  return (
    <div className="watchlist-page">
      <Navbar />
      <h1>My Watchlist</h1>

      {watchedStocks.length > 0 ? (
        <section className="stock-grid">
          {watchedStocks.map((stock) => (
            <StockCard key={stock.symbol} stock={stock} />
          ))}
        </section>
      ) : (
        <p className="no-results">
          Your watchlist is empty. Add stocks from the dashboard.
        </p>
      )}
    </div>
  );
}

export default Watchlist;