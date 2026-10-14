import { useState, useEffect, useMemo } from 'react';
import {
  fetchResilienceEvents,
  fetchHealth,
  buildServices,
  buildEventLog,
  buildRecoveryHistory,
  buildHealthCards,
  buildLatencySeries,
} from '../api/resilience';
import { fetchBandit, buildBanditScores } from '../api/bandit';
import { fetchSummary, buildSummary } from '../api/chaos';
import HUD from '../components/HUD';
import NeuralCore from '../components/NeuralCore';
import ThoughtStream from '../components/ThoughtStream';
import LatencyGraph from '../components/LatencyGraph';
import StrategyEngine from '../components/StrategyEngine';
import ServiceHealthPanel from '../components/ServiceHealthPanel';
import BanditPanel from '../components/BanditPanel';
import SummaryPanel from '../components/SummaryPanel';
import ChaosPanel from '../components/ChaosPanel';
import ScrollReveal from '../../../shared/components/ScrollReveal';
import PageLink from '../../../shared/components/PageLink';
import './ResilienceDashboard.css';

const REFRESH_MS = 5000; // events and health: every 5 seconds
const SLOW_REFRESH_MS = 10000; // bandit and summary: every 10 seconds

// Small helper for status messages
function PanelMessage({ children }) {
  return (
    <p style={{ color: '#5a7ba8', fontSize: '14px', padding: '0 32px' }}>{children}</p>
  );
}

function ResilienceDashboard() {
  const [rawEvents, setRawEvents] = useState([]);
  const [health, setHealth] = useState(null);
  const [bandit, setBandit] = useState(null);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);

  // The crash button only appears when the address ends in ?demo=1
  const showDemoControls =
    new URLSearchParams(window.location.search).get('demo') === '1';

  // Events and health: fetch once, then every 5 seconds
  useEffect(() => {
    let cancelled = false;

    const load = async () => {
      // Two requests at once. If one fails, the other still works.
      const [eventsResult, healthResult] = await Promise.allSettled([
        fetchResilienceEvents(),
        fetchHealth(),
      ]);
      if (cancelled) return;

      if (eventsResult.status === 'fulfilled') setRawEvents(eventsResult.value);
      if (healthResult.status === 'fulfilled') setHealth(healthResult.value);

      setOffline(eventsResult.status === 'rejected');
      setLoading(false);
    };

    load();
    const interval = setInterval(load, REFRESH_MS);

    // Cleanup: stop the timer when the user leaves the page
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  // Bandit data: its own timer, every 10 seconds
  useEffect(() => {
    let cancelled = false;

    const loadBandit = async () => {
      try {
        const data = await fetchBandit();
        if (!cancelled) setBandit(data);
      } catch (err) {
        // keep showing the last data we got
      }
    };

    loadBandit();
    const interval = setInterval(loadBandit, SLOW_REFRESH_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  // Healing summary: its own timer, every 10 seconds
  useEffect(() => {
    let cancelled = false;

    const loadSummary = async () => {
      try {
        const data = await fetchSummary();
        if (!cancelled) setSummary(buildSummary(data));
      } catch (err) {
        // not available (yet): the summary panel simply stays hidden
      }
    };

    loadSummary();
    const interval = setInterval(loadSummary, SLOW_REFRESH_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  // Turn the raw API data into the shapes the components expect
  // (service status uses BOTH healing events and monitoring checks)
  const services = useMemo(() => buildServices(rawEvents, health), [rawEvents, health]);
  const eventLog = useMemo(() => buildEventLog(rawEvents), [rawEvents]);
  const recoveryHistory = useMemo(() => buildRecoveryHistory(rawEvents), [rawEvents]);
  const healthCards = useMemo(() => (health ? buildHealthCards(health) : []), [health]);
  const latencySeries = useMemo(() => (health ? buildLatencySeries(health) : []), [health]);
  const banditScores = useMemo(() => (bandit ? buildBanditScores(bandit) : []), [bandit]);

  const healthRatio = useMemo(() => {
    const healthyCount = services.filter((s) => s.status === 'healthy').length;
    return healthyCount / services.length;
  }, [services]);

  const auraColor = healthRatio >= 0.75 ? '#3fb950' : healthRatio >= 0.4 ? '#d29922' : '#f85149';

  // (Early returns must come AFTER all the hooks above)
  if (loading) {
    return (
      <div className="resilience-page">
        <PageLink to="/dashboard" align="left" flush>← Go to Dashboard</PageLink>
        <PanelMessage>Connecting to the resilience feed...</PanelMessage>
      </div>
    );
  }

  if (offline && rawEvents.length === 0) {
    return (
      <div className="resilience-page">
        <PageLink to="/dashboard" align="left" flush>← Go to Dashboard</PageLink>
        <PanelMessage>Could not reach the resilience feed. Retrying every 5 seconds...</PanelMessage>
      </div>
    );
  }

  return (
    <div className="resilience-page">
      <div
        className="system-aura"
        style={{ background: `radial-gradient(circle at 50% 0%, ${auraColor}22, transparent 60%)` }}
      />

      <PageLink to="/dashboard" align="left" flush>← Go to Dashboard</PageLink>

      {offline && (
        <PanelMessage>Live feed unreachable. Showing the last data received.</PanelMessage>
      )}

      <HUD services={services} />

      {showDemoControls && <ChaosPanel />}

      <ScrollReveal>
        <NeuralCore services={services} />
      </ScrollReveal>

      <ScrollReveal delay={50}>
        <ServiceHealthPanel cards={healthCards} />
      </ScrollReveal>

      <ScrollReveal delay={100}>
        <ThoughtStream events={eventLog} />
      </ScrollReveal>

      <div className="resilience-grid-2col">
        <ScrollReveal delay={150}>
          {latencySeries.length > 0 ? (
            <LatencyGraph
              data={latencySeries}
              title="Latency (average of all services)"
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
          ) : (
            <PanelMessage>Waiting for monitor data...</PanelMessage>
          )}
        </ScrollReveal>
        <ScrollReveal delay={200}>
          {recoveryHistory.length > 0 ? (
            <LatencyGraph
              data={recoveryHistory}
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
          ) : (
            <PanelMessage>No completed heals yet.</PanelMessage>
          )}
        </ScrollReveal>
      </div>

      <ScrollReveal delay={250}>
        {banditScores.length > 0 ? (
          <StrategyEngine scores={banditScores} />
        ) : (
          <PanelMessage>Waiting for bandit data...</PanelMessage>
        )}
      </ScrollReveal>

      <ScrollReveal delay={275}>
        <SummaryPanel summary={summary} />
      </ScrollReveal>

      <ScrollReveal delay={300}>
        <BanditPanel data={bandit} />
      </ScrollReveal>
    </div>
  );
}

export default ResilienceDashboard;