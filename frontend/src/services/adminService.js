import apiClient from './apiClient';

/**
 * Admin Governance & Telemetry API Service (Protected by @require_role("admin")).
 */
export const adminService = {
  getOverview: () => apiClient.get('/admin/overview'),
};
