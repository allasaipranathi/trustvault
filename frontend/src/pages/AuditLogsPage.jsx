import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  Check,
  Clock,
  Copy,
  FileClock,
  List,
  Lock,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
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
import { auditService } from '../services';
import { getAuditStatusVariant } from '../utils/badgeVariants';
import { formatDocumentDate } from '../utils/documentFormatters';
import './Pages.css';

const ACTION_FILTERS = ['All', 'login', 'upload', 'share', 'revoke', 'view', 'download', 'delete'];

function formatShortHash(hash) {
  if (!hash || hash.length < 16) return hash || '—';
  return `${hash.slice(0, 10)}...${hash.slice(-8)}`;
}

function getActorLabel(log) {
  if (log.actor_name && log.actor_email) {
    return `${log.actor_name} (${log.actor_email})`;
  }
  if (log.actor_email) return log.actor_email;
  if (log.actor_id) return `User #${log.actor_id}`;
  return 'Unknown Account';
}

function getDocumentSummary(log) {
  const docPart = log.document_name
    ? log.document_name
    : log.document_id
      ? `Document #${log.document_id}`
      : 'Authentication / System';
  if (log.recipient_email) {
    const perm = log.metadata?.permission
      ? ` (${String(log.metadata.permission).toUpperCase()})`
      : '';
    return `${docPart} → ${log.recipient_email}${perm}`;
  }
  return docPart;
}

export function AuditLogsPage() {
  usePageTitle('Audit Logs');
  const navigate = useNavigate();
  const { user } = useAuth();
  const { searchQuery, setSearchQuery } = useLayout();

  const [logs, setLogs] = useState([]);
  const [verification, setVerification] = useState(null);
  const [authStatus, setAuthStatus] = useState('loading');
  const [errorMessage, setErrorMessage] = useState('');
  const [verifying, setVerifying] = useState(false);

  const [actionFilter, setActionFilter] = useState('All');
  const [localSearch, setLocalSearch] = useState('');
  const [viewMode, setViewMode] = useState('timeline');
  const [copiedId, setCopiedId] = useState('');

  const loadAuditLogs = useCallback(async () => {
    if (!user?.id) return;
    setErrorMessage('');
    try {
      const response = await auditService.getAuditLogs();
      const payload = response.data?.data;
      setLogs(payload?.audit_logs || []);
      setVerification(payload?.verification ?? null);
      setAuthStatus('authorized');
    } catch (err) {
      if (err?.status === 403) {
        setAuthStatus('forbidden');
      } else {
        setAuthStatus('error');
        setErrorMessage(err?.message || 'Unable to load audit logs.');
      }
    }
  }, [user?.id]);

  useEffect(() => {
    setAuthStatus('loading');
    loadAuditLogs();
  }, [loadAuditLogs]);

  const handleVerifyChain = async () => {
    if (verifying) return;
    setVerifying(true);
    setErrorMessage('');
    try {
      const response = await auditService.verifyChain();
      setVerification(response.data?.data?.verification ?? null);
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to verify audit hash chain.');
    } finally {
      setVerifying(false);
    }
  };

  const handleCopyHash = async (log) => {
    try {
      await navigator.clipboard?.writeText(log.current_hash);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
    setCopiedId(log.id);
    setTimeout(() => setCopiedId(''), 1800);
  };

  if (authStatus === 'loading') {
    return (
      <Card>
        <CardBody>
          <p className="tv-empty-state">Loading append-only audit ledger...</p>
        </CardBody>
      </Card>
    );
  }

  if (authStatus === 'forbidden') {
    return (
      <div>
        <PageHeader
          title="Audit Logs"
          subtitle="Restricted tamper-evident security audit ledger."
          badge={<Badge variant="danger">403 Forbidden</Badge>}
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
              <h2>Administrator Role Required</h2>
              <p style={{ maxWidth: '480px' }}>
                Your account ({user?.email}) has role <strong>{user?.role}</strong>.
                Audit ledger inspection and hash-chain verification are restricted to
                administrators on <code>GET /api/admin/audit-logs</code>.
              </p>
              <Button
                variant="primary"
                leftIcon={<ArrowLeft size={16} />}
                onClick={() => navigate('/')}
              >
                Return to Dashboard
              </Button>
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
  };

  const chainValid = Boolean(verification?.valid);

  return (
    <div>
      <PageHeader
        title="Audit Logs"
        subtitle="Append-only SHA-256 hash-chained security ledger across authentication, upload, view, download, share, and revocation."
        badge={
          <Badge variant="lavender" icon={<FileClock size={12} />}>
            {logs.length} Logged Events
          </Badge>
        }
        actions={
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<RefreshCw size={14} />}
              loading={verifying}
              onClick={handleVerifyChain}
            >
              Verify Hash Chain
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

      {verification && (
        <Card style={{ marginBottom: 'var(--space-6)' }} gradientAccent>
          <CardHeader
            title="Hash-Chain Integrity Verification"
            subtitle={`Verified ${verification.verified_entries} of ${verification.total_entries} sequential audit entries against audit_chain_state`}
            action={
              chainValid ? (
                <Badge variant="success" icon={<ShieldCheck size={12} />}>
                  Chain Valid
                </Badge>
              ) : (
                <Badge variant="danger" icon={<ShieldAlert size={12} />}>
                  Integrity Mismatch
                </Badge>
              )
            }
          />
          <CardBody>
            {chainValid ? (
              <AlertBanner
                tone="success"
                message={`SHA-256 chain continuity verified (${verification.verified_entries} entries). Head hash: ${formatShortHash(
                  verification.chain_state_last_hash || verification.expected_last_hash
                )}`}
              />
            ) : (
              <AlertBanner
                tone="danger"
                message={`Tampering or chain break detected at entry #${verification.first_invalid_id ?? 'unknown'} (${verification.failure_reason || 'HASH_MISMATCH'}).`}
              />
            )}
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader
          title="Immutable Security & Document Activity"
          subtitle="Read-only audit records; modification and deletion are disabled"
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

            <label className="tv-inline-search">
              <span className="sr-only">Filter audit logs</span>
              <Search size={15} className="tv-inline-search__icon" aria-hidden="true" />
              <input
                type="search"
                className="tv-input tv-inline-search__input"
                placeholder="Search actor, document, hash..."
                value={localSearch}
                onChange={(e) => setLocalSearch(e.target.value)}
              />
            </label>
          </div>

          <AlertBanner
            tone="danger"
            message={errorMessage}
            style={{ marginBottom: 'var(--space-4)' }}
          />

          {filteredLogs.length === 0 ? (
            <div className="tv-empty-state">
              <p style={{ marginBottom: '0.75rem' }}>
                {logs.length === 0
                  ? 'No audit events have been recorded yet.'
                  : 'No audit log entries match the active filters.'}
              </p>
              {logs.length > 0 && (
                <Button variant="secondary" size="sm" onClick={handleClearFilters}>
                  Clear filters
                </Button>
              )}
            </div>
          ) : viewMode === 'timeline' ? (
            <ul className="tv-timeline">
              {filteredLogs.map((log) => {
                const outcomeLabel =
                  log.metadata?.outcome === 'failed' ? 'Blocked' : 'Success';
                const actionUpper = (log.action || 'event').toUpperCase();
                return (
                  <li key={log.id} className="tv-timeline__item">
                    <div className="tv-timeline__rail">
                      <AuditEventIcon eventType={log.action} />
                    </div>
                    <div className="tv-timeline__body">
                      <div style={{ minInlineSize: 0 }}>
                        <p className="tv-activity-item__title">
                          <strong>{actionUpper}</strong> — {getDocumentSummary(log)}
                        </p>
                        <div className="tv-timeline__meta">
                          <span>Actor: {getActorLabel(log)}</span>
                          <span>•</span>
                          <span
                            className="tabular-nums"
                            style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}
                          >
                            <Clock size={12} aria-hidden="true" />
                            {formatDocumentDate(log.timestamp)}
                          </span>
                          <span>•</span>
                          <span>Entry #{log.id}</span>
                        </div>
                      </div>

                      <div className="tv-hash-cell">
                        <Badge variant={getAuditStatusVariant(outcomeLabel)} dot>
                          {outcomeLabel}
                        </Badge>
                        <code className="tv-hash-code" title={log.current_hash}>
                          {formatShortHash(log.current_hash)}
                        </code>
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Copy SHA-256 hash for entry ${log.id}`}
                          onClick={() => handleCopyHash(log)}
                        >
                          {copiedId === log.id ? (
                            <Check size={14} />
                          ) : (
                            <Copy size={14} />
                          )}
                        </Button>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="tv-table-wrap">
              <table className="tv-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Action</th>
                    <th>Actor</th>
                    <th>Document / Target</th>
                    <th>Timestamp</th>
                    <th>Outcome</th>
                    <th>SHA-256 Hash</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredLogs.map((log) => {
                    const outcomeLabel =
                      log.metadata?.outcome === 'failed' ? 'Blocked' : 'Success';
                    return (
                      <tr key={log.id}>
                        <td className="tabular-nums">#{log.id}</td>
                        <td>
                          <div className="tv-file-cell">
                            <AuditEventIcon eventType={log.action} />
                            <strong>{(log.action || '').toUpperCase()}</strong>
                          </div>
                        </td>
                        <td>
                          <div className="tv-file-cell__name">
                            {log.actor_name || 'Unknown Account'}
                          </div>
                          <div className="tv-file-cell__meta">
                            {log.actor_email || 'No linked user'}
                          </div>
                        </td>
                        <td>{getDocumentSummary(log)}</td>
                        <td className="tabular-nums">
                          {formatDocumentDate(log.timestamp)}
                        </td>
                        <td>
                          <Badge variant={getAuditStatusVariant(outcomeLabel)} dot>
                            {outcomeLabel}
                          </Badge>
                        </td>
                        <td>
                          <div className="tv-hash-cell">
                            <code className="tv-hash-code" title={log.current_hash}>
                              {formatShortHash(log.current_hash)}
                            </code>
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={`Copy SHA-256 hash for entry ${log.id}`}
                              onClick={() => handleCopyHash(log)}
                            >
                              {copiedId === log.id ? (
                                <Check size={14} />
                              ) : (
                                <Copy size={14} />
                              )}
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
    </div>
  );
}
