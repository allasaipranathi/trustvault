import { HolographicVaultShield } from './HolographicVaultShield';
import './CybersecurityAuthBackground.css';

const STAR_PARTICLES = [
  { id: 1, x: '8%', y: '16%', size: 3, delay: '0s', duration: '6.2s', tone: 'cyan' },
  { id: 2, x: '18%', y: '74%', size: 2, delay: '1.1s', duration: '5.4s', tone: 'blue' },
  { id: 3, x: '29%', y: '28%', size: 4, delay: '0.6s', duration: '7.1s', tone: 'cyan' },
  { id: 4, x: '42%', y: '86%', size: 3, delay: '2.2s', duration: '6.6s', tone: 'purple' },
  { id: 5, x: '52%', y: '14%', size: 2.5, delay: '1.7s', duration: '5.8s', tone: 'cyan' },
  { id: 6, x: '64%', y: '62%', size: 3.5, delay: '0.4s', duration: '6.9s', tone: 'blue' },
  { id: 7, x: '76%', y: '22%', size: 3, delay: '2.8s', duration: '6.1s', tone: 'purple' },
  { id: 8, x: '88%', y: '78%', size: 2.5, delay: '0.9s', duration: '5.6s', tone: 'cyan' },
  { id: 9, x: '93%', y: '34%', size: 4, delay: '1.5s', duration: '7.4s', tone: 'blue' },
  { id: 10, x: '13%', y: '48%', size: 2.5, delay: '3.1s', duration: '6.5s', tone: 'purple' },
  { id: 11, x: '37%', y: '56%', size: 2, delay: '1.9s', duration: '5.9s', tone: 'cyan' },
  { id: 12, x: '71%', y: '44%', size: 3, delay: '0.7s', duration: '6.8s', tone: 'cyan' },
  { id: 13, x: '58%', y: '90%', size: 2.5, delay: '2.5s', duration: '6.0s', tone: 'blue' },
  { id: 14, x: '82%', y: '10%', size: 3, delay: '1.3s', duration: '6.4s', tone: 'cyan' },
];

/**
 * Full-screen layered cybersecurity background shared across Login and Register pages.
 * Renders animated aurora gradients, moving cyber grid, light sweeps, floating particles,
 * and the large centerpiece 3D holographic shield + rotating padlock.
 */
export function CybersecurityAuthBackground() {
  return (
    <div className="tv-cyber-bg" aria-hidden="true">
      {/* Layer 1: Deep navy/black/electric-blue/purple aurora gradients */}
      <div className="tv-cyber-bg__aurora tv-cyber-bg__aurora--blue" />
      <div className="tv-cyber-bg__aurora tv-cyber-bg__aurora--purple" />
      <div className="tv-cyber-bg__aurora tv-cyber-bg__aurora--cyan" />

      {/* Layer 2: Subtle moving cyber grid */}
      <div className="tv-cyber-bg__grid" />

      {/* Layer 3: Soft light waves & occasional diagonal glow sweeps */}
      <div className="tv-cyber-bg__wave tv-cyber-bg__wave--one" />
      <div className="tv-cyber-bg__wave tv-cyber-bg__wave--two" />

      {/* Layer 4: Floating digital particles & glowing stars */}
      <div className="tv-cyber-bg__particles">
        {STAR_PARTICLES.map((particle) => (
          <span
            key={particle.id}
            className={`tv-cyber-particle tv-cyber-particle--${particle.tone}`}
            style={{
              '--px': particle.x,
              '--py': particle.y,
              '--psize': `${particle.size}px`,
              '--pdelay': particle.delay,
              '--pdur': particle.duration,
            }}
          />
        ))}
      </div>

      {/* Layer 5: Large Full-Screen Holographic Shield & 3D Rotating Lock Centerpiece */}
      <div className="tv-cyber-bg__centerpiece">
        <HolographicVaultShield />
      </div>
    </div>
  );
}
