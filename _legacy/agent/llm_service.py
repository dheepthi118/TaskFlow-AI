"""Local Ollama client and structured-response validation."""

import json
import ipaddress
import math
import os
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

DEFAULT_MODEL = "llama3.1:8b"
DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_TIMEOUT_SECONDS = 30.0

ModelT = TypeVar("ModelT", bound=BaseModel)


class OllamaError(RuntimeError):
    """Base error for local Ollama request failures."""


class OllamaConnectionError(OllamaError):
    """Raised when the local Ollama service cannot be reached."""


class InvalidOllamaResponse(OllamaError):
    """Raised when Ollama returns an unusable or invalid response."""


def load_system_prompt() -> str:
    """Read the agent prompt adjacent to this module."""
    prompt_path = Path(__file__).parent / "prompts" / "system_prompt.txt"
    try:
        return prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OllamaError("The TaskFlow AI system prompt could not be loaded.") from exc


def generate_response(
    prompt: str,
    *,
    system_prompt: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    timeout: float | None = None,
) -> str:
    """Request a non-streaming JSON response from a local Ollama chat endpoint."""
    load_dotenv(Path(__file__).parents[2] / ".env", override=False)
    selected_model = (model or os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL).strip()
    selected_base_url = (
        base_url or os.getenv("OLLAMA_BASE_URL") or DEFAULT_BASE_URL
    ).strip().rstrip("/")
    timeout_value = timeout
    if timeout_value is None:
        timeout_setting = os.getenv("OLLAMA_TIMEOUT_SECONDS")
        try:
            timeout_value = (
                float(timeout_setting)
                if timeout_setting is not None
                else DEFAULT_TIMEOUT_SECONDS
            )
        except ValueError as exc:
            raise ValueError("OLLAMA_TIMEOUT_SECONDS must be a positive number.") from exc

    if not selected_model:
        raise ValueError("OLLAMA_MODEL must not be empty.")
    if not selected_base_url:
        raise ValueError("OLLAMA_BASE_URL must not be empty.")
    parsed_base_url = urlparse(selected_base_url)
    if parsed_base_url.scheme not in {"http", "https"} or not parsed_base_url.hostname:
        raise ValueError("OLLAMA_BASE_URL must be an HTTP(S) URL.")
    hostname = parsed_base_url.hostname.lower()
    is_loopback = hostname == "localhost"
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise ValueError("OLLAMA_BASE_URL must point to a local loopback address.")
    if not math.isfinite(timeout_value) or timeout_value <= 0:
        raise ValueError("The Ollama request timeout must be greater than zero.")
    if not prompt.strip():
        raise ValueError("The prompt must not be empty.")

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    try:
        response = httpx.post(
            f"{selected_base_url}/api/chat",
            json={
                "model": selected_model,
                "messages": messages,
                "stream": False,
                "format": "json",
            },
            timeout=timeout_value,
        )
    except httpx.TimeoutException as exc:
        raise OllamaConnectionError("The local Ollama request timed out.") from exc
    except httpx.RequestError as exc:
        raise OllamaConnectionError(
            "The local Ollama service could not be reached."
        ) from exc

    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise OllamaError(
            f"The local Ollama service returned HTTP {exc.response.status_code}."
        ) from exc

    try:
        response_data = response.json()
    except ValueError as exc:
        raise InvalidOllamaResponse(
            "The local Ollama service returned invalid JSON."
        ) from exc

    if not isinstance(response_data, dict):
        raise InvalidOllamaResponse(
            "The local Ollama response must be a JSON object."
        )
    message = response_data.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise InvalidOllamaResponse(
            "The local Ollama response did not contain message content."
        )
    return content


def parse_structured_response(
    response_text: str, response_model: type[ModelT]
) -> ModelT:
    """Parse JSON from Ollama and validate it against a Pydantic model."""
    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise InvalidOllamaResponse(
            "The model response was not valid JSON."
        ) from exc

    if not isinstance(payload, dict):
        raise InvalidOllamaResponse("The model response must be a JSON object.")

    try:
        return response_model.model_validate(payload)
    except ValidationError as exc:
        raise InvalidOllamaResponse(
            "The model response did not match the required response structure."
        ) from exc
