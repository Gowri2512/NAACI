const BASE_URL = 'https://api-gateway.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io';
const EVENTS_URL = `${BASE_URL}/resilience/events?limit=100`;
const HEALTH_URL = `${BASE_URL}/resilience/health?points=60`;

// The 4 services, in the order the dashboard shows them.
// "keys" are the names the API might use for each service.
const SERVICE_LIST = [
  { id: 'auth-service', name: 'Auth Service', keys: ['auth_service'] },
  { id: 'data-service', name: 'Data Service', keys: ['data_service'] },
  { id: 'user-service', name: 'User Service', keys: ['user_service'] },
  { id: 'gateway-service', name: 'Gateway', keys: ['api_gateway', 'gateway_service', 'gateway'] },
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
  heal_failed: 'crashed',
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
  new Date(timestamp).toLocaleTimeString([], { hour12: false });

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
export const fetchResilienceEvents = async () => {
  const response = await fetch(EVENTS_URL);
  if (!response.ok) throw new Error(`Resilience API returned ${response.status}`);
  const data = await response.json();
  if (!Array.isArray(data)) throw new Error('Unexpected response from resilience API');
  return data;
};

export const fetchHealth = async () => {
  const response = await fetch(HEALTH_URL);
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
export const buildServices = (events, health = null) => {
  const sorted = newestFirst(events);

  return SERVICE_LIST.map((svc) => {
    const latestEvent = sorted.find(
      (e) => svc.keys.includes(normalize(e.service_name)) && STATUS_BY_EVENT[e.event_type]
    );
    let status = latestEvent ? STATUS_BY_EVENT[latestEvent.event_type] : 'healthy';

    const { latest } = findReadings(health, svc);
    if (latest && latest.timestamp) {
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
    }

    return { id: svc.id, name: svc.name, status };
  });
};

// -> [{ id, time, message, level }]  (level: error / warning / info), newest first
export const buildEventLog = (events, limit = 15) =>
  newestFirst(events)
    .slice(0, limit)
    .map((e) => {
      const name = displayName(e.service_name);
      const strategy = strategyLabel(e.strategy);
      let message = e.event_type;
      let level = 'info';

      switch (e.event_type) {
        case 'crash_triggered':
          message = `${name} crash detected`;
          level = 'error';
          break;
        case 'crash_missed':
          message = `Crash attempt on ${name} missed (load balancer)`;
          level = 'warning';
          break;
        case 'crash_indeterminate':
          message = `Crash outcome unknown for ${name}`;
          level = 'warning';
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
        default:
          break;
      }

      return { id: e.id, time: formatTime(e.timestamp), message, level };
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
export const buildHealthCards = (health) =>
  SERVICE_LIST.map((svc) => {
    const { latest, readings } = findReadings(health, svc);

    return {
      id: svc.id,
      name: svc.name,
      state: latest ? healthState(latest.status) : 'unknown',
      rawStatus: latest ? latest.status : 'unknown',
      latency: latest && latest.latency_ms != null ? latest.latency_ms : null,
      checkedAt: latest ? formatTime(latest.timestamp) : null,
      points: readings.map((r) => ({
        time: formatTime(r.timestamp),
        latency: r.latency_ms,
      })),
    };
  });

// -> [{ time, latency }]: the average latency of all services, one point per minute
export const buildLatencySeries = (health) => {
  const history = health.history || {};
  const buckets = {};

  Object.values(history).forEach((readings) => {
    (readings || []).forEach((reading) => {
      if (reading.latency_ms == null) return; // skip "no response" readings
      const minute = new Date(reading.timestamp);
      minute.setSeconds(0, 0);
      const key = minute.getTime();
      if (!buckets[key]) buckets[key] = { total: 0, count: 0 };
      buckets[key].total += Number(reading.latency_ms);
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
      latency: Math.round(buckets[key].total / buckets[key].count),
    }));
};