"""Schemas for the agronomy chatbot API (POST /api/v1/chat)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MAX_MESSAGE_LENGTH = 2000
MAX_HISTORY_TURNS = 10


class ChatTurn(BaseModel):
    """One earlier message of the conversation, sent back by the client.

    Only ``user`` and ``assistant`` roles are accepted: the system prompt is
    always built by the server and cannot be supplied or overridden.
    """

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)


class ChatRequest(BaseModel):
    """Request body for POST /api/v1/chat."""

    message: str = Field(
        ...,
        min_length=1,
        max_length=MAX_MESSAGE_LENGTH,
        examples=["How do I control yellow rust?"],
    )
    disease: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description=(
            "Optional catalogue slug or display name to focus the answer on, "
            "e.g. the `disease` of the latest completed prediction."
        ),
        examples=["yellow-rust"],
    )
    history: list[ChatTurn] = Field(
        default_factory=list,
        max_length=MAX_HISTORY_TURNS,
        description=f"Earlier turns, oldest first (at most {MAX_HISTORY_TURNS}).",
    )


class ChatResponse(BaseModel):
    """The assistant's reply."""

    reply: str
    disease: str | None = Field(
        default=None,
        description="Canonical catalogue slug of the focus disease, if one was given.",
    )
    catalogue_sources: list[str] = Field(
        ...,
        description="Catalogue slugs whose curated data was given to the model as grounding.",
    )
    model: str = Field(..., description="Ollama model that produced the reply.")
    source: Literal["ollama"] = "ollama"
    generated_at: datetime
