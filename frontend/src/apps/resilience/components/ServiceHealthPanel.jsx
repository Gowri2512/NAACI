import { LineChart, Line, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import './ServiceHealthPanel.css';

const STATE_TEXT = {
  healthy: 'LIVE',
  down: 'UNHEALTHY',
  stale: 'STALE',
  unknown: 'UNKNOWN',
};

const overallFreshness = (cards) => {
  if (!cards.length) return 'unknown';
  if (cards.some((card) => card.freshness === 'unhealthy')) return 'unhealthy';
  if (cards.some((card) => card.freshness === 'stale')) return 'stale';
  if (cards.every((card) => card.freshness === 'live')) return 'live';
  if (cards.some((card) => card.freshness === 'live')) return 'partial';
  return 'unknown';
};

// The small hover box on each mini-graph
function MiniTooltip({ active, payload }) {
  if (!active || !payload || !payload.length) return null;
  const point = payload[0].payload;
  return (
    <div className="health-tooltip">
      <span>{point.time}</span>
      <strong>
        {point.latency != null ? `${point.latency.toFixed(2)} ms` : 'no response'}
      </strong>
    </div>
  );
}

function HealthCard({ card }) {
  // Is there at least one real latency number to draw a line with?
  const hasLine = card.points.some((p) => p.latency != null);

  return (
    <div className={`health-card-wrap ${card.state}`}>
      <div className="health-card">
        <div className="health-card-top">
          <span className="health-name">
            <span className={`health-dot ${card.state}`} />
            {card.name}
          </span>
          <span className={`health-state ${card.state}`}>{STATE_TEXT[card.state]}</span>
        </div>

        {card.latency != null ? (
          <p className="health-latency">
            {card.latency.toFixed(2)}
            <span className="health-unit"> ms</span>
          </p>
        ) : card.freshness === 'stale' && card.lastKnownLatency != null ? (
          <p className="health-latency none stale">
            Last {card.lastKnownLatency.toFixed(2)}
            <span className="health-unit"> ms</span>
          </p>
        ) : (
          <p className={`health-latency none ${card.state}`}>
            {card.state === 'down' ? 'No response' : '—'}
          </p>
        )}

        <div className="health-spark">
          {hasLine ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={card.points}>
                <YAxis hide domain={[0, 'dataMax + 100']} />
                <Tooltip
                  content={<MiniTooltip />}
                  cursor={{ stroke: '#00D9FF', strokeOpacity: 0.4 }}
                />
                <Line
                  type="monotone"
                  dataKey="latency"
                  stroke={card.state === 'down' ? '#ff4d6d' : '#00D9FF'}
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <span className="health-spark-empty">waiting for readings...</span>
          )}
        </div>

        <p className="health-checked">
          {card.checkedAt
            ? `Last reading ${card.checkedAt}${
              card.freshness === 'stale' ? ` · last status ${card.rawStatus}` : ''
            }`
            : 'No readings yet'}
        </p>
      </div>
    </div>
  );
}

function ServiceHealthPanel({ cards }) {
  const freshness = overallFreshness(cards);
  const freshnessLabel = {
    live: 'LIVE',
    partial: 'PARTIAL',
    stale: 'STALE',
    unknown: 'UNKNOWN',
    unhealthy: 'UNHEALTHY',
  }[freshness];

  return (
    <section className="health-section">
      <div className="health-header">
        <h2 className="health-title">Service Monitoring</h2>
        <span className={`health-live ${freshness}`}>
          <span className="health-live-dot" /> {freshnessLabel}
        </span>
      </div>
      <p className="health-subtitle">
        Response time of each service, checked continuously (about every 30 seconds).
      </p>

      {cards.length > 0 ? (
        <div className="health-grid">
          {cards.map((card) => (
            <HealthCard key={card.id} card={card} />
          ))}
        </div>
      ) : (
        <p className="health-empty">Waiting for monitor data...</p>
      )}
    </section>
  );
}

export default ServiceHealthPanel;