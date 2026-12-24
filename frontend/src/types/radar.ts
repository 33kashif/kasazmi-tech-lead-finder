export type PriorityTier = 'hot' | 'warm' | 'watch';
export type SortOption = 'score_desc' | 'newest_signal';

export interface SignalChip {
  category: string;
  title: string;
  effective_points: number;
  expired: boolean;
  detected_at: string;
}

export interface RadarOpportunityItem {
  company_id: string;
  legal_name: string;
  industry: string | null;
  country: string;
  city: string;
  website_url: string | null;
  website_status: string;
  total_score: number;
  priority_tier: PriorityTier;
  recommended_service: string | null;
  summary_text: string | null;
  top_signals: SignalChip[];
  active_signal_count: number;
  newest_signal_at: string | null;
  calculated_at: string;
  is_mock: boolean;
  has_duplicate_warning: boolean;
}

export interface RadarSummaryStats {
  total_opportunities: number;
  hot_count: number;
  warm_count: number;
  watch_count: number;
  avg_score: number;
  mock_count: number;
  duplicate_alerts_count: number;
}

export interface RadarFilterOptions {
  industries: string[];
  locations: string[];
}

export interface RadarListResponse {
  items: RadarOpportunityItem[];
  total: number;
  limit: number;
  offset: number;
  summary: RadarSummaryStats;
  filter_options: RadarFilterOptions;
  scoring_weights: Record<string, number>;
  contains_mock_data: boolean;
}

export interface CategoryScoreSummary {
  label: string;
  cap: number;
  uncapped_points: number;
  points: number;
  capped_out: boolean;
  signal_count: number;
}

export interface EvaluatedSignalItem {
  signal_code: string;
  category: string;
  title: string;
  evidence_summary: string | null;
  source_url: string;
  base_points: number;
  confidence: number;
  age_days: number;
  freshness_factor: number;
  expired: boolean;
  is_verified?: boolean;
  effective_points: number;
  detected_at: string;
}

export interface CompanySourceItem {
  id: string;
  source_type: string;
  source_name: string;
  source_url: string;
  attribution_text: string | null;
  is_mock: boolean;
  fetched_at: string;
}

export interface WebsiteAuditIssue {
  code?: string;
  severity?: string;
  label?: string;
}

export interface WebsiteAuditSnapshot {
  audited_url: string;
  audit_engine: string;
  is_reachable: boolean | null;
  http_status: number | null;
  has_https: boolean | null;
  ssl_valid: boolean | null;
  mobile_friendly: boolean | null;
  performance_score: number | null;
  seo_score: number | null;
  accessibility_score: number | null;
  best_practices_score: number | null;
  broken_links_count: number;
  detected_tech: string[] | Record<string, unknown> | null;
  issues_json: WebsiteAuditIssue[] | Record<string, unknown> | null;
  is_mock: boolean;
  audited_at: string;
}

export interface DuplicatePairItem {
  company_a_id: string;
  company_a_name: string;
  company_b_id: string;
  company_b_name: string;
  confidence: number;
  match_type: string;
  recommended_action: 'merge_candidate' | 'review_possible';
  reasons: string[];
  is_mock_pair: boolean;
}

export interface DuplicateListResponse {
  total_pairs: number;
  pairs: DuplicatePairItem[];
}

export interface RadarOpportunityDetailResponse {
  company_id: string;
  legal_name: string;
  industry: string | null;
  country: string;
  city: string;
  full_address: string | null;
  website_url: string | null;
  website_domain: string | null;
  website_status: string;
  incorporated_date: string | null;
  public_contact_email: string | null;
  public_phone: string | null;
  crm_stage: string;
  notes: string | null;
  is_mock: boolean;

  total_score: number;
  raw_capped_sum: number;
  priority_tier: PriorityTier;
  analysis_engine: string;
  scoring_version: string;
  summary_text: string | null;
  recommended_service: string | null;
  calculated_at: string;

  formula: string;
  categories: Record<string, CategoryScoreSummary>;
  signals: EvaluatedSignalItem[];
  sources: CompanySourceItem[];
  latest_audit: WebsiteAuditSnapshot | null;
  duplicate_warnings: DuplicatePairItem[];
}

export interface SeedMockResponse {
  scan_job_id: string;
  dataset: string;
  is_mock: boolean;
  companies_created: number;
  companies_existing: number;
  signals_upserted: number;
  scores_updated: number;
}

export interface RecalculateResponse {
  companies_scored: number;
  scores_created: number;
  scores_updated: number;
  scoring_version: string;
}

export interface RadarQueryParams {
  search?: string;
  industry?: string;
  location?: string;
  priority?: PriorityTier | '';
  min_score?: number;
  sort_by?: SortOption;
  limit?: number;
}
