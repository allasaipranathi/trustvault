import { useId } from 'react';
import './Card.css';

const SPARK_PALETTES = {
  blue: { stroke: '#36C5E8', fillStart: 'rgba(54, 197, 232, 0.34)', fillEnd: 'rgba(54, 197, 232, 0)' },
  purple: { stroke: '#B58AFF', fillStart: 'rgba(181, 138, 255, 0.34)', fillEnd: 'rgba(181, 138, 255, 0)' },
  pink: { stroke: '#FFBD59', fillStart: 'rgba(255, 189, 89, 0.34)', fillEnd: 'rgba(255, 189, 89, 0)' },
  cyan: { stroke: '#36D6A0', fillStart: 'rgba(54, 214, 160, 0.34)', fillEnd: 'rgba(54, 214, 160, 0)' },
  lavender: { stroke: '#9565F5', fillStart: 'rgba(149, 101, 245, 0.34)', fillEnd: 'rgba(149, 101, 245, 0)' },
};

function MiniSparkline({ values = [], tone = 'blue' }) {
  const uid = useId().replace(/:/g, '');
  if (!Array.isArray(values) || values.length < 2) return null;

  const maxVal = Math.max(1, ...values);
  const width = 112;
  const height = 38;
  const padX = 4;
  const padY = 5;
  const usableW = width - padX * 2;
  const usableH = height - padY * 2;

  const points = values.map((val, idx) => {
    const x = padX + (idx / (values.length - 1)) * usableW;
    const y = padY + usableH - (Number(val || 0) / maxVal) * usableH;
    return [Number(x.toFixed(1)), Number(y.toFixed(1))];
  });

  const linePath = points
    .map((pt, idx) => `${idx === 0 ? 'M' : 'L'}${pt[0]},${pt[1]}`)
    .join(' ');
  const areaPath = `${linePath} L${points[points.length - 1][0]},${height} L${points[0][0]},${height} Z`;
  const palette = SPARK_PALETTES[tone] || SPARK_PALETTES.blue;

  return (
    <svg
      className="tv-stat-card__spark"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={`spark-${uid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={palette.fillStart} />
          <stop offset="100%" stopColor={palette.fillEnd} />
        </linearGradient>
      </defs>
      <path d={areaPath} fill={`url(#spark-${uid})`} />
      <path
        d={linePath}
        fill="none"
        stroke={palette.stroke}
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function MiniArcGauge({ percent = 0 }) {
  const uid = useId().replace(/:/g, '');
  const clamped = Math.max(0, Math.min(100, Math.round(percent)));
  const radius = 26;
  const circumference = Math.PI * radius;
  const dashOffset = circumference - (clamped / 100) * circumference;

  return (
    <div className="tv-stat-card__gauge" aria-hidden="true">
      <svg viewBox="0 0 68 42" className="tv-stat-card__gauge-svg">
        <defs>
          <linearGradient id={`gauge-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#F05AA6" />
            <stop offset="50%" stopColor="#FFBD59" />
            <stop offset="100%" stopColor="#36D6A0" />
          </linearGradient>
        </defs>
        <path
          d="M 8 36 A 26 26 0 0 1 60 36"
          fill="none"
          stroke="rgba(148, 163, 255, 0.16)"
          strokeWidth="6"
          strokeLinecap="round"
        />
        <path
          d="M 8 36 A 26 26 0 0 1 60 36"
          fill="none"
          stroke={`url(#gauge-${uid})`}
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
        />
      </svg>
      <span className="tv-stat-card__gauge-val tabular-nums">{clamped}%</span>
    </div>
  );
}

/**
 * Dark obsidian glassmorphism container card with optional interactive lift and accent bar.
 */
export function Card({
  children,
  padding = 'md',
  interactive = false,
  gradientAccent = false,
  className = '',
  as: Component = 'section',
  ...props
}) {
  const classes = [
    'tv-card',
    `tv-card--padding-${padding}`,
    interactive ? 'tv-card--interactive' : '',
    gradientAccent ? 'tv-card--gradient-accent' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <Component className={classes} {...props}>
      {children}
    </Component>
  );
}

export function CardHeader({ title, subtitle, action = null, className = '' }) {
  return (
    <div className={`tv-card__header ${className}`.trim()}>
      <div className="tv-card__heading">
        {title && <h2 className="tv-card__title">{title}</h2>}
        {subtitle && <p className="tv-card__subtitle">{subtitle}</p>}
      </div>
      {action && <div>{action}</div>}
    </div>
  );
}

export function CardBody({ children, className = '' }) {
  return <div className={`tv-card__body ${className}`.trim()}>{children}</div>;
}

export function CardFooter({ children, className = '' }) {
  return <div className={`tv-card__footer ${className}`.trim()}>{children}</div>;
}

/**
 * Reference-matched dark glass KPI card supporting gradient icons,
 * crisp delta pills, optional 7-day SVG sparklines, and optional arc gauge.
 */
export function StatCard({
  label,
  value,
  description = '',
  change,
  trend = 'positive',
  icon = null,
  iconTone = 'blue',
  gradientAccent = false,
  sparkline = null,
  gaugePercent = null,
}) {
  const hasVisualFooter = (Array.isArray(sparkline) && sparkline.length >= 2) || typeof gaugePercent === 'number';

  return (
    <Card interactive gradientAccent={gradientAccent} className="tv-stat-card">
      <div className="tv-stat-card__top">
        <div className="tv-stat-card__title-row">
          {icon && (
            <div className={`tv-stat-card__icon tv-stat-card__icon--${iconTone}`} aria-hidden="true">
              {icon}
            </div>
          )}
          <p className="tv-stat-card__label">{label}</p>
        </div>

        {change && (
          <span className={`tv-stat-card__pill tv-stat-card__pill--${trend}`}>
            {change}
          </span>
        )}
      </div>

      <div className={hasVisualFooter ? 'tv-stat-card__visual-row' : undefined}>
        {typeof gaugePercent === 'number' && <MiniArcGauge percent={gaugePercent} />}

        <div className="tv-stat-card__metric-col">
          <p className="tv-stat-card__value tabular-nums">{value}</p>
          {description && <p className="tv-stat-card__desc">{description}</p>}
        </div>

        {Array.isArray(sparkline) && sparkline.length >= 2 && (
          <MiniSparkline values={sparkline} tone={iconTone} />
        )}
      </div>
    </Card>
  );
}
