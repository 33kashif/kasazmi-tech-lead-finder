import {
  BookmarkCheck,
  BookmarkPlus,
  Building2,
  ExternalLink,
  Globe,
  Mail,
  MapPin,
  Phone,
  Radar,
  ShieldAlert,
  X,
} from 'lucide-react';
import type { DiscoveredBusinessDetailResponse } from '../../types/discovery';
import { StatusBadge } from '../ui/StatusBadge';

interface BusinessDetailPanelProps {
  detail: DiscoveredBusinessDetailResponse | null;
  loading: boolean;
  error: string | null;
  saving: boolean;
  onClose: () => void;
  onSaveToCrm: (companyId: string) => void;
}

function formatDateTime(iso: string | null): string {
  if (!iso) return 'Not recorded';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function BusinessDetailPanel({
  detail,
  loading,
  error,
  saving,
  onClose,
  onSaveToCrm,
}: BusinessDetailPanelProps) {
  if (!detail && !loading && !error) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/75 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Business Details"
    >
      <div className="flex h-full w-full max-w-xl flex-col border-l border-slate-800 bg-slate-950 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2">
            <Building2 className="h-5 w-5 text-emerald-300" />
            <h2 className="text-base font-semibold text-white">Discovered Business Details</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            aria-label="Close details"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-6">
          {loading ? (
            <p className="text-sm text-slate-400">Loading business details...</p>
          ) : error ? (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
              {error}
            </div>
          ) : detail ? (
            <>
              <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge tone={detail.is_mock ? 'amber' : 'emerald'}>
                    {detail.is_mock ? 'MOCK DATA' : `${detail.data_status || 'REAL'} · Public Source`}
                  </StatusBadge>
                  {detail.saved_to_crm ? (
                    <StatusBadge tone="sky">Saved in CRM</StatusBadge>
                  ) : null}
                  {detail.industry ? <StatusBadge tone="slate">{detail.industry}</StatusBadge> : null}
                </div>
                <h3 className="mt-2.5 text-xl font-bold text-white">{detail.legal_name}</h3>
                <p className="mt-1 inline-flex items-center gap-1.5 text-xs text-slate-400">
                  <MapPin className="h-3.5 w-3.5" />
                  {detail.city}, {detail.country}
                </p>

                <div className="mt-4">
                  <button
                    type="button"
                    disabled={detail.saved_to_crm || saving}
                    onClick={() => onSaveToCrm(detail.id)}
                    className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                      detail.saved_to_crm
                        ? 'cursor-default bg-sky-500/15 text-sky-200 ring-1 ring-sky-500/30'
                        : 'bg-emerald-500 text-slate-950 hover:bg-emerald-400 disabled:opacity-60'
                    }`}
                  >
                    {detail.saved_to_crm ? (
                      <>
                        <BookmarkCheck className="h-4 w-4" />
                        Saved to CRM ({detail.crm_stage})
                      </>
                    ) : (
                      <>
                        <BookmarkPlus className="h-4 w-4" />
                        {saving ? 'Saving...' : 'Save to CRM'}
                      </>
                    )}
                  </button>
                </div>
              </div>

              {/* Public Contact & Location Details */}
              <section className="space-y-2.5 rounded-2xl border border-slate-800 bg-slate-900/50 p-4 text-xs">
                <h4 className="text-sm font-semibold text-white">Public Information</h4>
                <div className="flex items-start gap-2 text-slate-300">
                  <Globe className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                  <div>
                    <p className="text-slate-400">Website</p>
                    {detail.website_url ? (
                      <a
                        href={detail.website_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 break-all text-sky-300 hover:underline"
                      >
                        {detail.website_url}
                        <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                    ) : (
                      <p className="text-amber-300">{detail.website_status_label}</p>
                    )}
                  </div>
                </div>

                <div className="flex items-start gap-2 text-slate-300">
                  <Phone className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                  <div>
                    <p className="text-slate-400">Public Phone</p>
                    <p>{detail.public_phone ?? 'Not listed in available sources'}</p>
                  </div>
                </div>

                <div className="flex items-start gap-2 text-slate-300">
                  <Mail className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                  <div>
                    <p className="text-slate-400">Public Email</p>
                    <p>{detail.public_contact_email ?? 'Not found'}</p>
                  </div>
                </div>

                {detail.business_description ? (
                  <div className="border-t border-slate-800 pt-2.5 text-slate-300">
                    <p className="text-slate-400">Business Description (from source)</p>
                    <p className="mt-0.5 leading-relaxed">{detail.business_description}</p>
                  </div>
                ) : null}

                <div className="border-t border-slate-800 pt-2.5 text-slate-300">
                  <p className="text-slate-400">Address</p>
                  <p>{detail.full_address ?? 'Not listed in available sources'}</p>
                </div>

                <div className="grid grid-cols-2 gap-3 border-t border-slate-800 pt-2.5 text-slate-300">
                  <div>
                    <p className="text-slate-400">Coordinates</p>
                    <p className="font-mono">
                      {detail.latitude !== null && detail.longitude !== null
                        ? `${detail.latitude.toFixed(5)}, ${detail.longitude.toFixed(5)}`
                        : 'Unavailable'}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">First Discovered</p>
                    <p>{formatDateTime(detail.discovered_at)}</p>
                  </div>
                </div>
              </section>

              {/* Opportunity Fit Score (7-Factor Lead-Priority Breakdown) */}
              {detail.fit_score ? (
                <section className="rounded-2xl border border-emerald-500/25 bg-emerald-500/5 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="inline-flex items-center gap-2 text-sm font-semibold text-white">
                      <Radar className="h-4 w-4 text-emerald-300" />
                      Opportunity Fit Score
                    </h4>
                    <StatusBadge
                      tone={
                        detail.fit_score.total_score >= 65
                          ? 'emerald'
                          : detail.fit_score.total_score >= 40
                            ? 'amber'
                            : 'slate'
                      }
                    >
                      {detail.fit_score.total_score}/100 · {detail.fit_score.priority_label}
                    </StatusBadge>
                  </div>
                  <p className="mt-1 text-[11px] text-amber-200/90">{detail.fit_score.disclaimer}</p>
                  <div className="mt-3 space-y-2">
                    {detail.fit_score.buckets.map((b) => (
                      <div key={b.key} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-white">{b.label}</span>
                          <span className="font-semibold text-emerald-300">
                            {b.points}/{b.max_points} pts
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-400">{b.evidence}</p>
                      </div>
                    ))}
                  </div>
                </section>
              ) : null}

              {/* Opportunity Radar Status */}
              <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="inline-flex items-center gap-2 text-sm font-semibold text-white">
                    <Radar className="h-4 w-4 text-emerald-300" />
                    Opportunity Radar Status
                  </h4>
                  <StatusBadge tone={detail.has_unverified_signals ? 'amber' : 'slate'}>
                    Score: {detail.radar_score ?? 0}/100
                  </StatusBadge>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-300">
                  {detail.radar_summary ??
                    'No verified opportunity signals recorded yet. Missing OpenStreetMap tags never award automatic points.'}
                </p>
                {detail.radar_signals.length > 0 ? (
                  <ul className="mt-3 space-y-2">
                    {detail.radar_signals.map((sig) => (
                      <li
                        key={`${sig.signal_code}-${sig.source_url}`}
                        className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-white">{sig.title}</span>
                          <StatusBadge tone={sig.is_verified === false ? 'amber' : 'emerald'}>
                            {sig.is_verified === false
                              ? 'UNVERIFIED · 0 pts'
                              : `+${sig.effective_points} pts`}
                          </StatusBadge>
                        </div>
                        {sig.evidence_summary ? (
                          <p className="mt-1 text-[11px] text-slate-400">{sig.evidence_summary}</p>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </section>

              {/* Provenance & ODbL Attribution */}
              <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 text-xs">
                <h4 className="text-sm font-semibold text-white">Source &amp; Attribution</h4>
                {detail.osm_id ? (
                  <p className="mt-1.5 text-slate-400">
                    OSM Element ID: <code className="text-slate-200">{detail.osm_id}</code>
                  </p>
                ) : null}
                <ul className="mt-2 space-y-2">
                  {detail.sources.map((src) => (
                    <li key={src.id} className="rounded-lg bg-slate-950/60 p-2.5">
                      <p className="font-medium text-slate-200">{src.source_name}</p>
                      <a
                        href={src.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-0.5 inline-flex items-center gap-1 break-all text-sky-300 hover:underline"
                      >
                        {src.source_url}
                        <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                      {src.attribution_text ? (
                        <p className="mt-1 text-[11px] text-slate-400">{src.attribution_text}</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
                <p className="mt-3 flex items-start gap-1.5 text-[11px] text-amber-200/90">
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>
                    Missing OSM fields are never guessed or invented. Manual corrections are
                    protected from being overwritten by future scans.
                  </span>
                </p>
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
