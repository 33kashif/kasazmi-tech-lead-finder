import { CheckCircle2, RefreshCw, ServerCrash } from 'lucide-react';
import type { HealthResponse } from '../../types/system';
import { API_BASE_URL } from '../../lib/api';
import { StatusBadge } from '../ui/StatusBadge';

interface BackendStatusCardProps {
  health: HealthResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function BackendStatusCard({ health, loading, error, onRetry }: BackendStatusCardProps) {
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg shadow-black/20">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <div
            className={`mt-0.5 flex h-10 w-10 items-center justify-center rounded-xl ring-1 ${
              health
                ? 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30'
                : error
                  ? 'bg-rose-500/15 text-rose-300 ring-rose-500/30'
                  : 'bg-sky-500/15 text-sky-300 ring-sky-500/30'
            }`}
          >
            {health ? (
              <CheckCircle2 className="h-5 w-5" />
            ) : error ? (
              <ServerCrash className="h-5 w-5" />
            ) : (
              <RefreshCw className="h-5 w-5 animate-spin" />
            )}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-white">FastAPI Backend Connection</h2>
              {health ? (
                <StatusBadge tone="emerald">Connected</StatusBadge>
              ) : error ? (
                <StatusBadge tone="rose">Offline</StatusBadge>
              ) : (
                <StatusBadge tone="sky">Checking...</StatusBadge>
              )}
            </div>
            <p className="mt-1 text-sm text-slate-400">
              {health
                ? health.message
                : error
                  ? `Could not reach ${API_BASE_URL}/health. Make sure FastAPI is running on port 8000.`
                  : `Checking ${API_BASE_URL}/health...`}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onRetry}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Re-check
        </button>
      </div>

      {health ? (
        <dl className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3">
            <dt className="text-xs text-slate-400">Version &amp; Phase</dt>
            <dd className="mt-1 text-sm font-medium text-white">
              v{health.version} · Phase {health.phase}
            </dd>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3">
            <dt className="text-xs text-slate-400">Data Mode</dt>
            <dd className="mt-1 text-sm font-medium uppercase text-amber-300">
              {health.data_mode}
            </dd>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3">
            <dt className="text-xs text-slate-400">Database Engine</dt>
            <dd className="mt-1 text-sm font-medium text-slate-100">{health.database_status}</dd>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3">
            <dt className="text-xs text-slate-400">Intelligence Engine</dt>
            <dd className="mt-1 text-sm font-medium text-slate-100">{health.ai_engine}</dd>
          </div>
        </dl>
      ) : null}
    </section>
  );
}
