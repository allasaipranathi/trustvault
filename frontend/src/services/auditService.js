import apiClient from './apiClient';

/**
 * Audit Trail & Verification API Service.
 * - Owner document audit endpoints (`/documents/audit-logs`, `/documents/:id/audit-logs`)
 * - Admin ledger & hash-chain verification (`/admin/audit-logs`, `/admin/audit-logs/verify`)
 */
export const auditService = {
  getAuditLogs: (params) => apiClient.get('/admin/audit-logs', { params }),
  verifyChain: () => apiClient.get('/admin/audit-logs/verify'),
  getOwnerAuditTrail: (params) => apiClient.get('/documents/audit-logs', { params }),
  getDocumentAuditLogs: (documentId, params) =>
    apiClient.get(`/documents/${documentId}/audit-logs`, { params }),
};
