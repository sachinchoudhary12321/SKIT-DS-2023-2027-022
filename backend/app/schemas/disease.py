"""Schemas for the disease information API."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.disease import DiseaseRecord


class DiseaseResponse(BaseModel):
    """One entry of the team-curated disease catalogue."""

    name: str = Field(..., examples=["yellow-rust"])
    display_name: str = Field(..., examples=["Yellow Rust"])
    crop: str = Field(..., examples=["Wheat"])
    description: str
    symptoms: list[str]
    causes: str
    treatment: list[str] = Field(
        default_factory=list,
        description="Curated management steps from the catalogue (may be empty).",
    )
    severity: str = Field(..., description="low | medium | high")

    @classmethod
    def from_record(cls, record: DiseaseRecord) -> "DiseaseResponse":
        return cls(
            name=record.name,
            display_name=record.display_name,
            crop=record.crop,
            description=record.description,
            symptoms=list(record.symptoms),
            causes=record.causes,
            treatment=list(record.treatment),
            severity=record.severity,
        )


class DiseaseListResponse(BaseModel):
    """All catalogue entries, ordered by name."""

    items: list[DiseaseResponse]
    count: int
