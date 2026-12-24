export type AuditStatus = 'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'blocked';
export type AuditFilterCategory =
  | 'all'
  | 'healthy'
  | 'needs_improvement'
  | 'critical'
  | 'not_completed';

export interface AuditIssueItem {
  code?: string;
  category?: string;
  severity?: string;
  status?: 'confirmed_issue' | 'potential_issue' | 'not_completed' | string;
  title?: string;
  label?: string;
  evidence?: string;
  recommendation?: string;
}

export interface AuditCheckItem {
  check: string;
  status: 'passed' | 'confirmed_issue' | 'potential_issue' | 'not_completed' | string;
  detail: string;
}

export interface AuditSummaryItem {
  id: string;
  company_id: string;
  company_name: string;
  industry: string | null;
  city: string;
  country: string;
  is_mock: boolean;
  audited_url: string;
  final_url: string | null;
  audit_engine: string;
  audit_status: AuditStatus;
  is_reachable: boolean | null;
  http_status: number | null;
  redirect_count: number;
  response_time_ms: number | null;
  has_https: boolean | null;
  ssl_valid: boolean | null;
  mobile_friendly: boolean | null;
  overall_health_score: number | null;
  performance_score: number | null;
  seo_score: number | null;
  mobile_score: number | null;
  accessibility_score: number | null;
  best_practices_score: number | null;
  broken_links_count: number;
  issues_count: number;
  confirmed_issues_count: number;
  duration_ms: number | null;
  error_message: string | null;
  has_report: boolean;
  audited_at: string;
}

export interface AuditDetailResponse extends AuditSummaryItem {
  page_size_bytes: number | null;
  resource_count: number | null;
  ssl_expires_at: string | null;
  robots_allowed: boolean | null;
  sitemap_found: boolean | null;
  detected_tech: string[] | Record<string, unknown> | null;
  issues_json: AuditIssueItem[] | Record<string, unknown> | null;
  security_json: Record<string, unknown> | null;
  seo_json: Record<string, unknown> | null;
  mobile_json: Record<string, unknown> | null;
  performance_json: Record<string, unknown> | null;
  recommendations_json: Array<{
    priority?: string;
    category?: string;
    title?: string;
    action?: string;
  }> | null;
  checks_summary_json: AuditCheckItem[] | null;
  radar_signals_created: Array<{
    signal_code: string;
    title: string;
    base_points: number;
    confidence: number;
    evidence_summary: string | null;
  }>;
  radar_score: number | null;
  radar_tier: string | null;
}

export interface AuditStatusResponse {
  id: string;
  company_id: string;
  audited_url: string;
  audit_status: AuditStatus;
  overall_health_score: number | null;
  duration_ms: number | null;
  error_message: string | null;
  audited_at: string;
}

export interface AuditListResponse {
  items: AuditSummaryItem[];
  total: number;
  stats: {
    total: number;
    healthy: number;
    needs_improvement: number;
    critical: number;
    not_completed: number;
  };
}

export interface AuditHistoryResponse {
  company_id: string;
  company_name: string;
  audits: AuditSummaryItem[];
}

export interface CompanyPickerItem {
  id: string;
  legal_name: string;
  website_url: string | null;
  city: string;
  country: string;
  is_mock: boolean;
}
