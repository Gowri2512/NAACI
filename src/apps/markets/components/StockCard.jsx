import { Link } from 'react-router-dom';
import './StockCard.css';

function StockCard({ stock }) {
  const isPositive = stock.change >= 0;

  return (
    <Link to={`/stock/${stock.symbol}`} className="stock-card">
      <div className="stock-card-header">
        <span className="stock-symbol">{stock.symbol}</span>
        <span className={`stock-change ${isPositive ? 'positive' : 'negative'}`}>
          {isPositive ? '+' : ''}{stock.change}%
        </span>
      </div>
      <p className="stock-name">{stock.name}</p>
      <p className="stock-price">${stock.price.toFixed(2)}</p>
    </Link>
  );
}

export default StockCard;