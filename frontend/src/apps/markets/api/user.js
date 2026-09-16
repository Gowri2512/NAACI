import api from './auth';

export const getProfile = async () => {
  const response = await api.get('/user/profile');
  return response.data;
};

export const getWatchlist = async () => {
  const response = await api.get('/user/watchlist');
  return response.data;
};

export const addToWatchlist = async (symbol) => {
  const response = await api.post('/user/watchlist', { symbol });
  return response.data;
};

export const removeFromWatchlist = async (symbol) => {
  const response = await api.delete(`/user/watchlist/${symbol}`);
  return response.data;
};