import { useState, useEffect, useMemo } from 'react';
import { getStockDetail, getStockSymbols } from '../api/stocks';
import { getLogoUrl, getCompanyName } from '../api/companyLogos';
import { getHoldings, addHolding, removeHolding } from '../api/portfolio';
import Navbar from '../../../shared/components/Navbar';
import MarketStatusBar from '../../../shared/components/MarketStatusBar';
import { isMarketOpen } from '../../../shared/utils/marketStatus';
import './Portfolio.css';

// Used until (or if) the backend's symbol list loads
const DEFAULT_SYMBOLS = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'META', 'NVDA', 'NFLX', 'AMD', 'INTC'];
const REFRESH_MS = 30000; // refresh prices every 30 seconds

// "-$1159.60" and "+$614.05" (sign first, then the dollar sign)
const signedMoney = (n) => `${n >= 0 ? '+' : '-'}$${Math.abs(n).toFixed(2)}`;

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
  const [holdingsData, setHoldingsData] = useState(() => getHoldings());
  const [symbols, setSymbols] = useState(DEFAULT_SYMBOLS);
  const [formSymbol, setFormSymbol] = useState(DEFAULT_SYMBOLS[0]);
  const [quantity, setQuantity] = useState('');
  const [buyPrice, setBuyPrice] = useState('');

  // Live prices, kept as an object: { AAPL: { price, name, stale }, ... }
  const [prices, setPrices] = useState({});
  const [loading, setLoading] = useState(true);

  // Try to load the real symbol list; keep the default list if it fails
  useEffect(() => {
    let cancelled = false;
    getStockSymbols()
      .then((list) => {
        if (!cancelled && Array.isArray(list) && list.length > 0) setSymbols(list);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  // Every stock we need a live price for: your holdings + the one in the form.
  // Joined into one string so the effect below only re-runs when the LIST changes.
  const watchedKey = useMemo(
    () =>
      [...new Set([...holdingsData.map((h) => h.symbol), formSymbol])]
        .sort()
        .join(','),
    [holdingsData, formSymbol]
  );

  useEffect(() => {
    let cancelled = false;
    const list = watchedKey.split(',');

    const loadPrices = async () => {
      const results = await Promise.allSettled(list.map((s) => getStockDetail(s)));
      if (cancelled) return;

      setPrices((prev) => {
        const next = { ...prev };
        results.forEach((result, index) => {
          const symbol = list[index];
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
  }, [watchedKey]);

  const handleAdd = (e) => {
    e.preventDefault();
    const qty = parseFloat(quantity);
    const price = parseFloat(buyPrice);
    if (!(qty > 0) || !(price > 0)) return;

    setHoldingsData(addHolding(formSymbol, qty, price));
    setQuantity('');
    setBuyPrice('');
  };

  const handleRemove = (symbol) => setHoldingsData(removeHolding(symbol));

  // Fills the buy price box with today's live price
  const useCurrentPrice = () => {
    const live = prices[formSymbol];
    if (live) setBuyPrice(live.price.toFixed(2));
  };

  // A price older than 45 minutes is normal while the market is closed,
  // so DELAYED is only shown while the market is open.
  const marketOpen = isMarketOpen();

  // Working out each row (not stored, recalculated on every render)
  const holdings = holdingsData.map((holding) => {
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
  const formLive = prices[formSymbol];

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

        <MarketStatusBar flush />

        {missingCount > 0 && (
          <p className="portfolio-note">
            Price data isn't available yet for {missingCount}{' '}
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
                {signedMoney(totalProfitLoss)}
              </p>
            </div>
          </div>
        </div>

        {/* Add a holding */}
        <form className="holding-form" onSubmit={handleAdd}>
          <select value={formSymbol} onChange={(e) => setFormSymbol(e.target.value)}>
            {symbols.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <input
            type="number"
            step="any"
            min="0"
            placeholder="Quantity"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            required
          />

          <input
            type="number"
            step="0.01"
            min="0.01"
            placeholder="Buy price"
            value={buyPrice}
            onChange={(e) => setBuyPrice(e.target.value)}
            required
          />

          <button
            type="button"
            className="use-price-btn"
            onClick={useCurrentPrice}
            disabled={!formLive}
          >
            Use current price
          </button>

          <button type="submit" className="add-holding-btn">
            Add Holding
          </button>
        </form>

        {formLive && (
          <p className="portfolio-note">
            {formSymbol} is ${formLive.price.toFixed(2)} right now.
          </p>
        )}

        {holdings.length > 0 ? (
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
                  <th></th>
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
                          {h.stale && marketOpen && <span className="stale-badge">DELAYED</span>}
                        </td>
                        <td>${h.currentValue.toFixed(2)}</td>
                        <td className={h.profitLoss >= 0 ? 'positive' : 'negative'}>
                          {signedMoney(h.profitLoss)} ({h.profitLossPercent.toFixed(1)}%)
                        </td>
                      </>
                    )}

                    <td>
                      <button
                        className="remove-holding-btn"
                        onClick={() => handleRemove(h.symbol)}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="portfolio-note">
            You don't own any stocks yet. Use the form above to add your first holding.
          </p>
        )}
      </div>
    </div>
  );
}

export default Portfolio;