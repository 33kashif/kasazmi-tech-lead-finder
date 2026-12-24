import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  KeyRound,
  PlugZap,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { fetchProvidersStatus, probeProvider } from '../lib/api';
import type { ProviderStatusItem } from '../types/providers';
import { StatusBadge } from '../components/ui/StatusBadge';

function formatDt(value: string | null): string {
  if (!value) return 'Never';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
}

export function ProvidersPage() {
  const [providers, setProviders] = useState<ProviderStatusItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [testingKey, setTestingKey] = useState<string | null>(null);
  const [probeMessage, setProbeMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchProvidersStatus();
      setProviders(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load provider statuses.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleProbe = async (key: string) => {
    setTestingKey(key);
    setProbeMessage(null);
    setError(null);
    try {
      const res = await probeProvider(key);
      setProbeMessage(`${res.provider_key}: ${res.message}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Probe failed.');
    } finally {
      setTestingKey(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-emerald-500/25 bg-emerald-500/5 p-4 text-xs text-emerald-100">
        <div className="flex items-start gap-2.5">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
          <div>
            <p className="font-semibold text-emerald-200">
              Real Data Provider Status · Zero Exposed API Keys
            </p>
            <p className="mt-0.5 text-emerald-100/80">
              API keys live exclusively inside your local <code>backend/.env</code> file — never in
              browser code or Git. Failed live requests never silently fall back to mock data.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-500/20"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {probeMessage ? (
        <div className="rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-100">
          {probeMessage}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        {providers.map((p) => (
          <section
            key={p.provider_key}
            className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/65 p-5"
          >
            <div>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <PlugZap className="h-4 w-4 text-emerald-300" />
                  <h2 className="text-sm font-semibold text-white">{p.display_name}</h2>
                </div>
                <StatusBadge tone={p.connected ? 'emerald' : 'rose'}>
                  {p.connected ? (
                    <>
                      <CheckCircle2 className="h-3 w-3" /> Connected
                    </>
                  ) : (
                    <>
                      <XCircle className="h-3 w-3" /> Disconnected
                    </>
                  )}
                </StatusBadge>
              </div>

              <div className="mt-2 flex flex-wrap gap-1.5">
                {p.requires_api_key ? (
                  <StatusBadge tone="amber">
                    <KeyRound className="h-3 w-3" /> Optional API Key (backend/.env)
                  </StatusBadge>
                ) : (
                  <StatusBadge tone="sky">No API Key Required</StatusBadge>
                )}
                {p.last_http_status ? (
                  <StatusBadge tone={p.last_http_status < 400 ? 'emerald' : 'rose'}>
                    Last HTTP {p.last_http_status}
                  </StatusBadge>
                ) : null}
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
                <div>
                  <p className="text-slate-500">Records Retrieved</p>
                  <p className="mt-0.5 text-lg font-bold text-white">{p.records_retrieved_total}</p>
                </div>
                <div>
                  <p className="text-slate-500">Requests Made</p>
                  <p className="mt-0.5 text-lg font-bold text-white">{p.requests_made_total}</p>
                </div>
                <div className="col-span-2 border-t border-slate-800 pt-2">
                  <p className="text-slate-500">Last Successful Request</p>
                  <p className="mt-0.5 text-slate-200">{formatDt(p.last_success_at)}</p>
                </div>
              </div>

              {p.api_usage_note ? (
                <p className="mt-3 text-xs text-slate-300">
                  <strong>Usage / Limits:</strong> {p.api_usage_note}
                </p>
              ) : null}

              {p.last_error_message ? (
                <div className="mt-2.5 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-200">
                  <strong>Last Error ({formatDt(p.last_error_at)}):</strong> {p.last_error_message}
                </div>
              ) : null}

              {p.fix_hint ? (
                <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
                  <strong>How to configure / fix:</strong> {p.fix_hint}
                </p>
              ) : null}
            </div>

            <div className="mt-4 pt-3 border-t border-slate-800">
              <button
                type="button"
                disabled={testingKey === p.provider_key}
                onClick={() => void handleProbe(p.provider_key)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${testingKey === p.provider_key ? 'animate-spin' : ''}`} />
                {testingKey === p.provider_key ? 'Checking…' : 'Check Connection'}
              </button>
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
