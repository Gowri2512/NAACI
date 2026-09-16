import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import './PriceChart.css';

function PriceChart({ data }) {
  return (
    <div className="price-chart-container">
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="#30363d" />
          <XAxis dataKey="date" stroke="#8b949e" fontSize={12} />
          <YAxis stroke="#8b949e" fontSize={12} domain={['auto', 'auto']} />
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
            dataKey="price"
            stroke="#58a6ff"
            strokeWidth={2}
            dot={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export default PriceChart;