import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import './LatencyGraph.css';

function CustomTooltip({ active, payload, label, dataKey, color, unit }) {
  if (active && payload && payload.length) {
    return (
      <div className="lg-tooltip" style={{ borderColor: color }}>
        <div className="lg-tooltip-time">{label}</div>
        <div className="lg-tooltip-value" style={{ color }}>
          {dataKey}: {payload[0].value}{unit}
        </div>
      </div>
    );
  }
  return null;
}

function LatencyGraph({ data, title, dataKey, color, unit, icon }) {
  const gradientId = `lineGlow-${dataKey}`;

  return (
    <div className="lg-wrap">
      <div className="lg-frame">
        <div className="lg-header">
          <span className="lg-icon" style={{ color }}>
            {icon}
          </span>
          <h3 className="lg-title">{title}</h3>
        </div>

        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={data} margin={{ top: 20, right: 10, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#00D9FF" />
                <stop offset="100%" stopColor={color} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,217,255,0.1)" />
            <XAxis dataKey="time" stroke="#5a7ba8" fontSize={11} />
            <YAxis stroke="#5a7ba8" fontSize={11} unit={unit} />
            <Tooltip
              content={<CustomTooltip dataKey={title} color={color} unit={unit} />}
              cursor={{ stroke: color, strokeWidth: 1, strokeDasharray: '4 4' }}
            />
            <Line
              type="monotone"
              dataKey={dataKey}
              stroke={`url(#${gradientId})`}
              strokeWidth={2.5}
              dot={{ r: 3, fill: color, stroke: '#0a0f24', strokeWidth: 1.5 }}
              activeDot={{ r: 7, fill: color, stroke: '#fff', strokeWidth: 2 }}
              style={{ filter: `drop-shadow(0 0 6px ${color})` }}
              isAnimationActive={true}
              animationDuration={1200}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export default LatencyGraph;