import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  Check,
  Clock,
  Copy,
  History,
  List,
  Lock,
  RefreshCw,
  Search,
  Table2,
} from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
} from '../components/ui';
import { AuditEventIcon } from '../components/vault';
import { PageHeader } from '../components/layout';
import { useAuth } from '../context/AuthContext';
import { useLayout } from '../hooks/useLayout';
import { usePageTitle } from '../hooks/usePageTitle';
import { auditService, documentService } from '../services';
import { getAuditStatusVariant } from '../utils/badgeVariants';
import { formatDocumentDate } from '../utils/documentFormatters';
import './Pages.css';

const ACTION_FILTERS = ['All', 'upload', 'view', 'download', 'share', 'revoke', 'delete'];

function formatShortHash(hash) {
  if (!hash || hash.length < 16) return hash || '—';
  return `${hash.slice(0, 10)}...${hash.slice(-8)}`;
}

function getActorLabel(log) {
  if (log.actor_name && log.actor_email) {
    return `${log.actor_name} (${log.actor_email})`;
  }
  if (log.actor_email) return log.actor_email;
  if (log.actor_name) return log.actor_name;
  if (log.actor_id) return `User #${log.actor_id}`;
  return 'Unknown Account';
}

function getDocumentSummary(log) {
  const docPart = log.document_name
    ? log.document_name
    : log.document_id
      ? `Document #${log.document_id}`
      : 'Document';
  if (log.recipient_email) {
    const perm = log.metadata?.permission
      ? ` (${String(log.metadata.permission).toUpperCase()})`
      : '';
    return `${docPart} → ${log.recipient_email}${perm}`;
  }
  return docPart;
}

export function AuditTrailPage() {
  usePageTitle('Audit Trail');
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { user } = useAuth();
  const { searchQuery, setSearchQuery } = useLayout();

  const initialDocParam = searchParams.get('documentId') || '';

  const [ownedDocs, setOwnedDocs] = useState([]);
  const [selectedDocId, setSelectedDocId] = useState(initialDocParam);
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [accessDenied, setAccessDenied] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [actionFilter, setActionFilter] = useState('All');
  const [localSearch, setLocalSearch] = useState('');
  const [viewMode, setViewMode] = useState('timeline');
  const [copiedId, setCopiedId] = useState('');

  useEffect(() => {
    setSelectedDocId(searchParams.get('documentId') || '');
  }, [searchParams]);

  const loadAuditTrail = useCallback(async () => {
    if (!user?.id) return;
    setLoading(true);
    setAccessDenied(false);
    setErrorMessage('');

    try {
      const docsPromise = documentService
        .getDocuments()
        .catch(() => ({ data: { data: { documents: [] } } }));

      const auditPromise = selectedDocId
        ? auditService.getDocumentAuditLogs(selectedDocId)
        : auditService.getOwnerAuditTrail();

      const [docsRes, auditRes] = await Promise.all([docsPromise, auditPromise]);
      setOwnedDocs(docsRes.data?.data?.documents || []);
      setLogs(auditRes.data?.data?.audit_logs || []);
    } catch (err) {
      if (err?.status === 403 || err?.status === 404) {
        setAccessDenied(true);
        setLogs([]);
      } else {
        setErrorMessage(err?.message || 'Unable to load document audit trail.');
      }
    } finally {
      setLoading(false);
    }
  }, [user?.id, selectedDocId]);

  useEffect(() => {
    loadAuditTrail();
  }, [loadAuditTrail]);

  const handleSelectDoc = (docId) => {
    setSelectedDocId(docId);
    if (docId) {
      setSearchParams({ documentId: docId }, { replace: true });
    } else {
      setSearchParams({}, { replace: true });
    }
  };

  const handleCopyHash = async (log) => {
    try {
      await navigator.clipboard?.writeText(log.current_hash);
    } catch {
      // Clipboard may be unavailable in restricted contexts
    }
    setCopiedId(log.id);
    setTimeout(() => setCopiedId(''), 1800);
  };

  if (accessDenied) {
    return (
      <div>
        <PageHeader
          title="Audit Trail"
          subtitle="Read-only audit history scoped to documents you own."
          badge={<Badge variant="danger">Access Denied</Badge>}
        />
        <Card gradientAccent>
          <CardBody>
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                textAlign: 'center',
                padding: '2.5rem 1rem',
                gap: '1rem',
              }}
            >
              <div className="tv-dropzone__icon" aria-hidden="true">
                <Lock size={26} />
              </div>
              <h2>Owner Authorization Required</h2>
              <p style={{ maxWidth: '480px' }}>
                You can only inspect audit logs for documents you own. Accessing audit history for another user&apos;s or deleted document is denied by the backend.
              </p>
              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                <Button
                  variant="primary"
                  leftIcon={<ArrowLeft size={16} />}
                  onClick={() => handleSelectDoc('')}
                >
                  View My Owned Documents Audit Trail
                </Button>
                <Button variant="secondary" onClick={() => navigate('/documents')}>
                  My Documents
                </Button>
              </div>
            </div>
          </CardBody>
        </Card>
      </div>
    );
  }

  const effectiveQuery = (localSearch || searchQuery).trim().toLowerCase();

  const filteredLogs = logs.filter((log) => {
    const matchesAction =
      actionFilter === 'All' || (log.action || '').toLowerCase() === actionFilter;
    const matchesSearch =
      !effectiveQuery ||
      (log.action || '').toLowerCase().includes(effectiveQuery) ||
      getDocumentSummary(log).toLowerCase().includes(effectiveQuery) ||
      getActorLabel(log).toLowerCase().includes(effectiveQuery) ||
      (log.current_hash || '').toLowerCase().includes(effectiveQuery);
    return matchesAction && matchesSearch;
  });

  const handleClearFilters = () => {
    setActionFilter('All');
    setLocalSearch('');
    setSearchQuery('');
    if (selectedDocId) handleSelectDoc('');
  };

  return (
    <div>
      <PageHeader
        title="Audit Trail"
        subtitle="Read-only SHA-256 hash-chained audit history for documents you own."
        badge={
          <Badge variant="lavender" icon={<History size={12} />}>
            {logs.length} Owned Events
          </Badge>
        }
        actions={
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<RefreshCw size={14} />}
              onClick={loadAuditTrail}
              disabled={loading}
            >
              Refresh
            </Button>
            <Button
              variant={viewMode === 'timeline' ? 'primary' : 'secondary'}
              size="sm"
              leftIcon={<List size={15} />}
              onClick={() => setViewMode('timeline')}
            >
              Timeline
            </Button>
            <Button
              variant={viewMode === 'table' ? 'primary' : 'secondary'}
              size="sm"
              leftIcon={<Table2 size={15} />}
              onClick={() => setViewMode('table')}
            >
              Table
            </Button>
          </div>
        }
      />

      <Card>
        <CardHeader
          title="My Document Activity Ledger"
          subtitle="Tracks upload, view, download, share, and revocation events on your documents. Read-only & append-only."
        />
        <CardBody>
          <div className="tv-toolbar">
            <div className="tv-filter-pills" role="group" aria-label="Filter by audit action">
              {ACTION_FILTERS.map((act) => (
                <button
                  key={act}
                  type="button"
                  className={`tv-filter-pill ${actionFilter === act ? 'is-active' : ''}`}
                  onClick={() => setActionFilter(act)}
                >
                  {act === 'All' ? 'All' : act.toUpperCase()}
                </button>
              ))}
            </div>

            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
              <select
                className="tv-select tv-select--compact"
                aria-label="Filter by owned document"
                value={selectedDocId}
                onChange={(e) => handleSelectDoc(e.target.value)}
              >
                <option value="">All My Owned Documents</option>
                {ownedDocs.map((doc) => (
                  <option key={doc.id} value={String(doc.id)}>
                    {doc.original_name}
                  </option>
                ))}
              </select>

              <label className="tv-inline-search">
                <span className="sr-only">Search owned document audit trail</span>
                <Search
                  size={15}
                  className="tv-inline-search__icon"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  className="tv-input tv-inline-search__input"
                  placeholder="Filter actor, file, or hash..."
                  value={localSearch}
                  onChange={(e) => setLocalSearch(e.target.value)}
                />
              </label>
            </div>
          </div>

          <AlertBanner
            tone="danger"
            message={errorMessage}
            style={{ marginBottom: errorMessage ? 'var(--space-4)' : 0 }}
          />

          {loading ? (
            <div className="tv-skeleton-stack" aria-label="Loading audit trail">
              {[0, 1, 2].map((i) => (
                <div key={i} className="tv-skeleton-row">
                  <div className="tv-skeleton-box" style={{ inlineSize: 34, blockSize: 34 }} />
                  <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <div className="tv-skeleton-box" style={{ inlineSize: '58%', blockSize: 12 }} />
                    <div className="tv-skeleton-box" style={{ inlineSize: '36%', blockSize: 10 }} />
                  </div>
                </div>
              ))}
            </div>
          ) : filteredLogs.length === 0 ? (
            <div className="tv-empty-state">
              <p>No audit events found for the selected document or filter.</p>
              <Button
                variant="secondary"
                size="sm"
                style={{ marginTop: '0.75rem' }}
                onClick={handleClearFilters}
              >
                Reset Filters
              </Button>
            </div>
          ) : viewMode === 'timeline' ? (
            <div className="tv-timeline">
              {filteredLogs.map((log) => {
                const outcomeLabel =
                  log.metadata?.outcome === 'failed' ? 'Blocked' : 'Success';
                const actionUpper = (log.action || '').toUpperCase();
                return (
                  <div key={log.id} className="tv-timeline__item">
                    <AuditEventIcon eventType={log.action} />

                    <div className="tv-timeline__body">
                      <div style={{ minInlineSize: 0 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                          <span className="tv-file-cell__name">{actionUpper}</span>
                          <Badge variant={getAuditStatusVariant(outcomeLabel)} dot>
                            {outcomeLabel}
                          </Badge>
                        </div>

                        <p className="tv-file-cell__meta" style={{ marginTop: '4px', color: 'var(--color-text-primary)' }}>
                          {getDocumentSummary(log)}
                        </p>

                        <div className="tv-timeline__meta tv-timeline__meta--audit-trail">
                          <span className="tv-timeline__actor">Actor: {getActorLabel(log)}</span>
                          <span className="tv-timeline__sep" aria-hidden="true">•</span>
                          <span className="tv-timeline__time tabular-nums">
                            <Clock size={12} aria-hidden="true" />
                            {formatDocumentDate(log.timestamp)}
                          </span>
                        </div>
                      </div>

                      <div className="tv-hash-cell">
                        <code className="tv-hash-code" title={log.current_hash}>
                          {formatShortHash(log.current_hash)}
                        </code>
                        <button
                          type="button"
                          className="tv-action-menu-trigger"
                          onClick={() => handleCopyHash(log)}
                          aria-label={`Copy SHA-256 hash for audit entry ${log.id}`}
                          title="Copy SHA-256 hash"
                        >
                          {copiedId === log.id ? <Check size={14} /> : <Copy size={14} />}
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div
              className="tv-table-wrap tv-table-wrap--audit-trail"
              role="region"
              aria-label="Audit trail table"
              tabIndex={0}
            >
              <table className="tv-table tv-table--audit-trail">
                <thead>
                  <tr>
                    <th>Action</th>
                    <th className="tv-audit-col--actor">Actor</th>
                    <th className="tv-audit-col--doc">Document</th>
                    <th className="tv-audit-col--time">Timestamp</th>
                    <th>Status</th>
                    <th className="tv-audit-col--hash">SHA-256 Hash</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredLogs.map((log) => {
                    const outcomeLabel =
                      log.metadata?.outcome === 'failed' ? 'Blocked' : 'Success';
                    return (
                      <tr key={log.id}>
                        <td>
                          <Badge variant={getAuditStatusVariant(outcomeLabel)}>
                            {(log.action || '').toUpperCase()}
                          </Badge>
                        </td>
                        <td className="tv-audit-col--actor">
                          <div className="tv-file-cell__name">{getActorLabel(log)}</div>
                        </td>
                        <td className="tv-audit-col--doc">{getDocumentSummary(log)}</td>
                        <td className="tv-audit-col--time tabular-nums">{formatDocumentDate(log.timestamp)}</td>
                        <td>
                          <Badge variant={getAuditStatusVariant(outcomeLabel)} dot>
                            {outcomeLabel}
                          </Badge>
                        </td>
                        <td className="tv-audit-col--hash">
                          <div className="tv-hash-cell">
                            <code className="tv-hash-code" title={log.current_hash}>
                              {formatShortHash(log.current_hash)}
                            </code>
                            <button
                              type="button"
                              className="tv-action-menu-trigger"
                              onClick={() => handleCopyHash(log)}
                              aria-label={`Copy SHA-256 hash for audit entry ${log.id}`}
                              title="Copy SHA-256 hash"
                            >
                              {copiedId === log.id ? <Check size={14} /> : <Copy size={14} />}
                            </button>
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
    </div>
  );
}
