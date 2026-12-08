import apiClient from './apiClient';

/**
 * Real Flask Authentication & Profile API Service.
 */
export const authService = {
  getCsrfToken: () => apiClient.get('/auth/csrf'),
  register: (payload) => apiClient.post('/auth/register', payload),
  login: (credentials) => apiClient.post('/auth/login', credentials),
  logout: () => apiClient.post('/auth/logout'),
  getCurrentUser: () => apiClient.get('/auth/me'),
  updateProfile: (payload) => apiClient.put('/auth/profile', payload),
  uploadProfilePhoto: (formData) =>
    apiClient.post('/auth/profile/photo', formData, {
      headers: { 'Content-Type': undefined },
    }),
  getProfilePhoto: () =>
    apiClient.get('/auth/profile/photo', {
      responseType: 'blob',
    }),
  deleteProfilePhoto: () => apiClient.delete('/auth/profile/photo'),
};
