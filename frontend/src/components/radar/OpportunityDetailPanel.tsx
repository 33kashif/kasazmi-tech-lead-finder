import { useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Building2,
  Calendar,
  ExternalLink,
  Globe,
  Link2,
  MapPin,
  Phone,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import type { RadarOpportunityDetailResponse } from '../../types/radar';
import { AiInsightModal } from '../ai/AiInsightModal';
import { StatusBadge } from '../ui/StatusBadge';
import { ScoreRing } from './ScoreRing';

interface OpportunityDetailPanelProps {
  detail: RadarOpportunityDetailResponse | null;
  loading: boolean;
  error: string | null;
  onClose: () => void;
}

const CATEGORY_ORDER = [
  'hiring_dev',
  'no_website',
  'outdated_website',
  'newly_established',
  'growth_signal',
];

function tierTone(tier: 'hot' | 'warm' | 'watch'): 'rose' | 'amber' | 'sky' {
  if (tier === 'hot') return 'rose';
  if (tier === 'warm') return 'amber';
  return 'sky';
}

export function OpportunityDetailPanel({
  detail,
  loading,
  error,
  onClose,
}: OpportunityDetailPanelProps) {
  const [aiMode, setAiMode] = useState<'analyze' | 'explain' | null>(null);
  if (!detail && !loading && !error) return null;

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-slate-950/75 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Opportunity Score Breakdown"
    >
      <div className="flex h-full w-full max-w-2xl flex-col border-l border-slate-800 bg-slate-950 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2">
            <Building2 className="h-5 w-5 text-emerald-300" />
            <h2 className="text-base font-semibold text-white">Scoring Breakdown &amp; Details</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            aria-label="Close detail panel"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          {loading ? (
            <p className="text-sm text-slate-400">Loading transparent scoring breakdown...</p>
          ) : error ? (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
              {error}
            </div>
          ) : detail ? (
            <>
              {detail.is_mock ? (
                <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs text-amber-200">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <p>
                    <strong>MOCK TEST RECORD:</strong> This is a fictional company created for
                    Phase 3 Opportunity Radar testing only. URLs use reserved{' '}
                    <code className="text-amber-100">.example</code> domains and do not represent a
                    real business.
                  </p>
                </div>
              ) : null}

              {/* Header Card */}
              <div className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge tone={tierTone(detail.priority_tier)}>
                      {detail.priority_tier.toUpperCase()} TIER
                    </StatusBadge>
                    {detail.is_mock ? <StatusBadge tone="amber">MOCK</StatusBadge> : null}
                    <StatusBadge tone="slate">{detail.scoring_version}</StatusBadge>
                  </div>
                  <h3 className="mt-2.5 text-xl font-bold text-white">{detail.legal_name}</h3>
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
                    {detail.industry ? <span>{detail.industry}</span> : null}
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-3.5 w-3.5" />
                      {detail.city}, {detail.country}
                    </span>
                    {detail.incorporated_date ? (
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="h-3.5 w-3.5" />
                        Founded {detail.incorporated_date}
                      </span>
                    ) : null}
                  </div>
                </div>
                <ScoreRing score={detail.total_score} tier={detail.priority_tier} size="lg" />
              </div>

              {/* Duplicate Warning */}
              {detail.duplicate_warnings.length > 0 ? (
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4">
                  <div className="flex items-center gap-2 text-sm font-medium text-amber-200">
                    <AlertTriangle className="h-4 w-4" />
                    Potential Duplicate Detected
                  </div>
                  {detail.duplicate_warnings.map((dup) => {
                    const otherName =
                      dup.company_a_id === detail.company_id
                        ? dup.company_b_name
                        : dup.company_a_name;
                    return (
                      <div key={`${dup.company_a_id}-${dup.company_b_id}`} className="mt-2 text-xs text-amber-100/90">
                        <p className="font-medium">
                          Possible match with <strong>{otherName}</strong> (
                          {Math.round(dup.confidence * 100)}% confidence · {dup.match_type})
                        </p>
                        <ul className="mt-1 space-y-0.5 text-amber-100/80">
                          {dup.reasons.map((r) => (
                            <li key={r}>• {r}</li>
                          ))}
                        </ul>
                      </div>
                    );
                  })}
                </div>
              ) : null}

              {/* Deterministic Summary */}
              <div className="rounded-2xl border border-emerald-500/25 bg-emerald-500/5 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
                  <Sparkles className="h-3.5 w-3.5" />
                  Deterministic Analysis ({detail.analysis_engine})
                </div>
                <p className="mt-2 text-sm leading-relaxed text-slate-200">{detail.summary_text}</p>
                {detail.recommended_service ? (
                  <p className="mt-2 text-xs text-emerald-200">
                    <strong>Recommended Service:</strong> {detail.recommended_service}
                  </p>
                ) : null}
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setAiMode('explain')}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-500/25"
                  >
                    <Bot className="h-3.5 w-3.5" /> Explain Opportunity (AI)
                  </button>
                  <button
                    type="button"
                    onClick={() => setAiMode('analyze')}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-sky-500/25"
                  >
                    <Sparkles className="h-3.5 w-3.5" /> Analyze Company (AI)
                  </button>
                </div>
              </div>

              {/* Category Caps Breakdown */}
              <section className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-semibold text-white">Category Score Breakdown</h4>
                  <span className="text-xs text-slate-400">
                    Raw capped sum: <strong className="text-slate-200">{detail.raw_capped_sum}</strong>{' '}
                    → Clamped: <strong className="text-white">{detail.total_score}/100</strong>
                  </span>
                </div>
                <p className="rounded-lg bg-slate-900/70 px-3 py-2 font-mono text-[11px] text-slate-400">
                  {detail.formula ||
                    'effective_points = base_points * confidence * freshness_factor'}
                </p>

                <div className="space-y-2.5">
                  {CATEGORY_ORDER.filter((key) => detail.categories[key]).map((key) => {
                    const cat = detail.categories[key];
                    const pct = cat.cap > 0 ? Math.min(100, (cat.points / cat.cap) * 100) : 0;
                    return (
                      <div
                        key={key}
                        className="rounded-xl border border-slate-800 bg-slate-900/60 p-3"
                      >
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <span className="font-medium text-slate-200">{cat.label}</span>
                          <span className="font-mono text-slate-300">
                            {cat.points} / {cat.cap} pts
                            {cat.capped_out ? ' (capped)' : ''}
                          </span>
                        </div>
                        <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
                          <div
                            className="h-full rounded-full bg-emerald-400 transition-all"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* Individual Signal Math */}
              <section className="space-y-3">
                <h4 className="text-sm font-semibold text-white">
                  Signal Evidence &amp; Freshness Math ({detail.signals.length})
                </h4>
                {detail.signals.length === 0 ? (
                  <p className="text-xs text-slate-400">No signals recorded for this company.</p>
                ) : (
                  <div className="space-y-2.5">
                    {detail.signals.map((sig) => (
                      <div
                        key={`${sig.signal_code}-${sig.source_url}`}
                        className={`rounded-xl border p-3.5 ${
                          sig.expired
                            ? 'border-slate-800 bg-slate-950/60 opacity-75'
                            : 'border-slate-800 bg-slate-900/60'
                        }`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-medium text-white">{sig.title}</span>
                              {sig.expired ? (
                                <StatusBadge tone="slate">Expired</StatusBadge>
                              ) : sig.is_verified === false ? (
                                <StatusBadge tone="amber">Unverified</StatusBadge>
                              ) : null}
                            </div>
                            <p className="mt-1 text-xs text-slate-400">{sig.evidence_summary}</p>
                          </div>
                          <span className="shrink-0 font-mono text-xs font-semibold text-emerald-300">
                            {sig.is_verified === false ? '0 pts' : `+${sig.effective_points} pts`}
                          </span>
                        </div>
                        <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] text-slate-400">
                          <span>
                            {sig.base_points} base × {sig.confidence} conf × {sig.freshness_factor}{' '}
                            fresh
                          </span>
                          <span>Age: {sig.age_days}d</span>
                        </div>
                        <p className="mt-1.5 inline-flex max-w-full items-center gap-1 truncate text-[11px] text-sky-300/90">
                          <Link2 className="h-3 w-3 shrink-0" />
                          <span className="truncate">{sig.source_url}</span>
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Website Audit Snapshot */}
              {detail.latest_audit ? (
                <section className="space-y-3">
                  <h4 className="text-sm font-semibold text-white">
                    Website Audit Snapshot ({detail.latest_audit.audit_engine.toUpperCase()})
                  </h4>
                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                    {[
                      ['Performance', detail.latest_audit.performance_score],
                      ['SEO', detail.latest_audit.seo_score],
                      ['Accessibility', detail.latest_audit.accessibility_score],
                      ['Best Practices', detail.latest_audit.best_practices_score],
                    ].map(([label, val]) => (
                      <div
                        key={String(label)}
                        className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-center"
                      >
                        <p className="text-[11px] text-slate-400">{label}</p>
                        <p className="mt-1 text-lg font-bold text-white">
                          {val !== null ? val : '—'}
                        </p>
                      </div>
                    ))}
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs">
                    <StatusBadge tone={detail.latest_audit.has_https ? 'emerald' : 'rose'}>
                      HTTPS: {detail.latest_audit.has_https ? 'Yes' : 'No'}
                    </StatusBadge>
                    <StatusBadge tone={detail.latest_audit.ssl_valid ? 'emerald' : 'rose'}>
                      SSL: {detail.latest_audit.ssl_valid ? 'Valid' : 'Invalid'}
                    </StatusBadge>
                    <StatusBadge tone={detail.latest_audit.mobile_friendly ? 'emerald' : 'amber'}>
                      Mobile: {detail.latest_audit.mobile_friendly ? 'Friendly' : 'Issues'}
                    </StatusBadge>
                    <StatusBadge
                      tone={detail.latest_audit.broken_links_count > 0 ? 'rose' : 'emerald'}
                    >
                      Broken Links: {detail.latest_audit.broken_links_count}
                    </StatusBadge>
                  </div>
                </section>
              ) : null}

              {/* Company Profile & Sources */}
              <section className="space-y-2 rounded-2xl border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-300">
                <h4 className="text-sm font-semibold text-white">Company Record &amp; Sources</h4>
                <p className="inline-flex items-center gap-1.5">
                  <Globe className="h-3.5 w-3.5 text-slate-400" />
                  {detail.website_url ? (
                    <span className="font-mono text-sky-300">{detail.website_url}</span>
                  ) : (
                    <span className="text-amber-300">
                      No official website found in checked mock sources
                    </span>
                  )}
                </p>
                {detail.full_address ? <p>Address: {detail.full_address}</p> : null}
                {detail.public_phone ? (
                  <p className="inline-flex items-center gap-1.5">
                    <Phone className="h-3.5 w-3.5 text-slate-400" />
                    {detail.public_phone}
                  </p>
                ) : null}
                {detail.notes ? <p className="text-slate-400">Notes: {detail.notes}</p> : null}

                <div className="mt-3 border-t border-slate-800 pt-3">
                  <p className="font-medium text-slate-200">Saved Sources ({detail.sources.length})</p>
                  <ul className="mt-1.5 space-y-1.5">
                    {detail.sources.map((src) => (
                      <li key={src.id} className="text-[11px] text-slate-400">
                        <span className="inline-flex items-center gap-1 text-slate-200">
                          <ExternalLink className="h-3 w-3" />
                          {src.source_name} ({src.source_type})
                        </span>
                        <span className="block font-mono text-sky-300/80">{src.source_url}</span>
                        {src.attribution_text ? (
                          <span className="block text-amber-300/80">{src.attribution_text}</span>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </div>
              </section>
            </>
          ) : null}
        </div>
      </div>
      {detail && aiMode ? (
        <AiInsightModal
          companyId={detail.company_id}
          companyName={detail.legal_name}
          mode={aiMode}
          onClose={() => setAiMode(null)}
        />
      ) : null}
    </div>
  );
}
