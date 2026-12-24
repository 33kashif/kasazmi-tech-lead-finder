import { AlertTriangle, CheckCircle2, Copy, X } from 'lucide-react';
import type { DuplicatePairItem } from '../../types/radar';
import { StatusBadge } from '../ui/StatusBadge';

interface DuplicatesModalProps {
  open: boolean;
  pairs: DuplicatePairItem[];
  onClose: () => void;
  onInspectCompany: (companyId: string) => void;
}

export function DuplicatesModal({
  open,
  pairs,
  onClose,
  onInspectCompany,
}: DuplicatesModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Detected Duplicate Candidates"
    >
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <Copy className="h-5 w-5 text-amber-300" />
            <div>
              <h2 className="text-base font-semibold text-white">
                Duplicate Detection Review ({pairs.length})
              </h2>
              <p className="text-xs text-slate-400">
                Conservative matching flags likely duplicates without auto-merging unrelated companies.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            aria-label="Close duplicate review"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-6">
          {pairs.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-6 text-center">
              <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-400" />
              <p className="mt-2 text-sm font-medium text-white">No duplicate candidates found</p>
              <p className="mt-1 text-xs text-slate-400">
                All currently stored companies appear distinct by name, domain, phone, and identifiers.
              </p>
            </div>
          ) : (
            pairs.map((pair) => (
              <div
                key={`${pair.company_a_id}-${pair.company_b_id}`}
                className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-amber-300" />
                    <StatusBadge tone="amber">
                      {Math.round(pair.confidence * 100)}% Match
                    </StatusBadge>
                    <StatusBadge tone={pair.recommended_action === 'merge_candidate' ? 'rose' : 'sky'}>
                      {pair.recommended_action === 'merge_candidate'
                        ? 'Merge Candidate'
                        : 'Review Possible'}
                    </StatusBadge>
                    {pair.is_mock_pair ? <StatusBadge tone="slate">MOCK</StatusBadge> : null}
                  </div>
                  <span className="text-xs font-mono text-slate-400">{pair.match_type}</span>
                </div>

                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onInspectCompany(pair.company_a_id);
                    }}
                    className="rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-left text-sm font-medium text-white transition hover:border-emerald-500/50"
                  >
                    {pair.company_a_name}
                    <span className="block text-xs font-normal text-emerald-300">
                      Inspect breakdown →
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onInspectCompany(pair.company_b_id);
                    }}
                    className="rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-left text-sm font-medium text-white transition hover:border-emerald-500/50"
                  >
                    {pair.company_b_name}
                    <span className="block text-xs font-normal text-emerald-300">
                      Inspect breakdown →
                    </span>
                  </button>
                </div>

                <div className="mt-3">
                  <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
                    Why flagged
                  </p>
                  <ul className="mt-1.5 space-y-1 text-xs text-slate-200">
                    {pair.reasons.map((reason) => (
                      <li key={reason}>• {reason}</li>
                    ))}
                  </ul>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
