import { useContext } from 'react';
import { LayoutContext } from '../context/LayoutContext';

/**
 * Accesses responsive dashboard layout state and sidebar controls.
 */
export function useLayout() {
  const context = useContext(LayoutContext);
  if (!context) {
    throw new Error('useLayout must be used within a LayoutProvider');
  }
  return context;
}
