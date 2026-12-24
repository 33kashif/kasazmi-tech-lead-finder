import { useEffect, useState } from 'react';
import { Download, Search, X } from 'lucide-react';
import { fetchImportableCompanies, importCrmLeads } from '../../lib/api';
import type { ImportableCompanyItem, LeadSource } from '../../types/crm';
import { StatusBadge } from '../ui/StatusBadge';

interface ImportLeadsModalProps {
  onClose: () => void;
  onImported: (message: string) => void;
}

export function ImportLeadsModal({ onClose, onImported }: ImportLeadsModalProps) {
  const [dataType, setDataType] = useState<'all' | 'real' | 'mock'>('all');
  const [search, setSearch] = useState('');
  const [items, setItems] = useState<ImportableCompanyItem[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [leadSource, setLeadSource] = useState<LeadSource>('radar');
  const [loading, setLoading] = useState(true);
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    fetchImportableCompanies(dataType, search, controller.signal)
      .then((res) => setItems(res.items))
      .catch((err) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Load failed.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [dataType, search]);

  const toggle = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleImport = async () => {
    if (selected.length === 0) return;
    setImporting(true);
    setError(null);
    try {
      const res = await importCrmLeads({
        company_ids: selected,
        lead_source: leadSource,
        default_status: 'new',
        default_priority: 'medium',
      });
      onImported(
        `Imported ${res.imported_count} lead(s) into CRM (${res.skipped_duplicate_count} duplicate(s) skipped).`,
      );
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Import failed.');
    } finally {
      setImporting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div>
            <h2 className="text-base font-bold text-white">Import from Radar / Discovery</h2>
            <p className="text-xs text-slate-400">
              Companies already inside the CRM are automatically excluded to prevent duplicates.
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex flex-wrap gap-2 border-b border-slate-800 px-5 py-3">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-2 left-2.5 h-4 w-4 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search companies…"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pr-3 pl-8 text-xs text-white"
            />
          </div>
          <select
            value={dataType}
            onChange={(e) => setDataType(e.target.value as 'all' | 'real' | 'mock')}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="all">REAL &amp; MOCK</option>
            <option value="real">REAL only</option>
            <option value="mock">MOCK only</option>
          </select>
          <select
            value={leadSource}
            onChange={(e) => setLeadSource(e.target.value as LeadSource)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="radar">Source: Opportunity Radar</option>
            <option value="osm_discovery">Source: OSM Discovery</option>
            <option value="public_opportunity">Source: Public Opportunity</option>
            <option value="contact_intel">Source: Contact Intel</option>
          </select>
        </div>

        {error ? (
          <div className="mx-5 mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        ) : null}

        <div className="flex-1 space-y-2 overflow-y-auto px-5 py-3">
          {loading ? (
            <p className="text-xs text-slate-400">Loading available companies…</p>
          ) : items.length === 0 ? (
            <p className="text-xs text-slate-400">All matching companies are already in your CRM.</p>
          ) : (
            items.map((item) => {
              const checked = selected.includes(item.company_id);
              return (
                <label
                  key={item.company_id}
                  className={`flex cursor-pointer items-center justify-between gap-3 rounded-xl border p-3 text-xs transition ${
                    checked
                      ? 'border-emerald-500/50 bg-emerald-500/10'
                      : 'border-slate-800 bg-slate-950/60 hover:bg-slate-800/60'
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggle(item.company_id)}
                      className="mt-0.5 rounded border-slate-600 bg-slate-900"
                    />
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold text-white">{item.company_name}</span>
                        <StatusBadge tone={item.is_mock ? 'amber' : 'emerald'}>
                          {item.is_mock ? 'MOCK' : 'REAL'}
                        </StatusBadge>
                      </div>
                      <p className="mt-0.5 text-slate-400">
                        {item.industry || 'General'} · {[item.city, item.country].filter(Boolean).join(', ')}
                        {item.public_email ? ` · ${item.public_email}` : ''}
                      </p>
                    </div>
                  </div>
                  {item.radar_score !== null ? (
                    <span className="shrink-0 rounded-md bg-emerald-500/15 px-2 py-0.5 font-bold text-emerald-300">
                      {item.radar_score}
                    </span>
                  ) : null}
                </label>
              );
            })
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-800 px-5 py-3 text-xs">
          <span className="text-slate-400">{selected.length} selected</span>
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-300">
              Cancel
            </button>
            <button
              type="button"
              disabled={selected.length === 0 || importing}
              onClick={() => void handleImport()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              {importing ? 'Importing…' : `Import ${selected.length || ''} Lead(s)`}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
