"""Agronomy chatbot business logic (FR-005).

The chatbot is a thin, grounded wrapper around a local Ollama model:

* The system prompt is built on the server from the curated disease catalogue
  (``diseases`` table, seeded from ``data/wheat_diseases.json``). Treatment and
  product advice is restricted to that curated data; the model is told to say
  so when the catalogue has no dosage or rate instead of inventing one.
* When Ollama is not configured or cannot answer, ``ChatbotUnavailableError``
  (503) is raised. The service never substitutes a canned reply.

Limitation: the restriction to catalogue data is enforced by the prompt, not
by post-processing the model output — an LLM can still disobey it. Replies
must be presented as assistant guidance, not as verified advice.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.clients.ollama_client import OllamaClient
from app.core.exceptions import ChatbotUnavailableError
from app.domain.disease import DiseaseRecord
from app.schemas.chat import ChatTurn
from app.services.disease_service import DiseaseService

SYSTEM_PROMPT_RULES = """\
You are the Crop Care agronomy assistant. You help farmers understand wheat \
diseases and pests detected by the Crop Care image model.

Rules you must follow:
1. Treatment, product, chemical, dosage and application-rate advice may ONLY \
come from the CURATED CATALOGUE below. Never invent a product, dosage, \
concentration, rate or spray interval.
2. If the catalogue does not state a dosage or rate, say that it is not in \
the Crop Care catalogue and tell the farmer to follow the product label or \
ask a local agricultural extension officer.
3. If a disease or pest is not in the catalogue, say that Crop Care has no \
curated information for it.
4. You have not seen the farmer's photo. Diagnoses come from the Crop Care \
image model; do not claim to diagnose from the text alone.
5. Answer briefly, in plain language a farmer can follow."""

NO_CATALOGUE_NOTE = """\
CURATED CATALOGUE: (empty — the disease catalogue has not been seeded)
Because no curated data is available, do not recommend any product, chemical \
or dosage at all."""


@dataclass(frozen=True)
class ChatResult:
    """The model's reply plus what it was grounded on."""

    reply: str
    model: str
    disease: DiseaseRecord | None
    catalogue_sources: list[str]


def _format_record(record: DiseaseRecord) -> str:
    lines = [
        f"- {record.display_name} (slug: {record.name}; crop: {record.crop}; "
        f"severity: {record.severity})",
    ]
    if record.description:
        lines.append(f"  Description: {record.description}")
    if record.causes:
        lines.append(f"  Causes: {record.causes}")
    if record.symptoms:
        lines.append(f"  Symptoms: {'; '.join(record.symptoms)}")
    if record.treatment:
        lines.append("  Curated treatment steps:")
        lines.extend(f"    {index}. {step}" for index, step in enumerate(record.treatment, 1))
    else:
        lines.append("  Curated treatment steps: none recorded in the catalogue.")
    return "\n".join(lines)


def build_system_prompt(
    catalogue: Sequence[DiseaseRecord], focus: DiseaseRecord | None
) -> str:
    """Return the server-side system prompt grounded on ``catalogue``."""
    parts = [SYSTEM_PROMPT_RULES]
    if focus is not None:
        parts.append(
            "The farmer's current detection is "
            f"{focus.display_name} (slug: {focus.name}). Focus on it unless asked otherwise."
        )
    if catalogue:
        parts.append(
            "CURATED CATALOGUE:\n" + "\n".join(_format_record(record) for record in catalogue)
        )
    else:
        parts.append(NO_CATALOGUE_NOTE)
    return "\n\n".join(parts)


class ChatService:
    """Answers agronomy questions with an Ollama model grounded on the catalogue."""

    def __init__(
        self, disease_service: DiseaseService, client: OllamaClient | None
    ) -> None:
        self._disease_service = disease_service
        # None when OLLAMA_BASE_URL / OLLAMA_MODEL are not configured.
        self._client = client

    @property
    def configured(self) -> bool:
        return self._client is not None

    async def chat(
        self,
        *,
        message: str,
        disease: str | None = None,
        history: Sequence[ChatTurn] = (),
    ) -> ChatResult:
        """Return the model's reply to ``message``.

        Raises:
            ChatbotUnavailableError: Ollama is not configured or cannot answer.
            DiseaseNotFoundError: ``disease`` is given but not catalogued.
        """
        if self._client is None:
            raise ChatbotUnavailableError(
                "The agronomy chatbot is not configured "
                "(set OLLAMA_BASE_URL and OLLAMA_MODEL)."
            )

        focus = await self._disease_service.get_disease(disease) if disease else None
        catalogue = await self._disease_service.list_diseases()

        messages = [{"role": "system", "content": build_system_prompt(catalogue, focus)}]
        messages.extend({"role": turn.role, "content": turn.content} for turn in history)
        messages.append({"role": "user", "content": message})

        reply = await self._client.chat(messages)
        return ChatResult(
            reply=reply,
            model=self._client.model,
            disease=focus,
            catalogue_sources=[record.name for record in catalogue],
        )
