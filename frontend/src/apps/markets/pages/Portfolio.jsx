import { useState, useEffect, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { getStockDetail } from '../api/stocks';
import { getLogoUrl, getCompanyName } from '../api/companyLogos';
import {
  getAccount,
  getTrades,
  resetPracticeAccount,
  START_CASH,
  USE_BACKEND,
} from '../api/trading';
import Navbar from '../../../shared/components/Navbar';
import MarketStatusBar from '../../../shared/components/MarketStatusBar';
import { isMarketOpen } from '../../../shared/utils/marketStatus';
import './Portfolio.css';

const REFRESH_MS = 30000; // refresh prices every 30 seconds
const HISTORY_ROWS = 20; // show the 20 newest trades

// $1,234.50
const money = (n) =>
  `$${Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

// "-$1,159.60" and "+$614.05" (sign first, then the dollar sign)
const signedMoney = (n) => `${n >= 0 ? '+' : '-'}${money(Math.abs(n))}`;

// Small logo, with a letter badge if the image fails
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
  const [account, setAccount] = useState(null); // { cash, holdings }
  const [trades, setTrades] = useState([]);
  const [prices, setPrices] = useState({}); // { AAPL: { price, name, stale }, ... }
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);

  // Load the account and the trade history once, when the page opens
  useEffect(() => {
    let cancelled = false;

    const load = async () => {
      try {
        const [accountData, history] = await Promise.all([getAccount(), getTrades()]);
        if (cancelled) return;
        setAccount(accountData);
        setTrades(history);
      } catch (err) {
        if (!cancelled) setLoadError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    load();
    return () => {
      cancelled = true;
    };
  }, []);

  // The stocks we own, joined into one string so the price effect below
  // only restarts when the LIST changes
  const symbolsKey = useMemo(
    () => (account ? account.holdings.map((h) => h.symbol).sort().join(',') : ''),
    [account]
  );

  // Live prices for the stocks we own: now, then every 30 seconds
  useEffect(() => {
    if (!symbolsKey) return;

    let cancelled = false;
    const list = symbolsKey.split(',');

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
    };

    loadPrices();
    const interval = setInterval(loadPrices, REFRESH_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [symbolsKey]);

  // Practice mode only: start over with $100,000
  const handleReset = async () => {
    const sure = window.confirm(
      'Reset the practice account to $100,000? All holdings and trades will be cleared.'
    );
    if (!sure) return;

    resetPracticeAccount();
    try {
      setAccount(await getAccount());
      setTrades(await getTrades());
      setPrices({});
    } catch (err) {
      setLoadError(err.message);
    }
  };

  // A price older than 45 minutes is normal while the market is closed,
  // so DELAYED is only shown while the market is open.
  const marketOpen = isMarketOpen();

  // Working out each row (not stored, recalculated on every render)
  const holdings = (account ? account.holdings : []).map((holding) => {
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

  const priced = holdings.filter((h) => !h.unavailable);
  const missingCount = holdings.length - priced.length;
  const holdingsValue = priced.reduce((sum, h) => sum + h.currentValue, 0);
  const cash = account ? account.cash : 0;
  const totalValue = cash + holdingsValue;
  const accountProfitLoss = totalValue - START_CASH;

  // (Early returns must come AFTER all the hooks above)
  if (loading) {
    return (
      <div className="portfolio-page">
        <Navbar />
        <div className="portfolio-content">
          <h1>My Portfolio</h1>
          <p className="portfolio-note">Loading your account...</p>
        </div>
      </div>
    );
  }

  if (loadError || !account) {
    return (
      <div className="portfolio-page">
        <Navbar />
        <div className="portfolio-content">
          <h1>My Portfolio</h1>
          <p className="portfolio-note">{loadError || 'Could not load your account.'}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="portfolio-page">
      <Navbar />

      <div className="portfolio-content">
        <div className="portfolio-title-row">
          <h1>My Portfolio</h1>
          {!USE_BACKEND && (
            <button className="reset-account-btn" onClick={handleReset}>
              Reset practice account
            </button>
          )}
        </div>

        <MarketStatusBar flush />

        {missingCount > 0 && (
          <p className="portfolio-note">
            Price data isn't available yet for {missingCount}{' '}
            {missingCount === 1 ? 'holding' : 'holdings'}, so the holdings value, total value and
            profit/loss are incomplete for now.
          </p>
        )}

        <div className="portfolio-summary">
          <div className="summary-card-wrap">
            <div className="summary-card">
              <p className="summary-label">Cash</p>
              <p className="summary-value">{money(cash)}</p>
            </div>
          </div>
          <div className="summary-card-wrap">
            <div className="summary-card">
              <p className="summary-label">Holdings Value</p>
              <p className="summary-value">{money(holdingsValue)}</p>
            </div>
          </div>
          <div className="summary-card-wrap">
            <div className="summary-card">
              <p className="summary-label">Total Value</p>
              <p className="summary-value">{money(totalValue)}</p>
            </div>
          </div>
          <div className="summary-card-wrap">
            <div className="summary-card">
              <p className="summary-label">Profit / Loss (vs {money(START_CASH)} start)</p>
              <p
                className={`summary-value ${
                  missingCount > 0 ? '' : accountProfitLoss >= 0 ? 'positive' : 'negative'
                }`}
              >
                {missingCount > 0 ? '—' : signedMoney(accountProfitLoss)}
              </p>
            </div>
          </div>
        </div>

        <h2 className="portfolio-section-title">Holdings</h2>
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
                    <td>{money(h.avgBuyPrice)}</td>

                    {h.unavailable ? (
                      <>
                        <td className="na">—</td>
                        <td className="na">—</td>
                        <td className="na">—</td>
                      </>
                    ) : (
                      <>
                        <td>
                          {money(h.currentPrice)}
                          {h.stale && marketOpen && <span className="stale-badge">DELAYED</span>}
                        </td>
                        <td>{money(h.currentValue)}</td>
                        <td className={h.profitLoss >= 0 ? 'positive' : 'negative'}>
                          {signedMoney(h.profitLoss)} ({h.profitLossPercent.toFixed(1)}%)
                        </td>
                      </>
                    )}

                    <td>
                      <Link to={`/stock/${h.symbol}`} className="trade-link-btn">
                        Trade
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="portfolio-note">
            You don't own any stocks yet. Open a stock from the{' '}
            <Link to="/dashboard" className="portfolio-link">Dashboard</Link> and place your first
            order.
          </p>
        )}

        <h2 className="portfolio-section-title">Trade history</h2>
        {trades.length > 0 ? (
          <div className="holdings-table-wrap">
            <table className="holdings-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Qty</th>
                  <th>Price</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {trades.slice(0, HISTORY_ROWS).map((t) => (
                  <tr key={t.id}>
                    <td>
                      {new Date(t.timestamp).toLocaleString([], {
                        day: 'numeric',
                        month: 'short',
                        hour: '2-digit',
                        minute: '2-digit',
                        hour12: false,
                      })}
                    </td>
                    <td>
                      <div className="holding-id">
                        <HoldingLogo symbol={t.symbol} />
                        <span className="holding-symbol">{t.symbol}</span>
                      </div>
                    </td>
                    <td>
                      <span className={`side-badge ${t.side}`}>{t.side.toUpperCase()}</span>
                    </td>
                    <td>{t.quantity}</td>
                    <td>{money(t.price)}</td>
                    <td>{money(t.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="portfolio-note">No trades yet.</p>
        )}
      </div>
    </div>
  );
}

export default Portfolio;