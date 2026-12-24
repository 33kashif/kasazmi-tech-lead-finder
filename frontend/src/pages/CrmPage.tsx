import { useCallback, useEffect, useState } from 'react';
import {
  CalendarClock,
  CheckCircle2,
  Download,
  Kanban,
  LayoutDashboard,
  Mail,
  Plus,
  Search,
  Table2,
  X,
} from 'lucide-react';
import { CrmDashboardCharts } from '../components/crm/CrmDashboardCharts';
import { CrmKanbanBoard } from '../components/crm/CrmKanbanBoard';
import { ImportLeadsModal } from '../components/crm/ImportLeadsModal';
import { LeadDetailDrawer } from '../components/crm/LeadDetailDrawer';
import { OutreachEditorModal } from '../components/crm/OutreachEditorModal';
import { StatusBadge } from '../components/ui/StatusBadge';
import {
  changeCrmLeadStatus,
  createCrmLead,
  fetchCrmDashboard,
  fetchCrmFollowUps,
  fetchCrmLeads,
  getCrmLeadsCsvUrl,
  updateFollowUpTask,
} from '../lib/api';
import {
  CRM_STAGES,
  stageLabel,
  type CrmDashboardResponse,
  type CrmLead,
  type CrmStage,
  type FollowUpTask,
  type LeadPriority,
} from '../types/crm';

type CrmTab = 'dashboard' | 'kanban' | 'table' | 'follow_ups';

interface CrmPageProps {
  initialTab?: CrmTab;
}

export function CrmPage({ initialTab = 'dashboard' }: CrmPageProps) {
  const [tab, setTab] = useState<CrmTab>(initialTab);
  const [dataType, setDataType] = useState<'all' | 'real' | 'mock'>('all');
  const [dashboard, setDashboard] = useState<CrmDashboardResponse | null>(null);
  const [leads, setLeads] = useState<CrmLead[]>([]);
  const [filterOpts, setFilterOpts] = useState<{
    countries: string[];
    industries: string[];
    tags: string[];
  }>({ countries: [], industries: [], tags: [] });
  const [followUps, setFollowUps] = useState<{ overdue: FollowUpTask[]; upcoming: FollowUpTask[] }>({
    overdue: [],
    upcoming: [],
  });

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [countryFilter, setCountryFilter] = useState('');
  const [industryFilter, setIndustryFilter] = useState('');
  const [includeArchived, setIncludeArchived] = useState(false);

  // Modals / Drawers
  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);
  const [outreachLeadId, setOutreachLeadId] = useState<string | null>(null);
  const [showImport, setShowImport] = useState(false);
  const [showNewModal, setShowNewModal] = useState(false);

  // New Manual Lead form
  const [newName, setNewName] = useState('');
  const [newIndustry, setNewIndustry] = useState('');
  const [newWebsite, setNewWebsite] = useState('');
  const [newCountry, setNewCountry] = useState('UAE');
  const [newCity, setNewCity] = useState('Dubai');
  const [newEmail, setNewEmail] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newPriority, setNewPriority] = useState<LeadPriority>('medium');
  const [newTags, setNewTags] = useState('');
  const [newNotes, setNewNotes] = useState('');
  const [creating, setCreating] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dash, listRes, fuRes] = await Promise.all([
        fetchCrmDashboard(dataType),
        fetchCrmLeads({
          search,
          status: statusFilter || undefined,
          priority: priorityFilter || undefined,
          country: countryFilter || undefined,
          industry: industryFilter || undefined,
          include_archived: includeArchived,
          data_type: dataType,
          limit: 200,
        }),
        fetchCrmFollowUps(dataType),
      ]);
      setDashboard(dash);
      setLeads(listRes.items);
      setFilterOpts({
        countries: listRes.filters.countries,
        industries: listRes.filters.industries,
        tags: listRes.filters.tags,
      });
      setFollowUps({ overdue: fuRes.overdue, upcoming: fuRes.upcoming });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load CRM workspace.');
    } finally {
      setLoading(false);
    }
  }, [dataType, search, statusFilter, priorityFilter, countryFilter, industryFilter, includeArchived]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const handleMoveStage = async (leadId: string, nextStage: CrmStage) => {
    setError(null);
    try {
      await changeCrmLeadStatus(leadId, { status: nextStage });
      setFeedback(`Lead stage moved to ${stageLabel(nextStage)}.`);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not change lead stage.');
    }
  };

  const handleCompleteFollowUp = async (task: FollowUpTask) => {
    await updateFollowUpTask(task.id, { status: 'completed' });
    setFeedback(`Completed follow-up "${task.title}".`);
    await loadWorkspace();
  };

  const handleCreateLead = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await createCrmLead({
        company_name: newName.trim(),
        industry: newIndustry.trim() || undefined,
        website_url: newWebsite.trim() || undefined,
        country: newCountry.trim() || 'UAE',
        city: newCity.trim() || 'Dubai',
        business_email: newEmail.trim() || undefined,
        business_phone: newPhone.trim() || undefined,
        priority: newPriority,
        tags: newTags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
        notes: newNotes.trim() || undefined,
      });
      setShowNewModal(false);
      setNewName('');
      setNewIndustry('');
      setNewWebsite('');
      setNewEmail('');
      setNewPhone('');
      setNewTags('');
      setNewNotes('');
      setFeedback('Manual CRM lead created.');
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create CRM lead.');
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex flex-wrap gap-1 rounded-xl border border-slate-800 bg-slate-950/70 p-1">
          {[
            { key: 'dashboard' as CrmTab, label: 'Dashboard', icon: LayoutDashboard },
            { key: 'kanban' as CrmTab, label: 'Kanban Pipeline', icon: Kanban },
            { key: 'table' as CrmTab, label: 'Leads Table', icon: Table2 },
            {
              key: 'follow_ups' as CrmTab,
              label: `Follow-ups (${followUps.overdue.length + followUps.upcoming.length})`,
              icon: CalendarClock,
            },
          ].map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === key
                  ? 'bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-500/30'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={dataType}
            onChange={(e) => setDataType(e.target.value as 'all' | 'real' | 'mock')}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
          >
            <option value="all">Data: REAL &amp; MOCK</option>
            <option value="real">REAL only</option>
            <option value="mock">MOCK only</option>
          </select>
          <a
            href={getCrmLeadsCsvUrl(dataType)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </a>
          <button
            type="button"
            onClick={() => setShowImport(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-2 text-xs font-medium text-sky-200 hover:bg-sky-500/20"
          >
            <Download className="h-3.5 w-3.5" /> Import from Radar
          </button>
          <button
            type="button"
            onClick={() => setShowNewModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
          >
            <Plus className="h-3.5 w-3.5" /> Add Lead
          </button>
        </div>
      </div>

      {feedback ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200">
          {feedback}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      {/* Filter Bar for Kanban & Table */}
      {tab === 'kanban' || tab === 'table' ? (
        <section className="grid gap-2.5 rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5 sm:grid-cols-2 lg:grid-cols-7">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute top-2 left-2.5 h-4 w-4 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search company, email, phone, tag…"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pr-3 pl-8 text-xs text-white"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Stages</option>
            {CRM_STAGES.map((st) => (
              <option key={st.key} value={st.key}>
                {st.label}
              </option>
            ))}
          </select>
          <select
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Priorities</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <select
            value={countryFilter}
            onChange={(e) => setCountryFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Countries</option>
            {filterOpts.countries.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={industryFilter}
            onChange={(e) => setIndustryFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Industries</option>
            {filterOpts.industries.map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>
          <label className="inline-flex items-center gap-2 px-1 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
              className="rounded border-slate-600 bg-slate-900"
            />
            Archived
          </label>
        </section>
      ) : null}

      {/* Main Content */}
      {loading && !dashboard ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
          Loading CRM database metrics…
        </div>
      ) : tab === 'dashboard' && dashboard ? (
        <CrmDashboardCharts
          dashboard={dashboard}
          onOpenLead={setSelectedLeadId}
          onCompleteFollowUp={(t) => void handleCompleteFollowUp(t)}
        />
      ) : tab === 'kanban' ? (
        <CrmKanbanBoard
          leads={leads}
          onMoveStage={handleMoveStage}
          onOpenLead={setSelectedLeadId}
          onOpenDrafts={(l) => setOutreachLeadId(l.id)}
        />
      ) : tab === 'table' ? (
        <section className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[960px] text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-950/70 uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-3">Company</th>
                  <th className="px-4 py-3">Location &amp; Score</th>
                  <th className="px-4 py-3">Business Contact</th>
                  <th className="px-4 py-3">Stage &amp; Priority</th>
                  <th className="px-4 py-3">Follow-up</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {leads.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                      No leads yet. Click <strong>Add Lead</strong> or <strong>Import from Radar</strong>.
                    </td>
                  </tr>
                ) : (
                  leads.map((lead) => (
                    <tr key={lead.id} className="hover:bg-slate-800/30">
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => setSelectedLeadId(lead.id)}
                            className="text-sm font-semibold text-white hover:text-emerald-300"
                          >
                            {lead.company_name}
                          </button>
                          {lead.is_mock ? <StatusBadge tone="amber">MOCK</StatusBadge> : null}
                          {lead.is_archived ? <StatusBadge tone="rose">Archived</StatusBadge> : null}
                        </div>
                        <p className="mt-0.5 text-slate-400">{lead.industry || 'General'}</p>
                      </td>
                      <td className="px-4 py-3 text-slate-300">
                        <p>{[lead.city, lead.country].filter(Boolean).join(', ')}</p>
                        {lead.opportunity_score !== null ? (
                          <p className="text-emerald-300">Score: {lead.opportunity_score}/100</p>
                        ) : null}
                      </td>
                      <td className="px-4 py-3 text-slate-200">
                        <p>{lead.business_email || '—'}</p>
                        <p className="text-slate-400">{lead.business_phone || ''}</p>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <select
                            value={lead.status}
                            onChange={(e) => void handleMoveStage(lead.id, e.target.value as CrmStage)}
                            className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                          >
                            {CRM_STAGES.map((st) => (
                              <option key={st.key} value={st.key}>
                                {st.label}
                              </option>
                            ))}
                          </select>
                          <StatusBadge
                            tone={
                              lead.priority === 'high'
                                ? 'rose'
                                : lead.priority === 'medium'
                                  ? 'amber'
                                  : 'slate'
                            }
                          >
                            {lead.priority}
                          </StatusBadge>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-300">
                        {lead.next_follow_up_at
                          ? new Date(lead.next_follow_up_at).toLocaleDateString()
                          : '—'}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => setOutreachLeadId(lead.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-emerald-200 hover:bg-emerald-500/20"
                          >
                            <Mail className="h-3 w-3" /> Draft ({lead.draft_count})
                          </button>
                          <button
                            type="button"
                            onClick={() => setSelectedLeadId(lead.id)}
                            className="rounded-lg border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800"
                          >
                            Details
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {[
            { title: 'Overdue Follow-ups', list: followUps.overdue, tone: 'rose' as const },
            { title: 'Upcoming Pending Follow-ups', list: followUps.upcoming, tone: 'amber' as const },
          ].map((sec) => (
            <section key={sec.title} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">{sec.title}</h3>
                <StatusBadge tone={sec.tone}>{sec.list.length}</StatusBadge>
              </div>
              {sec.list.length === 0 ? (
                <p className="text-xs text-slate-500">None scheduled.</p>
              ) : (
                <div className="space-y-2">
                  {sec.list.map((t) => (
                    <div
                      key={t.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs"
                    >
                      <div>
                        <button
                          type="button"
                          onClick={() => setSelectedLeadId(t.lead_id)}
                          className="font-semibold text-white hover:text-emerald-300"
                        >
                          {t.company_name || 'Lead'}
                        </button>
                        <p className="text-slate-300">{t.title}</p>
                        <p className={sec.tone === 'rose' ? 'text-rose-300' : 'text-slate-400'}>
                          {new Date(t.due_at).toLocaleString()}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleCompleteFollowUp(t)}
                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 px-2.5 py-1 text-emerald-200 hover:bg-emerald-500/15"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Complete
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </section>
          ))}
        </div>
      )}

      {/* Drawers & Modals */}
      {selectedLeadId ? (
        <LeadDetailDrawer
          leadId={selectedLeadId}
          onClose={() => setSelectedLeadId(null)}
          onChanged={() => void loadWorkspace()}
          onOpenOutreach={(id) => {
            setSelectedLeadId(null);
            setOutreachLeadId(id);
          }}
        />
      ) : null}

      {outreachLeadId ? (
        <OutreachEditorModal
          leadId={outreachLeadId}
          onClose={() => setOutreachLeadId(null)}
          onChanged={() => void loadWorkspace()}
        />
      ) : null}

      {showImport ? (
        <ImportLeadsModal
          onClose={() => setShowImport(false)}
          onImported={(msg) => {
            setFeedback(msg);
            void loadWorkspace();
          }}
        />
      ) : null}

      {showNewModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={(e) => void handleCreateLead(e)}
            className="w-full max-w-lg space-y-3 rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-white">Add Manual CRM Lead</h2>
              <button type="button" onClick={() => setShowNewModal(false)} className="text-slate-400">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              <label className="text-xs text-slate-400 sm:col-span-2">
                Company Name *
                <input
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400">
                Industry
                <input
                  value={newIndustry}
                  onChange={(e) => setNewIndustry(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400">
                Priority
                <select
                  value={newPriority}
                  onChange={(e) => setNewPriority(e.target.value as LeadPriority)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                >
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </label>
              <label className="text-xs text-slate-400">
                City
                <input
                  value={newCity}
                  onChange={(e) => setNewCity(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400">
                Country
                <input
                  value={newCountry}
                  onChange={(e) => setNewCountry(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400">
                Business Email
                <input
                  type="email"
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400">
                Business Phone
                <input
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400 sm:col-span-2">
                Website URL
                <input
                  value={newWebsite}
                  onChange={(e) => setNewWebsite(e.target.value)}
                  placeholder="https://company.ae"
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400 sm:col-span-2">
                Tags (comma separated)
                <input
                  value={newTags}
                  onChange={(e) => setNewTags(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs text-slate-400 sm:col-span-2">
                Notes
                <textarea
                  rows={2}
                  value={newNotes}
                  onChange={(e) => setNewNotes(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowNewModal(false)}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={creating}
                className="rounded-lg bg-emerald-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                {creating ? 'Creating…' : 'Create Lead'}
              </button>
            </div>
          </form>
        </div>
      ) : null}
    </div>
  );
}
