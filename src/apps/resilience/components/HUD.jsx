import { useState, useEffect } from 'react';
import './HUD.css';

const statusColor = {
  healthy: '#3fb950',
  healing: '#d29922',
  crashed: '#f85149',
};

function HUD({ services }) {
  const [time, setTime] = useState(new Date());

  useEffect(() => {
    const interval = setInterval(() => {
      setTime(new Date());
    }, 1000);
    return () => clearInterval(interval);
  }, []);

  const alertCount = services.filter((s) => s.status !== 'healthy').length;

  const formattedTime = time.toLocaleTimeString('en-US', {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

  return (
    <div className="hud-bar">
      <div className="hud-brand">NAACI Resilience</div>

      <div className="hud-pills">
        {services.map((service) => (
          <div key={service.id} className="hud-pill">
            <span
              className="hud-dot"
              style={{ backgroundColor: statusColor[service.status] }}
            />
            {service.name}
          </div>
        ))}
      </div>

      <div className="hud-right">
        {alertCount > 0 && (
          <div className="hud-alert-badge">{alertCount} Alert{alertCount > 1 ? 's' : ''}</div>
        )}
        <div className="hud-clock">{formattedTime}</div>
      </div>
    </div>
  );
}

export default HUD;