import {
  BarChart,
  Bar,
  Cell,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import {
  buildStrategyCards,
  buildConfidenceLines,
  buildDriftEvents,
  strategyInfo,
} from '../api/bandit';
import './BanditPanel.css';

// Dark hover box used by both charts
const tooltipStyle = {
  background: 'rgba(10, 15, 36, 0.95)',
  border: '1px solid #00D9FF',
  borderRadius: '8px',
  color: '#E8F4FF',
  boxShadow: '0 0 12px rgba(0, 217, 255, 0.3)',
};

// One glowing cut-corner panel
function Frame({ children }) {
  return (
    <div className="bandit-frame">
      <div className="bandit-panel">{children}</div>
    </div>
  );
}

function BanditPanel({ data }) {
  if (!data) {
    return (
      <section className="bandit-section">
        <h2 className="bandit-title">Cognitive Layer</h2>
        <p className="bandit-empty">Waiting for bandit data...</p>
      </section>
    );
  }

  const cards = buildStrategyCards(data);
  const lines = buildConfidenceLines(data);
  const drift = buildDriftEvents(data);

  // Strategies that have a confidence value yet
  const bars = cards
    .filter((c) => c.bonus != null)
    .map((c) => ({ name: c.label, bonus: Number(c.bonus.toFixed(3)), color: c.color }));

  return (
    <section className="bandit-section">
      <div className="bandit-header">
        <h2 className="bandit-title">Cognitive Layer</h2>
        <span className="bandit-live">
          <span className="bandit-live-dot" /> LIVE
        </span>
      </div>
      <p className="bandit-subtitle">
        How sure the system is about each healing strategy. The confidence bonus measures
        uncertainty, so a higher number means it is less sure. "Explored" counts picks made
        by deliberate random exploration instead of the usual best choice.
      </p>

      {/* One card per strategy */}
      <div className="bandit-cards">
        {cards.map((card) => (
          <Frame key={card.key}>
            <div className="bandit-stat-name">
              <span
                className="bandit-stat-dot"
                style={{ background: card.color, boxShadow: `0 0 8px ${card.color}` }}
              />
              {card.label}
            </div>
            <p className="bandit-stat-value">
              {card.bonus != null ? card.bonus.toFixed(3) : '—'}
            </p>
            <p className="bandit-stat-label">Confidence bonus</p>
            <p className="bandit-stat-meta">
              Score {card.score != null ? card.score.toFixed(2) : '—'} · used{' '}
              {card.uses.toLocaleString()} times
            </p>
            <p className="bandit-stat-meta">
              Picked {card.picked.toLocaleString()} · explored {card.explored.toLocaleString()}
            </p>
          </Frame>
        ))}
      </div>

      {/* Bars and line chart side by side */}
      <div className="bandit-grid">
        <Frame>
          <h3 className="bandit-panel-title">Confidence now</h3>
          <p className="bandit-panel-sub">Taller bar = less sure</p>
          {bars.length > 0 ? (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={bars} margin={{ top: 20, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 6" stroke="rgba(0, 217, 255, 0.12)" />
                <XAxis dataKey="name" stroke="#5a7ba8" fontSize={12} tickLine={false} />
                <YAxis stroke="#5a7ba8" fontSize={11} width={44} tickLine={false} domain={[0, 'auto']} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(0, 217, 255, 0.06)' }} />
                <Bar
                  dataKey="bonus"
                  name="Confidence bonus"
                  radius={[6, 6, 0, 0]}
                  isAnimationActive={false}
                  label={{ position: 'top', fill: '#E8F4FF', fontSize: 12 }}
                >
                  {bars.map((bar) => (
                    <Cell key={bar.name} fill={bar.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="bandit-empty">No confidence values yet.</p>
          )}
        </Frame>

        <Frame>
          <h3 className="bandit-panel-title">Confidence over time</h3>
          <p className="bandit-panel-sub">One point per healing decision</p>
          {lines.rows.length >= 2 ? (
            <div className="bandit-lines">
              <ResponsiveContainer width="100%" height={240}>
                <LineChart data={lines.rows} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 6" stroke="rgba(0, 217, 255, 0.12)" />
                  <XAxis dataKey="time" stroke="#5a7ba8" fontSize={11} tickLine={false} minTickGap={50} />
                  <YAxis stroke="#5a7ba8" fontSize={11} width={44} tickLine={false} domain={[0, 'auto']} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend />
                  {lines.keys.map((key) => (
                    <Line
                      key={key}
                      type="monotone"
                      dataKey={key}
                      name={strategyInfo(key).label}
                      stroke={strategyInfo(key).color}
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="bandit-empty">Collecting decisions...</p>
          )}
        </Frame>
      </div>

      {/* Drift monitor */}
      <Frame>
        <h3 className="bandit-panel-title">Drift monitor</h3>
        {drift.length === 0 ? (
          <p className="bandit-drift-ok">
            <span className="bandit-drift-dot" />
            No drift detected. Recent performance matches long-term behavior.
          </p>
        ) : (
          <ul className="bandit-drift-list">
            {drift.map((d) => (
              <li key={d.id} className="bandit-drift-item">
                <span className="bandit-drift-time">{d.time}</span>
                <span className="bandit-drift-warn">{d.text}</span>
              </li>
            ))}
          </ul>
        )}
      </Frame>
    </section>
  );
}

export default BanditPanel;