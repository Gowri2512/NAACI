import assert from 'node:assert/strict';
import test from 'node:test';
import {
  getHealthFreshness,
  HEALTH_STALE_AFTER_MS,
} from '../src/apps/resilience/api/healthFreshness.js';

const readingAt = (timestamp, status = 'healthy') => ({
  timestamp: new Date(timestamp).toISOString(),
  status,
});

test('fresh healthy and unhealthy readings have distinct states', () => {
  const now = Date.parse('2026-12-22T17:00:00.000Z');

  assert.equal(getHealthFreshness(readingAt(now - 1_000), now), 'live');
  assert.equal(
    getHealthFreshness(readingAt(now - 1_000, 'unhealthy'), now),
    'unhealthy'
  );
});

test('healthy readings become stale after two logging intervals', () => {
  const now = Date.parse('2026-12-22T17:00:00.000Z');

  assert.equal(
    getHealthFreshness(readingAt(now - HEALTH_STALE_AFTER_MS), now),
    'live'
  );
  assert.equal(
    getHealthFreshness(readingAt(now - HEALTH_STALE_AFTER_MS - 1), now),
    'stale'
  );
});

test('missing, invalid, unknown, and future readings are unknown', () => {
  const now = Date.parse('2026-12-22T17:00:00.000Z');

  assert.equal(getHealthFreshness(null, now), 'unknown');
  assert.equal(getHealthFreshness({ status: 'healthy' }, now), 'unknown');
  assert.equal(
    getHealthFreshness({ timestamp: 'not-a-date', status: 'healthy' }, now),
    'unknown'
  );
  assert.equal(
    getHealthFreshness(readingAt(now, 'unknown'), now),
    'unknown'
  );
  assert.equal(
    getHealthFreshness(readingAt(now + 1_000), now),
    'unknown'
  );
});
