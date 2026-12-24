import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  Clock,
  MailCheck,
  Sparkles,
  TrendingDown,
  TrendingUp,
  UserCheck,
  Users,
} from 'lucide-react';
import {
  stageLabel,
  type ChartDatum,
  type CrmDashboardResponse,
  type FollowUpTask,
} from '../../types/crm';
import { StatusBadge } from '../ui/StatusBadge';

interface CrmDashboardChartsProps {
  dashboard: CrmDashboardResponse;
  onOpenLead: (leadId: string) => void;
  onCompleteFollowUp: (task: FollowUpTask) => void;
}

function HorizontalBarChart({
  title,
  data,
  barColor,
  formatLabel,
}: {
  title: string;
  data: ChartDatum[];
  barColor: string;
  formatLabel?: (label: string) => string;
}) {
  const max = Math.max(1, ...data.map((d) => d.count));
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <h3 className="text-sm font-semibold text-white">{title}</h3>
      {data.length === 0 ? (
        <p className="mt-4 text-xs text-slate-500">No CRM leads recorded yet.</p>
      ) : (
        <div className="mt-4 space-y-2.5">
          {data.map((item) => {
            const pct = Math.round((item.count / max) * 100);
            return (
              <div key={item.label}>
                <div className="flex items-center justify-between text-xs">
                  <span className="truncate text-slate-300">
                    {formatLabel ? formatLabel(item.label) : item.label}
                  </span>
                  <span className="ml-2 font-semibold text-white">{item.count}</span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full rounded-full transition-all ${barColor}`}
                    style={{ width: `${item.count > 0 ? Math.max(4, pct) : 0}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function MonthlyBarChart({ data }: { data: ChartDatum[] }) {
  const max = Math.max(1, ...data.map((d) => d.count));
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <h3 className="text-sm font-semibold text-white">Monthly Lead Discovery</h3>
      {data.length === 0 ? (
        <p className="mt-4 text-xs text-slate-500">No discovery history yet.</p>
      ) : (
        <div className="mt-4 flex h-40 items-end gap-3 overflow-x-auto pb-1">
          {data.map((item) => {
            const pct = Math.round((item.count / max) * 100);
            return (
              <div key={item.label} className="flex min-w-[44px] flex-1 flex-col items-center gap-1">
                <span className="text-xs font-semibold text-emerald-300">{item.count}</span>
                <div className="flex h-24 w-full max-w-[36px] items-end rounded-t-md bg-slate-800/70">
                  <div
                    className="w-full rounded-t-md bg-emerald-500/80"
                    style={{ height: `${item.count > 0 ? Math.max(8, pct) : 0}%` }}
                  />
                </div>
                <span className="text-[10px] text-slate-400">{item.label}</span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function CrmDashboardCharts({
  dashboard,
  onOpenLead,
  onCompleteFollowUp,
}: CrmDashboardChartsProps) {
  const kpis = [
    { label: 'Total Leads', value: dashboard.total_leads, icon: Users, tone: 'text-white' },
    { label: 'New Leads', value: dashboard.new_leads, icon: Sparkles, tone: 'text-sky-300' },
    { label: 'Qualified', value: dashboard.qualified_leads, icon: UserCheck, tone: 'text-emerald-300' },
    { label: 'Contacted', value: dashboard.contacted_leads, icon: MailCheck, tone: 'text-sky-300' },
    { label: 'Interested', value: dashboard.interested_leads, icon: TrendingUp, tone: 'text-emerald-300' },
    { label: 'Follow-ups Due', value: dashboard.follow_ups_due, icon: CalendarClock, tone: 'text-amber-300' },
    { label: 'Converted Clients', value: dashboard.converted_clients, icon: CheckCircle2, tone: 'text-emerald-400' },
    { label: 'Lost', value: dashboard.lost_opportunities, icon: TrendingDown, tone: 'text-rose-300' },
  ];

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-8">
        {kpis.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
            <div className="flex items-center justify-between text-[11px] text-slate-400">
              <span className="truncate">{label}</span>
              <Icon className={`h-3.5 w-3.5 shrink-0 ${tone}`} />
            </div>
            <p className={`mt-2 text-2xl font-bold ${tone}`}>{value}</p>
          </div>
        ))}
      </div>

      {/* Conversion Rate Highlight */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-emerald-500/25 bg-emerald-500/5 px-5 py-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-emerald-300">
            Live Conversion Rate
          </p>
          <p className="mt-1 text-3xl font-bold text-white">{dashboard.conversion_rate}%</p>
        </div>
        <p className="max-w-md text-xs leading-relaxed text-slate-300">
          Calculated live from SQLite (`{dashboard.converted_clients}` converted out of{' '}
          `{dashboard.total_leads}` active non-archived CRM leads).
        </p>
      </div>

      {/* 4 Live Database Charts */}
      <div className="grid gap-4 lg:grid-cols-2">
        <HorizontalBarChart
          title="Leads by Status (10 Pipeline Stages)"
          data={dashboard.leads_by_status}
          barColor="bg-emerald-500/80"
          formatLabel={stageLabel}
        />
        <HorizontalBarChart
          title="Leads by Industry"
          data={dashboard.leads_by_industry}
          barColor="bg-sky-500/80"
        />
        <HorizontalBarChart
          title="Leads by Country"
          data={dashboard.leads_by_country}
          barColor="bg-amber-500/80"
        />
        <MonthlyBarChart data={dashboard.monthly_discovery} />
      </div>

      {/* Follow-up Reminders on Dashboard */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-2xl border border-rose-500/25 bg-slate-900/60 p-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-rose-200">
              <AlertCircle className="h-4 w-4 text-rose-400" />
              Overdue Follow-ups
            </h3>
            <StatusBadge tone="rose">{dashboard.overdue_follow_ups.length}</StatusBadge>
          </div>
          {dashboard.overdue_follow_ups.length === 0 ? (
            <p className="text-xs text-slate-500">No overdue follow-ups — you are caught up.</p>
          ) : (
            <div className="space-y-2">
              {dashboard.overdue_follow_ups.map((t) => (
                <div
                  key={t.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-500/20 bg-rose-500/5 px-3 py-2 text-xs"
                >
                  <div>
                    <button
                      type="button"
                      onClick={() => onOpenLead(t.lead_id)}
                      className="font-semibold text-white hover:text-emerald-300 hover:underline"
                    >
                      {t.company_name || 'Lead'}
                    </button>
                    <p className="text-slate-300">{t.title}</p>
                    <p className="text-[11px] text-rose-300">
                      Due: {new Date(t.due_at).toLocaleString()}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onCompleteFollowUp(t)}
                    className="rounded-lg border border-emerald-500/40 px-2.5 py-1 text-[11px] text-emerald-200 hover:bg-emerald-500/15"
                  >
                    Complete
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Clock className="h-4 w-4 text-amber-300" />
              Upcoming Follow-ups (Next 7 Days)
            </h3>
            <StatusBadge tone="amber">{dashboard.upcoming_follow_ups.length}</StatusBadge>
          </div>
          {dashboard.upcoming_follow_ups.length === 0 ? (
            <p className="text-xs text-slate-500">No follow-ups due in the next 7 days.</p>
          ) : (
            <div className="space-y-2">
              {dashboard.upcoming_follow_ups.map((t) => (
                <div
                  key={t.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs"
                >
                  <div>
                    <button
                      type="button"
                      onClick={() => onOpenLead(t.lead_id)}
                      className="font-semibold text-white hover:text-emerald-300 hover:underline"
                    >
                      {t.company_name || 'Lead'}
                    </button>
                    <p className="text-slate-300">{t.title}</p>
                    <p className="text-[11px] text-slate-400">
                      Due: {new Date(t.due_at).toLocaleString()}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onCompleteFollowUp(t)}
                    className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                  >
                    Complete
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
