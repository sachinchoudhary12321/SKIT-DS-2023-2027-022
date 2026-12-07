"""Agronomy chatbot endpoint (FR-005).

Replies come from a local Ollama model whose system prompt is grounded on the
curated disease catalogue. If Ollama is not configured or cannot be reached
the endpoint answers 503 CHATBOT_UNAVAILABLE — never a canned reply.
"""
from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import ChatServiceDep
from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.common import ErrorResponse
from app.utils.time import utcnow

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "",
    response_model=ChatResponse,
    summary="Ask the agronomy chatbot a question",
    description=(
        "Sends the question (plus optional earlier turns and an optional focus "
        "disease) to the configured Ollama model. The server builds the system "
        "prompt from the curated disease catalogue; treatment and dosage advice "
        "is restricted to that data."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "`disease` was given but is not in the catalogue",
        },
        getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422): {
            "model": ErrorResponse,
            "description": "Malformed request body",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": (
                "CHATBOT_UNAVAILABLE: Ollama is not configured, unreachable, "
                "timed out or returned an unusable response"
            ),
        },
    },
)
async def chat(payload: ChatRequest, service: ChatServiceDep) -> ChatResponse:
    """Return the chatbot's reply."""
    result = await service.chat(
        message=payload.message,
        disease=payload.disease,
        history=payload.history,
    )
    return ChatResponse(
        reply=result.reply,
        disease=result.disease.name if result.disease else None,
        catalogue_sources=result.catalogue_sources,
        model=result.model,
        generated_at=utcnow(),
    )
