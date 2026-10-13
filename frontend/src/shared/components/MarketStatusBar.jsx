import { useState, useEffect } from 'react';
import { isMarketOpen, getNextMarketChange, describeTime } from '../utils/marketStatus';
import './MarketStatusBar.css';

// "flush" removes the side margin, for pages that already have padding
function MarketStatusBar({ flush = false }) {
  const [now, setNow] = useState(() => new Date());

  // Re-check once a minute, so the bar flips to OPEN/CLOSED by itself
  useEffect(() => {
    const interval = setInterval(() => setNow(new Date()), 60000);
    return () => clearInterval(interval);
  }, []);

  const open = isMarketOpen(now);
  const next = getNextMarketChange(now);
  const when = next ? describeTime(next, now) : '';

  return (
    <div className={`market-bar ${flush ? 'flush' : ''}`}>
      <span className="market-status">
        <span className={`market-dot ${open ? 'open' : 'closed'}`} />
        MARKET {open ? 'OPEN' : 'CLOSED'}
      </span>

      {when && (
        <span className="market-when">
          {open
            ? `Closes ${when}`
            : `Opens ${when}. Prices don't move until then.`}
        </span>
      )}

      <span className="market-note">Prices from IEX, for paper trading only</span>
    </div>
  );
}

export default MarketStatusBar;