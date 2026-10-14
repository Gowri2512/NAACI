import { useState, useEffect } from 'react';
import { triggerBreak, BreakError } from '../api/chaos';
import './ExtraPanels.css';

function ChaosPanel() {
  const [busy, setBusy] = useState(false);
  const [cooldown, setCooldown] = useState(0); // seconds left before the next crash
  const [message, setMessage] = useState(null); // { type: 'success' | 'error', text }

  // Counts the cooldown down once per second
  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = setTimeout(() => setCooldown((seconds) => seconds - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const handleBreak = async () => {
    const sure = window.confirm(
      'This crashes a real service on the live backend so you can watch it heal. ' +
        'Only do this while the healer is running. Continue?'
    );
    if (!sure) return;

    setBusy(true);
    setMessage(null);
    try {
      const result = await triggerBreak();
      setMessage({
        type: 'success',
        text: `Crash sent to ${result.target.replace(/_/g, ' ')}. Watch the Service Monitoring cards and the Thought Stream.`,
      });
      setCooldown(result.nextAllowedIn);
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
      if (err instanceof BreakError && err.retryAfter) setCooldown(err.retryAfter);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="extra-section">
      <div className="extra-frame">
        <div className="extra-panel">
          <h3 className="extra-panel-title">Demo controls</h3>
          <p className="extra-subtitle">
            Crash a service on demand and watch the system detect it and heal itself.
          </p>

          <div className="chaos-row">
            <button
              className="chaos-btn"
              onClick={handleBreak}
              disabled={busy || cooldown > 0}
            >
              {busy ? 'Sending...' : cooldown > 0 ? `Wait ${cooldown}s` : 'Crash a service'}
            </button>
          </div>

          {message && <p className={`chaos-message ${message.type}`}>{message.text}</p>}
        </div>
      </div>
    </section>
  );
}

export default ChaosPanel;