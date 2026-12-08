import {
  Download,
  Eye,
  LogIn,
  Share2,
  ShieldAlert,
  ShieldOff,
  Trash2,
  UploadCloud,
} from 'lucide-react';

const EVENT_CONFIG = {
  login: { icon: LogIn, tone: 'cyan' },
  upload: { icon: UploadCloud, tone: 'blue' },
  share: { icon: Share2, tone: 'lavender' },
  revoke: { icon: ShieldOff, tone: 'warning' },
  view: { icon: Eye, tone: 'blue' },
  download: { icon: Download, tone: 'success' },
  delete: { icon: Trash2, tone: 'danger' },
  blocked: { icon: ShieldAlert, tone: 'danger' },
};

/**
 * Renders a distinct glowing Lucide icon badge for each TRUSTVAULT security event type.
 */
export function AuditEventIcon({ eventType = 'view' }) {
  const config = EVENT_CONFIG[eventType] || EVENT_CONFIG.view;
  const Icon = config.icon;

  return (
    <span
      className={`tv-event-icon tv-event-icon--${config.tone}`}
      aria-hidden="true"
    >
      <Icon size={16} strokeWidth={2} />
    </span>
  );
}
