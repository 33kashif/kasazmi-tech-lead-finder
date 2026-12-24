import { useCallback, useEffect, useState } from 'react';
import {
  Bot,
  History,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import {
  askAiAssistant,
  deleteAiHistoryItem,
  fetchAiHistory,
  fetchAiStatus,
  fetchCompaniesForAudit,
  runAiCompanyAnalysis,
  runAiExplainOpportunity,
  runAiGenerateOutreach,
} from '../lib/api';
import type { AiHistoryItem, AiTone, OllamaStatusResponse } from '../types/ai';
import type { CompanyPickerItem } from '../types/audit';
import type { DraftTemplateKey } from '../types/crm';
import { StatusBadge } from '../components/ui/StatusBadge';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  engine?: string;
  isFallback?: boolean;
  warning?: string | null;
}

const QUICK_PROMPTS = [
  'Which leads should we prioritize?',
  "Summarize today's discovered opportunities.",
  'Why is this company a potential lead?',
  'What services could we offer this business?',
  'What website improvements should we suggest?',
  'What should our first email say?',
];

export function AiAssistantPage() {
  const [status, setStatus] = useState<OllamaStatusResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [companies, setCompanies] = useState<CompanyPickerItem[]>([]);
  const [selectedCompanyId, setSelectedCompanyId] = useState<string>('');
  const [templateKey, setTemplateKey] = useState<DraftTemplateKey>('website_development');
  const [tone, setTone] = useState<AiTone>('formal');
  const [dataType, setDataType] = useState<'all' | 'real' | 'mock'>('all');

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState('');
  const [history, setHistory] = useState<AiHistoryItem[]>([]);

  const [checkingStatus, setCheckingStatus] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    setCheckingStatus(true);
    setError(null);
    try {
      const [st, comps, hist] = await Promise.all([
        fetchAiStatus(),
        fetchCompaniesForAudit(),
        fetchAiHistory({ limit: 30 }),
      ]);
      setStatus(st);
      setSelectedModel(st.selected_model);
      setCompanies(comps);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach AI backend endpoints.');
    } finally {
      setCheckingStatus(false);
    }
  }, []);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  const refreshStatus = async (modelOverride?: string) => {
    setCheckingStatus(true);
    try {
      const st = await fetchAiStatus(modelOverride ?? selectedModel);
      setStatus(st);
      if (modelOverride) setSelectedModel(modelOverride);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not check Ollama status.');
    } finally {
      setCheckingStatus(false);
    }
  };

  const refreshHistory = async () => {
    const hist = await fetchAiHistory({ limit: 30 });
    setHistory(hist);
  };

  const sendQuestion = async (rawQ: string) => {
    const q = rawQ.trim();
    if (!q || busy) return;
    setQuestion('');
    setBusy(true);
    setError(null);
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', text: q },
    ]);
    try {
      const res = await askAiAssistant({
        question: q,
        company_id: selectedCompanyId || null,
        data_type: dataType,
        model: selectedModel || undefined,
        use_ollama: true,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: res.interaction_id,
          role: 'assistant',
          text: res.response_text,
          engine: res.is_fallback ? 'Deterministic Fallback' : `Ollama · ${res.model_name}`,
          isFallback: res.is_fallback,
          warning: res.warning,
        },
      ]);
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assistant request failed.');
    } finally {
      setBusy(false);
    }
  };

  const runQuickAction = async (action: 'analyze' | 'explain' | 'outreach') => {
    if (!selectedCompanyId) {
      setError('Select a company from the dropdown first.');
      return;
    }
    setBusy(true);
    setError(null);
    const compName = companies.find((c) => c.id === selectedCompanyId)?.legal_name || 'Company';
    try {
      if (action === 'analyze') {
        const res = await runAiCompanyAnalysis({
          company_id: selectedCompanyId,
          model: selectedModel || undefined,
          use_ollama: true,
        });
        setMessages((prev) => [
          ...prev,
          { id: `u-${Date.now()}`, role: 'user', text: `Analyze company: ${compName}` },
          {
            id: res.interaction_id,
            role: 'assistant',
            text: res.response_text,
            engine: res.is_fallback ? 'Deterministic Fallback' : `Ollama · ${res.model_name}`,
            isFallback: res.is_fallback,
            warning: res.warning,
          },
        ]);
      } else if (action === 'explain') {
        const res = await runAiExplainOpportunity({
          company_id: selectedCompanyId,
          model: selectedModel || undefined,
          use_ollama: true,
        });
        setMessages((prev) => [
          ...prev,
          { id: `u-${Date.now()}`, role: 'user', text: `Explain Opportunity Radar score: ${compName}` },
          {
            id: res.interaction_id,
            role: 'assistant',
            text: res.response_text,
            engine: res.is_fallback ? 'Deterministic Fallback' : `Ollama · ${res.model_name}`,
            isFallback: res.is_fallback,
            warning: res.warning,
          },
        ]);
      } else {
        const res = await runAiGenerateOutreach({
          company_id: selectedCompanyId,
          template_key: templateKey,
          tone,
          model: selectedModel || undefined,
          use_ollama: true,
        });
        setMessages((prev) => [
          ...prev,
          {
            id: `u-${Date.now()}`,
            role: 'user',
            text: `Generate ${tone} ${templateKey.replace(/_/g, ' ')} email for ${compName}`,
          },
          {
            id: res.interaction_id,
            role: 'assistant',
            text: `Subject: ${res.subject}\n\n${res.body}`,
            engine: res.is_fallback ? 'Deterministic Fallback' : `Ollama · ${res.model_name}`,
            isFallback: res.is_fallback,
            warning: res.warnings.join(' | ') || null,
          },
        ]);
      }
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Quick AI action failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteHistory = async (id: string) => {
    await deleteAiHistoryItem(id);
    await refreshHistory();
  };

  const ready = Boolean(status?.ollama_running && status?.model_available);

  return (
    <div className="space-y-5">
      {/* Status & Model Control Card */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-semibold text-white">Local Ollama Status</h2>
                <StatusBadge tone={ready ? 'emerald' : 'amber'}>
                  {checkingStatus
                    ? 'Checking…'
                    : ready
                      ? `Connected · ${status?.selected_model}`
                      : 'Offline — Deterministic Fallback Active'}
                </StatusBadge>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                100% local loopback inference ({status?.base_url || 'http://127.0.0.1:11434'}) · Zero
                API keys · Zero external AI calls.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={selectedModel}
              onChange={(e) => void refreshStatus(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            >
              {(status?.available_models ?? []).length > 0 ? (
                status!.available_models.map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name} {m.size_gb ? `(${m.size_gb} GB)` : ''}
                  </option>
                ))
              ) : (
                <option value={status?.default_model || 'llama3.2:3b'}>
                  {status?.default_model || 'llama3.2:3b'} (not detected)
                </option>
              )}
            </select>
            <button
              type="button"
              onClick={() => void refreshStatus()}
              disabled={checkingStatus}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-slate-200 hover:bg-slate-800"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${checkingStatus ? 'animate-spin' : ''}`} />
              Check Status
            </button>
          </div>
        </div>

        {!ready && status ? (
          <div className="mt-3 rounded-xl border border-amber-500/25 bg-amber-500/5 px-3.5 py-2.5 text-xs text-amber-200/90">
            <p className="font-semibold text-amber-200">
              {status.error_message || 'Ollama is optional and currently offline.'}
            </p>
            <p className="mt-1 text-amber-100/80">{status.setup_hint}</p>
          </div>
        ) : null}
      </section>

      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-3">
        {/* Main Chat Panel */}
        <section className="flex min-h-[540px] flex-col rounded-2xl border border-slate-800 bg-slate-900/60 lg:col-span-2">
          {/* Context Toolbar */}
          <div className="space-y-2.5 border-b border-slate-800 p-4">
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
              <select
                value={selectedCompanyId}
                onChange={(e) => setSelectedCompanyId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white sm:col-span-2"
              >
                <option value="">All Database Context (No specific company)</option>
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.legal_name} {c.is_mock ? '[MOCK]' : '[REAL]'}
                  </option>
                ))}
              </select>
              <select
                value={dataType}
                onChange={(e) => setDataType(e.target.value as 'all' | 'real' | 'mock')}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="all">Data: REAL &amp; MOCK</option>
                <option value="real">REAL only</option>
                <option value="mock">MOCK only</option>
              </select>
              <select
                value={tone}
                onChange={(e) => setTone(e.target.value as AiTone)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="formal">Tone: Formal</option>
                <option value="friendly">Tone: Friendly</option>
                <option value="persuasive">Tone: Persuasive</option>
              </select>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={busy || !selectedCompanyId}
                onClick={() => void runQuickAction('analyze')}
                className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/10 px-2.5 py-1.5 text-xs text-sky-200 hover:bg-sky-500/20 disabled:opacity-40"
              >
                <Sparkles className="h-3.5 w-3.5" /> Analyze Company
              </button>
              <button
                type="button"
                disabled={busy || !selectedCompanyId}
                onClick={() => void runQuickAction('explain')}
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1.5 text-xs text-emerald-200 hover:bg-emerald-500/20 disabled:opacity-40"
              >
                <Bot className="h-3.5 w-3.5" /> Explain Opportunity
              </button>
              <select
                value={templateKey}
                onChange={(e) => setTemplateKey(e.target.value as DraftTemplateKey)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              >
                <option value="website_development">Website Development</option>
                <option value="website_redesign">Website Redesign</option>
                <option value="website_maintenance">Website Maintenance</option>
                <option value="ecommerce_development">E-commerce</option>
                <option value="custom_software">Custom Software</option>
                <option value="business_proposal">Business Proposal</option>
                <option value="follow_up">Follow-up</option>
              </select>
              <button
                type="button"
                disabled={busy || !selectedCompanyId}
                onClick={() => void runQuickAction('outreach')}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
              >
                Generate Outreach
              </button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3 overflow-y-auto p-4">
            {messages.length === 0 ? (
              <div className="space-y-3 py-6 text-center">
                <p className="text-sm font-medium text-white">Ask KASAZMI AI Research Assistant</p>
                <p className="mx-auto max-w-md text-xs text-slate-400">
                  Answers strictly from records stored in your local SQLite database. If data is
                  missing, it says so instead of guessing.
                </p>
                <div className="mx-auto flex max-w-xl flex-wrap justify-center gap-2 pt-2">
                  {QUICK_PROMPTS.map((qp) => (
                    <button
                      key={qp}
                      type="button"
                      onClick={() => void sendQuestion(qp)}
                      className="rounded-full border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-300 hover:border-emerald-500/40 hover:text-emerald-200"
                    >
                      {qp}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div
                  key={m.id}
                  className={`rounded-2xl border p-3.5 text-xs leading-relaxed ${
                    m.role === 'user'
                      ? 'ml-10 border-emerald-500/30 bg-emerald-500/10 text-emerald-100'
                      : 'mr-6 border-slate-800 bg-slate-950/75 text-slate-200'
                  }`}
                >
                  <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-400">
                    <span className="font-semibold uppercase tracking-wider">
                      {m.role === 'user' ? 'You' : 'KASAZMI AI'}
                    </span>
                    {m.engine ? (
                      <StatusBadge tone={m.isFallback ? 'amber' : 'emerald'}>{m.engine}</StatusBadge>
                    ) : null}
                  </div>
                  {m.warning ? (
                    <p className="mb-2 text-[11px] text-amber-300">{m.warning}</p>
                  ) : null}
                  <pre className="whitespace-pre-wrap font-sans">{m.text}</pre>
                </div>
              ))
            )}
            {busy ? (
              <p className="text-xs text-emerald-300">Generating grounded response locally…</p>
            ) : null}
          </div>

          {/* Input Box */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendQuestion(question);
            }}
            className="flex gap-2 border-t border-slate-800 p-3.5"
          >
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about leads, scores, audits, services, or drafts…"
              className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder:text-slate-500"
            />
            <button
              type="submit"
              disabled={busy || !question.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" /> Ask
            </button>
          </form>
        </section>

        {/* Response History Sidebar */}
        <section className="flex max-h-[600px] flex-col rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <History className="h-4 w-4 text-emerald-300" />
              Generated History ({history.length})
            </h3>
            <ShieldCheck className="h-4 w-4 text-slate-500" />
          </div>
          <div className="flex-1 space-y-2 overflow-y-auto pr-1">
            {history.length === 0 ? (
              <p className="text-xs text-slate-500">No AI interactions recorded yet.</p>
            ) : (
              history.map((item) => (
                <div
                  key={item.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <StatusBadge tone={item.is_fallback ? 'amber' : 'emerald'}>
                      {item.is_fallback ? 'fallback' : item.model_name || 'ollama'}
                    </StatusBadge>
                    <button
                      type="button"
                      onClick={() => void handleDeleteHistory(item.id)}
                      className="text-slate-500 hover:text-rose-300"
                      aria-label="Delete history item"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <p className="mt-1.5 font-medium text-white">{item.prompt_summary}</p>
                  <p className="mt-1 line-clamp-3 text-[11px] text-slate-400">
                    {item.response_text}
                  </p>
                  <p className="mt-1.5 text-[10px] text-slate-500">
                    {item.interaction_type.replace(/_/g, ' ')} ·{' '}
                    {new Date(item.created_at).toLocaleString()}
                  </p>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
