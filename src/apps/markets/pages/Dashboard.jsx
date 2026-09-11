import { useState } from 'react';
import { mockStocks } from '../api/mockData';
import StockCard from '../components/StockCard';
import './Dashboard.css';
import Navbar from '../../../shared/components/Navbar';

function Dashboard() {
  const [searchTerm, setSearchTerm] = useState('');

  const filteredStocks = mockStocks.filter((stock) =>
    stock.symbol.toLowerCase().includes(searchTerm.toLowerCase()) ||
    stock.name.toLowerCase().includes(searchTerm.toLowerCase())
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

      <section className="stock-grid">
        {filteredStocks.length > 0 ? (
          filteredStocks.map((stock) => (
            <StockCard key={stock.symbol} stock={stock} />
          ))
        ) : (
          <p className="no-results">No stocks found.</p>
        )}
      </section>
    </div>
  );
}

export default Dashboard;