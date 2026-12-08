import { useState } from 'react';

/**
 * Pure-SVG glowing segmented donut chart displaying real TrustVault
 * format storage mix (PDF / Office & Text / Images & Other) or share permissions mix.
 */
export function VaultMixDonut({
  formatSegments = [],
  totalSizeFormatted = '0 B',
  totalOwnedCount = 0,
  permissionRows = [],
  totalGrants = 0,
}) {
  const [mode, setMode] = useState('formats');

  const items =
    mode === 'formats'
      ? formatSegments.map((seg) => ({
          id: seg.id,
          label: seg.label,
          valueLabel: seg.size,
          percent: Number(seg.percent || 0),
          color:
            seg.tone === 'blue'
              ? '#536DFE'
              : seg.tone === 'purple'
                ? '#9565F5'
                : '#36C5E8',
        }))
      : permissionRows.map((row) => ({
          id: row.id,
          label: row.label,
          valueLabel: `${row.count} grants`,
          percent: Number(row.percent || 0),
          color:
            row.tone === 'cyan'
              ? '#36C5E8'
              : row.tone === 'purple'
                ? '#9565F5'
                : '#F05AA6',
        }));

  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const hasData = items.some((item) => item.percent > 0);

  let cumulativePercent = 0;
  const arcs = items.map((item) => {
    const startPct = cumulativePercent;
    cumulativePercent += item.percent;
    const strokeLen = (item.percent / 100) * circumference;
    const gap = hasData && item.percent > 0 ? Math.min(4, strokeLen * 0.15) : 0;
    const dashArray = `${Math.max(0, strokeLen - gap)} ${circumference}`;
    const dashOffset = -((startPct / 100) * circumference);
    return { ...item, dashArray, dashOffset };
  });

  return (
    <div className="tv-donut">
      <div className="tv-donut__tabs" role="tablist" aria-label="Vault breakdown mode">
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'formats'}
          className={`tv-donut__tab ${mode === 'formats' ? 'is-active' : ''}`}
          onClick={() => setMode('formats')}
        >
          File Formats
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'permissions'}
          className={`tv-donut__tab ${mode === 'permissions' ? 'is-active' : ''}`}
          onClick={() => setMode('permissions')}
        >
          Permissions
        </button>
      </div>

      <div className="tv-donut__content">
        <div className="tv-donut__ring-wrap">
          <svg viewBox="0 0 140 140" className="tv-donut__svg" role="img" aria-label={mode === 'formats' ? 'File format breakdown donut chart' : 'Permission distribution donut chart'}>
            <circle
              cx="70"
              cy="70"
              r={radius}
              fill="none"
              stroke="rgba(148, 163, 255, 0.12)"
              strokeWidth="18"
            />
            {hasData &&
              arcs.map((arc) =>
                arc.percent > 0 ? (
                  <circle
                    key={arc.id}
                    cx="70"
                    cy="70"
                    r={radius}
                    fill="none"
                    stroke={arc.color}
                    strokeWidth="18"
                    strokeLinecap="butt"
                    strokeDasharray={arc.dashArray}
                    strokeDashoffset={arc.dashOffset}
                    transform="rotate(-90 70 70)"
                    style={{ filter: `drop-shadow(0 0 6px ${arc.color}55)` }}
                  />
                ) : null
              )}
          </svg>

          <div className="tv-donut__center">
            <span className="tv-donut__center-val tabular-nums">
              {mode === 'formats' ? totalSizeFormatted : totalGrants}
            </span>
            <span className="tv-donut__center-sub">
              {mode === 'formats' ? `${totalOwnedCount} files` : 'grants'}
            </span>
          </div>
        </div>

        <ul className="tv-donut__legend">
          {items.map((item) => (
            <li key={item.id} className="tv-donut__legend-row">
              <div className="tv-donut__legend-left">
                <span
                  className="tv-donut__dot"
                  style={{
                    backgroundColor: item.color,
                    boxShadow: `0 0 8px ${item.color}88`,
                  }}
                  aria-hidden="true"
                />
                <span className="tv-donut__label">{item.label}</span>
              </div>
              <div className="tv-donut__legend-right tabular-nums">
                <span className="tv-donut__pct">{item.percent}%</span>
                <span className="tv-donut__val">{item.valueLabel}</span>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
