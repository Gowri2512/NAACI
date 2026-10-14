import { API_BASE_URL } from '../../../config';
import { strategyInfo } from './bandit';

const SUMMARY_URL = `${API_BASE_URL}/resilience/summary`;
const BREAK_URL = `${API_BASE_URL}/resilience/break`;

// ---------- Healing summary ----------
export const fetchSummary = async () => {
  const response = await fetch(SUMMARY_URL);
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
  strategies: (Array.isArray(data.by_strategy) ? data.by_strategy : []).map((s) => {
    const info = strategyInfo(s.strategy);
    return {
      key: s.strategy,
      label: info.label,
      color: info.color,
      count: Number(s.count ?? 0),
      avgRecovery: toNumberOrNull(s.avg_recovery_seconds),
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

// Asks the backend to crash one service. No login needed.
// -> { target, nextAllowedIn }
export const triggerBreak = async () => {
  let response;
  try {
    response = await fetch(BREAK_URL, { method: 'POST' });
  } catch {
    throw new BreakError('Could not reach the server.');
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    // the reply had no readable body
  }

  // 429 = still cooling down from the last crash
  if (response.status === 429) {
    const wait = Number(
      data?.retry_after_seconds ??
        data?.detail?.retry_after_seconds ??
        response.headers.get('Retry-After') ??
        45
    );
    const seconds = Math.max(1, Math.ceil(wait));
    return Promise.reject(
      new BreakError(`Cooling down. Try again in ${seconds} seconds.`, seconds)
    );
  }

  if (!response.ok) {
    const detail = typeof data?.detail === 'string' ? data.detail : '';
    throw new BreakError(detail || `The server returned ${response.status}.`);
  }

  return {
    target: data?.target ?? 'a service',
    nextAllowedIn: Number(data?.next_allowed_in_seconds ?? 45),
  };
};