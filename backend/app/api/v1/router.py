"""Root router assembling all v1 API endpoints."""

from fastapi import APIRouter

from app.api.v1.companies import router as companies_router
from app.api.v1.health import router as health_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(companies_router)
