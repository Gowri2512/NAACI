export const mockServiceStatus = [
  { id: 'auth-service', name: 'Auth Service', status: 'healthy' },
  { id: 'data-service', name: 'Data Service', status: 'healthy' },
  { id: 'user-service', name: 'User Service', status: 'healing' },
  { id: 'gateway-service', name: 'Gateway', status: 'crashed' },
];

export const mockEvents = [
  { id: 1, time: '14:32:01', message: 'Gateway service health check failed', level: 'error' },
  { id: 2, time: '14:32:03', message: 'Initiating self-healing sequence for gateway-service', level: 'warning' },
  { id: 3, time: '14:32:05', message: 'User service degraded, rerouting traffic', level: 'warning' },
  { id: 4, time: '14:31:58', message: 'Auth service healthy — 120ms avg latency', level: 'info' },
  { id: 5, time: '14:31:45', message: 'Data service healthy — 85ms avg latency', level: 'info' },
];

export const mockLatencyHistory = [
  { time: '14:28', latency: 95 },
  { time: '14:29', latency: 110 },
  { time: '14:30', latency: 88 },
  { time: '14:31', latency: 250 },
  { time: '14:32', latency: 180 },
];

export const mockStrategyScores = [
  { strategy: 'Restart Pod', score: 0.82 },
  { strategy: 'Scale Horizontally', score: 0.65 },
  { strategy: 'Failover to Backup', score: 0.71 },
  { strategy: 'Circuit Break', score: 0.44 },
];
export const mockRecoveryHistory = [
  { time: '14:20', recoveryTime: 4.2 },
  { time: '14:24', recoveryTime: 3.8 },
  { time: '14:28', recoveryTime: 6.1 },
  { time: '14:31', recoveryTime: 2.9 },
  { time: '14:32', recoveryTime: 3.4 },
];