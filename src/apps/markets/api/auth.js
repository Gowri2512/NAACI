import axios from 'axios';

const API_BASE_URL = 'http://localhost:8000'; // we'll update this once your teammate gives you the real backend URL

const api = axios.create({
  baseURL: API_BASE_URL,
});

export const loginUser = async (email, password) => {
  const response = await api.post('/auth/login', { email, password });
  return response.data; // expected to contain the JWT token
};

export const registerUser = async (name, email, password) => {
  const response = await api.post('/auth/register', { name, email, password });
  return response.data;
};