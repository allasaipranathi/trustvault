import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { TrustVaultLogo } from '../layout/TrustVaultLogo';
import { useAuth } from '../../context/AuthContext';

function SessionCheckScreen() {
  return (
    <div
      style={{
        minBlockSize: '100dvh',
        display: 'grid',
        placeItems: 'center',
        backgroundColor: 'var(--color-bg-app)',
        padding: '1.5rem',
      }}
      role="status"
      aria-live="polite"
    >
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: '1rem',
          padding: '2rem 2.5rem',
          borderRadius: 'var(--radius-md)',
          backgroundColor: 'var(--color-bg-surface)',
          border: '1px solid var(--color-border)',
          boxShadow: 'var(--shadow-md)',
          textAlign: 'center',
        }}
      >
        <div
          style={{
            display: 'grid',
            placeItems: 'center',
            inlineSize: '48px',
            blockSize: '48px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--gradient-blue-purple)',
            boxShadow: 'var(--shadow-primary)',
          }}
        >
          <TrustVaultLogo size={24} />
        </div>
        <div>
          <p
            style={{
              fontWeight: 600,
              color: 'var(--color-text-primary)',
              marginBottom: '0.25rem',
            }}
          >
            Verifying TRUSTVAULT session
          </p>
          <p style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            Checking server authentication status...
          </p>
        </div>
      </div>
    </div>
  );
}

/**
 * Protects private routes; waits for backend session verification before redirecting.
 */
export function ProtectedRoute() {
  const { isAuthenticated, isCheckingAuth } = useAuth();
  const location = useLocation();

  if (isCheckingAuth) {
    return <SessionCheckScreen />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return <Outlet />;
}

/**
 * Prevents authenticated users from staying on Login/Register pages.
 */
export function PublicOnlyRoute() {
  const { user, isAuthenticated, isCheckingAuth } = useAuth();

  if (isCheckingAuth) {
    return <SessionCheckScreen />;
  }

  if (isAuthenticated) {
    return <Navigate to={user?.role === 'admin' ? '/admin' : '/'} replace />;
  }

  return <Outlet />;
}
