import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';
const MUTATING_METHODS = new Set(['post', 'put', 'patch', 'delete']);

// Kept strictly in memory (never in localStorage or sessionStorage).
let inMemoryCsrfToken = null;
let unauthorizedHandler = null;

export function setCsrfToken(token) {
  inMemoryCsrfToken = token || null;
}

export function clearCsrfToken() {
  inMemoryCsrfToken = null;
}

export function registerUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

/**
 * Shared Axios HTTP client configured for Flask HttpOnly cookie sessions + CSRF.
 */
const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 65000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

async function ensureCsrfToken() {
  if (inMemoryCsrfToken) return inMemoryCsrfToken;
  const response = await axios.get(`${API_BASE_URL}/auth/csrf`, {
    timeout: 65000,
    withCredentials: true,
    headers: { Accept: 'application/json' },
  });
  const token = response.data?.data?.csrf_token ?? null;
  setCsrfToken(token);
  return token;
}

apiClient.interceptors.request.use(
  async (config) => {
    const method = (config.method || 'get').toLowerCase();
    if (MUTATING_METHODS.has(method)) {
      const token = await ensureCsrfToken();
      if (token) {
        config.headers['X-CSRF-Token'] = token;
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

apiClient.interceptors.response.use(
  (response) => {
    const token = response.data?.data?.csrf_token;
    if (token) {
      setCsrfToken(token);
    }
    return response;
  },
  async (error) => {
    const status = error.response?.status ?? null;
    const requestUrl = error.config?.url || '';

    let responseData = error.response?.data ?? null;
    if (
      typeof Blob !== 'undefined' &&
      responseData instanceof Blob &&
      responseData.type?.includes('application/json')
    ) {
      try {
        const text = await responseData.text();
        responseData = JSON.parse(text);
      } catch {
        responseData = null;
      }
    }

    if (
      status === 401 &&
      unauthorizedHandler &&
      !requestUrl.includes('/auth/me') &&
      !requestUrl.includes('/auth/login')
    ) {
      clearCsrfToken();
      unauthorizedHandler();
    }

    const normalizedError = {
      status,
      code: responseData?.code ?? null,
      message:
        responseData?.message ||
        error.message ||
        'An unexpected network error occurred.',
      errors: responseData?.errors ?? null,
      details: responseData,
    };
    return Promise.reject(normalizedError);
  }
);

export default apiClient;
