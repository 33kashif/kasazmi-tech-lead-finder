import { useState } from 'react';
import { CalendarClock, Mail } from 'lucide-react';
import { CRM_STAGES, type CrmLead, type CrmStage } from '../../types/crm';
import { StatusBadge } from '../ui/StatusBadge';

interface CrmKanbanBoardProps {
  leads: CrmLead[];
  onMoveStage: (leadId: string, nextStage: CrmStage) => Promise<void>;
  onOpenLead: (leadId: string) => void;
  onOpenDrafts: (lead: CrmLead) => void;
}

export function CrmKanbanBoard({
  leads,
  onMoveStage,
  onOpenLead,
  onOpenDrafts,
}: CrmKanbanBoardProps) {
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dropStage, setDropStage] = useState<CrmStage | null>(null);

  const handleDrop = async (stage: CrmStage) => {
    setDropStage(null);
    if (!draggingId) return;
    const lead = leads.find((l) => l.id === draggingId);
    setDraggingId(null);
    if (!lead || lead.status === stage) return;
    await onMoveStage(lead.id, stage);
  };

  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-400">
        Drag and drop lead cards across any of the 10 pipeline stages (or use the quick stage selector on each card).
      </p>
      <div className="flex gap-3 overflow-x-auto pb-4">
        {CRM_STAGES.map((stage) => {
          const stageLeads = leads.filter((l) => l.status === stage.key);
          const isOver = dropStage === stage.key;
          return (
            <div
              key={stage.key}
              onDragOver={(e) => {
                e.preventDefault();
                setDropStage(stage.key);
              }}
              onDragLeave={() => {
                if (dropStage === stage.key) setDropStage(null);
              }}
              onDrop={() => void handleDrop(stage.key)}
              className={`flex w-72 shrink-0 flex-col rounded-2xl border p-3 transition ${
                isOver
                  ? 'border-emerald-400 bg-emerald-500/10'
                  : 'border-slate-800 bg-slate-950/60'
              }`}
            >
              <div className="mb-3 flex items-center justify-between gap-2 px-1">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                  {stage.label}
                </h3>
                <StatusBadge tone={stage.tone}>{stageLeads.length}</StatusBadge>
              </div>

              <div className="flex-1 space-y-2.5">
                {stageLeads.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-800 px-3 py-6 text-center text-[11px] text-slate-500">
                    Drop lead here
                  </div>
                ) : (
                  stageLeads.map((lead) => (
                    <div
                      key={lead.id}
                      draggable
                      onDragStart={() => setDraggingId(lead.id)}
                      onDragEnd={() => {
                        setDraggingId(null);
                        setDropStage(null);
                      }}
                      className="cursor-grab rounded-xl border border-slate-800 bg-slate-900/90 p-3 shadow-sm transition hover:border-slate-600 active:cursor-grabbing"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => onOpenLead(lead.id)}
                          className="text-left text-sm font-semibold text-white hover:text-emerald-300"
                        >
                          {lead.company_name}
                        </button>
                        {lead.opportunity_score !== null ? (
                          <span className="shrink-0 rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[11px] font-bold text-emerald-300">
                            {lead.opportunity_score}
                          </span>
                        ) : null}
                      </div>

                      <p className="mt-1 text-[11px] text-slate-400">
                        {lead.industry || 'General'} · {[lead.city, lead.country].filter(Boolean).join(', ')}
                      </p>

                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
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
                        {lead.is_mock ? <StatusBadge tone="amber">MOCK</StatusBadge> : null}
                        {lead.pending_follow_ups > 0 ? (
                          <StatusBadge tone="sky">
                            <CalendarClock className="h-2.5 w-2.5" /> {lead.pending_follow_ups}
                          </StatusBadge>
                        ) : null}
                      </div>

                      <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-slate-800 pt-2">
                        <select
                          aria-label={`Move ${lead.company_name} stage`}
                          value={lead.status}
                          onChange={(e) => void onMoveStage(lead.id, e.target.value as CrmStage)}
                          className="rounded border border-slate-700 bg-slate-950 px-1.5 py-1 text-[11px] text-slate-200"
                        >
                          {CRM_STAGES.map((st) => (
                            <option key={st.key} value={st.key}>
                              {st.label}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          onClick={() => onOpenDrafts(lead)}
                          className="inline-flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-[11px] text-emerald-200 hover:bg-emerald-500/20"
                        >
                          <Mail className="h-3 w-3" /> Draft ({lead.draft_count})
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
