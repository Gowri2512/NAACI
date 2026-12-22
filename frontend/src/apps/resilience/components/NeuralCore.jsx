import { useState, useEffect } from 'react';
import './NeuralCore.css';

const nodeIcons = {
  'auth-service': (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M12 2 L20 6 V12 C20 17 16.5 20.5 12 22 C7.5 20.5 4 17 4 12 V6 Z" />
      <path d="M9 12l2 2 4-4" />
    </svg>
  ),
  'data-service': (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <ellipse cx="12" cy="5" rx="8" ry="3" />
      <path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5" />
      <path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" />
    </svg>
  ),
  'user-service': (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M9 3a2 2 0 0 0-2 2v1a2 2 0 0 0-2 2v1a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6a2 2 0 0 0-2-2V8a2 2 0 0 0-2-2V5a2 2 0 0 0-2-2Z" />
      <path d="M9 9h6M9 13h6M9 17h3" />
    </svg>
  ),
  'gateway-service': (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M12 3a4 4 0 0 0-4 4c0 1.5.8 2.8 2 3.5V13a2 2 0 0 1-2 2H6" />
      <path d="M8 19l-2-2 2-2" />
      <path d="M12 21v-6" />
    </svg>
  ),
};

const statusColor = {
  healthy: '#22c55e',
  healing: '#eab308',
  crashed: '#ef4444',
  unknown: '#5a7ba8',
};

const nodeConfig = [
  { pos: 'top-left', pathD: 'M 20 8 L 26 8 L 44 30' },
  { pos: 'top-right', pathD: 'M 80 8 L 78 8 L 56 30' },
  { pos: 'bottom-left', pathD: 'M 20 70 L 24 70 L 43 50' },
  { pos: 'bottom-right', pathD: 'M 82 70 L 76 70 L 58 50' },
];

function NeuralCore({ services }) {
  const [time, setTime] = useState(new Date());

  useEffect(() => {
    const interval = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(interval);
  }, []);

  const alertCount = services.filter(
    (s) => s.status === 'healing' || s.status === 'crashed'
  ).length;
  const formattedTime = time.toLocaleTimeString('en-US', {
    hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit',
  });

  return (
    <div className="neural-core-wrap">
      <div className="neural-core-frame">
        {alertCount > 0 && (
          <div className="nc-alert-badge">🔔 {alertCount} Alert{alertCount > 1 ? 's' : ''}</div>
        )}
        <div className="nc-clock">{formattedTime}</div>

        <div className="nc-stage">
          <svg className="nc-connectors" viewBox="0 0 100 100" preserveAspectRatio="none">
            {nodeConfig.map((n, i) => (
              <path key={i} d={n.pathD} stroke="#00D9FF" strokeWidth="0.5" fill="none" opacity="0.6" />
            ))}
          </svg>

          {/* Central emblem */}
          <div className="nc-emblem">
            <div className="nc-emblem-ring nc-emblem-ring-1"></div>
            <div className="nc-emblem-ring nc-emblem-ring-2"></div>
            <div className="nc-emblem-orbit">
              <span className="nc-orbit-dot nc-orbit-dot-1"></span>
              <span className="nc-orbit-dot nc-orbit-dot-2"></span>
            </div>
            <div className="nc-emblem-core">
              <svg viewBox="0 0 40 40" className="nc-emblem-mark">
                <defs>
                  <linearGradient id="emblemGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#7ee8ff" />
                    <stop offset="100%" stopColor="#B026FF" />
                  </linearGradient>
                </defs>
                <path d="M20 6 L32 32 L24 32 L20 20 L16 32 L8 32 Z" fill="url(#emblemGrad)" />
              </svg>
              
            </div>
            <div className="nc-emblem-beam"></div>
          </div>

          {services.map((service, i) => {
            const corner = nodeConfig[i].pos;
            return (
              <div key={service.id} className={`nc-box nc-box-${corner}`}>
                <div
                  className={`nc-box-ring status-${service.status}`}
                  style={{ color: statusColor[service.status] }}
                >
                  <span className="nc-box-icon">{nodeIcons[service.id]}</span>
                </div>
                <div className="nc-box-label">
                  <div className="nc-box-name">{service.name.toUpperCase()}</div>
                  <div className="nc-box-status" style={{ color: statusColor[service.status] }}>
                    <span className="nc-box-dot" style={{ backgroundColor: statusColor[service.status] }} />
                    {service.status.toUpperCase()}
                  </div>
                </div>
              </div>
            );
          })}

          {/* Floor rings */}
          <div className="nc-floor-rings">
            <div className="nc-floor-ring nc-fr-1"></div>
            <div className="nc-floor-ring nc-fr-2"></div>
            <div className="nc-floor-ring nc-fr-3"></div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default NeuralCore;