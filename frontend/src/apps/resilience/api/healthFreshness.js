// Two 30-second logging intervals allow one missed sample and probe-cycle jitter.
export const HEALTH_STALE_AFTER_MS = 60_000;

export const getHealthFreshness = (reading, now = Date.now()) => {
  if (!reading || typeof reading.timestamp !== 'string' || !reading.status) {
    return 'unknown';
  }

  const observedAt = Date.parse(reading.timestamp);
  if (!Number.isFinite(observedAt) || observedAt > now) return 'unknown';
  if (now - observedAt > HEALTH_STALE_AFTER_MS) return 'stale';
  if (reading.status === 'unknown') return 'unknown';
  return reading.status === 'healthy' ? 'live' : 'unhealthy';
};
