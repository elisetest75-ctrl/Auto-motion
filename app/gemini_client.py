from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import requests
from pydantic import BaseModel

from app.config import (
    DEFAULT_GEMINI_API_BASE,
    DEFAULT_GEMINI_MAX_RETRIES,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_GEMINI_TIMEOUT_SECONDS,
)
from app.exceptions import GeminiAPIError, ValidationError


T = TypeVar("T", bound=BaseModel)


@dataclass
class InlineFile:
    path: Path
    mime_type: str


@dataclass
class GeminiResult:
    parsed: BaseModel
    request_payload: dict[str, Any]
    response_payload: dict[str, Any]
    response_text: str
    model: str


class GeminiClient:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        api_base: str | None = None,
        timeout_seconds: int | None = None,
        max_retries: int | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.model = model or DEFAULT_GEMINI_MODEL
        self.api_base = api_base or DEFAULT_GEMINI_API_BASE
        self.timeout_seconds = timeout_seconds or DEFAULT_GEMINI_TIMEOUT_SECONDS
        self.max_retries = max_retries or DEFAULT_GEMINI_MAX_RETRIES

    def generate_structured(
        self,
        *,
        step_name: str,
        instruction: str,
        response_model: type[T],
        text_parts: list[str],
        inline_files: list[InlineFile] | None = None,
        model: str | None = None,
    ) -> GeminiResult:
        if not self.api_key:
            raise GeminiAPIError("GEMINI_API_KEY is not set.")

        chosen_model = model or self.model
        parts: list[dict[str, Any]] = [{"text": text} for text in text_parts]
        for inline_file in inline_files or []:
            data = base64.b64encode(inline_file.path.read_bytes()).decode("ascii")
            parts.append({"inlineData": {"mimeType": inline_file.mime_type, "data": data}})

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": instruction}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }

        url = f"{self.api_base}/models/{chosen_model}:generateContent?key={self.api_key}"
        response = None
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = requests.post(url, json=payload, timeout=self.timeout_seconds)
                if response.status_code == 503 and attempt < self.max_retries:
                    time.sleep(min(10 * attempt, 30))
                    continue
                if response.status_code >= 400:
                    raise GeminiAPIError(
                        f"Gemini API error during {step_name}: {response.status_code} {response.text}"
                    )
                break
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    raise GeminiAPIError(
                        f"Gemini request failed during {step_name} after {self.max_retries} attempts: {exc}"
                    ) from exc
                time.sleep(min(10 * attempt, 30))

        if response is None:
            raise GeminiAPIError(f"Gemini request failed during {step_name}: {last_error}")

        response_payload = response.json()
        response_text = self._extract_response_text(response_payload)
        try:
            parsed = response_model.model_validate_json(response_text)
        except Exception as exc:
            raise ValidationError(f"Gemini returned invalid JSON for {step_name}: {exc}") from exc

        return GeminiResult(
            parsed=parsed,
            request_payload=payload,
            response_payload=response_payload,
            response_text=response_text,
            model=chosen_model,
        )

    def _extract_response_text(self, payload: dict[str, Any]) -> str:
        candidates = payload.get("candidates") or []
        if not candidates:
            raise GeminiAPIError("Gemini response contains no candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        texts = [part.get("text", "") for part in parts if part.get("text")]
        if not texts:
            raise GeminiAPIError("Gemini response contains no text parts.")
        return self._strip_fences("".join(texts).strip())

    def _strip_fences(self, text: str) -> str:
        stripped = text.strip()
        if stripped.startswith("```"):
            lines = stripped.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            return "\n".join(lines).strip()
        return stripped
