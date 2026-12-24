import { useEffect, useState } from 'react';
import { Bot, RefreshCw, ShieldCheck, X } from 'lucide-react';
import {
  fetchAiStatus,
  runAiCompanyAnalysis,
  runAiExplainOpportunity,
} from '../../lib/api';
import type { AiInsightResponse, OllamaStatusResponse } from '../../types/ai';
import { StatusBadge } from '../ui/StatusBadge';

interface AiInsightModalProps {
  companyId: string;
  companyName: string;
  mode: 'analyze' | 'explain';
  onClose: () => void;
}

export function AiInsightModal({ companyId, companyName, mode, onClose }: AiInsightModalProps) {
  const [status, setStatus] = useState<OllamaStatusResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [result, setResult] = useState<AiInsightResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runInsight = async (modelOverride?: string) => {
    setLoading(true);
    setError(null);
    try {
      const st = await fetchAiStatus(modelOverride);
      setStatus(st);
      const chosen = modelOverride || st.selected_model;
      setSelectedModel(chosen);
      const res =
        mode === 'explain'
          ? await runAiExplainOpportunity({ company_id: companyId, model: chosen, use_ollama: true })
          : await runAiCompanyAnalysis({ company_id: companyId, model: chosen, use_ollama: true });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to generate AI insight.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runInsight();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, mode]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Bot className="h-4 w-4 text-emerald-300" />
              <h2 className="text-base font-bold text-white">
                {mode === 'explain' ? 'AI Opportunity Explanation' : 'AI Company Analysis'} — {companyName}
              </h2>
              {status ? (
                <StatusBadge tone={status.ollama_running && status.model_available ? 'emerald' : 'amber'}>
                  {status.ollama_running && status.model_available
                    ? `Ollama Ready (${status.selected_model})`
                    : 'Deterministic Fallback Mode'}
                </StatusBadge>
              ) : null}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {mode === 'explain'
                ? 'Explains the deterministic Phase 3 score in plain language. AI never alters scores.'
                : 'Distinguishes verified database facts from AI-generated suggestions.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-950/50 px-5 py-2.5 text-xs">
          <div className="flex items-center gap-2">
            <span className="text-slate-400">Local Model:</span>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white"
            >
              {(status?.available_models ?? []).length > 0 ? (
                status!.available_models.map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name} {m.size_gb ? `(${m.size_gb} GB)` : ''}
                  </option>
                ))
              ) : (
                <option value={status?.default_model || 'llama3.2:3b'}>
                  {status?.default_model || 'llama3.2:3b'} (fallback active)
                </option>
              )}
            </select>
          </div>
          <button
            type="button"
            disabled={loading}
            onClick={() => void runInsight(selectedModel)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 font-medium text-emerald-200 hover:bg-emerald-500/20 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Analyzing…' : 'Regenerate'}
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-5 text-sm">
          {error ? (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              {error}
            </div>
          ) : null}

          {result?.warning ? (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
              {result.warning}
            </div>
          ) : null}

          {loading ? (
            <div className="py-10 text-center text-xs text-slate-400">
              Generating grounded explanation locally…
            </div>
          ) : result ? (
            <>
              <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-[11px] text-slate-300">
                <span className="inline-flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-300" />
                  {result.label}
                </span>
                <StatusBadge tone={result.is_fallback ? 'amber' : 'emerald'}>
                  {result.is_fallback ? 'Deterministic Fallback' : `Ollama · ${result.model_name}`}
                </StatusBadge>
              </div>
              <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950/70 p-4 font-sans text-xs leading-relaxed text-slate-200">
                {result.response_text}
              </pre>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
