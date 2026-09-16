import { mockStocks, mockPortfolio } from '../api/mockData';
import Navbar from '../../../shared/components/Navbar';
import './Portfolio.css';

function Portfolio() {
  const holdings = mockPortfolio.map((holding) => {
    const stock = mockStocks.find((s) => s.symbol === holding.symbol);
    const currentValue = stock.price * holding.quantity;
    const investedValue = holding.avgBuyPrice * holding.quantity;
    const profitLoss = currentValue - investedValue;
    const profitLossPercent = (profitLoss / investedValue) * 100;

    return {
      ...holding,
      name: stock.name,
      currentPrice: stock.price,
      currentValue,
      investedValue,
      profitLoss,
      profitLossPercent,
    };
  });

  const totalValue = holdings.reduce((sum, h) => sum + h.currentValue, 0);
  const totalInvested = holdings.reduce((sum, h) => sum + h.investedValue, 0);
  const totalProfitLoss = totalValue - totalInvested;

  return (
    <div className="portfolio-page">
      <Navbar />

      <div className="portfolio-content">
        <h1>My Portfolio</h1>

        <div className="portfolio-summary">
          <div className="summary-card-wrap">
            <div className="summary-card">
              <p className="summary-label">Total Value</p>
              <p className="summary-value">${totalValue.toFixed(2)}</p>
            </div>
          </div>
          <div className="summary-card-wrap">
            <div className="summary-card">
              <p className="summary-label">Invested</p>
              <p className="summary-value">${totalInvested.toFixed(2)}</p>
            </div>
          </div>
          <div className="summary-card-wrap">
            <div className="summary-card">
              <p className="summary-label">Profit / Loss</p>
              <p className={`summary-value ${totalProfitLoss >= 0 ? 'positive' : 'negative'}`}>
                {totalProfitLoss >= 0 ? '+' : ''}${totalProfitLoss.toFixed(2)}
              </p>
            </div>
          </div>
        </div>

        <div className="holdings-table-wrap">
          <table className="holdings-table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Qty</th>
                <th>Avg Buy Price</th>
                <th>Current Price</th>
                <th>Current Value</th>
                <th>P/L</th>
              </tr>
            </thead>
            <tbody>
              {holdings.map((h) => (
                <tr key={h.symbol}>
                  <td>
                    <span className="holding-symbol">{h.symbol}</span>
                    <span className="holding-name">{h.name}</span>
                  </td>
                  <td>{h.quantity}</td>
                  <td>${h.avgBuyPrice.toFixed(2)}</td>
                  <td>${h.currentPrice.toFixed(2)}</td>
                  <td>${h.currentValue.toFixed(2)}</td>
                  <td className={h.profitLoss >= 0 ? 'positive' : 'negative'}>
                    {h.profitLoss >= 0 ? '+' : ''}${h.profitLoss.toFixed(2)} (
                    {h.profitLossPercent.toFixed(1)}%)
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export default Portfolio;