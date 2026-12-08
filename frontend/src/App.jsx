import { Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { LayoutProvider } from './context/LayoutContext';
import { AuthRouteLayout } from './components/auth/AuthRouteLayout';
import { ProtectedRoute, PublicOnlyRoute } from './components/auth/RouteGuards';
import { DashboardLayout } from './components/layout';
import {
  AdminDashboardPage,
  AuditLogsPage,
  AuditTrailPage,
  DashboardPage,
  LoginPage,
  MyDocumentsPage,
  NotFoundPage,
  NotificationsPage,
  ProfilePage,
  RegisterPage,
  SettingsPage,
  SharedAccessPage,
  SharedByMePage,
  SharedWithMePage,
  UploadDocumentPage,
} from './pages';

export default function App() {
  return (
    <AuthProvider>
      <LayoutProvider>
        <Routes>
          {/* Public Auth Pages (redirect to Dashboard if already signed in) */}
          <Route element={<PublicOnlyRoute />}>
            <Route element={<AuthRouteLayout />}>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
            </Route>
          </Route>

          {/* Protected Dashboard Shell */}
          <Route element={<ProtectedRoute />}>
            <Route element={<DashboardLayout />}>
              <Route index element={<DashboardPage />} />
              <Route path="/dashboard" element={<Navigate to="/" replace />} />
              <Route path="/documents" element={<MyDocumentsPage />} />
              <Route path="/shared-with-me" element={<SharedWithMePage />} />
              <Route path="/shared-by-me" element={<SharedByMePage />} />
              <Route path="/upload" element={<UploadDocumentPage />} />
              <Route path="/shared-access" element={<SharedAccessPage />} />
              <Route path="/audit-trail" element={<AuditTrailPage />} />
              <Route path="/audit-logs" element={<AuditLogsPage />} />
              <Route path="/admin" element={<AdminDashboardPage />} />
              <Route path="/notifications" element={<NotificationsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/profile" element={<ProfilePage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Route>
        </Routes>
      </LayoutProvider>
    </AuthProvider>
  );
}
