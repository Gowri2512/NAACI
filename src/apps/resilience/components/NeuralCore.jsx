import './NeuralCore.css';

const nodePositions = [
  { x: 150, y: 80 },
  { x: 350, y: 80 },
  { x: 150, y: 220 },
  { x: 350, y: 220 },
];

const statusColor = {
  healthy: '#3fb950',
  healing: '#d29922',
  crashed: '#f85149',
};

function NeuralCore({ services }) {
  return (
    <div className="neural-core-container">
      <svg viewBox="0 0 500 300" className="neural-core-svg">
        <defs>
          <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="6" result="coloredBlur" />
            <feMerge>
              <feMergeNode in="coloredBlur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Connecting lines between all nodes */}
        {nodePositions.map((pos, i) =>
          nodePositions.slice(i + 1).map((pos2, j) => (
            <line
              key={`${i}-${j}`}
              x1={pos.x}
              y1={pos.y}
              x2={pos2.x}
              y2={pos2.y}
              stroke="#30363d"
              strokeWidth="1.5"
            />
          ))
        )}

        {/* Service nodes */}
        {services.map((service, index) => {
          const pos = nodePositions[index];
          const color = statusColor[service.status] || '#8b949e';
          const isHealing = service.status === 'healing';

          return (
            <g key={service.id}>
              <circle
                cx={pos.x}
                cy={pos.y}
                r="28"
                fill={color}
                filter="url(#glow)"
                className={isHealing ? 'pulse' : ''}
                opacity="0.9"
              />
              <circle cx={pos.x} cy={pos.y} r="28" fill="none" stroke={color} strokeWidth="2" />
              <text
                x={pos.x}
                y={pos.y + 50}
                textAnchor="middle"
                className="node-label"
              >
                {service.name}
              </text>
              <text
                x={pos.x}
                y={pos.y + 66}
                textAnchor="middle"
                className="node-status"
                fill={color}
              >
                {service.status}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default NeuralCore;