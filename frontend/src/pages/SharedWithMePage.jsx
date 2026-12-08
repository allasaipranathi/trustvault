import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Download, Eye, RefreshCw, Search, Shield, ShieldOff } from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  Modal,
} from '../components/ui';
import { DocumentPreviewModal, FileTypeIcon } from '../components/vault';
import { PageHeader } from '../components/layout';
import { useAuth } from '../context/AuthContext';
import { useLayout } from '../hooks/useLayout';
import { usePageTitle } from '../hooks/usePageTitle';
import { documentService, shareService } from '../services';
import {
  getPermissionVariant,
  getShareRuleVariant,
} from '../utils/badgeVariants';
import {
  formatDocumentDate,
  formatFileSize,
  getFileTypeLabel,
} from '../utils/documentFormatters';
import './Pages.css';

const FILTER_OPTIONS = ['All', 'Active', 'Revoked', 'VIEW', 'DOWNLOAD'];

function mapIncomingShare(row) {
  const permissionUpper = (row.permission || 'view').toUpperCase();
  const fileType = getFileTypeLabel(row.original_name, row.mime_type);
  const status = row.status === 'revoked' ? 'revoked' : 'active';
  return {
    id: row.share_id,
    rawId: row.document_id,
    documentId: row.document_id,
    name: row.original_name,
    fileType,
    mimeType: row.mime_type,
    size: formatFileSize(row.size_bytes),
    ownerName: row.owner_name || 'Document Owner',
    ownerEmail: row.owner_email || '',
    sharedDate: formatDocumentDate(row.shared_at),
    revokedDate: row.revoked_at ? formatDocumentDate(row.revoked_at) : null,
    permission: permissionUpper,
    status,
  };
}

export function SharedWithMePage() {
  usePageTitle('Shared With Me');
  const { user } = useAuth();
  const { searchQuery, setSearchQuery } = useLayout();
  const [searchParams, setSearchParams] = useSearchParams();

  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [localSearch, setLocalSearch] = useState('');
  const [filterBy, setFilterBy] = useState('All');
  const [actionNotice, setActionNotice] = useState('');
  const [actionError, setActionError] = useState('');
  const [viewingId, setViewingId] = useState(null);
  const [downloadingId, setDownloadingId] = useState(null);
  const [previewItem, setPreviewItem] = useState(null);
  const [accessDeniedState, setAccessDeniedState] = useState(null);

  const loadSharedWithMe = useCallback(async () => {
    if (!user?.id) return;
    setLoading(true);
    setLoadError('');
    try {
      const response = await shareService.getSharedWithMe();
      const rows = response.data?.data?.shares || [];
      setItems(rows.map(mapIncomingShare));
    } catch (err) {
      setLoadError(err?.message || 'Unable to load documents shared with you.');
    } finally {
      setLoading(false);
    }
  }, [user?.id]);

  useEffect(() => {
    setItems([]);
    setAccessDeniedState(null);
    loadSharedWithMe();
  }, [loadSharedWithMe]);

  // Handle direct documentId query access attempts through backend /view authorization
  useEffect(() => {
    const requestedDocId = Number(searchParams.get('documentId'));
    if (!requestedDocId || loading) return;

    const matched = items.find((item) => item.documentId === requestedDocId);
    documentService.viewDocument(requestedDocId).catch((err) => {
      if (err?.status === 403 || err?.status === 404) {
        setAccessDeniedState({
          action: 'view',
          document: matched || {
            documentId: requestedDocId,
            name: `Document #${requestedDocId}`,
            ownerName: 'Document Owner',
          },
        });
      }
    });
  }, [searchParams, items, loading]);

  const effectiveQuery = (localSearch || searchQuery).trim().toLowerCase();

  const filteredItems = items.filter((doc) => {
    const matchesFilter =
      filterBy === 'All' ||
      (filterBy === 'Active' && doc.status === 'active') ||
      (filterBy === 'Revoked' && doc.status === 'revoked') ||
      ((filterBy === 'VIEW' || filterBy === 'DOWNLOAD') && doc.permission === filterBy);

    const matchesSearch =
      !effectiveQuery ||
      (doc.name || '').toLowerCase().includes(effectiveQuery) ||
      (doc.ownerName || '').toLowerCase().includes(effectiveQuery) ||
      (doc.ownerEmail || '').toLowerCase().includes(effectiveQuery);
    return matchesFilter && matchesSearch;
  });

  const activeCount = items.filter((item) => item.status === 'active').length;

  const handleClearFilters = () => {
    setFilterBy('All');
    setLocalSearch('');
    setSearchQuery('');
  };

  const handleCloseAccessDenied = async () => {
    setAccessDeniedState(null);
    if (searchParams.has('documentId')) {
      searchParams.delete('documentId');
      setSearchParams(searchParams, { replace: true });
    }
    await loadSharedWithMe();
  };

  const handleView = async (item) => {
    if (!item?.documentId || viewingId === item.documentId) return;
    setActionError('');
    setActionNotice('');

    if (item.status === 'active') {
      setPreviewItem(item);
      return;
    }

    // For revoked items, still call the real authenticated View API so backend enforces 403.
    setViewingId(item.documentId);
    try {
      await documentService.viewDocument(item.documentId);
      // In case owner re-shared right before click, refresh and show preview normally
      await loadSharedWithMe();
      setPreviewItem({ ...item, status: 'active' });
    } catch (err) {
      if (err?.status === 403) {
        setAccessDeniedState({ action: 'view', document: item });
      } else {
        setActionError(
          err?.message || `Unable to view "${item.name}". Please try again.`
        );
      }
    } finally {
      setViewingId(null);
    }
  };

  const handleDownload = async (item) => {
    if (!item?.documentId || downloadingId === item.documentId) return;
    setActionError('');
    setActionNotice('');

    if (item.status === 'active' && item.permission !== 'DOWNLOAD') {
      setActionError(
        `Download is disabled for "${item.name}". You currently hold VIEW permission only.`
      );
      return;
    }

    // Always send the authenticated Download API request (including for revoked shares).
    setDownloadingId(item.documentId);
    try {
      const response = await documentService.downloadDocument(item.documentId);
      const headerDisp = response.headers?.['content-disposition'] || '';
      const filenameMatch = headerDisp.match(/filename="?([^";]+)"?/i);
      const downloadName = filenameMatch?.[1] || item.name || 'document';

      const blobUrl = URL.createObjectURL(response.data);
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = downloadName;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);

      setActionNotice(`Downloaded "${downloadName}" securely.`);
    } catch (err) {
      if (err?.status === 403) {
        setPreviewItem(null);
        setAccessDeniedState({ action: 'download', document: item });
        await loadSharedWithMe();
      } else {
        setActionError(
          err?.message || `Unable to download "${item.name}". Please try again.`
        );
      }
    } finally {
      setDownloadingId(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Shared With Me"
        subtitle="Documents shared with you by collaborators, including active access and revoked share notices."
        badge={
          <Badge variant="lavender" icon={<Shield size={12} />}>
            {activeCount} Active • {items.length - activeCount} Revoked
          </Badge>
        }
        actions={
          <Button
            variant="secondary"
            size="sm"
            leftIcon={<RefreshCw size={14} />}
            loading={loading}
            onClick={loadSharedWithMe}
          >
            Refresh
          </Button>
        }
      />

      <Card>
        <CardHeader
          title="Incoming Shared Documents"
          subtitle="Assigned VIEW or DOWNLOAD permission is enforced on every backend request; revoked shares stay marked REVOKED"
        />
        <CardBody>
          <div className="tv-toolbar">
            <div className="tv-filter-pills" role="group" aria-label="Filter incoming shares">
              {FILTER_OPTIONS.map((opt) => (
                <button
                  key={opt}
                  type="button"
                  className={`tv-filter-pill ${filterBy === opt ? 'is-active' : ''}`}
                  onClick={() => setFilterBy(opt)}
                >
                  {opt}
                </button>
              ))}
            </div>

            <label className="tv-inline-search">
              <span className="sr-only">Filter shared documents</span>
              <Search size={15} className="tv-inline-search__icon" aria-hidden="true" />
              <input
                type="search"
                className="tv-input tv-inline-search__input"
                placeholder="Search document or owner..."
                value={localSearch}
                onChange={(e) => setLocalSearch(e.target.value)}
              />
            </label>
          </div>

          <AlertBanner
            tone="danger"
            message={loadError || actionError}
            style={{ marginBottom: 'var(--space-4)' }}
          />

          <AlertBanner
            message={actionNotice}
            style={{ marginBottom: 'var(--space-4)' }}
          />

          {loading ? (
            <div className="tv-empty-state">
              <p>Loading incoming shared documents...</p>
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="tv-empty-state">
              <p style={{ marginBottom: '0.75rem' }}>
                {items.length === 0
                  ? 'No documents have been shared with your account yet.'
                  : 'No incoming shared documents match your search or filter.'}
              </p>
              {items.length > 0 && (
                <Button variant="secondary" size="sm" onClick={handleClearFilters}>
                  Clear filters
                </Button>
              )}
            </div>
          ) : (
            <div className="tv-table-wrap">
              <table className="tv-table">
                <thead>
                  <tr>
                    <th>Document Name</th>
                    <th>File Type</th>
                    <th>Owner Name</th>
                    <th>Shared Date</th>
                    <th>Permission Level</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredItems.map((item) => {
                    const isRevoked = item.status === 'revoked';
                    const downloadDisabled =
                      (!isRevoked && item.permission !== 'DOWNLOAD') ||
                      downloadingId === item.documentId;
                    const statusLabel = isRevoked ? 'Revoked' : 'Active';
                    return (
                      <tr key={item.id}>
                        <td>
                          <div className="tv-file-cell">
                            <FileTypeIcon fileType={item.fileType} />
                            <div>
                              <div className="tv-file-cell__name">{item.name}</div>
                              <div className="tv-file-cell__meta">{item.size}</div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <Badge variant="lavender">{item.fileType}</Badge>
                        </td>
                        <td>
                          <div className="tv-file-cell__name">{item.ownerName}</div>
                          <div className="tv-file-cell__meta">{item.ownerEmail}</div>
                        </td>
                        <td className="tabular-nums">
                          <div>{item.sharedDate}</div>
                          {isRevoked && item.revokedDate && (
                            <div className="tv-file-cell__meta">
                              Revoked: {item.revokedDate}
                            </div>
                          )}
                        </td>
                        <td>
                          <Badge
                            variant={getPermissionVariant(item.permission)}
                            icon={
                              item.permission === 'DOWNLOAD' ? (
                                <Download size={12} />
                              ) : (
                                <Eye size={12} />
                              )
                            }
                          >
                            {item.permission}
                          </Badge>
                        </td>
                        <td>
                          <Badge variant={getShareRuleVariant(statusLabel)} dot>
                            {statusLabel.toUpperCase()}
                          </Badge>
                        </td>
                        <td>
                          <div className="tv-row-actions">
                            <Button
                              variant="secondary"
                              size="sm"
                              leftIcon={<Eye size={14} />}
                              loading={viewingId === item.documentId}
                              disabled={viewingId === item.documentId}
                              onClick={() => handleView(item)}
                            >
                              View
                            </Button>
                            <Button
                              variant="primary"
                              size="sm"
                              leftIcon={<Download size={14} />}
                              loading={downloadingId === item.documentId}
                              disabled={downloadDisabled}
                              title={
                                !isRevoked && item.permission !== 'DOWNLOAD'
                                  ? 'Download unavailable with VIEW permission'
                                  : `Download ${item.name}`
                              }
                              onClick={() => handleDownload(item)}
                            >
                              Download
                            </Button>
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
        isOpen={Boolean(previewItem)}
        documentItem={previewItem}
        onClose={() => setPreviewItem(null)}
        onDownload={handleDownload}
        onAccessDenied={(deniedItem) => {
          setPreviewItem(null);
          setAccessDeniedState({
            action: 'view',
            document: deniedItem || previewItem,
          });
          loadSharedWithMe();
        }}
        downloading={Boolean(previewItem && downloadingId === previewItem.documentId)}
        permission={previewItem?.permission || 'VIEW'}
        ownerLabel={previewItem?.ownerName}
      />

      <Modal
        isOpen={Boolean(accessDeniedState)}
        onClose={handleCloseAccessDenied}
        title="Access Denied"
        subtitle={
          accessDeniedState?.document?.name
            ? `Document: ${accessDeniedState.document.name}`
            : undefined
        }
        size="sm"
        footer={
          <Button variant="primary" onClick={handleCloseAccessDenied}>
            Back to Shared With Me
          </Button>
        }
      >
        <div
          role="alert"
          style={{
            display: 'flex',
            alignItems: 'flex-start',
            gap: '0.875rem',
            padding: '1rem',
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
              {accessDeniedState?.action === 'download'
                ? 'The document owner has revoked your access. You can no longer download this document.'
                : 'The document owner has revoked your access. You can no longer view this document.'}
            </p>
          </div>
        </div>
      </Modal>
    </div>
  );
}
