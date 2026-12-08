import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Download, Eye, ShieldOff } from 'lucide-react';
import { shareService } from '../../services';
import { getPermissionVariant } from '../../utils/badgeVariants';
import { formatDocumentDate } from '../../utils/documentFormatters';
import { AlertBanner, Badge, Button, Modal } from '../ui';
import { FileTypeIcon } from './FileTypeIcon';

/**
 * Per-recipient share revocation modal for a specific document.
 * Fetches live active shares via GET /api/documents/<id>/shares and revokes
 * individual recipients using DELETE /api/shares/<share_id> after confirmation.
 */
export function RevokeDocumentSharesModal({
  isOpen,
  documentItem,
  onClose,
  onRevokeSuccess,
}) {
  const [shares, setShares] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [noticeMessage, setNoticeMessage] = useState('');
  const [confirmTarget, setConfirmTarget] = useState(null);
  const [isRevoking, setIsRevoking] = useState(false);

  const docId = documentItem?.rawId ?? documentItem?.id;
  const docName = documentItem?.name ?? documentItem?.original_name ?? 'Document';

  const loadDocumentShares = useCallback(async () => {
    if (!docId) return;
    setLoading(true);
    setErrorMessage('');
    try {
      const response = await shareService.getDocumentShares(docId);
      setShares(response.data?.data?.shares || []);
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to load active recipients for this document.');
    } finally {
      setLoading(false);
    }
  }, [docId]);

  useEffect(() => {
    if (isOpen && docId) {
      setConfirmTarget(null);
      setNoticeMessage('');
      setErrorMessage('');
      loadDocumentShares();
    } else if (!isOpen) {
      setConfirmTarget(null);
      setShares([]);
      setNoticeMessage('');
      setErrorMessage('');
    }
  }, [isOpen, docId, loadDocumentShares]);

  const handleConfirmRevoke = async () => {
    if (!confirmTarget || isRevoking) return;
    setErrorMessage('');
    setNoticeMessage('');
    setIsRevoking(true);

    try {
      const response = await shareService.revokeShare(confirmTarget.id);
      const revokedShare = response.data?.data?.share || confirmTarget;
      const alreadyRevoked = Boolean(response.data?.data?.already_revoked);

      setNoticeMessage(
        alreadyRevoked
          ? `${confirmTarget.recipient_email} already had access revoked for "${docName}".`
          : `Revoked ${confirmTarget.recipient_email}'s access to "${docName}".`
      );
      setConfirmTarget(null);
      await loadDocumentShares();
      await onRevokeSuccess?.({
        document: documentItem,
        share: revokedShare,
        alreadyRevoked,
      });
    } catch (err) {
      setErrorMessage(
        err?.message || 'Unable to revoke access for this recipient. Please try again.'
      );
    } finally {
      setIsRevoking(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={isRevoking ? undefined : onClose}
      title={confirmTarget ? 'Confirm Share Revocation' : 'Revoke Recipient Access'}
      subtitle={
        confirmTarget
          ? 'This recipient will immediately lose view and download access'
          : 'Revoke access per recipient without affecting other active recipients'
      }
      size="md"
      footer={
        confirmTarget ? (
          <>
            <Button
              variant="secondary"
              disabled={isRevoking}
              onClick={() => setConfirmTarget(null)}
            >
              Back
            </Button>
            <Button
              variant="danger"
              loading={isRevoking}
              disabled={isRevoking}
              leftIcon={<ShieldOff size={14} />}
              onClick={handleConfirmRevoke}
            >
              {isRevoking ? 'Revoking...' : 'Confirm Revoke'}
            </Button>
          </>
        ) : (
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        )
      }
    >
      {documentItem && (
        <div className="tv-form-stack">
          <div className="tv-file-preview-meta">
            <div className="tv-file-cell">
              <FileTypeIcon fileType={documentItem.fileType} />
              <div style={{ minInlineSize: 0 }}>
                <div className="tv-file-cell__name truncate">{docName}</div>
                <div className="tv-file-cell__meta">
                  {documentItem.fileType} • {documentItem.size}
                </div>
              </div>
            </div>
            <Badge variant={shares.length > 0 ? 'primary' : 'neutral'}>
              {shares.length} Active {shares.length === 1 ? 'Share' : 'Shares'}
            </Badge>
          </div>

          <AlertBanner tone="danger" message={errorMessage} />
          <AlertBanner tone="success" message={noticeMessage} />

          {confirmTarget ? (
            <div
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: '0.875rem',
                padding: 'var(--space-3)',
                borderRadius: 'var(--radius-sm)',
                backgroundColor: 'var(--color-danger-soft)',
                border: '1px solid rgba(255, 100, 124, 0.35)',
              }}
            >
              <span
                aria-hidden="true"
                style={{
                  color: 'var(--color-danger)',
                  flexShrink: 0,
                  marginTop: '2px',
                }}
              >
                <AlertTriangle size={18} />
              </span>
              <p style={{ margin: 0, fontSize: 'var(--text-sm)', color: 'var(--color-text-primary)' }}>
                Revoke <strong>{confirmTarget.recipient_email}</strong>&apos;s{' '}
                <strong>{(confirmTarget.permission || 'view').toUpperCase()}</strong> access to{' '}
                <strong>&ldquo;{docName}&rdquo;</strong>? Other active recipients will keep their
                access.
              </p>
            </div>
          ) : loading ? (
            <p className="tv-empty-state" style={{ paddingBlock: '1.5rem' }}>
              Loading active recipients...
            </p>
          ) : shares.length === 0 ? (
            <p className="tv-empty-state" style={{ paddingBlock: '1.5rem' }}>
              No active shares remain for &ldquo;{docName}&rdquo;.
            </p>
          ) : (
            <ul className="tv-activity-list">
              {shares.map((share) => {
                const permUpper = (share.permission || 'view').toUpperCase();
                const isDownload = permUpper === 'DOWNLOAD';
                return (
                  <li key={share.id} className="tv-activity-item">
                    <div
                      className="tv-activity-item__content"
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '0.75rem',
                        flexWrap: 'wrap',
                      }}
                    >
                      <div style={{ minInlineSize: 0 }}>
                        <p className="tv-activity-item__title truncate">
                          {share.recipient_email}
                        </p>
                        <p className="tv-activity-item__meta">
                          {share.recipient_name || 'Registered User'} • Shared{' '}
                          {formatDocumentDate(share.created_at)}
                        </p>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <Badge
                          variant={getPermissionVariant(permUpper)}
                          icon={isDownload ? <Download size={12} /> : <Eye size={12} />}
                        >
                          {permUpper}
                        </Badge>
                        <Button
                          variant="danger-soft"
                          size="sm"
                          leftIcon={<ShieldOff size={13} />}
                          onClick={() => setConfirmTarget(share)}
                        >
                          Revoke
                        </Button>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </Modal>
  );
}
