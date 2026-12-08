import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Download,
  Eye,
  History,
  LayoutGrid,
  List,
  MoreVertical,
  Search,
  Share2,
  ShieldOff,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
} from '../components/ui';
import {
  ConfirmActionModal,
  DocumentPreviewModal,
  FileTypeIcon,
  RevokeDocumentSharesModal,
  ShareDocumentModal,
} from '../components/vault';
import { PageHeader } from '../components/layout';
import { useAuth } from '../context/AuthContext';
import { useLayout } from '../hooks/useLayout';
import { usePageTitle } from '../hooks/usePageTitle';
import { documentService, shareService } from '../services';
import {
  formatDocumentDate,
  formatFileSize,
  getFileTypeLabel,
} from '../utils/documentFormatters';
import { getSharingStatusVariant } from '../utils/badgeVariants';
import './Pages.css';

const FILE_TYPES = ['All', 'PDF', 'DOCX', 'XLSX', 'PNG', 'JPG', 'TXT', 'CSV'];

function mapApiDocument(doc, fallbackOwner, shareCountsByDocId) {
  const uploadedAt = doc.uploaded_at ? new Date(doc.uploaded_at) : null;
  const daysAgo =
    uploadedAt && !Number.isNaN(uploadedAt.getTime())
      ? Math.max(0, Math.floor((Date.now() - uploadedAt.getTime()) / (1000 * 60 * 60 * 24)))
      : 0;
  const fileType = getFileTypeLabel(doc.original_name, doc.mime_type);
  const normalizedType = fileType === 'JPEG' ? 'JPG' : fileType;
  const sharesCount = shareCountsByDocId[doc.id] || 0;

  return {
    id: `DOC-${doc.id}`,
    rawId: doc.id,
    name: doc.original_name,
    fileType: normalizedType,
    mimeType: doc.mime_type,
    size: formatFileSize(doc.size_bytes),
    uploadDate: formatDocumentDate(doc.uploaded_at),
    sortDate: doc.uploaded_at || '',
    daysAgo,
    owner: doc.owner_name || fallbackOwner || 'You',
    sharingStatus: sharesCount > 0 ? 'Shared' : 'Private',
    sharesCount,
  };
}

function DocumentActionMenu({ doc, onView, onDownload, onShare, onAuditTrail, onRevoke, onDelete }) {
  const [open, setOpen] = useState(false);
  const menuRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;

    const handleOutside = (event) => {
      if (menuRef.current && !menuRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    const handleEsc = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };

    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleEsc);
    };
  }, [open]);

  return (
    <div className="tv-action-menu-wrap" ref={menuRef}>
      <button
        type="button"
        className="tv-action-menu-trigger"
        aria-label={`Document actions for ${doc.name}`}
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={() => setOpen((prev) => !prev)}
      >
        <MoreVertical size={15} />
      </button>

      {open && (
        <div className="tv-action-menu" role="menu">
          <button
            type="button"
            className="tv-action-menu__item"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onView(doc);
            }}
          >
            <Eye size={14} />
            <span>View Document</span>
          </button>
          <button
            type="button"
            className="tv-action-menu__item"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onDownload(doc);
            }}
          >
            <Download size={14} />
            <span>Download</span>
          </button>
          <button
            type="button"
            className="tv-action-menu__item"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onShare(doc);
            }}
          >
            <Share2 size={14} />
            <span>Share Access</span>
          </button>
          <button
            type="button"
            className="tv-action-menu__item"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onAuditTrail(doc);
            }}
          >
            <History size={14} />
            <span>Audit Trail</span>
          </button>
          {doc.sharesCount > 0 && (
            <button
              type="button"
              className="tv-action-menu__item tv-action-menu__item--danger"
              role="menuitem"
              onClick={() => {
                setOpen(false);
                onRevoke(doc);
              }}
            >
              <ShieldOff size={14} />
              <span>Revoke Access</span>
            </button>
          )}
          <button
            type="button"
            className="tv-action-menu__item tv-action-menu__item--danger"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onDelete(doc);
            }}
          >
            <Trash2 size={14} />
            <span>Delete</span>
          </button>
        </div>
      )}
    </div>
  );
}

export function MyDocumentsPage() {
  usePageTitle('My Documents');
  const navigate = useNavigate();
  const { user } = useAuth();
  const { searchQuery, setSearchQuery } = useLayout();

  const [documents, setDocuments] = useState([]);
  const [docsLoading, setDocsLoading] = useState(true);
  const [docsError, setDocsError] = useState('');
  const [localSearch, setLocalSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('All');
  const [dateFilter, setDateFilter] = useState('all');
  const [sortBy, setSortBy] = useState('date-desc');
  const [viewMode, setViewMode] = useState('grid');
  const [actionNotice, setActionNotice] = useState('');
  const [actionError, setActionError] = useState('');
  const [downloadingId, setDownloadingId] = useState(null);

  const [previewDoc, setPreviewDoc] = useState(null);
  const [shareDoc, setShareDoc] = useState(null);
  const [revokeDoc, setRevokeDoc] = useState(null);
  const [deleteDoc, setDeleteDoc] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadDocuments = useCallback(async () => {
    setDocsError('');
    try {
      const [docsRes, sharesRes] = await Promise.all([
        documentService.getDocuments(),
        shareService.getSharedByMe().catch(() => ({ data: { data: { shares: [] } } })),
      ]);
      const rows = docsRes.data?.data?.documents || [];
      const shareRows = sharesRes.data?.data?.shares || [];
      const shareCounts = shareRows.reduce((acc, item) => {
        acc[item.document_id] = (acc[item.document_id] || 0) + 1;
        return acc;
      }, {});
      setDocuments(rows.map((row) => mapApiDocument(row, user?.name, shareCounts)));
    } catch (err) {
      setDocsError(err?.message || 'Unable to load your documents.');
    } finally {
      setDocsLoading(false);
    }
  }, [user?.name]);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  const effectiveQuery = (localSearch || searchQuery).trim().toLowerCase();

  const filteredDocs = documents
    .filter((doc) => {
      const matchesType = typeFilter === 'All' || doc.fileType === typeFilter;
      const matchesDate =
        dateFilter === 'all' ||
        (dateFilter === '7d' && doc.daysAgo <= 7) ||
        (dateFilter === '30d' && doc.daysAgo <= 30) ||
        (dateFilter === 'older' && doc.daysAgo > 30);
      const matchesSearch =
        !effectiveQuery ||
        doc.name.toLowerCase().includes(effectiveQuery) ||
        doc.fileType.toLowerCase().includes(effectiveQuery) ||
        doc.owner.toLowerCase().includes(effectiveQuery) ||
        doc.id.toLowerCase().includes(effectiveQuery);

      return matchesType && matchesDate && matchesSearch;
    })
    .sort((a, b) => {
      if (sortBy === 'name-asc') return a.name.localeCompare(b.name);
      if (sortBy === 'name-desc') return b.name.localeCompare(a.name);
      if (sortBy === 'date-asc') return a.sortDate.localeCompare(b.sortDate);
      return b.sortDate.localeCompare(a.sortDate);
    });

  const handleClearFilters = () => {
    setTypeFilter('All');
    setDateFilter('all');
    setSortBy('date-desc');
    setLocalSearch('');
    setSearchQuery('');
  };

  const handleDownload = async (doc) => {
    if (!doc?.rawId || downloadingId === doc.rawId) return;
    setActionError('');
    setActionNotice('');
    setDownloadingId(doc.rawId);

    try {
      const response = await documentService.downloadDocument(doc.rawId);
      const headerDisp = response.headers?.['content-disposition'] || '';
      const filenameMatch = headerDisp.match(/filename="?([^";]+)"?/i);
      const downloadName = filenameMatch?.[1] || doc.name || 'document';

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
      setActionError(
        err?.message || `Failed to download "${doc.name}". Please verify your access.`
      );
    } finally {
      setDownloadingId(null);
    }
  };

  const handleShareSuccess = async (createdShare) => {
    setActionError('');
    const permLabel = (createdShare?.permission || 'view').toUpperCase();
    setActionNotice(
      `Shared "${createdShare?.document_name || 'document'}" with ${createdShare?.recipient_email || 'recipient'} (${permLabel}).`
    );
    await loadDocuments();
  };

  const handleRevokeSuccess = async ({ document: targetDoc, share, alreadyRevoked }) => {
    setActionError('');
    setActionNotice(
      alreadyRevoked
        ? `${share?.recipient_email || 'Recipient'} already had access revoked for "${targetDoc?.name || 'document'}".`
        : `Revoked ${share?.recipient_email || 'recipient'}'s access to "${targetDoc?.name || 'document'}" immediately.`
    );
    await loadDocuments();
  };

  const handleConfirmDelete = async () => {
    if (!deleteDoc || isDeleting) return;
    const targetDoc = deleteDoc;
    setIsDeleting(true);
    setActionError('');
    try {
      const response = await documentService.deleteDocument(targetDoc.rawId);
      const alreadyDeleted = Boolean(response?.data?.data?.already_deleted);
      setDeleteDoc(null);
      if (previewDoc?.rawId === targetDoc.rawId) {
        setPreviewDoc(null);
      }
      if (shareDoc?.rawId === targetDoc.rawId) {
        setShareDoc(null);
      }
      if (revokeDoc?.rawId === targetDoc.rawId) {
        setRevokeDoc(null);
      }
      setActionNotice(
        alreadyDeleted
          ? `"${targetDoc.name}" was already deleted.`
          : `"${targetDoc.name}" deleted successfully. Audit history and sharing records remain preserved.`
      );
      await loadDocuments();
    } catch (err) {
      setDeleteDoc(null);
      setActionError(err?.message || `Failed to delete "${targetDoc.name}".`);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="My Documents"
        subtitle="Cloud file management workspace with format filters, sorting, and grid/list views."
        badge={<Badge variant="primary">{documents.length} Files</Badge>}
        actions={
          <Button
            variant="primary"
            leftIcon={<UploadCloud size={16} />}
            onClick={() => navigate('/upload')}
          >
            Upload Document
          </Button>
        }
      />

      <Card>
        <CardHeader
          title="Document Vault"
          subtitle="Filter by file type or upload date, sort by name or date, and switch between Grid and List views"
          action={
            <div className="tv-view-toggle" role="group" aria-label="View layout">
              <button
                type="button"
                className={`tv-view-toggle__btn ${viewMode === 'grid' ? 'is-active' : ''}`}
                onClick={() => setViewMode('grid')}
              >
                <LayoutGrid size={14} />
                <span>Grid</span>
              </button>
              <button
                type="button"
                className={`tv-view-toggle__btn ${viewMode === 'list' ? 'is-active' : ''}`}
                onClick={() => setViewMode('list')}
              >
                <List size={14} />
                <span>List</span>
              </button>
            </div>
          }
        />
        <CardBody>
          {/* File Type Filter Pills */}
          <div className="tv-toolbar" style={{ marginBottom: 'var(--space-3)' }}>
            <div className="tv-filter-pills" role="group" aria-label="Filter by file type">
              {FILE_TYPES.map((type) => (
                <button
                  key={type}
                  type="button"
                  className={`tv-filter-pill ${typeFilter === type ? 'is-active' : ''}`}
                  onClick={() => setTypeFilter(type)}
                >
                  {type}
                </button>
              ))}
            </div>
          </div>

          {/* Search, Date Filter & Sort Controls */}
          <div className="tv-file-controls">
            <label className="tv-inline-search">
              <span className="sr-only">Search documents</span>
              <Search size={15} className="tv-inline-search__icon" aria-hidden="true" />
              <input
                type="search"
                className="tv-input tv-inline-search__input"
                placeholder="Search file name, type, owner..."
                value={localSearch}
                onChange={(e) => setLocalSearch(e.target.value)}
              />
            </label>

            <div className="tv-file-controls__filters">
              <select
                aria-label="Filter by upload date"
                className="tv-select tv-select--compact"
                value={dateFilter}
                onChange={(e) => setDateFilter(e.target.value)}
              >
                <option value="all">All Dates</option>
                <option value="7d">Last 7 Days</option>
                <option value="30d">Last 30 Days</option>
                <option value="older">Older than 30 Days</option>
              </select>

              <select
                aria-label="Sort documents"
                className="tv-select tv-select--compact"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
              >
                <option value="date-desc">Newest First</option>
                <option value="date-asc">Oldest First</option>
                <option value="name-asc">Name (A–Z)</option>
                <option value="name-desc">Name (Z–A)</option>
              </select>
            </div>
          </div>

          <AlertBanner
            tone="danger"
            message={docsError || actionError}
            style={{ marginBottom: 'var(--space-4)' }}
          />

          <AlertBanner
            message={actionNotice}
            style={{ marginBottom: 'var(--space-4)' }}
          />

          {docsLoading ? (
            <div className="tv-empty-state">
              <p>Loading your private documents...</p>
            </div>
          ) : filteredDocs.length === 0 ? (
            <div className="tv-empty-state">
              <p style={{ marginBottom: '0.75rem' }}>
                No documents match your current search, type, or date filters.
              </p>
              <Button variant="secondary" size="sm" onClick={handleClearFilters}>
                Clear filters
              </Button>
            </div>
          ) : viewMode === 'grid' ? (
            <div className="tv-file-grid">
              {filteredDocs.map((doc) => (
                <article key={doc.id} className="tv-file-card">
                  <div>
                    <div className="tv-file-card__top">
                      <FileTypeIcon fileType={doc.fileType} />
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <Badge variant="lavender">{doc.fileType}</Badge>
                        <DocumentActionMenu
                          doc={doc}
                          onView={setPreviewDoc}
                          onDownload={handleDownload}
                          onShare={setShareDoc}
                          onAuditTrail={(item) => navigate(`/audit-trail?documentId=${item.rawId}`)}
                          onRevoke={setRevokeDoc}
                          onDelete={setDeleteDoc}
                        />
                      </div>
                    </div>

                    <h3 className="tv-file-card__title">{doc.name}</h3>
                  </div>

                  <div className="tv-file-card__meta-grid">
                    <div>
                      <span className="tv-file-card__meta-label">Size</span>
                      <span className="tv-file-card__meta-val tabular-nums">
                        {doc.size}
                      </span>
                    </div>
                    <div>
                      <span className="tv-file-card__meta-label">Upload Date</span>
                      <span className="tv-file-card__meta-val tabular-nums">
                        {doc.uploadDate}
                      </span>
                    </div>
                    <div>
                      <span className="tv-file-card__meta-label">Owner</span>
                      <span className="tv-file-card__meta-val truncate">
                        {doc.owner}
                      </span>
                    </div>
                    <div>
                      <span className="tv-file-card__meta-label">Status</span>
                      <span className="tv-file-card__meta-val">
                        {doc.sharingStatus}
                      </span>
                    </div>
                  </div>

                  <div className="tv-file-card__footer">
                    <Badge
                      variant={getSharingStatusVariant(doc.sharingStatus)}
                      dot
                    >
                      {doc.sharingStatus}
                      {doc.sharesCount > 0 ? ` (${doc.sharesCount})` : ''}
                    </Badge>

                    <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap' }}>
                      <Button
                        variant="secondary"
                        size="sm"
                        leftIcon={<Eye size={13} />}
                        onClick={() => setPreviewDoc(doc)}
                      >
                        View
                      </Button>
                      <Button
                        variant="soft"
                        size="sm"
                        leftIcon={<Share2 size={13} />}
                        onClick={() => setShareDoc(doc)}
                      >
                        Share
                      </Button>
                      <Button
                        variant="danger-soft"
                        size="sm"
                        leftIcon={<ShieldOff size={13} />}
                        disabled={doc.sharesCount === 0}
                        title={
                          doc.sharesCount > 0
                            ? 'Manage and revoke active recipient shares'
                            : 'No active shares to revoke'
                        }
                        onClick={() => setRevokeDoc(doc)}
                      >
                        Revoke
                      </Button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="tv-table-wrap">
              <table className="tv-table">
                <thead>
                  <tr>
                    <th>File Name</th>
                    <th>Type</th>
                    <th>Size</th>
                    <th>Upload Date</th>
                    <th>Owner</th>
                    <th>Sharing Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredDocs.map((doc) => (
                    <tr key={doc.id}>
                      <td>
                        <div className="tv-file-cell">
                          <FileTypeIcon fileType={doc.fileType} />
                          <div>
                            <div className="tv-file-cell__name">{doc.name}</div>
                            <div className="tv-file-cell__meta">{doc.id}</div>
                          </div>
                        </div>
                      </td>
                      <td>
                        <Badge variant="lavender">{doc.fileType}</Badge>
                      </td>
                      <td className="tabular-nums">{doc.size}</td>
                      <td className="tabular-nums">{doc.uploadDate}</td>
                      <td>{doc.owner}</td>
                      <td>
                        <Badge
                          variant={getSharingStatusVariant(doc.sharingStatus)}
                          dot
                        >
                          {doc.sharingStatus}
                          {doc.sharesCount > 0 ? ` (${doc.sharesCount})` : ''}
                        </Badge>
                      </td>
                      <td>
                        <div className="tv-row-actions">
                          <Button
                            variant="secondary"
                            size="sm"
                            leftIcon={<Eye size={14} />}
                            onClick={() => setPreviewDoc(doc)}
                          >
                            View
                          </Button>
                          <Button
                            variant="secondary"
                            size="sm"
                            leftIcon={<Download size={14} />}
                            loading={downloadingId === doc.rawId}
                            disabled={downloadingId === doc.rawId}
                            onClick={() => handleDownload(doc)}
                          >
                            Download
                          </Button>
                          <Button
                            variant="soft"
                            size="sm"
                            leftIcon={<Share2 size={14} />}
                            onClick={() => setShareDoc(doc)}
                          >
                            Share
                          </Button>
                          <Button
                            variant="danger-soft"
                            size="sm"
                            leftIcon={<ShieldOff size={14} />}
                            disabled={doc.sharesCount === 0}
                            title={
                              doc.sharesCount > 0
                                ? 'Manage and revoke active recipient shares'
                                : 'No active shares to revoke'
                            }
                            onClick={() => setRevokeDoc(doc)}
                          >
                            Revoke
                          </Button>
                          <Button
                            variant="danger-soft"
                            size="sm"
                            leftIcon={<Trash2 size={14} />}
                            aria-label={`Delete ${doc.name}`}
                            onClick={() => setDeleteDoc(doc)}
                          >
                            Delete
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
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
        isOpen={Boolean(shareDoc)}
        documentItem={shareDoc}
        onClose={() => setShareDoc(null)}
        onShareSuccess={handleShareSuccess}
      />

      <RevokeDocumentSharesModal
        isOpen={Boolean(revokeDoc)}
        documentItem={revokeDoc}
        onClose={() => setRevokeDoc(null)}
        onRevokeSuccess={handleRevokeSuccess}
      />

      <ConfirmActionModal
        isOpen={Boolean(deleteDoc)}
        onClose={() => {
          if (!isDeleting) setDeleteDoc(null);
        }}
        onConfirm={handleConfirmDelete}
        title="Delete Document"
        subtitle="Soft delete — access disabled immediately"
        message={
          deleteDoc
            ? `Are you sure you want to delete "${deleteDoc.name}"? It will be hidden from your vault and all recipients immediately while audit records remain preserved.`
            : ''
        }
        confirmLabel={isDeleting ? 'Deleting...' : 'Delete Document'}
        loading={isDeleting}
        closeOnConfirm={false}
      />
    </div>
  );
}
