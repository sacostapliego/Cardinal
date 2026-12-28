import axios from 'axios';
import storage from '../utils/storage';
import { endExpiredSession } from '../utils/session';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000/';
export { API_URL };

const api = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use(
  async (config) => {
    try {
      const token = await storage.getItem('auth_token');
      if (token && config.headers) {
        config.headers.Authorization = `Bearer ${token}`;
      }
    } catch {
      // Silent error handling in production
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

let leavingPage = false;

/**
 * A 401 on a request that carried a login means that login is dead: it expired,
 * or the password was changed. Without a login a 401 means something else (a
 * wrong password, a stale guest token), and the caller handles it.
 */
api.interceptors.response.use(undefined, async (error) => {
  const token = String(error.config?.headers?.Authorization ?? '').replace('Bearer ', '');
  const signingIn = error.config?.url?.startsWith('/auth/');

  if (typeof window !== 'undefined' && error.response?.status === 401 && token && !signingIn) {
    leavingPage = (await endExpiredSession(token)) || leavingPage;
    // The page is about to be replaced. Never answering keeps every request that
    // was in flight from flashing its own error first.
    if (leavingPage) return new Promise(() => {});
  }

  return Promise.reject(error);
});

export default api;