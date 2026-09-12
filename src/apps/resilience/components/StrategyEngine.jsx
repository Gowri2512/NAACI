import './StrategyEngine.css';

function StrategyEngine({ scores }) {
  const maxScore = Math.max(...scores.map((s) => s.score));

  return (
    <div className="strategy-engine">
      <h3 className="graph-title">Strategy Engine — Bandit Scores</h3>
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
  );
}

export default StrategyEngine;