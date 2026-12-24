import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  Radar,
  ShieldCheck,
  Smartphone,
} from 'lucide-react';
import { getAuditReportPdfUrl } from '../../lib/api';
import type { AuditDetailResponse, AuditSummaryItem } from '../../types/audit';
import { StatusBadge } from '../ui/StatusBadge';

interface AuditDetailViewProps {
  detail: AuditDetailResponse;
  history: AuditSummaryItem[];
  onBack: () => void;
  onOpenAudit: (auditId: string) => void;
}

function scoreColor(score: number | null): string {
  if (score === null) return 'text-slate-400';
  if (score >= 80) return 'text-emerald-300';
  if (score >= 55) return 'text-amber-300';
  return 'text-rose-300';
}

function issueTone(status?: string): 'rose' | 'amber' | 'slate' {
  if (status === 'confirmed_issue') return 'rose';
  if (status === 'potential_issue') return 'amber';
  return 'slate';
}

function checkTone(status: string): 'emerald' | 'rose' | 'amber' | 'slate' {
  if (status === 'passed') return 'emerald';
  if (status === 'confirmed_issue') return 'rose';
  if (status === 'potential_issue') return 'amber';
  return 'slate';
}

export function AuditDetailView({
  detail,
  history,
  onBack,
  onOpenAudit,
}: AuditDetailViewProps) {
  const issues = Array.isArray(detail.issues_json) ? detail.issues_json : [];
  const checks = detail.checks_summary_json ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Audits
        </button>

        <a
          href={getAuditReportPdfUrl(detail.id)}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
        >
          <Download className="h-4 w-4" />
          Download PDF Report
        </a>
      </div>

      {/* Header Overview */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={detail.is_mock ? 'amber' : 'emerald'}>
            {detail.is_mock ? 'MOCK RECORD' : 'REAL COMPANY'}
          </StatusBadge>
          <StatusBadge
            tone={
              detail.audit_status === 'completed'
                ? 'emerald'
                : detail.audit_status === 'partial'
                  ? 'amber'
                  : detail.audit_status === 'failed' || detail.audit_status === 'blocked'
                    ? 'rose'
                    : 'sky'
            }
          >
            {detail.audit_status.toUpperCase()}
          </StatusBadge>
          <StatusBadge tone="slate">{detail.audit_engine}</StatusBadge>
        </div>

        <h2 className="mt-3 text-2xl font-bold text-white">{detail.company_name}</h2>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
          <a
            href={detail.audited_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-sky-300 hover:underline"
          >
            {detail.audited_url}
            <ExternalLink className="h-3 w-3" />
          </a>
          <span>
            {detail.city}, {detail.country}
          </span>
          <span className="inline-flex items-center gap-1">
            <Clock className="h-3.5 w-3.5" />
            {new Date(detail.audited_at).toLocaleString()}
          </span>
          {detail.duration_ms !== null ? <span>Duration: {detail.duration_ms} ms</span> : null}
        </div>

        {detail.error_message ? (
          <div className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
            {detail.error_message}
          </div>
        ) : null}

        {/* Score Cards */}
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[
            ['Overall Health', detail.overall_health_score, 'Weighted available checks'],
            ['Performance', detail.performance_score, 'Lighthouse (N/A if unavailable)'],
            ['SEO Score', detail.seo_score, 'Metadata, H1, canonical, sitemap'],
            ['Mobile Usability', detail.mobile_score, 'Viewport & layout checks'],
            ['Best Practices', detail.best_practices_score, 'HTTPS, headers, broken links'],
          ].map(([label, val, hint]) => (
            <div
              key={String(label)}
              className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5"
            >
              <p className="text-[11px] font-medium text-slate-400">{label}</p>
              <p className={`mt-1 text-2xl font-bold tabular-nums ${scoreColor(val as number | null)}`}>
                {val !== null ? `${val}/100` : 'N/A'}
              </p>
              <p className="mt-0.5 text-[10px] text-slate-500">{hint}</p>
            </div>
          ))}
        </div>

        <div className="mt-4 flex flex-wrap gap-2 text-xs">
          <StatusBadge tone={detail.is_reachable ? 'emerald' : 'rose'}>
            HTTP: {detail.http_status ?? 'Unreachable'}
          </StatusBadge>
          <StatusBadge tone={detail.has_https ? 'emerald' : 'rose'}>
            HTTPS: {detail.has_https === null ? 'N/A' : detail.has_https ? 'Yes' : 'No'}
          </StatusBadge>
          <StatusBadge tone={detail.ssl_valid ? 'emerald' : detail.ssl_valid === false ? 'rose' : 'slate'}>
            SSL: {detail.ssl_valid === null ? 'Not Checked' : detail.ssl_valid ? 'Valid' : 'Invalid'}
          </StatusBadge>
          <StatusBadge tone={detail.mobile_friendly ? 'emerald' : detail.mobile_friendly === false ? 'amber' : 'slate'}>
            <Smartphone className="h-3 w-3" />
            Mobile: {detail.mobile_friendly === null ? 'N/A' : detail.mobile_friendly ? 'Friendly' : 'Needs Work'}
          </StatusBadge>
          <StatusBadge tone={detail.broken_links_count > 0 ? 'rose' : 'emerald'}>
            Broken Links: {detail.broken_links_count}
          </StatusBadge>
          {detail.response_time_ms !== null ? (
            <StatusBadge tone="slate">TTFB/GET: {detail.response_time_ms} ms</StatusBadge>
          ) : null}
          {detail.redirect_count > 0 ? (
            <StatusBadge tone="slate">Redirects: {detail.redirect_count}</StatusBadge>
          ) : null}
        </div>
      </section>

      {/* Check Coverage */}
      {checks.length > 0 ? (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="inline-flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-emerald-300" />
            Check Coverage (Confirmed vs Not Completed)
          </h3>
          <div className="mt-3 grid gap-2.5 md:grid-cols-2">
            {checks.map((chk) => (
              <div
                key={chk.check}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-slate-200">{chk.check}</span>
                  <StatusBadge tone={checkTone(chk.status)}>
                    {chk.status.replace('_', ' ')}
                  </StatusBadge>
                </div>
                <p className="mt-1 text-[11px] text-slate-400">{chk.detail}</p>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Findings & Evidence */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <h3 className="inline-flex items-center gap-2 text-sm font-semibold text-white">
          <AlertTriangle className="h-4 w-4 text-amber-300" />
          Identified Issues &amp; Evidence ({issues.length})
        </h3>
        {issues.length === 0 ? (
          <div className="mt-3 flex items-center gap-2 text-sm text-emerald-300">
            <CheckCircle2 className="h-4 w-4" />
            No issues identified in the completed checks.
          </div>
        ) : (
          <div className="mt-3 space-y-2.5">
            {issues.map((issue, idx) => (
              <div
                key={`${issue.code ?? idx}-${idx}`}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-white">
                    {issue.title ?? issue.label ?? issue.code ?? 'Finding'}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {issue.severity ? (
                      <StatusBadge tone={issue.severity === 'high' ? 'rose' : issue.severity === 'medium' ? 'amber' : 'slate'}>
                        {issue.severity.toUpperCase()}
                      </StatusBadge>
                    ) : null}
                    <StatusBadge tone={issueTone(issue.status)}>
                      {String(issue.status ?? 'finding').replace('_', ' ')}
                    </StatusBadge>
                  </div>
                </div>
                {issue.evidence ? (
                  <p className="mt-1.5 text-slate-300">
                    <strong>Evidence:</strong> {issue.evidence}
                  </p>
                ) : null}
                {issue.recommendation ? (
                  <p className="mt-1 text-emerald-300">
                    <strong>Recommendation:</strong> {issue.recommendation}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Opportunity Radar Integration */}
      <section className="rounded-2xl border border-emerald-500/25 bg-emerald-500/5 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="inline-flex items-center gap-2 text-sm font-semibold text-white">
            <Radar className="h-4 w-4 text-emerald-300" />
            Opportunity Radar Impact
          </h3>
          <StatusBadge tone="emerald">
            Radar Score: {detail.radar_score ?? 0}/100 ({(detail.radar_tier ?? 'watch').toUpperCase()})
          </StatusBadge>
        </div>
        {detail.radar_signals_created.length === 0 ? (
          <p className="mt-2 text-xs text-slate-300">
            No verified audit signals added points to Opportunity Radar (only confirmed issues
            matching scoring rules contribute points).
          </p>
        ) : (
          <ul className="mt-3 space-y-2 text-xs">
            {detail.radar_signals_created.map((sig) => (
              <li
                key={sig.signal_code}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-500/20 bg-slate-950/60 px-3 py-2"
              >
                <div>
                  <p className="font-medium text-white">{sig.title}</p>
                  <p className="text-[11px] text-slate-400">{sig.evidence_summary}</p>
                </div>
                <span className="font-mono text-emerald-300">
                  {sig.base_points} base × {sig.confidence} conf
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Audit History */}
      {history.length > 1 ? (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="text-sm font-semibold text-white">
            Historical Audits ({history.length})
          </h3>
          <div className="mt-3 space-y-2">
            {history.map((h) => (
              <button
                key={h.id}
                type="button"
                onClick={() => onOpenAudit(h.id)}
                className={`flex w-full items-center justify-between rounded-xl border px-3.5 py-2.5 text-left text-xs transition ${
                  h.id === detail.id
                    ? 'border-emerald-500/50 bg-emerald-500/10'
                    : 'border-slate-800 bg-slate-950/50 hover:border-slate-700'
                }`}
              >
                <span className="text-slate-200">
                  {new Date(h.audited_at).toLocaleString()} · {h.audit_status.toUpperCase()}
                </span>
                <span className={`font-mono font-semibold ${scoreColor(h.overall_health_score)}`}>
                  {h.overall_health_score !== null ? `${h.overall_health_score}/100` : 'N/A'}
                </span>
              </button>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
