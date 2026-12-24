import {
  Activity,
  Bot,
  Briefcase,
  Building2,
  Contact2,
  Database,
  Mail,
  PlugZap,
  Radar,
  SearchCheck,
  ShieldCheck,
  Settings,
} from 'lucide-react';
import { StatusBadge } from '../ui/StatusBadge';

export type NavKey =
  | 'overview'
  | 'radar'
  | 'companies'
  | 'audits'
  | 'hiring'
  | 'contacts'
  | 'crm'
  | 'drafts'
  | 'ai'
  | 'providers'
  | 'settings';

interface NavItem {
  key: NavKey;
  label: string;
  phaseLabel?: string;
  icon: typeof Radar;
}

const NAV_ITEMS: NavItem[] = [
  { key: 'overview', label: 'Foundation Overview', icon: Activity },
  { key: 'radar', label: 'Opportunity Radar', phaseLabel: 'MOCK', icon: Radar },
  { key: 'companies', label: 'Companies & OSM', phaseLabel: 'LIVE', icon: Building2 },
  { key: 'audits', label: 'Website Audits', phaseLabel: 'LIVE', icon: SearchCheck },
  { key: 'hiring', label: 'Public Opportunities', phaseLabel: 'LIVE', icon: Briefcase },
  { key: 'contacts', label: 'Contact Intel', phaseLabel: 'LIVE', icon: Contact2 },
  { key: 'crm', label: 'CRM Pipeline', phaseLabel: 'LIVE', icon: Database },
  { key: 'drafts', label: 'Email Drafts', phaseLabel: 'LIVE', icon: Mail },
  { key: 'ai', label: 'AI Assistant', phaseLabel: 'OPT', icon: Bot },
  { key: 'providers', label: 'Providers', phaseLabel: 'LIVE', icon: PlugZap },
  { key: 'settings', label: 'Settings & Rules', icon: Settings },
];

interface SidebarProps {
  active: NavKey;
  onSelect: (key: NavKey) => void;
}

export function Sidebar({ active, onSelect }: SidebarProps) {
  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-slate-800/80 bg-slate-950/80 backdrop-blur lg:w-72 lg:border-r lg:border-b-0">
      <div className="flex items-center gap-3 border-b border-slate-800/80 px-5 py-5">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30">
          <Radar className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm font-semibold tracking-wide text-white">KASAZMI TECH</p>
          <p className="text-xs text-slate-400">Lead Finder &amp; Radar</p>
        </div>
      </div>

      <nav className="flex gap-1.5 overflow-x-auto p-3 lg:flex-1 lg:flex-col lg:overflow-x-visible">
        {NAV_ITEMS.map(({ key, label, phaseLabel, icon: Icon }) => {
          const isActive = active === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => onSelect(key)}
              className={`flex shrink-0 items-center justify-between gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition ${
                isActive
                  ? 'bg-emerald-500/15 text-emerald-200 ring-1 ring-emerald-500/30'
                  : 'text-slate-300 hover:bg-slate-800/70 hover:text-white'
              }`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </span>
              {phaseLabel ? (
                <StatusBadge tone={isActive ? 'emerald' : 'slate'}>{phaseLabel}</StatusBadge>
              ) : null}
            </button>
          );
        })}
      </nav>

      <div className="hidden border-t border-slate-800/80 p-4 lg:block">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5">
          <div className="flex items-center gap-2 text-xs font-medium text-emerald-300">
            <ShieldCheck className="h-4 w-4" />
            <span>Zero-Budget Guardrails</span>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
            No paid API keys, no fabricated leads, and no automatic emails. Local-first architecture.
          </p>
        </div>
      </div>
    </aside>
  );
}
