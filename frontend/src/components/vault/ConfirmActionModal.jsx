import { AlertTriangle } from 'lucide-react';
import { Button, Modal } from '../ui';

/**
 * Reusable confirmation modal for destructive or revoking actions.
 */
export function ConfirmActionModal({
  isOpen,
  onClose,
  onConfirm,
  title,
  subtitle = '',
  message,
  confirmLabel = 'Confirm',
  confirmVariant = 'danger',
  loading = false,
  closeOnConfirm = true,
}) {
  return (
    <Modal
      isOpen={isOpen}
      onClose={loading ? undefined : onClose}
      title={title}
      subtitle={subtitle}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={loading}>
            Cancel
          </Button>
          <Button
            variant={confirmVariant}
            loading={loading}
            disabled={loading}
            onClick={() => {
              onConfirm?.();
              if (closeOnConfirm) {
                onClose?.();
              }
            }}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.875rem' }}>
        <span
          aria-hidden="true"
          style={{
            display: 'grid',
            placeItems: 'center',
            inlineSize: '38px',
            blockSize: '38px',
            borderRadius: 'var(--radius-sm)',
            backgroundColor: 'var(--color-danger-soft)',
            color: 'var(--color-danger)',
            flexShrink: 0,
          }}
        >
          <AlertTriangle size={18} />
        </span>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-primary)' }}>
          {message}
        </p>
      </div>
    </Modal>
  );
}
