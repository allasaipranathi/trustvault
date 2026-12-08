import './Button.css';

/**
 * Reusable SaaS action button supporting semantic variants, sizes, and icons.
 */
export function Button({
  children,
  variant = 'primary',
  size = 'md',
  type = 'button',
  fullWidth = false,
  loading = false,
  disabled = false,
  leftIcon = null,
  rightIcon = null,
  className = '',
  ...props
}) {
  const classes = [
    'tv-btn',
    `tv-btn--${variant}`,
    `tv-btn--${size}`,
    fullWidth ? 'tv-btn--full' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <button
      type={type}
      className={classes}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? (
        <span className="tv-btn__spinner" aria-hidden="true" />
      ) : (
        leftIcon && (
          <span className="tv-btn__icon" aria-hidden="true">
            {leftIcon}
          </span>
        )
      )}
      {children && <span>{children}</span>}
      {!loading && rightIcon && (
        <span className="tv-btn__icon" aria-hidden="true">
          {rightIcon}
        </span>
      )}
    </button>
  );
}
