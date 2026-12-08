import { Outlet } from 'react-router-dom';
import { CybersecurityAuthBackground } from './CybersecurityAuthBackground';

/**
 * Persistent full-screen animated background route wrapper for Login and Register.
 * Keeps the 3D lock rotation, aurora, cyber grid, and particles uninterrupted across page switches.
 */
export function AuthRouteLayout() {
  return (
    <div className="tv-auth-viewport">
      <CybersecurityAuthBackground />
      <Outlet />
    </div>
  );
}
