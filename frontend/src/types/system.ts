export interface HealthResponse {
  status: 'ok';
  app_name: string;
  version: string;
  environment: 'development' | 'testing' | 'production';
  data_mode: 'mock' | 'live';
  phase: number;
  budget_mode: 'zero-budget';
  database_status: string;
  ai_engine: string;
  ollama_enabled: boolean;
  timestamp_utc: string;
  message: string;
}

export interface PhaseSummary {
  number: number;
  title: string;
  status: 'complete' | 'in_progress' | 'planned';
  summary: string;
}

export interface RoadmapResponse {
  current_phase: number;
  zero_budget: boolean;
  phases: PhaseSummary[];
}
