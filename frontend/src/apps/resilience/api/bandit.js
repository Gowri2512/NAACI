import { API_BASE_URL } from '../../../config';

const BANDIT_URL = `${API_BASE_URL}/resilience/bandit?history_limit=300`;

// Name and colour for each strategy
export const STRATEGY_STYLE = {
  RESTART: { label: 'Restart', color: '#00D9FF' },
  RECREATE: { label: 'Recreate', color: '#B026FF' },
  STOP_START: { label: 'Stop & Start', color: '#eab308' },
};

export const strategyInfo = (strategy) =>
  STRATEGY_STYLE[strategy] || { label: strategy, color: '#5a7ba8' };

const formatTime = (timestamp) =>
  new Date(timestamp).toLocaleTimeString([], { hour12: false });

// ---------- Fetch ----------
export const fetchBandit = async (signal) => {
  const response = await fetch(BANDIT_URL, { signal });
  if (!response.ok) throw new Error(`Bandit API returned ${response.status}`);
  const data = await response.json();
  if (!data || !Array.isArray(data.strategies)) {
    throw new Error('Unexpected response from bandit API');
  }
  return data;
};

// ---------- Converters ----------

// -> [{ strategy, score }] for the Strategy Engine bars (best first).
// The bars expect a number from 0 to 1, so the value is kept inside that range.
export const buildBanditScores = (data) =>
  data.strategies
    .filter((s) => s.score != null)
    .map((s) => ({
      strategy: strategyInfo(s.strategy).label,
      score: Math.max(0, Math.min(1, Number(s.score))),
    }))
    .sort((a, b) => b.score - a.score);

// -> one card per strategy
export const buildStrategyCards = (data) =>
  data.strategies.map((s) => {
    const info = strategyInfo(s.strategy);
    return {
      key: s.strategy,
      label: info.label,
      color: info.color,
      bonus: s.confidence_bonus != null ? Number(s.confidence_bonus) : null,
      score: s.score != null ? Number(s.score) : null,
      uses: s.uses ?? 0,
      picked: s.times_picked ?? 0,
      explored: s.times_explored ?? 0,
    };
  });

// -> { keys, rows } for the confidence-over-time line chart.
// The history has one row per strategy per decision, so we line them up.
// Lining up from the NEWEST end keeps the strategies matched even if the
// oldest decision was cut off by history_limit.
export const buildConfidenceLines = (data) => {
  const history = Array.isArray(data.history) ? data.history : [];
  const byStrategy = {};

  history.forEach((row) => {
    if (row.confidence_bonus == null) return;
    if (!byStrategy[row.strategy]) byStrategy[row.strategy] = [];
    byStrategy[row.strategy].push(row);
  });

  const keys = Object.keys(byStrategy);
  if (keys.length === 0) return { keys: [], rows: [] };

  const count = Math.min(...keys.map((k) => byStrategy[k].length));

  const rows = Array.from({ length: count }, (_, i) => {
    const row = {};
    keys.forEach((k) => {
      const list = byStrategy[k];
      const item = list[list.length - count + i];
      row[k] = Number(item.confidence_bonus);
      if (!row.time) row.time = formatTime(item.timestamp);
    });
    return row;
  });

  return { keys, rows };
};

// -> [{ time, text }], newest first
export const buildDriftEvents = (data) => {
  const events = Array.isArray(data.drift_events) ? data.drift_events : [];
  return [...events]
    .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp))
    .map((d, index) => ({
      id: `${d.timestamp}-${index}`,
      time: formatTime(d.timestamp),
      text: `${strategyInfo(d.strategy).label} drifted${
        d.service_name ? ` (${d.service_name})` : ''
      }`,
    }));
};