import { useCallback, useEffect, useState } from 'react';
import { Download, Eye, KeyRound, Search, ShieldOff } from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
} from '../components/ui';
import { ConfirmActionModal } from '../components/vault';
import { PageHeader } from '../components/layout';
import { useLayout } from '../hooks/useLayout';
import { usePageTitle } from '../hooks/usePageTitle';
import { shareService } from '../services';
import {
  getPermissionVariant,
  getShareRuleVariant,
} from '../utils/badgeVariants';
import { formatDocumentDate } from '../utils/documentFormatters';
import './Pages.css';

const STATUS_FILTERS = ['All', 'Active', 'Revoked'];

export function SharedAccessPage() {
  usePageTitle('Shared Access');
  const { searchQuery, setSearchQuery } = useLayout();
  const [rules, setRules] = useState([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('All');
  const [localSearch, setLocalSearch] = useState('');
  const [revokeTarget, setRevokeTarget] = useState(null);
  const [isRevoking, setIsRevoking] = useState(false);
  const [notice, setNotice] = useState('');
  const [errorMessage, setErrorMessage] = useState('');

  const loadRules = useCallback(async () => {
    setErrorMessage('');
    try {
      const response = await shareService.getSharedByMe({ status: 'all' });
      setRules(response.data?.data?.shares || []);
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to load shared access rules.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRules();
  }, [loadRules]);

  const handleClearFilters = () => {
    setStatusFilter('All');
    setLocalSearch('');
    setSearchQuery('');
  };

  const effectiveQuery = (localSearch || searchQuery).trim().toLowerCase();

  const filteredRules = rules.filter((rule) => {
    const statusLabel = rule.status === 'revoked' ? 'Revoked' : 'Active';
    const matchesStatus =
      statusFilter === 'All' || statusLabel === statusFilter;
    const matchesSearch =
      !effectiveQuery ||
      (rule.document_name || '').toLowerCase().includes(effectiveQuery) ||
      (rule.recipient_email || '').toLowerCase().includes(effectiveQuery);
    return matchesStatus && matchesSearch;
  });

  const handleConfirmRevoke = async () => {
    if (!revokeTarget || isRevoking) return;
    setErrorMessage('');
    setNotice('');
    setIsRevoking(true);

    try {
      const response = await shareService.revokeShare(revokeTarget.id);
      const alreadyRevoked = Boolean(response.data?.data?.already_revoked);
      setNotice(
        alreadyRevoked
          ? `Access for ${revokeTarget.recipient_email} on "${revokeTarget.document_name}" was already revoked.`
          : `Revoked ${revokeTarget.recipient_email}'s access to "${revokeTarget.document_name}" immediately.`
      );
      setRevokeTarget(null);
      await loadRules();
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to revoke share access.');
      setRevokeTarget(null);
    } finally {
      setIsRevoking(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Shared Access"
        subtitle="Manage documents shared by you, inspect recipient permissions, and revoke active access."
        badge={
          <Badge variant="primary">
            {rules.filter((r) => r.status !== 'revoked').length} Active Shares
          </Badge>
        }
      />

      <Card>
        <CardHeader
          title="Documents Shared by You"
          subtitle="Permission badges display VIEW or DOWNLOAD; revocation enforces immediate denial on the backend"
        />
        <CardBody>
          <div className="tv-toolbar">
            <div className="tv-filter-pills" role="group" aria-label="Filter shares by status">
              {STATUS_FILTERS.map((status) => (
                <button
                  key={status}
                  type="button"
                  className={`tv-filter-pill ${statusFilter === status ? 'is-active' : ''}`}
                  onClick={() => setStatusFilter(status)}
                >
                  {status}
                </button>
              ))}
            </div>

            <label className="tv-inline-search">
              <span className="sr-only">Filter shared access entries</span>
              <Search size={15} className="tv-inline-search__icon" aria-hidden="true" />
              <input
                type="search"
                className="tv-input tv-inline-search__input"
                placeholder="Filter by document or recipient..."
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

          <AlertBanner
            message={notice}
            style={{ marginBottom: 'var(--space-4)' }}
          />

          {loading ? (
            <div className="tv-empty-state">
              <p>Loading shared access entries...</p>
            </div>
          ) : filteredRules.length === 0 ? (
            <div className="tv-empty-state">
              <p style={{ marginBottom: '0.75rem' }}>
                {rules.length === 0
                  ? 'No shared access rules created yet.'
                  : 'No shared access entries match your search or filter.'}
              </p>
              {rules.length > 0 && (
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
                    <th>Document</th>
                    <th>Recipient Email</th>
                    <th>Permission Type</th>
                    <th>Sharing Date</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredRules.map((rule) => {
                    const permUpper = (rule.permission || 'view').toUpperCase();
                    const isRevoked = rule.status === 'revoked';
                    const statusLabel = isRevoked ? 'Revoked' : 'Active';
                    return (
                      <tr key={rule.id}>
                        <td>
                          <div className="tv-file-cell">
                            <span className="tv-file-cell__icon" aria-hidden="true">
                              <KeyRound size={16} />
                            </span>
                            <div>
                              <div className="tv-file-cell__name">
                                {rule.document_name}
                              </div>
                              {isRevoked && rule.revoked_at && (
                                <div className="tv-file-cell__meta">
                                  Revoked: {formatDocumentDate(rule.revoked_at)}
                                </div>
                              )}
                            </div>
                          </div>
                        </td>
                        <td>{rule.recipient_email}</td>
                        <td>
                          <Badge
                            variant={getPermissionVariant(permUpper)}
                            icon={
                              permUpper === 'DOWNLOAD' ? (
                                <Download size={12} />
                              ) : (
                                <Eye size={12} />
                              )
                            }
                          >
                            {permUpper}
                          </Badge>
                        </td>
                        <td className="tabular-nums">
                          {formatDocumentDate(rule.created_at)}
                        </td>
                        <td>
                          <Badge variant={getShareRuleVariant(statusLabel)} dot>
                            {statusLabel}
                          </Badge>
                        </td>
                        <td>
                          <Button
                            variant="danger-soft"
                            size="sm"
                            disabled={isRevoked || isRevoking}
                            leftIcon={<ShieldOff size={14} />}
                            onClick={() => setRevokeTarget(rule)}
                          >
                            {isRevoked ? 'Revoked' : 'Revoke Access'}
                          </Button>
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

      <ConfirmActionModal
        isOpen={Boolean(revokeTarget)}
        onClose={() => setRevokeTarget(null)}
        onConfirm={handleConfirmRevoke}
        closeOnConfirm={false}
        loading={isRevoking}
        title="Revoke Share Access"
        subtitle="Immediate backend enforcement"
        message={
          revokeTarget
            ? `Revoke ${revokeTarget.recipient_email}'s access to "${revokeTarget.document_name}"? They will lose access immediately.`
            : ''
        }
        confirmLabel="Revoke Access"
      />
    </div>
  );
}
