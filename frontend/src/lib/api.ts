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
