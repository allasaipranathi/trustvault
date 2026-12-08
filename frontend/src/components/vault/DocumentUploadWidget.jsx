import { useEffect, useRef, useState } from 'react';
import { FileText, FolderOpen, Trash2, UploadCloud } from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
} from '../ui';
import { documentService } from '../../services';
import {
  ALLOWED_FORMAT_LABELS,
  ALLOWED_UPLOAD_EXTENSIONS,
  formatFileSize,
  validateSelectedUploadFile,
} from '../../utils/documentFormatters';

/**
 * Reusable authenticated document upload widget backed by POST /api/documents/upload.
 */
export function DocumentUploadWidget({
  compact = false,
  onUploadSuccess,
  onFileSelected,
}) {
  const fileInputRef = useRef(null);

  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [textSnippet, setTextSnippet] = useState('');
  const [isDragging, setIsDragging] = useState(false);

  const [uploadProgress, setUploadProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [successMessage, setSuccessMessage] = useState('');

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const applyFile = (file) => {
    if (!file) return;
    if (previewUrl) URL.revokeObjectURL(previewUrl);

    setErrorMessage('');
    setSuccessMessage('');
    setUploadProgress(0);
    setTextSnippet('');

    const clientError = validateSelectedUploadFile(file);
    if (clientError) {
      setSelectedFile(null);
      setPreviewUrl('');
      setErrorMessage(clientError);
      if (fileInputRef.current) fileInputRef.current.value = '';
      onFileSelected?.(null);
      return;
    }

    setSelectedFile(file);
    onFileSelected?.(file);

    if (!compact && file.type.startsWith('image/')) {
      setPreviewUrl(URL.createObjectURL(file));
    } else {
      setPreviewUrl('');
    }

    if (
      !compact &&
      (file.type.startsWith('text/') || /\.(txt|csv)$/i.test(file.name))
    ) {
      const reader = new FileReader();
      reader.onload = (e) => {
        const text = typeof e.target?.result === 'string' ? e.target.result : '';
        setTextSnippet(text.slice(0, 600));
      };
      reader.readAsText(file.slice(0, 4096));
    }
  };

  const handleClear = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl('');
    setTextSnippet('');
    setUploadProgress(0);
    setErrorMessage('');
    setSuccessMessage('');
    if (fileInputRef.current) fileInputRef.current.value = '';
    onFileSelected?.(null);
  };

  const handleUpload = async (event) => {
    if (event) event.preventDefault();
    if (isUploading) return;

    const clientError = validateSelectedUploadFile(selectedFile);
    if (clientError) {
      setErrorMessage(clientError);
      return;
    }

    setErrorMessage('');
    setSuccessMessage('');
    setIsUploading(true);
    setUploadProgress(0);

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
      const response = await documentService.uploadDocument(formData, (progressEvent) => {
        if (progressEvent.total) {
          const pct = Math.min(
            100,
            Math.round((progressEvent.loaded * 100) / progressEvent.total)
          );
          setUploadProgress(pct);
        }
      });

      setUploadProgress(100);
      const uploadedDoc = response.data?.data?.document;
      setSuccessMessage(
        `Uploaded "${uploadedDoc?.original_name || selectedFile.name}" (${formatFileSize(
          uploadedDoc?.size_bytes ?? selectedFile.size
        )}) securely.`
      );

      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setSelectedFile(null);
      setPreviewUrl('');
      setTextSnippet('');
      if (fileInputRef.current) fileInputRef.current.value = '';
      onFileSelected?.(null);
      await onUploadSuccess?.(uploadedDoc);
    } catch (err) {
      setUploadProgress(0);
      setErrorMessage(
        err?.message || 'Upload failed. Please verify the file format and try again.'
      );
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <form className="tv-form-stack" onSubmit={handleUpload} noValidate>
      <input
        ref={fileInputRef}
        type="file"
        accept={ALLOWED_UPLOAD_EXTENSIONS.join(',')}
        className="sr-only"
        onChange={(e) => applyFile(e.target.files?.[0] ?? null)}
        aria-label="Select document to upload"
      />

      <div
        className={`tv-dropzone ${isDragging ? 'is-dragging' : ''}`}
        style={compact ? { padding: '1.25rem 1rem' } : undefined}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          setIsDragging(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          applyFile(e.dataTransfer.files?.[0] ?? null);
        }}
      >
        <div className="tv-dropzone__icon" aria-hidden="true">
          <UploadCloud size={compact ? 22 : 28} />
        </div>
        <p className="tv-security-banner__title">
          {isDragging
            ? 'Release to stage file for upload'
            : 'Drag and drop your document here'}
        </p>
        <p className="tv-security-banner__desc" style={{ marginBottom: '0.75rem' }}>
          Max 10 MB • Verified server-side allowlist &amp; content signature check
        </p>

        <div className="tv-dropzone__chips">
          {ALLOWED_FORMAT_LABELS.map((fmt) => (
            <Badge key={fmt} variant="neutral">
              {fmt}
            </Badge>
          ))}
        </div>

        <Button
          type="button"
          variant="secondary"
          size="sm"
          leftIcon={<FolderOpen size={15} />}
          onClick={() => fileInputRef.current?.click()}
          disabled={isUploading}
        >
          Browse Files
        </Button>
      </div>

      {selectedFile && (
        <div className="tv-file-preview-meta">
          <div className="tv-file-cell">
            <span className="tv-file-cell__icon" aria-hidden="true">
              <FileText size={18} />
            </span>
            <div style={{ minInlineSize: 0 }}>
              <div className="tv-file-cell__name truncate">{selectedFile.name}</div>
              <div className="tv-file-cell__meta">
                {selectedFile.type || 'Detected on upload'} •{' '}
                {formatFileSize(selectedFile.size)}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Badge variant="primary">Ready</Badge>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              leftIcon={<Trash2 size={14} />}
              onClick={handleClear}
              disabled={isUploading}
            >
              Clear
            </Button>
          </div>
        </div>
      )}

      {!compact && previewUrl && (
        <div className="tv-preview-box">
          <img
            src={previewUrl}
            alt={`Preview of ${selectedFile?.name || 'selected image'}`}
            className="tv-preview-box__img"
          />
        </div>
      )}

      {!compact && textSnippet && (
        <pre className="tv-preview-box__text">{textSnippet}</pre>
      )}

      {(isUploading || uploadProgress > 0) && (
        <div className="tv-upload-progress">
          <div className="tv-upload-progress__row">
            <span className="tv-field__label">
              {isUploading
                ? 'Uploading & verifying signature...'
                : 'Upload Complete'}
            </span>
            <span className="tv-field__label tabular-nums">
              {uploadProgress}%
            </span>
          </div>
          <div
            className="tv-storage-meter"
            role="progressbar"
            aria-valuenow={uploadProgress}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Document upload progress"
          >
            <div
              className="tv-storage-meter__fill"
              style={{
                inlineSize: `${uploadProgress}%`,
                transition: 'inline-size 160ms ease',
              }}
            />
          </div>
        </div>
      )}

      <AlertBanner tone="danger" message={errorMessage} />
      <AlertBanner tone="success" message={successMessage} />

      <Button
        type="submit"
        variant="primary"
        size={compact ? 'md' : 'lg'}
        fullWidth
        disabled={!selectedFile || isUploading}
        loading={isUploading}
        leftIcon={<UploadCloud size={16} />}
      >
        {isUploading
          ? `Uploading (${uploadProgress}%)...`
          : selectedFile
            ? 'Upload Document Securely'
            : 'Select a File to Upload'}
      </Button>
    </form>
  );
}
