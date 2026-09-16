import './StrategyEngine.css';

function StrategyEngine({ scores }) {
  const maxScore = Math.max(...scores.map((s) => s.score));

  return (
    <div className="se-wrap">
      <div className="se-frame">
        <div className="se-header">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="se-icon">
            <path d="M12 2L2 7l10 5 10-5-10-5z" />
            <path d="M2 17l10 5 10-5M2 12l10 5 10-5" />
          </svg>
          <h3>STRATEGY ENGINE — BANDIT SCORES</h3>
        </div>
        <div className="strategy-list">
          {scores.map((s) => (
            <div key={s.strategy} className="strategy-row">
              <div className="strategy-label">
                <span>{s.strategy}</span>
                <span className="strategy-score">{s.score.toFixed(2)}</span>
              </div>
              <div className="strategy-bar-track">
                <div
                  className="strategy-bar-fill"
                  style={{ width: `${(s.score / maxScore) * 100}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default StrategyEngine;