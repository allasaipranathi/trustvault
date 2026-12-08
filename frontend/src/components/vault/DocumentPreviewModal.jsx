import { useEffect, useState } from 'react';
import { Download, FileText, ShieldOff } from 'lucide-react';
import { documentService } from '../../services';
import { getPermissionVariant } from '../../utils/badgeVariants';
import { AlertBanner, Badge, Button, Modal } from '../ui';

function resolvePreviewKind(mimeType = '') {
  const normalized = mimeType.toLowerCase();
  if (normalized.startsWith('image/')) return 'image';
  if (normalized === 'application/pdf') return 'pdf';
  if (normalized.startsWith('text/')) return 'text';
  return 'unsupported';
}

/**
 * Authenticated document preview modal backed by GET /api/documents/<id>/view.
 * Uses ephemeral in-memory blob URLs revoked immediately on close/unmount.
 */
export function DocumentPreviewModal({
  isOpen,
  documentItem,
  onClose,
  onDownload,
  onAccessDenied,
  downloading = false,
  permission = 'DOWNLOAD',
  ownerLabel = null,
}) {
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [isAccessRevoked, setIsAccessRevoked] = useState(false);
  const [objectUrl, setObjectUrl] = useState('');
  const [textContent, setTextContent] = useState('');
  const [previewKind, setPreviewKind] = useState('unsupported');

  const canDownload = permission === 'DOWNLOAD' && !isAccessRevoked;

  useEffect(() => {
    let cancelled = false;
    let createdUrl = '';

    if (!isOpen || !documentItem?.rawId) {
      setLoading(false);
      setErrorMessage('');
      setIsAccessRevoked(false);
      setObjectUrl('');
      setTextContent('');
      setPreviewKind('unsupported');
      return undefined;
    }

    const loadPreview = async () => {
      setLoading(true);
      setErrorMessage('');
      setIsAccessRevoked(false);
      setObjectUrl('');
      setTextContent('');

      try {
        const response = await documentService.viewDocument(documentItem.rawId);
        if (cancelled) return;

        const blob = response.data;
        const headerMime = response.headers?.['content-type']?.split(';')[0]?.trim();
        const resolvedMime = headerMime || blob?.type || documentItem.mimeType || '';
        const kind = resolvePreviewKind(resolvedMime);
        setPreviewKind(kind);

        if (kind === 'text') {
          const text = await blob.text();
          if (!cancelled) {
            setTextContent(text.slice(0, 20000));
          }
        } else if (kind === 'image' || kind === 'pdf') {
          createdUrl = URL.createObjectURL(
            new Blob([blob], { type: resolvedMime })
          );
          if (!cancelled) {
            setObjectUrl(createdUrl);
          } else {
            URL.revokeObjectURL(createdUrl);
          }
        }
      } catch (err) {
        if (!cancelled) {
          if (err?.status === 403) {
            if (onAccessDenied) {
              onAccessDenied(documentItem, 'view');
            } else {
              setIsAccessRevoked(true);
            }
          } else {
            setErrorMessage(
              err?.message || 'Unable to load document preview from server.'
            );
          }
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    loadPreview();

    return () => {
      cancelled = true;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [isOpen, documentItem, onAccessDenied]);

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={isAccessRevoked ? 'Access Denied' : 'Document Preview'}
      subtitle={
        isAccessRevoked
          ? 'Authorization denied by backend'
          : documentItem?.rawId
            ? 'Authenticated private stream (session cookie verified)'
            : 'Frontend demonstration viewer'
      }
      size="lg"
      footer={
        isAccessRevoked ? (
          <Button variant="primary" onClick={onClose}>
            Back to Shared With Me
          </Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>
              Close
            </Button>
            {onDownload && (
              <Button
                variant="primary"
                disabled={!canDownload || downloading}
                loading={downloading}
                leftIcon={<Download size={15} />}
                onClick={() => onDownload(documentItem)}
              >
                {canDownload ? 'Download File' : 'Download Disabled (VIEW)'}
              </Button>
            )}
          </>
        )
      }
    >
      {documentItem && (
        <div className="tv-form-stack">
          <div className="tv-file-preview-meta">
            <div className="tv-file-cell">
              <span className="tv-file-cell__icon" aria-hidden="true">
                <FileText size={18} />
              </span>
              <div>
                <div className="tv-file-cell__name">{documentItem.name}</div>
                <div className="tv-file-cell__meta">
                  {documentItem.fileType} • {documentItem.size}
                  {ownerLabel ? ` • Owner: ${ownerLabel}` : ''}
                </div>
              </div>
            </div>
            {isAccessRevoked ? (
              <Badge variant="danger">REVOKED</Badge>
            ) : (
              <Badge variant={getPermissionVariant(permission)}>{permission}</Badge>
            )}
          </div>

          <AlertBanner tone="danger" message={errorMessage} />

          {isAccessRevoked ? (
            <div
              role="alert"
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: '0.875rem',
                padding: '1.25rem',
                borderRadius: 'var(--radius-sm)',
                backgroundColor: 'var(--color-danger-soft)',
                border: '1px solid rgba(255, 100, 124, 0.4)',
              }}
            >
              <ShieldOff
                size={22}
                aria-hidden="true"
                style={{ color: 'var(--color-danger)', flexShrink: 0, marginTop: '2px' }}
              />
              <div>
                <h3
                  style={{
                    margin: 0,
                    marginBottom: '0.35rem',
                    fontSize: '1rem',
                    color: 'var(--color-text-primary)',
                  }}
                >
                  Access Revoked by Owner
                </h3>
                <p style={{ margin: 0, fontSize: 'var(--text-sm)', color: '#FDA4AF' }}>
                  The document owner has revoked your access. You can no longer view
                  this document.
                </p>
              </div>
            </div>
          ) : documentItem.rawId ? (
            loading ? (
              <div className="tv-preview-box__placeholder" role="status">
                Streaming authorized document preview...
              </div>
            ) : errorMessage ? null : previewKind === 'image' && objectUrl ? (
              <div className="tv-preview-box">
                <img
                  src={objectUrl}
                  alt={`Secure preview of ${documentItem.name}`}
                  className="tv-preview-box__img"
                />
              </div>
            ) : previewKind === 'pdf' && objectUrl ? (
              <div className="tv-preview-box">
                <iframe
                  src={objectUrl}
                  title={`Secure PDF preview of ${documentItem.name}`}
                  style={{
                    inlineSize: '100%',
                    blockSize: '420px',
                    border: '1px solid var(--color-border)',
                    borderRadius: 'var(--radius-sm)',
                    backgroundColor: '#FFFFFF',
                  }}
                />
              </div>
            ) : previewKind === 'text' ? (
              <pre className="tv-preview-box__text">{textContent}</pre>
            ) : (
              <div className="tv-preview-box__placeholder">
                <strong
                  style={{
                    display: 'block',
                    marginBottom: '0.5rem',
                    color: 'var(--color-text-primary)',
                  }}
                >
                  Inline Browser Preview Unavailable
                </strong>
                <p style={{ margin: 0 }}>
                  {documentItem.fileType} files cannot be rendered inline in the browser.
                  Use <strong>Download File</strong> below to save an authorized copy.
                </p>
              </div>
            )
          ) : (
            <div className="tv-preview-box__placeholder">
              <strong
                style={{
                  display: 'block',
                  marginBottom: '0.5rem',
                  color: 'var(--color-text-primary)',
                }}
              >
                Shared Preview Placeholder
              </strong>
              <p style={{ margin: 0 }}>
                {documentItem.previewSummary ||
                  'Incoming shared document streams will be enabled in the sharing phase.'}
              </p>
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}
