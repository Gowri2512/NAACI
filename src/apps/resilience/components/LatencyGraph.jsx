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

function LatencyGraph({ data, title, dataKey, color, unit }) {
  return (
    <div className="latency-graph-container">
      <h3 className="graph-title">{title}</h3>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="#30363d" />
          <XAxis dataKey="time" stroke="#8b949e" fontSize={12} />
          <YAxis stroke="#8b949e" fontSize={12} unit={unit} />
          <Tooltip
            contentStyle={{
              backgroundColor: '#1c2128',
              border: '1px solid #30363d',
              borderRadius: '8px',
              color: '#e6edf3',
            }}
          />
          <Line
            type="monotone"
            dataKey={dataKey}
            stroke={color}
            strokeWidth={2}
            dot={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export default LatencyGraph;