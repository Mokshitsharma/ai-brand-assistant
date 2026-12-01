"""Application errors. Each maps to one HTTP status and a stable error code."""


class AppError(Exception):
    """Base error rendered as `{"error": {"code", "message"}}`."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.headers = headers


class BrandNotFound(AppError):
    status_code = 404
    code = "brand_not_found"

    def __init__(self, brand_id: str) -> None:
        super().__init__(f"Brand {brand_id} not found")


class LLMError(AppError):
    """Base for LLM failures."""

    status_code = 502
    code = "llm_unavailable"


class LLMUnavailable(LLMError):
    """Timeout, connection error or upstream 5xx/4xx."""


class LLMRateLimited(LLMError):
    status_code = 503
    code = "llm_rate_limited"


class LLMNotConfigured(LLMError):
    status_code = 503
    code = "llm_not_configured"


class LLMInvalidOutput(LLMError):
    """The model did not return valid JSON. Handled inside the chat service (retry, then fallback)."""

    def __init__(self, message: str, raw: str = "") -> None:
        super().__init__(message)
        self.raw = raw
