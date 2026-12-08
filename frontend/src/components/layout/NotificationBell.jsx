import { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Bell,
  Check,
  CheckCheck,
  Inbox,
  Share2,
  ShieldAlert,
  ShieldOff,
  UserPlus,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { notificationService } from '../../services';
import { formatDocumentDate } from '../../utils/documentFormatters';
import { Badge, Button, Modal } from '../ui';

const POLL_INTERVAL_MS = 20000;

function getNotificationIcon(item) {
  if (item.is_revoked) return <ShieldOff size={16} />;
  if (item.event_type === 'share_granted') return <Share2 size={16} />;
  if (item.event_type === 'admin_user_registered') return <UserPlus size={16} />;
  return <ShieldAlert size={16} />;
}

function getNotificationTone(item) {
  if (item.is_revoked || item.event_type === 'admin_security_alert') return 'danger';
  if (item.event_type === 'share_granted') return 'cyan';
  return 'lavender';
}

/**
 * Top-navbar notification bell synced with Flask `/api/notifications`.
 * Refreshes on mount, route navigation, window focus, dropdown open, and 20s polling.
 */
export function NotificationBell() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const navigate = useNavigate();

  const [isOpen, setIsOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [markingAll, setMarkingAll] = useState(false);
  const [revokedNotice, setRevokedNotice] = useState(null);

  const containerRef = useRef(null);

  const refreshUnreadCount = useCallback(async () => {
    if (!user?.id) return;
    try {
      const res = await notificationService.getUnreadCount();
      setUnreadCount(Number(res.data?.data?.unread_count ?? 0));
    } catch {
      // Preserve current badge on transient network failure
    }
  }, [user?.id]);

  const loadNotifications = useCallback(async () => {
    if (!user?.id) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await notificationService.getNotifications({ limit: 15 });
      const payload = res.data?.data;
      setNotifications(payload?.notifications || []);
      setUnreadCount(Number(payload?.unread_count ?? 0));
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to load notifications.');
    } finally {
      setLoading(false);
    }
  }, [user?.id]);

  useEffect(() => {
    refreshUnreadCount();
  }, [refreshUnreadCount, pathname]);

  useEffect(() => {
    if (!user?.id) return undefined;

    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        refreshUnreadCount();
        if (isOpen) {
          loadNotifications();
        }
      }
    }, POLL_INTERVAL_MS);

    const handleFocus = () => {
      refreshUnreadCount();
    };
    window.addEventListener('focus', handleFocus);

    return () => {
      window.clearInterval(timer);
      window.removeEventListener('focus', handleFocus);
    };
  }, [user?.id, isOpen, refreshUnreadCount, loadNotifications]);

  useEffect(() => {
    setIsOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!isOpen) return undefined;

    const handleClickOutside = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };
    const handleEsc = (event) => {
      if (event.key === 'Escape') {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleEsc);
    };
  }, [isOpen]);

  const handleToggle = () => {
    const nextOpen = !isOpen;
    setIsOpen(nextOpen);
    if (nextOpen) {
      loadNotifications();
    }
  };

  const handleMarkRead = async (event, notifId) => {
    event.stopPropagation();
    try {
      const res = await notificationService.markAsRead(notifId);
      const updated = res.data?.data?.notification;
      const nextCount = res.data?.data?.unread_count;
      setNotifications((prev) =>
        prev.map((item) => (item.id === notifId ? updated || { ...item, is_read: true } : item))
      );
      if (typeof nextCount === 'number') {
        setUnreadCount(nextCount);
      }
    } catch {
      // Ignore transient error; user can retry
    }
  };

  const handleMarkAllRead = async () => {
    if (markingAll || unreadCount === 0) return;
    setMarkingAll(true);
    try {
      await notificationService.markAllAsRead();
      setNotifications((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to mark notifications as read.');
    } finally {
      setMarkingAll(false);
    }
  };

  const handleNotificationClick = async (item) => {
    if (!item.is_read) {
      try {
        const res = await notificationService.markAsRead(item.id);
        const nextCount = res.data?.data?.unread_count;
        setNotifications((prev) =>
          prev.map((n) => (n.id === item.id ? { ...n, is_read: true } : n))
        );
        if (typeof nextCount === 'number') {
          setUnreadCount(nextCount);
        }
      } catch {
        // Proceed with UX flow cleanly
      }
    }

    setIsOpen(false);

    if (item.is_revoked || item.access_status === 'revoked') {
      setRevokedNotice(item);
      return;
    }

    if (item.target_url) {
      navigate(item.target_url);
    }
  };

  const badgeText = unreadCount > 99 ? '99+' : String(unreadCount);

  return (
    <div className="tv-notif-wrap" ref={containerRef}>
      <button
        type="button"
        className={`tv-navbar__icon-btn ${unreadCount > 0 ? 'has-unread' : ''}`}
        aria-label={
          unreadCount > 0
            ? `Notifications (${unreadCount} unread)`
            : 'Notifications (no unread)'
        }
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        title="Notifications"
        onClick={handleToggle}
      >
        <Bell size={18} className="tv-bell-icon" aria-hidden="true" />
        {unreadCount > 0 && (
          <span className="tv-notif-badge tabular-nums" aria-hidden="true">
            {badgeText}
          </span>
        )}
      </button>

      {isOpen && (
        <div
          className="tv-notif-dropdown"
          role="dialog"
          aria-label="Notifications Panel"
        >
          <div className="tv-notif-dropdown__head">
            <div className="tv-notif-dropdown__title-wrap">
              <span className="tv-notif-dropdown__title">Notifications</span>
              {unreadCount > 0 && (
                <Badge variant="cyan">{unreadCount} unread</Badge>
              )}
            </div>

            {unreadCount > 0 && (
              <button
                type="button"
                className="tv-notif-mark-all"
                onClick={handleMarkAllRead}
                disabled={markingAll}
              >
                <CheckCheck size={14} />
                <span>{markingAll ? 'Updating...' : 'Mark All Read'}</span>
              </button>
            )}
          </div>

          <div className="tv-notif-list">
            {errorMsg && (
              <p className="tv-notif-empty" role="alert">
                {errorMsg}
              </p>
            )}

            {loading && notifications.length === 0 ? (
              <p className="tv-notif-empty">Loading notifications...</p>
            ) : notifications.length === 0 ? (
              <div className="tv-notif-empty">
                <Inbox size={24} style={{ marginInline: 'auto', marginBottom: 8, opacity: 0.7 }} />
                <p>No notifications yet.</p>
                <p style={{ fontSize: '0.72rem', marginTop: 4 }}>
                  Document share alerts and account updates will appear here.
                </p>
              </div>
            ) : (
              notifications.map((item) => {
                const tone = getNotificationTone(item);
                return (
                  <div
                    key={item.id}
                    role="button"
                    tabIndex={0}
                    className={`tv-notif-item ${!item.is_read ? 'is-unread' : ''}`}
                    onClick={() => handleNotificationClick(item)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        handleNotificationClick(item);
                      }
                    }}
                  >
                    <span
                      className={`tv-notif-item__icon tv-notif-item__icon--${tone}`}
                      aria-hidden="true"
                    >
                      {getNotificationIcon(item)}
                    </span>

                    <div className="tv-notif-item__body">
                      <div className="tv-notif-item__top">
                        <span className="tv-notif-item__title">{item.title}</span>
                        {item.is_revoked ? (
                          <Badge variant="danger">Revoked</Badge>
                        ) : item.permission ? (
                          <Badge variant={item.permission === 'download' ? 'lavender' : 'cyan'}>
                            {item.permission.toUpperCase()}
                          </Badge>
                        ) : null}
                      </div>

                      <p className="tv-notif-item__msg">{item.message}</p>

                      <div className="tv-notif-item__meta">
                        <span>{item.sender_name}</span>
                        <span>•</span>
                        <span>{formatDocumentDate(item.created_at)}</span>
                        {!item.is_read && <span className="tv-notif-unread-dot" title="Unread" />}
                      </div>
                    </div>

                    {!item.is_read && (
                      <button
                        type="button"
                        className="tv-notif-item__read-btn"
                        aria-label={`Mark "${item.title}" as read`}
                        title="Mark as read"
                        onClick={(e) => handleMarkRead(e, item.id)}
                      >
                        <Check size={14} />
                      </button>
                    )}
                  </div>
                );
              })
            )}
          </div>

          <div className="tv-notif-dropdown__footer">
            <Button
              variant="ghost"
              size="sm"
              style={{ inlineSize: '100%', justifyContent: 'center' }}
              onClick={() => {
                setIsOpen(false);
                navigate('/notifications');
              }}
            >
              View All Notifications
            </Button>
          </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(revokedNotice)}
        onClose={() => setRevokedNotice(null)}
        title="Document Access Revoked"
        subtitle="Real-time server-side authorization blocked this document"
        footer={
          <Button variant="primary" onClick={() => setRevokedNotice(null)}>
            Understood
          </Button>
        }
      >
        {revokedNotice && (
          <div className="tv-form-stack">
            <div className="tv-alert-banner tv-alert-banner--danger" role="alert">
              <ShieldOff size={18} style={{ flexShrink: 0 }} aria-hidden="true" />
              <span>
                Your access to this document has been revoked or removed. Notifications never override database sharing permissions.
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
