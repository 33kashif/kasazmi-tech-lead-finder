"""Central export of all ORM models so Alembic discovers every table automatically."""

from app.db.models.audit import WebsiteAudit
from app.db.models.company import Company, CompanySource
from app.db.models.contact import BusinessContact, ContactSource, ContactVerification
from app.db.models.operations import AuditLog, HttpCache, ScanJob
from app.db.models.opportunity import PublicOpportunity
from app.db.models.outreach import OutreachDraft
from app.db.models.radar import OpportunityScore, OpportunitySignal

__all__ = [
    "AuditLog",
    "BusinessContact",
    "Company",
    "CompanySource",
    "ContactSource",
    "ContactVerification",
    "HttpCache",
    "OpportunityScore",
    "OpportunitySignal",
    "OutreachDraft",
    "PublicOpportunity",
    "ScanJob",
    "WebsiteAudit",
]
