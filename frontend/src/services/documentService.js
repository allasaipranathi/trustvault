import apiClient from './apiClient';

/**
 * Document Management API Service (Flask Integration Ready).
 */
export const documentService = {
  getDocuments: (params) => apiClient.get('/documents', { params }),
  getDocumentById: (documentId) => apiClient.get(`/documents/${documentId}`),
  getSharedWithMe: (params) => apiClient.get('/shares/shared-with-me', { params }),
  uploadDocument: (formData, onUploadProgress) =>
    apiClient.post('/documents/upload', formData, {
      headers: { 'Content-Type': undefined },
      onUploadProgress,
    }),
  viewDocument: (documentId) =>
    apiClient.get(`/documents/${documentId}/view`, {
      responseType: 'blob',
    }),
  downloadDocument: (documentId) =>
    apiClient.get(`/documents/${documentId}/download`, {
      responseType: 'blob',
    }),
  deleteDocument: (documentId) => apiClient.delete(`/documents/${documentId}`),
};
