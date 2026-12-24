import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, CircleDashed, Clock, Sparkles } from 'lucide-react';
import { BackendStatusCard } from './components/dashboard/BackendStatusCard';
import { Sidebar, type NavKey } from './components/layout/Sidebar';
import { StatusBadge } from './components/ui/StatusBadge';
import { fetchHealth, fetchRoadmap } from './lib/api';
import { AiAssistantPage } from './pages/AiAssistantPage';
import { AuditsPage } from './pages/AuditsPage';
import { ContactsPage } from './pages/ContactsPage';
import { CrmPage } from './pages/CrmPage';
import { DiscoveryPage } from './pages/DiscoveryPage';
import { OpportunitiesPage } from './pages/OpportunitiesPage';
import { OpportunityRadarPage } from './pages/OpportunityRadarPage';
import { ProvidersPage } from './pages/ProvidersPage';
import type { HealthResponse, PhaseSummary } from './types/system';

export default function App() {
  const [activeNav, setActiveNav] = useState<NavKey>('radar');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [phases, setPhases] = useState<PhaseSummary[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadSystemStatus = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const [healthData, roadmapData] = await Promise.all([
        fetchHealth(signal),
        fetchRoadmap(signal),
      ]);
      setHealth(healthData);
      setPhases(roadmapData.phases);
    } catch (err) {
      if (signal?.aborted) return;
      setHealth(null);
      setError(err instanceof Error ? err.message : 'Unable to reach backend API.');
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadSystemStatus(controller.signal);
    return () => controller.abort();
  }, [loadSystemStatus]);

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <Sidebar active={activeNav} onSelect={setActiveNav} />

      <main className="flex-1 p-5 sm:p-8">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-slate-800/80 pb-5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone="emerald">
                {health ? `Phase ${health.phase} · Active` : 'Phase 9 · Local AI (Optional)'}
              </StatusBadge>
              <StatusBadge tone="sky">$0 Zero-Budget Mode</StatusBadge>
              <StatusBadge
                tone={
                  activeNav === 'companies' ||
                  activeNav === 'audits' ||
                  activeNav === 'hiring' ||
                  activeNav === 'contacts' ||
                  activeNav === 'crm' ||
                  activeNav === 'drafts' ||
                  activeNav === 'ai' ||
                  activeNav === 'providers'
                    ? 'emerald'
                    : 'amber'
                }
              >
                {activeNav === 'companies'
                  ? 'REAL · OSM (ODbL)'
                  : activeNav === 'audits'
                    ? 'SSRF-Safe Auditor'
                    : activeNav === 'hiring'
                      ? 'Public Feeds Only'
                      : activeNav === 'contacts'
                        ? 'Public Business Contacts'
                        : activeNav === 'crm' || activeNav === 'drafts'
                          ? 'No Auto-Send'
                          : activeNav === 'ai'
                            ? 'Local Ollama Optional'
                            : activeNav === 'providers'
                              ? 'Zero Exposed Keys'
                              : 'REAL & MOCK Separated'}
              </StatusBadge>
            </div>
            <h1 className="mt-2.5 text-2xl font-bold tracking-tight text-white sm:text-3xl">
              {activeNav === 'radar'
                ? 'Opportunity Radar'
                : activeNav === 'companies'
                  ? 'Live Business Discovery (OpenStreetMap)'
                  : activeNav === 'audits'
                    ? 'Automatic Website Auditing'
                    : activeNav === 'hiring'
                      ? 'Public Hiring & Growth Opportunities'
                      : activeNav === 'contacts'
                        ? 'Public Business Contact Intelligence'
                        : activeNav === 'crm'
                          ? 'CRM & Pipeline Management'
                          : activeNav === 'drafts'
                            ? 'Smart Outreach Email Drafts'
                            : activeNav === 'ai'
                              ? 'Local AI Assistant (Ollama)'
                              : activeNav === 'providers'
                                ? 'Data Provider Status & Configuration'
                                : 'AI Lead Finder & Opportunity Radar'}
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              {activeNav === 'radar'
                ? 'Transparent 0–100 deterministic scoring with freshness decay, confidence factors, and duplicate detection.'
                : activeNav === 'companies'
                  ? 'Discover public businesses in Dubai, UAE and beyond via free Overpass API with caching, map view, and ODbL attribution.'
                  : activeNav === 'audits'
                    ? 'Evidence-backed SEO, mobile, security, availability, and PDF reports synced with Opportunity Radar.'
                    : activeNav === 'hiring'
                      ? 'Free public job boards and permitted RSS feeds classified across 7 digital-demand categories.'
                      : activeNav === 'contacts'
                        ? 'Publicly published business contacts with source URL provenance, verification history, and zero email guessing.'
                        : activeNav === 'crm' || activeNav === 'drafts'
                          ? '10-stage Kanban CRM, live charts, follow-up tasks, communication timeline, and zero-cost template drafts (.txt/.eml).'
                          : activeNav === 'ai'
                            ? 'Optional loopback-only Ollama analysis, Radar explanations, outreach tones, and automatic deterministic fallback.'
                            : 'Separate React + TypeScript + Tailwind frontend communicating with Python FastAPI locally.'}
            </p>
          </div>
        </header>

        {activeNav === 'radar' ? (
          <OpportunityRadarPage />
        ) : activeNav === 'companies' ? (
          <DiscoveryPage />
        ) : activeNav === 'audits' ? (
          <AuditsPage />
        ) : activeNav === 'hiring' ? (
          <OpportunitiesPage />
        ) : activeNav === 'contacts' ? (
          <ContactsPage />
        ) : activeNav === 'crm' ? (
          <CrmPage initialTab="dashboard" />
        ) : activeNav === 'drafts' ? (
          <CrmPage initialTab="table" />
        ) : activeNav === 'ai' ? (
          <AiAssistantPage />
        ) : activeNav === 'providers' ? (
          <ProvidersPage />
        ) : activeNav === 'overview' ? (
          <div className="space-y-6">
            <BackendStatusCard
              health={health}
              loading={loading}
              error={error}
              onRetry={() => void loadSystemStatus()}
            />

            <section className="grid gap-4 md:grid-cols-3">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <p className="text-xs font-medium uppercase tracking-wider text-emerald-300">
                  Core Engine
                </p>
                <h3 className="mt-2 text-lg font-semibold text-white">Opportunity Radar</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                  Active in Phase 3 with deterministic 0–100 scoring, freshness decay, duplicate
                  detection, and clearly labeled MOCK companies.
                </p>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <p className="text-xs font-medium uppercase tracking-wider text-sky-300">
                  Database Layer
                </p>
                <h3 className="mt-2 text-lg font-semibold text-white">SQLite (Upgrade-Ready)</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                  Local SQLite is active via modular SQLAlchemy 2.0 + Alembic migrations so
                  PostgreSQL or Supabase can plug in later.
                </p>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <p className="text-xs font-medium uppercase tracking-wider text-amber-300">
                  AI Strategy
                </p>
                <h3 className="mt-2 text-lg font-semibold text-white">No Paid API Required</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
                  Rule-based intelligence runs fast with zero cost. Local Ollama AI is completely
                  optional in Phase 9.
                </p>
              </div>
            </section>

            <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-white">
                    10-Phase Zero-Budget Roadmap
                  </h2>
                  <p className="text-xs text-slate-400">
                    Loaded live from FastAPI <code className="text-slate-300">/api/v1/roadmap</code>
                  </p>
                </div>
                <StatusBadge tone="slate">{phases.length || 10} phases</StatusBadge>
              </div>

              {phases.length > 0 ? (
                <div className="grid gap-3 md:grid-cols-2">
                  {phases.map((phase) => (
                    <div
                      key={phase.number}
                      className={`rounded-xl border p-3.5 ${phase.status === 'in_progress'
                        ? 'border-emerald-500/40 bg-emerald-500/5'
                        : 'border-slate-800 bg-slate-950/50'
                        }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-2 text-sm font-medium text-white">
                          {phase.status === 'complete' ? (
                            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                          ) : phase.status === 'in_progress' ? (
                            <Clock className="h-4 w-4 text-emerald-300" />
                          ) : (
                            <CircleDashed className="h-4 w-4 text-slate-500" />
                          )}
                          Phase {phase.number}: {phase.title}
                        </span>
                        <StatusBadge
                          tone={
                            phase.status === 'complete' || phase.status === 'in_progress'
                              ? 'emerald'
                              : 'slate'
                          }
                        >
                          {phase.status === 'in_progress' ? 'Active' : phase.status}
                        </StatusBadge>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                        {phase.summary}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-slate-400">
                  Start the FastAPI backend to load the live roadmap status.
                </p>
              )}
            </section>
          </div>
        ) : activeNav === 'settings' ? (
          <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
            <div className="flex items-center gap-2 text-emerald-300">
              <Sparkles className="h-5 w-5" />
              <h2 className="text-lg font-semibold text-white">
                Zero-Budget Rules &amp; Configuration
              </h2>
            </div>
            <ul className="mt-4 space-y-2.5 text-sm text-slate-300">
              <li>
                • Frontend and backend remain strictly separate (
                <code className="text-emerald-200">frontend/</code> and{' '}
                <code className="text-emerald-200">backend/</code>).
              </li>
              <li>• No API keys or secrets are stored in frontend code.</li>
              <li>
                • Local SQLite database and <code className="text-emerald-200">.env</code> files are
                excluded from Git.
              </li>
              <li>• Every future discovered record must keep its source URL.</li>
              <li>• Mock data is clearly badged separately from live public sources.</li>
              <li>• Unsolicited automatic emails are never sent.</li>
            </ul>
          </section>
        ) : (
          <CrmPage initialTab="dashboard" />
        )}
      </main>
    </div>
  );
}
