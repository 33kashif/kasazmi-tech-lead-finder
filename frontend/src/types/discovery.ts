export type IndustryKey =
  | 'security'
  | 'cleaning'
  | 'maintenance'
  | 'construction'
  | 'real_estate'
  | 'logistics';

export type WebsiteFilter = 'all' | 'available' | 'not_found';
export type ContactFilter = 'all' | 'any' | 'email' | 'phone';
export type DataFilter = 'real' | 'mock' | 'all';

export interface AreaPresetItem {
  id: string;
  label: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
  default_radius_km: number;
}

export interface IndustryOptionItem {
  key: IndustryKey;
  label: string;
}

export interface RateLimitStats {
  day_utc: string;
  requests_today: number;
  daily_max_requests: number;
  min_interval_seconds: number;
}

export interface DiscoveryMetaResponse {
  default_country: string;
  default_area_id: string;
  areas: AreaPresetItem[];
  industries: IndustryOptionItem[];
  attribution_text: string;
  license_url: string;
  completeness_notice: string;
  rate_limit: RateLimitStats;
}

export interface DiscoverRequest {
  area_id?: string | null;
  city: string;
  country: string;
  latitude?: number | null;
  longitude?: number | null;
  radius_km: number;
  industries: IndustryKey[];
  business_name?: string | null;
  provider?: 'osm' | 'tavily' | 'both';
  use_cache: boolean;
  max_elements?: number;
}

export interface DiscoverRunResponse {
  scan_job_id: string;
  from_cache: boolean;
  query_summary: string;
  attribution_text: string;
  license_url: string;
  completeness_notice: string;
  items_fetched: number;
  companies_created: number;
  companies_updated: number;
  duplicates_skipped: number;
  signals_created: number;
  scores_calculated: number;
  discovered_at: string;
  providers_used?: Array<{ provider: string; status: string; from_cache: boolean; count: number }>;
  provider_errors?: Array<{ provider: string; error: string; fix: string }>;
}

export interface FitScoreBucket {
  key: string;
  label: string;
  points: number;
  max_points: number;
  evidence: string;
  source_urls: string[];
}

export interface FitScoreBreakdown {
  total_score: number;
  priority_label: string;
  disclaimer: string;
  buckets: FitScoreBucket[];
}

export interface DiscoveredBusinessItem {
  id: string;
  legal_name: string;
  industry: string | null;
  city: string;
  country: string;
  full_address: string | null;
  latitude: number | null;
  longitude: number | null;
  website_url: string | null;
  website_status: string;
  website_status_label: string;
  public_phone: string | null;
  public_contact_email: string | null;
  osm_id: string | null;
  osm_source_url: string | null;
  attribution_text: string | null;
  crm_stage: string;
  saved_to_crm: boolean;
  is_mock: boolean;
  data_status?: 'REAL' | 'MOCK' | 'TEST';
  business_description?: string | null;
  radar_score: number | null;
  radar_tier: string | null;
  has_unverified_signals: boolean;
  discovered_at: string | null;
  last_seen_at: string | null;
  created_at: string;
}

export interface DiscoveredBusinessListResponse {
  items: DiscoveredBusinessItem[];
  total: number;
  limit: number;
  offset: number;
  filter_options: {
    industries: string[];
    cities: string[];
    countries: string[];
  };
  attribution_text: string;
  license_url: string;
}

export interface DiscoveredBusinessDetailResponse extends DiscoveredBusinessItem {
  website_domain: string | null;
  notes: string | null;
  manually_edited_fields: string[];
  sources: Array<{
    id: string;
    source_type: string;
    source_name: string;
    source_url: string;
    attribution_text: string | null;
    is_mock: boolean;
    fetched_at: string;
  }>;
  radar_summary: string | null;
  radar_signals: Array<{
    signal_code: string;
    category: string;
    title: string;
    evidence_summary?: string | null;
    source_url: string;
    effective_points: number;
    is_verified?: boolean;
    expired?: boolean;
  }>;
  fit_score?: FitScoreBreakdown | null;
}

export interface SaveToCrmResponse {
  saved_count: number;
  already_saved_count: number;
  missing_ids: string[];
}

export interface DiscoveryStatsResponse {
  total_real_businesses: number;
  total_mock_businesses: number;
  with_website: number;
  website_not_found: number;
  with_contact_info: number;
  with_email: number;
  with_phone: number;
  with_coordinates: number;
  saved_to_crm: number;
  cached_queries: number;
  recent_scans: Array<{
    id: string;
    status: string;
    items_fetched: number;
    companies_created: number;
    duplicates_merged: number;
    query_params: Record<string, unknown> | null;
    finished_at: string | null;
    error_message: string | null;
  }>;
  attribution_text: string;
  rate_limit: RateLimitStats;
}
