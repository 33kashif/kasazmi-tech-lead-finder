import {
  ArrowLeft,
  Calendar,
  ExternalLink,
  MapPin,
  Radar,
  ShieldCheck,
} from 'lucide-react';
import type { PublicOpportunityDetailResponse } from '../../types/opportunities';
import { StatusBadge } from '../ui/StatusBadge';

interface OpportunityEvidenceViewProps {
  detail: PublicOpportunityDetailResponse;
  onBack: () => void;
}

function verificationTone(status: string): 'emerald' | 'amber' | 'rose' | 'slate' {
  if (status === 'confirmed_evidence') return 'emerald';
  if (status === 'inferred_opportunity') return 'amber';
  if (status === 'expired') return 'slate';
  return 'slate';
}

export function OpportunityEvidenceView({ detail, onBack }: OpportunityEvidenceViewProps) {
  return (
    <div className="space-y-5">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Public Opportunities
      </button>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={detail.is_mock ? 'amber' : 'emerald'}>
            {detail.is_mock ? 'MOCK' : 'REAL · PUBLIC SOURCE'}
          </StatusBadge>
          <StatusBadge tone="sky">{detail.opportunity_label}</StatusBadge>
          <StatusBadge tone={verificationTone(detail.verification_status)}>
            {detail.verification_status.replace('_', ' ').toUpperCase()}
          </StatusBadge>
          <StatusBadge tone={detail.confidence_level === 'high' ? 'emerald' : detail.confidence_level === 'medium' ? 'amber' : 'slate'}>
            Confidence: {detail.confidence_level.toUpperCase()} ({Math.round(detail.confidence_score * 100)}%)
          </StatusBadge>
        </div>

        <h2 className="mt-3 text-2xl font-bold text-white">{detail.company_name}</h2>
        <p className="mt-1 text-base text-slate-200">{detail.title}</p>

        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5" />
            {detail.city || 'Unspecified'}, {detail.country || 'International'}
          </span>
          <span className="inline-flex items-center gap-1">
            <Calendar className="h-3.5 w-3.5" />
            Published:{' '}
            {detail.published_at ? new Date(detail.published_at).toLocaleDateString() : 'Not listed'}
          </span>
          <span>
            Discovered: {new Date(detail.discovered_at).toLocaleDateString()}
          </span>
          <span>Source: {detail.source_name}</span>
        </div>

        <div className="mt-4">
          <a
            href={detail.source_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 rounded-xl bg-sky-500/20 px-4 py-2 text-xs font-semibold text-sky-200 ring-1 ring-sky-500/40 hover:bg-sky-500/30"
          >
            Open Original Source ({detail.source_name})
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </section>

      {/* Evidence Excerpt & Classification */}
      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="text-sm font-semibold text-white">Evidence Excerpt</h3>
          <p className="mt-2 rounded-xl bg-slate-950/70 p-3.5 text-xs leading-relaxed text-slate-300">
            {detail.evidence_excerpt || 'No excerpt text provided by source.'}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="inline-flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-emerald-300" />
            Why Classified as {detail.opportunity_label}
          </h3>
          <p className="mt-2 text-xs leading-relaxed text-slate-300">
            {detail.classification_reason}
          </p>
        </div>
      </section>

      {/* Opportunity Radar Integration */}
      <section className="rounded-2xl border border-emerald-500/25 bg-emerald-500/5 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="inline-flex items-center gap-2 text-sm font-semibold text-white">
            <Radar className="h-4 w-4 text-emerald-300" />
            Opportunity Radar Score Impact
          </h3>
          <div className="flex items-center gap-2">
            <StatusBadge tone={detail.contributes_to_score && !detail.radar_signal_expired ? 'emerald' : 'slate'}>
              {detail.contributes_to_score && !detail.radar_signal_expired
                ? `+${detail.radar_signal_points} pts`
                : '0 pts (excluded / expired / non-digital)'}
            </StatusBadge>
            <StatusBadge tone="sky">
              Company Radar: {detail.radar_score ?? 0}/100 ({(detail.radar_tier ?? 'watch').toUpperCase()})
            </StatusBadge>
          </div>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-300">
          {detail.radar_summary ||
            'Company has no verified Opportunity Radar score yet. Ordinary business expansion without digital-service evidence never adds points.'}
        </p>
      </section>
    </div>
  );
}
