import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  ChevronDown,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  UploadCloud,
  UserCircle,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLayout } from '../../hooks/useLayout';
import { Button } from '../ui';
import { SIDEBAR_NAV_ITEMS } from './navConfig';
import { NotificationBell } from './NotificationBell';
import './TopNavbar.css';

/**
 * Reusable Top Navbar matching the dark obsidian glassmorphism design,
 * displaying active route breadcrumb, Cmd/Ctrl+K search, live session status,
 * quick upload CTA, admin-only audit alert icon, and user profile menu.
 */
export function TopNavbar() {
  const { isMobileMenuOpen, toggleMobileMenu, searchQuery, setSearchQuery } =
    useLayout();
  const { user, profilePhotoUrl, logout } = useAuth();
  const { pathname } = useLocation();
  const navigate = useNavigate();

  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const dropdownRef = useRef(null);
  const searchInputRef = useRef(null);

  useEffect(() => {
    setIsProfileOpen(false);
  }, [pathname]);

  useEffect(() => {
    const handleShortcut = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    document.addEventListener('keydown', handleShortcut);
    return () => document.removeEventListener('keydown', handleShortcut);
  }, []);

  useEffect(() => {
    if (!isProfileOpen) return undefined;

    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsProfileOpen(false);
      }
    };

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setIsProfileOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isProfileOpen]);

  const isAdmin = user?.role === 'admin';
  const activeRoute =
    SIDEBAR_NAV_ITEMS.find((item) =>
      item.path === '/' ? pathname === '/' : pathname.startsWith(item.path)
    ) ??
    (pathname.startsWith('/notifications')
      ? {
          label: 'Notifications',
          section: 'Workspace',
          subtitle: 'Account alerts and document share updates',
        }
      : {
          label: 'TRUSTVAULT',
          section: 'Workspace',
          subtitle: 'Secure Document Sharing System',
        });

  const handleLogout = async () => {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    setIsProfileOpen(false);
    try {
      await logout();
      navigate('/login', { replace: true });
    } finally {
      setIsLoggingOut(false);
    }
  };

  return (
    <header className="tv-navbar">
      <div className="tv-navbar__left">
        <button
          type="button"
          className="tv-navbar__menu-btn"
          onClick={toggleMobileMenu}
          aria-label="Toggle navigation menu"
          aria-expanded={isMobileMenuOpen}
          aria-controls="tv-sidebar"
        >
          <Menu size={20} />
        </button>

        <div className="tv-navbar__title-group">
          <nav className="tv-navbar__breadcrumb" aria-label="Breadcrumb">
            <span>TrustVault</span>
            <span aria-hidden="true">/</span>
            <span>{activeRoute.section || 'Workspace'}</span>
            <span aria-hidden="true">/</span>
            <span className="tv-navbar__breadcrumb-current">{activeRoute.label}</span>
          </nav>
          <p className="tv-navbar__title truncate">{activeRoute.label}</p>
        </div>

        <label className="tv-navbar__search">
          <span className="sr-only">Search documents</span>
          <Search
            size={15}
            className="tv-navbar__search-icon"
            aria-hidden="true"
          />
          <input
            ref={searchInputRef}
            type="search"
            className="tv-navbar__search-input"
            placeholder={
              isAdmin
                ? 'Search files, shares, audits...'
                : 'Search files or shares...'
            }
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          <kbd className="tv-navbar__kbd" aria-hidden="true">
            ⌘ K
          </kbd>
        </label>
      </div>

      <div className="tv-navbar__right">
        <div className="tv-navbar__status-pills" aria-label="Security Session Status">
          <span className="tv-status-pill tv-status-pill--cyan">
            <ShieldCheck size={13} aria-hidden="true" />
            <span>CSRF Protected</span>
          </span>
          <span className="tv-status-pill tv-status-pill--emerald">
            <span className="tv-status-pill__dot" aria-hidden="true" />
            <span>Session Active</span>
          </span>
        </div>

        <Button
          variant="primary"
          size="sm"
          leftIcon={<UploadCloud size={15} />}
          onClick={() => navigate('/upload')}
        >
          <span className="tv-navbar__upload-label">Upload</span>
        </Button>

        <NotificationBell />

        <div className="tv-navbar__profile-wrap" ref={dropdownRef}>
          <button
            type="button"
            className="tv-navbar__profile"
            aria-label={`Account menu for ${user?.name || 'User'}`}
            aria-expanded={isProfileOpen}
            aria-haspopup="menu"
            onClick={() => setIsProfileOpen((prev) => !prev)}
          >
            <span className="tv-navbar__avatar">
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
            <span className="tv-navbar__user-meta">
              <span className="tv-navbar__user-name">{user?.name || 'User'}</span>
              <span className="tv-navbar__user-role">{user?.role || 'user'}</span>
            </span>
            <ChevronDown size={14} className="tv-navbar__chevron" aria-hidden="true" />
          </button>

          {isProfileOpen && (
            <div className="tv-profile-dropdown" role="menu">
              <div className="tv-profile-dropdown__header">
                <p className="tv-navbar__user-name truncate">{user?.name}</p>
                <p className="tv-navbar__user-role truncate">{user?.email}</p>
              </div>
              <Link
                to="/profile"
                className="tv-profile-dropdown__item"
                role="menuitem"
              >
                <UserCircle size={15} />
                <span>Profile</span>
              </Link>
              <Link
                to="/settings"
                className="tv-profile-dropdown__item"
                role="menuitem"
              >
                <Settings size={15} />
                <span>Settings</span>
              </Link>
              {isAdmin && (
                <Link
                  to="/admin"
                  className="tv-profile-dropdown__item"
                  role="menuitem"
                >
                  <BarChart3 size={15} />
                  <span>Admin Dashboard</span>
                </Link>
              )}
              <button
                type="button"
                className="tv-profile-dropdown__item"
                role="menuitem"
                disabled={isLoggingOut}
                onClick={handleLogout}
                style={{ color: '#FF99AA' }}
              >
                <LogOut size={15} />
                <span>{isLoggingOut ? 'Signing out...' : 'Logout'}</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
