import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BookmarkCheck,
  BookmarkPlus,
  Compass,
  ExternalLink,
  Globe,
  List,
  Mail,
  Map as MapIcon,
  MapPin,
  Phone,
  RefreshCw,
  Search,
  ShieldAlert,
  SlidersHorizontal,
} from 'lucide-react';
import { BusinessDetailPanel } from '../components/discovery/BusinessDetailPanel';
import { BusinessMap } from '../components/discovery/BusinessMap';
import { StatusBadge } from '../components/ui/StatusBadge';
import {
  fetchDiscoveredBusinessDetail,
  fetchDiscoveredBusinesses,
  fetchDiscoveryMeta,
  fetchDiscoveryStats,
  runOsmDiscovery,
  saveBusinessesToCrm,
} from '../lib/api';
import type {
  ContactFilter,
  DataFilter,
  DiscoveredBusinessDetailResponse,
  DiscoveredBusinessItem,
  DiscoveryMetaResponse,
  DiscoveryStatsResponse,
  IndustryKey,
  WebsiteFilter,
} from '../types/discovery';

type ViewMode = 'split' | 'list' | 'map';

function formatShortDate(iso: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export function DiscoveryPage() {
  const [meta, setMeta] = useState<DiscoveryMetaResponse | null>(null);
  const [stats, setStats] = useState<DiscoveryStatsResponse | null>(null);
  const [items, setItems] = useState<DiscoveredBusinessItem[]>([]);
  const [total, setTotal] = useState(0);
  const [filterOpts, setFilterOpts] = useState<{
    industries: string[];
    cities: string[];
    countries: string[];
  }>({ industries: [], cities: [], countries: [] });

  // Search form state (defaults to Dubai, UAE — initial target market!)
  const [areaId, setAreaId] = useState('dubai_business_bay');
  const [radiusKm, setRadiusKm] = useState(3.0);
  const [selectedIndustries, setSelectedIndustries] = useState<IndustryKey[]>([
    'security',
    'cleaning',
    'maintenance',
    'construction',
    'real_estate',
    'logistics',
  ]);
  const [useCache, setUseCache] = useState(true);
  const [businessNameQuery, setBusinessNameQuery] = useState('');
  const [providerMode, setProviderMode] = useState<'osm' | 'tavily' | 'both'>('osm');
  const [useCustomCoords, setUseCustomCoords] = useState(false);
  const [customCity, setCustomCity] = useState('Dubai');
  const [customCountry, setCustomCountry] = useState('UAE');
  const [customLat, setCustomLat] = useState('25.1865');
  const [customLon, setCustomLon] = useState('55.2644');

  // List filter state
  const [search, setSearch] = useState('');
  const [industryFilter, setIndustryFilter] = useState('');
  const [cityFilter, setCityFilter] = useState('');
  const [countryFilter, setCountryFilter] = useState('');
  const [websiteFilter, setWebsiteFilter] = useState<WebsiteFilter>('all');
  const [contactFilter, setContactFilter] = useState<ContactFilter>('all');
  const [dataFilter, setDataFilter] = useState<DataFilter>('real');
  const [viewMode, setViewMode] = useState<ViewMode>('split');

  // UI & selection state
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [discovering, setDiscovering] = useState(false);
  const [loadingList, setLoadingList] = useState(true);
  const [savingCrm, setSavingCrm] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Detail slide-over
  const [detail, setDetail] = useState<DiscoveredBusinessDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const selectedArea = useMemo(
    () => meta?.areas.find((a) => a.id === areaId) ?? null,
    [meta, areaId],
  );

  const mapCenterLat = useCustomCoords
    ? Number(customLat) || 25.1865
    : selectedArea?.latitude ?? 25.1865;
  const mapCenterLon = useCustomCoords
    ? Number(customLon) || 55.2644
    : selectedArea?.longitude ?? 55.2644;

  const loadMetaAndStats = useCallback(async (signal?: AbortSignal) => {
    try {
      const [metaData, statsData] = await Promise.all([
        fetchDiscoveryMeta(signal),
        fetchDiscoveryStats(signal),
      ]);
      setMeta(metaData);
      setStats(statsData);
    } catch (err) {
      if (signal?.aborted) return;
      setError(err instanceof Error ? err.message : 'Unable to load discovery metadata.');
    }
  }, []);

  const loadBusinesses = useCallback(
    async (signal?: AbortSignal) => {
      setLoadingList(true);
      try {
        const res = await fetchDiscoveredBusinesses(
          {
            search,
            industry: industryFilter,
            city: cityFilter,
            country: countryFilter,
            website: websiteFilter,
            contact: contactFilter,
            data_type: dataFilter,
            limit: 150,
          },
          signal,
        );
        setItems(res.items);
        setTotal(res.total);
        setFilterOpts(res.filter_options);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load discovered businesses.');
      } finally {
        if (!signal?.aborted) setLoadingList(false);
      }
    },
    [search, industryFilter, cityFilter, countryFilter, websiteFilter, contactFilter, dataFilter],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadMetaAndStats(controller.signal);
    return () => controller.abort();
  }, [loadMetaAndStats]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void loadBusinesses(controller.signal), 150);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadBusinesses]);

  const toggleIndustry = (key: IndustryKey) => {
    setSelectedIndustries((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key],
    );
  };

  const handleDiscover = async () => {
    setDiscovering(true);
    setNotice(null);
    setError(null);
    try {
      const payload = useCustomCoords
        ? {
            area_id: null,
            city: customCity.trim() || 'Dubai',
            country: customCountry.trim() || 'UAE',
            latitude: Number(customLat),
            longitude: Number(customLon),
            radius_km: radiusKm,
            industries: selectedIndustries,
            business_name: businessNameQuery.trim() || null,
            provider: providerMode,
            use_cache: useCache,
          }
        : {
            area_id: areaId,
            city: selectedArea?.city ?? 'Dubai',
            country: selectedArea?.country ?? 'UAE',
            radius_km: radiusKm,
            industries: selectedIndustries,
            business_name: businessNameQuery.trim() || null,
            provider: providerMode,
            use_cache: useCache,
          };

      const res = await runOsmDiscovery(payload);
      const errSuffix =
        res.provider_errors && res.provider_errors.length > 0
          ? ` | Provider errors: ${res.provider_errors.map((e) => `${e.provider}: ${e.error}`).join('; ')}`
          : '';
      setNotice(
        `${res.from_cache ? 'Loaded from local SQLite cache' : 'Fetched live from provider(s)'}: ` +
          `${res.items_fetched} record(s) retrieved → ${res.companies_created} new, ` +
          `${res.companies_updated} updated, ${res.duplicates_skipped} duplicate(s) skipped.${errSuffix}`,
      );
      setDataFilter('real');
      await Promise.all([loadMetaAndStats(), loadBusinesses()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Discovery request failed.');
    } finally {
      setDiscovering(false);
    }
  };

  const handleToggleSelect = (companyId: string) => {
    setSelectedIds((prev) =>
      prev.includes(companyId) ? prev.filter((id) => id !== companyId) : [...prev, companyId],
    );
  };

  const handleSaveSelectedToCrm = async (ids: string[]) => {
    if (ids.length === 0) return;
    setSavingCrm(true);
    setError(null);
    setNotice(null);
    try {
      const res = await saveBusinessesToCrm(ids);
      setNotice(
        `Saved ${res.saved_count} business(es) to CRM` +
          (res.already_saved_count > 0 ? ` (${res.already_saved_count} already saved).` : '.'),
      );
      setSelectedIds([]);
      await Promise.all([loadMetaAndStats(), loadBusinesses()]);
      if (detail && ids.includes(detail.id)) {
        const refreshed = await fetchDiscoveredBusinessDetail(detail.id);
        setDetail(refreshed);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save businesses to CRM.');
    } finally {
      setSavingCrm(false);
    }
  };

  const handleInspectBusiness = useCallback(async (companyId: string) => {
    setDetailLoading(true);
    setDetailError(null);
    setDetail(null);
    try {
      const res = await fetchDiscoveredBusinessDetail(companyId);
      setDetail(res);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : 'Failed to load business details.');
    } finally {
      setDetailLoading(false);
    }
  }, []);

  return (
    <div className="space-y-5">
      {/* ODbL Attribution & Completeness Banner */}
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-sky-500/35 bg-sky-500/10 px-4 py-3 text-xs text-sky-100">
        <div className="flex items-start gap-2.5">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-sky-300" />
          <p>
            <strong>OpenStreetMap Live Discovery (ODbL):</strong> Data &copy;{' '}
            <a
              href="https://www.openstreetmap.org/copyright"
              target="_blank"
              rel="noreferrer"
              className="underline hover:text-white"
            >
              OpenStreetMap contributors
            </a>
            . Coverage varies by neighborhood and is not guaranteed complete. Missing website tags
            are shown as <em>&ldquo;Website not found in available sources&rdquo;</em> and earn{' '}
            <strong>0 Radar points</strong> until verified.
          </p>
        </div>
        {stats ? (
          <StatusBadge tone="slate">
            Overpass today: {stats.rate_limit.requests_today}/{stats.rate_limit.daily_max_requests}
          </StatusBadge>
        ) : null}
      </div>

      {/* KPI Summary Cards */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-slate-400">REAL Businesses</p>
          <p className="mt-1 text-2xl font-bold text-white">{stats?.total_real_businesses ?? 0}</p>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Separate from {stats?.total_mock_businesses ?? 0} MOCK
          </p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-emerald-300">Website Listed</p>
          <p className="mt-1 text-2xl font-bold text-white">{stats?.with_website ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-amber-300">Not Found in Sources</p>
          <p className="mt-1 text-2xl font-bold text-white">{stats?.website_not_found ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-sky-300">Contact Listed</p>
          <p className="mt-1 text-2xl font-bold text-white">{stats?.with_contact_info ?? 0}</p>
          <p className="mt-0.5 text-[11px] text-slate-500">
            {stats?.with_phone ?? 0} phone · {stats?.with_email ?? 0} email
          </p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs text-slate-300">Saved to CRM</p>
          <p className="mt-1 text-2xl font-bold text-white">{stats?.saved_to_crm ?? 0}</p>
          <p className="mt-0.5 text-[11px] text-slate-500">
            {stats?.cached_queries ?? 0} cached queries
          </p>
        </div>
      </div>

      {/* Discovery Controls */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="inline-flex items-center gap-2 text-base font-semibold text-white">
            <Compass className="h-4 w-4 text-emerald-300" />
            Discover Real Public Businesses (Overpass API)
          </h2>
          <label className="inline-flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={useCustomCoords}
              onChange={(e) => setUseCustomCoords(e.target.checked)}
              className="rounded border-slate-600 bg-slate-950"
            />
            Custom coordinates
          </label>
        </div>

        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {!useCustomCoords ? (
            <label className="space-y-1 text-xs text-slate-400 xl:col-span-2">
              <span>City / Area Preset (Initial market: Dubai, UAE)</span>
              <select
                value={areaId}
                onChange={(e) => {
                  const id = e.target.value;
                  setAreaId(id);
                  const found = meta?.areas.find((a) => a.id === id);
                  if (found) setRadiusKm(found.default_radius_km);
                }}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
              >
                {(meta?.areas ?? []).map((area) => (
                  <option key={area.id} value={area.id}>
                    {area.label} ({area.country})
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <>
              <label className="space-y-1 text-xs text-slate-400">
                <span>City</span>
                <input
                  value={customCity}
                  onChange={(e) => setCustomCity(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </label>
              <label className="space-y-1 text-xs text-slate-400">
                <span>Country</span>
                <input
                  value={customCountry}
                  onChange={(e) => setCustomCountry(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </label>
              <label className="space-y-1 text-xs text-slate-400">
                <span>Latitude</span>
                <input
                  value={customLat}
                  onChange={(e) => setCustomLat(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </label>
              <label className="space-y-1 text-xs text-slate-400">
                <span>Longitude</span>
                <input
                  value={customLon}
                  onChange={(e) => setCustomLon(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </label>
            </>
          )}

          <label className="space-y-1 text-xs text-slate-400">
            <span>Search Radius: {radiusKm.toFixed(1)} km</span>
            <input
              type="range"
              min={0.5}
              max={15}
              step={0.5}
              value={radiusKm}
              onChange={(e) => setRadiusKm(Number(e.target.value))}
              className="w-full accent-emerald-400"
            />
          </label>

          <div className="flex items-end gap-2">
            <button
              type="button"
              disabled={discovering || (selectedIndustries.length === 0 && !businessNameQuery.trim())}
              onClick={() => void handleDiscover()}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-60"
            >
              <RefreshCw className={`h-4 w-4 ${discovering ? 'animate-spin' : ''}`} />
              {discovering ? 'Discovering...' : 'Discover Businesses'}
            </button>
          </div>
        </div>

        {/* Business Name Search & Provider Selector */}
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          <label className="space-y-1 text-xs text-slate-400 md:col-span-2">
            <span>Optional Business Name Search (overrides industry filter in OSM)</span>
            <input
              value={businessNameQuery}
              onChange={(e) => setBusinessNameQuery(e.target.value)}
              placeholder="e.g., Security, Facilities, Emaar, or exact company name…"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500"
            />
          </label>
          <label className="space-y-1 text-xs text-slate-400">
            <span>Real Data Provider</span>
            <select
              value={providerMode}
              onChange={(e) => setProviderMode(e.target.value as 'osm' | 'tavily' | 'both')}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="osm">OpenStreetMap (Free, no key)</option>
              <option value="tavily">Tavily Search (Optional API key)</option>
              <option value="both">Both OSM + Tavily</option>
            </select>
          </label>
        </div>

        {/* Industry Multi-Select Pills */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-slate-400">Industries:</span>
          {(meta?.industries ?? []).map((ind) => {
            const active = selectedIndustries.includes(ind.key);
            return (
              <button
                key={ind.key}
                type="button"
                onClick={() => toggleIndustry(ind.key)}
                className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset transition ${
                  active
                    ? 'bg-emerald-500/20 text-emerald-200 ring-emerald-500/40'
                    : 'bg-slate-950 text-slate-400 ring-slate-700 hover:text-slate-200'
                }`}
              >
                {ind.label}
              </button>
            );
          })}
          <label className="ml-auto inline-flex items-center gap-1.5 text-xs text-slate-400">
            <input
              type="checkbox"
              checked={useCache}
              onChange={(e) => setUseCache(e.target.checked)}
              className="rounded border-slate-600 bg-slate-950"
            />
            Use 7-day SQLite cache
          </label>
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

      {/* Filters & View Mode */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
            <SlidersHorizontal className="h-3.5 w-3.5 text-emerald-300" />
            Filter Results ({total})
          </span>
          <div className="flex flex-wrap items-center gap-2">
            {selectedIds.length > 0 ? (
              <button
                type="button"
                disabled={savingCrm}
                onClick={() => void handleSaveSelectedToCrm(selectedIds)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500/20 px-3 py-1.5 text-xs font-semibold text-sky-200 ring-1 ring-sky-500/40 hover:bg-sky-500/30"
              >
                <BookmarkPlus className="h-3.5 w-3.5" />
                Save Selected to CRM ({selectedIds.length})
              </button>
            ) : null}
            <div className="inline-flex overflow-hidden rounded-lg border border-slate-700 bg-slate-950 text-xs">
              {(
                [
                  ['split', 'Split', MapIcon],
                  ['list', 'List', List],
                  ['map', 'Map', MapPin],
                ] as const
              ).map(([mode, label, Icon]) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setViewMode(mode)}
                  className={`inline-flex items-center gap-1 px-2.5 py-1.5 font-medium transition ${
                    viewMode === mode
                      ? 'bg-emerald-500/20 text-emerald-200'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="grid gap-2.5 md:grid-cols-3 xl:grid-cols-6">
          <label className="relative xl:col-span-2">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name, category, address..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pr-3 pl-9 text-sm text-white placeholder:text-slate-500"
            />
          </label>
          <select
            value={industryFilter}
            onChange={(e) => setIndustryFilter(e.target.value)}
            aria-label="Filter by industry"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="">All Industries</option>
            {filterOpts.industries.map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>
          <select
            value={cityFilter}
            onChange={(e) => setCityFilter(e.target.value)}
            aria-label="Filter by city"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="">All Cities</option>
            {filterOpts.cities.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={countryFilter}
            onChange={(e) => setCountryFilter(e.target.value)}
            aria-label="Filter by country"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="">All Countries</option>
            {filterOpts.countries.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={websiteFilter}
            onChange={(e) => setWebsiteFilter(e.target.value as WebsiteFilter)}
            aria-label="Filter by website availability"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="all">Website: All</option>
            <option value="available">Website Available</option>
            <option value="not_found">Not Found in Sources</option>
          </select>
        </div>

        <div className="mt-2.5 flex flex-wrap gap-2.5">
          <select
            value={contactFilter}
            onChange={(e) => setContactFilter(e.target.value as ContactFilter)}
            aria-label="Filter by contact info"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          >
            <option value="all">Contact: All</option>
            <option value="any">Has Phone or Email</option>
            <option value="phone">Has Phone</option>
            <option value="email">Has Email</option>
          </select>
          <select
            value={dataFilter}
            onChange={(e) => setDataFilter(e.target.value as DataFilter)}
            aria-label="Filter by data source type"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          >
            <option value="real">Show: REAL (OpenStreetMap)</option>
            <option value="mock">Show: MOCK Test Data</option>
            <option value="all">Show: All (clearly badged)</option>
          </select>
        </div>
      </section>

      {/* Map & List Workspace */}
      <div className={viewMode === 'split' ? 'grid gap-5 xl:grid-cols-2' : 'space-y-5'}>
        {viewMode !== 'list' ? (
          <BusinessMap
            businesses={items}
            centerLat={mapCenterLat}
            centerLon={mapCenterLon}
            onSelectBusiness={(id) => void handleInspectBusiness(id)}
          />
        ) : null}

        {viewMode !== 'map' ? (
          <div className="space-y-2.5">
            {loadingList && items.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
                Loading discovered businesses...
              </div>
            ) : items.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-900/40 p-8 text-center">
                <MapPin className="mx-auto h-8 w-8 text-emerald-300" />
                <p className="mt-2.5 text-sm font-semibold text-white">
                  No {dataFilter === 'real' ? 'REAL' : dataFilter.toUpperCase()} businesses match
                  yet
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  Select a Dubai area &amp; industries above, then click{' '}
                  <strong>Discover Businesses</strong> to query OpenStreetMap via Overpass API.
                </p>
              </div>
            ) : (
              items.map((item) => {
                const isSelected = selectedIds.includes(item.id);
                return (
                  <article
                    key={item.id}
                    className={`rounded-2xl border p-4 transition ${
                      isSelected
                        ? 'border-sky-500/60 bg-sky-500/5'
                        : 'border-slate-800 bg-slate-900/70 hover:border-emerald-500/40'
                    }`}
                  >
                    <div className="flex items-start gap-3">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => handleToggleSelect(item.id)}
                        aria-label={`Select ${item.legal_name}`}
                        className="mt-1 rounded border-slate-600 bg-slate-950"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-semibold text-white">{item.legal_name}</h3>
                          <StatusBadge tone={item.is_mock ? 'amber' : 'emerald'}>
                            {item.is_mock ? 'MOCK' : 'REAL'}
                          </StatusBadge>
                          {item.saved_to_crm ? (
                            <StatusBadge tone="sky">
                              <BookmarkCheck className="h-3 w-3" />
                              In CRM
                            </StatusBadge>
                          ) : null}
                          {item.has_unverified_signals ? (
                            <StatusBadge tone="amber">Radar Unverified</StatusBadge>
                          ) : null}
                        </div>
                        <p className="mt-1 text-xs text-slate-400">
                          {item.industry ?? 'Business'} · {item.city}, {item.country} · Discovered{' '}
                          {formatShortDate(item.discovered_at ?? item.created_at)}
                        </p>
                        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px]">
                          <span
                            className={`inline-flex items-center gap-1 ${
                              item.website_url ? 'text-emerald-300' : 'text-amber-300'
                            }`}
                          >
                            <Globe className="h-3 w-3" />
                            {item.website_url ? 'Website listed' : item.website_status_label}
                          </span>
                          {item.public_phone ? (
                            <span className="inline-flex items-center gap-1 text-slate-300">
                              <Phone className="h-3 w-3" />
                              {item.public_phone}
                            </span>
                          ) : null}
                          {item.public_contact_email ? (
                            <span className="inline-flex items-center gap-1 text-slate-300">
                              <Mail className="h-3 w-3" />
                              {item.public_contact_email}
                            </span>
                          ) : null}
                        </div>
                      </div>
                      <div className="flex shrink-0 flex-col items-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleInspectBusiness(item.id)}
                          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-500/20"
                        >
                          Details
                        </button>
                        {item.osm_source_url ? (
                          <a
                            href={item.osm_source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-[11px] text-sky-300 hover:underline"
                          >
                            OSM
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : null}
                      </div>
                    </div>
                  </article>
                );
              })
            )}
          </div>
        ) : null}
      </div>

      <BusinessDetailPanel
        detail={detail}
        loading={detailLoading}
        error={detailError}
        saving={savingCrm}
        onClose={() => {
          setDetail(null);
          setDetailError(null);
        }}
        onSaveToCrm={(id) => void handleSaveSelectedToCrm([id])}
      />
    </div>
  );
}
