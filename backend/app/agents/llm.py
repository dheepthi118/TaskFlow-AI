"""LLM provider abstraction.

Modes:
- "mock"   (default): rule-based generation. No external API, no key needed.
- "ollama" : locally running Ollama (free, no key needed).
             Set LLM_PROVIDER=ollama and LLM_MODEL=llama3.2:3b (or any
             model that is already pulled in Ollama).
             Ollama must be running: `ollama serve`
- "openai" : OpenAI API, key from LLM_API_KEY.
- "gemini" : Google Gemini API, key from LLM_API_KEY.

All providers go through structured JSON requests; responses are parsed with
strict fallbacks so a malformed LLM reply can never crash the agent.
"""
import json
import logging
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger("taskflow.llm")

SYSTEM_PROMPT = (
    "You are TaskFlow AI, an autonomous personal productivity agent. "
    "You help users manage tasks, plan their day, draft emails and summarise notes. "
    "You call tools to read and change the user's data. You NEVER send emails or modify "
    "the calendar without explicit user approval; instead you propose the action via the "
    "request_approval tool. Reply concisely. Today's date is {today}."
)


class LLMError(Exception):
    pass


class MockLLM:
    """Deterministic fallback used when no API key is configured."""

    provider = "mock"

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        return {"content": "", "tool_calls": []}


class OllamaLLM:
    """Locally running Ollama (https://ollama.com) — free, no API key required.

    The Ollama OpenAI-compatible endpoint is used so we share the same
    request/response parsing as OpenAICompatLLM.  Tool calls are supported
    for models that expose the 'tools' capability (llama3.2, qwen2.5, etc.).
    """

    def __init__(self, model: str = "llama3.2:3b",
                 base_url: str = "http://localhost:11434"):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.provider = "ollama"

    def _check_available(self) -> None:
        """Raise LLMError with a clear install message if Ollama is not reachable."""
        try:
            resp = httpx.get(f"{self.base_url}/api/tags", timeout=3)
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            # Accept both "llama3.2:3b" and "llama3.2" (without tag)
            base = self.model.split(":")[0]
            if not any(m == self.model or m.split(":")[0] == base for m in models):
                raise LLMError(
                    f"Ollama model '{self.model}' is not pulled. "
                    f"Run: ollama pull {self.model}\n"
                    f"Available models: {', '.join(models) or '(none)'}"
                )
        except httpx.ConnectError:
            raise LLMError(
                "Ollama is not running. Start it with: ollama serve\n"
                "If Ollama is not installed, download it from https://ollama.com"
            )
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"Cannot reach Ollama at {self.base_url}: {exc}")

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             retries: int = 2) -> dict:
        self._check_available()

        # Use the OpenAI-compatible endpoint Ollama exposes
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.3},
        }
        if tools:
            payload["tools"] = [{"type": "function", "function": t} for t in tools]

        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                resp = httpx.post(
                    f"{self.base_url}/v1/chat/completions",
                    json=payload,
                    timeout=120,
                )
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]["message"]
                tool_calls = []
                for tc in choice.get("tool_calls") or []:
                    fn = tc.get("function", {})
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    tool_calls.append({"name": fn["name"], "args": args})
                return {"content": choice.get("content") or "", "tool_calls": tool_calls}
            except (httpx.HTTPError, KeyError, IndexError) as exc:
                last_error = exc
                logger.warning("Ollama call failed (attempt %s): %s", attempt + 1, exc)
        raise LLMError(f"Ollama failed after {retries + 1} attempts: {last_error}")


class OpenAICompatLLM:
    """Chat completions client for OpenAI (or OpenAI-compatible endpoints)."""

    def __init__(self, api_key: str, model: str, base_url: str = "https://api.openai.com/v1"):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.provider = "openai"

    def chat(self, messages: list[dict], tools: list[dict] | None = None, retries: int = 2) -> dict:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
        }
        if tools:
            payload["tools"] = [
                {"type": "function", "function": t} for t in tools
            ]
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                resp = httpx.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=payload,
                    timeout=60,
                )
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]["message"]
                tool_calls = []
                for tc in choice.get("tool_calls") or []:
                    fn = tc["function"]
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    tool_calls.append({"name": fn["name"], "args": args})
                return {"content": choice.get("content") or "", "tool_calls": tool_calls}
            except (httpx.HTTPError, KeyError, IndexError) as exc:
                last_error = exc
                logger.warning("LLM call failed (attempt %s): %s", attempt + 1, exc)
        raise LLMError(f"LLM provider failed after retries: {last_error}")


class GeminiLLM:
    """Google Gemini function-calling client."""

    def __init__(self, api_key: str, model: str = "gemini-1.5-flash"):
        self.api_key = api_key
        self.model = model
        self.provider = "gemini"

    def chat(self, messages: list[dict], tools: list[dict] | None = None, retries: int = 2) -> dict:
        base = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        contents = []
        for m in messages:
            role = "model" if m["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
        body: dict[str, Any] = {"contents": contents}
        if tools:
            body["tools"] = [{
                "function_declarations": [
                    {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t.get("parameters", {"type": "object", "properties": {}}),
                    }
                    for t in tools
                ]
            }]
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                resp = httpx.post(base, params={"key": self.api_key}, json=body, timeout=60)
                resp.raise_for_status()
                data = resp.json()
                cand = data["candidates"][0]["content"]["parts"]
                tool_calls, text = [], ""
                for part in cand:
                    if "text" in part:
                        text += part["text"]
                    if "functionCall" in part:
                        tool_calls.append({
                            "name": part["functionCall"]["name"],
                            "args": part["functionCall"].get("args", {}),
                        })
                return {"content": text, "tool_calls": tool_calls}
            except (httpx.HTTPError, KeyError, IndexError) as exc:
                last_error = exc
                logger.warning("Gemini call failed (attempt %s): %s", attempt + 1, exc)
        raise LLMError(f"Gemini failed after retries: {last_error}")


def get_llm():
    provider = settings.LLM_PROVIDER.lower()
    if provider == "ollama":
        model = settings.LLM_MODEL or "llama3.2:3b"
        return OllamaLLM(model=model, base_url=settings.OLLAMA_BASE_URL)
    if provider == "openai" and settings.LLM_API_KEY:
        return OpenAICompatLLM(settings.LLM_API_KEY, settings.LLM_MODEL)
    if provider == "gemini" and settings.LLM_API_KEY:
        return GeminiLLM(settings.LLM_API_KEY, settings.LLM_MODEL or "gemini-1.5-flash")
    if provider not in ("mock", "ollama"):
        logger.warning("LLM provider '%s' configured without API key; using mock mode.", provider)
    return MockLLM()
