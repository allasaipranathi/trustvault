import { useEffect, useRef } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, LogOut, X } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLayout } from '../../hooks/useLayout';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { SIDEBAR_NAV_ITEMS } from './navConfig';
import { TrustVaultLogo } from './TrustVaultLogo';
import './Sidebar.css';

const NAV_SECTIONS = [
  'Vault',
  'Administration',
  'Security & Governance',
  'Account',
];

/**
 * Reusable obsidian-purple glassmorphism sidebar navigation for TRUSTVAULT.
 * Displays separate Admin Dashboard & Audit Logs items strictly to admin users,
 * preserves all Vault & Account routes, and renders an explicit Logout action.
 */
export function Sidebar() {
  const { user, profilePhotoUrl, logout } = useAuth();
  const navigate = useNavigate();
  const {
    isSidebarCollapsed,
    isMobileMenuOpen,
    toggleSidebarCollapse,
    closeMobileMenu,
  } = useLayout();
  const isMobileViewport = useMediaQuery('(max-width: 1023px)');
  const closeButtonRef = useRef(null);

  useEffect(() => {
    if (!isMobileMenuOpen || !isMobileViewport) return undefined;

    closeButtonRef.current?.focus();

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        closeMobileMenu();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isMobileMenuOpen, isMobileViewport, closeMobileMenu]);

  const collapsed = !isMobileViewport && isSidebarCollapsed;
  const isAdmin = String(user?.role || '').trim().toLowerCase() === 'admin';

  const handleLogout = async () => {
    closeMobileMenu();
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <>
      <div
        className={`tv-sidebar-backdrop ${isMobileMenuOpen ? 'is-open' : ''}`}
        onClick={closeMobileMenu}
        aria-hidden="true"
      />

      <aside
        id="tv-sidebar"
        className={[
          'tv-sidebar',
          collapsed ? 'is-collapsed' : '',
          isMobileMenuOpen ? 'is-mobile-open' : '',
        ]
          .filter(Boolean)
          .join(' ')}
        aria-label="Primary Sidebar Navigation"
      >
        {/* Brand Header */}
        <div className="tv-sidebar__header">
          <NavLink
            to="/"
            className="tv-sidebar__brand"
            aria-label="TRUSTVAULT Dashboard"
            onClick={closeMobileMenu}
          >
            <span className="tv-sidebar__logo-mark" aria-hidden="true">
              <TrustVaultLogo size={22} />
            </span>
            {!collapsed && (
              <span className="tv-sidebar__brand-text">
                <span className="tv-sidebar__brand-name">TrustVault</span>
                <span className="tv-sidebar__brand-tag">Encrypted Vault</span>
              </span>
            )}
          </NavLink>

          <button
            type="button"
            className="tv-sidebar__collapse-btn"
            onClick={toggleSidebarCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
          </button>

          <button
            ref={closeButtonRef}
            type="button"
            className="tv-sidebar__close-btn"
            onClick={closeMobileMenu}
            aria-label="Close navigation menu"
          >
            <X size={18} />
          </button>
        </div>

        {/* Navigation Sections */}
        <nav className="tv-sidebar__nav" aria-label="TRUSTVAULT Sections">
          {NAV_SECTIONS.map((section) => {
            const items = SIDEBAR_NAV_ITEMS.filter(
              (item) => item.section === section && (!item.adminOnly || isAdmin)
            );
            if (items.length === 0) return null;
            return (
              <div key={section}>
                <p className="tv-sidebar__section-label">
                  {collapsed ? section.slice(0, 3) : section}
                </p>
                <ul className="tv-sidebar__list">
                  {items.map((item) => {
                    const Icon = item.icon;
                    return (
                      <li key={item.id}>
                        <NavLink
                          to={item.path}
                          end={item.path === '/'}
                          className="tv-sidebar__link"
                          title={collapsed ? item.label : undefined}
                          onClick={closeMobileMenu}
                        >
                          <span className="tv-sidebar__link-icon" aria-hidden="true">
                            <Icon size={17} strokeWidth={2} />
                          </span>
                          {!collapsed && (
                            <span className="tv-sidebar__link-label">
                              {item.label}
                            </span>
                          )}
                        </NavLink>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </nav>

        {/* Bottom Profile & Explicit Logout Footer */}
        <div className="tv-sidebar__footer">
          <div className="tv-sidebar__profile-card">
            <NavLink
              to="/profile"
              className="tv-sidebar__profile-link"
              title={collapsed ? `${user?.name || 'Profile'} (${user?.role || 'user'})` : 'Open Profile'}
              onClick={closeMobileMenu}
            >
              <span className="tv-sidebar__profile-avatar">
                {profilePhotoUrl ? (
                  <img
                    src={profilePhotoUrl}
                    alt={`${user?.name || 'User'} avatar`}
                    className="tv-avatar-img"
                  />
                ) : (
                  <span aria-hidden="true">{user?.initials || 'TV'}</span>
                )}
              </span>
              {!collapsed && (
                <span className="tv-sidebar__profile-meta">
                  <span className="tv-sidebar__profile-name truncate">
                    {user?.name || 'User'}
                  </span>
                  <span className="tv-sidebar__profile-role truncate">
                    {user?.role || 'user'}
                  </span>
                </span>
              )}
            </NavLink>
          </div>

          <button
            type="button"
            className="tv-sidebar__logout-btn"
            title="Logout"
            aria-label="Logout"
            onClick={handleLogout}
          >
            <LogOut size={16} aria-hidden="true" />
            {!collapsed && <span>Logout</span>}
          </button>
        </div>
      </aside>
    </>
  );
}
