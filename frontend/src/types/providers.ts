export interface ProviderStatusItem {
  provider_key: string;
  display_name: string;
  requires_api_key: boolean;
  connected: boolean;
  last_success_at: string | null;
  last_error_at: string | null;
  last_error_message: string | null;
  last_http_status: number | null;
  records_retrieved_total: number;
  requests_made_total: number;
  api_usage_note: string | null;
  fix_hint: string | null;
}

export interface ProviderProbeResponse {
  provider_key: string;
  connected: boolean;
  message: string;
  fix_hint: string | null;
}
