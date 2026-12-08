import { useEffect, useId, useRef } from 'react';
import { X } from 'lucide-react';
import './Modal.css';

/**
 * Accessible top-layer modal built on native <dialog>.
 * Supports Escape dismissal, backdrop click dismissal, and focus restoration.
 */
export function Modal({
  isOpen,
  onClose,
  title,
  subtitle = '',
  size = 'md',
  footer = null,
  children,
}) {
  const dialogRef = useRef(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  const handleCancel = (event) => {
    event.preventDefault();
    onClose?.();
  };

  const handleBackdropClick = (event) => {
    if (event.target === dialogRef.current) {
      onClose?.();
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className={`tv-modal tv-modal--${size}`}
      aria-labelledby={titleId}
      onCancel={handleCancel}
      onClick={handleBackdropClick}
    >
      {isOpen && (
        <div className="tv-modal__container">
          <div className="tv-modal__header">
            <div>
              <h2 id={titleId} className="tv-modal__title">
                {title}
              </h2>
              {subtitle && <p className="tv-modal__subtitle">{subtitle}</p>}
            </div>
            <button
              type="button"
              className="tv-modal__close"
              onClick={onClose}
              aria-label="Close modal"
            >
              <X size={18} />
            </button>
          </div>

          <div className="tv-modal__body">{children}</div>

          {footer && <div className="tv-modal__footer">{footer}</div>}
        </div>
      )}
    </dialog>
  );
}
