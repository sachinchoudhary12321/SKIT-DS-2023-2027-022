"""Minimal async client for Ollama's HTTP chat API.

Only the non-streaming ``POST /api/chat`` call is used:

    request:  {"model": "...", "messages": [{"role": "...", "content": "..."}],
               "stream": false, "options": {"temperature": ...}}
    response: {"model": "...", "message": {"role": "assistant", "content": "..."},
               "done": true, ...}

Every failure (connection refused, timeout, non-2xx status, malformed body)
is turned into ``ChatbotUnavailableError`` with a sanitised message; the
underlying exception is chained for server-side logs only.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

import httpx

from app.core.exceptions import ChatbotUnavailableError

logger = logging.getLogger(__name__)

CHAT_PATH = "/api/chat"


class OllamaClient:
    """Sends chat messages to one Ollama model and returns the reply text."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float = 60.0,
        temperature: float = 0.2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.strip().rstrip("/")
        self._model = model.strip()
        self._timeout = timeout_seconds
        self._temperature = temperature
        # Injected by tests (httpx.MockTransport); None means real network I/O.
        self._transport = transport

    @property
    def model(self) -> str:
        return self._model

    async def chat(self, messages: Sequence[dict[str, str]]) -> str:
        """Return the assistant's reply to ``messages``.

        Raises:
            ChatbotUnavailableError: Ollama could not produce a usable reply.
        """
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": list(messages),
            "stream": False,
            "options": {"temperature": self._temperature},
        }
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.post(CHAT_PATH, json=payload)
        except httpx.TimeoutException as exc:
            logger.warning("Ollama request timed out after %ss.", self._timeout)
            raise ChatbotUnavailableError(
                "The agronomy chatbot did not respond in time."
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("Ollama is unreachable (%s).", type(exc).__name__)
            raise ChatbotUnavailableError(
                "The agronomy chatbot service (Ollama) cannot be reached."
            ) from exc

        if response.status_code != 200:
            # Ollama answers 404 when the model has not been pulled.
            logger.warning(
                "Ollama returned HTTP %s for model '%s'.", response.status_code, self._model
            )
            raise ChatbotUnavailableError(
                "The agronomy chatbot service returned an error."
            )

        try:
            body = response.json()
            content = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("Ollama returned a malformed chat response.")
            raise ChatbotUnavailableError(
                "The agronomy chatbot service returned an unusable response."
            ) from exc

        if not isinstance(content, str) or not content.strip():
            logger.warning("Ollama returned an empty chat reply.")
            raise ChatbotUnavailableError(
                "The agronomy chatbot service returned an empty reply."
            )
        return content.strip()
