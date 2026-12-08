import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bell,
  Check,
  CheckCheck,
  Inbox,
  RefreshCw,
  Share2,
  ShieldAlert,
  ShieldOff,
  UserPlus,
} from 'lucide-react';
import { PageHeader } from '../components/layout';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  Modal,
} from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';
import { notificationService } from '../services';
import { formatDocumentDate } from '../utils/documentFormatters';
import './Pages.css';

const FILTERS = [
  { id: 'all', label: 'All' },
  { id: 'unread', label: 'Unread' },
  { id: 'read', label: 'Read' },
];

export function NotificationsPage() {
  usePageTitle('Notifications');
  const navigate = useNavigate();
  const { user } = useAuth();

  const [items, setItems] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [filterBy, setFilterBy] = useState('all');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [noticeMsg, setNoticeMsg] = useState('');
  const [markingAll, setMarkingAll] = useState(false);
  const [revokedNotice, setRevokedNotice] = useState(null);

  const loadAll = useCallback(async () => {
    if (!user?.id) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await notificationService.getNotifications({
        status: filterBy,
        limit: 100,
      });
      const payload = res.data?.data;
      setItems(payload?.notifications || []);
      setUnreadCount(Number(payload?.unread_count ?? 0));
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to load notifications.');
    } finally {
      setLoading(false);
    }
  }, [user?.id, filterBy]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleMarkRead = async (notifId) => {
    setErrorMsg('');
    try {
      const res = await notificationService.markAsRead(notifId);
      const updated = res.data?.data?.notification;
      const nextCount = res.data?.data?.unread_count;
      setItems((prev) => {
        const mapped = prev.map((item) =>
          item.id === notifId ? updated || { ...item, is_read: true } : item
        );
        return filterBy === 'unread' ? mapped.filter((item) => !item.is_read) : mapped;
      });
      if (typeof nextCount === 'number') setUnreadCount(nextCount);
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to mark notification as read.');
    }
  };

  const handleMarkAllRead = async () => {
    if (markingAll || unreadCount === 0) return;
    setMarkingAll(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      const res = await notificationService.markAllAsRead();
      const count = res.data?.data?.marked_count ?? 0;
      setNoticeMsg(`Marked ${count} notification${count === 1 ? '' : 's'} as read.`);
      await loadAll();
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to mark all notifications as read.');
    } finally {
      setMarkingAll(false);
    }
  };

  const handleOpenNotification = async (item) => {
    if (!item.is_read) {
      await handleMarkRead(item.id);
    }
    if (item.is_revoked || item.access_status === 'revoked') {
      setRevokedNotice(item);
      return;
    }
    if (item.target_url) {
      navigate(item.target_url);
    }
  };

  return (
    <div>
      <PageHeader
        title="Notifications"
        subtitle="Real-time server-verified alerts scoped strictly to your TrustVault account."
        badge={
          <Badge variant={unreadCount > 0 ? 'cyan' : 'success'} icon={<Bell size={12} />}>
            {unreadCount} Unread
          </Badge>
        }
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<RefreshCw size={15} />}
              onClick={loadAll}
              disabled={loading}
            >
              Refresh
            </Button>
            {unreadCount > 0 && (
              <Button
                variant="primary"
                size="sm"
                leftIcon={<CheckCheck size={15} />}
                loading={markingAll}
                onClick={handleMarkAllRead}
              >
                Mark All Read
              </Button>
            )}
          </>
        }
      />

      <AlertBanner
        tone="success"
        message={noticeMsg}
        onDismiss={() => setNoticeMsg('')}
        style={{ marginBottom: noticeMsg ? 'var(--space-4)' : 0 }}
      />
      <AlertBanner
        tone="danger"
        message={errorMsg}
        onDismiss={() => setErrorMsg('')}
        style={{ marginBottom: errorMsg ? 'var(--space-4)' : 0 }}
      />

      <Card>
        <CardHeader
          title="Activity Feed"
          subtitle="Clicking an active share alert opens Shared With Me subject to live RBAC checks"
          action={
            <div className="tv-filter-pills" role="tablist" aria-label="Notification filter">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  role="tab"
                  aria-selected={filterBy === f.id}
                  className={`tv-filter-pill ${filterBy === f.id ? 'is-active' : ''}`}
                  onClick={() => setFilterBy(f.id)}
                >
                  {f.label}
                </button>
              ))}
            </div>
          }
        />
        <CardBody>
          {loading ? (
            <div className="tv-skeleton-stack" aria-label="Loading notifications">
              {[0, 1, 2].map((i) => (
                <div key={i} className="tv-skeleton-row">
                  <div className="tv-skeleton-box" style={{ inlineSize: 34, blockSize: 34 }} />
                  <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <div className="tv-skeleton-box" style={{ inlineSize: '55%', blockSize: 12 }} />
                    <div className="tv-skeleton-box" style={{ inlineSize: '36%', blockSize: 10 }} />
                  </div>
                </div>
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="tv-empty-state">
              <Inbox size={28} style={{ marginInline: 'auto', marginBottom: 10, opacity: 0.7 }} />
              <p>No {filterBy === 'all' ? '' : `${filterBy} `}notifications found.</p>
            </div>
          ) : (
            <ul className="tv-activity-list">
              {items.map((item) => {
                const icon = item.is_revoked ? (
                  <ShieldOff size={16} />
                ) : item.event_type === 'share_granted' ? (
                  <Share2 size={16} />
                ) : item.event_type === 'admin_user_registered' ? (
                  <UserPlus size={16} />
                ) : (
                  <ShieldAlert size={16} />
                );
                const tone =
                  item.is_revoked || item.event_type === 'admin_security_alert'
                    ? 'danger'
                    : item.event_type === 'share_granted'
                      ? 'cyan'
                      : 'lavender';

                return (
                  <li
                    key={item.id}
                    className={`tv-notif-page-row ${!item.is_read ? 'is-unread' : ''}`}
                  >
                    <div
                      role="button"
                      tabIndex={0}
                      className="tv-notif-page-row__main"
                      onClick={() => handleOpenNotification(item)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          handleOpenNotification(item);
                        }
                      }}
                    >
                      <span
                        className={`tv-notif-item__icon tv-notif-item__icon--${tone}`}
                        aria-hidden="true"
                      >
                        {icon}
                      </span>

                      <div className="tv-activity-item__content">
                        <div className="tv-notif-page-row__top">
                          <p className="tv-activity-item__title">{item.title}</p>
                          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                            {!item.is_read && <Badge variant="cyan" dot>Unread</Badge>}
                            {item.is_revoked ? (
                              <Badge variant="danger">Revoked</Badge>
                            ) : item.permission ? (
                              <Badge variant={item.permission === 'download' ? 'lavender' : 'cyan'}>
                                {item.permission.toUpperCase()}
                              </Badge>
                            ) : null}
                          </div>
                        </div>
                        <p className="tv-activity-item__meta" style={{ color: 'var(--color-text-primary)', marginTop: 4 }}>
                          {item.message}
                        </p>
                        <p className="tv-activity-item__meta">
                          {item.sender_name} • {formatDocumentDate(item.created_at)}
                        </p>
                      </div>
                    </div>

                    {!item.is_read && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        leftIcon={<Check size={14} />}
                        onClick={() => handleMarkRead(item.id)}
                      >
                        Mark as Read
                      </Button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </CardBody>
      </Card>

      <Modal
        isOpen={Boolean(revokedNotice)}
        onClose={() => setRevokedNotice(null)}
        title="Document Access Revoked"
        subtitle="Real-time server-side authorization blocked this document"
        footer={
          <Button variant="primary" onClick={() => setRevokedNotice(null)}>
            Close
          </Button>
        }
      >
        {revokedNotice && (
          <div className="tv-form-stack">
            <div className="tv-alert-banner tv-alert-banner--danger" role="alert">
              <ShieldOff size={18} style={{ flexShrink: 0 }} aria-hidden="true" />
              <span>
                Your access to this document has been revoked or removed. Notifications never bypass current database permissions.
              </span>
            </div>
            <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
              {revokedNotice.message}
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
