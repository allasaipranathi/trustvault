import './PageHeader.css';

/**
 * Consistent page-level heading, badge slot, description, and action toolbar.
 */
export function PageHeader({ title, subtitle, badge = null, actions = null }) {
  return (
    <div className="tv-page-header">
      <div className="tv-page-header__heading">
        <div className="tv-page-header__title-row">
          <h1 className="tv-page-header__title">{title}</h1>
          {badge}
        </div>
        {subtitle && <p className="tv-page-header__subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="tv-page-header__actions">{actions}</div>}
    </div>
  );
}
