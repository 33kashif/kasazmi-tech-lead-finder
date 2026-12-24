import { useCallback, useEffect, useState } from 'react';
import {
  Download,
  ExternalLink,
  RefreshCw,
  Search,
  SearchCheck,
  ShieldCheck,
} from 'lucide-react';
import { AuditDetailView } from '../components/audit/AuditDetailView';
import { StatusBadge } from '../components/ui/StatusBadge';
import {
  fetchAuditDetail,
  fetchAudits,
  fetchAuditStatus,
  fetchCompaniesForAudit,
  fetchCompanyAuditHistory,
  getAuditReportPdfUrl,
  startWebsiteAudit,
} from '../lib/api';
import type {
  AuditDetailResponse,
  AuditFilterCategory,
  AuditListResponse,
  AuditSummaryItem,
  CompanyPickerItem,
} from '../types/audit';
import type { DataFilter } from '../types/discovery';

function healthTone(score: number | null, status: string): 'emerald' | 'amber' | 'rose' | 'slate' | 'sky' {
  if (status === 'queued' || status === 'running') return 'sky';
  if (status === 'failed' || status === 'blocked' || score === null) return 'slate';
  if (score >= 80) return 'emerald';
  if (score >= 55) return 'amber';
  return 'rose';
}

export function AuditsPage() {
  const [companies, setCompanies] = useState<CompanyPickerItem[]>([]);
  const [selectedCompanyId, setSelectedCompanyId] = useState('');
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [starting, setStarting] = useState(false);

  const [listData, setListData] = useState<AuditListResponse | null>(null);
  const [filterCat, setFilterCat] = useState<AuditFilterCategory>('all');
  const [dataType, setDataType] = useState<DataFilter>('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Active background polling ID
  const [pollingId, setPollingId] = useState<string | null>(null);

  // Detail view
  const [detail, setDetail] = useState<AuditDetailResponse | null>(null);
  const [history, setHistory] = useState<AuditSummaryItem[]>([]);

  const loadCompanies = useCallback(async (signal?: AbortSignal) => {
    try {
      const items = await fetchCompaniesForAudit(undefined, signal);
      setCompanies(items);
      if (!selectedCompanyId && items.length > 0) {
        const firstWithSite = items.find((c) => c.website_url) ?? items[0];
        setSelectedCompanyId(firstWithSite.id);
        setWebsiteUrl(firstWithSite.website_url ?? '');
      }
    } catch {
      // Non-fatal if company list temporarily unreachable.
    }
  }, [selectedCompanyId]);

  const loadAudits = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      try {
        const res = await fetchAudits(
          { filter: filterCat, search, data_type: dataType },
          signal,
        );
        setListData(res);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load website audits.');
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [filterCat, search, dataType],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadCompanies(controller.signal);
    return () => controller.abort();
  }, [loadCompanies]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void loadAudits(controller.signal), 150);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadAudits]);

  // Poll active background audit cleanly until finished.
  useEffect(() => {
    if (!pollingId) return;
    let cancelled = false;
    const interval = window.setInterval(async () => {
      try {
        const st = await fetchAuditStatus(pollingId);
        if (cancelled) return;
        if (st.audit_status !== 'queued' && st.audit_status !== 'running') {
          setPollingId(null);
          setNotice(
            `Audit finished (${st.audit_status.toUpperCase()})` +
              (st.overall_health_score !== null ? ` — Health ${st.overall_health_score}/100.` : '.'),
          );
          await loadAudits();
        }
      } catch {
        setPollingId(null);
      }
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [pollingId, loadAudits]);

  const handleStartAudit = async () => {
    if (!selectedCompanyId) return;
    setStarting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await startWebsiteAudit(selectedCompanyId, websiteUrl.trim());
      setNotice(`Audit queued (${res.id.slice(0, 8)}). Running SSRF-safe checks in background...`);
      setPollingId(res.id);
      await loadAudits();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start audit.');
    } finally {
      setStarting(false);
    }
  };

  const handleOpenAudit = async (auditId: string) => {
    setError(null);
    try {
      const d = await fetchAuditDetail(auditId);
      const h = await fetchCompanyAuditHistory(d.company_id);
      setDetail(d);
      setHistory(h.audits);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load audit report.');
    }
  };

  if (detail) {
    return (
      <AuditDetailView
        detail={detail}
        history={history}
        onBack={() => setDetail(null)}
        onOpenAudit={(id) => void handleOpenAudit(id)}
      />
    );
  }

  const stats = listData?.stats;

  return (
    <div className="space-y-5">
      {/* Safety Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-100">
        <div className="flex items-start gap-2.5">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
          <p>
            <strong>SSRF-Safe Public Auditing:</strong> Audits only publicly accessible{' '}
            <code>http/https</code> sites permitted by <code>robots.txt</code>. Blocks private IPs,
            localhost, unsafe redirects, and executable downloads. Missing Lighthouse measurements
            stay <strong>N/A</strong> (never counted as zero).
          </p>
        </div>
        {pollingId ? (
          <StatusBadge tone="sky">
            <RefreshCw className="h-3 w-3 animate-spin" />
            Audit Running...
          </StatusBadge>
        ) : null}
      </div>

      {/* Start Audit Form */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="inline-flex items-center gap-2 text-base font-semibold text-white">
          <SearchCheck className="h-4 w-4 text-emerald-300" />
          Run Website Audit
        </h2>
        <div className="mt-3 grid gap-3 md:grid-cols-12">
          <label className="space-y-1 text-xs text-slate-400 md:col-span-5">
            <span>Select Company</span>
            <select
              value={selectedCompanyId}
              onChange={(e) => {
                const id = e.target.value;
                setSelectedCompanyId(id);
                const found = companies.find((c) => c.id === id);
                setWebsiteUrl(found?.website_url ?? '');
              }}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.legal_name} ({c.is_mock ? 'MOCK' : 'REAL'} · {c.city})
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs text-slate-400 md:col-span-5">
            <span>Website URL (public http:// or https://)</span>
            <input
              type="url"
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              placeholder="https://company-website.com"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500"
            />
          </label>
          <div className="flex items-end md:col-span-2">
            <button
              type="button"
              disabled={starting || !selectedCompanyId || !websiteUrl.trim()}
              onClick={() => void handleStartAudit()}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              <SearchCheck className="h-4 w-4" />
              {starting ? 'Starting...' : 'Start Audit'}
            </button>
          </div>
        </div>
      </section>

      {notice ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200">
          {notice}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      {/* Health Filter Cards */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {(
          [
            ['all', 'All Audits', stats?.total ?? 0, 'emerald'],
            ['healthy', 'Healthy (80+)', stats?.healthy ?? 0, 'emerald'],
            ['needs_improvement', 'Needs Improvement', stats?.needs_improvement ?? 0, 'amber'],
            ['critical', 'Critical Issues', stats?.critical ?? 0, 'rose'],
            ['not_completed', 'Not Completed', stats?.not_completed ?? 0, 'slate'],
          ] as const
        ).map(([key, label, count]) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilterCat(key)}
            className={`rounded-2xl border p-4 text-left transition ${
              filterCat === key
                ? 'border-emerald-500/50 bg-emerald-500/10'
                : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
            }`}
          >
            <p className="text-xs text-slate-400">{label}</p>
            <p className="mt-1 text-2xl font-bold text-white">{count}</p>
          </button>
        ))}
      </div>

      {/* Search & Data Type */}
      <div className="flex flex-wrap items-center gap-3">
        <label className="relative min-w-[240px] flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search company or website URL..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pr-3 pl-9 text-sm text-white placeholder:text-slate-500"
          />
        </label>
        <select
          value={dataType}
          onChange={(e) => setDataType(e.target.value as DataFilter)}
          aria-label="Filter audits by data type"
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="all">Show: All Audits</option>
          <option value="real">Show: REAL Only</option>
          <option value="mock">Show: MOCK Only</option>
        </select>
        <button
          type="button"
          onClick={() => void loadAudits()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200 hover:bg-slate-800"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Audit History Feed */}
      <section className="space-y-3">
        {loading && !listData ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
            Loading website audits...
          </div>
        ) : (listData?.items.length ?? 0) === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
            No website audits match this filter yet.
          </div>
        ) : (
          listData?.items.map((item) => (
            <article
              key={item.id}
              className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 transition hover:border-emerald-500/40"
            >
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-white">{item.company_name}</h3>
                    <StatusBadge tone={item.is_mock ? 'amber' : 'emerald'}>
                      {item.is_mock ? 'MOCK' : 'REAL'}
                    </StatusBadge>
                    <StatusBadge tone={healthTone(item.overall_health_score, item.audit_status)}>
                      {item.audit_status.toUpperCase()}
                    </StatusBadge>
                  </div>
                  <a
                    href={item.audited_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-xs text-sky-300 hover:underline"
                  >
                    {item.audited_url}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-300">
                    <span>
                      Health:{' '}
                      <strong className="text-white">
                        {item.overall_health_score !== null ? `${item.overall_health_score}/100` : 'N/A'}
                      </strong>
                    </span>
                    <span>
                      Perf: <strong>{item.performance_score ?? 'N/A'}</strong>
                    </span>
                    <span>
                      SEO: <strong>{item.seo_score ?? 'N/A'}</strong>
                    </span>
                    <span>
                      Mobile: <strong>{item.mobile_score ?? 'N/A'}</strong>
                    </span>
                    <span className="text-slate-400">
                      Issues: {item.issues_count} ({item.confirmed_issues_count} confirmed)
                    </span>
                    <span className="text-slate-500">
                      {new Date(item.audited_at).toLocaleDateString()}
                    </span>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleOpenAudit(item.id)}
                    className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/20"
                  >
                    View Report
                  </button>
                  <a
                    href={getAuditReportPdfUrl(item.id)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                    title="Download PDF report"
                  >
                    <Download className="h-3.5 w-3.5" />
                    PDF
                  </a>
                </div>
              </div>
            </article>
          ))
        )}
      </section>
    </div>
  );
}
