"""Root router assembling all v1 API endpoints."""

from fastapi import APIRouter

from app.api.v1.ai import router as ai_router
from app.api.v1.audits import router as audits_router
from app.api.v1.companies import router as companies_router
from app.api.v1.contacts import router as contacts_router
from app.api.v1.crm import router as crm_router
from app.api.v1.discovery import router as discovery_router
from app.api.v1.health import router as health_router
from app.api.v1.opportunities import router as opportunities_router
from app.api.v1.providers import router as providers_router
from app.api.v1.radar import router as radar_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(companies_router)
api_router.include_router(radar_router)
api_router.include_router(discovery_router)
api_router.include_router(audits_router)
api_router.include_router(opportunities_router)
api_router.include_router(contacts_router)
api_router.include_router(crm_router)
api_router.include_router(ai_router)
api_router.include_router(providers_router)
