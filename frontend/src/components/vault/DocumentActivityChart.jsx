import { useState } from 'react';
import { Badge } from '../ui';

const DAY_BAR_TONES = [
  'violet',
  'indigo',
  'cyan',
  'emerald',
  'amber',
  'orange',
  'pink',
];

/**
 * Interactive dark-glassmorphism 7-day activity chart featuring vibrant
 * rounded vertical gradient bars with live backend counts per day.
 */
export function DocumentActivityChart({
  data = [],
  seriesLabels = { first: 'Uploads', second: 'Received', third: 'Shares' },
}) {
  const [activeIndex, setActiveIndex] = useState(
    data.length > 0 ? data.length - 1 : 0
  );

  const safeIndex = activeIndex < data.length ? activeIndex : 0;
  const activeDay = data[safeIndex] || data[0];

  const totalsByDay = data.map(
    (d) => Number(d.uploads || 0) + Number(d.views || 0) + Number(d.shares || 0)
  );
  const maxDayTotal = Math.max(1, ...totalsByDay);
  const grandTotal = totalsByDay.reduce((sum, n) => sum + n, 0);

  return (
    <div className="tv-chart">
      <div className="tv-chart__summary">
        <div className="tv-chart__totals">
          <span className="tv-chart__total-num tabular-nums">{grandTotal}</span>
          <span className="tv-chart__total-caption">7-day events</span>
        </div>

        {activeDay && (
          <Badge variant="cyan">
            {activeDay.day}: {activeDay.uploads} {seriesLabels.first.toLowerCase()} •{' '}
            {activeDay.views} {seriesLabels.second.toLowerCase()} • {activeDay.shares}{' '}
            {seriesLabels.third.toLowerCase()}
          </Badge>
        )}
      </div>

      <div className="tv-chart__plot tv-chart__plot--bars" role="group" aria-label="7-day document activity chart">
        <div className="tv-chart__grid" aria-hidden="true">
          <span className="tv-chart__gridline" />
          <span className="tv-chart__gridline" />
          <span className="tv-chart__gridline" />
          <span className="tv-chart__gridline" />
        </div>

        <div className="tv-chart__pillars">
          {data.map((item, idx) => {
            const total = totalsByDay[idx] || 0;
            const heightPct = total > 0 ? Math.max(22, Math.round((total / maxDayTotal) * 100)) : 12;
            const isSelected = idx === safeIndex;
            const tone = DAY_BAR_TONES[idx % DAY_BAR_TONES.length];

            return (
              <button
                key={item.key || item.day}
                type="button"
                className={`tv-chart__pillar-col ${isSelected ? 'is-selected' : ''}`}
                onMouseEnter={() => setActiveIndex(idx)}
                onFocus={() => setActiveIndex(idx)}
                onClick={() => setActiveIndex(idx)}
                aria-label={`${item.day}: ${total} total events (${item.uploads} ${seriesLabels.first.toLowerCase()}, ${item.views} ${seriesLabels.second.toLowerCase()}, ${item.shares} ${seriesLabels.third.toLowerCase()})`}
              >
                <span className="tv-chart__pillar-track">
                  <span
                    className={`tv-chart__pillar tv-chart__pillar--${tone}`}
                    style={{ blockSize: `${heightPct}%` }}
                  >
                    <span className="tv-chart__pillar-pill tabular-nums">
                      {total}
                    </span>
                  </span>
                </span>
                <span className="tv-chart__day">{item.day}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="tv-chart__legend">
        <span className="tv-chart__legend-item">
          <span className="tv-chart__dot tv-chart__dot--uploads" aria-hidden="true" />
          {seriesLabels.first} ({data.reduce((s, d) => s + Number(d.uploads || 0), 0)})
        </span>
        <span className="tv-chart__legend-item">
          <span className="tv-chart__dot tv-chart__dot--views" aria-hidden="true" />
          {seriesLabels.second} ({data.reduce((s, d) => s + Number(d.views || 0), 0)})
        </span>
        <span className="tv-chart__legend-item">
          <span className="tv-chart__dot tv-chart__dot--shares" aria-hidden="true" />
          {seriesLabels.third} ({data.reduce((s, d) => s + Number(d.shares || 0), 0)})
        </span>
      </div>
    </div>
  );
}
