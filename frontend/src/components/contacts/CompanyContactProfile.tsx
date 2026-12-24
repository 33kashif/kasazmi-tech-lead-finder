import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Edit3,
  ExternalLink,
  Globe,
  History,
  Mail,
  MapPin,
  MessageCircle,
  Phone,
  Plus,
  RefreshCw,
  Save,
  Share2,
  ShieldCheck,
  Star,
} from 'lucide-react';
import {
  addManualContact,
  enrichCompanyContacts,
  fetchCompanyContactHistory,
  fetchCompanyContactProfile,
  updateBusinessContact,
  updateCompanyCrmPrep,
} from '../../lib/api';
import type {
  BusinessContact,
  CompanyContactProfileResponse,
  ConfidenceLevel,
  ContactHistoryResponse,
  ContactType,
  EnrichContactsResponse,
  PreferredChannel,
  VerificationStatus,
} from '../../types/contacts';
import { StatusBadge } from '../ui/StatusBadge';

interface CompanyContactProfileProps {
  companyId: string;
  onBack: () => void;
}

const CONTACT_TYPE_LABELS: Record<ContactType, string> = {
  general_email: 'General Email',
  sales_email: 'Sales Email',
  inquiry_email: 'Inquiry Email',
  business_phone: 'Business Phone',
  whatsapp_business: 'WhatsApp Business',
  contact_page: 'Contact Page',
  social_link: 'Official Social',
  business_address: 'Business Address',
};

const VERIFICATION_LABELS: Record<VerificationStatus, string> = {
  domain_verified: 'Domain Verified',
  website_verified: 'Website Verified',
  publicly_listed: 'Publicly Listed',
  format_valid: 'Format Valid',
  unverified: 'Unverified',
  outdated: 'Outdated',
};

function verificationTone(
  status: VerificationStatus,
): 'emerald' | 'sky' | 'amber' | 'slate' | 'rose' {
  switch (status) {
    case 'domain_verified':
    case 'website_verified':
      return 'emerald';
    case 'publicly_listed':
      return 'sky';
    case 'format_valid':
      return 'amber';
    case 'outdated':
      return 'rose';
    default:
      return 'slate';
  }
}

function formatDateTime(value: string | null): string {
  if (!value) return 'Never';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export function CompanyContactProfile({ companyId, onBack }: CompanyContactProfileProps) {
  const [profile, setProfile] = useState<CompanyContactProfileResponse | null>(null);
  const [history, setHistory] = useState<ContactHistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [enriching, setEnriching] = useState(false);
  const [useCache, setUseCache] = useState(true);
  const [enrichResult, setEnrichResult] = useState<EnrichContactsResponse | null>(null);

  // CRM prep state
  const [preferredChannel, setPreferredChannel] = useState<PreferredChannel>('none');
  const [savedToCrm, setSavedToCrm] = useState(false);
  const [contacted, setContacted] = useState(false);
  const [companyNotes, setCompanyNotes] = useState('');
  const [savingPrep, setSavingPrep] = useState(false);
  const [prepSavedNotice, setPrepSavedNotice] = useState<string | null>(null);

  // Manual add form
  const [showAddForm, setShowAddForm] = useState(false);
  const [newType, setNewType] = useState<ContactType>('general_email');
  const [newValue, setNewValue] = useState('');
  const [newSourceUrl, setNewSourceUrl] = useState('');
  const [newPlatform, setNewPlatform] = useState('');
  const [newStatus, setNewStatus] = useState<VerificationStatus>('publicly_listed');
  const [newConfidence, setNewConfidence] = useState<ConfidenceLevel>('medium');
  const [newPreferred, setNewPreferred] = useState(false);
  const [newNotes, setNewNotes] = useState('');
  const [addingContact, setAddingContact] = useState(false);

  // Inline edit state
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState('');
  const [editStatus, setEditStatus] = useState<VerificationStatus>('publicly_listed');
  const [editNotes, setEditNotes] = useState('');
  const [editVerNote, setEditVerNote] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);

  const loadData = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const [prof, hist] = await Promise.all([
          fetchCompanyContactProfile(companyId, signal),
          fetchCompanyContactHistory(companyId, signal),
        ]);
        setProfile(prof);
        setHistory(hist);
        setPreferredChannel((prof.preferred_contact_channel as PreferredChannel) || 'none');
        setSavedToCrm(prof.saved_to_crm);
        setContacted(Boolean(prof.contacted_at));
        setCompanyNotes(prof.notes || '');
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load contact profile.');
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [companyId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadData(controller.signal);
    return () => controller.abort();
  }, [loadData]);

  const handleEnrich = async () => {
    setEnriching(true);
    setError(null);
    setEnrichResult(null);
    try {
      const res = await enrichCompanyContacts(companyId, useCache);
      setEnrichResult(res);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Contact enrichment failed.');
    } finally {
      setEnriching(false);
    }
  };

  const handleSavePrep = async () => {
    setSavingPrep(true);
    setPrepSavedNotice(null);
    setError(null);
    try {
      const updated = await updateCompanyCrmPrep(companyId, {
        preferred_contact_channel: preferredChannel,
        saved_to_crm: savedToCrm,
        contacted,
        notes: companyNotes,
      });
      setProfile(updated);
      setPrepSavedNotice('CRM contact preparation saved locally.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update CRM prep fields.');
    } finally {
      setSavingPrep(false);
    }
  };

  const handleAddContact = async (e: React.FormEvent) => {
    e.preventDefault();
    setAddingContact(true);
    setError(null);
    try {
      await addManualContact(companyId, {
        contact_type: newType,
        contact_value: newValue,
        source_url: newSourceUrl,
        source_type: 'manual',
        platform_label: newPlatform.trim() || null,
        verification_status: newStatus,
        confidence_level: newConfidence,
        is_preferred: newPreferred,
        notes: newNotes.trim() || null,
      });
      setShowAddForm(false);
      setNewValue('');
      setNewSourceUrl('');
      setNewPlatform('');
      setNewNotes('');
      setNewPreferred(false);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add business contact.');
    } finally {
      setAddingContact(false);
    }
  };

  const startEdit = (contact: BusinessContact) => {
    setEditingId(contact.id);
    setEditValue(contact.contact_value);
    setEditStatus(contact.verification_status);
    setEditNotes(contact.notes || '');
    setEditVerNote('');
  };

  const handleSaveEdit = async (contactId: string) => {
    setSavingEdit(true);
    setError(null);
    try {
      await updateBusinessContact(contactId, {
        contact_value: editValue,
        verification_status: editStatus,
        notes: editNotes,
        verification_note: editVerNote.trim() || undefined,
      });
      setEditingId(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update contact.');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleQuickAction = async (
    contactId: string,
    payload: { is_preferred?: boolean; verification_status?: VerificationStatus; verification_note?: string },
  ) => {
    setError(null);
    try {
      await updateBusinessContact(contactId, payload);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed.');
    }
  };

  if (loading && !profile) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
        Loading company contact profile…
      </div>
    );
  }

  if (!profile) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Contact Directory
        </button>
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          {error || 'Company contact profile not found.'}
        </div>
      </div>
    );
  }

  const emails = profile.contacts.filter((c) =>
    ['general_email', 'sales_email', 'inquiry_email'].includes(c.contact_type),
  );
  const phones = profile.contacts.filter((c) =>
    ['business_phone', 'whatsapp_business'].includes(c.contact_type),
  );
  const links = profile.contacts.filter((c) =>
    ['contact_page', 'social_link'].includes(c.contact_type),
  );
  const addresses = profile.contacts.filter((c) => c.contact_type === 'business_address');

  const renderContactGroup = (
    title: string,
    icon: typeof Mail,
    items: BusinessContact[],
    emptyText: string,
  ) => {
    const Icon = icon;
    return (
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Icon className="h-4 w-4 text-emerald-300" />
            {title}
          </h3>
          <StatusBadge tone="slate">{items.length}</StatusBadge>
        </div>

        {items.length === 0 ? (
          <p className="text-xs text-slate-500">{emptyText}</p>
        ) : (
          <div className="space-y-3">
            {items.map((contact) => {
              const isEditing = editingId === contact.id;
              return (
                <div
                  key={contact.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-medium text-slate-400">
                          {CONTACT_TYPE_LABELS[contact.contact_type]}
                          {contact.platform_label ? ` · ${contact.platform_label}` : ''}
                        </span>
                        <StatusBadge tone={verificationTone(contact.verification_status)}>
                          {VERIFICATION_LABELS[contact.verification_status]}
                        </StatusBadge>
                        {contact.is_preferred ? (
                          <StatusBadge tone="amber">
                            <Star className="h-3 w-3" /> Preferred
                          </StatusBadge>
                        ) : null}
                        {contact.is_manually_edited ? (
                          <StatusBadge tone="sky">Manual Locked</StatusBadge>
                        ) : null}
                        {contact.is_mock ? <StatusBadge tone="amber">MOCK</StatusBadge> : null}
                      </div>

                      {!isEditing ? (
                        <p className="mt-1.5 break-all text-sm font-medium text-white">
                          {contact.contact_type === 'contact_page' ||
                          contact.contact_type === 'social_link' ? (
                            <a
                              href={contact.contact_value}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-emerald-300 hover:underline"
                            >
                              {contact.contact_value}
                              <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                            </a>
                          ) : (
                            contact.contact_value
                          )}
                        </p>
                      ) : null}
                    </div>

                    {!isEditing ? (
                      <div className="flex flex-wrap items-center gap-1.5">
                        {!contact.is_preferred && contact.verification_status !== 'outdated' ? (
                          <button
                            type="button"
                            onClick={() => void handleQuickAction(contact.id, { is_preferred: true })}
                            className="rounded-md border border-slate-700 px-2 py-1 text-xs text-slate-300 hover:bg-slate-800"
                          >
                            Prefer
                          </button>
                        ) : null}
                        {contact.verification_status !== 'outdated' ? (
                          <button
                            type="button"
                            onClick={() =>
                              void handleQuickAction(contact.id, {
                                verification_status: 'outdated',
                                verification_note: 'Marked outdated by user review.',
                              })
                            }
                            className="rounded-md border border-rose-500/30 px-2 py-1 text-xs text-rose-300 hover:bg-rose-500/10"
                          >
                            Mark Outdated
                          </button>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => startEdit(contact)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2 py-1 text-xs text-slate-200 hover:bg-slate-800"
                        >
                          <Edit3 className="h-3 w-3" /> Edit
                        </button>
                      </div>
                    ) : null}
                  </div>

                  {isEditing ? (
                    <div className="mt-3 space-y-2.5 border-t border-slate-800 pt-3">
                      <div className="grid gap-2 sm:grid-cols-2">
                        <label className="block text-xs text-slate-400">
                          Value
                          <input
                            value={editValue}
                            onChange={(e) => setEditValue(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                          />
                        </label>
                        <label className="block text-xs text-slate-400">
                          Verification Status
                          <select
                            value={editStatus}
                            onChange={(e) => setEditStatus(e.target.value as VerificationStatus)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                          >
                            {(Object.keys(VERIFICATION_LABELS) as VerificationStatus[]).map((st) => (
                              <option key={st} value={st}>
                                {VERIFICATION_LABELS[st]}
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>
                      <label className="block text-xs text-slate-400">
                        Contact Notes
                        <textarea
                          rows={2}
                          value={editNotes}
                          onChange={(e) => setEditNotes(e.target.value)}
                          className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                        />
                      </label>
                      <label className="block text-xs text-slate-400">
                        Verification Review Note (appended to history)
                        <input
                          value={editVerNote}
                          onChange={(e) => setEditVerNote(e.target.value)}
                          placeholder="e.g., Confirmed on company footer"
                          className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                        />
                      </label>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={savingEdit}
                          onClick={() => void handleSaveEdit(contact.id)}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                        >
                          <Save className="h-3.5 w-3.5" /> {savingEdit ? 'Saving…' : 'Save Changes'}
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      {contact.notes ? (
                        <p className="mt-1.5 text-xs text-slate-300">Note: {contact.notes}</p>
                      ) : null}
                      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                        <span>Confidence: {contact.confidence_level}</span>
                        <span>Last verified: {formatDateTime(contact.last_verified_at)}</span>
                      </div>
                      {contact.sources.length > 0 ? (
                        <div className="mt-2 space-y-1 border-t border-slate-800/70 pt-2">
                          {contact.sources.map((src) => (
                            <div key={src.id} className="text-xs text-slate-400">
                              <span className="uppercase tracking-wider text-slate-500">
                                {src.source_type}:
                              </span>{' '}
                              <a
                                href={src.source_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 break-all text-sky-300 hover:underline"
                              >
                                {src.source_url}
                                <ExternalLink className="h-3 w-3 shrink-0" />
                              </a>
                              {src.evidence_excerpt ? (
                                <span className="ml-1 text-slate-500">— {src.evidence_excerpt}</span>
                              ) : null}
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
    );
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Contact Directory
        </button>

        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 text-xs text-slate-400">
            <input
              type="checkbox"
              checked={useCache}
              onChange={(e) => setUseCache(e.target.checked)}
              className="rounded border-slate-600 bg-slate-900 text-emerald-500"
            />
            Use 7-day HTTP cache
          </label>
          <button
            type="button"
            onClick={() => setShowAddForm((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" /> Add Contact Manually
          </button>
          <button
            type="button"
            disabled={enriching}
            onClick={() => void handleEnrich()}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${enriching ? 'animate-spin' : ''}`} />
            {enriching ? 'Finding Public Contacts…' : 'Find Public Contacts'}
          </button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">
          {error}
        </div>
      ) : null}

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-bold text-white">{profile.company_name}</h2>
              <StatusBadge tone={profile.is_mock ? 'amber' : 'emerald'}>
                {profile.is_mock ? 'MOCK DATA' : 'REAL PUBLIC DATA'}
              </StatusBadge>
              {profile.saved_to_crm ? <StatusBadge tone="sky">Saved to CRM</StatusBadge> : null}
              {profile.do_not_contact ? <StatusBadge tone="rose">Do Not Contact</StatusBadge> : null}
            </div>
            <p className="mt-1 text-sm text-slate-400">
              {profile.industry || 'General Business'} ·{' '}
              {[profile.city, profile.country].filter(Boolean).join(', ') || 'Location unspecified'}
              {profile.registry_number ? ` · Reg: ${profile.registry_number}` : ''}
            </p>
            {profile.full_address ? (
              <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-400">
                <MapPin className="h-3.5 w-3.5 text-slate-500" /> {profile.full_address}
              </p>
            ) : null}
          </div>
          {profile.website_url ? (
            <a
              href={profile.website_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-emerald-300 hover:bg-slate-800"
            >
              <Globe className="h-3.5 w-3.5" /> {profile.website_domain || profile.website_url}
              <ExternalLink className="h-3 w-3" />
            </a>
          ) : (
            <StatusBadge tone="slate">Website not found in available sources</StatusBadge>
          )}
        </div>

        <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-amber-200/90">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
          <span>{profile.verification_notice}</span>
        </div>
      </div>

      {enrichResult ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-100">
          <div className="flex flex-wrap items-center gap-2 font-semibold text-emerald-200">
            <CheckCircle2 className="h-4 w-4" />
            Enrichment Complete — {enrichResult.contacts_created} added, {enrichResult.contacts_updated} upgraded,{' '}
            {enrichResult.duplicates_merged} deduplicated, {enrichResult.contacts_skipped_manual} manual locked
          </div>
          <p className="mt-1 text-emerald-100/80">
            OSM fields checked: {enrichResult.osm_contacts_checked} · Live pages visited:{' '}
            {enrichResult.pages_visited.length} · Cache hits: {enrichResult.pages_from_cache.length}
            {enrichResult.robots_blocked_urls.length > 0
              ? ` · Blocked by robots.txt: ${enrichResult.robots_blocked_urls.length}`
              : ''}
          </p>
          {enrichResult.skipped_reason ? (
            <p className="mt-1 text-amber-200">{enrichResult.skipped_reason}</p>
          ) : null}
          {enrichResult.warnings.length > 0 ? (
            <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-amber-200">
              {enrichResult.warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {showAddForm ? (
        <form
          onSubmit={(e) => void handleAddContact(e)}
          className="rounded-2xl border border-slate-700 bg-slate-900/80 p-5"
        >
          <h3 className="text-sm font-semibold text-white">
            Manually Add Verified Public Business Contact
          </h3>
          <p className="mt-1 text-xs text-slate-400">
            Business-level contacts only. A public source URL is mandatory, and manually added contacts are locked from automatic overwrite.
          </p>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <label className="text-xs text-slate-400">
              Contact Type
              <select
                value={newType}
                onChange={(e) => setNewType(e.target.value as ContactType)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
              >
                {(Object.keys(CONTACT_TYPE_LABELS) as ContactType[]).map((t) => (
                  <option key={t} value={t}>
                    {CONTACT_TYPE_LABELS[t]}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs text-slate-400">
              Contact Value *
              <input
                required
                value={newValue}
                onChange={(e) => setNewValue(e.target.value)}
                placeholder="info@company.ae or +971 4 123 4567"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Source URL *
              <input
                required
                type="url"
                value={newSourceUrl}
                onChange={(e) => setNewSourceUrl(e.target.value)}
                placeholder="https://company.ae/contact"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Verification Status
              <select
                value={newStatus}
                onChange={(e) => setNewStatus(e.target.value as VerificationStatus)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
              >
                {(Object.keys(VERIFICATION_LABELS) as VerificationStatus[]).map((st) => (
                  <option key={st} value={st}>
                    {VERIFICATION_LABELS[st]}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs text-slate-400">
              Confidence
              <select
                value={newConfidence}
                onChange={(e) => setNewConfidence(e.target.value as ConfidenceLevel)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
              >
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </label>
            <label className="text-xs text-slate-400">
              Platform Label (optional)
              <input
                value={newPlatform}
                onChange={(e) => setNewPlatform(e.target.value)}
                placeholder="LinkedIn, WhatsApp Business…"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
              />
            </label>
          </div>
          <label className="mt-3 block text-xs text-slate-400">
            Notes (optional)
            <input
              value={newNotes}
              onChange={(e) => setNewNotes(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
            />
          </label>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={newPreferred}
                onChange={(e) => setNewPreferred(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900"
              />
              Mark as preferred contact for this channel
            </label>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setShowAddForm(false)}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={addingContact}
                className="rounded-lg bg-emerald-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                {addingContact ? 'Saving…' : 'Save Business Contact'}
              </button>
            </div>
          </div>
        </form>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {renderContactGroup(
            'Business Email Addresses',
            Mail,
            emails,
            'No business role emails found yet. Click "Find Public Contacts" or add one manually.',
          )}
          {renderContactGroup(
            'Business Phone & WhatsApp',
            Phone,
            phones,
            'No public business phone or explicit WhatsApp Business number saved yet.',
          )}
          {renderContactGroup(
            'Contact Pages & Official Social Links',
            Share2,
            links,
            'No contact page URL or official business social profiles extracted yet.',
          )}
          {renderContactGroup(
            'Public Business Addresses',
            MapPin,
            addresses,
            'No structured public business address recorded yet.',
          )}
        </div>

        <div className="space-y-5">
          {/* CRM Preparation Card (Phase 8 ready, NO auto-email) */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <MessageCircle className="h-4 w-4 text-sky-300" />
              CRM Readiness (Phase 8 Prep)
            </h3>
            <p className="mt-1 text-xs text-slate-400">
              Prepare verified contact preferences without sending any automated emails.
            </p>

            <div className="mt-4 space-y-3">
              <label className="block text-xs text-slate-400">
                Preferred Business Contact Channel
                <select
                  value={preferredChannel}
                  onChange={(e) => setPreferredChannel(e.target.value as PreferredChannel)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
                >
                  <option value="none">Not selected</option>
                  <option value="email">Business Email</option>
                  <option value="phone">Business Phone</option>
                  <option value="whatsapp_business">WhatsApp Business</option>
                  <option value="contact_page">Website Contact Form</option>
                  <option value="social_link">Official Social Profile</option>
                </select>
              </label>

              <label className="flex items-center gap-2 text-xs text-slate-200">
                <input
                  type="checkbox"
                  checked={savedToCrm}
                  onChange={(e) => setSavedToCrm(e.target.checked)}
                  className="rounded border-slate-600 bg-slate-900"
                />
                Saved to CRM pipeline
              </label>

              <label className="flex items-center gap-2 text-xs text-slate-200">
                <input
                  type="checkbox"
                  checked={contacted}
                  onChange={(e) => setContacted(e.target.checked)}
                  className="rounded border-slate-600 bg-slate-900"
                />
                Already contacted manually
              </label>
              {profile.contacted_at ? (
                <p className="text-[11px] text-emerald-300">
                  Contacted timestamp: {formatDateTime(profile.contacted_at)}
                </p>
              ) : null}

              <label className="block text-xs text-slate-400">
                Company Contact Notes
                <textarea
                  rows={4}
                  value={companyNotes}
                  onChange={(e) => setCompanyNotes(e.target.value)}
                  placeholder="Best hours to call, verified department details, outreach restrictions…"
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-white"
                />
              </label>

              <button
                type="button"
                disabled={savingPrep}
                onClick={() => void handleSavePrep()}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                {savingPrep ? 'Saving…' : 'Save CRM Prep'}
              </button>
              {prepSavedNotice ? (
                <p className="text-xs text-emerald-300">{prepSavedNotice}</p>
              ) : null}
            </div>
          </section>

          {/* Enrichment & Verification History */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <History className="h-4 w-4 text-emerald-300" />
              Enrichment &amp; Verification History
            </h3>

            <div className="mt-3 space-y-2">
              {history && history.enrichment_runs.length > 0 ? (
                <div>
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Recent Scans
                  </p>
                  <div className="space-y-1.5">
                    {history.enrichment_runs.slice(0, 5).map((run) => {
                      const d = run.details;
                      return (
                        <div
                          key={run.id}
                          className="rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-2 text-[11px] text-slate-300"
                        >
                          <div className="flex items-center gap-1 text-slate-400">
                            <Clock className="h-3 w-3" /> {formatDateTime(run.created_at)}
                          </div>
                          <p className="mt-0.5">
                            +{String(d.contacts_created ?? 0)} new ·{' '}
                            {String(d.duplicates_merged ?? 0)} dedup ·{' '}
                            {Array.isArray(d.pages_from_cache) ? d.pages_from_cache.length : 0} cached
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <p className="text-xs text-slate-500">No enrichment scans recorded yet.</p>
              )}

              {history && history.verification_events.length > 0 ? (
                <div className="pt-2">
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Status Changes
                  </p>
                  <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
                    {history.verification_events.slice(0, 15).map((ev) => (
                      <div
                        key={ev.id}
                        className="rounded-lg border border-slate-800 bg-slate-950/50 px-2.5 py-2 text-[11px]"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-1 text-slate-200">
                          <span>
                            {ev.previous_status ? `${ev.previous_status} → ` : ''}
                            <strong>{ev.new_status}</strong>
                          </span>
                          <span className="text-slate-500">{ev.method}</span>
                        </div>
                        {ev.note ? <p className="mt-0.5 text-slate-400">{ev.note}</p> : null}
                        <p className="mt-0.5 text-[10px] text-slate-500">
                          {formatDateTime(ev.checked_at)}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
                  <AlertTriangle className="h-3.5 w-3.5" /> No verification transitions yet.
                </div>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
