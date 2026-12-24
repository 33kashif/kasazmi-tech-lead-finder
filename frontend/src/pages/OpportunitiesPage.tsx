import { useCallback, useEffect, useState } from 'react';
import {
  Briefcase,
  ExternalLink,
  MapPin,
  RefreshCw,
  Rss,
  Search,
  ShieldAlert,
  SlidersHorizontal,
} from 'lucide-react';
import { OpportunityEvidenceView } from '../components/opportunities/OpportunityEvidenceView';
import { StatusBadge } from '../components/ui/StatusBadge';
import {
  fetchOpportunitiesMeta,
  fetchPublicOpportunities,
  fetchPublicOpportunityDetail,
  scanPublicOpportunities,
} from '../lib/api';
import type { DataFilter } from '../types/discovery';
import type {
  ConfidenceLevel,
  OpportunitiesMetaResponse,
  OpportunitySort,
  OpportunityType,
  PublicOpportunityDetailResponse,
  PublicOpportunityListResponse,
  SourceKey,
} from '../types/opportunities';
import type { PriorityTier } from '../types/radar';

export function OpportunitiesPage() {
  const [meta, setMeta] = useState<OpportunitiesMetaResponse | null>(null);
  const [listData, setListData] = useState<PublicOpportunityListResponse | null>(null);
  const [selectedSources, setSelectedSources] = useState<SourceKey[]>(['remotive', 'arbeitnow']);
  const [customRssUrl, setCustomRssUrl] = useState('');
  const [locationKeyword, setLocationKeyword] = useState('');
  const [useCache, setUseCache] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Filters & sorting
  const [search, setSearch] = useState('');
  const [country, setCountry] = useState('');
  const [city, setCity] = useState('');
  const [industry, setIndustry] = useState('');
  const [oppType, setOppType] = useState<OpportunityType | ''>('');
  const [confidence, setConfidence] = useState<ConfidenceLevel | ''>('');
  const [priority, setPriority] = useState<PriorityTier | ''>('');
  const [discoveredDays, setDiscoveredDays] = useState<number | undefined>(undefined);
  const [dataType, setDataType] = useState<DataFilter>('real');
  const [sortBy, setSortBy] = useState<OpportunitySort>('newest_discovered');

  // Detail view
  const [detail, setDetail] = useState<PublicOpportunityDetailResponse | null>(null);

  const loadMeta = useCallback(async (signal?: AbortSignal) => {
    try {
      const m = await fetchOpportunitiesMeta(signal);
      setMeta(m);
    } catch {
      // Surface scan/list errors cleanly below.
    }
  }, []);

  const loadList = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      try {
        const res = await fetchPublicOpportunities(
          {
            search,
            country,
            city,
            industry,
            opportunity_type: oppType,
            confidence_level: confidence,
            priority,
            discovered_days: discoveredDays,
            data_type: dataType,
            sort_by: sortBy,
          },
          signal,
        );
        setListData(res);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load public opportunities.');
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [search, country, city, industry, oppType, confidence, priority, discoveredDays, dataType, sortBy],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadMeta(controller.signal);
    return () => controller.abort();
  }, [loadMeta]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void loadList(controller.signal), 150);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadList]);

  const toggleSource = (key: SourceKey) => {
    setSelectedSources((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key],
    );
  };

  const handleScan = async () => {
    if (selectedSources.length === 0 && !customRssUrl.trim()) return;
    setScanning(true);
    setNotice(null);
    setError(null);
    try {
      const res = await scanPublicOpportunities({
        sources: selectedSources,
        custom_rss_url: customRssUrl.trim() || null,
        location_keyword: locationKeyword.trim() || null,
        default_country: 'UAE',
        default_city: 'Dubai',
        use_cache: useCache,
      });
      const failed = res.results.filter((r) => r.status === 'error');
      setNotice(
        `Scanned ${res.results.length} source(s): ${res.total_fetched} fetched → ` +
          `${res.total_created} new opportunities, ${res.total_duplicates_skipped} duplicate(s) skipped, ` +
          `${res.signals_synced} Radar signal(s) synced.` +
          (failed.length ? ` (${failed.length} source error(s): ${failed.map((f) => `${f.source}: ${f.message}`).join('; ')})` : ''),
      );
      await Promise.all([loadMeta(), loadList()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Scan failed.');
    } finally {
      setScanning(false);
    }
  };

  const handleOpenDetail = async (id: string) => {
    setError(null);
    try {
      const d = await fetchPublicOpportunityDetail(id);
      setDetail(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load opportunity evidence.');
    }
  };

  if (detail) {
    return <OpportunityEvidenceView detail={detail} onBack={() => setDetail(null)} />;
  }

  const summary = listData?.summary;

  return (
    <div className="space-y-5">
      {/* Policy & Limitation Notice */}
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-sky-500/30 bg-sky-500/10 px-4 py-3 text-xs text-sky-100">
        <div className="flex items-start gap-2.5">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-sky-300" />
          <p>
            <strong>Permitted Public Sources Only:</strong> Scans free public job APIs and
            SSRF-checked RSS feeds — never LinkedIn, login walls, paywalls, or CAPTCHAs. Vacancies
            older than <strong>{meta?.max_age_days ?? 45} days</strong> expire automatically, and
            ordinary expansion news without digital demand earns <strong>0 Radar points</strong>.
          </p>
        </div>
        {meta ? (
          <StatusBadge tone="slate">
            Feed calls today: {meta.rate_limit.requests_today}/{meta.rate_limit.daily_max_requests}
          </StatusBadge>
        ) : null}
      </div>

      {/* KPI Cards */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-slate-400">Total Found</p>
          <p className="mt-1 text-2xl font-bold text-white">{summary?.total ?? 0}</p>
        </div>
        <button
          type="button"
          onClick={() => setOppType(oppType === 'developer_hiring' ? '' : 'developer_hiring')}
          className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-left hover:border-emerald-500/40"
        >
          <p className="text-xs text-emerald-300">Developer Hiring</p>
          <p className="mt-1 text-2xl font-bold text-white">{summary?.developer_hiring ?? 0}</p>
        </button>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-sky-300">Website Projects</p>
          <p className="mt-1 text-2xl font-bold text-white">{summary?.website_projects ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-amber-300">Software / Modernization</p>
          <p className="mt-1 text-2xl font-bold text-white">{summary?.software_development ?? 0}</p>
        </div>
        <button
          type="button"
          onClick={() => setOppType(oppType === 'business_expansion' ? '' : 'business_expansion')}
          className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-left hover:border-amber-500/40"
        >
          <p className="text-xs text-slate-300">Business Expansion</p>
          <p className="mt-1 text-2xl font-bold text-white">{summary?.business_expansion ?? 0}</p>
        </button>
      </div>

      {/* Scanner Controls */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="inline-flex items-center gap-2 text-base font-semibold text-white">
          <Briefcase className="h-4 w-4 text-emerald-300" />
          Scan Free Public Job &amp; Announcement Feeds
        </h2>

        <div className="mt-3 flex flex-wrap gap-2">
          {(meta?.sources ?? []).map((src) => {
            const active = selectedSources.includes(src.key);
            return (
              <button
                key={src.key}
                type="button"
                onClick={() => toggleSource(src.key)}
                title={src.limitations}
                className={`rounded-full px-3 py-1.5 text-xs font-medium ring-1 ring-inset transition ${
                  active
                    ? 'bg-emerald-500/20 text-emerald-200 ring-emerald-500/40'
                    : 'bg-slate-950 text-slate-400 ring-slate-700 hover:text-slate-200'
                }`}
              >
                {src.name}
              </button>
            );
          })}
        </div>

        <div className="mt-4 grid gap-3 md:grid-cols-12">
          <label className="space-y-1 text-xs text-slate-400 md:col-span-5">
            <span className="inline-flex items-center gap-1">
              <Rss className="h-3.5 w-3.5" />
              Optional Public RSS / Atom Feed URL (Dubai news / tenders / careers)
            </span>
            <input
              type="url"
              value={customRssUrl}
              onChange={(e) => setCustomRssUrl(e.target.value)}
              placeholder="https://example-news.com/rss.xml"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500"
            />
          </label>
          <label className="space-y-1 text-xs text-slate-400 md:col-span-3">
            <span>Optional Location Filter (e.g. Dubai, UAE)</span>
            <input
              value={locationKeyword}
              onChange={(e) => setLocationKeyword(e.target.value)}
              placeholder="Leave blank for global"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500"
            />
          </label>
          <div className="flex items-end gap-3 md:col-span-4">
            <label className="inline-flex items-center gap-1.5 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={useCache}
                onChange={(e) => setUseCache(e.target.checked)}
                className="rounded border-slate-600 bg-slate-950"
              />
              6h cache
            </label>
            <button
              type="button"
              disabled={scanning || (selectedSources.length === 0 && !customRssUrl.trim())}
              onClick={() => void handleScan()}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${scanning ? 'animate-spin' : ''}`} />
              {scanning ? 'Scanning...' : 'Scan Public Sources'}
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

      {/* Filters & Sorting */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
          <SlidersHorizontal className="h-3.5 w-3.5 text-emerald-300" />
          Filter &amp; Sort ({listData?.total ?? 0})
        </div>
        <div className="grid gap-2.5 md:grid-cols-4 xl:grid-cols-5">
          <label className="relative md:col-span-2">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search company, role, evidence..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pr-3 pl-9 text-sm text-white placeholder:text-slate-500"
            />
          </label>
          <select
            value={oppType}
            onChange={(e) => setOppType(e.target.value as OpportunityType | '')}
            aria-label="Filter by opportunity category"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="">All Categories (7)</option>
            {Object.entries(meta?.categories ?? {}).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
          <select
            value={confidence}
            onChange={(e) => setConfidence(e.target.value as ConfidenceLevel | '')}
            aria-label="Filter by confidence"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="">Confidence: All</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value as PriorityTier | '')}
            aria-label="Filter by Radar priority"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="">Priority: All</option>
            <option value="hot">Hot (80+)</option>
            <option value="warm">Warm (55–79)</option>
            <option value="watch">Watch (0–54)</option>
          </select>
          <select
            value={country}
            onChange={(e) => setCountry(e.target.value)}
            aria-label="Filter by country"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="">All Countries</option>
            {(listData?.filter_options.countries ?? []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={city}
            onChange={(e) => setCity(e.target.value)}
            aria-label="Filter by city"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="">All Cities</option>
            {(listData?.filter_options.cities ?? []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            aria-label="Filter by industry"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="">All Industries</option>
            {(listData?.filter_options.industries ?? []).map((i) => (
              <option key={i} value={i}>
                {i}
              </option>
            ))}
          </select>
          <select
            value={discoveredDays ?? ''}
            onChange={(e) => setDiscoveredDays(e.target.value ? Number(e.target.value) : undefined)}
            aria-label="Filter by discovered date"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="">Discovered: Any</option>
            <option value={1}>Last 24 hours</option>
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as OpportunitySort)}
            aria-label="Sort opportunities"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="newest_discovered">Sort: Newest Discovered</option>
            <option value="newest_published">Sort: Newest Published</option>
            <option value="highest_score">Sort: Highest Radar Score</option>
            <option value="highest_confidence">Sort: Highest Confidence</option>
          </select>
          <select
            value={dataType}
            onChange={(e) => setDataType(e.target.value as DataFilter)}
            aria-label="Filter by data source type"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="real">Show: REAL Only</option>
            <option value="mock">Show: MOCK Only</option>
            <option value="all">Show: All</option>
          </select>
        </div>
      </section>

      {/* Feed */}
      <section className="space-y-3">
        {loading && !listData ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
            Loading public opportunities...
          </div>
        ) : (listData?.items.length ?? 0) === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
            No public opportunities discovered yet. Select free public feeds above and click{' '}
            <strong className="text-white">Scan Public Sources</strong>.
          </div>
        ) : (
          listData?.items.map((item) => (
            <article
              key={item.id}
              className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 transition hover:border-emerald-500/40"
            >
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-white">{item.company_name}</h3>
                    <StatusBadge tone="sky">{item.opportunity_label}</StatusBadge>
                    <StatusBadge
                      tone={
                        item.confidence_level === 'high'
                          ? 'emerald'
                          : item.confidence_level === 'medium'
                            ? 'amber'
                            : 'slate'
                      }
                    >
                      {item.confidence_level.toUpperCase()}
                    </StatusBadge>
                    {item.verification_status === 'expired' ? (
                      <StatusBadge tone="slate">EXPIRED</StatusBadge>
                    ) : !item.contributes_to_score ? (
                      <StatusBadge tone="slate">0 pts (non-digital)</StatusBadge>
                    ) : null}
                  </div>
                  <p className="mt-1 text-sm text-slate-200">{item.title}</p>
                  <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-400">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-3 w-3" />
                      {item.city || 'Unspecified'}, {item.country || 'International'}
                    </span>
                    <span>Source: {item.source_name}</span>
                    <span>
                      Published:{' '}
                      {item.published_at ? new Date(item.published_at).toLocaleDateString() : 'N/A'}
                    </span>
                    <span>Radar: {item.radar_score ?? 0}/100</span>
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleOpenDetail(item.id)}
                    className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/20"
                  >
                    Evidence
                  </button>
                  <a
                    href={item.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-sky-300 hover:bg-slate-800"
                  >
                    Source
                    <ExternalLink className="h-3 w-3" />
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
