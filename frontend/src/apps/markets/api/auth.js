import axios from 'axios';

const API_BASE_URL = 'https://api-gateway.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io';

const api = axios.create({
  baseURL: API_BASE_URL,
});

// Runs before EVERY request: attach the login token
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Is this error the backend saying "your login is no longer valid"?
// I check the message as well as the status code, because an expired
// token has shown up with different status codes.
const isExpiredLogin = (error) => {
  const status = error.response?.status;
  const detail = String(error.response?.data?.detail || '').toLowerCase();
  return status === 401 || detail.includes('invalid or expired token');
};

let redirecting = false; // stops 10 failed requests from redirecting 10 times

// Runs on EVERY reply: if the login expired, go back to the Login page
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url || '';
    const isLoginOrRegister = url.startsWith('/auth/');
    const hadToken = Boolean(localStorage.getItem('token'));

    // Only act when someone WAS logged in. A wrong password on the
    // login form must not trigger this.
    if (isExpiredLogin(error) && hadToken && !isLoginOrRegister && !redirecting) {
      redirecting = true;
      localStorage.removeItem('token');
      localStorage.removeItem('user_name');
      localStorage.removeItem('user_email');
      window.location.assign('/login');
    }

    return Promise.reject(error); // pages still receive the error as before
  }
);

export const loginUser = async (email, password) => {
  const response = await api.post('/auth/login', { email, password });
  return response.data;
};

export const registerUser = async (name, email, password) => {
  const response = await api.post('/auth/register', { name, email, password });
  return response.data;
};

export default api;