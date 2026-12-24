import { useCallback, useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Mail,
  MessageCircle,
  Phone,
  RefreshCw,
  Search,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { CompanyContactProfile } from '../components/contacts/CompanyContactProfile';
import { StatusBadge } from '../components/ui/StatusBadge';
import { enrichCompanyContacts, fetchContactsDirectory } from '../lib/api';
import type {
  ContactDirectoryResponse,
  ContactQueryParams,
  ContactSortBy,
  VerificationStatus,
} from '../types/contacts';

const PAGE_SIZE = 20;

const VERIFICATION_OPTIONS: Array<{ value: VerificationStatus; label: string }> = [
  { value: 'domain_verified', label: 'Domain Verified' },
  { value: 'website_verified', label: 'Website Verified' },
  { value: 'publicly_listed', label: 'Publicly Listed' },
  { value: 'format_valid', label: 'Format Valid' },
  { value: 'unverified', label: 'Unverified' },
  { value: 'outdated', label: 'Outdated' },
];

function badgeToneForStatus(
  status: VerificationStatus | null,
): 'emerald' | 'sky' | 'amber' | 'slate' | 'rose' {
  switch (status) {
    case 'domain_verified':
    case 'website_verified':
      return 'emerald';
    case 'publicly_listed':
      return 'sky';
    case 'format_valid':
      return 'amber';
    case 'outdated':
      return 'rose';
    default:
      return 'slate';
  }
}

export function ContactsPage() {
  const [selectedCompanyId, setSelectedCompanyId] = useState<string | null>(null);
  const [directory, setDirectory] = useState<ContactDirectoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [enrichingId, setEnrichingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState('');
  const [country, setCountry] = useState('');
  const [city, setCity] = useState('');
  const [industry, setIndustry] = useState('');
  const [emailAvailable, setEmailAvailable] = useState<'all' | 'yes' | 'no'>('all');
  const [phoneAvailable, setPhoneAvailable] = useState<'all' | 'yes' | 'no'>('all');
  const [websiteAvailable, setWebsiteAvailable] = useState<'all' | 'yes' | 'no'>('all');
  const [verificationStatus, setVerificationStatus] = useState('');
  const [dataType, setDataType] = useState<'all' | 'real' | 'mock'>('all');
  const [sortBy, setSortBy] = useState<ContactSortBy>('company_name');
  const [offset, setOffset] = useState(0);

  const loadDirectory = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      const params: ContactQueryParams = {
        search,
        country: country || undefined,
        city: city || undefined,
        industry: industry || undefined,
        email_available: emailAvailable,
        phone_available: phoneAvailable,
        website_available: websiteAvailable,
        verification_status: verificationStatus || undefined,
        data_type: dataType,
        sort_by: sortBy,
        limit: PAGE_SIZE,
        offset,
      };
      try {
        const res = await fetchContactsDirectory(params, signal);
        setDirectory(res);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load contacts directory.');
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [
      search,
      country,
      city,
      industry,
      emailAvailable,
      phoneAvailable,
      websiteAvailable,
      verificationStatus,
      dataType,
      sortBy,
      offset,
    ],
  );

  useEffect(() => {
    if (selectedCompanyId) return;
    const controller = new AbortController();
    void loadDirectory(controller.signal);
    return () => controller.abort();
  }, [loadDirectory, selectedCompanyId]);

  const handleRowEnrich = async (companyId: string, name: string) => {
    setEnrichingId(companyId);
    setFeedback(null);
    setError(null);
    try {
      const res = await enrichCompanyContacts(companyId, true);
      setFeedback(
        `${name}: +${res.contacts_created} new, ${res.duplicates_merged} deduplicated, ${res.pages_visited.length} fetched, ${res.pages_from_cache.length} cached.${res.skipped_reason ? ` (${res.skipped_reason})` : ''}`,
      );
      await loadDirectory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Enrichment failed.');
    } finally {
      setEnrichingId(null);
    }
  };

  if (selectedCompanyId) {
    return (
      <CompanyContactProfile
        companyId={selectedCompanyId}
        onBack={() => {
          setSelectedCompanyId(null);
          void loadDirectory();
        }}
      />
    );
  }

  const stats = directory?.stats;
  const total = directory?.total ?? 0;
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + PAGE_SIZE, total);

  return (
    <div className="space-y-5">
      {/* Privacy & Verification Guardrail Banner */}
      <div className="flex items-start gap-3 rounded-2xl border border-emerald-500/25 bg-emerald-500/5 p-4 text-xs leading-relaxed text-emerald-100">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
        <div>
          <p className="font-semibold text-emerald-200">
            Business-Level Public Contacts Only · Zero Email Guessing · Zero Auto-Sending
          </p>
          <p className="mt-0.5 text-emerald-100/80">
            {directory?.verification_notice ||
              'Collects only publicly published business emails, office phones, explicit WhatsApp Business links, contact pages, and official social profiles while respecting robots.txt.'}
          </p>
        </div>
      </div>

      {/* KPI Summary Cards */}
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: 'Companies Listed', value: stats?.total_companies ?? 0, icon: UserCheck },
          { label: 'With Business Email', value: stats?.companies_with_email ?? 0, icon: Mail },
          { label: 'With Public Phone', value: stats?.companies_with_phone ?? 0, icon: Phone },
          { label: 'WhatsApp Business', value: stats?.companies_with_whatsapp ?? 0, icon: MessageCircle },
          {
            label: 'Domain/Site Verified',
            value: stats?.domain_or_website_verified ?? 0,
            icon: ShieldCheck,
          },
        ].map(({ label, value, icon: Icon }) => (
          <div key={label} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>{label}</span>
              <Icon className="h-4 w-4 text-emerald-300" />
            </div>
            <p className="mt-2 text-2xl font-bold text-white">{value}</p>
          </div>
        ))}
      </section>

      {/* Filters & Search Bar */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder="Search company, email, phone, website, or city…"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pr-3 pl-9 text-sm text-white placeholder:text-slate-500"
            />
          </div>

          <select
            value={dataType}
            onChange={(e) => {
              setDataType(e.target.value as 'all' | 'real' | 'mock');
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="all">Data: REAL &amp; MOCK</option>
            <option value="real">REAL public data only</option>
            <option value="mock">MOCK test data only</option>
          </select>

          <select
            value={sortBy}
            onChange={(e) => {
              setSortBy(e.target.value as ContactSortBy);
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="company_name">Sort: Company Name</option>
            <option value="recently_verified">Sort: Recently Verified</option>
            <option value="recently_discovered">Sort: Recently Discovered</option>
            <option value="contacts_count">Sort: Most Contacts</option>
          </select>
        </div>

        <div className="mt-3 grid gap-2.5 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-7">
          <select
            value={country}
            onChange={(e) => {
              setCountry(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Countries</option>
            {(directory?.filters.countries ?? []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <select
            value={city}
            onChange={(e) => {
              setCity(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Cities</option>
            {(directory?.filters.cities ?? []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <select
            value={industry}
            onChange={(e) => {
              setIndustry(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Industries</option>
            {(directory?.filters.industries ?? []).map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>

          <select
            value={emailAvailable}
            onChange={(e) => {
              setEmailAvailable(e.target.value as 'all' | 'yes' | 'no');
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="all">Email: Any</option>
            <option value="yes">Email Available</option>
            <option value="no">No Email Listed</option>
          </select>

          <select
            value={phoneAvailable}
            onChange={(e) => {
              setPhoneAvailable(e.target.value as 'all' | 'yes' | 'no');
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="all">Phone: Any</option>
            <option value="yes">Phone Available</option>
            <option value="no">No Phone Listed</option>
          </select>

          <select
            value={websiteAvailable}
            onChange={(e) => {
              setWebsiteAvailable(e.target.value as 'all' | 'yes' | 'no');
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="all">Website: Any</option>
            <option value="yes">Website Available</option>
            <option value="no">No Website Found</option>
          </select>

          <select
            value={verificationStatus}
            onChange={(e) => {
              setVerificationStatus(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Statuses</option>
            {VERIFICATION_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </section>

      {feedback ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200">
          {feedback}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      {/* Directory Table */}
      <section className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-950/70 text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Company</th>
                <th className="px-4 py-3">Location &amp; Website</th>
                <th className="px-4 py-3">Public Email</th>
                <th className="px-4 py-3">Phone / WhatsApp</th>
                <th className="px-4 py-3">Status &amp; Source</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {loading && !directory ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                    Loading contact intelligence directory…
                  </td>
                </tr>
              ) : directory && directory.items.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                    No companies match the selected filters.
                  </td>
                </tr>
              ) : (
                (directory?.items ?? []).map((row) => (
                  <tr key={row.company_id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-medium text-white">{row.company_name}</span>
                        <StatusBadge tone={row.is_mock ? 'amber' : 'emerald'}>
                          {row.is_mock ? 'MOCK' : 'REAL'}
                        </StatusBadge>
                      </div>
                      <p className="mt-0.5 text-xs text-slate-400">
                        {row.industry || 'General'} · {row.total_contacts} record(s)
                        {row.contacted_at ? ' · Contacted' : ''}
                      </p>
                    </td>

                    <td className="px-4 py-3 text-xs text-slate-300">
                      <p>{[row.city, row.country].filter(Boolean).join(', ') || '—'}</p>
                      {row.website_url ? (
                        <a
                          href={row.website_url}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-0.5 inline-flex items-center gap-1 text-emerald-300 hover:underline"
                        >
                          {row.website_domain || row.website_url}
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : (
                        <p className="mt-0.5 text-slate-500">No website listed</p>
                      )}
                    </td>

                    <td className="px-4 py-3 text-xs text-slate-200">
                      {row.primary_email ? (
                        <span className="break-all">{row.primary_email}</span>
                      ) : (
                        <span className="text-slate-500">—</span>
                      )}
                    </td>

                    <td className="px-4 py-3 text-xs text-slate-200">
                      <div>{row.primary_phone || <span className="text-slate-500">—</span>}</div>
                      {row.whatsapp_business ? (
                        <div className="mt-0.5 text-emerald-300">WA: {row.whatsapp_business}</div>
                      ) : null}
                    </td>

                    <td className="px-4 py-3 text-xs">
                      {row.top_verification_status ? (
                        <StatusBadge tone={badgeToneForStatus(row.top_verification_status)}>
                          {row.top_verification_status.replace(/_/g, ' ')}
                        </StatusBadge>
                      ) : (
                        <StatusBadge tone="slate">Not enriched</StatusBadge>
                      )}
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                        {row.primary_source_url ? (
                          <a
                            href={row.primary_source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-0.5 text-sky-300 hover:underline"
                          >
                            Source <ExternalLink className="h-2.5 w-2.5" />
                          </a>
                        ) : null}
                        {row.contact_page_url ? (
                          <a
                            href={row.contact_page_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-0.5 text-emerald-300 hover:underline"
                          >
                            Contact Page <ExternalLink className="h-2.5 w-2.5" />
                          </a>
                        ) : null}
                        {row.last_verified_at ? (
                          <span>{new Date(row.last_verified_at).toLocaleDateString()}</span>
                        ) : null}
                      </div>
                    </td>

                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          disabled={enrichingId === row.company_id}
                          onClick={() => void handleRowEnrich(row.company_id, row.company_name)}
                          className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-500/20 disabled:opacity-50"
                        >
                          <RefreshCw
                            className={`h-3 w-3 ${enrichingId === row.company_id ? 'animate-spin' : ''}`}
                          />
                          Find Contacts
                        </button>
                        <button
                          type="button"
                          onClick={() => setSelectedCompanyId(row.company_id)}
                          className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
                        >
                          Profile
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 px-4 py-3 text-xs text-slate-400">
          <span>
            Showing {pageStart}–{pageEnd} of {total} companies
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" /> Prev
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total}
              onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              Next <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
