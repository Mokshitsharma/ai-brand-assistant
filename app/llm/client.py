"""Thin Groq wrapper behind a protocol, so services and tests never depend on the SDK."""

import logging
from functools import lru_cache
from typing import Protocol

import groq

from app.config import get_settings
from app.errors import LLMInvalidOutput, LLMNotConfigured, LLMRateLimited, LLMUnavailable

log = logging.getLogger(__name__)


class LLMClient(Protocol):
    """Anything that turns chat messages into a JSON string."""

    def complete_json(
        self, messages: list[dict[str, str]], *, temperature: float = 0.7, max_tokens: int = 2000
    ) -> str: ...


class GroqClient:
    """Groq chat completions in JSON mode. Stateless: safe to share across requests."""

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self.model = model
        self._client = groq.Groq(api_key=api_key, timeout=timeout, max_retries=1)

    def complete_json(
        self, messages: list[dict[str, str]], *, temperature: float = 0.7, max_tokens: int = 2000
    ) -> str:
        """Return the raw JSON text of one completion. Maps SDK errors to app errors."""
        extra: dict[str, str] = {}
        if self.model.startswith("openai/gpt-oss"):
            # Reasoning models: keep hidden reasoning short so latency and tokens stay low.
            extra["reasoning_effort"] = "low"
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore[arg-type]
                response_format={"type": "json_object"},
                temperature=temperature,
                max_tokens=max_tokens,
                **extra,  # type: ignore[arg-type]
            )
        except groq.RateLimitError as exc:
            retry = exc.response.headers.get("retry-after", "10")
            raise LLMRateLimited(
                "The assistant is busy (rate limited). Try again in a moment.",
                headers={"Retry-After": retry},
            ) from exc
        except groq.APITimeoutError as exc:
            raise LLMUnavailable("The language model timed out. Try again.") from exc
        except groq.APIConnectionError as exc:
            raise LLMUnavailable("Could not reach the language model. Try again.") from exc
        except groq.BadRequestError as exc:
            body = exc.body if isinstance(exc.body, dict) else {}
            err = body.get("error", body) if isinstance(body, dict) else {}
            if isinstance(err, dict) and err.get("code") == "json_validate_failed":
                raise LLMInvalidOutput(
                    "Model returned invalid JSON", raw=str(err.get("failed_generation") or "")
                ) from exc
            log.error("Groq rejected the request: %s", exc)
            raise LLMUnavailable("The language model rejected the request.") from exc
        except groq.APIStatusError as exc:
            log.error("Groq error %s: %s", exc.status_code, exc)
            raise LLMUnavailable("The language model returned an error. Try again.") from exc
        return resp.choices[0].message.content or ""


@lru_cache
def _groq_client(api_key: str, model: str, timeout: float) -> GroqClient:
    return GroqClient(api_key, model, timeout)


def get_llm_client() -> LLMClient:
    """FastAPI dependency. Overridden with a fake in tests."""
    s = get_settings()
    if not s.groq_api_key:
        raise LLMNotConfigured("GROQ_API_KEY is not set on the server.")
    return _groq_client(s.groq_api_key, s.groq_model, s.llm_timeout_seconds)
