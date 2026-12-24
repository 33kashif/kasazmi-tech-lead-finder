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
