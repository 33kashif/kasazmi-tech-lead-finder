import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Copy,
  Database,
  Flame,
  Globe,
  MapPin,
  RefreshCw,
  Search,
  ShieldAlert,
  SlidersHorizontal,
} from 'lucide-react';
import { DuplicatesModal } from '../components/radar/DuplicatesModal';
import { OpportunityDetailPanel } from '../components/radar/OpportunityDetailPanel';
import { ScoreRing } from '../components/radar/ScoreRing';
import { StatusBadge } from '../components/ui/StatusBadge';
import {
  fetchDuplicates,
  fetchRadarOpportunities,
  fetchRadarOpportunityDetail,
  recalculateRadarScores,
  seedMockRadarData,
} from '../lib/api';
import type {
  DuplicatePairItem,
  PriorityTier,
  RadarListResponse,
  RadarOpportunityDetailResponse,
  SortOption,
} from '../types/radar';

function priorityBadgeTone(tier: PriorityTier): 'rose' | 'amber' | 'sky' {
  if (tier === 'hot') return 'rose';
  if (tier === 'warm') return 'amber';
  return 'sky';
}

function websiteBadge(status: string): { label: string; tone: 'emerald' | 'amber' | 'rose' | 'slate' } {
  if (status === 'none_found') return { label: 'No Website Found', tone: 'amber' };
  if (status === 'broken') return { label: 'Broken / SSL Issue', tone: 'rose' };
  if (status === 'active') return { label: 'Active Site', tone: 'emerald' };
  return { label: 'Unchecked', tone: 'slate' };
}

function formatShortDate(iso: string | null): string {
  if (!iso) return 'No signals';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export function OpportunityRadarPage() {
  const [data, setData] = useState<RadarListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<'seed' | 'recalc' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Filter & sort state
  const [search, setSearch] = useState('');
  const [industry, setIndustry] = useState('');
  const [location, setLocation] = useState('');
  const [priority, setPriority] = useState<PriorityTier | ''>('');
  const [minScore, setMinScore] = useState(0);
  const [sortBy, setSortBy] = useState<SortOption>('score_desc');

  // Detail slide-over state
  const [selectedDetail, setSelectedDetail] = useState<RadarOpportunityDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  // Duplicate modal state
  const [duplicatesOpen, setDuplicatesOpen] = useState(false);
  const [duplicates, setDuplicates] = useState<DuplicatePairItem[]>([]);

  const loadRadar = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchRadarOpportunities(
          { search, industry, location, priority, min_score: minScore, sort_by: sortBy },
          signal,
        );
        setData(res);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load Opportunity Radar feed.');
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [search, industry, location, priority, minScore, sortBy],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadRadar(controller.signal);
    }, 150);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadRadar]);

  const handleSeedMock = async () => {
    setBusyAction('seed');
    setNotice(null);
    setError(null);
    try {
      const res = await seedMockRadarData();
      setNotice(
        `Loaded MOCK dataset: ${res.companies_created} new, ${res.companies_existing} existing, ${res.scores_updated} scores updated.`,
      );
      await loadRadar();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to seed mock data.');
    } finally {
      setBusyAction(null);
    }
  };

  const handleRecalculate = async () => {
    setBusyAction('recalc');
    setNotice(null);
    setError(null);
    try {
      const res = await recalculateRadarScores();
      setNotice(
        `Recalculated ${res.companies_scored} company score(s) (${res.scores_updated} updated, ${res.scores_created} created, no duplicates).`,
      );
      await loadRadar();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to recalculate scores.');
    } finally {
      setBusyAction(null);
    }
  };

  const handleOpenDuplicates = async () => {
    setError(null);
    try {
      const res = await fetchDuplicates();
      setDuplicates(res.pairs);
      setDuplicatesOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to run duplicate detection.');
    }
  };

  const handleInspectCompany = async (companyId: string) => {
    setDetailLoading(true);
    setDetailError(null);
    setSelectedDetail(null);
    try {
      const detail = await fetchRadarOpportunityDetail(companyId);
      setSelectedDetail(detail);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : 'Failed to load company breakdown.');
    } finally {
      setDetailLoading(false);
    }
  };

  const handleResetFilters = () => {
    setSearch('');
    setIndustry('');
    setLocation('');
    setPriority('');
    setMinScore(0);
    setSortBy('score_desc');
  };

  const summary = data?.summary;
  const hasFilters = Boolean(search || industry || location || priority || minScore > 0);

  return (
    <div className="space-y-5">
      {/* Mandatory Mock Data Disclosure Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
        <div className="flex items-start gap-2.5">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
          <p>
            <strong>MOCK DATA MODE (Phase 3):</strong> All companies, URLs (<code className="text-amber-100">.example</code>),
            audits, and signals shown here are <strong>100% fictional test records</strong>. Live
            external APIs are not connected yet.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleSeedMock()}
            disabled={busyAction !== null}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500/20 px-3 py-1.5 text-xs font-semibold text-amber-100 ring-1 ring-amber-400/40 transition hover:bg-amber-500/30 disabled:opacity-60"
          >
            <Database className="h-3.5 w-3.5" />
            {busyAction === 'seed' ? 'Loading...' : 'Load Mock Data'}
          </button>
          <button
            type="button"
            onClick={() => void handleRecalculate()}
            disabled={busyAction !== null || (summary?.total_opportunities ?? 0) === 0}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 ring-1 ring-slate-700 transition hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busyAction === 'recalc' ? 'animate-spin' : ''}`} />
            Recalculate
          </button>
          <button
            type="button"
            onClick={() => void handleOpenDuplicates()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-amber-200 ring-1 ring-amber-500/30 transition hover:bg-slate-800"
          >
            <Copy className="h-3.5 w-3.5" />
            Duplicates ({summary?.duplicate_alerts_count ?? 0})
          </button>
        </div>
      </div>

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

      {/* Summary KPI Cards (click to filter by tier) */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <button
          type="button"
          onClick={() => setPriority('')}
          className={`rounded-2xl border p-4 text-left transition ${
            priority === ''
              ? 'border-emerald-500/50 bg-emerald-500/10'
              : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
          }`}
        >
          <p className="text-xs font-medium text-slate-400">Total Opportunities</p>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-white">
              {summary?.total_opportunities ?? 0}
            </span>
            <span className="text-xs text-emerald-300">
              Avg {summary?.avg_score ?? 0}/100
            </span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setPriority(priority === 'hot' ? '' : 'hot')}
          className={`rounded-2xl border p-4 text-left transition ${
            priority === 'hot'
              ? 'border-rose-500/50 bg-rose-500/10'
              : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
          }`}
        >
          <p className="flex items-center gap-1.5 text-xs font-medium text-rose-300">
            <Flame className="h-3.5 w-3.5" />
            Hot (80–100)
          </p>
          <p className="mt-1.5 text-2xl font-bold text-white">{summary?.hot_count ?? 0}</p>
        </button>

        <button
          type="button"
          onClick={() => setPriority(priority === 'warm' ? '' : 'warm')}
          className={`rounded-2xl border p-4 text-left transition ${
            priority === 'warm'
              ? 'border-amber-500/50 bg-amber-500/10'
              : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
          }`}
        >
          <p className="text-xs font-medium text-amber-300">Warm (55–79)</p>
          <p className="mt-1.5 text-2xl font-bold text-white">{summary?.warm_count ?? 0}</p>
        </button>

        <button
          type="button"
          onClick={() => setPriority(priority === 'watch' ? '' : 'watch')}
          className={`rounded-2xl border p-4 text-left transition ${
            priority === 'watch'
              ? 'border-sky-500/50 bg-sky-500/10'
              : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
          }`}
        >
          <p className="text-xs font-medium text-sky-300">Watch (0–54)</p>
          <p className="mt-1.5 text-2xl font-bold text-white">{summary?.watch_count ?? 0}</p>
        </button>
      </div>

      {/* Filters & Sorting */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
            <SlidersHorizontal className="h-3.5 w-3.5 text-emerald-300" />
            Filters &amp; Sorting
          </span>
          {hasFilters ? (
            <button
              type="button"
              onClick={handleResetFilters}
              className="text-xs font-medium text-emerald-300 hover:underline"
            >
              Reset filters
            </button>
          ) : null}
        </div>

        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-6">
          <label className="relative xl:col-span-2">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search company, industry, city, signal..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pr-3 pl-9 text-sm text-white placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </label>

          <select
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            aria-label="Filter by industry"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          >
            <option value="">All Industries</option>
            {(data?.filter_options.industries ?? []).map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>

          <select
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            aria-label="Filter by location"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          >
            <option value="">All Locations</option>
            {(data?.filter_options.locations ?? []).map((loc) => (
              <option key={loc} value={loc}>
                {loc}
              </option>
            ))}
          </select>

          <select
            value={minScore}
            onChange={(e) => setMinScore(Number(e.target.value))}
            aria-label="Filter by minimum score"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          >
            <option value={0}>Score: Any (0+)</option>
            <option value={30}>Score: 30+</option>
            <option value={55}>Score: 55+ (Warm/Hot)</option>
            <option value={80}>Score: 80+ (Hot only)</option>
          </select>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortOption)}
            aria-label="Sort opportunities"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          >
            <option value="score_desc">Sort: Highest Score</option>
            <option value="newest_signal">Sort: Newest Signals</option>
          </select>
        </div>
      </section>

      {/* Opportunity Feed */}
      <section className="space-y-3">
        {loading && !data ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-400">
            Loading Opportunity Radar...
          </div>
        ) : (summary?.total_opportunities ?? 0) === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-900/40 p-10 text-center">
            <Database className="mx-auto h-9 w-9 text-amber-300" />
            <h3 className="mt-3 text-lg font-semibold text-white">No Radar Data Loaded Yet</h3>
            <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-400">
              Load the 18 clearly labeled fictional MOCK companies to explore scoring breakdowns,
              freshness decay, priority tiers, and duplicate detection.
            </p>
            <button
              type="button"
              onClick={() => void handleSeedMock()}
              disabled={busyAction !== null}
              className="mt-5 inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-60"
            >
              <Database className="h-4 w-4" />
              {busyAction === 'seed' ? 'Seeding MOCK Data...' : 'Seed 18 Fictional MOCK Companies'}
            </button>
          </div>
        ) : (data?.items.length ?? 0) === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center">
            <p className="text-sm text-slate-300">No opportunities match your current filters.</p>
            <button
              type="button"
              onClick={handleResetFilters}
              className="mt-3 text-xs font-semibold text-emerald-300 hover:underline"
            >
              Clear all filters
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-slate-400">
              Showing <strong className="text-slate-200">{data?.items.length}</strong> of{' '}
              <strong className="text-slate-200">{data?.total}</strong> matching opportunities
            </p>
            {data?.items.map((item) => {
              const siteInfo = websiteBadge(item.website_status);
              return (
                <article
                  key={item.company_id}
                  className="group rounded-2xl border border-slate-800 bg-slate-900/70 p-4 transition hover:border-emerald-500/40 sm:p-5"
                >
                  <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex min-w-0 items-start gap-4">
                      <ScoreRing score={item.total_score} tier={item.priority_tier} />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-base font-semibold text-white">
                            {item.legal_name}
                          </h3>
                          <StatusBadge tone={priorityBadgeTone(item.priority_tier)}>
                            {item.priority_tier.toUpperCase()}
                          </StatusBadge>
                          {item.is_mock ? <StatusBadge tone="amber">MOCK</StatusBadge> : null}
                          <StatusBadge tone={siteInfo.tone}>
                            <Globe className="h-3 w-3" />
                            {siteInfo.label}
                          </StatusBadge>
                          {item.has_duplicate_warning ? (
                            <StatusBadge tone="rose">
                              <AlertTriangle className="h-3 w-3" />
                              Duplicate Check
                            </StatusBadge>
                          ) : null}
                        </div>

                        <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                          {item.industry ? <span>{item.industry}</span> : null}
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3.5 w-3.5" />
                            {item.city}, {item.country}
                          </span>
                          <span>Newest signal: {formatShortDate(item.newest_signal_at)}</span>
                        </div>

                        <div className="mt-2.5 flex flex-wrap gap-1.5">
                          {item.top_signals.map((sig) => (
                            <span
                              key={`${item.company_id}-${sig.category}-${sig.title}`}
                              className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] ring-1 ring-inset ${
                                sig.expired
                                  ? 'bg-slate-800/50 text-slate-500 ring-slate-700/60 line-through'
                                  : 'bg-slate-950/70 text-slate-300 ring-slate-700'
                              }`}
                            >
                              <span>{sig.title}</span>
                              <span className="font-mono text-emerald-300">
                                +{sig.effective_points}
                              </span>
                            </span>
                          ))}
                        </div>
                      </div>
                    </div>

                    <div className="flex shrink-0 items-center justify-between gap-3 sm:flex-col sm:items-end">
                      <button
                        type="button"
                        onClick={() => void handleInspectCompany(item.company_id)}
                        className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/20"
                      >
                        View Breakdown →
                      </button>
                      <span className="text-[11px] text-slate-500">
                        {item.active_signal_count} active signal(s)
                      </span>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <OpportunityDetailPanel
        detail={selectedDetail}
        loading={detailLoading}
        error={detailError}
        onClose={() => {
          setSelectedDetail(null);
          setDetailError(null);
        }}
      />

      <DuplicatesModal
        open={duplicatesOpen}
        pairs={duplicates}
        onClose={() => setDuplicatesOpen(false)}
        onInspectCompany={(companyId) => void handleInspectCompany(companyId)}
      />
    </div>
  );
}
