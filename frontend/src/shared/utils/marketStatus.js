// Regular US stock market hours: Monday to Friday, 9:30 AM to 4:00 PM New York time.
// Using New York time means daylight saving changes are handled automatically.
// (US public holidays are not included.)

const NEW_YORK = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York',
  weekday: 'short',
  hour: 'numeric',
  minute: 'numeric',
  hourCycle: 'h23',
});

const OPEN_MINUTES = 9 * 60 + 30; // 9:30 AM
const CLOSE_MINUTES = 16 * 60; // 4:00 PM
const STEP_MS = 15 * 60 * 1000; // 15 minutes

export const isMarketOpen = (now = new Date()) => {
  const parts = NEW_YORK.formatToParts(now);
  const pick = (type) => parts.find((p) => p.type === type)?.value;

  const weekday = pick('weekday');
  if (weekday === 'Sat' || weekday === 'Sun') return false;

  let hour = parseInt(pick('hour'), 10);
  if (hour === 24) hour = 0; // some browsers show midnight as 24
  const minutes = hour * 60 + parseInt(pick('minute'), 10);

  return minutes >= OPEN_MINUTES && minutes < CLOSE_MINUTES;
};

// The next moment the market opens (if it is closed now)
// or closes (if it is open now). Checks every 15 minutes, up to 8 days ahead.
export const getNextMarketChange = (now = new Date()) => {
  const openNow = isMarketOpen(now);
  const start = Math.ceil(now.getTime() / STEP_MS) * STEP_MS;

  for (let i = 0; i < 8 * 96; i += 1) {
    const candidate = new Date(start + i * STEP_MS);
    if (isMarketOpen(candidate) !== openNow) return candidate;
  }
  return null;
};

// "today at 7:00 PM", "tomorrow at 1:30 AM" or "Monday at 7:00 PM", in YOUR time zone
export const describeTime = (date, now = new Date()) => {
  const time = date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

  if (date.toDateString() === now.toDateString()) return `today at ${time}`;

  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (date.toDateString() === tomorrow.toDateString()) return `tomorrow at ${time}`;

  const day = date.toLocaleDateString([], { weekday: 'long' });
  return `${day} at ${time}`;
};

// A timestamp from the backend may arrive without a time zone.
// The backend uses UTC, so we add "Z" (the UTC marker) when it is missing.
const parseUtc = (value) => {
  if (!value) return null;
  const text = String(value);
  const hasZone = /[zZ]$|[+-]\d\d:?\d\d$/.test(text);
  const date = new Date(hasZone ? text : `${text}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
};

// How old a price is, in seconds. Uses the new age_seconds field,
// or last_updated if age_seconds is missing.
export const getAgeSeconds = (stock) => {
  if (typeof stock.age_seconds === 'number') return stock.age_seconds;
  const updated = parseUtc(stock.last_updated);
  if (!updated) return null;
  return Math.max(0, (Date.now() - updated.getTime()) / 1000);
};

// 90 -> "1 min ago", 7200 -> "2 h ago"
export const formatAge = (seconds) => {
  if (seconds == null || Number.isNaN(seconds)) return '';
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return 'just now';

  const minutes = Math.floor(total / 60);
  if (minutes < 60) return `${minutes} min ago`;

  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} h ago`;

  return `${Math.floor(hours / 24)} days ago`;
};