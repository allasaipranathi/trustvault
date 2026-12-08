import { useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Eye,
  EyeOff,
  FileCheck2,
  KeyRound,
  Lock,
  Mail,
  ShieldCheck,
} from 'lucide-react';
import { AuthLayout } from '../components/auth/AuthLayout';
import { AlertBanner, Button } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';

const LOGIN_FEATURES = [
  {
    icon: KeyRound,
    title: 'Server-Enforced Sessions',
    description:
      'HttpOnly session cookies backed by SHA-256 hashed tokens and CSRF validation.',
  },
  {
    icon: FileCheck2,
    title: 'Protected Document Sharing',
    description:
      'Role-based access control, instant revocation, and immutable audit logging.',
  },
];

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function LoginPage() {
  usePageTitle('Welcome Back — Login');
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();

  const emailInputRef = useRef(null);
  const passwordInputRef = useRef(null);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [touched, setTouched] = useState({});
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [successMessage, setSuccessMessage] = useState(
    location.state?.successMessage || ''
  );
  const [isSubmitting, setIsSubmitting] = useState(false);

  const validateField = (field, rawValue) => {
    if (field === 'email') {
      const trimmed = (rawValue || '').trim();
      if (!trimmed) return 'Email address is required.';
      if (!EMAIL_PATTERN.test(trimmed)) return 'Please enter a valid email address.';
      return '';
    }
    if (field === 'password') {
      if (!rawValue) return 'Password is required.';
      return '';
    }
    return '';
  };

  const handleBlur = (field, value) => {
    setTouched((prev) => ({ ...prev, [field]: true }));
    const err = validateField(field, value);
    setErrors((prev) => ({ ...prev, [field]: err }));
  };

  const validateAll = () => {
    const nextErrors = {
      email: validateField('email', email),
      password: validateField('password', password),
    };
    setTouched({ email: true, password: true });
    setErrors(nextErrors);

    if (nextErrors.email) {
      emailInputRef.current?.focus();
      return false;
    }
    if (nextErrors.password) {
      passwordInputRef.current?.focus();
      return false;
    }
    return true;
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setServerError('');
    setSuccessMessage('');
    if (!validateAll() || isSubmitting) return;

    setIsSubmitting(true);
    try {
      const authResult = await login({
        email: email.trim().toLowerCase(),
        password,
      });
      const userRole = authResult?.data?.user?.role;
      const defaultHome = userRole === 'admin' ? '/admin' : '/';
      const requestedPath = location.state?.from?.pathname;
      const isAuthRoute = requestedPath === '/login' || requestedPath === '/register';
      const isAdminOnlyPath =
        requestedPath === '/admin' || requestedPath === '/audit-logs';
      const redirectTo =
        !requestedPath || isAuthRoute || (isAdminOnlyPath && userRole !== 'admin')
          ? defaultHome
          : requestedPath;
      navigate(redirectTo, { replace: true });
    } catch (err) {
      if (err?.errors) {
        setErrors((prev) => ({ ...prev, ...err.errors }));
      }
      setServerError(
        err?.message || 'Unable to sign in. Please check your credentials and try again.'
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AuthLayout
      badgeText="Zero-Trust Document Vault"
      headline="Controlled, auditable document sharing built for enterprise trust."
      description="Sign in with your verified credentials to access encrypted document workflows and audit trails."
      features={LOGIN_FEATURES}
      footerLink={
        <Link to="/register" className="tv-auth-link">
          Need an account? Register →
        </Link>
      }
      cardEyebrow="Authenticated Session Sign In"
      cardTitle="Welcome Back"
      cardSubtitle="Securely access your documents."
      alternatePrompt={
        <>
          Don&apos;t have an account?{' '}
          <Link to="/register" className="tv-auth-link">
            Register
          </Link>
        </>
      }
    >
      <form className="tv-form-stack" onSubmit={handleSubmit} noValidate>
        <AlertBanner message={successMessage} />

        {serverError && (
          <div className="tv-auth-error-banner" role="alert">
            <AlertCircle size={17} style={{ flexShrink: 0 }} aria-hidden="true" />
            <span>{serverError}</span>
          </div>
        )}

        <div className="tv-field">
          <label htmlFor="login-email" className="tv-field__label">
            Email Address
          </label>
          <div className="tv-auth-input-wrap">
            <Mail size={16} className="tv-auth-input-icon" aria-hidden="true" />
            <input
              ref={emailInputRef}
              id="login-email"
              name="email"
              type="email"
              autoComplete="username"
              spellCheck={false}
              autoCorrect="off"
              autoCapitalize="none"
              enterKeyHint="next"
              required
              placeholder="name@organization.com"
              aria-invalid={errors.email ? 'true' : 'false'}
              aria-describedby={errors.email ? 'login-email-error' : undefined}
              className={`tv-input tv-input--with-left-icon ${errors.email ? 'is-invalid' : ''}`}
              value={email}
              onBlur={(e) => handleBlur('email', e.target.value)}
              onChange={(e) => {
                const next = e.target.value;
                setEmail(next);
                if (touched.email && errors.email) {
                  setErrors((prev) => ({ ...prev, email: validateField('email', next) }));
                }
              }}
            />
          </div>
          {errors.email && (
            <span id="login-email-error" className="tv-field__error">
              <AlertCircle size={13} aria-hidden="true" />
              <span>{errors.email}</span>
            </span>
          )}
        </div>

        <div className="tv-field">
          <label htmlFor="login-password" className="tv-field__label">
            Password
          </label>
          <div className="tv-auth-input-wrap">
            <Lock size={16} className="tv-auth-input-icon" aria-hidden="true" />
            <input
              ref={passwordInputRef}
              id="login-password"
              name="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              enterKeyHint="done"
              required
              placeholder="Enter your password"
              aria-invalid={errors.password ? 'true' : 'false'}
              aria-describedby={errors.password ? 'login-password-error' : undefined}
              className={`tv-input tv-input--with-left-icon tv-input--with-right-icon ${errors.password ? 'is-invalid' : ''}`}
              value={password}
              onBlur={(e) => handleBlur('password', e.target.value)}
              onChange={(e) => {
                const next = e.target.value;
                setPassword(next);
                if (touched.password && errors.password) {
                  setErrors((prev) => ({
                    ...prev,
                    password: validateField('password', next),
                  }));
                }
              }}
            />
            <button
              type="button"
              className="tv-auth-eye-btn"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-pressed={showPassword}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {errors.password && (
            <span id="login-password-error" className="tv-field__error">
              <AlertCircle size={13} aria-hidden="true" />
              <span>{errors.password}</span>
            </span>
          )}
        </div>

        <div className="tv-auth-security-note">
          <ShieldCheck size={15} aria-hidden="true" />
          <span>Protected by server-managed HttpOnly session cookies &amp; CSRF tokens.</span>
        </div>

        <Button
          type="submit"
          variant="accent"
          size="lg"
          fullWidth
          loading={isSubmitting}
        >
          {isSubmitting ? 'Signing In...' : 'Login'}
        </Button>
      </form>
    </AuthLayout>
  );
}
