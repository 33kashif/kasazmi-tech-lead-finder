import type { DataFilter } from './discovery';
import type { PriorityTier } from './radar';

export type OpportunityType =
  | 'developer_hiring'
  | 'website_development'
  | 'software_development'
  | 'website_redesign'
  | 'ecommerce_development'
  | 'business_expansion'
  | 'technology_modernization';

export type SourceKey = 'remoteok' | 'arbeitnow' | 'remotive' | 'hn_hiring';
export type ConfidenceLevel = 'high' | 'medium' | 'low';
export type VerificationStatus =
  | 'confirmed_evidence'
  | 'inferred_opportunity'
  | 'unverified'
  | 'expired'
  | 'mock';
export type OpportunitySort =
  | 'newest_discovered'
  | 'newest_published'
  | 'highest_score'
  | 'highest_confidence';

export interface SourceCatalogItem {
  key: SourceKey;
  name: string;
  url: string;
  attribution: string;
  limitations: string;
}

export interface OpportunitiesMetaResponse {
  sources: SourceCatalogItem[];
  categories: Record<string, string>;
  policy_notice: string;
  max_age_days: number;
  rate_limit: {
    day_utc: string;
    requests_today: number;
    daily_max_requests: number;
    min_interval_seconds: number;
  };
}

export interface ScanOpportunitiesRequest {
  sources: SourceKey[];
  custom_rss_url?: string | null;
  default_country?: string;
  default_city?: string;
  location_keyword?: string | null;
  use_cache: boolean;
}

export interface ScanSourceResult {
  source: string;
  status: 'ok' | 'error';
  from_cache: boolean;
  items_fetched: number;
  opportunities_created: number;
  duplicates_skipped: number;
  message: string | null;
}

export interface ScanOpportunitiesResponse {
  scan_job_id: string;
  results: ScanSourceResult[];
  total_fetched: number;
  total_created: number;
  total_duplicates_skipped: number;
  signals_synced: number;
  scores_updated: number;
}

export interface PublicOpportunityItem {
  id: string;
  company_id: string;
  company_name: string;
  industry: string | null;
  country: string;
  city: string;
  opportunity_type: OpportunityType;
  opportunity_label: string;
  radar_category: string | null;
  contributes_to_score: boolean;
  title: string;
  short_description: string;
  classification_reason: string;
  evidence_excerpt: string | null;
  source_name: string;
  source_type: string;
  source_url: string;
  published_at: string | null;
  discovered_at: string;
  expires_at: string | null;
  confidence_level: ConfidenceLevel;
  confidence_score: number;
  verification_status: VerificationStatus;
  is_mock: boolean;
  radar_score: number | null;
  radar_tier: string | null;
}

export interface PublicOpportunityDetailResponse extends PublicOpportunityItem {
  company_website_url: string | null;
  company_website_status: string;
  company_crm_stage: string;
  radar_summary: string | null;
  radar_signal_points: number;
  radar_signal_expired: boolean;
}

export interface PublicOpportunitySummary {
  total: number;
  developer_hiring: number;
  website_projects: number;
  software_development: number;
  business_expansion: number;
}

export interface PublicOpportunityListResponse {
  items: PublicOpportunityItem[];
  total: number;
  limit: number;
  offset: number;
  summary: PublicOpportunitySummary;
  filter_options: {
    countries: string[];
    cities: string[];
    industries: string[];
  };
}

export interface OpportunityQueryParams {
  search?: string;
  country?: string;
  city?: string;
  industry?: string;
  opportunity_type?: OpportunityType | '';
  confidence_level?: ConfidenceLevel | '';
  priority?: PriorityTier | '';
  discovered_days?: number;
  data_type?: DataFilter;
  sort_by?: OpportunitySort;
}
