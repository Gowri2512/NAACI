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
            color="#d29922"
            unit="ms"
          />
        </ScrollReveal>
        <ScrollReveal delay={200}>
          <LatencyGraph
            data={mockRecoveryHistory}
            title="Recovery Time"
            dataKey="recoveryTime"
            color="#3fb950"
            unit="s"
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