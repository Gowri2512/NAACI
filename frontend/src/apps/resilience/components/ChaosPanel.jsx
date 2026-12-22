import { useState, useEffect, useRef } from 'react';
import { triggerBreak, BreakError } from '../api/chaos';
import './ExtraPanels.css';

function ChaosPanel() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null); // { type: 'error', text }
  const [operation, setOperation] = useState(null);
  const [cooldown, setCooldown] = useState(0);
  const requestInFlight = useRef(false);

  // Counts the cooldown down once per second
  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = window.setTimeout(() => setCooldown((seconds) => seconds - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  const handleBreak = async () => {
    if (busy || requestInFlight.current || cooldown > 0) return;
    const confirmed = window.confirm(
      'This will terminate the selected Docker service process so NAACI can attempt recovery. No other containers or Docker configuration will be modified. Continue?'
    );
    if (!confirmed) return;

    requestInFlight.current = true;
    setBusy(true);
    setOperation(null);
    setMessage(null);
    try {
      const result = await triggerBreak();
      setOperation({
        requestId: result.requestId,
        target: result.target,
        status: 'crash_accepted',
      });
      setCooldown(result.nextAllowedIn);
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Could not submit the crash request.';
      setMessage({ type: 'error', text: errorMessage });
      if (err instanceof BreakError && err.retryAfter) setCooldown(err.retryAfter);
    } finally {
      requestInFlight.current = false;
      setBusy(false);
    }
  };

  return (
    <section className="extra-section">
      <div className="extra-frame">
        <div className="extra-panel">
          <h3 className="extra-panel-title">Demo controls</h3>
          <p className="extra-subtitle">
            Trigger a controlled local service-process failure and observe NAACI's recovery response.
          </p>

          <div className="chaos-row">
            <button
              className="chaos-btn"
              onClick={handleBreak}
              disabled={busy || cooldown > 0}
            >
              {busy ? 'Scheduling failure...' : cooldown > 0 ? `Wait ${cooldown}s` : 'Trigger genuine service failure'}
            </button>
          </div>

          {operation && (
            <p className="chaos-message pending">
              Request status: {operation.status.replace('crash_', '')} for{' '}
              {operation.target.replace(/_/g, ' ')}. Acceptance does not prove the crash occurred.
              Check the Thought Stream for the final result. Operation ID: {operation.requestId}
            </p>
          )}
          {message && <p className={`chaos-message ${message.type}`}>{message.text}</p>}
        </div>
      </div>
    </section>
  );
}

export default ChaosPanel;