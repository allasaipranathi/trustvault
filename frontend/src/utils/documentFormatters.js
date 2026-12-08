export const MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024; // 10 MiB

export const ALLOWED_UPLOAD_EXTENSIONS = [
  '.pdf',
  '.txt',
  '.csv',
  '.png',
  '.jpg',
  '.jpeg',
  '.docx',
  '.xlsx',
];

export const ALLOWED_FORMAT_LABELS = [
  'PDF',
  'TXT',
  'CSV',
  'PNG',
  'JPG / JPEG',
  'DOCX',
  'XLSX',
];

export function formatFileSize(bytes) {
  if (!bytes || Number.isNaN(bytes)) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function getFileTypeLabel(filename = '', mimeType = '') {
  const dotIdx = filename.lastIndexOf('.');
  if (dotIdx !== -1 && dotIdx < filename.length - 1) {
    return filename.slice(dotIdx + 1).toUpperCase();
  }
  if (mimeType === 'application/pdf') return 'PDF';
  if (mimeType === 'image/png') return 'PNG';
  if (mimeType === 'image/jpeg') return 'JPG';
  if (mimeType === 'text/plain') return 'TXT';
  if (mimeType === 'text/csv') return 'CSV';
  return 'FILE';
}

export function formatDocumentDate(isoString) {
  if (!isoString) return 'Just now';
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) return isoString;
  return parsed.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function validateSelectedUploadFile(file) {
  if (!file) {
    return 'Please select a file to upload.';
  }
  const name = file.name || '';
  if (!name || name.includes('/') || name.includes('\\') || name.includes('..')) {
    return 'Invalid filename. Directory separators and path traversal characters are not allowed.';
  }
  const lower = name.toLowerCase();
  const hasAllowedExt = ALLOWED_UPLOAD_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasAllowedExt) {
    return 'Unsupported file format. Allowed formats: PDF, TXT, CSV, PNG, JPG/JPEG, DOCX, XLSX.';
  }
  if (file.size === 0) {
    return 'Empty files cannot be uploaded.';
  }
  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    return 'File exceeds the maximum allowed size limit of 10 MB (10 MiB).';
  }
  return '';
}
