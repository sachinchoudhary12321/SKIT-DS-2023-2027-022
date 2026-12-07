"""Disease information endpoints, backed by the PostgreSQL disease catalogue.

The catalogue is imported from ``data/wheat_diseases.json`` with
``python -m scripts.seed_diseases``. Unknown names answer 404 DISEASE_NOT_FOUND.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, status

from app.api.deps import DiseaseServiceDep
from app.schemas.common import ErrorResponse
from app.schemas.disease import DiseaseListResponse, DiseaseResponse

router = APIRouter(prefix="/diseases", tags=["diseases"])

DiseaseName = Annotated[
    str,
    Path(
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9 _-]+$",
        description="Disease slug, name or display name, e.g. 'yellow-rust'.",
    ),
]


@router.get(
    "",
    response_model=DiseaseListResponse,
    summary="List the disease catalogue",
    description="Returns every catalogue entry ordered by name (empty if not seeded).",
)
async def list_diseases(service: DiseaseServiceDep) -> DiseaseListResponse:
    """Return all catalogue entries."""
    records = await service.list_diseases()
    items = [DiseaseResponse.from_record(record) for record in records]
    return DiseaseListResponse(items=items, count=len(items))


@router.get(
    "/{disease_name}",
    response_model=DiseaseResponse,
    summary="Get disease information",
    description=(
        "Returns catalogue information for a disease. Matching is "
        "case-insensitive and accepts the slug, the display name, or the "
        "display name written as a slug."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Disease not found in the catalogue",
        },
        getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422): {
            "model": ErrorResponse,
            "description": "Malformed disease name",
        },
    },
)
async def get_disease(
    disease_name: DiseaseName,
    service: DiseaseServiceDep,
) -> DiseaseResponse:
    """Return information about one disease."""
    record = await service.get_disease(disease_name)
    return DiseaseResponse.from_record(record)
