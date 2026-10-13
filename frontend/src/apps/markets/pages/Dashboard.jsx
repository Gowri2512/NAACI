import { useState, useEffect } from 'react';
import { getAllStocksWithDetails, getStockDetail } from '../api/stocks';
import { matchesSearch } from '../api/companyLogos';
import StockCard from '../components/StockCard';
import Navbar from '../../../shared/components/Navbar';
import MarketStatusBar from '../../../shared/components/MarketStatusBar';
import './Dashboard.css';

const REFRESH_MS = 30000; // refresh every 30 seconds
const MAX_POINTS = 30; // each mini-graph keeps its newest 30 points

function Dashboard() {
  const [stocks, setStocks] = useState([]);
  const [priceHistory, setPriceHistory] = useState({}); // { AAPL: [{price}, ...], ... }
  const [searchTerm, setSearchTerm] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Runs once when the page opens
  useEffect(() => {
    const fetchStocks = async () => {
      try {
        const data = await getAllStocksWithDetails();
        setStocks(data);

        // Start each mini-graph with the first price we saw
        const start = {};
        data.forEach((stock) => {
          if (!stock.unavailable) {
            start[stock.symbol] = [{ price: stock.current_price }];
          }
        });
        setPriceHistory(start);
      } catch (err) {
        setError('Failed to load stocks. Please try again.');
      } finally {
        setLoading(false);
      }
    };

    fetchStocks();
  }, []);

  // Every 30 seconds: refresh prices and add a point to each mini-graph
  useEffect(() => {
    const interval = setInterval(async () => {
      try {
        const fresh = await getAllStocksWithDetails();

        // If a symbol failed this time but we had a good price before,
        // keep the old price and mark it DELAYED instead of losing it.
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
      } catch (err) {
        // silently ignore refresh errors, keep showing what we have
      }
    }, REFRESH_MS);

    return () => clearInterval(interval);
  }, []);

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

  const filteredStocks = stocks.filter((stock) =>
    matchesSearch(stock, searchTerm)
  );

  return (
    <div className="dashboard-page">
      <Navbar />
      <header className="dashboard-header">
        <h1>NAACI Markets</h1>
        <div className="search-bar-wrap">
          <svg className="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="7" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            type="text"
            className="search-bar"
            placeholder="Search by name or symbol..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
      </header>

      <MarketStatusBar />

      {loading && <p className="dashboard-status">Loading stocks...</p>}
      {error && <p className="dashboard-status error">{error}</p>}

      {!loading && !error && (
        <section className="stock-grid">
          {filteredStocks.length > 0 ? (
            filteredStocks.map((stock) => (
              <StockCard
                key={stock.symbol}
                stock={stock}
                history={priceHistory[stock.symbol] || []}
                onRetry={retrySymbol}
              />
            ))
          ) : (
            <p className="no-results">No stocks found.</p>
          )}
        </section>
      )}
    </div>
  );
}

export default Dashboard;