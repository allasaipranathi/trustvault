import { useId, useState } from 'react';
import { Badge } from '../ui';

/**
 * Pure-SVG Sankey-inspired TrustVault access flow visualization
 * mapping Owned & Received files across Private, View-Only, Download, and Revoked states.
 * Uses 100% real backend-computed counts with zero synthetic metrics.
 */
export function VaultFlowChart({
  ownedCount = 0,
  receivedActiveCount = 0,
  privateCount = 0,
  viewOnlyCount = 0,
  downloadCount = 0,
  revokedCount = 0,
}) {
  const uid = useId().replace(/:/g, '');
  const [hoveredLane, setHoveredLane] = useState(null);

  const totalAccessible = ownedCount + receivedActiveCount;
  const totalStates = Math.max(1, privateCount + viewOnlyCount + downloadCount + revokedCount);
  const shareCoveragePct =
    ownedCount > 0 ? Math.round(((ownedCount - privateCount) / ownedCount) * 100) : 0;

  const lanes = [
    {
      id: 'private',
      label: 'Private Owned',
      count: privateCount,
      pct: Math.round((privateCount / totalStates) * 100),
      sourceY: 64,
      targetY: 36,
      stroke: `url(#flowCyan-${uid})`,
      dotColor: '#36C5E8',
      pillClass: 'cyan',
    },
    {
      id: 'view',
      label: 'View-Only Access',
      count: viewOnlyCount,
      pct: Math.round((viewOnlyCount / totalStates) * 100),
      sourceY: 96,
      targetY: 84,
      stroke: `url(#flowBlue-${uid})`,
      dotColor: '#536DFE',
      pillClass: 'blue',
    },
    {
      id: 'download',
      label: 'Download Access',
      count: downloadCount,
      pct: Math.round((downloadCount / totalStates) * 100),
      sourceY: 132,
      targetY: 132,
      stroke: `url(#flowPurple-${uid})`,
      dotColor: '#9565F5',
      pillClass: 'purple',
    },
    {
      id: 'revoked',
      label: 'Revoked History',
      count: revokedCount,
      pct: Math.round((revokedCount / totalStates) * 100),
      sourceY: 162,
      targetY: 178,
      stroke: `url(#flowPink-${uid})`,
      dotColor: '#F05AA6',
      pillClass: 'pink',
    },
  ];

  const activeLane = lanes.find((l) => l.id === hoveredLane);

  return (
    <div className="tv-flow">
      <div className="tv-flow__hero">
        <div>
          <div className="tv-flow__big-num tabular-nums">{totalAccessible}</div>
          <p className="tv-flow__sub">
            {ownedCount} owned • {receivedActiveCount} active shared with me
          </p>
        </div>

        <div className="tv-flow__badges">
          <Badge variant="cyan">{shareCoveragePct}% Owned Shared</Badge>
          {activeLane && (
            <Badge variant="lavender">
              {activeLane.label}: {activeLane.count} ({activeLane.pct}%)
            </Badge>
          )}
        </div>
      </div>

      <div className="tv-flow__canvas-wrap">
        <div className="tv-flow__col-head">
          <span>Vault Sources</span>
          <span>Live Policy Routing</span>
          <span>Access States</span>
        </div>

        <svg
          className="tv-flow__svg"
          viewBox="0 0 640 212"
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label="Vault document and permission flow chart"
        >
          <defs>
            <linearGradient id={`flowCyan-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#36C5E8" stopOpacity="0.85" />
              <stop offset="100%" stopColor="#36D6A0" stopOpacity="0.85" />
            </linearGradient>
            <linearGradient id={`flowBlue-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#36C5E8" stopOpacity="0.75" />
              <stop offset="100%" stopColor="#536DFE" stopOpacity="0.9" />
            </linearGradient>
            <linearGradient id={`flowPurple-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#536DFE" stopOpacity="0.8" />
              <stop offset="100%" stopColor="#9565F5" stopOpacity="0.9" />
            </linearGradient>
            <linearGradient id={`flowPink-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#9565F5" stopOpacity="0.72" />
              <stop offset="100%" stopColor="#F05AA6" stopOpacity="0.85" />
            </linearGradient>
          </defs>

          {/* Left Source Nodes */}
          <rect x="8" y="34" width="124" height="68" rx="10" fill="rgba(54, 197, 232, 0.16)" stroke="rgba(54, 197, 232, 0.48)" />
          <text x="20" y="61" fill="#F8FAFF" fontSize="12" fontWeight="600">Owned Vault</text>
          <text x="20" y="81" fill="#93E8FB" fontSize="14" fontWeight="700">{ownedCount} files</text>

          <rect x="8" y="114" width="124" height="68" rx="10" fill="rgba(149, 101, 245, 0.16)" stroke="rgba(181, 138, 255, 0.45)" />
          <text x="20" y="141" fill="#F8FAFF" fontSize="12" fontWeight="600">Incoming Shares</text>
          <text x="20" y="161" fill="#DEC8FF" fontSize="14" fontWeight="700">{receivedActiveCount} active</text>

          {/* Center Security Hub Node */}
          <rect x="262" y="54" width="116" height="104" rx="12" fill="rgba(22, 26, 58, 0.92)" stroke="rgba(148, 163, 255, 0.34)" />
          <text x="320" y="96" textAnchor="middle" fill="#A5AEC9" fontSize="11" fontWeight="600">RBAC Engine</text>
          <text x="320" y="120" textAnchor="middle" fill="#F8FAFF" fontSize="18" fontWeight="700">{totalAccessible}</text>
          <text x="320" y="138" textAnchor="middle" fill="#36D6A0" fontSize="10" fontWeight="600">Server Verified</text>

          {/* Curved Connecting Flow Ribbons */}
          {lanes.map((lane) => {
            const isDimmed = hoveredLane && hoveredLane !== lane.id;
            const strokeW = Math.max(4, Math.min(18, 4 + lane.count * 2));
            return (
              <g
                key={lane.id}
                style={{
                  opacity: isDimmed ? 0.28 : 0.95,
                  transition: 'opacity 180ms ease',
                  cursor: 'pointer',
                }}
                onMouseEnter={() => setHoveredLane(lane.id)}
                onMouseLeave={() => setHoveredLane(null)}
              >
                <path
                  d={`M 132 ${lane.sourceY} C 195 ${lane.sourceY}, 205 106, 262 106`}
                  fill="none"
                  stroke={lane.stroke}
                  strokeWidth={Math.max(3, strokeW * 0.6)}
                  strokeOpacity="0.45"
                  strokeLinecap="round"
                />
                <path
                  d={`M 378 106 C 436 106, 444 ${lane.targetY}, 500 ${lane.targetY}`}
                  fill="none"
                  stroke={lane.stroke}
                  strokeWidth={strokeW}
                  strokeLinecap="round"
                />
                <rect
                  x="500"
                  y={lane.targetY - 18}
                  width="132"
                  height="36"
                  rx="8"
                  fill="rgba(18, 22, 50, 0.92)"
                  stroke={hoveredLane === lane.id ? lane.dotColor : 'rgba(148, 163, 255, 0.24)'}
                />
                <circle cx="515" cy={lane.targetY} r="4.5" fill={lane.dotColor} />
                <text x="526" y={lane.targetY + 4} fill="#F8FAFF" fontSize="11.5" fontWeight="600">
                  {lane.label.split(' ')[0]} ({lane.count})
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="tv-flow__legend">
        {lanes.map((lane) => (
          <button
            key={lane.id}
            type="button"
            className={`tv-flow__legend-btn ${hoveredLane === lane.id ? 'is-active' : ''}`}
            onMouseEnter={() => setHoveredLane(lane.id)}
            onMouseLeave={() => setHoveredLane(null)}
            onFocus={() => setHoveredLane(lane.id)}
            onBlur={() => setHoveredLane(null)}
          >
            <span
              className="tv-flow__legend-dot"
              style={{ backgroundColor: lane.dotColor }}
              aria-hidden="true"
            />
            <span>{lane.label}</span>
            <span className="tabular-nums tv-flow__legend-count">{lane.count}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
