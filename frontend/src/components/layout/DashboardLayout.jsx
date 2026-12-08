import { Outlet } from 'react-router-dom';
import { useLayout } from '../../hooks/useLayout';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { Sidebar } from './Sidebar';
import { TopNavbar } from './TopNavbar';
import './DashboardLayout.css';

const AMBIENT_PARTICLES = [
  { id: 'p1', left: '12%', top: '14%', size: 4, tone: 'cyan', delay: '0s', duration: '14s' },
  { id: 'p2', left: '28%', top: '26%', size: 3, tone: 'purple', delay: '2.4s', duration: '17s' },
  { id: 'p3', left: '44%', top: '9%', size: 5, tone: 'pink', delay: '1.1s', duration: '16s' },
  { id: 'p4', left: '61%', top: '22%', size: 3, tone: 'cyan', delay: '3.6s', duration: '15s' },
  { id: 'p5', left: '78%', top: '12%', size: 4, tone: 'amber', delay: '0.8s', duration: '18s' },
  { id: 'p6', left: '91%', top: '34%', size: 3, tone: 'purple', delay: '4.1s', duration: '14s' },
  { id: 'p7', left: '19%', top: '68%', size: 4, tone: 'amber', delay: '2.0s', duration: '19s' },
  { id: 'p8', left: '37%', top: '82%', size: 3, tone: 'cyan', delay: '5.2s', duration: '15s' },
  { id: 'p9', left: '68%', top: '74%', size: 5, tone: 'purple', delay: '1.7s', duration: '17s' },
  { id: 'p10', left: '86%', top: '63%', size: 4, tone: 'emerald', delay: '3.2s', duration: '16s' },
  { id: 'p11', left: '53%', top: '48%', size: 3, tone: 'cyan', delay: '4.8s', duration: '20s' },
  { id: 'p12', left: '8%', top: '46%', size: 3, tone: 'emerald', delay: '1.5s', duration: '18s' },
];

/**
 * Responsive dark obsidian-navy-purple glassmorphism shell for TRUSTVAULT.
 */
export function DashboardLayout() {
  const { isSidebarCollapsed } = useLayout();
  const isMobileViewport = useMediaQuery('(max-width: 1023px)');

  const shellClass = [
    'tv-shell',
    !isMobileViewport && isSidebarCollapsed ? 'is-sidebar-collapsed' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={shellClass}>
      {/* Subtle animated cosmic particles & aurora ribbon backdrop */}
      <div className="tv-shell__ambient" aria-hidden="true">
        <svg
          className="tv-shell__aurora"
          viewBox="0 0 1440 520"
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id="tvAuroraCyan" x1="0%" y1="50%" x2="100%" y2="30%">
              <stop offset="0%" stopColor="#36C5E8" stopOpacity="0" />
              <stop offset="35%" stopColor="#36C5E8" stopOpacity="0.22" />
              <stop offset="68%" stopColor="#9565F5" stopOpacity="0.26" />
              <stop offset="100%" stopColor="#F05AA6" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="tvAuroraPurple" x1="0%" y1="20%" x2="100%" y2="70%">
              <stop offset="0%" stopColor="#536DFE" stopOpacity="0" />
              <stop offset="45%" stopColor="#9565F5" stopOpacity="0.22" />
              <stop offset="80%" stopColor="#36C5E8" stopOpacity="0.16" />
              <stop offset="100%" stopColor="#36C5E8" stopOpacity="0" />
            </linearGradient>
          </defs>
          <path
            d="M-60,360 C240,210 490,440 780,270 C1050,110 1260,310 1500,190"
            fill="none"
            stroke="url(#tvAuroraCyan)"
            strokeWidth="2.5"
          />
          <path
            d="M-40,390 C280,260 520,470 810,305 C1090,145 1290,340 1500,230"
            fill="none"
            stroke="url(#tvAuroraPurple)"
            strokeWidth="2"
            strokeDasharray="6 6"
          />
        </svg>

        {AMBIENT_PARTICLES.map((particle) => (
          <span
            key={particle.id}
            className={`tv-ambient-particle tv-ambient-particle--${particle.tone}`}
            style={{
              insetInlineStart: particle.left,
              insetBlockStart: particle.top,
              inlineSize: `${particle.size}px`,
              blockSize: `${particle.size}px`,
              animationDelay: particle.delay,
              animationDuration: particle.duration,
            }}
          />
        ))}
      </div>

      <Sidebar />

      <div className="tv-shell__workspace">
        <TopNavbar />
        <main className="tv-shell__main">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
