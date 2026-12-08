import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Save, Shield, UserCircle } from 'lucide-react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  ToggleSwitch,
} from '../components/ui';
import { PageHeader } from '../components/layout';
import { usePageTitle } from '../hooks/usePageTitle';
import './Pages.css';

export function SettingsPage() {
  usePageTitle('Settings');
  const navigate = useNavigate();
  const [mfaEnabled, setMfaEnabled] = useState(true);
  const [watermarkDownloads, setWatermarkDownloads] = useState(true);
  const [emailNotifications, setEmailNotifications] = useState(true);
  const [defaultExpiry, setDefaultExpiry] = useState('7d');
  const [sessionTimeout, setSessionTimeout] = useState('30m');
  const [dateFormat, setDateFormat] = useState('YYYY-MM-DD');
  const [savedMessage, setSavedMessage] = useState('');

  const handleSave = (event) => {
    event.preventDefault();
    setSavedMessage(
      'Account preferences and security settings updated in frontend preview state.'
    );
  };

  return (
    <div>
      <PageHeader
        title="Settings & Security"
        subtitle="Manage account preferences, default sharing lifecycles, and security controls."
        badge={
          <Badge variant="lavender" icon={<Shield size={12} />}>
            Account & Security
          </Badge>
        }
        actions={
          <Button
            variant="secondary"
            leftIcon={<UserCircle size={16} />}
            onClick={() => navigate('/profile')}
          >
            View User Profile
          </Button>
        }
      />

      <form className="tv-two-col-grid" onSubmit={handleSave}>
        <Card>
          <CardHeader
            title="Security Settings"
            subtitle="Configure session, MFA, and document protection preferences"
          />
          <CardBody>
            <div className="tv-form-stack">
              <ToggleSwitch
                title="Two-Factor Authentication (MFA)"
                description="Require verification code when signing in from new devices"
                checked={mfaEnabled}
                onChange={setMfaEnabled}
              />

              <ToggleSwitch
                title="Document Download Watermarking"
                description="Apply recipient email watermark to exported PDF previews"
                checked={watermarkDownloads}
                onChange={setWatermarkDownloads}
              />

              <label className="tv-field">
                <span className="tv-field__label">Idle Session Timeout</span>
                <select
                  className="tv-select"
                  value={sessionTimeout}
                  onChange={(e) => setSessionTimeout(e.target.value)}
                >
                  <option value="15m">15 Minutes</option>
                  <option value="30m">30 Minutes</option>
                  <option value="60m">60 Minutes</option>
                </select>
              </label>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Account Preferences"
            subtitle="Customize default link expiration, alerts, and display formats"
          />
          <CardBody>
            <div className="tv-form-stack">
              <ToggleSwitch
                title="Security & Access Email Alerts"
                description="Receive alerts when a shared document is accessed or blocked"
                checked={emailNotifications}
                onChange={setEmailNotifications}
              />

              <div className="tv-form-grid">
                <label className="tv-field">
                  <span className="tv-field__label">Default Link Expiration</span>
                  <select
                    className="tv-select"
                    value={defaultExpiry}
                    onChange={(e) => setDefaultExpiry(e.target.value)}
                  >
                    <option value="24h">24 Hours</option>
                    <option value="7d">7 Days</option>
                    <option value="30d">30 Days</option>
                  </select>
                </label>

                <label className="tv-field">
                  <span className="tv-field__label">Audit Timestamp Format</span>
                  <select
                    className="tv-select"
                    value={dateFormat}
                    onChange={(e) => setDateFormat(e.target.value)}
                  >
                    <option value="YYYY-MM-DD">ISO (YYYY-MM-DD)</option>
                    <option value="MM/DD/YYYY">US (MM/DD/YYYY)</option>
                    <option value="DD/MM/YYYY">EU (DD/MM/YYYY)</option>
                  </select>
                </label>
              </div>

              <AlertBanner message={savedMessage} />

              <Button
                type="submit"
                variant="primary"
                leftIcon={<Save size={16} />}
              >
                Save Settings
              </Button>
            </div>
          </CardBody>
        </Card>
      </form>
    </div>
  );
}
