"""Central export of all ORM models so Alembic discovers every table automatically."""

from app.db.models.ai import AiInteraction
from app.db.models.audit import WebsiteAudit
from app.db.models.company import Company, CompanySource
from app.db.models.contact import BusinessContact, ContactSource, ContactVerification
from app.db.models.crm import (
    CommunicationEvent,
    CrmLead,
    FollowUpTask,
    LeadNote,
    LeadStatusHistory,
)
from app.db.models.operations import AuditLog, HttpCache, ScanJob
from app.db.models.opportunity import PublicOpportunity
from app.db.models.outreach import OutreachDraft
from app.db.models.providers import ProviderStatus
from app.db.models.radar import OpportunityScore, OpportunitySignal

__all__ = [
    "AiInteraction",
    "AuditLog",
    "BusinessContact",
    "CommunicationEvent",
    "Company",
    "CompanySource",
    "ContactSource",
    "ContactVerification",
    "CrmLead",
    "FollowUpTask",
    "HttpCache",
    "LeadNote",
    "LeadStatusHistory",
    "OpportunityScore",
    "OpportunitySignal",
    "OutreachDraft",
    "ProviderStatus",
    "PublicOpportunity",
    "ScanJob",
    "WebsiteAudit",
]
