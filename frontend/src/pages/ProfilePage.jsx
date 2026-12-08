import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Camera,
  LogOut,
  RotateCcw,
  Save,
  Settings,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
} from '../components/ui';
import { PageHeader } from '../components/layout';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';
import { formatDocumentDate } from '../utils/documentFormatters';
import './Pages.css';

const GENDER_OPTIONS = [
  { value: '', label: 'Select gender (optional)' },
  { value: 'female', label: 'Female' },
  { value: 'male', label: 'Male' },
  { value: 'non-binary', label: 'Non-binary' },
  { value: 'prefer_not_to_say', label: 'Prefer not to say' },
];

const PHONE_PATTERN = /^[+0-9()\-\s]{7,20}$/;
const MAX_PHOTO_BYTES = 2 * 1024 * 1024;
const ALLOWED_PHOTO_TYPES = new Set(['image/png', 'image/jpeg']);

function getInitialFormState(user) {
  return {
    fullName: user?.name || user?.full_name || '',
    phoneNumber: user?.phone_number || '',
    dateOfBirth: user?.date_of_birth || '',
    gender: user?.gender || '',
  };
}

export function ProfilePage() {
  usePageTitle('Profile');
  const navigate = useNavigate();
  const {
    user,
    profilePhotoUrl,
    updateProfile,
    uploadProfilePhoto,
    deleteProfilePhoto,
    logout,
  } = useAuth();
  const photoInputRef = useRef(null);

  const [formState, setFormState] = useState(() => getInitialFormState(user));
  const [fieldErrors, setFieldErrors] = useState({});
  const [savedNotice, setSavedNotice] = useState('');
  const [errorNotice, setErrorNotice] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [isPhotoBusy, setIsPhotoBusy] = useState(false);

  useEffect(() => {
    setFormState(getInitialFormState(user));
  }, [user]);

  const todayIso = new Date().toISOString().slice(0, 10);

  const hasChanges =
    formState.fullName.trim() !== (user?.name || user?.full_name || '').trim() ||
    formState.phoneNumber.trim() !== (user?.phone_number || '').trim() ||
    formState.dateOfBirth !== (user?.date_of_birth || '') ||
    formState.gender !== (user?.gender || '');

  const validateForm = () => {
    const nextErrors = {};
    const trimmedName = formState.fullName.trim();
    if (!trimmedName || trimmedName.length < 2 || trimmedName.length > 100) {
      nextErrors.fullName = 'Full name must be between 2 and 100 characters.';
    }

    const trimmedPhone = formState.phoneNumber.trim();
    if (trimmedPhone) {
      const digits = trimmedPhone.replace(/\D/g, '');
      if (!PHONE_PATTERN.test(trimmedPhone) || digits.length < 7 || digits.length > 15) {
        nextErrors.phoneNumber = 'Enter a valid phone number (7 to 15 digits).';
      }
    }

    if (formState.dateOfBirth) {
      if (formState.dateOfBirth > todayIso) {
        nextErrors.dateOfBirth = 'Date of birth cannot be in the future.';
      } else if (formState.dateOfBirth < '1900-01-01') {
        nextErrors.dateOfBirth = 'Please enter a valid date of birth after 1900.';
      }
    }

    setFieldErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  };

  const handleFieldChange = (field, value) => {
    setFormState((prev) => ({ ...prev, [field]: value }));
    setFieldErrors((prev) => ({ ...prev, [field]: '' }));
  };

  const handleCancel = () => {
    setFormState(getInitialFormState(user));
    setFieldErrors({});
    setErrorNotice('');
    setSavedNotice('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setSavedNotice('');
    setErrorNotice('');

    if (!validateForm()) {
      setErrorNotice('Please fix the highlighted fields before saving.');
      return;
    }

    setIsSaving(true);
    try {
      const response = await updateProfile({
        name: formState.fullName.trim(),
        phone_number: formState.phoneNumber.trim() || null,
        date_of_birth: formState.dateOfBirth || null,
        gender: formState.gender || null,
      });
      setSavedNotice(response?.message || 'Personal information updated securely.');
    } catch (err) {
      const serverFieldErrors = err?.errors || {};
      setFieldErrors({
        fullName: serverFieldErrors.full_name || '',
        phoneNumber: serverFieldErrors.phone_number || '',
        dateOfBirth: serverFieldErrors.date_of_birth || '',
        gender: serverFieldErrors.gender || '',
      });
      setErrorNotice(err?.message || 'Unable to update profile right now.');
    } finally {
      setIsSaving(false);
    }
  };

  const handlePhotoSelected = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;

    setSavedNotice('');
    setErrorNotice('');

    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (!['png', 'jpg', 'jpeg'].includes(ext) && !ALLOWED_PHOTO_TYPES.has(file.type)) {
      setErrorNotice('Profile photo must be a PNG or JPG image.');
      return;
    }

    if (file.size > MAX_PHOTO_BYTES) {
      setErrorNotice('Profile photo must be 2 MB or smaller.');
      return;
    }

    setIsPhotoBusy(true);
    try {
      const response = await uploadProfilePhoto(file);
      setSavedNotice(response?.message || 'Profile photo updated securely.');
    } catch (err) {
      setErrorNotice(err?.message || 'Unable to upload profile photo.');
    } finally {
      setIsPhotoBusy(false);
    }
  };

  const handleRemovePhoto = async () => {
    if (!user?.has_profile_photo || isPhotoBusy) return;
    setSavedNotice('');
    setErrorNotice('');
    setIsPhotoBusy(true);
    try {
      const response = await deleteProfilePhoto();
      setSavedNotice(response?.message || 'Profile photo removed.');
    } catch (err) {
      setErrorNotice(err?.message || 'Unable to remove profile photo.');
    } finally {
      setIsPhotoBusy(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div>
      <PageHeader
        title="Profile"
        subtitle="Manage your TRUSTVAULT account details and optional personal information."
        badge={
          <Badge variant="success" icon={<ShieldCheck size={12} />}>
            Authenticated Session
          </Badge>
        }
        actions={
          <>
            <Button
              variant="secondary"
              leftIcon={<Settings size={16} />}
              onClick={() => navigate('/settings')}
            >
              Settings
            </Button>
            <Button
              variant="danger-soft"
              leftIcon={<LogOut size={16} />}
              onClick={handleLogout}
            >
              Logout
            </Button>
          </>
        }
      />

      <div className="tv-two-col-grid">
        <Card gradientAccent>
          <CardHeader
            title="Account Identity & Photo"
            subtitle="Authenticated profile overview and private photo storage"
          />
          <CardBody>
            <div className="tv-profile-hero">
              <div className="tv-profile-avatar-lg">
                {profilePhotoUrl ? (
                  <img
                    src={profilePhotoUrl}
                    alt={`${user?.name || 'User'} profile avatar`}
                    className="tv-avatar-img"
                  />
                ) : (
                  <span aria-hidden="true">{user?.initials || 'TV'}</span>
                )}
              </div>
              <div style={{ minInlineSize: 0 }}>
                <h2 className="tv-card__title truncate">{user?.name}</h2>
                <p className="tv-card__subtitle truncate">{user?.email}</p>
                <div
                  style={{
                    display: 'flex',
                    gap: '0.5rem',
                    marginTop: '0.75rem',
                    flexWrap: 'wrap',
                  }}
                >
                  <Badge variant="lavender">
                    Role: {String(user?.role || 'user').toUpperCase()}
                  </Badge>
                  {user?.created_at && (
                    <Badge variant="cyan">
                      Joined {formatDocumentDate(user.created_at)}
                    </Badge>
                  )}
                </div>
              </div>
            </div>

            <div className="tv-profile-photo-actions">
              <input
                ref={photoInputRef}
                type="file"
                accept=".png,.jpg,.jpeg,image/png,image/jpeg"
                className="sr-only"
                aria-label="Choose profile photo"
                onChange={handlePhotoSelected}
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                leftIcon={<Camera size={15} />}
                loading={isPhotoBusy}
                disabled={isPhotoBusy}
                onClick={() => photoInputRef.current?.click()}
              >
                {user?.has_profile_photo ? 'Change Photo' : 'Upload Photo'}
              </Button>
              {user?.has_profile_photo && (
                <Button
                  type="button"
                  variant="danger-soft"
                  size="sm"
                  leftIcon={<Trash2 size={15} />}
                  disabled={isPhotoBusy}
                  onClick={handleRemovePhoto}
                >
                  Remove Photo
                </Button>
              )}
            </div>
            <p className="tv-file-cell__meta" style={{ marginTop: '0.5rem' }}>
              PNG or JPG up to 2 MB. Stored privately and served strictly to your authenticated session.
            </p>

            <div className="tv-form-stack" style={{ marginTop: '1.5rem' }}>
              <div className="tv-toggle-row">
                <div>
                  <p className="tv-toggle-row__title">Session Status</p>
                  <p className="tv-toggle-row__desc">
                    Server-side HttpOnly cookie + CSRF enforcement active
                  </p>
                </div>
                <Badge variant="success" dot>
                  Active
                </Badge>
              </div>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Personal Information"
            subtitle="Complete or update your profile details stored securely in MySQL"
          />
          <CardBody>
            <form className="tv-form-stack" onSubmit={handleSubmit} noValidate>
              <label className="tv-field">
                <span className="tv-field__label">Full Name</span>
                <input
                  type="text"
                  className="tv-input"
                  value={formState.fullName}
                  onChange={(e) => handleFieldChange('fullName', e.target.value)}
                  maxLength={100}
                  required
                />
                {fieldErrors.fullName && (
                  <span className="tv-field__error">{fieldErrors.fullName}</span>
                )}
              </label>

              <label className="tv-field">
                <span className="tv-field__label">Email Address (Read-Only)</span>
                <input
                  type="email"
                  className="tv-input"
                  value={user?.email || ''}
                  disabled
                  readOnly
                />
                <span className="tv-file-cell__meta">
                  Primary email cannot be modified without verified email change flow.
                </span>
              </label>

              <div className="tv-form-grid">
                <label className="tv-field">
                  <span className="tv-field__label">Phone Number (Optional)</span>
                  <input
                    type="tel"
                    className="tv-input"
                    placeholder="+1 (555) 234-5678"
                    value={formState.phoneNumber}
                    onChange={(e) => handleFieldChange('phoneNumber', e.target.value)}
                    maxLength={20}
                  />
                  {fieldErrors.phoneNumber && (
                    <span className="tv-field__error">{fieldErrors.phoneNumber}</span>
                  )}
                </label>

                <label className="tv-field">
                  <span className="tv-field__label">Date of Birth (Optional)</span>
                  <input
                    type="date"
                    className="tv-input"
                    min="1900-01-01"
                    max={todayIso}
                    value={formState.dateOfBirth}
                    onChange={(e) => handleFieldChange('dateOfBirth', e.target.value)}
                  />
                  {fieldErrors.dateOfBirth && (
                    <span className="tv-field__error">{fieldErrors.dateOfBirth}</span>
                  )}
                </label>
              </div>

              <label className="tv-field">
                <span className="tv-field__label">Gender (Optional)</span>
                <select
                  className="tv-select"
                  value={formState.gender}
                  onChange={(e) => handleFieldChange('gender', e.target.value)}
                >
                  {GENDER_OPTIONS.map((opt) => (
                    <option key={opt.value || 'empty'} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
                {fieldErrors.gender && (
                  <span className="tv-field__error">{fieldErrors.gender}</span>
                )}
              </label>

              {errorNotice && (
                <div className="tv-auth-error-banner" role="alert">
                  <AlertCircle size={17} style={{ flexShrink: 0 }} aria-hidden="true" />
                  <span>{errorNotice}</span>
                </div>
              )}

              <AlertBanner message={savedNotice} onDismiss={() => setSavedNotice('')} />

              <div className="tv-profile-actions">
                <Button
                  type="submit"
                  variant="primary"
                  leftIcon={<Save size={15} />}
                  loading={isSaving}
                  disabled={isSaving}
                >
                  {isSaving ? 'Saving...' : 'Save Changes'}
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  leftIcon={<RotateCcw size={15} />}
                  disabled={isSaving || !hasChanges}
                  onClick={handleCancel}
                >
                  Cancel
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
