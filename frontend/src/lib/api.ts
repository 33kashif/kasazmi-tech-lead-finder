import type {
  CompanyContactProfileResponse,
  CompanyCrmPrepPayload,
  ContactDirectoryResponse,
  ContactHistoryResponse,
  ContactQueryParams,
  ContactUpdatePayload,
  EnrichContactsResponse,
  ManualContactCreatePayload,
  BusinessContact,
} from '../types/contacts';
import type {
  OpportunitiesMetaResponse,
  OpportunityQueryParams,
  PublicOpportunityDetailResponse,
  PublicOpportunityListResponse,
  ScanOpportunitiesRequest,
  ScanOpportunitiesResponse,
} from '../types/opportunities';
import type {
  AuditDetailResponse,
  AuditFilterCategory,
  AuditHistoryResponse,
  AuditListResponse,
  AuditStatusResponse,
  CompanyPickerItem,
} from '../types/audit';
import type {
  ContactFilter,
  DataFilter,
  DiscoverRequest,
  DiscoverRunResponse,
  DiscoveredBusinessDetailResponse,
  DiscoveredBusinessListResponse,
  DiscoveryMetaResponse,
  DiscoveryStatsResponse,
  SaveToCrmResponse,
  WebsiteFilter,
} from '../types/discovery';
import type {
  DuplicateListResponse,
  RadarListResponse,
  RadarOpportunityDetailResponse,
  RadarQueryParams,
  RecalculateResponse,
  SeedMockResponse,
} from '../types/radar';
import type { HealthResponse, RoadmapResponse } from '../types/system';

const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000/api/v1';

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, '');

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      Accept: 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  });

  if (!response.ok) {
    let detail = `API returned HTTP ${response.status} for ${path}`;
    try {
      const errorBody = (await response.json()) as { detail?: string };
      if (typeof errorBody.detail === 'string') {
        detail = errorBody.detail;
      }
    } catch {
      // Keep default HTTP status message.
    }
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/health', { method: 'GET', signal });
}

export function fetchRoadmap(signal?: AbortSignal): Promise<RoadmapResponse> {
  return requestJson<RoadmapResponse>('/roadmap', { method: 'GET', signal });
}

export function fetchRadarOpportunities(
  params: RadarQueryParams = {},
  signal?: AbortSignal,
): Promise<RadarListResponse> {
  const query = new URLSearchParams();
  if (params.search?.trim()) query.set('search', params.search.trim());
  if (params.industry) query.set('industry', params.industry);
  if (params.location) query.set('location', params.location);
  if (params.priority) query.set('priority', params.priority);
  if (typeof params.min_score === 'number' && params.min_score > 0) {
    query.set('min_score', String(params.min_score));
  }
  if (params.sort_by) query.set('sort_by', params.sort_by);
  query.set('limit', String(params.limit ?? 50));

  const qs = query.toString();
  return requestJson<RadarListResponse>(`/radar/opportunities${qs ? `?${qs}` : ''}`, {
    method: 'GET',
    signal,
  });
}

export function fetchRadarOpportunityDetail(
  companyId: string,
  signal?: AbortSignal,
): Promise<RadarOpportunityDetailResponse> {
  return requestJson<RadarOpportunityDetailResponse>(
    `/radar/opportunities/${encodeURIComponent(companyId)}`,
    { method: 'GET', signal },
  );
}

export function fetchDuplicates(signal?: AbortSignal): Promise<DuplicateListResponse> {
  return requestJson<DuplicateListResponse>('/radar/duplicates', { method: 'GET', signal });
}

export function seedMockRadarData(): Promise<SeedMockResponse> {
  return requestJson<SeedMockResponse>('/radar/seed-mock', { method: 'POST' });
}

export function recalculateRadarScores(): Promise<RecalculateResponse> {
  return requestJson<RecalculateResponse>('/radar/recalculate', {
    method: 'POST',
    body: JSON.stringify({}),
  });
}

// --- Phase 4: OpenStreetMap Business Discovery ---

export function fetchDiscoveryMeta(signal?: AbortSignal): Promise<DiscoveryMetaResponse> {
  return requestJson<DiscoveryMetaResponse>('/discovery/meta', { method: 'GET', signal });
}

export function fetchDiscoveryStats(signal?: AbortSignal): Promise<DiscoveryStatsResponse> {
  return requestJson<DiscoveryStatsResponse>('/discovery/stats', { method: 'GET', signal });
}

export function runOsmDiscovery(payload: DiscoverRequest): Promise<DiscoverRunResponse> {
  return requestJson<DiscoverRunResponse>('/discovery/discover', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export interface DiscoveryQueryParams {
  search?: string;
  industry?: string;
  city?: string;
  country?: string;
  website?: WebsiteFilter;
  contact?: ContactFilter;
  data_type?: DataFilter;
  limit?: number;
  offset?: number;
}

export function fetchDiscoveredBusinesses(
  params: DiscoveryQueryParams = {},
  signal?: AbortSignal,
): Promise<DiscoveredBusinessListResponse> {
  const query = new URLSearchParams();
  if (params.search?.trim()) query.set('search', params.search.trim());
  if (params.industry) query.set('industry', params.industry);
  if (params.city) query.set('city', params.city);
  if (params.country) query.set('country', params.country);
  if (params.website && params.website !== 'all') query.set('website', params.website);
  if (params.contact && params.contact !== 'all') query.set('contact', params.contact);
  if (params.data_type) query.set('data_type', params.data_type);
  query.set('limit', String(params.limit ?? 100));
  query.set('offset', String(params.offset ?? 0));

  const qs = query.toString();
  return requestJson<DiscoveredBusinessListResponse>(
    `/discovery/businesses${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal },
  );
}

export function fetchDiscoveredBusinessDetail(
  companyId: string,
  signal?: AbortSignal,
): Promise<DiscoveredBusinessDetailResponse> {
  return requestJson<DiscoveredBusinessDetailResponse>(
    `/discovery/businesses/${encodeURIComponent(companyId)}`,
    { method: 'GET', signal },
  );
}

export function saveBusinessesToCrm(companyIds: string[]): Promise<SaveToCrmResponse> {
  return requestJson<SaveToCrmResponse>('/discovery/save-to-crm', {
    method: 'POST',
    body: JSON.stringify({ company_ids: companyIds }),
  });
}

// --- Phase 5: Website Auditing ---

export async function fetchCompaniesForAudit(
  search?: string,
  signal?: AbortSignal,
): Promise<CompanyPickerItem[]> {
  const query = new URLSearchParams({ limit: '100' });
  if (search?.trim()) query.set('search', search.trim());
  const res = await requestJson<{ items: CompanyPickerItem[] }>(
    `/companies?${query.toString()}`,
    { method: 'GET', signal },
  );
  return res.items;
}

export function startWebsiteAudit(
  companyId: string,
  websiteUrl?: string,
): Promise<AuditStatusResponse> {
  return requestJson<AuditStatusResponse>('/audits', {
    method: 'POST',
    body: JSON.stringify({ company_id: companyId, website_url: websiteUrl || null }),
  });
}

export function fetchAudits(
  params: { filter?: AuditFilterCategory; search?: string; data_type?: DataFilter } = {},
  signal?: AbortSignal,
): Promise<AuditListResponse> {
  const query = new URLSearchParams();
  if (params.filter && params.filter !== 'all') query.set('filter', params.filter);
  if (params.search?.trim()) query.set('search', params.search.trim());
  if (params.data_type) query.set('data_type', params.data_type);
  const qs = query.toString();
  return requestJson<AuditListResponse>(`/audits${qs ? `?${qs}` : ''}`, {
    method: 'GET',
    signal,
  });
}

export function fetchAuditStatus(
  auditId: string,
  signal?: AbortSignal,
): Promise<AuditStatusResponse> {
  return requestJson<AuditStatusResponse>(`/audits/${encodeURIComponent(auditId)}/status`, {
    method: 'GET',
    signal,
  });
}

export function fetchAuditDetail(
  auditId: string,
  signal?: AbortSignal,
): Promise<AuditDetailResponse> {
  return requestJson<AuditDetailResponse>(`/audits/${encodeURIComponent(auditId)}`, {
    method: 'GET',
    signal,
  });
}

export function fetchCompanyAuditHistory(
  companyId: string,
  signal?: AbortSignal,
): Promise<AuditHistoryResponse> {
  return requestJson<AuditHistoryResponse>(
    `/audits/company/${encodeURIComponent(companyId)}/history`,
    { method: 'GET', signal },
  );
}

export function getAuditReportPdfUrl(auditId: string): string {
  return `${API_BASE_URL}/audits/${encodeURIComponent(auditId)}/report`;
}

// --- Phase 6: Public Hiring & Growth Opportunity Discovery ---

export function fetchOpportunitiesMeta(signal?: AbortSignal): Promise<OpportunitiesMetaResponse> {
  return requestJson<OpportunitiesMetaResponse>('/opportunities/meta', { method: 'GET', signal });
}

export function scanPublicOpportunities(
  payload: ScanOpportunitiesRequest,
): Promise<ScanOpportunitiesResponse> {
  return requestJson<ScanOpportunitiesResponse>('/opportunities/scan', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchPublicOpportunities(
  params: OpportunityQueryParams = {},
  signal?: AbortSignal,
): Promise<PublicOpportunityListResponse> {
  const query = new URLSearchParams();
  if (params.search?.trim()) query.set('search', params.search.trim());
  if (params.country) query.set('country', params.country);
  if (params.city) query.set('city', params.city);
  if (params.industry) query.set('industry', params.industry);
  if (params.opportunity_type) query.set('opportunity_type', params.opportunity_type);
  if (params.confidence_level) query.set('confidence_level', params.confidence_level);
  if (params.priority) query.set('priority', params.priority);
  if (params.discovered_days) query.set('discovered_days', String(params.discovered_days));
  if (params.data_type) query.set('data_type', params.data_type);
  if (params.sort_by) query.set('sort_by', params.sort_by);
  query.set('limit', '100');

  const qs = query.toString();
  return requestJson<PublicOpportunityListResponse>(
    `/opportunities${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal },
  );
}

export function fetchPublicOpportunityDetail(
  opportunityId: string,
  signal?: AbortSignal,
): Promise<PublicOpportunityDetailResponse> {
  return requestJson<PublicOpportunityDetailResponse>(
    `/opportunities/${encodeURIComponent(opportunityId)}`,
    { method: 'GET', signal },
  );
}

// --- Phase 7: Public Business Contact Intelligence ---

export function fetchContactsDirectory(
  params: ContactQueryParams = {},
  signal?: AbortSignal,
): Promise<ContactDirectoryResponse> {
  const query = new URLSearchParams();
  if (params.search?.trim()) query.set('search', params.search.trim());
  if (params.country) query.set('country', params.country);
  if (params.city) query.set('city', params.city);
  if (params.industry) query.set('industry', params.industry);
  if (params.email_available === 'yes') query.set('email_available', 'true');
  if (params.email_available === 'no') query.set('email_available', 'false');
  if (params.phone_available === 'yes') query.set('phone_available', 'true');
  if (params.phone_available === 'no') query.set('phone_available', 'false');
  if (params.website_available === 'yes') query.set('website_available', 'true');
  if (params.website_available === 'no') query.set('website_available', 'false');
  if (params.verification_status) query.set('verification_status', params.verification_status);
  if (params.data_type) query.set('data_type', params.data_type);
  if (params.sort_by) query.set('sort_by', params.sort_by);
  query.set('limit', String(params.limit ?? 20));
  query.set('offset', String(params.offset ?? 0));

  const qs = query.toString();
  return requestJson<ContactDirectoryResponse>(`/contacts${qs ? `?${qs}` : ''}`, {
    method: 'GET',
    signal,
  });
}

export function fetchCompanyContactProfile(
  companyId: string,
  signal?: AbortSignal,
): Promise<CompanyContactProfileResponse> {
  return requestJson<CompanyContactProfileResponse>(
    `/contacts/companies/${encodeURIComponent(companyId)}`,
    { method: 'GET', signal },
  );
}

export function enrichCompanyContacts(
  companyId: string,
  useCache = true,
): Promise<EnrichContactsResponse> {
  return requestJson<EnrichContactsResponse>(
    `/contacts/companies/${encodeURIComponent(companyId)}/enrich`,
    { method: 'POST', body: JSON.stringify({ use_cache: useCache }) },
  );
}

export function addManualContact(
  companyId: string,
  payload: ManualContactCreatePayload,
): Promise<BusinessContact> {
  return requestJson<BusinessContact>(
    `/contacts/companies/${encodeURIComponent(companyId)}`,
    { method: 'POST', body: JSON.stringify(payload) },
  );
}

export function updateBusinessContact(
  contactId: string,
  payload: ContactUpdatePayload,
): Promise<BusinessContact> {
  return requestJson<BusinessContact>(`/contacts/${encodeURIComponent(contactId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function updateCompanyCrmPrep(
  companyId: string,
  payload: CompanyCrmPrepPayload,
): Promise<CompanyContactProfileResponse> {
  return requestJson<CompanyContactProfileResponse>(
    `/contacts/companies/${encodeURIComponent(companyId)}/crm-prep`,
    { method: 'PATCH', body: JSON.stringify(payload) },
  );
}

export function fetchCompanyContactHistory(
  companyId: string,
  signal?: AbortSignal,
): Promise<ContactHistoryResponse> {
  return requestJson<ContactHistoryResponse>(
    `/contacts/companies/${encodeURIComponent(companyId)}/history`,
    { method: 'GET', signal },
  );
}
