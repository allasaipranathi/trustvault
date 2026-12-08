import './Badge.css';

/**
 * Semantic status and classification pill badge.
 */
export function Badge({
  children,
  variant = 'neutral',
  dot = false,
  icon = null,
  className = '',
  ...props
}) {
  const classes = ['tv-badge', `tv-badge--${variant}`, className]
    .filter(Boolean)
    .join(' ');

  return (
    <span className={classes} {...props}>
      {dot && <span className="tv-badge__dot" aria-hidden="true" />}
      {icon && (
        <span className="tv-badge__icon" aria-hidden="true">
          {icon}
        </span>
      )}
      <span>{children}</span>
    </span>
  );
}
