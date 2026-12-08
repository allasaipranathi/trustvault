import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  Calendar,
  ChevronRight,
  Download,
  Eye,
  FileClock,
  FolderLock,
  History,
  Inbox,
  KeyRound,
  Lock,
  PieChart,
  Share2,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  UploadCloud,
} from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  StatCard,
} from '../components/ui';
import {
  AuditEventIcon,
  DocumentActivityChart,
  DocumentPreviewModal,
  DocumentUploadWidget,
  FileTypeIcon,
  RevokeDocumentSharesModal,
  ShareDocumentModal,
  VaultFlowChart,
  VaultMixDonut,
} from '../components/vault';
import { useAuth } from '../context/AuthContext';
import { useLayout } from '../hooks/useLayout';
import { usePageTitle } from '../hooks/usePageTitle';
import { auditService, documentService, shareService } from '../services';
import {
  formatDocumentDate,
  formatFileSize,
  getFileTypeLabel,
} from '../utils/documentFormatters';
import {
  getAuditStatusVariant,
  getPermissionVariant,
  getSharingStatusVariant,
} from '../utils/badgeVariants';
import './Pages.css';

function buildSevenDaySeries(documents, sharedByMe, sharedWithMe) {
  const days = [];
  const now = new Date();
  for (let offset = 6; offset >= 0; offset -= 1) {
    const dt = new Date(now);
    dt.setDate(now.getDate() - offset);
    const key = dt.toISOString().slice(0, 10);
    const label = dt.toLocaleDateString('en-US', { weekday: 'short' });
    days.push({ key, day: label, uploads: 0, views: 0, shares: 0 });
  }
  const byKey = Object.fromEntries(days.map((item) => [item.key, item]));

  documents.forEach((doc) => {
    const key = doc.uploaded_at ? String(doc.uploaded_at).slice(0, 10) : '';
    if (key && byKey[key]) byKey[key].uploads += 1;
  });

  sharedByMe.forEach((share) => {
    const key = share.created_at ? String(share.created_at).slice(0, 10) : '';
    if (key && byKey[key]) byKey[key].shares += 1;
  });

  sharedWithMe.forEach((share) => {
    const key = share.shared_at ? String(share.shared_at).slice(0, 10) : '';
    if (key && byKey[key] && share.status !== 'revoked') byKey[key].views += 1;
  });

  return days;
}

export function DashboardPage() {
  usePageTitle('Dashboard');
  const navigate = useNavigate();
  const { user } = useAuth();
  const { searchQuery } = useLayout();
  const isAdmin = user?.role === 'admin';

  const [documents, setDocuments] = useState([]);
  const [sharedByMe, setSharedByMe] = useState([]);
  const [sharedWithMe, setSharedWithMe] = useState([]);
  const [adminAudits, setAdminAudits] = useState([]);
  const [ownerAudits, setOwnerAudits] = useState([]);
  const [docsLoading, setDocsLoading] = useState(true);
  const [docsError, setDocsError] = useState('');

  const [actionNotice, setActionNotice] = useState('');
  const [actionError, setActionError] = useState('');
  const [downloadingId, setDownloadingId] = useState(null);
  const [previewDoc, setPreviewDoc] = useState(null);
  const [shareDoc, setShareDoc] = useState(null);
  const [revokeDoc, setRevokeDoc] = useState(null);

  const fetchDocuments = useCallback(async () => {
    if (!user?.id) return;
    setDocsError('');
    try {
      const requests = [
        documentService.getDocuments(),
        shareService.getSharedByMe({ status: 'all' }).catch(() => ({ data: { data: { shares: [] } } })),
        shareService.getSharedWithMe().catch(() => ({ data: { data: { shares: [] } } })),
      ];
      if (isAdmin) {
        requests.push(
          auditService.getAuditLogs({ limit: 12 }).catch(() => ({ data: { data: { audit_logs: [] } } }))
        );
      } else {
        requests.push(
          auditService.getOwnerAuditTrail({ limit: 12 }).catch(() => ({ data: { data: { audit_logs: [] } } }))
        );
      }

      const [docsRes, byMeRes, withMeRes, auditRes] = await Promise.all(requests);
      setDocuments(docsRes.data?.data?.documents || []);
      setSharedByMe(byMeRes.data?.data?.shares || []);
      setSharedWithMe(withMeRes.data?.data?.shares || []);
      if (isAdmin) {
        setAdminAudits(auditRes?.data?.data?.audit_logs || []);
        setOwnerAudits([]);
      } else {
        setOwnerAudits(auditRes?.data?.data?.audit_logs || []);
        setAdminAudits([]);
      }
    } catch (err) {
      setDocsError(err?.message || 'Unable to load your vault documents.');
    } finally {
      setDocsLoading(false);
    }
  }, [user?.id, isAdmin]);

  useEffect(() => {
    fetchDocuments();
  }, [fetchDocuments]);

  const activeOutgoingShares = useMemo(
    () => sharedByMe.filter((item) => item.status !== 'revoked'),
    [sharedByMe]
  );
  const activeIncomingShares = useMemo(
    () => sharedWithMe.filter((item) => item.status !== 'revoked'),
    [sharedWithMe]
  );

  const activeShareCountsByDocId = useMemo(() => {
    return activeOutgoingShares.reduce((acc, item) => {
      acc[item.document_id] = (acc[item.document_id] || 0) + 1;
      return acc;
    }, {});
  }, [activeOutgoingShares]);

  const sharedOwnedDocsCount = useMemo(
    () => documents.filter((doc) => (activeShareCountsByDocId[doc.id] || 0) > 0).length,
    [documents, activeShareCountsByDocId]
  );

  const privateOwnedDocsCount = Math.max(0, documents.length - sharedOwnedDocsCount);
  const sharedCoveragePct =
    documents.length > 0 ? Math.round((sharedOwnedDocsCount / documents.length) * 100) : 0;

  const activitySeries = useMemo(
    () => buildSevenDaySeries(documents, sharedByMe, sharedWithMe),
    [documents, sharedByMe, sharedWithMe]
  );

  const userActivityEvents = useMemo(() => {
    const events = [
      ...documents.map((doc) => ({
        id: `doc-${doc.id}`,
        eventType: 'upload',
        title: `Uploaded ${doc.original_name}`,
        meta: `${getFileTypeLabel(doc.original_name, doc.mime_type)} • ${formatDocumentDate(doc.uploaded_at)}`,
        sortTime: doc.uploaded_at || '',
      })),
      ...sharedByMe.map((share) => ({
        id: `share-${share.id}`,
        eventType: share.status === 'revoked' ? 'revoke' : 'share',
        title:
          share.status === 'revoked'
            ? `Revoked access for ${share.recipient_email}`
            : `Shared with ${share.recipient_email}`,
        meta: `${share.document_name} • ${formatDocumentDate(share.revoked_at || share.created_at)}`,
        sortTime: share.revoked_at || share.created_at || '',
      })),
      ...sharedWithMe.map((share) => ({
        id: `recv-${share.share_id}`,
        eventType: share.status === 'revoked' ? 'revoke' : 'share',
        title:
          share.status === 'revoked'
            ? `Access revoked: ${share.original_name}`
            : `Received ${share.original_name}`,
        meta: `${share.owner_name || share.owner_email || 'Owner'} • ${formatDocumentDate(share.revoked_at || share.shared_at)}`,
        sortTime: share.revoked_at || share.shared_at || '',
      })),
    ];
    events.sort((a, b) => String(b.sortTime).localeCompare(String(a.sortTime)));
    return events;
  }, [documents, sharedByMe, sharedWithMe]);

  const recentActivityItems = useMemo(() => {
    if (isAdmin && adminAudits.length > 0) {
      return adminAudits.slice(0, 5).map((log) => ({
        id: `audit-${log.id}`,
        eventType: log.action,
        title: (log.action || '').toUpperCase(),
        meta: `${log.document_name || log.actor_email || 'Account'} • ${formatDocumentDate(log.timestamp)}`,
      }));
    }
    if (!isAdmin && ownerAudits.length > 0) {
      return ownerAudits.slice(0, 5).map((log) => ({
        id: `owner-audit-${log.id}`,
        eventType: log.action,
        title: `${(log.action || '').toUpperCase()} • ${log.document_name || `Doc #${log.document_id}`}`,
        meta: `${log.actor_name || log.actor_email || 'Actor'} • ${formatDocumentDate(log.timestamp)}`,
      }));
    }
    return userActivityEvents.slice(0, 5);
  }, [isAdmin, adminAudits, ownerAudits, userActivityEvents]);

  const recentActivityCount = isAdmin
    ? adminAudits.length
    : ownerAudits.length > 0
      ? ownerAudits.length
      : userActivityEvents.length;

  const vaultMetrics = useMemo(() => {
    const shareSpark = activitySeries.map((d) => d.shares);
    const recvSpark = activitySeries.map((d) => d.views);
    const totalSpark = activitySeries.map((d) => d.uploads + d.views + d.shares);

    return [
      {
        id: 'total-docs',
        label: 'Total Documents',
        value: docsLoading ? '—' : String(documents.length),
        description: `${privateOwnedDocsCount} private • ${sharedOwnedDocsCount} shared`,
        change: `${sharedCoveragePct}% shared`,
        trend: 'up',
        icon: <FolderLock size={17} />,
        tone: 'blue',
        accent: true,
        gaugePercent: docsLoading ? null : sharedCoveragePct,
        sparkline: null,
      },
      {
        id: 'shared-docs',
        label: 'Shared Documents',
        value: docsLoading ? '—' : String(activeOutgoingShares.length),
        description: `${sharedByMe.filter((s) => s.status === 'revoked').length} revoked in history`,
        change: 'Outgoing',
        trend: 'neutral',
        icon: <Share2 size={17} />,
        tone: 'purple',
        accent: false,
        gaugePercent: null,
        sparkline: shareSpark,
      },
      {
        id: 'received-docs',
        label: 'Received Documents',
        value: docsLoading ? '—' : String(activeIncomingShares.length),
        description: `${sharedWithMe.filter((s) => s.status === 'revoked').length} revoked items`,
        change: 'Incoming',
        trend: 'up',
        icon: <Inbox size={17} />,
        tone: 'pink',
        accent: false,
        gaugePercent: null,
        sparkline: recvSpark,
      },
      {
        id: 'recent-activity',
        label: 'Recent Activity',
        value: docsLoading ? '—' : String(recentActivityCount),
        description: isAdmin
          ? 'Hash-chained audit log events'
          : 'Uploads, shares & received events',
        change: isAdmin ? 'Admin ledger' : 'Live vault',
        trend: 'up',
        icon: <Activity size={17} />,
        tone: 'cyan',
        accent: false,
        gaugePercent: null,
        sparkline: totalSpark,
      },
    ];
  }, [
    activitySeries,
    docsLoading,
    documents.length,
    privateOwnedDocsCount,
    sharedOwnedDocsCount,
    sharedCoveragePct,
    activeOutgoingShares.length,
    sharedByMe,
    activeIncomingShares.length,
    sharedWithMe,
    recentActivityCount,
    isAdmin,
  ]);

  const recentDocumentRows = useMemo(() => {
    const ownedIds = new Set(documents.map((doc) => doc.id));

    const ownedRows = documents.map((doc) => {
      const fileType = getFileTypeLabel(doc.original_name, doc.mime_type);
      const sharesCount = activeShareCountsByDocId[doc.id] || 0;
      return {
        rowKey: `owned-${doc.id}`,
        rawId: doc.id,
        name: doc.original_name,
        fileType,
        mimeType: doc.mime_type,
        ownerLabel: doc.owner_name || user?.name || 'You',
        isOwner: true,
        sortDate: doc.uploaded_at || '',
        dateFormatted: formatDocumentDate(doc.uploaded_at),
        sharesCount,
        statusLabel: sharesCount > 0 ? `Shared (${sharesCount})` : 'Private',
        statusVariant: getSharingStatusVariant(sharesCount > 0 ? 'Shared' : 'Private'),
        canView: true,
        canDownload: true,
        canShare: true,
        canRevoke: sharesCount > 0,
        permission: 'DOWNLOAD',
      };
    });

    const receivedRows = sharedWithMe
      .filter((share) => !ownedIds.has(share.document_id))
      .map((share) => {
        const fileType = getFileTypeLabel(share.original_name, share.mime_type);
        const permUpper = (share.permission || 'view').toUpperCase();
        const isRevoked = share.status === 'revoked';
        return {
          rowKey: `recv-${share.share_id}`,
          rawId: share.document_id,
          name: share.original_name,
          fileType,
          mimeType: share.mime_type,
          ownerLabel: share.owner_name || share.owner_email || 'Owner',
          isOwner: false,
          sortDate: share.shared_at || '',
          dateFormatted: formatDocumentDate(share.shared_at),
          sharesCount: 0,
          statusLabel: isRevoked ? 'Revoked' : `${permUpper} Access`,
          statusVariant: isRevoked ? 'danger' : getPermissionVariant(permUpper),
          canView: !isRevoked,
          canDownload: !isRevoked && permUpper === 'DOWNLOAD',
          canShare: isAdmin && !isRevoked,
          canRevoke: false,
          permission: permUpper,
        };
      });

    const combined = [...ownedRows, ...receivedRows].sort((a, b) =>
      String(b.sortDate).localeCompare(String(a.sortDate))
    );

    const q = searchQuery.trim().toLowerCase();
    if (!q) return combined;
    return combined.filter(
      (row) =>
        row.name.toLowerCase().includes(q) ||
        row.ownerLabel.toLowerCase().includes(q) ||
        row.fileType.toLowerCase().includes(q) ||
        row.statusLabel.toLowerCase().includes(q)
    );
  }, [documents, sharedWithMe, activeShareCountsByDocId, user?.name, isAdmin, searchQuery]);

  const storageStats = useMemo(() => {
    const totalBytes = documents.reduce((sum, doc) => sum + Number(doc.size_bytes || 0), 0);
    const pdfBytes = documents
      .filter((doc) => getFileTypeLabel(doc.original_name, doc.mime_type) === 'PDF')
      .reduce((sum, doc) => sum + Number(doc.size_bytes || 0), 0);
    const docBytes = documents
      .filter((doc) => ['DOCX', 'XLSX', 'TXT', 'CSV'].includes(getFileTypeLabel(doc.original_name, doc.mime_type)))
      .reduce((sum, doc) => sum + Number(doc.size_bytes || 0), 0);
    const imgBytes = Math.max(0, totalBytes - pdfBytes - docBytes);
    const denom = Math.max(1, totalBytes);
    const pdfPct = totalBytes ? Math.round((pdfBytes / denom) * 100) : 0;
    const officePct = totalBytes ? Math.round((docBytes / denom) * 100) : 0;
    const imgPct = totalBytes ? Math.max(0, 100 - pdfPct - officePct) : 0;
    const avgBytes = documents.length > 0 ? Math.round(totalBytes / documents.length) : 0;

    return {
      totalBytes,
      totalFormatted: formatFileSize(totalBytes),
      uploadStats: [
        { label: 'Active Vault Files', value: String(documents.length), note: 'Stored privately outside static root' },
        { label: 'Total Vault Size', value: formatFileSize(totalBytes), note: 'Verified SHA-256 checksums' },
        { label: 'Average File Size', value: formatFileSize(avgBytes), note: '10 MB max per upload' },
        { label: 'Active Recipient Grants', value: String(activeOutgoingShares.length), note: 'VIEW / DOWNLOAD RBAC' },
      ],
      segments: [
        { id: 'pdf', label: 'PDF Documents', tone: 'blue', size: formatFileSize(pdfBytes), percent: pdfPct },
        { id: 'office', label: 'Text, CSV & Office', tone: 'purple', size: formatFileSize(docBytes), percent: officePct },
        { id: 'images', label: 'Images & Other', tone: 'cyan', size: formatFileSize(imgBytes), percent: imgPct },
      ],
    };
  }, [documents, activeOutgoingShares.length]);

  const permissionDistribution = useMemo(() => {
    const allGrants = [...sharedByMe, ...sharedWithMe];
    const total = allGrants.length;
    const viewOnly = allGrants.filter(
      (item) => item.status !== 'revoked' && String(item.permission || 'view').toLowerCase() === 'view'
    ).length;
    const download = allGrants.filter(
      (item) => item.status !== 'revoked' && String(item.permission || '').toLowerCase() === 'download'
    ).length;
    const revoked = allGrants.filter((item) => item.status === 'revoked').length;
    const pct = (count) => (total > 0 ? Math.round((count / total) * 100) : 0);

    return {
      total,
      viewOnly,
      download,
      revoked,
      rows: [
        { id: 'view', label: 'View-Only Access', count: viewOnly, percent: pct(viewOnly), tone: 'cyan' },
        { id: 'download', label: 'Download Access', count: download, percent: pct(download), tone: 'purple' },
        { id: 'revoked', label: 'Revoked Grants', count: revoked, percent: pct(revoked), tone: 'danger' },
      ],
    };
  }, [sharedByMe, sharedWithMe]);

  const securityEventItems = useMemo(() => {
    if (isAdmin && adminAudits.length > 0) {
      return adminAudits
        .filter((log) => log.metadata?.outcome === 'failed' || log.action === 'revoke' || log.action === 'delete')
        .slice(0, 4)
        .map((log) => ({
          id: `sec-${log.id}`,
          eventType: log.action,
          action: `${(log.action || '').toUpperCase()}${log.document_name ? ` • ${log.document_name}` : ''}`,
          status: log.metadata?.outcome === 'failed' ? 'Blocked' : 'Recorded',
          meta: `${log.actor_email || 'System'} • ${formatDocumentDate(log.timestamp)}`,
        }));
    }

    const items = [
      ...sharedByMe
        .filter((share) => share.status === 'revoked')
        .map((share) => ({
          id: `rev-out-${share.id}`,
          eventType: 'revoke',
          action: `Revoked ${share.document_name}`,
          status: 'Revoked',
          meta: `${share.recipient_email} • ${formatDocumentDate(share.revoked_at)}`,
        })),
      ...sharedWithMe
        .filter((share) => share.status === 'revoked')
        .map((share) => ({
          id: `rev-in-${share.share_id}`,
          eventType: 'revoke',
          action: `Access revoked: ${share.original_name}`,
          status: 'Blocked',
          meta: `${share.owner_email} • ${formatDocumentDate(share.revoked_at)}`,
        })),
    ];
    return items.slice(0, 4);
  }, [isAdmin, adminAudits, sharedByMe, sharedWithMe]);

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
    await fetchDocuments();
  };

  const handleRevokeSuccess = async ({ document: targetDoc, share, alreadyRevoked }) => {
    setActionError('');
    setActionNotice(
      alreadyRevoked
        ? `${share?.recipient_email || 'Recipient'} already had access revoked for "${targetDoc?.name || 'document'}".`
        : `Revoked ${share?.recipient_email || 'recipient'}'s access to "${targetDoc?.name || 'document'}" immediately.`
    );
    await fetchDocuments();
  };

  return (
    <div>
      {/* Reference-Matched Dashboard Header Strip */}
      <header className="tv-dash-header" aria-label="Dashboard Overview Header">
        <div className="tv-dash-header__left">
          <div className="tv-dash-header__eyebrow">
            <Badge variant="lavender" dot>
              {user.name}
            </Badge>
            <Badge variant="cyan">
              {isAdmin ? 'Admin Governance' : 'Private Vault'}
            </Badge>
          </div>
          <h1 className="tv-dash-header__title">Dashboard</h1>
          <p className="tv-dash-header__sub">
            Live encrypted document sharing metrics and RBAC telemetry.
          </p>
        </div>

        <div className="tv-dash-header__actions">
          <span className="tv-window-pill">
            <Calendar size={14} aria-hidden="true" />
            <span>Last 7 Days • Live</span>
          </span>
          {isAdmin ? (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<FileClock size={15} />}
              onClick={() => navigate('/audit-logs')}
            >
              Audit Logs
            </Button>
          ) : (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<History size={15} />}
              onClick={() => navigate('/audit-trail')}
            >
              Audit Trail
            </Button>
          )}
          <Button
            variant="primary"
            size="sm"
            leftIcon={<UploadCloud size={15} />}
            onClick={() => navigate('/upload')}
          >
            Upload Document
          </Button>
        </div>
      </header>

      <AlertBanner
        tone="success"
        message={actionNotice}
        onDismiss={() => setActionNotice('')}
        style={{ marginBottom: actionNotice ? 'var(--space-4)' : 0 }}
      />
      <AlertBanner
        tone="danger"
        message={actionError}
        onDismiss={() => setActionError('')}
        style={{ marginBottom: actionError ? 'var(--space-4)' : 0 }}
      />

      {/* Row 1: Glowing Statistic Cards with Real Sparklines & Arc Gauge */}
      <div className="tv-stats-grid">
        {vaultMetrics.map((metric) => (
          <StatCard
            key={metric.id}
            label={metric.label}
            value={metric.value}
            description={metric.description}
            change={metric.change}
            trend={metric.trend}
            icon={metric.icon}
            iconTone={metric.tone}
            gradientAccent={metric.accent}
            sparkline={metric.sparkline}
            gaugePercent={metric.gaugePercent}
          />
        ))}
      </div>

      {/* Row 2: Vault Access Flow (Left) & 7-Day Gradient Pillars Chart (Right) */}
      <div className="tv-dash-main-grid">
        <Card gradientAccent>
          <CardHeader
            title="Vault Access Flow"
            subtitle="Live server-verified document distribution across access policies"
            action={
              <Button
                variant="ghost"
                size="sm"
                onClick={() => navigate('/shared-access')}
              >
                Manage Access
              </Button>
            }
          />
          <CardBody>
            <VaultFlowChart
              ownedCount={documents.length}
              receivedActiveCount={activeIncomingShares.length}
              privateCount={privateOwnedDocsCount}
              viewOnlyCount={permissionDistribution.viewOnly}
              downloadCount={permissionDistribution.download}
              revokedCount={permissionDistribution.revoked}
            />
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Document Activity Chart"
            subtitle="7-day upload, received, and document sharing cadence"
            action={
              <Badge variant="cyan" icon={<Activity size={12} />}>
                Last 7 Days
              </Badge>
            }
          />
          <CardBody>
            <DocumentActivityChart
              data={activitySeries}
              seriesLabels={{
                first: 'Uploads',
                second: 'Received',
                third: 'Shares',
              }}
            />
          </CardBody>
        </Card>
      </div>

      {/* Row 3: Format/Permission Mix Donut (Left) & Recent Documents Table (Right) */}
      <div className="tv-dash-bottom-grid">
        <Card>
          <CardHeader
            title="Vault Mix"
            subtitle="Real storage format split and share permissions"
            action={
              <Badge variant="lavender" icon={<PieChart size={12} />}>
                Live Split
              </Badge>
            }
          />
          <CardBody>
            <VaultMixDonut
              formatSegments={storageStats.segments}
              totalSizeFormatted={storageStats.totalFormatted}
              totalOwnedCount={documents.length}
              permissionRows={permissionDistribution.rows}
              totalGrants={permissionDistribution.total}
            />
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Recent Documents"
            subtitle="Owned uploads and shared vault items with live RBAC actions"
            action={
              <Button
                variant="ghost"
                size="sm"
                onClick={() => navigate('/documents')}
              >
                See All ({documents.length})
              </Button>
            }
          />
          <CardBody>
            <AlertBanner
              tone="danger"
              message={docsError}
              style={{ marginBottom: docsError ? 'var(--space-3)' : 0 }}
            />

            {docsLoading ? (
              <div className="tv-skeleton-stack" aria-label="Loading recent documents">
                {[0, 1, 2, 3].map((idx) => (
                  <div key={idx} className="tv-skeleton-row">
                    <div className="tv-skeleton-box" style={{ inlineSize: 34, blockSize: 34 }} />
                    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
                      <div className="tv-skeleton-box" style={{ inlineSize: '62%', blockSize: 12 }} />
                      <div className="tv-skeleton-box" style={{ inlineSize: '38%', blockSize: 10 }} />
                    </div>
                    <div className="tv-skeleton-box" style={{ inlineSize: 72, blockSize: 22 }} />
                  </div>
                ))}
              </div>
            ) : recentDocumentRows.length === 0 ? (
              <p className="tv-empty-state" style={{ paddingBlock: '2rem' }}>
                {searchQuery.trim()
                  ? `No recent documents match "${searchQuery.trim()}".`
                  : 'No documents in your vault yet. Use Quick Secure Upload below to add your first file.'}
              </p>
            ) : (
              <div className="tv-table-wrap">
                <table className="tv-table tv-table--compact">
                  <thead>
                    <tr>
                      <th>Document</th>
                      <th>Owner</th>
                      <th>Date</th>
                      <th>Access</th>
                      <th style={{ textAlign: 'end' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentDocumentRows.slice(0, 6).map((row) => (
                      <tr key={row.rowKey}>
                        <td>
                          <div className="tv-file-cell">
                            <FileTypeIcon fileType={row.fileType} />
                            <div style={{ minInlineSize: 0 }}>
                              <div className="tv-file-cell__name truncate" title={row.name}>
                                {row.name}
                              </div>
                              <div className="tv-file-cell__meta">
                                {row.fileType} • {row.isOwner ? 'Owner' : 'Shared Item'}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="truncate" style={{ maxInlineSize: '115px' }}>
                          {row.ownerLabel}
                        </td>
                        <td className="tabular-nums">{row.dateFormatted}</td>
                        <td>
                          <Badge variant={row.statusVariant}>{row.statusLabel}</Badge>
                        </td>
                        <td style={{ textAlign: 'end' }}>
                          <div className="tv-table-actions">
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={`View ${row.name}`}
                              title="View Document"
                              disabled={!row.canView}
                              onClick={() => setPreviewDoc(row)}
                            >
                              <Eye size={14} />
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={`Download ${row.name}`}
                              title={
                                row.canDownload
                                  ? 'Download Document'
                                  : 'Download restricted to DOWNLOAD permission'
                              }
                              disabled={!row.canDownload || downloadingId === row.rawId}
                              onClick={() => handleDownload(row)}
                            >
                              <Download size={14} />
                            </Button>
                            {row.canShare && (
                              <Button
                                variant="ghost"
                                size="sm"
                                aria-label={`Share ${row.name}`}
                                title="Share Document"
                                onClick={() => setShareDoc(row)}
                              >
                                <Share2 size={14} />
                              </Button>
                            )}
                            {row.canRevoke && (
                              <Button
                                variant="ghost"
                                size="sm"
                                aria-label={`Revoke access for ${row.name}`}
                                title="Revoke Share Access"
                                onClick={() => setRevokeDoc(row)}
                              >
                                <ShieldOff size={14} />
                              </Button>
                            )}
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
      </div>

      {/* Row 4: Quick Secure Upload, Vault Stats & Role-Gated Audit / Sharing Activity */}
      <div className="tv-dashboard-grid">
        <div className="tv-stack-col">
          <Card gradientAccent>
            <CardHeader
              title="Quick Secure Upload"
              subtitle="Upload allowlisted files (PDF, TXT, CSV, PNG, JPG, DOCX, XLSX) up to 10 MB"
              action={
                <Badge variant="lavender" icon={<Lock size={12} />}>
                  Private Vault
                </Badge>
              }
            />
            <CardBody>
              <DocumentUploadWidget compact onUploadSuccess={fetchDocuments} />
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="Document Upload Statistics"
              subtitle="Live upload volume, file sizing, and share breakdown"
              action={
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => navigate('/documents')}
                >
                  Open Files
                </Button>
              }
            />
            <CardBody>
              <div className="tv-admin-doc-grid">
                {storageStats.uploadStats.map((stat) => (
                  <div key={stat.label} className="tv-admin-metric-tile">
                    <span className="tv-stat-card__label">{stat.label}</span>
                    <span className="tv-admin-metric-tile__val tabular-nums">
                      {stat.value}
                    </span>
                    <span className="tv-file-cell__meta">{stat.note}</span>
                  </div>
                ))}
              </div>
            </CardBody>
          </Card>
        </div>

        <div className="tv-stack-col">
          <Card>
            <CardHeader
              title={isAdmin ? 'Recent Audit Activity' : 'Recent Vault Activity'}
              subtitle={
                isAdmin
                  ? 'Latest hash-chained audit events across TrustVault'
                  : 'Read-only audit events on documents you own'
              }
              action={
                isAdmin ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => navigate('/audit-logs')}
                  >
                    Audit Ledger
                  </Button>
                ) : (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => navigate('/audit-trail')}
                  >
                    Audit Trail
                  </Button>
                )
              }
            />
            <CardBody>
              {recentActivityItems.length === 0 ? (
                <p className="tv-empty-state" style={{ paddingBlock: '1rem' }}>
                  No recent vault activity recorded yet.
                </p>
              ) : (
                <ul className="tv-activity-list">
                  {recentActivityItems.map((log) => (
                    <li key={log.id} className="tv-activity-item">
                      <AuditEventIcon eventType={log.eventType} />
                      <div className="tv-activity-item__content">
                        <p className="tv-activity-item__title">{log.title}</p>
                        <p className="tv-activity-item__meta">{log.meta}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="Quick Actions"
              subtitle="Jump straight to document and access workflows"
            />
            <CardBody>
              <div className="tv-quick-actions-grid">
                <button
                  type="button"
                  className="tv-quick-card tv-quick-card--blue-cyan"
                  onClick={() => navigate('/upload')}
                >
                  <div className="tv-quick-card__top">
                    <span className="tv-quick-card__icon" aria-hidden="true">
                      <UploadCloud size={18} />
                    </span>
                    <ChevronRight size={16} aria-hidden="true" />
                  </div>
                  <div>
                    <p className="tv-quick-card__title">Upload Document</p>
                    <p className="tv-quick-card__desc">Stage & preview files</p>
                  </div>
                </button>

                <button
                  type="button"
                  className="tv-quick-card tv-quick-card--lavender-pink"
                  onClick={() => navigate('/documents')}
                >
                  <div className="tv-quick-card__top">
                    <span className="tv-quick-card__icon" aria-hidden="true">
                      <Share2 size={18} />
                    </span>
                    <ChevronRight size={16} aria-hidden="true" />
                  </div>
                  <div>
                    <p className="tv-quick-card__title">My Documents</p>
                    <p className="tv-quick-card__desc">Share & manage files</p>
                  </div>
                </button>

                {isAdmin ? (
                  <button
                    type="button"
                    className="tv-quick-card tv-quick-card--blue-lavender"
                    onClick={() => navigate('/admin')}
                  >
                    <div className="tv-quick-card__top">
                      <span className="tv-quick-card__icon" aria-hidden="true">
                        <ShieldCheck size={18} />
                      </span>
                      <ChevronRight size={16} aria-hidden="true" />
                    </div>
                    <div>
                      <p className="tv-quick-card__title">Admin Dashboard</p>
                      <p className="tv-quick-card__desc">System governance</p>
                    </div>
                  </button>
                ) : (
                  <button
                    type="button"
                    className="tv-quick-card tv-quick-card--blue-lavender"
                    onClick={() => navigate('/shared-with-me')}
                  >
                    <div className="tv-quick-card__top">
                      <span className="tv-quick-card__icon" aria-hidden="true">
                        <Inbox size={18} />
                      </span>
                      <ChevronRight size={16} aria-hidden="true" />
                    </div>
                    <div>
                      <p className="tv-quick-card__title">Shared With Me</p>
                      <p className="tv-quick-card__desc">View received files</p>
                    </div>
                  </button>
                )}

                <button
                  type="button"
                  className="tv-quick-card tv-quick-card--cyan-emerald"
                  onClick={() => navigate('/shared-by-me')}
                >
                  <div className="tv-quick-card__top">
                    <span className="tv-quick-card__icon" aria-hidden="true">
                      <KeyRound size={18} />
                    </span>
                    <ChevronRight size={16} aria-hidden="true" />
                  </div>
                  <div>
                    <p className="tv-quick-card__title">Shared By Me</p>
                    <p className="tv-quick-card__desc">Outgoing recipients</p>
                  </div>
                </button>
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="Security Events"
              subtitle="Revocations, blocked attempts, and governance highlights"
              action={
                <Badge
                  variant={securityEventItems.length > 0 ? 'warning' : 'success'}
                  icon={<ShieldAlert size={12} />}
                >
                  {securityEventItems.length} Recorded
                </Badge>
              }
            />
            <CardBody>
              {securityEventItems.length === 0 ? (
                <p className="tv-empty-state" style={{ paddingBlock: '1rem' }}>
                  No revocations or blocked security events recorded.
                </p>
              ) : (
                <ul className="tv-activity-list">
                  {securityEventItems.map((event) => (
                    <li key={event.id} className="tv-activity-item">
                      <AuditEventIcon eventType={event.eventType} />
                      <div className="tv-activity-item__content">
                        <div
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: '0.5rem',
                          }}
                        >
                          <p className="tv-activity-item__title">{event.action}</p>
                          <Badge variant={getAuditStatusVariant(event.status)} dot>
                            {event.status}
                          </Badge>
                        </div>
                        <p className="tv-activity-item__meta">{event.meta}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </div>
      </div>

      <DocumentPreviewModal
        isOpen={Boolean(previewDoc)}
        documentItem={previewDoc}
        onClose={() => setPreviewDoc(null)}
        onDownload={handleDownload}
        onAccessDenied={(message) => {
          setActionError(message || 'Access to this document has been revoked.');
          fetchDocuments();
        }}
        downloading={Boolean(previewDoc && downloadingId === previewDoc.rawId)}
        permission={previewDoc?.permission || 'DOWNLOAD'}
        ownerLabel={previewDoc?.isOwner ? null : previewDoc?.ownerLabel}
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
    </div>
  );
}
