"""Schemas for the health endpoints."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Liveness payload returned by ``GET /api/v1/health``."""

    status: Literal["ok"] = "ok"
    service: str = Field(..., examples=["crop-care-backend"])


class DbHealthResponse(BaseModel):
    """Payload returned by ``GET /api/v1/health/db``.

    Reports whether the database answered ``SELECT 1``. Additive endpoint —
    the existing ``/health`` contract is unchanged.
    """

    status: Literal["ok"] = "ok"
    database: Literal["reachable"] = "reachable"


class ModelHealthResponse(BaseModel):
    """Payload returned by ``GET /api/v1/health/model``.

    Always 200: an unavailable model is a normal, reportable state (uploads are
    still accepted and stay ``pending``).
    """

    configured: bool = Field(..., description="MODEL_ARTIFACT_PATH / MODEL_MANIFEST_PATH set.")
    available: bool = Field(..., description="A model is loaded and ready for inference.")
    reason: str | None = Field(
        default=None, description="Why the model is unavailable (null when available)."
    )
