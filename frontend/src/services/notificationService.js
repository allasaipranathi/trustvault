import apiClient from './apiClient';

/**
 * Authenticated Notification API Service.
 * Uses periodic polling and explicit user refresh rather than WebSockets.
 */
export const notificationService = {
  getNotifications: (params) => apiClient.get('/notifications', { params }),
  getUnreadCount: () => apiClient.get('/notifications/unread-count'),
  markAsRead: (notificationId) => apiClient.post(`/notifications/${notificationId}/read`),
  markAllAsRead: () => apiClient.post('/notifications/read-all'),
};
