import { useState, useEffect } from 'react';
import { mockPortfolio } from '../api/mockData';
import { getStockDetail } from '../api/stocks';
import { getLogoUrl, getCompanyName } from '../api/companyLogos';
import Navbar from '../../../shared/components/Navbar';
import './Portfolio.css';

const REFRESH_MS = 30000; // refresh prices every 30 seconds

// Small logo for each table row, with a letter badge if the image fails
function HoldingLogo({ symbol }) {
  const [failed, setFailed] = useState(false);
  const url = getLogoUrl(symbol);

  if (!url || failed) {
    return <span className="holding-logo-fallback">{symbol.charAt(0)}</span>;
  }
  return (
    <img
      className="holding-logo"
      src={url}
      alt={`${symbol} logo`}
      onError={() => setFailed(true)}
    />
  );
}

function Portfolio() {
  // Live prices, kept as an object: { AAPL: { price, name, stale }, ... }
  const [prices, setPrices] = useState({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    const loadPrices = async () => {
      const results = await Promise.allSettled(
        mockPortfolio.map((holding) => getStockDetail(holding.symbol))
      );
      if (cancelled) return;

      setPrices((prev) => {
        const next = { ...prev };
        results.forEach((result, index) => {
          const symbol = mockPortfolio[index].symbol;
          if (
            result.status === 'fulfilled' &&
            result.value &&
            result.value.current_price != null
          ) {
            next[symbol] = {
              price: result.value.current_price,
              name: result.value.company_name,
              stale: Boolean(result.value.stale),
            };
          } else if (next[symbol]) {
            // This refresh failed, so keep the old price and mark it DELAYED
            next[symbol] = { ...next[symbol], stale: true };
          }
        });
        return next;
      });
      setLoading(false);
    };

    loadPrices();
    const interval = setInterval(loadPrices, REFRESH_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  const holdings = mockPortfolio.map((holding) => {
    const live = prices[holding.symbol];
    const investedValue = holding.avgBuyPrice * holding.quantity;
    const name = getCompanyName(holding.symbol, live ? live.name : undefined);

    // No price for this stock yet
    if (!live) {
      return { ...holding, name, investedValue, unavailable: true };
    }

    const currentValue = live.price * holding.quantity;
    const profitLoss = currentValue - investedValue;
    const profitLossPercent = (profitLoss / investedValue) * 100;

    return {
      ...holding,
      name,
      currentPrice: live.price,
      stale: live.stale,
      currentValue,
      investedValue,
      profitLoss,
      profitLossPercent,
    };
  });

  // Totals only count holdings that have a price
  const priced = holdings.filter((h) => !h.unavailable);
  const missingCount = holdings.length - priced.length;
  const totalValue = priced.reduce((sum, h) => sum + h.currentValue, 0);
  const totalInvested = priced.reduce((sum, h) => sum + h.investedValue, 0);
  const totalProfitLoss = totalValue - totalInvested;

  // (Early return must come AFTER all the hooks above)
  if (loading) {
    return (
      <div className="portfolio-page">
        <Navbar />
        <div className="portfolio-content">
          <h1>My Portfolio</h1>
          <p className="portfolio-note">Loading live prices...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="portfolio-page">
      <Navbar />

      <div className="portfolio-content">
        <h1>My Portfolio</h1>

        {missingCount > 0 && (
          <p className="portfolio-note">
            Price data is unavailable for {missingCount}{' '}
            {missingCount === 1 ? 'holding' : 'holdings'}, so the totals below leave{' '}
            {missingCount === 1 ? 'it' : 'them'} out.
          </p>
        )}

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
                    <div className="holding-id">
                      <HoldingLogo symbol={h.symbol} />
                      <div>
                        <span className="holding-symbol">{h.symbol}</span>
                        <span className="holding-name">{h.name}</span>
                      </div>
                    </div>
                  </td>
                  <td>{h.quantity}</td>
                  <td>${h.avgBuyPrice.toFixed(2)}</td>

                  {h.unavailable ? (
                    <>
                      <td className="na">—</td>
                      <td className="na">—</td>
                      <td className="na">—</td>
                    </>
                  ) : (
                    <>
                      <td>
                        ${h.currentPrice.toFixed(2)}
                        {h.stale && <span className="stale-badge">DELAYED</span>}
                      </td>
                      <td>${h.currentValue.toFixed(2)}</td>
                      <td className={h.profitLoss >= 0 ? 'positive' : 'negative'}>
                        {h.profitLoss >= 0 ? '+' : ''}${h.profitLoss.toFixed(2)} (
                        {h.profitLossPercent.toFixed(1)}%)
                      </td>
                    </>
                  )}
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