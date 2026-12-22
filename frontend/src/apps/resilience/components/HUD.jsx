import { useState, useEffect } from 'react';
import './HUD.css';

const statusColor = {
  healthy: '#22c55e',
  healing: '#eab308',
  crashed: '#ef4444',
  unknown: '#5a7ba8',
};

const serviceIcons = {
  'auth-service': (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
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
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20c0-4 4-6 8-6s8 2 8 6" />
    </svg>
  ),
  'gateway-service': (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="12" cy="12" r="2" />
      <path d="M12 2v4M12 18v4M2 12h4M18 12h4" />
      <path d="M5 5l2.5 2.5M16.5 16.5L19 19M19 5l-2.5 2.5M7.5 16.5L5 19" />
    </svg>
  ),
};

function HUD({ services }) {
  const [time, setTime] = useState(new Date());

  useEffect(() => {
    const interval = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(interval);
  }, []);

  const formattedTime = time.toLocaleTimeString('en-US', {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

  return (
    <div className="hud-bar-wrap">
      <div className="hud-bar">
        <div className="hud-left">
          <svg className="hud-menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="3" y1="6" x2="21" y2="6" />
            <line x1="3" y1="12" x2="21" y2="12" />
            <line x1="3" y1="18" x2="21" y2="18" />
          </svg>

          <svg className="hud-logo-mark" viewBox="0 0 40 40" fill="none">
            <path d="M20 4 L34 32 L24 32 L20 22 L16 32 L6 32 Z" fill="url(#logoGrad)" />
            <defs>
              <linearGradient id="logoGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#00D9FF" />
                <stop offset="100%" stopColor="#B026FF" />
              </linearGradient>
            </defs>
          </svg>

          <span className="hud-brand">Zyphora Trade Market</span>
        </div>

        <div className="hud-divider" />

        <div className="hud-pills">
          {services.map((service) => (
            <div key={service.id} className={`hud-pill status-${service.status}`}>
              <span
                className="hud-service-icon"
                style={{ color: statusColor[service.status] }}
              >
                {serviceIcons[service.id]}
              </span>
              {service.name}
              <span
                className="hud-status-dot"
                style={{ backgroundColor: statusColor[service.status] }}
              />
            </div>
          ))}
        </div>

        <div className="hud-clock">{formattedTime}</div>
      </div>
    </div>
  );
}

export default HUD;