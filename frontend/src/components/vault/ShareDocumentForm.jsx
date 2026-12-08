import { useEffect, useState } from 'react';
import { CheckCircle2, Download, Eye, Mail, Share2 } from 'lucide-react';
import { shareService } from '../../services';
import { getPermissionVariant } from '../../utils/badgeVariants';
import { formatFileSize, getFileTypeLabel } from '../../utils/documentFormatters';
import { AlertBanner, Badge, Button } from '../ui';
import { FileTypeIcon } from './FileTypeIcon';

const PERMISSION_OPTIONS = [
  {
    value: 'view',
    title: 'View Only',
    badge: 'VIEW',
    description: 'Recipient can view the document but cannot download it.',
    icon: Eye,
  },
  {
    value: 'download',
    title: 'Download',
    badge: 'DOWNLOAD',
    description: 'Recipient can view and download the document.',
    icon: Download,
  },
];

/**
 * Reusable share form shared by ShareDocumentModal and UploadDocumentPage.
 * Submits directly to POST /api/documents/<document_id>/share via shareService.
 */
export function ShareDocumentForm({
  formId = 'tv-share-doc-form',
  documentItem,
  onShareSuccess,
  onSkip,
  onSubmittingChange,
  showUploadedBadge = false,
  showSubmitButton = true,
  keepOpenOnSuccess = false,
}) {
  const [recipientEmail, setRecipientEmail] = useState('');
  const [permission, setPermission] = useState('view');
  const [emailError, setEmailError] = useState('');
  const [submitError, setSubmitError] = useState('');
  const [shareReceipt, setShareReceipt] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const docId = documentItem?.rawId ?? documentItem?.id;
  const docName = documentItem?.name ?? documentItem?.original_name ?? 'Document';
  const fileType =
    documentItem?.fileType ?? getFileTypeLabel(docName, documentItem?.mime_type);
  const formattedSize =
    documentItem?.size ?? formatFileSize(documentItem?.size_bytes);

  useEffect(() => {
    setRecipientEmail('');
    setPermission('view');
    setEmailError('');
    setSubmitError('');
    setShareReceipt(null);
    setIsSubmitting(false);
  }, [docId]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmitting || !docId) return;

    const trimmed = recipientEmail.trim().toLowerCase();
    if (!trimmed) {
      setEmailError('Recipient email address is required.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setEmailError('Please enter a valid recipient email address.');
      return;
    }

    setEmailError('');
    setSubmitError('');
    setIsSubmitting(true);
    onSubmittingChange?.(true);

    try {
      const response = await shareService.shareDocument(docId, {
        recipient_email: trimmed,
        permission,
      });
      const createdShare = response.data?.data?.share;
      if (keepOpenOnSuccess) {
        setShareReceipt(createdShare);
        setRecipientEmail('');
      }
      await onShareSuccess?.(createdShare);
    } catch (err) {
      setSubmitError(
        err?.message || 'Unable to share document. Please verify the recipient email.'
      );
    } finally {
      setIsSubmitting(false);
      onSubmittingChange?.(false);
    }
  };

  const activeBadge = permission === 'download' ? 'DOWNLOAD' : 'VIEW';

  return (
    <form
      id={formId}
      className="tv-form-stack"
      onSubmit={handleSubmit}
      noValidate
    >
      {documentItem && (
        <div className="tv-file-preview-meta">
          <div className="tv-file-cell">
            <FileTypeIcon fileType={fileType} />
            <div style={{ minInlineSize: 0 }}>
              <div className="tv-file-cell__name truncate">{docName}</div>
              <div className="tv-file-cell__meta">
                {fileType} • {formattedSize}
              </div>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexShrink: 0 }}>
            {showUploadedBadge && (
              <Badge variant="success" icon={<CheckCircle2 size={12} />}>
                Upload Successful
              </Badge>
            )}
            <Badge variant={getPermissionVariant(activeBadge)}>{activeBadge}</Badge>
          </div>
        </div>
      )}

      <AlertBanner tone="danger" message={submitError} />

      {shareReceipt && (
        <AlertBanner
          tone="success"
          message={`Shared with ${shareReceipt.recipient_email} (${(
            shareReceipt.permission || 'view'
          ).toUpperCase()}).`}
        />
      )}

      <label className="tv-field">
        <span className="tv-field__label">Recipient TrustVault Email</span>
        <div className="tv-auth-input-wrap">
          <Mail size={16} className="tv-auth-input-icon" aria-hidden="true" />
          <input
            type="email"
            className={`tv-input tv-input--with-left-icon ${emailError ? 'is-invalid' : ''}`}
            placeholder="collaborator@trustvault.io"
            value={recipientEmail}
            disabled={isSubmitting}
            onChange={(e) => {
              setRecipientEmail(e.target.value);
              if (emailError) setEmailError('');
              if (submitError) setSubmitError('');
            }}
          />
        </div>
        {emailError && <span className="tv-field__error">{emailError}</span>}
      </label>

      <div className="tv-field">
        <span className="tv-field__label">Permission Level</span>
        <div
          className="tv-permission-grid"
          role="radiogroup"
          aria-label="Share permission level"
        >
          {PERMISSION_OPTIONS.map((option) => {
            const Icon = option.icon;
            const selected = permission === option.value;
            return (
              <button
                key={option.value}
                type="button"
                role="radio"
                aria-checked={selected}
                disabled={isSubmitting}
                className={`tv-permission-card ${selected ? 'is-selected' : ''}`}
                onClick={() => setPermission(option.value)}
              >
                <div className="tv-permission-card__top">
                  <span className="tv-permission-card__icon" aria-hidden="true">
                    <Icon size={16} />
                  </span>
                  <Badge variant={getPermissionVariant(option.badge)}>
                    {option.badge}
                  </Badge>
                </div>
                <div
                  style={{
                    fontWeight: 600,
                    fontSize: '0.875rem',
                    color: 'var(--color-text-primary)',
                    marginTop: '0.35rem',
                  }}
                >
                  {option.title}
                </div>
                <p className="tv-permission-card__desc">{option.description}</p>
              </button>
            );
          })}
        </div>
      </div>

      {showSubmitButton && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem' }}>
          <Button
            type="submit"
            variant="primary"
            loading={isSubmitting}
            disabled={isSubmitting}
            leftIcon={<Share2 size={15} />}
          >
            {isSubmitting ? 'Sharing...' : 'Share Document'}
          </Button>
          {onSkip && (
            <Button
              type="button"
              variant="secondary"
              disabled={isSubmitting}
              onClick={onSkip}
            >
              Skip for Now
            </Button>
          )}
        </div>
      )}
    </form>
  );
}
