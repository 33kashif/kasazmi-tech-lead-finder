"""Repository for Phase 7 Public Business Contact Intelligence.

Maintains strict separation of REAL vs MOCK records, preserves contact provenance,
never overwrites manually edited contacts during automated enrichment, and logs
append-only verification history + AuditLog events.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    AuditLog,
    BusinessContact,
    Company,
    ContactSource,
    ContactVerification,
)
from app.services.contacts.enrichment import EnrichmentResult
from app.services.contacts.extractor import (
    ExtractedContact,
    is_valid_email_syntax,
    normalize_contact_value,
)

EMAIL_TYPES = frozenset({"general_email", "sales_email", "inquiry_email"})
VERIFICATION_NOTICE = (
    "A syntactically valid email or matching domain (domain_verified) does NOT confirm mailbox existence. "
    "No verification or promotional emails are ever sent automatically."
)

_STATUS_PRIORITY = {
    "domain_verified": 5,
    "website_verified": 4,
    "publicly_listed": 3,
    "format_valid": 2,
    "unverified": 1,
    "outdated": 0,
}


class ContactValidationError(ValueError):
    """Raised when a user supplies an invalid contact value or source URL."""


class ContactConflictError(ValueError):
    """Raised when an edit would collide with an existing duplicate contact."""


def _validate_source_url(raw_url: str) -> str:
    val = raw_url.strip()
    parsed = urlparse(val)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ContactValidationError("source_url must be a valid http:// or https:// URL.")
    return val[:1000]


def _validate_contact_value(contact_type: str, raw_value: str) -> str:
    val = raw_value.strip()
    if contact_type in EMAIL_TYPES:
        if not is_valid_email_syntax(val):
            raise ContactValidationError("Please provide a validly formatted business email address.")
        return val.lower()
    if contact_type in {"contact_page", "social_link"}:
        parsed = urlparse(val)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            raise ContactValidationError(f"{contact_type} must be a valid http:// or https:// URL.")
        return val[:1000]
    if contact_type in {"business_phone", "whatsapp_business"}:
        digits = "".join(ch for ch in val if ch.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise ContactValidationError("Phone/WhatsApp number must contain between 7 and 15 digits.")
        return val[:60]
    return val[:1000]


class ContactsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_company(self, company_id: str) -> Company | None:
        return self._session.get(Company, company_id)

    def get_contact(self, contact_id: str) -> BusinessContact | None:
        stmt = (
            select(BusinessContact)
            .where(BusinessContact.id == contact_id)
            .options(
                selectinload(BusinessContact.sources),
                selectinload(BusinessContact.verifications),
            )
        )
        return self._session.scalar(stmt)

    def upsert_enrichment_result(
        self,
        company: Company,
        enrichment: EnrichmentResult,
    ) -> dict[str, int]:
        """Persist extracted public contacts idempotently, preserving manual edits."""
        now = datetime.now(timezone.utc)
        created = 0
        updated = 0
        skipped_manual = 0
        duplicates_merged = 0
        seen_in_batch: set[tuple[str, str]] = set()

        for item in enrichment.extracted_contacts:
            key = (item.contact_type, item.normalized_value)
            if key in seen_in_batch:
                duplicates_merged += 1
            seen_in_batch.add(key)

            existing = self._session.scalar(
                select(BusinessContact).where(
                    BusinessContact.company_id == company.id,
                    BusinessContact.contact_type == item.contact_type,
                    BusinessContact.normalized_value == item.normalized_value,
                )
            )
            if existing is None:
                contact = BusinessContact(
                    company_id=company.id,
                    contact_type=item.contact_type,
                    contact_value=item.contact_value,
                    normalized_value=item.normalized_value,
                    platform_label=item.platform_label,
                    verification_status=item.verification_status,
                    confidence_level=item.confidence_level,
                    is_preferred=False,
                    is_manually_edited=False,
                    discovered_at=now,
                    last_verified_at=now,
                    is_mock=company.is_mock,
                )
                self._session.add(contact)
                self._session.flush()
                self._attach_source(contact, item, now)
                self._session.add(
                    ContactVerification(
                        contact_id=contact.id,
                        previous_status=None,
                        new_status=item.verification_status,
                        method=f"auto_enrichment:{item.source_type}",
                        note=item.evidence_excerpt,
                        checked_at=now,
                    )
                )
                created += 1
                continue

            # Preserve manually edited contact fields & status; still attach new source URL provenance.
            self._attach_source(existing, item, now)
            if existing.is_manually_edited:
                skipped_manual += 1
                continue

            prev_status = existing.verification_status
            existing.last_verified_at = now
            status_upgraded = False
            if (
                prev_status != "outdated"
                and _STATUS_PRIORITY.get(item.verification_status, 0)
                > _STATUS_PRIORITY.get(prev_status, 0)
            ):
                existing.verification_status = item.verification_status
                existing.confidence_level = item.confidence_level
                status_upgraded = True
                self._session.add(
                    ContactVerification(
                        contact_id=existing.id,
                        previous_status=prev_status,
                        new_status=item.verification_status,
                        method=f"auto_enrichment:{item.source_type}",
                        note=item.evidence_excerpt,
                        checked_at=now,
                    )
                )
            if not existing.platform_label and item.platform_label:
                existing.platform_label = item.platform_label
            if status_upgraded:
                updated += 1
            else:
                duplicates_merged += 1

        # Backfill Company quick-reference email/phone only if currently empty (respecting manual edits).
        if not company.public_contact_email:
            best_email = self._session.scalar(
                select(BusinessContact)
                .where(
                    BusinessContact.company_id == company.id,
                    BusinessContact.contact_type.in_(tuple(EMAIL_TYPES)),
                    BusinessContact.verification_status != "outdated",
                )
                .order_by(BusinessContact.is_preferred.desc(), BusinessContact.discovered_at.asc())
            )
            if best_email is not None:
                company.public_contact_email = best_email.contact_value

        if not company.public_phone:
            best_phone = self._session.scalar(
                select(BusinessContact)
                .where(
                    BusinessContact.company_id == company.id,
                    BusinessContact.contact_type == "business_phone",
                    BusinessContact.verification_status != "outdated",
                )
                .order_by(BusinessContact.is_preferred.desc(), BusinessContact.discovered_at.asc())
            )
            if best_phone is not None:
                company.public_phone = best_phone.contact_value

        self._session.add(
            AuditLog(
                actor="local_user",
                action="contacts.enriched",
                entity_type="company",
                entity_id=company.id,
                is_mock=company.is_mock,
                details_json={
                    "osm_contacts_checked": enrichment.osm_contacts_checked,
                    "contacts_created": created,
                    "contacts_updated": updated,
                    "contacts_skipped_manual": skipped_manual,
                    "duplicates_merged": duplicates_merged,
                    "pages_visited": enrichment.pages_visited,
                    "pages_from_cache": enrichment.pages_from_cache,
                    "robots_blocked_urls": enrichment.robots_blocked_urls,
                    "warnings": enrichment.warnings[:10],
                    "skipped_reason": enrichment.skipped_reason,
                },
            )
        )
        self._session.commit()

        total_now = int(
            self._session.scalar(
                select(func.count(BusinessContact.id)).where(BusinessContact.company_id == company.id)
            )
            or 0
        )
        return {
            "created": created,
            "updated": updated,
            "skipped_manual": skipped_manual,
            "duplicates_merged": duplicates_merged,
            "total_now": total_now,
        }

    def _attach_source(
        self,
        contact: BusinessContact,
        item: ExtractedContact,
        now: datetime,
    ) -> None:
        existing_src = self._session.scalar(
            select(ContactSource).where(
                ContactSource.contact_id == contact.id,
                ContactSource.source_url == item.source_url,
            )
        )
        if existing_src is None:
            self._session.add(
                ContactSource(
                    contact_id=contact.id,
                    source_type=item.source_type,
                    source_url=item.source_url,
                    evidence_excerpt=item.evidence_excerpt,
                    discovered_at=now,
                )
            )

    def create_manual_contact(
        self,
        company: Company,
        *,
        contact_type: str,
        contact_value: str,
        source_url: str,
        source_type: str = "manual",
        platform_label: str | None = None,
        verification_status: str = "publicly_listed",
        confidence_level: str = "medium",
        is_preferred: bool = False,
        notes: str | None = None,
        evidence_excerpt: str | None = None,
    ) -> BusinessContact:
        cleaned_value = _validate_contact_value(contact_type, contact_value)
        cleaned_source = _validate_source_url(source_url)
        norm = normalize_contact_value(contact_type, cleaned_value)

        duplicate = self._session.scalar(
            select(BusinessContact).where(
                BusinessContact.company_id == company.id,
                BusinessContact.contact_type == contact_type,
                BusinessContact.normalized_value == norm,
            )
        )
        if duplicate is not None:
            raise ContactConflictError(
                f"This company already has a {contact_type} contact matching '{cleaned_value}'."
            )

        now = datetime.now(timezone.utc)
        if is_preferred:
            self._clear_preferred(company.id, contact_type)

        contact = BusinessContact(
            company_id=company.id,
            contact_type=contact_type,
            contact_value=cleaned_value,
            normalized_value=norm,
            platform_label=platform_label.strip() if platform_label else None,
            verification_status=verification_status,
            confidence_level=confidence_level,
            is_preferred=is_preferred,
            is_manually_edited=True,
            notes=notes.strip() if notes else None,
            discovered_at=now,
            last_verified_at=now,
            is_mock=company.is_mock,
        )
        self._session.add(contact)
        self._session.flush()

        self._session.add(
            ContactSource(
                contact_id=contact.id,
                source_type=source_type,
                source_url=cleaned_source,
                evidence_excerpt=(evidence_excerpt or "Manually verified business contact entry.")[:500],
                discovered_at=now,
            )
        )
        self._session.add(
            ContactVerification(
                contact_id=contact.id,
                previous_status=None,
                new_status=verification_status,
                method="manual_entry",
                note=notes or "Added manually by user.",
                checked_at=now,
            )
        )
        self._session.add(
            AuditLog(
                actor="local_user",
                action="contact.created_manual",
                entity_type="business_contact",
                entity_id=contact.id,
                is_mock=company.is_mock,
                details_json={"company_id": company.id, "contact_type": contact_type},
            )
        )
        self._session.commit()
        return self.get_contact(contact.id)  # type: ignore[return-value]

    def update_contact(
        self,
        contact: BusinessContact,
        *,
        contact_value: str | None = None,
        verification_status: str | None = None,
        confidence_level: str | None = None,
        platform_label: str | None = None,
        is_preferred: bool | None = None,
        notes: str | None = None,
        verification_note: str | None = None,
    ) -> BusinessContact:
        now = datetime.now(timezone.utc)
        changes: list[str] = []

        if contact_value is not None:
            cleaned = _validate_contact_value(contact.contact_type, contact_value)
            new_norm = normalize_contact_value(contact.contact_type, cleaned)
            if new_norm != contact.normalized_value:
                dup = self._session.scalar(
                    select(BusinessContact).where(
                        BusinessContact.company_id == contact.company_id,
                        BusinessContact.contact_type == contact.contact_type,
                        BusinessContact.normalized_value == new_norm,
                        BusinessContact.id != contact.id,
                    )
                )
                if dup is not None:
                    raise ContactConflictError(
                        f"Another {contact.contact_type} record already matches '{cleaned}'."
                    )
            contact.contact_value = cleaned
            contact.normalized_value = new_norm
            changes.append("contact_value")

        prev_status = contact.verification_status
        if verification_status is not None and verification_status != prev_status:
            contact.verification_status = verification_status
            contact.last_verified_at = now
            self._session.add(
                ContactVerification(
                    contact_id=contact.id,
                    previous_status=prev_status,
                    new_status=verification_status,
                    method="manual_review",
                    note=verification_note or f"Status updated from {prev_status} to {verification_status}.",
                    checked_at=now,
                )
            )
            changes.append("verification_status")
        elif verification_note:
            contact.last_verified_at = now
            self._session.add(
                ContactVerification(
                    contact_id=contact.id,
                    previous_status=prev_status,
                    new_status=prev_status,
                    method="manual_review",
                    note=verification_note,
                    checked_at=now,
                )
            )

        if confidence_level is not None:
            contact.confidence_level = confidence_level
            changes.append("confidence_level")
        if platform_label is not None:
            contact.platform_label = platform_label.strip() or None
            changes.append("platform_label")
        if is_preferred is not None:
            if is_preferred:
                self._clear_preferred(contact.company_id, contact.contact_type)
            contact.is_preferred = is_preferred
            changes.append("is_preferred")
        if notes is not None:
            contact.notes = notes.strip() or None
            changes.append("notes")

        contact.is_manually_edited = True
        self._session.add(
            AuditLog(
                actor="local_user",
                action="contact.updated_manual",
                entity_type="business_contact",
                entity_id=contact.id,
                is_mock=contact.is_mock,
                details_json={"company_id": contact.company_id, "fields": changes},
            )
        )
        self._session.commit()
        return self.get_contact(contact.id)  # type: ignore[return-value]

    def update_company_crm_prep(
        self,
        company: Company,
        *,
        preferred_contact_channel: str | None = None,
        contacted: bool | None = None,
        saved_to_crm: bool | None = None,
        notes: str | None = None,
    ) -> Company:
        changed: list[str] = []
        if preferred_contact_channel is not None:
            company.preferred_contact_channel = (
                None if preferred_contact_channel == "none" else preferred_contact_channel
            )
            changed.append("preferred_contact_channel")
        if contacted is not None:
            company.contacted_at = datetime.now(timezone.utc) if contacted else None
            changed.append("contacted_at")
        if saved_to_crm is not None:
            company.saved_to_crm = saved_to_crm
            changed.append("saved_to_crm")
        if notes is not None:
            company.notes = notes.strip() or None
            changed.append("notes")

        self._session.add(
            AuditLog(
                actor="local_user",
                action="company.contact_crm_prep_updated",
                entity_type="company",
                entity_id=company.id,
                is_mock=company.is_mock,
                details_json={"fields": changed},
            )
        )
        self._session.commit()
        return company

    def _clear_preferred(self, company_id: str, contact_type: str) -> None:
        group = tuple(EMAIL_TYPES) if contact_type in EMAIL_TYPES else (contact_type,)
        existing = self._session.scalars(
            select(BusinessContact).where(
                BusinessContact.company_id == company_id,
                BusinessContact.contact_type.in_(group),
                BusinessContact.is_preferred.is_(True),
            )
        ).all()
        for row in existing:
            row.is_preferred = False

    def list_directory(
        self,
        *,
        search: str | None = None,
        country: str | None = None,
        city: str | None = None,
        industry: str | None = None,
        email_available: bool | None = None,
        phone_available: bool | None = None,
        website_available: bool | None = None,
        verification_status: str | None = None,
        data_type: str = "all",
        sort_by: str = "company_name",
        limit: int = 25,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return paginated, filtered company contact directory with live stats."""
        stmt = select(Company)
        if data_type == "real":
            stmt = stmt.where(Company.is_mock.is_(False))
        elif data_type == "mock":
            stmt = stmt.where(Company.is_mock.is_(True))

        companies = list(self._session.scalars(stmt).all())
        company_ids = [c.id for c in companies]

        contacts_by_company: dict[str, list[BusinessContact]] = {cid: [] for cid in company_ids}
        if company_ids:
            contacts = list(
                self._session.scalars(
                    select(BusinessContact)
                    .where(BusinessContact.company_id.in_(company_ids))
                    .options(selectinload(BusinessContact.sources))
                ).all()
            )
            for ct in contacts:
                contacts_by_company[ct.company_id].append(ct)

        countries_set: set[str] = set()
        cities_set: set[str] = set()
        industries_set: set[str] = set()

        stats_with_email = 0
        stats_with_phone = 0
        stats_with_whatsapp = 0
        stats_with_contact_page = 0
        stats_total_records = 0
        stats_verified = 0

        rows: list[dict[str, Any]] = []
        search_low = search.strip().lower() if search and search.strip() else None

        for comp in companies:
            if comp.country:
                countries_set.add(comp.country)
            if comp.city:
                cities_set.add(comp.city)
            if comp.industry:
                industries_set.add(comp.industry)

            c_list = contacts_by_company.get(comp.id, [])
            emails = [c for c in c_list if c.contact_type in EMAIL_TYPES]
            phones = [c for c in c_list if c.contact_type == "business_phone"]
            whatsapps = [c for c in c_list if c.contact_type == "whatsapp_business"]
            contact_pages = [c for c in c_list if c.contact_type == "contact_page"]
            socials = [c for c in c_list if c.contact_type == "social_link"]

            stats_total_records += len(c_list)
            stats_verified += sum(
                1 for c in c_list if c.verification_status in {"domain_verified", "website_verified"}
            )
            has_email = bool(emails or comp.public_contact_email)
            has_phone = bool(phones or comp.public_phone)
            has_wa = bool(whatsapps)
            has_cp = bool(contact_pages)
            has_web = bool(comp.website_url and comp.website_url.strip())

            if has_email:
                stats_with_email += 1
            if has_phone:
                stats_with_phone += 1
            if has_wa:
                stats_with_whatsapp += 1
            if has_cp:
                stats_with_contact_page += 1

            # Pick preferred/best summary contact per channel.
            emails_sorted = sorted(
                emails,
                key=lambda x: (x.is_preferred, _STATUS_PRIORITY.get(x.verification_status, 0)),
                reverse=True,
            )
            phones_sorted = sorted(
                phones,
                key=lambda x: (x.is_preferred, _STATUS_PRIORITY.get(x.verification_status, 0)),
                reverse=True,
            )
            primary_email = emails_sorted[0].contact_value if emails_sorted else comp.public_contact_email
            primary_phone = phones_sorted[0].contact_value if phones_sorted else comp.public_phone
            whatsapp_val = whatsapps[0].contact_value if whatsapps else None
            contact_page_url = contact_pages[0].contact_value if contact_pages else None

            top_status: str | None = None
            primary_source_url: str | None = None
            last_verified: datetime | None = None
            max_discovered: datetime | None = None

            if c_list:
                best = max(c_list, key=lambda x: _STATUS_PRIORITY.get(x.verification_status, -1))
                top_status = best.verification_status
                if best.sources:
                    primary_source_url = best.sources[0].source_url
                ver_dates = [c.last_verified_at for c in c_list if c.last_verified_at is not None]
                last_verified = max(ver_dates) if ver_dates else None
                max_discovered = max(c.discovered_at for c in c_list)

            # Apply filters
            if country and comp.country.lower() != country.lower():
                continue
            if city and comp.city.lower() != city.lower():
                continue
            if industry and (comp.industry or "").lower() != industry.lower():
                continue
            if email_available is True and not has_email:
                continue
            if email_available is False and has_email:
                continue
            if phone_available is True and not has_phone:
                continue
            if phone_available is False and has_phone:
                continue
            if website_available is True and not has_web:
                continue
            if website_available is False and has_web:
                continue
            if verification_status and not any(
                c.verification_status == verification_status for c in c_list
            ):
                continue
            if search_low:
                haystack = " ".join(
                    [
                        comp.legal_name,
                        comp.industry or "",
                        comp.city,
                        comp.country,
                        primary_email or "",
                        primary_phone or "",
                        comp.website_url or "",
                    ]
                ).lower()
                if search_low not in haystack:
                    continue

            rows.append(
                {
                    "company_id": comp.id,
                    "company_name": comp.legal_name,
                    "industry": comp.industry,
                    "country": comp.country,
                    "city": comp.city,
                    "website_url": comp.website_url,
                    "website_domain": comp.website_domain,
                    "primary_email": primary_email,
                    "primary_phone": primary_phone,
                    "whatsapp_business": whatsapp_val,
                    "contact_page_url": contact_page_url,
                    "top_verification_status": top_status,
                    "primary_source_url": primary_source_url,
                    "last_verified_at": last_verified,
                    "_max_discovered": max_discovered,
                    "total_contacts": len(c_list),
                    "email_count": len(emails),
                    "phone_count": len(phones),
                    "social_count": len(socials),
                    "preferred_contact_channel": comp.preferred_contact_channel,
                    "contacted_at": comp.contacted_at,
                    "saved_to_crm": comp.saved_to_crm,
                    "is_mock": comp.is_mock,
                }
            )

        min_dt = datetime(1970, 1, 1, tzinfo=timezone.utc)

        def _aware(dt: datetime | None) -> datetime:
            if dt is None:
                return min_dt
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)

        if sort_by == "recently_verified":
            rows.sort(key=lambda r: _aware(r["last_verified_at"]), reverse=True)
        elif sort_by == "recently_discovered":
            rows.sort(key=lambda r: _aware(r["_max_discovered"]), reverse=True)
        elif sort_by == "contacts_count":
            rows.sort(key=lambda r: (r["total_contacts"], r["company_name"].lower()), reverse=True)
        else:
            rows.sort(key=lambda r: r["company_name"].lower())

        total = len(rows)
        page_items = rows[offset : offset + limit]
        for item in page_items:
            item.pop("_max_discovered", None)

        return {
            "items": page_items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "stats": {
                "total_companies": len(companies),
                "companies_with_email": stats_with_email,
                "companies_with_phone": stats_with_phone,
                "companies_with_whatsapp": stats_with_whatsapp,
                "companies_with_contact_page": stats_with_contact_page,
                "total_contact_records": stats_total_records,
                "domain_or_website_verified": stats_verified,
            },
            "filters": {
                "countries": sorted(countries_set),
                "cities": sorted(cities_set),
                "industries": sorted(industries_set),
            },
            "verification_notice": VERIFICATION_NOTICE,
        }

    def get_company_profile(self, company: Company) -> dict[str, Any]:
        contacts = list(
            self._session.scalars(
                select(BusinessContact)
                .where(BusinessContact.company_id == company.id)
                .options(
                    selectinload(BusinessContact.sources),
                    selectinload(BusinessContact.verifications),
                )
                .order_by(
                    BusinessContact.is_preferred.desc(),
                    BusinessContact.contact_type.asc(),
                    BusinessContact.discovered_at.desc(),
                )
            ).all()
        )
        history = self._get_company_verification_events(company.id)
        return {
            "company_id": company.id,
            "company_name": company.legal_name,
            "industry": company.industry,
            "country": company.country,
            "city": company.city,
            "full_address": company.full_address,
            "website_url": company.website_url,
            "website_domain": company.website_domain,
            "registry_number": company.registry_number,
            "crm_stage": company.crm_stage,
            "saved_to_crm": company.saved_to_crm,
            "do_not_contact": company.do_not_contact,
            "preferred_contact_channel": company.preferred_contact_channel,
            "contacted_at": company.contacted_at,
            "notes": company.notes,
            "is_mock": company.is_mock,
            "contacts": contacts,
            "history": history,
            "verification_notice": VERIFICATION_NOTICE,
        }

    def get_company_history(self, company: Company) -> dict[str, Any]:
        runs = list(
            self._session.scalars(
                select(AuditLog)
                .where(
                    AuditLog.entity_type == "company",
                    AuditLog.entity_id == company.id,
                    AuditLog.action == "contacts.enriched",
                )
                .order_by(AuditLog.created_at.desc())
                .limit(25)
            ).all()
        )
        enrichment_runs = [
            {
                "id": r.id,
                "created_at": r.created_at.isoformat(),
                "details": r.details_json or {},
            }
            for r in runs
        ]
        return {
            "company_id": company.id,
            "company_name": company.legal_name,
            "enrichment_runs": enrichment_runs,
            "verification_events": self._get_company_verification_events(company.id),
        }

    def _get_company_verification_events(self, company_id: str) -> list[ContactVerification]:
        return list(
            self._session.scalars(
                select(ContactVerification)
                .join(BusinessContact, ContactVerification.contact_id == BusinessContact.id)
                .where(BusinessContact.company_id == company_id)
                .order_by(ContactVerification.checked_at.desc())
                .limit(100)
            ).all()
        )
