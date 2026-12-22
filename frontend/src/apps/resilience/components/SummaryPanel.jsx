import './ExtraPanels.css';

// One glowing cut-corner panel
function Frame({ children }) {
  return (
    <div className="extra-frame">
      <div className="extra-panel">{children}</div>
    </div>
  );
}

function SummaryPanel({ summary }) {
  // No data yet (or the endpoint isn't available): show nothing
  if (!summary) return null;

  return (
    <section className="extra-section">
      <h2 className="extra-title">Healing Summary</h2>
      <p className="extra-subtitle">All healing attempts recorded so far.</p>

      <div className="heal-cards">
        <Frame>
          <p className="heal-stat-label">Total heals</p>
          <p className="heal-stat-value">{summary.totalHeals.toLocaleString()}</p>
        </Frame>

        <Frame>
          <p className="heal-stat-label">Failed heals</p>
          <p className={`heal-stat-value ${summary.failedHeals > 0 ? 'bad' : ''}`}>
            {summary.failedHeals.toLocaleString()}
          </p>
        </Frame>

        <Frame>
          <p className="heal-stat-label">Average recovery</p>
          <p className="heal-stat-value">
            {summary.avgRecovery != null ? summary.avgRecovery.toFixed(1) : '—'}
            {summary.avgRecovery != null && <span className="heal-unit"> s</span>}
          </p>
        </Frame>
        <Frame>
          <p className="heal-stat-label">Average healing execution</p>
          <p className="heal-stat-value">
            {summary.avgHealingDuration != null ? summary.avgHealingDuration.toFixed(1) : '\u2014'}
            {summary.avgHealingDuration != null && <span className="heal-unit"> s</span>}
          </p>
        </Frame>
      </div>

      {summary.strategies.length > 0 && (
        <Frame>
          <h3 className="extra-panel-title">By strategy</h3>
          <ul className="heal-strategies">
            {summary.strategies.map((s) => (
              <li key={s.key} className="heal-strategy-row">
                <span className="heal-strategy-name">
                  <span
                    className="heal-dot"
                    style={{ background: s.color, boxShadow: `0 0 8px ${s.color}` }}
                  />
                  {s.label}
                </span>
                <span className="heal-strategy-meta">{s.count.toLocaleString()} heals</span>
                <span className="heal-strategy-meta">
                  {s.avgRecovery != null ? `${s.avgRecovery.toFixed(1)} s average` : '—'}
                </span>
                <span className="heal-strategy-meta">
                  {s.avgHealingDuration != null
                    ? `${s.avgHealingDuration.toFixed(1)} s healing`
                    : '\u2014'}
                </span>
              </li>
            ))}
          </ul>
        </Frame>
      )}
    </section>
  );
}

export default SummaryPanel;