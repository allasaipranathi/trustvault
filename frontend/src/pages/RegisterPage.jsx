import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  ShieldCheck,
  User,
} from 'lucide-react';
import { AuthLayout } from '../components/auth/AuthLayout';
import { AlertBanner, Button } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';

const REGISTER_FEATURES = [
  {
    icon: CheckCircle2,
    title: 'Salted Password Hashing',
    description:
      'Credentials are salted and hashed server-side before MySQL persistence.',
  },
  {
    icon: ShieldCheck,
    title: 'Least-Privilege Onboarding',
    description:
      'Public registration always provisions a standard user account enforced by backend RBAC.',
  },
];

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function getPasswordStrength(password) {
  if (!password) return { score: 0, label: 'Advisory strength meter' };
  let score = 0;
  if (password.length >= 8) score += 1;
  if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score += 1;
  if (/\d/.test(password)) score += 1;
  if (/[^A-Za-z0-9]/.test(password)) score += 1;

  if (score <= 1) return { score, label: 'Minimum met — consider mixed case & numbers' };
  if (score <= 3) return { score, label: 'Moderate — add symbols for extra strength' };
  return { score, label: 'Strong password format' };
}

export function RegisterPage() {
  usePageTitle('Create Your Secure Account — Register');
  const navigate = useNavigate();
  const { register } = useAuth();
  const redirectTimerRef = useRef(null);

  const fullNameRef = useRef(null);
  const emailRef = useRef(null);
  const passwordRef = useRef(null);
  const confirmPasswordRef = useRef(null);

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [touched, setTouched] = useState({});
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const strength = getPasswordStrength(password);
  const meetsLengthRule = password.length >= 8 && password.length <= 128;
  const matchesConfirmRule = Boolean(password) && confirmPassword === password;

  useEffect(() => {
    return () => {
      if (redirectTimerRef.current) clearTimeout(redirectTimerRef.current);
    };
  }, []);

  const validateField = (field, values) => {
    const nameVal = (values.fullName ?? fullName).trim();
    const emailVal = (values.email ?? email).trim();
    const passVal = values.password ?? password;
    const confirmVal = values.confirmPassword ?? confirmPassword;

    if (field === 'fullName') {
      if (!nameVal) return 'Full name is required.';
      if (nameVal.length < 2 || nameVal.length > 100) {
        return 'Full name must be between 2 and 100 characters.';
      }
      return '';
    }
    if (field === 'email') {
      if (!emailVal) return 'Email address is required.';
      if (emailVal.length > 150 || !EMAIL_PATTERN.test(emailVal)) {
        return 'Please enter a valid email address (max 150 characters).';
      }
      return '';
    }
    if (field === 'password') {
      if (!passVal) return 'Password is required.';
      if (passVal.length < 8) return 'Password must be at least 8 characters.';
      if (passVal.length > 128) return 'Password must be 128 characters or fewer.';
      return '';
    }
    if (field === 'confirmPassword') {
      if (!confirmVal) return 'Please confirm your password.';
      if (confirmVal !== passVal) return 'Passwords do not match.';
      return '';
    }
    return '';
  };

  const handleBlur = (field) => {
    setTouched((prev) => ({ ...prev, [field]: true }));
    const err = validateField(field, {});
    setErrors((prev) => ({ ...prev, [field]: err }));
  };

  const validateAll = () => {
    const nextErrors = {
      fullName: validateField('fullName', {}),
      email: validateField('email', {}),
      password: validateField('password', {}),
      confirmPassword: validateField('confirmPassword', {}),
    };
    setTouched({
      fullName: true,
      email: true,
      password: true,
      confirmPassword: true,
    });
    setErrors(nextErrors);

    if (nextErrors.fullName) {
      fullNameRef.current?.focus();
      return false;
    }
    if (nextErrors.email) {
      emailRef.current?.focus();
      return false;
    }
    if (nextErrors.password) {
      passwordRef.current?.focus();
      return false;
    }
    if (nextErrors.confirmPassword) {
      confirmPasswordRef.current?.focus();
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
      const result = await register({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
        confirm_password: confirmPassword,
      });

      const msg =
        result?.message || 'Account created successfully. Redirecting to Login...';
      setSuccessMessage(msg);

      redirectTimerRef.current = setTimeout(() => {
        navigate('/login', {
          replace: true,
          state: {
            successMessage: 'Registration complete. Please sign in with your new account.',
          },
        });
      }, 1000);
    } catch (err) {
      const apiErrors = err?.errors || {};
      const mapped = {};
      if (apiErrors.full_name) mapped.fullName = apiErrors.full_name;
      if (apiErrors.email) mapped.email = apiErrors.email;
      if (apiErrors.password) mapped.password = apiErrors.password;
      if (apiErrors.confirm_password) mapped.confirmPassword = apiErrors.confirm_password;
      if (Object.keys(mapped).length > 0) {
        setErrors((prev) => ({ ...prev, ...mapped }));
      }
      setServerError(
        err?.message || 'Unable to register account. Please review your details and try again.'
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AuthLayout
      badgeText="Account Onboarding"
      headline="Create your TRUSTVAULT user account."
      description="Register with your full name and email address to upload, share, and audit documents securely."
      features={REGISTER_FEATURES}
      footerLink={
        <Link to="/login" className="tv-auth-link">
          Already have an account? Login →
        </Link>
      }
      cardEyebrow="Standard User Registration"
      cardTitle="Create Your Secure Account"
      cardSubtitle="All new public accounts start with least-privilege user access."
      alternatePrompt={
        <>
          Already have an account?{' '}
          <Link to="/login" className="tv-auth-link">
            Login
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
          <label htmlFor="register-full-name" className="tv-field__label">
            Full Name
          </label>
          <div className="tv-auth-input-wrap">
            <User size={16} className="tv-auth-input-icon" aria-hidden="true" />
            <input
              ref={fullNameRef}
              id="register-full-name"
              name="full_name"
              type="text"
              autoComplete="name"
              minLength={2}
              maxLength={100}
              enterKeyHint="next"
              required
              placeholder="Alex Mercer"
              aria-invalid={errors.fullName ? 'true' : 'false'}
              aria-describedby={errors.fullName ? 'register-name-error' : undefined}
              className={`tv-input tv-input--with-left-icon ${errors.fullName ? 'is-invalid' : ''}`}
              value={fullName}
              onBlur={() => handleBlur('fullName')}
              onChange={(e) => {
                const next = e.target.value;
                setFullName(next);
                if (touched.fullName && errors.fullName) {
                  setErrors((prev) => ({
                    ...prev,
                    fullName: validateField('fullName', { fullName: next }),
                  }));
                }
              }}
            />
          </div>
          {errors.fullName && (
            <span id="register-name-error" className="tv-field__error">
              <AlertCircle size={13} aria-hidden="true" />
              <span>{errors.fullName}</span>
            </span>
          )}
        </div>

        <div className="tv-field">
          <label htmlFor="register-email" className="tv-field__label">
            Email Address
          </label>
          <div className="tv-auth-input-wrap">
            <Mail size={16} className="tv-auth-input-icon" aria-hidden="true" />
            <input
              ref={emailRef}
              id="register-email"
              name="email"
              type="email"
              autoComplete="email"
              maxLength={150}
              spellCheck={false}
              autoCorrect="off"
              autoCapitalize="none"
              enterKeyHint="next"
              required
              placeholder="name@organization.com"
              aria-invalid={errors.email ? 'true' : 'false'}
              aria-describedby={errors.email ? 'register-email-error' : undefined}
              className={`tv-input tv-input--with-left-icon ${errors.email ? 'is-invalid' : ''}`}
              value={email}
              onBlur={() => handleBlur('email')}
              onChange={(e) => {
                const next = e.target.value;
                setEmail(next);
                if (touched.email && errors.email) {
                  setErrors((prev) => ({
                    ...prev,
                    email: validateField('email', { email: next }),
                  }));
                }
              }}
            />
          </div>
          {errors.email && (
            <span id="register-email-error" className="tv-field__error">
              <AlertCircle size={13} aria-hidden="true" />
              <span>{errors.email}</span>
            </span>
          )}
        </div>

        <div className="tv-field">
          <label htmlFor="register-password" className="tv-field__label">
            Password
          </label>
          <ul id="register-password-rules" className="tv-auth-req-list">
            <li className={`tv-auth-req-item ${meetsLengthRule ? 'is-met' : ''}`}>
              <CheckCircle2 size={13} aria-hidden="true" />
              <span>Required: 8 to 128 characters</span>
            </li>
            <li className={`tv-auth-req-item ${matchesConfirmRule ? 'is-met' : ''}`}>
              <CheckCircle2 size={13} aria-hidden="true" />
              <span>Required: Must match confirmation password</span>
            </li>
          </ul>

          <div className="tv-auth-input-wrap">
            <Lock size={16} className="tv-auth-input-icon" aria-hidden="true" />
            <input
              ref={passwordRef}
              id="register-password"
              name="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              enterKeyHint="next"
              required
              placeholder="Minimum 8 characters"
              aria-invalid={errors.password ? 'true' : 'false'}
              aria-describedby={
                errors.password
                  ? 'register-password-rules register-password-error'
                  : 'register-password-rules'
              }
              className={`tv-input tv-input--with-left-icon tv-input--with-right-icon ${errors.password ? 'is-invalid' : ''}`}
              value={password}
              onBlur={() => handleBlur('password')}
              onChange={(e) => {
                const next = e.target.value;
                setPassword(next);
                if (touched.password && errors.password) {
                  setErrors((prev) => ({
                    ...prev,
                    password: validateField('password', { password: next }),
                  }));
                }
                if (touched.confirmPassword && errors.confirmPassword) {
                  setErrors((prev) => ({
                    ...prev,
                    confirmPassword: validateField('confirmPassword', { password: next }),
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

          <div className="tv-strength-bars" aria-hidden="true">
            {[1, 2, 3, 4].map((step) => {
              const active = strength.score >= step;
              const tone =
                strength.score <= 1
                  ? 'is-weak'
                  : strength.score <= 3
                    ? 'is-medium'
                    : 'is-strong';
              return (
                <span
                  key={step}
                  className={`tv-strength-bar ${active ? tone : ''}`}
                />
              );
            })}
          </div>
          <span className="tv-field__hint">{strength.label}</span>
          {errors.password && (
            <span id="register-password-error" className="tv-field__error">
              <AlertCircle size={13} aria-hidden="true" />
              <span>{errors.password}</span>
            </span>
          )}
        </div>

        <div className="tv-field">
          <label htmlFor="register-confirm-password" className="tv-field__label">
            Confirm Password
          </label>
          <div className="tv-auth-input-wrap">
            <Lock size={16} className="tv-auth-input-icon" aria-hidden="true" />
            <input
              ref={confirmPasswordRef}
              id="register-confirm-password"
              name="confirm_password"
              type={showConfirm ? 'text' : 'password'}
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              enterKeyHint="done"
              required
              placeholder="Re-enter your password"
              aria-invalid={errors.confirmPassword ? 'true' : 'false'}
              aria-describedby={
                errors.confirmPassword ? 'register-confirm-error' : undefined
              }
              className={`tv-input tv-input--with-left-icon tv-input--with-right-icon ${errors.confirmPassword ? 'is-invalid' : ''}`}
              value={confirmPassword}
              onBlur={() => handleBlur('confirmPassword')}
              onChange={(e) => {
                const next = e.target.value;
                setConfirmPassword(next);
                if (touched.confirmPassword && errors.confirmPassword) {
                  setErrors((prev) => ({
                    ...prev,
                    confirmPassword: validateField('confirmPassword', {
                      confirmPassword: next,
                    }),
                  }));
                }
              }}
            />
            <button
              type="button"
              className="tv-auth-eye-btn"
              onClick={() => setShowConfirm((prev) => !prev)}
              aria-pressed={showConfirm}
              aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
            >
              {showConfirm ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {errors.confirmPassword && (
            <span id="register-confirm-error" className="tv-field__error">
              <AlertCircle size={13} aria-hidden="true" />
              <span>{errors.confirmPassword}</span>
            </span>
          )}
        </div>

        <Button
          type="submit"
          variant="accent"
          size="lg"
          fullWidth
          loading={isSubmitting}
        >
          {isSubmitting ? 'Creating Account...' : 'Register'}
        </Button>
      </form>
    </AuthLayout>
  );
}
