import type { ReactNode } from 'react';

interface StatusBadgeProps {
  tone: 'emerald' | 'sky' | 'amber' | 'slate' | 'rose';
  children: ReactNode;
}

const TONE_CLASSES: Record<StatusBadgeProps['tone'], string> = {
  emerald: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30',
  sky: 'bg-sky-500/15 text-sky-300 ring-sky-500/30',
  amber: 'bg-amber-500/15 text-amber-300 ring-amber-500/30',
  slate: 'bg-slate-500/15 text-slate-300 ring-slate-500/30',
  rose: 'bg-rose-500/15 text-rose-300 ring-rose-500/30',
};

export function StatusBadge({ tone, children }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}
