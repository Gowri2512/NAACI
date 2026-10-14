import { useState } from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { currencySymbol } from '../../../shared/utils/currency';
import './PriceChart.css';

// The hover box shown when you move the mouse over the chart
function ChartTooltip({ active, payload, label, symbol }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="chart-tooltip">
      <div className="chart-tooltip-label">{label}</div>
      <div className="chart-tooltip-price">
        {symbol}{Number(payload[0].value).toFixed(2)}
      </div>
    </div>
  );
}

function PriceChart({ liveData, historyData, currency = 'USD' }) {
  const [mode, setMode] = useState('live');
  const data = mode === 'live' ? liveData : historyData;
  const symbol = currencySymbol(currency);

  // Draws a glowing dot on the newest point only
  const renderLastDot = (props) => {
    const { cx, cy, index } = props;
    if (index !== data.length - 1) return <g key={`dot-${index}`} />;
    return (
      <g key={`dot-${index}`}>
        <circle cx={cx} cy={cy} r={9} fill="#00D9FF" className="pulse-dot" />
        <circle cx={cx} cy={cy} r={4} fill="#00D9FF" stroke="#ffffff" strokeWidth={1.5} />
      </g>
    );
  };

  return (
    <div className="price-chart-wrap">
      <div className="price-chart-container">
        <div className="chart-header">
          <h3 className="chart-title">Price Trend</h3>

          <div className="chart-tabs">
            <button
              className={`chart-tab ${mode === 'live' ? 'active' : ''}`}
              onClick={() => setMode('live')}
            >
              <span className="live-dot" /> LIVE
            </button>
            <button
              className={`chart-tab ${mode === 'history' ? 'active' : ''}`}
              onClick={() => setMode('history')}
            >
              HISTORY
            </button>
          </div>
        </div>

        {data.length > 0 ? (
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 6" stroke="rgba(0, 217, 255, 0.12)" />
              <XAxis
                dataKey="label"
                stroke="#5a7ba8"
                fontSize={11}
                tickLine={false}
                minTickGap={40}
              />
              <YAxis
                stroke="#5a7ba8"
                fontSize={11}
                width={72}
                tickLine={false}
                domain={['dataMin - 0.5', 'dataMax + 0.5']}
                tickFormatter={(v) => `${symbol}${Number(v).toFixed(2)}`}
              />
              <Tooltip
                content={<ChartTooltip symbol={symbol} />}
                cursor={{ stroke: '#00D9FF', strokeOpacity: 0.4, strokeDasharray: '4 4' }}
              />
              <Line
                className="neon-line"
                type="monotone"
                dataKey="price"
                stroke="#00D9FF"
                strokeWidth={2.5}
                dot={renderLastDot}
                activeDot={{ r: 5, fill: '#ffffff', stroke: '#00D9FF', strokeWidth: 2 }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <p className="chart-empty">
            {mode === 'history'
              ? 'Price history unavailable right now.'
              : 'Collecting live data...'}
          </p>
        )}

        {mode === 'live' && data.length > 0 && (
          <p className="chart-note">Checking for a new price every 5 seconds.</p>
        )}
      </div>
    </div>
  );
}

export default PriceChart;