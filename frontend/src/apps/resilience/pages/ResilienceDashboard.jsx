import { useMemo } from 'react';
import {
  mockServiceStatus,
  mockEvents,
  mockLatencyHistory,
  mockStrategyScores,
  mockRecoveryHistory,
} from '../api/mockData';
import HUD from '../components/HUD';
import NeuralCore from '../components/NeuralCore';
import ThoughtStream from '../components/ThoughtStream';
import LatencyGraph from '../components/LatencyGraph';
import StrategyEngine from '../components/StrategyEngine';
import ScrollReveal from '../../../shared/components/ScrollReveal';
import './ResilienceDashboard.css';

function ResilienceDashboard() {
  const healthRatio = useMemo(() => {
    const healthyCount = mockServiceStatus.filter((s) => s.status === 'healthy').length;
    return healthyCount / mockServiceStatus.length;
  }, []);

  const auraColor = healthRatio >= 0.75 ? '#3fb950' : healthRatio >= 0.4 ? '#d29922' : '#f85149';

  return (
    <div className="resilience-page">
      <div
        className="system-aura"
        style={{ background: `radial-gradient(circle at 50% 0%, ${auraColor}22, transparent 60%)` }}
      />

      <HUD services={mockServiceStatus} />

      <ScrollReveal>
        <NeuralCore services={mockServiceStatus} />
      </ScrollReveal>

      <ScrollReveal delay={100}>
        <ThoughtStream events={mockEvents} />
      </ScrollReveal>

      <div className="resilience-grid-2col">
        <ScrollReveal delay={150}>
          <LatencyGraph
            data={mockLatencyHistory}
            title="Latency"
            dataKey="latency"
            color="#eab308"
            unit="ms"
            icon={
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="18" height="18">
                <path d="M3 17l5-5 4 4 8-8" />
                <path d="M14 8h6v6" />
              </svg>
            }
          />
        </ScrollReveal>
        <ScrollReveal delay={200}>
          <LatencyGraph
            data={mockRecoveryHistory}
            title="Recovery Time"
            dataKey="recoveryTime"
            color="#22c55e"
            unit="s"
            icon={
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="18" height="18">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 3" />
              </svg>
            }
          />
        </ScrollReveal>
      </div>

      <ScrollReveal delay={250}>
        <StrategyEngine scores={mockStrategyScores} />
      </ScrollReveal>
    </div>
  );
}

export default ResilienceDashboard;