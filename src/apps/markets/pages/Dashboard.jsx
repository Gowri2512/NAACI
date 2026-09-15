import { useState, useEffect } from 'react';
import { getAllStocksWithDetails } from '../api/stocks';
import StockCard from '../components/StockCard';
import Navbar from '../../../shared/components/Navbar';
import './Dashboard.css';

function Dashboard() {
  const [stocks, setStocks] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const fetchStocks = async () => {
      try {
        const data = await getAllStocksWithDetails();
        setStocks(data);
      } catch (err) {
        setError('Failed to load stocks. Please try again.');
      } finally {
        setLoading(false);
      }
    };

    fetchStocks();
  }, []);

  const filteredStocks = stocks.filter((stock) =>
    (stock.symbol || '').toLowerCase().includes(searchTerm.toLowerCase()) ||
    (stock.company_name || '').toLowerCase().includes(searchTerm.toLowerCase())
  );

  return (
    <div className="dashboard-page">
      <Navbar />
      <header className="dashboard-header">
        <h1>NAACI Markets</h1>
        <input
          type="text"
          className="search-bar"
          placeholder="Search stocks..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
        />
      </header>

      {loading && <p className="dashboard-status">Loading stocks...</p>}
      {error && <p className="dashboard-status error">{error}</p>}

      {!loading && !error && (
        <section className="stock-grid">
          {filteredStocks.length > 0 ? (
            filteredStocks.map((stock) => (
              <StockCard key={stock.symbol} stock={stock} />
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