import './HudBackground.css';

function HudBackground() {
  return (
    <div className="hud-background">
      <svg viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice" className="hud-svg">
        <defs>
          <linearGradient id="blueGlow" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#00D9FF" />
            <stop offset="100%" stopColor="#1687FF" />
          </linearGradient>
          <linearGradient id="purpleGlow" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#8B2CFF" />
            <stop offset="100%" stopColor="#B026FF" />
          </linearGradient>
          <filter id="glowSoft" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id="glowStrong" x="-150%" y="-150%" width="400%" height="400%">
            <feGaussianBlur stdDeviation="7" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>

        {/* LEFT circuit-style panel lines */}
        <g filter="url(#glowSoft)" fill="none" strokeLinejoin="round">
          <path d="M 0,80 L 60,80 L 60,140 L 120,140 L 120,260 L 90,260 L 90,420" stroke="url(#blueGlow)" strokeWidth="1.5" opacity="0.7" />
          <path d="M 0,200 L 40,200 L 40,320 L 100,320 L 100,560 L 60,560 L 60,780" stroke="url(#purpleGlow)" strokeWidth="1.5" opacity="0.6" />
          <path d="M 20,0 L 20,60 L 160,60 L 160,180 L 220,180 L 220,340" stroke="#00D9FF" strokeWidth="1" opacity="0.5" />
          <path d="M 0,600 L 70,600 L 70,700 L 140,700 L 140,900" stroke="#B026FF" strokeWidth="1" opacity="0.5" />
          <path d="M 200,0 L 200,120 L 260,120 L 260,300" stroke="#8B2CFF" strokeWidth="1" opacity="0.4" />
        </g>

        {/* RIGHT circuit-style panel lines (mirrored) */}
        <g filter="url(#glowSoft)" fill="none" strokeLinejoin="round">
          <path d="M 1920,80 L 1860,80 L 1860,140 L 1800,140 L 1800,260 L 1830,260 L 1830,420" stroke="url(#purpleGlow)" strokeWidth="1.5" opacity="0.7" />
          <path d="M 1920,200 L 1880,200 L 1880,320 L 1820,320 L 1820,560 L 1860,560 L 1860,780" stroke="url(#blueGlow)" strokeWidth="1.5" opacity="0.6" />
          <path d="M 1900,0 L 1900,60 L 1760,60 L 1760,180 L 1700,180 L 1700,340" stroke="#B026FF" strokeWidth="1" opacity="0.5" />
          <path d="M 1920,600 L 1850,600 L 1850,700 L 1780,700 L 1780,900" stroke="#00D9FF" strokeWidth="1" opacity="0.5" />
          <path d="M 1720,0 L 1720,120 L 1660,120 L 1660,300" stroke="#8B2CFF" strokeWidth="1" opacity="0.4" />
        </g>

        {/* small glowing node dots at circuit joints */}
        <g opacity="0.9">
          <circle cx="90" cy="420" r="3" fill="#00D9FF" filter="url(#glowStrong)" />
          <circle cx="60" cy="780" r="3" fill="#B026FF" filter="url(#glowStrong)" />
          <circle cx="1830" cy="420" r="3" fill="#B026FF" filter="url(#glowStrong)" />
          <circle cx="1860" cy="780" r="3" fill="#00D9FF" filter="url(#glowStrong)" />
        </g>

        {/* Floor — horizon + converging perspective grid */}
        <g filter="url(#glowStrong)" opacity="0.85">
          <line x1="0" y1="860" x2="1920" y2="860" stroke="url(#blueGlow)" strokeWidth="2" />
        </g>
        <g filter="url(#glowSoft)" opacity="0.6">
          <line x1="960" y1="860" x2="960" y2="1080" stroke="#00D9FF" strokeWidth="1" />
          <line x1="760" y1="860" x2="600" y2="1080" stroke="#8B2CFF" strokeWidth="1" />
          <line x1="1160" y1="860" x2="1320" y2="1080" stroke="#8B2CFF" strokeWidth="1" />
          <line x1="560" y1="860" x2="280" y2="1080" stroke="#1687FF" strokeWidth="1" />
          <line x1="1360" y1="860" x2="1640" y2="1080" stroke="#1687FF" strokeWidth="1" />
          <line x1="120" y1="900" x2="1800" y2="900" stroke="#B026FF" strokeWidth="1" opacity="0.5" />
          <line x1="220" y1="960" x2="1700" y2="960" stroke="#00D9FF" strokeWidth="1" opacity="0.4" />
          <line x1="340" y1="1030" x2="1580" y2="1030" stroke="#8B2CFF" strokeWidth="1" opacity="0.3" />
        </g>

        {/* Spotlight rings under card */}
        <g filter="url(#glowStrong)">
          <ellipse cx="960" cy="1020" rx="260" ry="20" stroke="#00D9FF" strokeWidth="2" fill="none" opacity="0.8" className="pulse-ring-1" />
          <ellipse cx="960" cy="1045" rx="340" ry="16" stroke="#B026FF" strokeWidth="1.5" fill="none" opacity="0.55" className="pulse-ring-2" />
        </g>
      </svg>
    </div>
  );
}

export default HudBackground;
