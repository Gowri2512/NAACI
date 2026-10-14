import { useState, useEffect } from 'react';
import { getAccount, placeTrade, USE_BACKEND } from '../api/trading';
import { isMarketOpen } from '../../../shared/utils/marketStatus';
import './TradePanel.css';

const money = (n) =>
  `$${Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function TradePanel({ symbol, price }) {
  const [side, setSide] = useState('buy'); // 'buy' or 'sell'
  const [quantity, setQuantity] = useState('');
  const [account, setAccount] = useState(null); // { cash, holdings }
  const [accountError, setAccountError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState(null); // { type: 'success' | 'error', text }

  // Load the account when the panel opens (or the stock changes)
  useEffect(() => {
    let cancelled = false;
    getAccount()
      .then((data) => {
        if (cancelled) return;
        setAccount(data);
        setAccountError('');
      })
      .catch((err) => {
        if (!cancelled) setAccountError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [symbol]);

  const owned = account?.holdings.find((h) => h.symbol === symbol)?.quantity ?? 0;

  const qty = Number(quantity);
  const validQty = Number.isInteger(qty) && qty >= 1;
  const estimate = validQty ? qty * price : null;

  // The most shares you could buy (cash / price) or sell (what you own)
  const maxQty =
    side === 'buy'
      ? account && price > 0
        ? Math.floor(account.cash / price)
        : 0
      : owned;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage(null);

    if (!validQty) {
      setMessage({ type: 'error', text: 'Enter a whole number of shares (1 or more).' });
      return;
    }

    setSubmitting(true);
    try {
      const result = await placeTrade(symbol, side, qty);
      const verb = result.side === 'buy' ? 'Bought' : 'Sold';
      const closedNote = result.marketOpen
        ? ''
        : ' Filled at the last close, because the market is closed.';

      setMessage({
        type: 'success',
        text: `${verb} ${result.quantity} ${symbol} at ${money(result.price)} each (total ${money(result.total)}).${closedNote}`,
      });
      setQuantity('');

      // Refresh cash and shares owned. If this fails, keep the old numbers.
      try {
        setAccount(await getAccount());
      } catch {
        // ignore
      }
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="trade-frame">
      <div className="trade-panel">
        <h3 className="trade-title">Trade {symbol}</h3>

        <div className="trade-tabs">
          <button
            type="button"
            className={`trade-tab buy ${side === 'buy' ? 'active' : ''}`}
            onClick={() => setSide('buy')}
          >
            BUY
          </button>
          <button
            type="button"
            className={`trade-tab sell ${side === 'sell' ? 'active' : ''}`}
            onClick={() => setSide('sell')}
          >
            SELL
          </button>
        </div>

        <div className="trade-facts">
          <div>
            <span className="trade-fact-label">Cash available</span>
            <span className="trade-fact-value">{account ? money(account.cash) : '—'}</span>
          </div>
          <div>
            <span className="trade-fact-label">You own</span>
            <span className="trade-fact-value">
              {owned} {owned === 1 ? 'share' : 'shares'}
            </span>
          </div>
          <div>
            <span className="trade-fact-label">Latest price</span>
            <span className="trade-fact-value">{money(price)}</span>
          </div>
        </div>

        <form className="trade-form" onSubmit={handleSubmit}>
          <input
            type="number"
            min="1"
            step="1"
            placeholder="Shares"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
          />
          <button
            type="button"
            className="trade-max"
            onClick={() => setQuantity(String(maxQty))}
            disabled={maxQty < 1}
          >
            Max
          </button>
          <button
            type="submit"
            className={`trade-submit ${side}`}
            disabled={submitting || !account}
          >
            {submitting ? 'Placing order...' : `${side === 'buy' ? 'Buy' : 'Sell'} ${symbol}`}
          </button>
        </form>

        {estimate != null && (
          <p className="trade-estimate">
            Estimated {side === 'buy' ? 'cost' : 'proceeds'}: {money(estimate)}
          </p>
        )}

        {message && <p className={`trade-message ${message.type}`}>{message.text}</p>}
        {accountError && <p className="trade-message error">{accountError}</p>}

        <p className="trade-note">
          Whole shares only. Orders fill at the latest price, and you never enter a price yourself.
          {!isMarketOpen() && ' The market is closed, so orders fill at the last close.'}
          {!USE_BACKEND && ' Practice mode: this account is saved in this browser only.'}
        </p>
      </div>
    </div>
  );
}

export default TradePanel;