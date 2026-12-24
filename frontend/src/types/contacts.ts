export type ContactType =
  | 'general_email'
  | 'sales_email'
  | 'inquiry_email'
  | 'business_phone'
  | 'whatsapp_business'
  | 'contact_page'
  | 'social_link'
  | 'business_address';

export type VerificationStatus =
  | 'publicly_listed'
  | 'format_valid'
  | 'domain_verified'
  | 'website_verified'
  | 'unverified'
  | 'outdated';

export type ConfidenceLevel = 'high' | 'medium' | 'low';

export type ContactSourceType =
  | 'official_website'
  | 'contact_page'
  | 'about_page'
  | 'osm'
  | 'public_directory'
  | 'manual'
  | 'mock';

export type PreferredChannel =
  | 'email'
  | 'phone'
  | 'whatsapp_business'
  | 'contact_page'
  | 'social_link'
  | 'none';

export type ContactSortBy =
  | 'company_name'
  | 'recently_verified'
  | 'recently_discovered'
  | 'contacts_count';

export interface ContactSource {
  id: string;
  source_type: string;
  source_url: string;
  evidence_excerpt: string | null;
  discovered_at: string;
}

export interface ContactVerification {
  id: string;
  previous_status: string | null;
  new_status: string;
  method: string;
  note: string | null;
  checked_at: string;
}

export interface BusinessContact {
  id: string;
  company_id: string;
  contact_type: ContactType;
  contact_value: string;
  normalized_value: string;
  platform_label: string | null;
  verification_status: VerificationStatus;
  confidence_level: ConfidenceLevel;
  is_preferred: boolean;
  is_manually_edited: boolean;
  notes: string | null;
  discovered_at: string;
  last_verified_at: string | null;
  is_mock: boolean;
  sources: ContactSource[];
  verifications: ContactVerification[];
}

export interface ContactCompanySummary {
  company_id: string;
  company_name: string;
  industry: string | null;
  country: string;
  city: string;
  website_url: string | null;
  website_domain: string | null;
  primary_email: string | null;
  primary_phone: string | null;
  whatsapp_business: string | null;
  contact_page_url: string | null;
  top_verification_status: VerificationStatus | null;
  primary_source_url: string | null;
  last_verified_at: string | null;
  total_contacts: number;
  email_count: number;
  phone_count: number;
  social_count: number;
  preferred_contact_channel: string | null;
  contacted_at: string | null;
  saved_to_crm: boolean;
  is_mock: boolean;
}

export interface ContactSummaryStats {
  total_companies: number;
  companies_with_email: number;
  companies_with_phone: number;
  companies_with_whatsapp: number;
  companies_with_contact_page: number;
  total_contact_records: number;
  domain_or_website_verified: number;
}

export interface ContactDirectoryResponse {
  items: ContactCompanySummary[];
  total: number;
  limit: number;
  offset: number;
  stats: ContactSummaryStats;
  filters: {
    countries: string[];
    cities: string[];
    industries: string[];
  };
  verification_notice: string;
}

export interface CompanyContactProfileResponse {
  company_id: string;
  company_name: string;
  industry: string | null;
  country: string;
  city: string;
  full_address: string | null;
  website_url: string | null;
  website_domain: string | null;
  registry_number: string | null;
  crm_stage: string;
  saved_to_crm: boolean;
  do_not_contact: boolean;
  preferred_contact_channel: string | null;
  contacted_at: string | null;
  notes: string | null;
  is_mock: boolean;
  contacts: BusinessContact[];
  history: ContactVerification[];
  verification_notice: string;
}

export interface EnrichContactsResponse {
  company_id: string;
  company_name: string;
  osm_contacts_checked: number;
  contacts_created: number;
  contacts_updated: number;
  contacts_skipped_manual: number;
  duplicates_merged: number;
  pages_visited: string[];
  pages_from_cache: string[];
  robots_blocked_urls: string[];
  warnings: string[];
  skipped_reason: string | null;
  total_contacts_now: number;
}

export interface ContactQueryParams {
  search?: string;
  country?: string;
  city?: string;
  industry?: string;
  email_available?: 'all' | 'yes' | 'no';
  phone_available?: 'all' | 'yes' | 'no';
  website_available?: 'all' | 'yes' | 'no';
  verification_status?: string;
  data_type?: 'real' | 'mock' | 'all';
  sort_by?: ContactSortBy;
  limit?: number;
  offset?: number;
}

export interface ManualContactCreatePayload {
  contact_type: ContactType;
  contact_value: string;
  source_url: string;
  source_type?: ContactSourceType;
  platform_label?: string | null;
  verification_status?: VerificationStatus;
  confidence_level?: ConfidenceLevel;
  is_preferred?: boolean;
  notes?: string | null;
  evidence_excerpt?: string | null;
}

export interface ContactUpdatePayload {
  contact_value?: string;
  verification_status?: VerificationStatus;
  confidence_level?: ConfidenceLevel;
  platform_label?: string | null;
  is_preferred?: boolean;
  notes?: string | null;
  verification_note?: string | null;
}

export interface CompanyCrmPrepPayload {
  preferred_contact_channel?: PreferredChannel;
  contacted?: boolean;
  saved_to_crm?: boolean;
  notes?: string;
}

export interface ContactHistoryResponse {
  company_id: string;
  company_name: string;
  enrichment_runs: Array<{
    id: string;
    created_at: string;
    details: Record<string, unknown>;
  }>;
  verification_events: ContactVerification[];
}
