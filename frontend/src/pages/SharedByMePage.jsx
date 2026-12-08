import { useCallback, useEffect, useState } from 'react';
import { Download, Eye, Search, Share2, ShieldOff } from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
} from '../components/ui';
import { ConfirmActionModal, FileTypeIcon } from '../components/vault';
import { PageHeader } from '../components/layout';
import { useLayout } from '../hooks/useLayout';
import { usePageTitle } from '../hooks/usePageTitle';
import { shareService } from '../services';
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

const STATUS_FILTERS = ['All', 'Active', 'Revoked'];

export function SharedByMePage() {
  usePageTitle('Shared By Me');
  const { searchQuery, setSearchQuery } = useLayout();

  const [shares, setShares] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState('');
  const [actionNotice, setActionNotice] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [localSearch, setLocalSearch] = useState('');

  const [revokeTarget, setRevokeTarget] = useState(null);
  const [isRevoking, setIsRevoking] = useState(false);

  const loadShares = useCallback(async () => {
    setErrorMessage('');
    try {
      const response = await shareService.getSharedByMe({ status: 'all' });
      setShares(response.data?.data?.shares || []);
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to load documents shared by you.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadShares();
  }, [loadShares]);

  const effectiveQuery = (localSearch || searchQuery).trim().toLowerCase();

  const filteredShares = shares.filter((share) => {
    const statusLabel = share.status === 'revoked' ? 'Revoked' : 'Active';
    const matchesStatus =
      statusFilter === 'All' || statusLabel === statusFilter;
    const matchesSearch =
      !effectiveQuery ||
      (share.document_name || '').toLowerCase().includes(effectiveQuery) ||
      (share.recipient_name || '').toLowerCase().includes(effectiveQuery) ||
      (share.recipient_email || '').toLowerCase().includes(effectiveQuery);
    return matchesStatus && matchesSearch;
  });

  const activeCount = shares.filter((share) => share.status !== 'revoked').length;

  const handleClearFilters = () => {
    setStatusFilter('All');
    setLocalSearch('');
    setSearchQuery('');
  };

  const handleConfirmRevoke = async () => {
    if (!revokeTarget || isRevoking) return;
    setErrorMessage('');
    setActionNotice('');
    setIsRevoking(true);

    try {
      const response = await shareService.revokeShare(revokeTarget.id);
      const alreadyRevoked = Boolean(response.data?.data?.already_revoked);
      setActionNotice(
        alreadyRevoked
          ? `Access for ${revokeTarget.recipient_email} on "${revokeTarget.document_name}" was already revoked.`
          : `Revoked ${revokeTarget.recipient_email}'s access to "${revokeTarget.document_name}" immediately.`
      );
      setRevokeTarget(null);
      await loadShares();
    } catch (err) {
      setErrorMessage(
        err?.message || 'Unable to revoke share access. Please try again.'
      );
      setRevokeTarget(null);
    } finally {
      setIsRevoking(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Shared By Me"
        subtitle="Manage outgoing document shares, inspect active/revoked history, and revoke recipient access immediately."
        badge={
          <Badge variant="primary" icon={<Share2 size={12} />}>
            {activeCount} Active Shares
          </Badge>
        }
      />

      <Card>
        <CardHeader
          title="Outgoing Document Shares"
          subtitle="Revoking a share immediately blocks recipient view and download requests while retaining audit history"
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
              <span className="sr-only">Filter shared documents</span>
              <Search size={15} className="tv-inline-search__icon" aria-hidden="true" />
              <input
                type="search"
                className="tv-input tv-inline-search__input"
                placeholder="Search document or recipient..."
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
            message={actionNotice}
            style={{ marginBottom: 'var(--space-4)' }}
          />

          {loading ? (
            <div className="tv-empty-state">
              <p>Loading your outgoing document shares...</p>
            </div>
          ) : filteredShares.length === 0 ? (
            <div className="tv-empty-state">
              <p style={{ marginBottom: '0.75rem' }}>
                {shares.length === 0
                  ? 'You have not shared any documents yet. Share a file from My Documents.'
                  : 'No outgoing shares match your current search or status filter.'}
              </p>
              {shares.length > 0 && (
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
                    <th>Recipient</th>
                    <th>Size</th>
                    <th>Permission</th>
                    <th>Shared At</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredShares.map((share) => {
                    const permUpper = (share.permission || 'view').toUpperCase();
                    const fileType = getFileTypeLabel(
                      share.document_name,
                      share.mime_type
                    );
                    const isDownload = permUpper === 'DOWNLOAD';
                    const isRevoked = share.status === 'revoked';
                    const statusLabel = isRevoked ? 'Revoked' : 'Active';
                    return (
                      <tr key={share.id}>
                        <td>
                          <div className="tv-file-cell">
                            <FileTypeIcon fileType={fileType} />
                            <div>
                              <div className="tv-file-cell__name">
                                {share.document_name}
                              </div>
                              <div className="tv-file-cell__meta">{fileType}</div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <div className="tv-file-cell__name">
                            {share.recipient_name || 'Registered User'}
                          </div>
                          <div className="tv-file-cell__meta">
                            {share.recipient_email}
                          </div>
                        </td>
                        <td className="tabular-nums">
                          {formatFileSize(share.size_bytes)}
                        </td>
                        <td>
                          <Badge
                            variant={getPermissionVariant(permUpper)}
                            icon={
                              isDownload ? (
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
                          <div>{formatDocumentDate(share.created_at)}</div>
                          {isRevoked && share.revoked_at && (
                            <div className="tv-file-cell__meta">
                              Revoked: {formatDocumentDate(share.revoked_at)}
                            </div>
                          )}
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
                            onClick={() => setRevokeTarget(share)}
                          >
                            {isRevoked ? 'Revoked' : 'Revoke'}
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
        subtitle="Immediate database revocation"
        message={
          revokeTarget
            ? `Immediately revoke ${revokeTarget.recipient_email}'s ${revokeTarget.permission.toUpperCase()} access to "${revokeTarget.document_name}"? They will lose view and download access immediately.`
            : ''
        }
        confirmLabel="Revoke Access"
      />
    </div>
  );
}
