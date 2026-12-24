import type { PriorityTier } from '../../types/radar';

interface ScoreRingProps {
  score: number;
  tier: PriorityTier;
  size?: 'sm' | 'lg';
}

const TIER_STROKE: Record<PriorityTier, string> = {
  hot: 'stroke-rose-400',
  warm: 'stroke-amber-400',
  watch: 'stroke-sky-400',
};

const TIER_TEXT: Record<PriorityTier, string> = {
  hot: 'text-rose-200',
  warm: 'text-amber-200',
  watch: 'text-sky-200',
};

export function ScoreRing({ score, tier, size = 'sm' }: ScoreRingProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const dimensions = size === 'lg' ? 76 : 52;
  const strokeWidth = size === 'lg' ? 6 : 5;
  const radius = (dimensions - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - clamped / 100);

  return (
    <div
      className="relative inline-flex shrink-0 items-center justify-center"
      style={{ width: dimensions, height: dimensions }}
      aria-label={`Opportunity score ${clamped} out of 100`}
    >
      <svg width={dimensions} height={dimensions} className="-rotate-90">
        <circle
          cx={dimensions / 2}
          cy={dimensions / 2}
          r={radius}
          fill="none"
          strokeWidth={strokeWidth}
          className="stroke-slate-800"
        />
        <circle
          cx={dimensions / 2}
          cy={dimensions / 2}
          r={radius}
          fill="none"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          className={`transition-all duration-500 ${TIER_STROKE[tier]}`}
        />
      </svg>
      <span
        className={`absolute font-bold tabular-nums ${TIER_TEXT[tier]} ${
          size === 'lg' ? 'text-xl' : 'text-sm'
        }`}
      >
        {clamped}
      </span>
    </div>
  );
}
