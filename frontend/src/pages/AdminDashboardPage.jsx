import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  FileCheck2,
  FolderLock,
  Lock,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Users,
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
import { AuditEventIcon } from '../components/vault';
import { PageHeader } from '../components/layout';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';
import { adminService, auditService } from '../services';
import { getAuditStatusVariant } from '../utils/badgeVariants';
import { formatDocumentDate } from '../utils/documentFormatters';
import './Pages.css';

const USER_STAT_ICONS = [
  { icon: <Users size={20} />, tone: 'blue' },
  { icon: <UserCheck size={20} />, tone: 'lavender' },
  { icon: <ShieldCheck size={20} />, tone: 'success' },
  { icon: <ShieldAlert size={20} />, tone: 'warning' },
];

export function AdminDashboardPage() {
  usePageTitle('Admin Dashboard');
  const navigate = useNavigate();
  const { user } = useAuth();
  const [adminStatus, setAdminStatus] = useState('loading');
  const [overviewData, setOverviewData] = useState(null);
  const [recentAudits, setRecentAudits] = useState([]);

  useEffect(() => {
    let active = true;
    adminService
      .getOverview()
      .then(async (res) => {
        if (!active) return;
        setOverviewData(res.data?.data ?? null);
        setAdminStatus('authorized');
        try {
          const auditRes = await auditService.getAuditLogs({ limit: 5 });
          if (active) {
            setRecentAudits(auditRes.data?.data?.audit_logs || []);
          }
        } catch {
          // Keep overview visible even if audit preview fails
        }
      })
      .catch((err) => {
        if (!active) return;
        setAdminStatus(err?.status === 403 ? 'forbidden' : 'error');
      });

    return () => {
      active = false;
    };
  }, []);

  if (adminStatus === 'loading') {
    return (
      <Card>
        <CardBody>
          <p className="tv-empty-state">Verifying administrator authorization...</p>
        </CardBody>
      </Card>
    );
  }

  if (adminStatus === 'forbidden') {
    return (
      <div>
        <PageHeader
          title="Admin Dashboard"
          subtitle="Restricted administrative governance console."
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
                The Flask backend enforced authorization on{' '}
                <code>GET /api/admin/overview</code> and denied access.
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

  const userDirectory = overviewData?.user_directory || [];
  const chainValid = Boolean(overviewData?.chain_verification?.valid);

  const resolvedUserStats = [
    {
      label: 'Total Registered Users',
      value: String(overviewData?.total_users ?? 0),
      description: `${overviewData?.standard_users ?? 0} standard • ${overviewData?.admin_users ?? 0} admin`,
      change: 'Live MySQL accounts',
      trend: 'up',
    },
    {
      label: 'Active Server Sessions',
      value: String(overviewData?.active_sessions ?? 0),
      description: 'Non-revoked server sessions in MySQL',
      change: 'HttpOnly + CSRF bound',
      trend: 'neutral',
    },
    {
      label: 'Audit Hash Chain',
      value: chainValid ? 'Verified' : 'Attention',
      description: `${overviewData?.chain_verification?.verified_entries ?? 0} of ${overviewData?.chain_verification?.total_entries ?? 0} verified`,
      change: chainValid ? 'SHA-256 valid' : 'Chain mismatch',
      trend: chainValid ? 'up' : 'down',
    },
    {
      label: 'Revoked Shares & Soft Deletes',
      value: String((overviewData?.revoked_shares ?? 0) + (overviewData?.deleted_documents ?? 0)),
      description: `${overviewData?.revoked_shares ?? 0} revoked • ${overviewData?.deleted_documents ?? 0} soft-deleted`,
      change: 'History preserved',
      trend: 'neutral',
    },
  ];

  const liveDocumentStats = [
    {
      label: 'Active Documents',
      value: String(overviewData?.total_documents ?? 0),
      detail: `${overviewData?.deleted_documents ?? 0} soft-deleted retained in DB`,
    },
    {
      label: 'Active Share Grants',
      value: String(overviewData?.active_shares ?? 0),
      detail: `${overviewData?.revoked_shares ?? 0} revoked rules preserved`,
    },
    {
      label: 'Audit Ledger Entries',
      value: String(overviewData?.total_audit_logs ?? 0),
      detail: 'Append-only immutable events',
    },
    {
      label: 'Hash Chain Status',
      value: chainValid ? 'Verified' : 'Mismatch',
      detail: `${overviewData?.chain_verification?.verified_entries ?? 0} entries checked`,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Admin Dashboard"
        subtitle="Organization-wide user statistics, document metrics, and audit governance overview."
        badge={<Badge variant="lavender">Admin Verified</Badge>}
        actions={
          <Button
            variant="primary"
            rightIcon={<ArrowRight size={15} />}
            onClick={() => navigate('/audit-logs')}
          >
            Open Full Audit Ledger
          </Button>
        }
      />

      {adminStatus === 'error' && (
        <AlertBanner
          tone="danger"
          message="Unable to load administrative overview from the backend."
          style={{ marginBottom: 'var(--space-4)' }}
        />
      )}

      <div className="tv-stats-grid">
        {resolvedUserStats.map((stat, idx) => {
          const visual = USER_STAT_ICONS[idx % USER_STAT_ICONS.length];
          return (
            <StatCard
              key={stat.label}
              label={stat.label}
              value={stat.value}
              description={stat.description}
              change={stat.change}
              trend={stat.trend}
              icon={visual.icon}
              iconTone={visual.tone}
            />
          );
        })}
      </div>

      <div className="tv-dashboard-grid" style={{ marginBottom: 'var(--space-6)' }}>
        <Card gradientAccent>
          <CardHeader
            title="Document Statistics"
            subtitle="Aggregated vault volume, active shares, and audit verification"
            action={
              <Badge variant="primary" icon={<FolderLock size={12} />}>
                Platform Totals
              </Badge>
            }
          />
          <CardBody>
            <div className="tv-admin-doc-grid">
              {liveDocumentStats.map((item) => (
                <div key={item.label} className="tv-admin-metric-tile">
                  <span className="tv-stat-card__label">{item.label}</span>
                  <span className="tv-admin-metric-tile__val tabular-nums">
                    {item.value}
                  </span>
                  <span className="tv-file-cell__meta">{item.detail}</span>
                </div>
              ))}
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Audit Overview"
            subtitle="Latest system-wide verification events"
            action={
              <Button
                variant="ghost"
                size="sm"
                onClick={() => navigate('/audit-logs')}
              >
                Inspect All
              </Button>
            }
          />
          <CardBody>
            {recentAudits.length === 0 ? (
              <p className="tv-empty-state" style={{ paddingBlock: '1.5rem' }}>
                No audit events logged yet.
              </p>
            ) : (
              <ul className="tv-activity-list">
                {recentAudits.slice(0, 4).map((log) => {
                  const outcomeLabel =
                    log.metadata?.outcome === 'failed' ? 'Blocked' : 'Success';
                  return (
                    <li key={log.id} className="tv-activity-item">
                      <AuditEventIcon eventType={log.action} />
                      <div className="tv-activity-item__content">
                        <div
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: '0.5rem',
                          }}
                        >
                          <p className="tv-activity-item__title">
                            {(log.action || '').toUpperCase()}
                          </p>
                          <Badge variant={getAuditStatusVariant(outcomeLabel)}>
                            {outcomeLabel}
                          </Badge>
                        </div>
                        <p className="tv-activity-item__meta">
                          {log.actor_email || 'Unknown'} •{' '}
                          {log.document_name || 'System'} •{' '}
                          {formatDocumentDate(log.timestamp)}
                        </p>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Organization User Directory"
          subtitle="Live registered TRUSTVAULT accounts and active vault footprint"
          action={
            <Badge variant="lavender" icon={<FileCheck2 size={12} />}>
              {userDirectory.length} Registered Accounts
            </Badge>
          }
        />
        <CardBody>
          {userDirectory.length === 0 ? (
            <p className="tv-empty-state" style={{ paddingBlock: '1.5rem' }}>
              No registered accounts found.
            </p>
          ) : (
            <div className="tv-table-wrap">
              <table className="tv-table">
                <thead>
                  <tr>
                    <th>User</th>
                    <th>Role</th>
                    <th>Active Documents</th>
                    <th>Active Sessions</th>
                    <th>Registered</th>
                  </tr>
                </thead>
                <tbody>
                  {userDirectory.map((member) => (
                    <tr key={member.id}>
                      <td>
                        <div className="tv-file-cell__name">{member.name}</div>
                        <div className="tv-file-cell__meta">{member.email}</div>
                      </td>
                      <td>
                        <Badge variant={member.role === 'admin' ? 'lavender' : 'primary'}>
                          {String(member.role || 'user').toUpperCase()}
                        </Badge>
                      </td>
                      <td className="tabular-nums">{member.documents_count}</td>
                      <td className="tabular-nums">{member.active_sessions}</td>
                      <td className="tabular-nums">
                        {member.created_at ? formatDocumentDate(member.created_at) : '—'}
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
  );
}
