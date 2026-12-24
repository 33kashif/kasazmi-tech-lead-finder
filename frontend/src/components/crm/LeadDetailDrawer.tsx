import { useCallback, useEffect, useState } from 'react';
import {
  Archive,
  CalendarClock,
  CheckCircle2,
  ExternalLink,
  History,
  Mail,
  MessageSquarePlus,
  Save,
  Trash2,
  X,
} from 'lucide-react';
import {
  addLeadNote,
  archiveOrDeleteLead,
  changeCrmLeadStatus,
  fetchCrmLeadDetail,
  scheduleLeadFollowUp,
  updateCrmLead,
  updateFollowUpTask,
} from '../../lib/api';
import {
  CRM_STAGES,
  stageLabel,
  type CrmLeadDetail,
  type CrmStage,
  type LeadPriority,
} from '../../types/crm';
import { StatusBadge } from '../ui/StatusBadge';

interface LeadDetailDrawerProps {
  leadId: string;
  onClose: () => void;
  onChanged: () => void;
  onOpenOutreach: (leadId: string) => void;
}

export function LeadDetailDrawer({
  leadId,
  onClose,
  onChanged,
  onOpenOutreach,
}: LeadDetailDrawerProps) {
  const [lead, setLead] = useState<CrmLeadDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Editable fields
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [priority, setPriority] = useState<LeadPriority>('medium');
  const [tagsText, setTagsText] = useState('');
  const [summaryNote, setSummaryNote] = useState('');

  // Quick note & follow-up forms
  const [newNote, setNewNote] = useState('');
  const [taskTitle, setTaskTitle] = useState('');
  const [taskDue, setTaskDue] = useState('');
  const [taskNote, setTaskNote] = useState('');

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchCrmLeadDetail(leadId);
      setLead(data);
      setEmail(data.business_email || '');
      setPhone(data.business_phone || '');
      setPriority(data.priority);
      setTagsText((data.tags || []).join(', '));
      setSummaryNote(data.notes || '');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load lead profile.');
    } finally {
      setLoading(false);
    }
  }, [leadId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handleSaveDetails = async () => {
    setSaving(true);
    setError(null);
    try {
      const tags = tagsText
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean);
      await updateCrmLead(leadId, {
        business_email: email.trim() || null,
        business_phone: phone.trim() || null,
        priority,
        tags,
        notes: summaryNote.trim() || null,
      });
      await loadDetail();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save changes.');
    } finally {
      setSaving(false);
    }
  };

  const handleStageChange = async (next: CrmStage) => {
    setError(null);
    try {
      await changeCrmLeadStatus(leadId, { status: next });
      await loadDetail();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update stage.');
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newNote.trim()) return;
    await addLeadNote(leadId, newNote.trim());
    setNewNote('');
    await loadDetail();
    onChanged();
  };

  const handleScheduleFollowUp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!taskTitle.trim() || !taskDue) return;
    await scheduleLeadFollowUp(leadId, {
      title: taskTitle.trim(),
      due_at: new Date(taskDue).toISOString(),
      notes: taskNote.trim() || undefined,
    });
    setTaskTitle('');
    setTaskDue('');
    setTaskNote('');
    await loadDetail();
    onChanged();
  };

  const handleCompleteTask = async (taskId: string) => {
    await updateFollowUpTask(taskId, { status: 'completed' });
    await loadDetail();
    onChanged();
  };

  const handleArchive = async (permanent = false) => {
    if (permanent && !window.confirm('Permanently delete this CRM lead and its timeline?')) {
      return;
    }
    await archiveOrDeleteLead(leadId, permanent);
    onChanged();
    onClose();
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-950/75 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-2xl flex-col overflow-hidden border-l border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-white">
                {lead?.company_name || 'Loading Lead…'}
              </h2>
              {lead?.is_mock ? <StatusBadge tone="amber">MOCK</StatusBadge> : null}
              {lead?.is_archived ? <StatusBadge tone="rose">Archived</StatusBadge> : null}
            </div>
            {lead ? (
              <p className="mt-0.5 text-xs text-slate-400">
                {lead.industry || 'General'} · {[lead.city, lead.country].filter(Boolean).join(', ')} · Source:{' '}
                {lead.lead_source}
                {lead.opportunity_score !== null ? ` · Score: ${lead.opportunity_score}/100` : ''}
              </p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {loading && !lead ? (
            <p className="text-sm text-slate-400">Loading lead profile…</p>
          ) : null}
          {error ? (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          ) : null}

          {lead ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={lead.status}
                  onChange={(e) => void handleStageChange(e.target.value as CrmStage)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-white"
                >
                  {CRM_STAGES.map((st) => (
                    <option key={st.key} value={st.key}>
                      Stage: {st.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => onOpenOutreach(lead.id)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                >
                  <Mail className="h-3.5 w-3.5" /> Open Outreach Editor ({lead.drafts.length})
                </button>
                <button
                  type="button"
                  onClick={() => void handleArchive(false)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
                >
                  <Archive className="h-3.5 w-3.5" /> Archive
                </button>
                <button
                  type="button"
                  onClick={() => void handleArchive(true)}
                  className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2.5 py-1.5 text-xs text-rose-300 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete
                </button>
              </div>

              {/* Editable Core Details */}
              <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Lead Details &amp; Contacts
                </h3>
                <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
                  <label className="text-xs text-slate-400">
                    Business Email
                    <input
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                  </label>
                  <label className="text-xs text-slate-400">
                    Business Phone
                    <input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                  </label>
                  <label className="text-xs text-slate-400">
                    Priority
                    <select
                      value={priority}
                      onChange={(e) => setPriority(e.target.value as LeadPriority)}
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="high">High</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                  </label>
                  <label className="text-xs text-slate-400">
                    Tags (comma separated)
                    <input
                      value={tagsText}
                      onChange={(e) => setTagsText(e.target.value)}
                      placeholder="dubai, redesign, urgent"
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                  </label>
                </div>
                <label className="mt-2.5 block text-xs text-slate-400">
                  Summary Notes
                  <textarea
                    rows={2}
                    value={summaryNote}
                    onChange={(e) => setSummaryNote(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                  />
                </label>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex flex-wrap gap-3 text-slate-400">
                    {lead.website_url ? (
                      <a
                        href={lead.website_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-emerald-300 hover:underline"
                      >
                        Website <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : null}
                    {lead.contact_source ? (
                      <a
                        href={lead.contact_source}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-sky-300 hover:underline"
                      >
                        Contact Source <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : null}
                  </div>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void handleSaveDetails()}
                    className="inline-flex items-center gap-1 rounded-lg bg-sky-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" /> Save Details
                  </button>
                </div>
              </section>

              {/* Verified Evidence */}
              {lead.opportunity_evidence ||
              lead.available_facts.website_observations.length > 0 ||
              lead.available_facts.public_requirements.length > 0 ? (
                <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs">
                  <h3 className="font-semibold uppercase tracking-wider text-emerald-300">
                    Verified Opportunity Evidence
                  </h3>
                  {lead.opportunity_evidence ? (
                    <p className="mt-1.5 text-slate-300">{lead.opportunity_evidence}</p>
                  ) : null}
                  {lead.available_facts.website_observations.map((o, idx) => (
                    <p key={idx} className="mt-1 text-slate-300">
                      • Website observation: {o}
                    </p>
                  ))}
                  {lead.available_facts.public_requirements.map((r, idx) => (
                    <p key={idx} className="mt-1 text-slate-300">
                      • Public signal: {r}
                    </p>
                  ))}
                </section>
              ) : null}

              {/* Follow-up Scheduler */}
              <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-amber-300">
                  <CalendarClock className="h-3.5 w-3.5" /> Follow-up Tasks
                </h3>
                <form onSubmit={(e) => void handleScheduleFollowUp(e)} className="mt-3 space-y-2">
                  <div className="grid gap-2 sm:grid-cols-2">
                    <input
                      required
                      value={taskTitle}
                      onChange={(e) => setTaskTitle(e.target.value)}
                      placeholder="Follow-up call or proposal check-in"
                      className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                    <input
                      required
                      type="datetime-local"
                      value={taskDue}
                      onChange={(e) => setTaskDue(e.target.value)}
                      className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                  <div className="flex gap-2">
                    <input
                      value={taskNote}
                      onChange={(e) => setTaskNote(e.target.value)}
                      placeholder="Optional note…"
                      className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                    <button
                      type="submit"
                      className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
                    >
                      Schedule
                    </button>
                  </div>
                </form>

                <div className="mt-3 space-y-1.5">
                  {lead.follow_up_tasks.map((t) => (
                    <div
                      key={t.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs"
                    >
                      <div>
                        <p className={t.status === 'completed' ? 'text-slate-500 line-through' : 'text-white'}>
                          {t.title}
                        </p>
                        <p className={`text-[11px] ${t.is_overdue ? 'text-rose-300' : 'text-slate-400'}`}>
                          {new Date(t.due_at).toLocaleString()} {t.is_overdue ? '(OVERDUE)' : ''}
                        </p>
                      </div>
                      {t.status === 'pending' ? (
                        <button
                          type="button"
                          onClick={() => void handleCompleteTask(t.id)}
                          className="inline-flex items-center gap-1 rounded border border-emerald-500/40 px-2 py-1 text-[11px] text-emerald-200 hover:bg-emerald-500/15"
                        >
                          <CheckCircle2 className="h-3 w-3" /> Complete
                        </button>
                      ) : (
                        <StatusBadge tone="emerald">done</StatusBadge>
                      )}
                    </div>
                  ))}
                </div>
              </section>

              {/* Notes */}
              <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                  <MessageSquarePlus className="h-3.5 w-3.5" /> Timestamped Notes
                </h3>
                <form onSubmit={(e) => void handleAddNote(e)} className="mt-2.5 flex gap-2">
                  <input
                    value={newNote}
                    onChange={(e) => setNewNote(e.target.value)}
                    placeholder="Add call outcome or client requirement…"
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                  />
                  <button
                    type="submit"
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    Add
                  </button>
                </form>
                <div className="mt-3 space-y-1.5">
                  {lead.lead_notes.map((n) => (
                    <div key={n.id} className="rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs">
                      <p className="text-slate-200">{n.content}</p>
                      <p className="mt-0.5 text-[10px] text-slate-500">
                        {new Date(n.created_at).toLocaleString()} · {n.author}
                      </p>
                    </div>
                  ))}
                </div>
              </section>

              {/* Communication Timeline */}
              <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-sky-300">
                  <History className="h-3.5 w-3.5" /> Communication &amp; Status Timeline
                </h3>
                <div className="mt-3 space-y-2">
                  {lead.communication_events.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-lg border border-slate-800/80 bg-slate-900/50 px-3 py-2 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1">
                        <StatusBadge tone="slate">{ev.event_type.replace(/_/g, ' ')}</StatusBadge>
                        <span className="text-[10px] text-slate-500">
                          {new Date(ev.occurred_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="mt-1 text-slate-200">{ev.summary}</p>
                    </div>
                  ))}
                </div>
                {lead.status_history.length > 0 ? (
                  <p className="mt-2 text-[11px] text-slate-500">
                    Current stage: {stageLabel(lead.status)} ({lead.status_history.length} stage change(s) logged)
                  </p>
                ) : null}
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
