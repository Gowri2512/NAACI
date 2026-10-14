import { useState, useEffect } from 'react';
import { isMarketOpen, getNextMarketChange, describeTime } from '../utils/marketStatus';
import './MarketStatusBar.css';

// market="US" (default): works out open/closed from New York time.
// market="NSE": uses the open/closed flag sent by the backend (the open prop).
// "flush" removes the side margin, for pages that already have padding.
function MarketStatusBar({ flush = false, market = 'US', open = null }) {
  const [now, setNow] = useState(() => new Date());

  // Re-check once a minute, so the bar flips to OPEN/CLOSED by itself
  useEffect(() => {
    const interval = setInterval(() => setNow(new Date()), 60000);
    return () => clearInterval(interval);
  }, []);

  let state; // 'open', 'closed' or 'unknown'
  let message = '';
  let note = '';

  if (market === 'NSE') {
    state = typeof open === 'boolean' ? (open ? 'open' : 'closed') : 'unknown';
    message =
      state === 'unknown'
        ? 'Waiting for the status from the data service.'
        : 'NSE trades 9:15 AM to 3:30 PM IST on weekdays (holidays are not included).';
    note = 'Prices from Yahoo Finance, view only';
  } else {
    const usOpen = isMarketOpen(now);
    state = usOpen ? 'open' : 'closed';
    const next = getNextMarketChange(now);
    const when = next ? describeTime(next, now) : '';
    if (when) {
      message = usOpen ? `Closes ${when}` : `Opens ${when}. Prices don't move until then.`;
    }
    note = 'Prices from IEX, for paper trading only';
  }

  const label =
    state === 'unknown' ? 'MARKET STATUS UNKNOWN' : `MARKET ${state === 'open' ? 'OPEN' : 'CLOSED'}`;

  return (
    <div className={`market-bar ${flush ? 'flush' : ''}`}>
      <span className="market-status">
        <span className={`market-dot ${state}`} />
        {label}
      </span>

      {message && <span className="market-when">{message}</span>}

      <span className="market-note">{note}</span>
    </div>
  );
}

export default MarketStatusBar;