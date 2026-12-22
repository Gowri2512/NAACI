import { API_BASE_URL } from '../../../config';
import { getHealthFreshness } from './healthFreshness';

const EVENTS_URL = `${API_BASE_URL}/resilience/events?limit=100`;
const HEALTH_URL = `${API_BASE_URL}/resilience/health?points=60`;

// The 4 services, in the order the dashboard shows them.
// "keys" are the names the API might use for each service.
const SERVICE_LIST = [
  { id: 'auth-service', name: 'Auth Service', keys: ['auth_service'] },
  { id: 'data-service', name: 'Data Service', keys: ['data_service'] },
  { id: 'user-service', name: 'User Service', keys: ['user_service'] },
  { id: 'gateway-service', name: 'API Gateway', keys: ['api_gateway', 'gateway_service', 'gateway'] },
];

const STRATEGY_LABELS = {
  RESTART: 'Restart',
  STOP_START: 'Stop & Start',
  RECREATE: 'Recreate',
};

// Which event type puts a service into which status
const STATUS_BY_EVENT = {
  heal_success: 'healthy',
  heal_attempt: 'healing',
  crash_triggered: 'crashed',
  crash_succeeded: 'crashed',
  chaos_triggered: 'crashed',
  simulated_failure: 'crashed',
  failure_detected: 'crashed',
  heal_failed: 'crashed',
  recovery_detected: 'healthy',
};

const normalize = (name) => String(name || '').toLowerCase().replace(/-/g, '_');

const findService = (serviceName) =>
  SERVICE_LIST.find((svc) => svc.keys.includes(normalize(serviceName)));

const displayName = (serviceName) => {
  const svc = findService(serviceName);
  return svc ? svc.name : serviceName;
};

const strategyLabel = (strategy) => STRATEGY_LABELS[strategy] || strategy;

const formatTime = (timestamp) =>
  timestamp && !Number.isNaN(new Date(timestamp).getTime())
    ? new Date(timestamp).toLocaleTimeString([], { hour12: false })
    : '—';

const numericLatency = (latency) =>
  latency != null && Number.isFinite(Number(latency)) ? Number(latency) : null;

const requestIdFromDetail = (detail) => {
  const match = /(?:^|[\s;])request_id=([a-f0-9]{32})(?:\b|$)/i.exec(String(detail || ''));
  return match ? match[1] : null;
};

const newestFirst = (events) =>
  [...events].sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));

// API status -> 3 simple states for the monitoring cards
const healthState = (status) => {
  if (status === 'healthy') return 'healthy';
  if (!status || status === 'unknown') return 'unknown';
  return 'down'; // unhealthy, timeout, unreachable, error
};

// Finds one service's monitoring readings: the newest one, plus the whole history
const findReadings = (health, svc) => {
  if (!health) return { latest: null, readings: [] };
  const history = health.history || {};
  const historyKey = Object.keys(history).find((key) =>
    svc.keys.includes(normalize(key))
  );
  const readings = historyKey ? history[historyKey] || [] : [];
  const now = (health.services || []).find((c) =>
    svc.keys.includes(normalize(c.service_name))
  );
  const latest = now || readings[readings.length - 1] || null;
  return { latest, readings };
};

// ---------- Fetch ----------
export const fetchResilienceEvents = async (signal) => {
  const response = await fetch(EVENTS_URL, { signal });
  if (!response.ok) throw new Error(`Resilience API returned ${response.status}`);
  const data = await response.json();
  if (!Array.isArray(data)) throw new Error('Unexpected response from resilience API');
  return data;
};

export const fetchHealth = async (signal) => {
  const response = await fetch(HEALTH_URL, { signal });
  if (!response.ok) throw new Error(`Health API returned ${response.status}`);
  const data = await response.json();
  if (!data || typeof data !== 'object' || !data.history) {
    throw new Error('Unexpected response from health API');
  }
  return data;
};

// ---------- Converters: healing events ----------

// -> [{ id, name, status }]  (status: healthy / healing / crashed)
// Starts from the latest healing event. If a monitoring check is NEWER than
// that event, the check decides instead (so a missing "healed" event can't
// leave a service stuck on "healing").
export const buildServices = (events, health = null, now = Date.now()) => {
  const sorted = newestFirst(events);

  return SERVICE_LIST.map((svc) => {
    const latestEvent = sorted.find(
      (e) => svc.keys.includes(normalize(e.service_name)) && STATUS_BY_EVENT[e.event_type]
    );
    let status = latestEvent ? STATUS_BY_EVENT[latestEvent.event_type] : 'unknown';

    const { latest } = findReadings(health, svc);
    const freshness = getHealthFreshness(latest, now);
    if (freshness === 'live' || freshness === 'unhealthy') {
      const checkIsNewer =
        !latestEvent || new Date(latest.timestamp) > new Date(latestEvent.timestamp);

      if (checkIsNewer) {
        const state = healthState(latest.status);
        if (state === 'healthy') {
          status = 'healthy';
        } else if (state === 'down' && status !== 'healing') {
          status = 'crashed';
        }
      }
    } else {
      status = 'unknown';
    }

    return { id: svc.id, name: svc.name, status };
  });
};

// -> [{ id, time, message, level }]  (level: error / warning / info), newest first

export const buildEventLog = (events, limit = 30) =>
  newestFirst(events)
    .slice(0, limit)
    .map((e) => {
      const name = displayName(e.service_name);
      const strategy = strategyLabel(e.strategy);
      const requestId = String(e.event_type || '').startsWith('crash_')
        ? requestIdFromDetail(e.detail)
        : null;
      let message = e.detail || e.event_type;
      let level = 'info';

      switch (e.event_type) {
        case 'crash_triggered':
        case 'simulated_failure':
          message = `Simulated failure triggered for ${name}`;
          level = 'error';
          break;

        case 'crash_accepted':
          message = `Crash request accepted for ${name}; awaiting Docker result`;
          level = 'warning';
          break;

        case 'crash_started':
          message = `Controller is terminating the process for ${name}`;
          level = 'warning';
          break;

        case 'crash_succeeded':
          message = `Docker confirmed process termination for ${name}`;
          level = 'error';
          break;

        case 'crash_failed':
          message = `Docker termination failed for ${name}`;
          level = 'error';
          break;

        case 'chaos_requested':
          message = `Manual real failure requested for ${name}`;
          level = 'warning';
          break;

        case 'chaos_started':
          message = `Controller is triggering a real process failure for ${name}`;
          level = 'warning';
          break;

        case 'chaos_triggered':
          message = `Real process failure triggered for ${name}`;
          level = 'error';
          break;

        case 'chaos_failed':
          message = `Could not trigger a real failure for ${name}`;
          level = 'warning';
          break;

        case 'chaos_skipped':
          message = `Failure test skipped for ${name}`;
          level = 'warning';
          break;

        case 'failure_detected':
          message = `Monitor detected failure in ${name}`;
          level = 'error';
          break;

        case 'strategy_selected':
          message = `Bandit selected ${strategy} for ${name}`;
          level = 'info';
          break;

        case 'monitor_started':
          message = 'Independent health monitor started';
          level = 'info';
          break;

        case 'monitor_info':
          message = e.detail || 'Monitor information';
          level = 'info';
          break;

        case 'recovery_detected':
          message = `Monitor confirmed recovery of ${name}`;
          level = 'info';
          break;

        case 'heal_attempt':
          message = `Initiating self-healing for ${name} via ${strategy}`;
          level = 'warning';
          break;

        case 'heal_success':
          message = `${name} healed via ${strategy} in ${e.recovery_time_seconds}s`;
          level = 'info';
          break;

        case 'heal_failed':
          message = `Healing failed for ${name} (${strategy})`;
          level = 'error';
          break;

        case 'crash_missed':
          message = `Simulation attempt on ${name} was missed`;
          level = 'warning';
          break;

        case 'crash_indeterminate':
          message = `Simulation outcome unknown for ${name}`;
          level = 'warning';
          break;

        default:
          message = e.detail || e.event_type;
          break;
      }

      if (requestId) message += ` · Operation ID: ${requestId}`;

      return {
        id: e.id,
        time: formatTime(e.timestamp),
        message,
        level,
        requestId,
      };
    });


// -> [{ time, recoveryTime }], oldest first
export const buildRecoveryHistory = (events, limit = 12) =>
  newestFirst(events)
    .filter((e) => e.event_type === 'heal_success' && e.recovery_time_seconds != null)
    .reverse()
    .slice(-limit)
    .map((e) => ({
      time: formatTime(e.timestamp),
      recoveryTime: Number(Number(e.recovery_time_seconds).toFixed(1)),
    }));

// -> [{ strategy, score }]  (score 0 to 1, best first)
// score = success rate x (fastest average time / this strategy's average time)
export const buildStrategyScores = (events) => {
  const stats = {};

  events.forEach((e) => {
    if (!e.strategy) return;
    if (!stats[e.strategy]) stats[e.strategy] = { success: 0, failed: 0, totalTime: 0 };
    const s = stats[e.strategy];

    if (e.event_type === 'heal_success' && e.recovery_time_seconds != null) {
      s.success += 1;
      s.totalTime += Number(e.recovery_time_seconds);
    } else if (e.event_type === 'heal_failed') {
      s.failed += 1;
    }
  });

  const rows = Object.entries(stats)
    .filter(([, s]) => s.success + s.failed > 0)
    .map(([strategy, s]) => ({
      strategy,
      avgTime: s.success > 0 ? s.totalTime / s.success : null,
      successRate: s.success / (s.success + s.failed),
    }));

  const averages = rows.filter((r) => r.avgTime !== null).map((r) => r.avgTime);
  if (averages.length === 0) return [];
  const fastest = Math.min(...averages);

  return rows
    .map((r) => {
      const speed = r.avgTime ? fastest / r.avgTime : 0;
      const score = Math.max(0, Math.min(1, r.successRate * speed));
      return { strategy: strategyLabel(r.strategy), score: Number(score.toFixed(2)) };
    })
    .sort((a, b) => b.score - a.score);
};

// ---------- Converters: monitoring (Phase 2) ----------

// -> one card per service:
// { id, name, state, rawStatus, latency, checkedAt, points: [{ time, latency }] }
// A latency of null means "no response", and shows as a gap in the line.
export const buildHealthCards = (health, now = Date.now()) =>
  SERVICE_LIST.map((svc) => {
    const { latest, readings } = findReadings(health, svc);
    const freshness = getHealthFreshness(latest, now);
    const state = {
      live: 'healthy',
      unhealthy: 'down',
      stale: 'stale',
      unknown: 'unknown',
    }[freshness];

    return {
      id: svc.id,
      name: svc.name,
      state,
      freshness,
      rawStatus: latest ? latest.status : 'unknown',
      latency: freshness === 'live' || freshness === 'unhealthy'
        ? numericLatency(latest.latency_ms)
        : null,
      lastKnownLatency: latest ? numericLatency(latest.latency_ms) : null,
      checkedAt: latest && latest.timestamp
        ? new Date(latest.timestamp).toLocaleString()
        : null,
      points: readings.map((r) => ({
        time: formatTime(r.timestamp),
        latency: numericLatency(r.latency_ms),
      })),
    };
  });

// -> [{ time, latency }]: the average latency of all services, one point per minute
export const buildLatencySeries = (health) => {
  const history = health.history || {};
  const buckets = {};

  Object.values(history).forEach((readings) => {
    (readings || []).forEach((reading) => {
      const latency = numericLatency(reading.latency_ms);
      if (latency == null || !reading.timestamp) return;
      const minute = new Date(reading.timestamp);
      if (Number.isNaN(minute.getTime())) return;
      minute.setSeconds(0, 0);
      const key = minute.getTime();
      if (!buckets[key]) buckets[key] = { total: 0, count: 0 };
      buckets[key].total += latency;
      buckets[key].count += 1;
    });
  });

  return Object.keys(buckets)
    .map(Number)
    .sort((a, b) => a - b)
    .map((key) => ({
      time: new Date(key).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }),
      latency: Number((buckets[key].total / buckets[key].count).toFixed(2)),
    }));
};