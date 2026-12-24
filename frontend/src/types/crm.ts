export type CrmStage =
  | 'new'
  | 'researching'
  | 'qualified'
  | 'contacted'
  | 'follow_up_required'
  | 'interested'
  | 'proposal_sent'
  | 'negotiation'
  | 'converted'
  | 'lost';

export const CRM_STAGES: Array<{ key: CrmStage; label: string; tone: 'slate' | 'sky' | 'emerald' | 'amber' | 'rose' }> = [
  { key: 'new', label: 'New', tone: 'slate' },
  { key: 'researching', label: 'Researching', tone: 'sky' },
  { key: 'qualified', label: 'Qualified', tone: 'emerald' },
  { key: 'contacted', label: 'Contacted', tone: 'sky' },
  { key: 'follow_up_required', label: 'Follow-up Req.', tone: 'amber' },
  { key: 'interested', label: 'Interested', tone: 'emerald' },
  { key: 'proposal_sent', label: 'Proposal Sent', tone: 'amber' },
  { key: 'negotiation', label: 'Negotiation', tone: 'amber' },
  { key: 'converted', label: 'Converted', tone: 'emerald' },
  { key: 'lost', label: 'Lost', tone: 'rose' },
];

export function stageLabel(stage: string): string {
  return CRM_STAGES.find((s) => s.key === stage)?.label ?? stage.replace(/_/g, ' ');
}

export type LeadPriority = 'high' | 'medium' | 'low';

export type LeadSource =
  | 'manual'
  | 'radar'
  | 'osm_discovery'
  | 'public_opportunity'
  | 'contact_intel';

export type FollowUpStatus = 'pending' | 'completed' | 'cancelled';

export type DraftTemplateKey =
  | 'website_development'
  | 'website_redesign'
  | 'website_maintenance'
  | 'business_proposal'
  | 'ecommerce_development'
  | 'custom_software'
  | 'follow_up'
  | 'proposal_follow_up';

export type ApprovalStatus = 'draft' | 'approved' | 'rejected' | 'suppressed';

export interface CrmLead {
  id: string;
  company_id: string;
  company_name: string;
  industry: string | null;
  website_url: string | null;
  country: string;
  city: string;
  business_email: string | null;
  business_phone: string | null;
  contact_source: string | null;
  lead_source: string;
  opportunity_score: number | null;
  opportunity_evidence: string | null;
  status: CrmStage;
  priority: LeadPriority;
  tags: string[];
  notes: string | null;
  is_archived: boolean;
  is_mock: boolean;
  last_contacted_at: string | null;
  next_follow_up_at: string | null;
  converted_at: string | null;
  lost_reason: string | null;
  draft_count: number;
  pending_follow_ups: number;
  created_at: string;
  updated_at: string;
}

export interface LeadStatusHistory {
  id: string;
  lead_id: string;
  previous_status: string | null;
  new_status: string;
  note: string | null;
  changed_by: string;
  changed_at: string;
}

export interface FollowUpTask {
  id: string;
  lead_id: string;
  company_id: string;
  company_name: string | null;
  title: string;
  due_at: string;
  status: FollowUpStatus;
  notes: string | null;
  completed_at: string | null;
  is_overdue: boolean;
  created_at: string;
}

export interface LeadNote {
  id: string;
  lead_id: string;
  content: string;
  author: string;
  created_at: string;
}

export interface CommunicationEvent {
  id: string;
  lead_id: string;
  company_id: string;
  event_type: string;
  summary: string;
  details_json: Record<string, unknown> | null;
  actor: string;
  occurred_at: string;
}

export interface OutreachDraft {
  id: string;
  company_id: string;
  crm_lead_id: string | null;
  channel: string;
  recipient_address: string | null;
  source_url: string | null;
  template_key: string | null;
  version_number: number;
  personalization_facts: Record<string, unknown> | null;
  subject: string;
  body: string;
  generator_type: string;
  approval_status: ApprovalStatus;
  consent_verified: boolean;
  approved_by: string | null;
  approved_at: string | null;
  marked_sent_at: string | null;
  sent_note: string | null;
  suppress_reason: string | null;
  is_mock: boolean;
  created_at: string;
  updated_at: string;
}

export interface CrmLeadDetail extends CrmLead {
  status_history: LeadStatusHistory[];
  follow_up_tasks: FollowUpTask[];
  lead_notes: LeadNote[];
  drafts: OutreachDraft[];
  communication_events: CommunicationEvent[];
  available_facts: {
    website_observations: string[];
    public_requirements: string[];
    source_urls: string[];
  };
}

export interface ChartDatum {
  label: string;
  count: number;
}

export interface CrmDashboardResponse {
  total_leads: number;
  new_leads: number;
  qualified_leads: number;
  contacted_leads: number;
  interested_leads: number;
  follow_ups_due: number;
  converted_clients: number;
  lost_opportunities: number;
  conversion_rate: number;
  leads_by_industry: ChartDatum[];
  leads_by_country: ChartDatum[];
  leads_by_status: ChartDatum[];
  monthly_discovery: ChartDatum[];
  overdue_follow_ups: FollowUpTask[];
  upcoming_follow_ups: FollowUpTask[];
}

export interface CrmLeadListResponse {
  items: CrmLead[];
  total: number;
  limit: number;
  offset: number;
  filters: {
    countries: string[];
    cities: string[];
    industries: string[];
    tags: string[];
  };
}

export interface DraftPreviewResponse {
  template_key: string;
  generator_type: string;
  recipient_address: string | null;
  subject: string;
  body: string;
  personalization_mode: 'evidence_grounded' | 'general';
  personalization_facts: Record<string, unknown>;
  warnings: string[];
  saved_draft: OutreachDraft | null;
}

export interface TemplateOption {
  key: DraftTemplateKey;
  label: string;
  description: string;
  recommended_for: string;
}

export interface TemplatesCatalogResponse {
  templates: TemplateOption[];
  ollama_available: boolean;
  ollama_notice: string;
  safety_notice: string;
}

export interface ImportableCompanyItem {
  company_id: string;
  company_name: string;
  industry: string | null;
  country: string;
  city: string;
  website_url: string | null;
  public_email: string | null;
  public_phone: string | null;
  radar_score: number | null;
  radar_tier: string | null;
  is_mock: boolean;
  saved_to_crm: boolean;
}
