import { useEffect, useState } from 'react';
import {
  Bot,
  CheckCircle2,
  Copy,
  Download,
  Eye,
  FileText,
  Mail,
  Save,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import {
  fetchAiStatus,
  fetchCrmLeadDetail,
  fetchOutreachTemplates,
  generateOutreachDraft,
  getDraftExportUrl,
  markOutreachDraftSent,
  runAiGenerateOutreach,
  saveOutreachDraft,
  updateOutreachDraft,
} from '../../lib/api';
import type { AiTone, OllamaStatusResponse } from '../../types/ai';
import type {
  CrmLeadDetail,
  DraftTemplateKey,
  OutreachDraft,
  TemplatesCatalogResponse,
} from '../../types/crm';
import { StatusBadge } from '../ui/StatusBadge';

interface OutreachEditorModalProps {
  leadId: string;
  onClose: () => void;
  onChanged: () => void;
}

export function OutreachEditorModal({ leadId, onClose, onChanged }: OutreachEditorModalProps) {
  const [lead, setLead] = useState<CrmLeadDetail | null>(null);
  const [catalog, setCatalog] = useState<TemplatesCatalogResponse | null>(null);
  const [aiStatus, setAiStatus] = useState<OllamaStatusResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [tone, setTone] = useState<AiTone>('formal');
  const [templateKey, setTemplateKey] = useState<DraftTemplateKey>('website_development');
  const [customNote, setCustomNote] = useState('');
  const [activeDraftId, setActiveDraftId] = useState<string | null>(null);
  const [recipient, setRecipient] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [factsUsed, setFactsUsed] = useState<string[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [previewMode, setPreviewMode] = useState<'edit' | 'preview'>('edit');
  const [consentVerified, setConsentVerified] = useState(false);
  const [confirmSentChecked, setConfirmSentChecked] = useState(false);
  const [sentNote, setSentNote] = useState('');
  const [advanceStatus, setAdvanceStatus] = useState<'contacted' | 'proposal_sent' | 'none'>('contacted');

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [detail, tplCatalog, ollamaSt] = await Promise.all([
        fetchCrmLeadDetail(leadId),
        fetchOutreachTemplates(),
        fetchAiStatus().catch(() => null),
      ]);
      setLead(detail);
      setCatalog(tplCatalog);
      if (ollamaSt) {
        setAiStatus(ollamaSt);
        setSelectedModel((prev) => prev || ollamaSt.selected_model);
      }
      setRecipient((prev) => prev || detail.business_email || '');
      if (detail.drafts.length > 0 && !activeDraftId) {
        const latest = detail.drafts[0];
        selectDraft(latest);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to open outreach editor.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [leadId]);

  const selectDraft = (draft: OutreachDraft) => {
    setActiveDraftId(draft.id);
    setRecipient(draft.recipient_address || '');
    setSubject(draft.subject);
    setBody(draft.body);
    setConsentVerified(draft.consent_verified);
    setConfirmSentChecked(false);
    const meta = draft.personalization_facts;
    const rawFacts = meta && Array.isArray(meta.facts_used) ? meta.facts_used : [];
    setFactsUsed(rawFacts.map(String));
    setWarnings([]);
  };

  const handleGenerate = async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const preview = await generateOutreachDraft(leadId, {
        template_key: templateKey,
        custom_note: customNote.trim() || undefined,
        recipient_address: recipient.trim() || undefined,
        save: false,
      });
      setActiveDraftId(null); // New unsaved version preview
      setRecipient(preview.recipient_address || recipient);
      setSubject(preview.subject);
      setBody(preview.body);
      const rawFacts = Array.isArray(preview.personalization_facts.facts_used)
        ? preview.personalization_facts.facts_used
        : [];
      setFactsUsed(rawFacts.map(String));
      setWarnings(preview.warnings);
      setNotice(
        preview.personalization_mode === 'evidence_grounded'
          ? 'Generated evidence-grounded template draft using verified facts only.'
          : 'No verified audit/hiring facts found — generated a general professional draft.',
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Draft generation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateWithAi = async () => {
    if (!lead) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await runAiGenerateOutreach({
        company_id: lead.company_id,
        template_key: templateKey,
        tone,
        custom_note: customNote.trim() || undefined,
        model: selectedModel || undefined,
        use_ollama: true,
      });
      setActiveDraftId(null);
      setSubject(res.subject);
      setBody(res.body);
      const rawFacts = Array.isArray(res.personalization_facts.facts_used)
        ? res.personalization_facts.facts_used
        : [];
      setFactsUsed(rawFacts.map(String));
      setWarnings(res.warnings);
      setNotice(
        res.is_fallback
          ? `Ollama offline/unavailable — generated ${tone} draft with deterministic template fallback.`
          : `Generated ${tone} draft locally using Ollama (${res.model_name}). Review carefully before saving.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Local AI draft generation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveNewVersion = async () => {
    if (!subject.trim() || !body.trim()) {
      setError('Subject and email body are required.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await saveOutreachDraft(leadId, {
        template_key: templateKey,
        recipient_address: recipient.trim() || null,
        subject: subject.trim(),
        body,
        generator_type: 'template',
        personalization_facts: { facts_used: factsUsed },
      });
      selectDraft(saved);
      setNotice(`Saved draft version v${saved.version_number} locally.`);
      await loadAll();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save draft.');
    } finally {
      setBusy(false);
    }
  };

  const handleUpdateCurrent = async () => {
    if (!activeDraftId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateOutreachDraft(activeDraftId, {
        recipient_address: recipient.trim() || null,
        subject: subject.trim(),
        body,
        consent_verified: consentVerified,
      });
      selectDraft(updated);
      setNotice(`Updated draft v${updated.version_number}.`);
      await loadAll();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleApproveDraft = async () => {
    if (!activeDraftId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateOutreachDraft(activeDraftId, {
        consent_verified: consentVerified,
        approval_status: 'approved',
      });
      selectDraft(updated);
      setNotice(`Draft v${updated.version_number} approved for manual sending.`);
      await loadAll();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval requires consent verification.');
    } finally {
      setBusy(false);
    }
  };

  const handleMarkSent = async () => {
    if (!activeDraftId || !confirmSentChecked) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await markOutreachDraftSent(activeDraftId, {
        confirm_manually_sent: true,
        sent_note: sentNote.trim() || undefined,
        advance_status_to: advanceStatus,
      });
      selectDraft(updated);
      setNotice('Recorded as manually sent in communication timeline.');
      await loadAll();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not record manual send.');
    } finally {
      setBusy(false);
    }
  };

  const handleCopy = async () => {
    const text = `To: ${recipient}\nSubject: ${subject}\n\n${body}`;
    await navigator.clipboard.writeText(text);
    setNotice('Copied email draft to clipboard.');
  };

  const activeDraft = lead?.drafts.find((d) => d.id === activeDraftId) ?? null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Mail className="h-4 w-4 text-emerald-300" />
              <h2 className="text-base font-bold text-white">
                Outreach Draft Editor {lead ? `— ${lead.company_name}` : ''}
              </h2>
              {lead?.is_mock ? <StatusBadge tone="amber">MOCK</StatusBadge> : null}
              <StatusBadge tone={aiStatus?.ollama_running && aiStatus?.model_available ? 'emerald' : 'sky'}>
                {aiStatus?.ollama_running && aiStatus?.model_available
                  ? `Ollama Ready: ${aiStatus.selected_model}`
                  : 'Local AI Optional (Fallback Ready)'}
              </StatusBadge>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              {catalog?.safety_notice || 'Local drafts only. Emails are never sent automatically.'}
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

        <div className="grid flex-1 gap-4 overflow-y-auto p-5 lg:grid-cols-3">
          {/* Left: Generator & Version List */}
          <div className="space-y-4">
            <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                <Sparkles className="h-3.5 w-3.5" />
                Zero-Cost Template Generator
              </h3>
              <label className="mt-2.5 block text-xs text-slate-400">
                Outreach Template (8 types)
                <select
                  value={templateKey}
                  onChange={(e) => setTemplateKey(e.target.value as DraftTemplateKey)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-2 text-xs text-white"
                >
                  {(catalog?.templates ?? []).map((t) => (
                    <option key={t.key} value={t.key}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="mt-2.5 block text-xs text-slate-400">
                Optional Custom Paragraph
                <textarea
                  rows={2}
                  value={customNote}
                  onChange={(e) => setCustomNote(e.target.value)}
                  placeholder="Optional verified context or call window…"
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
              </label>
              <label className="mt-2.5 block text-xs text-slate-400">
                Tone (for Local AI &amp; Fallback)
                <select
                  value={tone}
                  onChange={(e) => setTone(e.target.value as AiTone)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-2 text-xs text-white"
                >
                  <option value="formal">Formal</option>
                  <option value="friendly">Friendly</option>
                  <option value="persuasive">Persuasive (no hype)</option>
                </select>
              </label>
              <div className="mt-3 space-y-2">
                <button
                  type="button"
                  disabled={busy || loading}
                  onClick={() => void handleGenerate()}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" /> Generate Template Draft
                </button>
                <button
                  type="button"
                  disabled={busy || loading}
                  onClick={() => void handleGenerateWithAi()}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-2 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-50"
                >
                  <Bot className="h-3.5 w-3.5" /> Generate with Local AI
                </button>
              </div>
              <p className="mt-2 text-[11px] text-slate-500">
                Uses local Ollama if running; automatically falls back to deterministic templates otherwise.
              </p>
            </section>

            {/* Saved Draft Versions */}
            <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <h3 className="text-xs font-semibold text-white">
                Saved Draft Versions ({lead?.drafts.length ?? 0})
              </h3>
              <div className="mt-2 max-h-52 space-y-1.5 overflow-y-auto">
                {(lead?.drafts ?? []).length === 0 ? (
                  <p className="text-[11px] text-slate-500">No saved drafts yet.</p>
                ) : (
                  (lead?.drafts ?? []).map((d) => (
                    <button
                      key={d.id}
                      type="button"
                      onClick={() => selectDraft(d)}
                      className={`w-full rounded-lg border px-2.5 py-2 text-left text-xs transition ${
                        activeDraftId === d.id
                          ? 'border-emerald-500/50 bg-emerald-500/10 text-white'
                          : 'border-slate-800 bg-slate-900/70 text-slate-300 hover:bg-slate-800'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-semibold">v{d.version_number}</span>
                        <StatusBadge
                          tone={
                            d.marked_sent_at
                              ? 'emerald'
                              : d.approval_status === 'approved'
                                ? 'sky'
                                : 'slate'
                          }
                        >
                          {d.marked_sent_at ? 'manual sent' : d.approval_status}
                        </StatusBadge>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-slate-400">{d.subject}</p>
                    </button>
                  ))
                )}
              </div>
            </section>

            {factsUsed.length > 0 ? (
              <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                <h3 className="text-xs font-semibold text-sky-300">Verified Facts Used</h3>
                <ul className="mt-1.5 space-y-1 text-[11px] text-slate-300">
                  {factsUsed.map((f, idx) => (
                    <li key={idx}>• {f}</li>
                  ))}
                </ul>
              </section>
            ) : null}
          </div>

          {/* Right: Editor & Actions */}
          <div className="space-y-3 lg:col-span-2">
            {error ? (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                {error}
              </div>
            ) : null}
            {notice ? (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
                {notice}
              </div>
            ) : null}
            {warnings.length > 0 ? (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                {warnings.map((w, i) => (
                  <p key={i}>• {w}</p>
                ))}
              </div>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex rounded-lg border border-slate-700 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setPreviewMode('edit')}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 ${
                    previewMode === 'edit' ? 'bg-slate-700 text-white' : 'text-slate-400'
                  }`}
                >
                  <FileText className="h-3 w-3" /> Edit
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewMode('preview')}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 ${
                    previewMode === 'preview' ? 'bg-slate-700 text-white' : 'text-slate-400'
                  }`}
                >
                  <Eye className="h-3 w-3" /> Personalization Preview
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => void handleCopy()}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                >
                  <Copy className="h-3.5 w-3.5" /> Copy
                </button>
                {activeDraft ? (
                  <>
                    <a
                      href={getDraftExportUrl(activeDraft.id, 'txt')}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                    >
                      <Download className="h-3.5 w-3.5" /> .txt
                    </a>
                    <a
                      href={getDraftExportUrl(activeDraft.id, 'eml')}
                      className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/10 px-2.5 py-1.5 text-xs text-sky-200 hover:bg-sky-500/20"
                    >
                      <Download className="h-3.5 w-3.5" /> .eml
                    </a>
                  </>
                ) : null}
              </div>
            </div>

            {previewMode === 'edit' ? (
              <div className="space-y-2.5">
                <label className="block text-xs text-slate-400">
                  Recipient Email
                  <input
                    value={recipient}
                    onChange={(e) => setRecipient(e.target.value)}
                    placeholder="info@company.ae"
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  />
                </label>
                <label className="block text-xs text-slate-400">
                  Subject
                  <input
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  />
                </label>
                <label className="block text-xs text-slate-400">
                  Email Body
                  <textarea
                    rows={11}
                    value={body}
                    onChange={(e) => setBody(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs leading-relaxed text-white"
                  />
                </label>
              </div>
            ) : (
              <div className="rounded-xl border border-slate-700 bg-slate-950 p-4 text-sm text-slate-100">
                <p className="text-xs text-slate-400">
                  <strong className="text-slate-200">To:</strong> {recipient || '(not set)'}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  <strong className="text-slate-200">Subject:</strong> {subject || '(no subject)'}
                </p>
                <div className="my-3 border-t border-slate-800" />
                <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-200">
                  {body || 'Generate or write a draft to preview it here.'}
                </pre>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleSaveNewVersion()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" /> Save as New Version
              </button>
              {activeDraft ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleUpdateCurrent()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
                >
                  Update Draft v{activeDraft.version_number}
                </button>
              ) : null}
            </div>

            {/* Human Approval & Manual Sent Guardrail */}
            {activeDraft ? (
              <div className="space-y-3 rounded-xl border border-amber-500/25 bg-amber-500/5 p-3.5 text-xs">
                <div className="flex items-start gap-2 text-amber-200">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>
                    Consent &amp; Approval Required: never send promotional emails without required
                    permission. Marking a draft as sent only logs that <strong>you</strong> sent it
                    manually outside KASAZMI TECH.
                  </span>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="inline-flex items-center gap-2 text-slate-200">
                    <input
                      type="checkbox"
                      checked={consentVerified}
                      onChange={(e) => setConsentVerified(e.target.checked)}
                      className="rounded border-slate-600 bg-slate-900"
                    />
                    Permission / legal basis verified for this outreach
                  </label>
                  <button
                    type="button"
                    disabled={busy || !consentVerified}
                    onClick={() => void handleApproveDraft()}
                    className="rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 font-medium text-sky-200 hover:bg-sky-500/25 disabled:opacity-40"
                  >
                    Approve Draft
                  </button>
                </div>

                {activeDraft.marked_sent_at ? (
                  <p className="flex items-center gap-1.5 text-emerald-300">
                    <CheckCircle2 className="h-4 w-4" />
                    Manually sent recorded on {new Date(activeDraft.marked_sent_at).toLocaleString()}
                  </p>
                ) : (
                  <div className="space-y-2 border-t border-amber-500/20 pt-2.5">
                    <div className="grid gap-2 sm:grid-cols-2">
                      <input
                        value={sentNote}
                        onChange={(e) => setSentNote(e.target.value)}
                        placeholder="Optional note (e.g., sent via Gmail Business)"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                      />
                      <select
                        value={advanceStatus}
                        onChange={(e) =>
                          setAdvanceStatus(e.target.value as 'contacted' | 'proposal_sent' | 'none')
                        }
                        className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                      >
                        <option value="contacted">Move stage → Contacted</option>
                        <option value="proposal_sent">Move stage → Proposal Sent</option>
                        <option value="none">Keep current stage</option>
                      </select>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="inline-flex items-center gap-2 text-slate-200">
                        <input
                          type="checkbox"
                          checked={confirmSentChecked}
                          onChange={(e) => setConfirmSentChecked(e.target.checked)}
                          className="rounded border-slate-600 bg-slate-900"
                        />
                        I confirm I sent this email manually myself
                      </label>
                      <button
                        type="button"
                        disabled={busy || !confirmSentChecked}
                        onClick={() => void handleMarkSent()}
                        className="rounded-lg bg-amber-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-40"
                      >
                        Record Manually Sent
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
