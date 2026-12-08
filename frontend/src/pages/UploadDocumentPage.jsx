import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CheckCircle2,
  Download,
  Eye,
  Lock,
  Share2,
  ShieldCheck,
  ShieldOff,
} from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
} from '../components/ui';
import { PageHeader } from '../components/layout';
import {
  ConfirmActionModal,
  DocumentPreviewModal,
  DocumentUploadWidget,
  FileTypeIcon,
  RevokeDocumentSharesModal,
  ShareDocumentForm,
  ShareDocumentModal,
} from '../components/vault';
import { usePageTitle } from '../hooks/usePageTitle';
import { documentService, shareService } from '../services';
import { getPermissionVariant, getSharingStatusVariant } from '../utils/badgeVariants';
import {
  formatDocumentDate,
  formatFileSize,
  getFileTypeLabel,
} from '../utils/documentFormatters';
import './Pages.css';

function mapUploadRowItem(doc, shareCountsByDocId) {
  const fileType = getFileTypeLabel(doc.original_name, doc.mime_type);
  const sharesCount = shareCountsByDocId[doc.id] || 0;
  return {
    rawId: doc.id,
    name: doc.original_name,
    fileType,
    mimeType: doc.mime_type,
    size: formatFileSize(doc.size_bytes),
    sharingStatus: sharesCount > 0 ? 'Shared' : 'Private',
    sharesCount,
  };
}

export function UploadDocumentPage() {
  usePageTitle('Upload Document');
  const navigate = useNavigate();

  const [documents, setDocuments] = useState([]);
  const [shareCountsByDocId, setShareCountsByDocId] = useState({});
  const [docsLoading, setDocsLoading] = useState(true);
  const [docsError, setDocsError] = useState('');

  const [uploadedDocument, setUploadedDocument] = useState(null);
  const [grantedShares, setGrantedShares] = useState([]);
  const [skippedDocName, setSkippedDocName] = useState('');

  const [previewDoc, setPreviewDoc] = useState(null);
  const [modalShareDoc, setModalShareDoc] = useState(null);
  const [revokeDoc, setRevokeDoc] = useState(null);
  const [inlineRevokeTarget, setInlineRevokeTarget] = useState(null);
  const [isInlineRevoking, setIsInlineRevoking] = useState(false);

  const [downloadingId, setDownloadingId] = useState(null);
  const [listNotice, setListNotice] = useState('');
  const [listError, setListError] = useState('');

  const fetchDocuments = useCallback(async () => {
    setDocsError('');
    try {
      const [docsRes, sharesRes] = await Promise.all([
        documentService.getDocuments(),
        shareService.getSharedByMe().catch(() => ({ data: { data: { shares: [] } } })),
      ]);
      setDocuments(docsRes.data?.data?.documents || []);
      const activeShares = sharesRes.data?.data?.shares || [];
      const counts = activeShares.reduce((acc, item) => {
        acc[item.document_id] = (acc[item.document_id] || 0) + 1;
        return acc;
      }, {});
      setShareCountsByDocId(counts);
    } catch (err) {
      setDocsError(err?.message || 'Unable to load uploaded documents.');
    } finally {
      setDocsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchDocuments();
  }, [fetchDocuments]);

  const handleUploadSuccess = async (uploadedDoc) => {
    setUploadedDocument(uploadedDoc || null);
    setGrantedShares([]);
    setSkippedDocName('');
    await fetchDocuments();
  };

  const handleImmediateShareSuccess = async (createdShare) => {
    if (!createdShare) return;
    setGrantedShares((prev) => [createdShare, ...prev]);
    await fetchDocuments();
  };

  const handleSkipShare = () => {
    setSkippedDocName(uploadedDocument?.original_name || 'your uploaded document');
    setUploadedDocument(null);
    setGrantedShares([]);
  };

  const handleModalShareSuccess = async (createdShare) => {
    if (!createdShare) return;
    setListError('');
    setListNotice(
      `Shared "${createdShare.document_name}" with ${createdShare.recipient_email} (${(
        createdShare.permission || 'view'
      ).toUpperCase()}).`
    );
    await fetchDocuments();
  };

  const handleDownload = async (docItem) => {
    if (!docItem?.rawId || downloadingId === docItem.rawId) return;
    setListError('');
    setListNotice('');
    setDownloadingId(docItem.rawId);

    try {
      const response = await documentService.downloadDocument(docItem.rawId);
      const headerDisp = response.headers?.['content-disposition'] || '';
      const filenameMatch = headerDisp.match(/filename="?([^";]+)"?/i);
      const downloadName = filenameMatch?.[1] || docItem.name || 'document';

      const blobUrl = URL.createObjectURL(response.data);
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = downloadName;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);

      setListNotice(`Downloaded "${downloadName}" securely.`);
    } catch (err) {
      setListError(
        err?.message || `Failed to download "${docItem.name}". Please verify your access.`
      );
    } finally {
      setDownloadingId(null);
    }
  };

  const handleRevokeModalSuccess = async ({ document: targetDoc, share, alreadyRevoked }) => {
    setListError('');
    setListNotice(
      alreadyRevoked
        ? `${share?.recipient_email || 'Recipient'} already had access revoked for "${targetDoc?.name || 'document'}".`
        : `Revoked ${share?.recipient_email || 'recipient'}'s access to "${targetDoc?.name || 'document'}" immediately.`
    );
    if (share?.id) {
      setGrantedShares((prev) => prev.filter((item) => item.id !== share.id));
    }
    await fetchDocuments();
  };

  const handleConfirmInlineRevoke = async () => {
    if (!inlineRevokeTarget || isInlineRevoking) return;
    setListError('');
    setListNotice('');
    setIsInlineRevoking(true);

    try {
      const response = await shareService.revokeShare(inlineRevokeTarget.id);
      const alreadyRevoked = Boolean(response.data?.data?.already_revoked);
      setGrantedShares((prev) =>
        prev.filter((item) => item.id !== inlineRevokeTarget.id)
      );
      setListNotice(
        alreadyRevoked
          ? `${inlineRevokeTarget.recipient_email} already had access revoked for "${inlineRevokeTarget.document_name}".`
          : `Revoked ${inlineRevokeTarget.recipient_email}'s access to "${inlineRevokeTarget.document_name}" immediately.`
      );
      setInlineRevokeTarget(null);
      await fetchDocuments();
    } catch (err) {
      setListError(
        err?.message || 'Unable to revoke share access. Please try again.'
      );
      setInlineRevokeTarget(null);
    } finally {
      setIsInlineRevoking(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Upload Document"
        subtitle="Upload allowlisted documents securely and optionally grant View Only or Download access immediately beside your upload."
        badge={
          <Badge variant="lavender" icon={<Lock size={12} />}>
            CSRF &amp; Signature Protected
          </Badge>
        }
        actions={
          <Button variant="secondary" size="sm" onClick={() => navigate('/documents')}>
            My Documents ({documents.length})
          </Button>
        }
      />

      {/* Side-by-side Upload & Immediate Sharing Grid (responsive single-column < 960px) */}
      <div className="tv-two-col-grid" style={{ marginBottom: 'var(--space-6)' }}>
        <Card gradientAccent>
          <CardHeader
            title="1. Select & Upload Document"
            subtitle="Allowed formats: PDF, TXT, CSV, PNG, JPG/JPEG, DOCX, XLSX (max 10 MB)"
          />
          <CardBody>
            <DocumentUploadWidget onUploadSuccess={handleUploadSuccess} />
          </CardBody>
        </Card>

        <Card gradientAccent={Boolean(uploadedDocument)}>
          <CardHeader
            title="2. Share This Document"
            subtitle={
              uploadedDocument
                ? `Uploaded "${uploadedDocument.original_name}" — grant View Only or Download access now, or skip for later`
                : 'Upload a file on the left to immediately share it with a registered user'
            }
            action={
              uploadedDocument ? (
                <Badge variant="success" icon={<CheckCircle2 size={12} />}>
                  Ready to Share
                </Badge>
              ) : (
                <Badge variant="lavender" icon={<Share2 size={12} />}>
                  Optional Step
                </Badge>
              )
            }
          />
          <CardBody>
            {uploadedDocument ? (
              <div className="tv-form-stack">
                <ShareDocumentForm
                  formId="tv-upload-immediate-share-form"
                  documentItem={uploadedDocument}
                  showUploadedBadge
                  keepOpenOnSuccess
                  onShareSuccess={handleImmediateShareSuccess}
                  onSkip={handleSkipShare}
                />

                {grantedShares.length > 0 && (
                  <div className="tv-form-stack" style={{ marginTop: 'var(--space-2)' }}>
                    <span className="tv-field__label">
                      Active Grants Created for This Document
                    </span>
                    <ul className="tv-activity-list">
                      {grantedShares.map((grant) => {
                        const permUpper = (grant.permission || 'view').toUpperCase();
                        return (
                          <li key={grant.id} className="tv-activity-item">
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
                                  {grant.recipient_email}
                                </p>
                                <p className="tv-activity-item__meta">
                                  {grant.recipient_name || 'Registered TrustVault User'}
                                </p>
                              </div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                                <Badge variant={getPermissionVariant(permUpper)}>
                                  {permUpper}
                                </Badge>
                                <Button
                                  type="button"
                                  variant="danger-soft"
                                  size="sm"
                                  leftIcon={<ShieldOff size={13} />}
                                  onClick={() => setInlineRevokeTarget(grant)}
                                >
                                  Revoke
                                </Button>
                              </div>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}
              </div>
            ) : (
              <div className="tv-form-stack">
                {skippedDocName && (
                  <AlertBanner
                    tone="info"
                    message={`Kept "${skippedDocName}" private for now. You can share it anytime from My Documents or the list below.`}
                  />
                )}
                <div className="tv-preview-box__placeholder">
                  <strong
                    style={{
                      display: 'block',
                      marginBottom: '0.5rem',
                      color: 'var(--color-text-primary)',
                    }}
                  >
                    Private by Default
                  </strong>
                  <p style={{ margin: 0 }}>
                    Documents remain private until you explicitly confirm a recipient
                    email and choose <strong>View Only</strong> or{' '}
                    <strong>Download</strong> access. Upload a file on the left to share
                    immediately, or manage sharing later in My Documents.
                  </p>
                </div>
                <div>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => navigate('/documents')}
                  >
                    Open My Documents
                  </Button>
                </div>
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Refreshed Uploaded Documents List */}
      <Card>
        <CardHeader
          title="Uploaded Vault Documents"
          subtitle="Automatically refreshes after each verified upload, share, or revocation"
          action={
            <Badge variant="cyan" icon={<ShieldCheck size={12} />}>
              Private Storage
            </Badge>
          }
        />
        <CardBody>
          <AlertBanner
            tone="danger"
            message={docsError || listError}
            style={{ marginBottom: 'var(--space-3)' }}
          />
          <AlertBanner
            tone="success"
            message={listNotice}
            style={{ marginBottom: 'var(--space-3)' }}
          />

          {docsLoading ? (
            <p className="tv-empty-state" style={{ paddingBlock: '2rem' }}>
              Loading your uploaded documents...
            </p>
          ) : documents.length === 0 ? (
            <p className="tv-empty-state" style={{ paddingBlock: '2rem' }}>
              No documents uploaded yet. Select a valid file above to store it in your
              private TrustVault storage.
            </p>
          ) : (
            <div className="tv-table-wrap">
              <table className="tv-table">
                <thead>
                  <tr>
                    <th>File Name</th>
                    <th>Format</th>
                    <th>Size</th>
                    <th>Status</th>
                    <th>Uploaded</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {documents.map((doc) => {
                    const rowItem = mapUploadRowItem(doc, shareCountsByDocId);
                    return (
                      <tr key={doc.id}>
                        <td>
                          <div className="tv-file-cell">
                            <FileTypeIcon fileType={rowItem.fileType} />
                            <div style={{ minInlineSize: 0 }}>
                              <div className="tv-file-cell__name truncate">
                                {doc.original_name}
                              </div>
                              <div className="tv-file-cell__meta">
                                SHA-256: {doc.checksum_sha256?.slice(0, 12)}…
                              </div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <Badge variant="lavender">{rowItem.fileType}</Badge>
                        </td>
                        <td className="tabular-nums">{rowItem.size}</td>
                        <td>
                          <Badge
                            variant={getSharingStatusVariant(rowItem.sharingStatus)}
                            dot
                          >
                            {rowItem.sharingStatus}
                            {rowItem.sharesCount > 0 ? ` (${rowItem.sharesCount})` : ''}
                          </Badge>
                        </td>
                        <td className="tabular-nums">
                          {formatDocumentDate(doc.uploaded_at)}
                        </td>
                        <td>
                          <div className="tv-row-actions">
                            <Button
                              variant="secondary"
                              size="sm"
                              leftIcon={<Eye size={14} />}
                              onClick={() => setPreviewDoc(rowItem)}
                            >
                              View
                            </Button>
                            <Button
                              variant="secondary"
                              size="sm"
                              leftIcon={<Download size={14} />}
                              loading={downloadingId === doc.id}
                              disabled={downloadingId === doc.id}
                              onClick={() => handleDownload(rowItem)}
                            >
                              Download
                            </Button>
                            <Button
                              variant="soft"
                              size="sm"
                              leftIcon={<Share2 size={14} />}
                              onClick={() => setModalShareDoc(rowItem)}
                            >
                              Share
                            </Button>
                            {rowItem.sharesCount > 0 && (
                              <Button
                                variant="danger-soft"
                                size="sm"
                                leftIcon={<ShieldOff size={14} />}
                                onClick={() => setRevokeDoc(rowItem)}
                              >
                                Revoke
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardBody>
      </Card>

      <DocumentPreviewModal
        isOpen={Boolean(previewDoc)}
        documentItem={previewDoc}
        onClose={() => setPreviewDoc(null)}
        onDownload={handleDownload}
        downloading={Boolean(previewDoc && downloadingId === previewDoc.rawId)}
        permission="DOWNLOAD"
      />

      <ShareDocumentModal
        isOpen={Boolean(modalShareDoc)}
        documentItem={modalShareDoc}
        onClose={() => setModalShareDoc(null)}
        onShareSuccess={handleModalShareSuccess}
      />

      <RevokeDocumentSharesModal
        isOpen={Boolean(revokeDoc)}
        documentItem={revokeDoc}
        onClose={() => setRevokeDoc(null)}
        onRevokeSuccess={handleRevokeModalSuccess}
      />

      <ConfirmActionModal
        isOpen={Boolean(inlineRevokeTarget)}
        onClose={() => setInlineRevokeTarget(null)}
        onConfirm={handleConfirmInlineRevoke}
        closeOnConfirm={false}
        loading={isInlineRevoking}
        title="Confirm Share Revocation"
        subtitle="Immediate database revocation"
        message={
          inlineRevokeTarget
            ? `Revoke ${inlineRevokeTarget.recipient_email}'s ${(
                inlineRevokeTarget.permission || 'view'
              ).toUpperCase()} access to "${inlineRevokeTarget.document_name}"? They will lose access immediately.`
            : ''
        }
        confirmLabel="Revoke Access"
      />
    </div>
  );
}
