"""Async FastAPI endpoints for Phase 9 Optional Local Ollama AI."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AiInteraction, Company
from app.db.session import get_db
from app.schemas.ai import (
    AiAssistantRequest,
    AiAssistantResponse,
    AiCompanyRequest,
    AiHistoryItem,
    AiInsightResponse,
    AiInteractionType,
    AiOutreachRequest,
    AiOutreachResponse,
    InstalledModelResponse,
    OllamaStatusResponse,
)
from app.services.ai.assistant import AiService
from app.services.ai.ollama_client import OllamaClient, OllamaError

router = APIRouter(prefix="/ai", tags=["local-ai-ollama"])


def get_ollama_client() -> OllamaClient:
    return OllamaClient()


@router.get("/status", response_model=OllamaStatusResponse, summary="Detect local Ollama status and installed models")
async def get_ai_status(
    model: str | None = Query(default=None, max_length=120),
    client: OllamaClient = Depends(get_ollama_client),
) -> OllamaStatusResponse:
    st = await client.check_status(selected_model=model)
    return OllamaStatusResponse(
        ollama_running=st.ollama_running,
        configured_enabled=st.configured_enabled,
        base_url=st.base_url,
        default_model=st.default_model,
        selected_model=st.selected_model,
        model_available=st.model_available,
        available_models=[
            InstalledModelResponse(name=m.name, size_gb=m.size_gb, modified_at=m.modified_at)
            for m in st.available_models
        ],
        error_message=st.error_message,
        setup_hint=st.setup_hint,
    )


@router.get("/models", response_model=list[InstalledModelResponse], summary="List locally installed Ollama models")
async def list_ai_models(
    client: OllamaClient = Depends(get_ollama_client),
) -> list[InstalledModelResponse]:
    try:
        models = await client.list_models()
    except OllamaError:
        return []
    return [
        InstalledModelResponse(name=m.name, size_gb=m.size_gb, modified_at=m.modified_at)
        for m in models
    ]


@router.post("/analyze-company", response_model=AiInsightResponse, summary="Generate fact-grounded AI company analysis (with fallback)")
async def analyze_company(
    payload: AiCompanyRequest,
    db: Session = Depends(get_db),
    client: OllamaClient = Depends(get_ollama_client),
) -> AiInsightResponse:
    company = db.get(Company, payload.company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    svc = AiService(db, ollama_client=client)
    res = await svc.analyze_company(company, model=payload.model, use_ollama=payload.use_ollama)
    return AiInsightResponse.model_validate(res)


@router.post("/explain-opportunity", response_model=AiInsightResponse, summary="Explain Opportunity Radar score in simple language")
async def explain_opportunity(
    payload: AiCompanyRequest,
    db: Session = Depends(get_db),
    client: OllamaClient = Depends(get_ollama_client),
) -> AiInsightResponse:
    company = db.get(Company, payload.company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    svc = AiService(db, ollama_client=client)
    res = await svc.explain_opportunity(company, model=payload.model, use_ollama=payload.use_ollama)
    return AiInsightResponse.model_validate(res)


@router.post("/generate-outreach", response_model=AiOutreachResponse, summary="Generate personalized outreach draft via Ollama or template fallback")
async def generate_outreach(
    payload: AiOutreachRequest,
    db: Session = Depends(get_db),
    client: OllamaClient = Depends(get_ollama_client),
) -> AiOutreachResponse:
    company = db.get(Company, payload.company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    svc = AiService(db, ollama_client=client)
    res = await svc.generate_outreach(
        company,
        template_key=payload.template_key,
        tone=payload.tone,
        custom_note=payload.custom_note,
        model=payload.model,
        use_ollama=payload.use_ollama,
        save_to_lead_id=payload.save_to_lead_id,
    )
    return AiOutreachResponse.model_validate(res)


@router.post("/assistant", response_model=AiAssistantResponse, summary="Ask the database-grounded KASAZMI AI research assistant")
async def ask_ai_assistant(
    payload: AiAssistantRequest,
    db: Session = Depends(get_db),
    client: OllamaClient = Depends(get_ollama_client),
) -> AiAssistantResponse:
    company = db.get(Company, payload.company_id) if payload.company_id else None
    if payload.company_id and company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected company not found.")
    svc = AiService(db, ollama_client=client)
    res = await svc.ask_assistant(
        payload.question,
        company=company,
        data_type=payload.data_type,
        model=payload.model,
        use_ollama=payload.use_ollama,
    )
    return AiAssistantResponse.model_validate(res)


@router.get("/history", response_model=list[AiHistoryItem], summary="List generated local AI and fallback history")
def list_ai_history(
    company_id: str | None = Query(default=None),
    interaction_type: AiInteractionType | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[AiHistoryItem]:
    stmt = select(AiInteraction)
    if company_id:
        stmt = stmt.where(AiInteraction.company_id == company_id)
    if interaction_type:
        stmt = stmt.where(AiInteraction.interaction_type == interaction_type)
    rows = list(db.scalars(stmt.order_by(AiInteraction.created_at.desc()).limit(limit)).all())
    return [AiHistoryItem.model_validate(r, from_attributes=True) for r in rows]


@router.delete("/history/{interaction_id}", summary="Delete an AI history record")
def delete_ai_history_item(
    interaction_id: str,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    row = db.get(AiInteraction, interaction_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI history record not found.")
    db.delete(row)
    db.commit()
    return {"message": f"AI history item {interaction_id} deleted."}
