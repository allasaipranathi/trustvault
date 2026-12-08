import { Link } from 'react-router-dom';
import { ShieldCheck } from 'lucide-react';
import { TrustVaultLogo } from '../layout/TrustVaultLogo';
import { Badge } from '../ui';
import '../../pages/AuthPages.css';

/**
 * Translucent foreground shell layered over CybersecurityAuthBackground
 * for Login and Register pages.
 */
export function AuthLayout({
  badgeText,
  headline,
  description,
  features = [],
  footerLink,
  cardTitle,
  cardSubtitle,
  cardEyebrow = 'Zero-Trust Vault Access',
  alternatePrompt,
  children,
}) {
  return (
    <div className="tv-auth-shell">
      <section className="tv-auth-brand" aria-label="TRUSTVAULT Security Overview">
        <div className="tv-auth-brand__top">
          <Link to="/login" className="tv-auth-brand__logo">
            <span className="tv-auth-brand__mark" aria-hidden="true">
              <TrustVaultLogo size={24} />
            </span>
            <span>
              <span className="tv-auth-brand__title">TRUSTVAULT</span>
              <span className="tv-auth-brand__sub">Secure Document Sharing</span>
            </span>
          </Link>

          <Badge variant="cyan" dot>
            Zero-Trust Vault
          </Badge>
        </div>

        <div className="tv-auth-brand__hero">
          <div className="tv-auth-brand__glass-copy">
            <Badge variant="primary">{badgeText}</Badge>
            <h1 className="tv-auth-brand__headline">{headline}</h1>
            <p className="tv-auth-brand__copy">{description}</p>
          </div>

          {features.length > 0 && (
            <div className="tv-auth-features">
              {features.map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.title} className="tv-auth-feature">
                    <Icon size={18} className="tv-auth-feature__icon" aria-hidden="true" />
                    <div>
                      <p className="tv-auth-feature__title">{item.title}</p>
                      <p className="tv-auth-feature__desc">{item.description}</p>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="tv-auth-brand__footer">
          <span>TRUSTVAULT Security Platform</span>
          {footerLink}
        </div>
      </section>

      <main className="tv-auth-panel">
        <div className="tv-auth-card">
          <div className="tv-auth-card__eyebrow">
            <ShieldCheck size={14} aria-hidden="true" />
            <span>{cardEyebrow}</span>
          </div>

          <div className="tv-auth-card__header">
            <h2 className="tv-auth-card__title">{cardTitle}</h2>
            <p className="tv-auth-card__subtitle">{cardSubtitle}</p>
          </div>

          {children}

          <div className="tv-auth-divider" />

          {alternatePrompt && <p className="tv-auth-footer">{alternatePrompt}</p>}
        </div>
      </main>
    </div>
  );
}
