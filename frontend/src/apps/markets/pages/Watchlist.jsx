import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { getStockDetail } from '../api/stocks';
import { getWatchlist } from '../api/watchlist';
import StockCard from '../components/StockCard';
import './Watchlist.css';
import Navbar from '../../../shared/components/Navbar';
import MarketStatusBar from '../../../shared/components/MarketStatusBar';

const REFRESH_MS = 30000; // refresh every 30 seconds
const MAX_POINTS = 30; // each mini-graph keeps its newest 30 points

// Loads details for a list of symbols. A symbol that fails becomes a placeholder.
const fetchDetails = async (symbols) => {
  const results = await Promise.allSettled(
    symbols.map((symbol) => getStockDetail(symbol))
  );
  return results.map((result, index) => {
    if (result.status === 'fulfilled' && result.value && result.value.symbol) {
      return result.value;
    }
    const status = result.reason?.response?.status;
    return {
      symbol: symbols[index],
      unavailable: true,
      reason: status === 503 ? 'loading' : 'error',
    };
  });
};

function Watchlist() {
  const [watchedSymbols, setWatchedSymbols] = useState([]);
  const [stocks, setStocks] = useState([]);
  const [priceHistory, setPriceHistory] = useState({});
  const [loading, setLoading] = useState(true);

  // Runs once when the page opens
  useEffect(() => {
    const symbols = getWatchlist();
    setWatchedSymbols(symbols);

    const load = async () => {
      const data = await fetchDetails(symbols);
      setStocks(data);

      const start = {};
      data.forEach((stock) => {
        if (!stock.unavailable) {
          start[stock.symbol] = [{ price: stock.current_price }];
        }
      });
      setPriceHistory(start);
      setLoading(false);
    };

    load();
  }, []);

  // Every 30 seconds: refresh prices and add a point to each mini-graph
  useEffect(() => {
    if (watchedSymbols.length === 0) return;

    const interval = setInterval(async () => {
      const fresh = await fetchDetails(watchedSymbols);

      // If a symbol failed this time but we had a good price before,
      // keep the old price and mark it DELAYED.
      setStocks((prev) =>
        fresh.map((stock) => {
          if (!stock.unavailable) return stock;
          const old = prev.find((p) => p.symbol === stock.symbol && !p.unavailable);
          return old ? { ...old, stale: true } : stock;
        })
      );

      setPriceHistory((prev) => {
        const next = { ...prev };
        fresh.forEach((stock) => {
          if (stock.unavailable) return;
          const list = next[stock.symbol] || [];
          next[stock.symbol] = [...list, { price: stock.current_price }].slice(-MAX_POINTS);
        });
        return next;
      });
    }, REFRESH_MS);

    return () => clearInterval(interval);
  }, [watchedSymbols]);

  // Called when you press Retry on a placeholder card
  const retrySymbol = async (symbol) => {
    try {
      const detail = await getStockDetail(symbol);
      setStocks((prev) => prev.map((s) => (s.symbol === symbol ? detail : s)));
      setPriceHistory((prev) => ({ ...prev, [symbol]: [{ price: detail.current_price }] }));
    } catch (err) {
      // still failing: the card stays as a placeholder
    }
  };

  return (
    <div className="watchlist-page">
      <Navbar />

      <div className="watchlist-header">
        <h1>My Watchlist</h1>
        {stocks.length > 0 && (
          <span className="watchlist-count">
            {stocks.length} {stocks.length === 1 ? 'stock' : 'stocks'}
          </span>
        )}
      </div>

      <MarketStatusBar />

      {loading ? (
        <p className="watchlist-status">Loading your watchlist...</p>
      ) : stocks.length > 0 ? (
        <section className="stock-grid">
          {stocks.map((stock) => (
            <StockCard
              key={stock.symbol}
              stock={stock}
              history={priceHistory[stock.symbol] || []}
              onRetry={retrySymbol}
            />
          ))}
        </section>
      ) : (
        <div className="empty-frame">
          <div className="empty-panel">
            <svg className="empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
              <path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3z" />
            </svg>
            <p className="empty-title">Your watchlist is empty</p>
            <p className="empty-text">
              Open any stock and press "Add to Watchlist" to track it here.
            </p>
            <Link to="/dashboard" className="empty-btn">Go to Dashboard</Link>
          </div>
        </div>
      )}
    </div>
  );
}

export default Watchlist;