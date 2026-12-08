import apiClient from './apiClient';

/**
 * Document Sharing & Permission Management API Service.
 */
export const shareService = {
  shareDocument: (documentId, payload) =>
    apiClient.post(`/documents/${documentId}/share`, payload),
  getDocumentShares: (documentId) =>
    apiClient.get(`/documents/${documentId}/shares`),
  getSharedWithMe: (params) => apiClient.get('/shares/shared-with-me', { params }),
  getSharedByMe: (params) => apiClient.get('/shares/shared-by-me', { params }),
  getSharedAccess: (params) => apiClient.get('/shares/shared-by-me', { params }),
  revokeShare: (shareId) => apiClient.delete(`/shares/${shareId}`),
};
