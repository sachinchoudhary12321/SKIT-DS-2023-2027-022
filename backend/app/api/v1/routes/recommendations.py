"""Treatment recommendation endpoint.

Serves the curated management steps stored in the disease catalogue. Nothing
is generated: unknown diseases (or a crop the disease is not catalogued for)
answer 404 DISEASE_NOT_FOUND.
"""
from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import RecommendationServiceDep
from app.schemas.common import ErrorResponse
from app.schemas.recommendation import RecommendationRequest, RecommendationResponse
from app.utils.time import utcnow

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.post(
    "",
    response_model=RecommendationResponse,
    summary="Get treatment recommendations for a detected disease",
    description=(
        "Returns the curated management steps for a catalogued disease. "
        "`disease` accepts the catalogue slug or display name (case-insensitive)."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Disease not catalogued for this crop",
        },
        getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422): {
            "model": ErrorResponse,
            "description": "Malformed request body",
        },
    },
)
async def create_recommendation(
    payload: RecommendationRequest,
    service: RecommendationServiceDep,
) -> RecommendationResponse:
    """Return recommended actions for a disease."""
    result = await service.recommend(
        crop=payload.crop,
        disease=payload.disease,
        confidence=payload.confidence,
        context=payload.context,
    )
    return RecommendationResponse(
        crop=payload.crop,
        disease=result.disease.name,
        display_name=result.disease.display_name,
        severity=result.disease.severity,
        recommendations=result.items,
        source=result.source,
        generated_at=utcnow(),
    )
