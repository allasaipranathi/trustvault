import { createContext, useCallback, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useAuth } from './AuthContext';

export const LayoutContext = createContext(null);

/**
 * Provides responsive sidebar collapse state, mobile drawer controls,
 * and global navbar search state across the dashboard shell.
 */
export function LayoutProvider({ children }) {
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const { pathname } = useLocation();
  const { user } = useAuth();

  // Clear stale search filter whenever authenticated account changes or logs out
  useEffect(() => {
    setSearchQuery('');
  }, [user?.id]);

  // Close mobile drawer automatically on route navigation
  useEffect(() => {
    setIsMobileMenuOpen(false);
  }, [pathname]);

  const toggleSidebarCollapse = useCallback(() => {
    setIsSidebarCollapsed((prev) => !prev);
  }, []);

  const openMobileMenu = useCallback(() => {
    setIsMobileMenuOpen(true);
  }, []);

  const closeMobileMenu = useCallback(() => {
    setIsMobileMenuOpen(false);
  }, []);

  const toggleMobileMenu = useCallback(() => {
    setIsMobileMenuOpen((prev) => !prev);
  }, []);

  const value = {
    isSidebarCollapsed,
    isMobileMenuOpen,
    searchQuery,
    setSearchQuery,
    toggleSidebarCollapse,
    openMobileMenu,
    closeMobileMenu,
    toggleMobileMenu,
  };

  return <LayoutContext.Provider value={value}>{children}</LayoutContext.Provider>;
}
