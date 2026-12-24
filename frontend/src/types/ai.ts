import type { DraftTemplateKey } from './crm';

export type AiTone = 'formal' | 'friendly' | 'persuasive';

export type AiInteractionType =
  | 'company_analysis'
  | 'opportunity_explanation'
  | 'outreach_draft'
  | 'assistant_chat';

export interface InstalledModel {
  name: string;
  size_gb: number | null;
  modified_at: string | null;
}

export interface OllamaStatusResponse {
  ollama_running: boolean;
  configured_enabled: boolean;
  base_url: string;
  default_model: string;
  selected_model: string;
  model_available: boolean;
  available_models: InstalledModel[];
  error_message: string | null;
  setup_hint: string;
}

export interface AiInsightResponse {
  interaction_id: string;
  company_id: string;
  company_name: string;
  radar_score: number | null;
  radar_tier: string | null;
  response_text: string;
  engine_used: string;
  model_name: string | null;
  is_fallback: boolean;
  warning: string | null;
  verified_facts: Record<string, unknown>;
  created_at: string;
  label: string;
}

export interface AiOutreachResponse {
  interaction_id: string;
  company_id: string;
  company_name: string;
  template_key: DraftTemplateKey;
  tone: AiTone;
  subject: string;
  body: string;
  engine_used: string;
  model_name: string | null;
  is_fallback: boolean;
  warnings: string[];
  personalization_facts: Record<string, unknown>;
  saved_draft_id: string | null;
  created_at: string;
}

export interface AiAssistantResponse {
  interaction_id: string;
  question: string;
  company_id: string | null;
  response_text: string;
  engine_used: string;
  model_name: string | null;
  is_fallback: boolean;
  warning: string | null;
  created_at: string;
}

export interface AiHistoryItem {
  id: string;
  company_id: string | null;
  interaction_type: AiInteractionType;
  prompt_summary: string;
  response_text: string;
  engine_used: string;
  model_name: string | null;
  is_fallback: boolean;
  tone: string | null;
  duration_ms: number | null;
  is_mock: boolean;
  created_at: string;
}
