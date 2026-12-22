import { API_BASE_URL } from '../../../config';
import { strategyInfo } from './bandit';

const SUMMARY_URL = `${API_BASE_URL}/resilience/summary`;
const REAL_FAILURE_URL = `${API_BASE_URL}/resilience/crash`;

// ---------- Healing summary ----------
export const fetchSummary = async (signal) => {
  const response = await fetch(SUMMARY_URL, { signal });
  if (!response.ok) throw new Error(`Summary API returned ${response.status}`);
  const data = await response.json();
  if (!data || typeof data !== 'object') {
    throw new Error('Unexpected response from summary API');
  }
  return data;
};

const toNumberOrNull = (value) => (value != null ? Number(value) : null);

// -> { totalHeals, failedHeals, avgRecovery, strategies: [{ key, label, color, count, avgRecovery }] }
export const buildSummary = (data) => ({
  totalHeals: Number(data.total_heals ?? 0),
  failedHeals: Number(data.failed_heals ?? 0),
  avgRecovery: toNumberOrNull(data.avg_recovery_seconds),
  avgHealingDuration: toNumberOrNull(data.avg_healing_duration_seconds),
  strategies: (Array.isArray(data.by_strategy) ? data.by_strategy : []).map((s) => {
    const info = strategyInfo(s.strategy);
    return {
      key: s.strategy,
      label: info.label,
      color: info.color,
      count: Number(s.count ?? 0),
      avgRecovery: toNumberOrNull(s.avg_recovery_seconds),
      avgHealingDuration: toNumberOrNull(s.avg_healing_duration_seconds),
    };
  }),
});

// ---------- Crash button ----------

// An error whose message is safe to show to the user.
// retryAfter is the number of seconds to wait (only set during a cooldown).
export class BreakError extends Error {
  constructor(message, retryAfter = null) {
    super(message);
    this.name = 'BreakError';
    this.retryAfter = retryAfter;
  }
}

const parseCooldown = (...values) => {
  for (const value of values) {
    if (value == null || value === '') continue;
    const seconds = Number(value);
    if (Number.isFinite(seconds) && seconds > 0) return Math.ceil(seconds);
  }
  return 45;
};

// Requests a controlled local service failure. An authorized operator login is required.
// -> { target, requestId, nextAllowedIn }
export const triggerBreak = async () => {
  let response;
  try {
    const token = localStorage.getItem('token');
    response = await fetch(REAL_FAILURE_URL, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch {
    throw new BreakError(
      'Request outcome is unknown. Check the Thought Stream before trying again.',
      45
    );
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    // the reply had no readable body
  }

  // 429 = still cooling down from the last crash
  if (response.status === 429) {
    const seconds = parseCooldown(
      data?.next_allowed_in_seconds,
      data?.retry_after_seconds,
      data?.detail?.retry_after_seconds,
      response.headers.get('Retry-After')
    );
    return Promise.reject(
      new BreakError(`Cooling down. Try again in ${seconds} seconds.`, seconds)
    );
  }

  if (!response.ok) {
    const detail = typeof data?.detail === 'string' ? data.detail : '';
    throw new BreakError(detail || `The server returned ${response.status}.`);
  }

  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new BreakError('The server returned an invalid failure response.');
  }

  if (data.status !== 'crash_accepted') {
    throw new BreakError('The host controller did not accept the crash request.');
  }

  const target = typeof data.target === 'string' ? data.target.trim() : '';
  const requestId = typeof data.request_id === 'string' ? data.request_id.trim() : '';
  if (!target || !requestId) {
    throw new BreakError('The server returned an invalid crash-acceptance response.');
  }

  return {
    target,
    requestId,
    nextAllowedIn: parseCooldown(data.next_allowed_in_seconds),
  };
};