"""Data-access repository for Company records with atomic audit logging."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.audit import WebsiteAudit
from app.db.models.company import Company, CompanySource
from app.db.models.operations import AuditLog
from app.db.models.outreach import OutreachDraft
from app.db.models.radar import OpportunityScore, OpportunitySignal
from app.schemas.company import CompanyCreate, CompanyUpdate

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_company_name(name: str) -> str:
    """Normalize a company name for consistent duplicate detection."""
    cleaned = _NON_ALNUM_RE.sub(" ", name.lower()).strip()
    return " ".join(cleaned.split())


def extract_domain(url: str | None) -> str | None:
    """Extract lowercase hostname without leading www. from an HTTP/HTTPS URL."""
    if not url:
        return None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host or None


class DuplicateCompanyError(Exception):
    """Raised when inserting or updating a company violates uniqueness constraints."""


class CompanyRepository:
    """Encapsulates all database queries for companies so storage remains swappable."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, payload: CompanyCreate, *, actor: str = "local_user") -> Company:
        """Persist a new company and record an audit log entry in one transaction."""
        country = payload.country.strip()
        city = payload.city.strip()
        company = Company(
            legal_name=payload.legal_name.strip(),
            normalized_name=normalize_company_name(payload.legal_name),
            industry=payload.industry.strip() if payload.industry else None,
            country=country,
            city=city,
            full_address=payload.full_address.strip() if payload.full_address else None,
            latitude=payload.latitude,
            longitude=payload.longitude,
            osm_id=payload.osm_id.strip() if payload.osm_id else None,
            registry_number=payload.registry_number.strip() if payload.registry_number else None,
            website_url=payload.website_url,
            website_domain=extract_domain(payload.website_url),
            website_status=payload.website_status,
            incorporated_date=payload.incorporated_date,
            public_contact_email=payload.public_contact_email,
            public_phone=payload.public_phone.strip() if payload.public_phone else None,
            crm_stage=payload.crm_stage,
            do_not_contact=payload.do_not_contact,
            is_mock=payload.is_mock,
            notes=payload.notes,
        )
        self._session.add(company)
        try:
            self._session.flush()
            self._session.add(
                AuditLog(
                    actor=actor,
                    action="company.created",
                    entity_type="company",
                    entity_id=company.id,
                    details_json={
                        "legal_name": company.legal_name,
                        "country": company.country,
                        "city": company.city,
                        "is_mock": company.is_mock,
                    },
                    is_mock=company.is_mock,
                )
            )
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise DuplicateCompanyError(
                "A company with the same name and location (or OSM ID) already exists."
            ) from exc

        self._session.refresh(company)
        return company

    def get_by_id(self, company_id: str) -> Company | None:
        """Fetch a single company by its primary key UUID string."""
        return self._session.get(Company, company_id)

    def get_related_counts(self, company_id: str) -> dict[str, int]:
        """Count child records linked to a company without loading full collections."""
        counts: dict[str, int] = {}
        for label, model in (
            ("sources_count", CompanySource),
            ("audits_count", WebsiteAudit),
            ("signals_count", OpportunitySignal),
            ("scores_count", OpportunityScore),
            ("drafts_count", OutreachDraft),
        ):
            stmt = select(func.count()).select_from(model).where(model.company_id == company_id)
            counts[label] = int(self._session.scalar(stmt) or 0)
        return counts

    def list_companies(
        self,
        *,
        search: str | None = None,
        country: str | None = None,
        city: str | None = None,
        crm_stage: str | None = None,
        website_status: str | None = None,
        is_mock: bool | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[Company], int]:
        """Return a filtered page of companies plus total matching count."""
        filters = []
        if search and search.strip():
            pattern = f"%{search.strip().lower()}%"
            filters.append(
                or_(
                    func.lower(Company.legal_name).like(pattern),
                    func.lower(Company.normalized_name).like(pattern),
                    func.lower(func.coalesce(Company.industry, "")).like(pattern),
                    func.lower(func.coalesce(Company.website_domain, "")).like(pattern),
                )
            )
        if country is not None and country.strip():
            filters.append(func.lower(Company.country) == country.strip().lower())
        if city is not None and city.strip():
            filters.append(func.lower(Company.city) == city.strip().lower())
        if crm_stage is not None:
            filters.append(Company.crm_stage == crm_stage)
        if website_status is not None:
            filters.append(Company.website_status == website_status)
        if is_mock is not None:
            filters.append(Company.is_mock.is_(is_mock))

        count_stmt = select(func.count()).select_from(Company).where(*filters)
        total = int(self._session.scalar(count_stmt) or 0)

        items_stmt = (
            select(Company)
            .where(*filters)
            .order_by(Company.created_at.desc(), Company.legal_name.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._session.scalars(items_stmt).all())
        return items, total

    def update(
        self,
        company: Company,
        payload: CompanyUpdate,
        *,
        actor: str = "local_user",
    ) -> Company:
        """Apply partial updates to a company and log the changed field names."""
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return company

        changed_fields: list[str] = []
        for field_name, raw_value in updates.items():
            value = raw_value.strip() if isinstance(raw_value, str) else raw_value
            if field_name in {"country", "city"} and value is None:
                value = ""
            if getattr(company, field_name) != value:
                setattr(company, field_name, value)
                changed_fields.append(field_name)

        if "legal_name" in changed_fields:
            company.normalized_name = normalize_company_name(company.legal_name)
        if "website_url" in changed_fields:
            company.website_domain = extract_domain(company.website_url)

        if not changed_fields:
            return company

        # Record which fields were manually corrected so live re-discovery never overwrites them.
        existing_manual = list(company.manually_edited_fields or [])
        for field_name in changed_fields:
            if field_name not in existing_manual:
                existing_manual.append(field_name)
        company.manually_edited_fields = existing_manual

        try:
            self._session.flush()
            self._session.add(
                AuditLog(
                    actor=actor,
                    action="company.updated",
                    entity_type="company",
                    entity_id=company.id,
                    details_json={"changed_fields": changed_fields},
                    is_mock=company.is_mock,
                )
            )
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise DuplicateCompanyError(
                "Update conflicts with an existing company's name/location or OSM ID."
            ) from exc

        self._session.refresh(company)
        return company
