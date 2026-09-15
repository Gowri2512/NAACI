import { Link } from 'react-router-dom';
import './StockCard.css';

function StockCard({ stock }) {
  const isPositive = stock.price_change_percent >= 0;

  return (
    <Link to={`/stock/${stock.symbol}`} className="stock-card">
      <div className="stock-card-header">
        <span className="stock-symbol">{stock.symbol}</span>
        <span className={`stock-change ${isPositive ? 'positive' : 'negative'}`}>
          {isPositive ? '+' : ''}{stock.price_change_percent.toFixed(2)}%
        </span>
      </div>
      <p className="stock-name">{stock.company_name}</p>
      <p className="stock-price">${stock.current_price.toFixed(2)}</p>
    </Link>
  );
}

export default StockCard;