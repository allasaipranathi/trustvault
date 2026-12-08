import { AlertCircle, AlertTriangle, CheckCircle2, Info } from 'lucide-react';

/**
 * Reusable status feedback banner for confirmations, notices, and validation errors.
 */
export function AlertBanner({
  message,
  tone = 'success',
  className = '',
  style = undefined,
}) {
  if (!message) return null;

  const Icon =
    tone === 'danger' || tone === 'error'
      ? AlertCircle
      : tone === 'warning'
        ? AlertTriangle
        : tone === 'info'
          ? Info
          : CheckCircle2;

  const normalizedTone = tone === 'error' ? 'danger' : tone;

  return (
    <div
      className={`tv-alert-banner tv-alert-banner--${normalizedTone} ${className}`.trim()}
      role={normalizedTone === 'danger' ? 'alert' : 'status'}
      style={style}
    >
      <Icon size={18} style={{ flexShrink: 0 }} aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}
