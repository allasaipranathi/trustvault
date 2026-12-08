/**
 * Reusable accessible toggle switch row for security and policy forms.
 */
export function ToggleSwitch({ title, description, checked, onChange, ariaLabel }) {
  return (
    <div className="tv-toggle-row">
      <div>
        <p className="tv-toggle-row__title">{title}</p>
        {description && <p className="tv-toggle-row__desc">{description}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={ariaLabel || title}
        className={`tv-switch ${checked ? 'is-on' : ''}`}
        onClick={() => onChange(!checked)}
      >
        <span className="tv-switch__thumb" />
      </button>
    </div>
  );
}
