"""Errors. A refused call carries the same fields as the JS package's tool error, in snake_case."""

from __future__ import annotations

from typing import Any, Dict, Optional


class YapFactoryError(Exception):
    """The Yap Factory API refused a call, or the call never reached it.

    - ``code``: a stable machine code, e.g. ``rate_limited``, ``not_found``, ``invalid_request``. ``network_error``
      and ``timeout`` mean the call never got an answer; ``not_approved`` means your approval callback said no.
    - ``message``: written for people and safe to show them.
    - ``status``: the HTTP status, or 0 when there was no response.
    - ``request_id``: send it to support@yapfactory.com and we can find the call.
    - ``retry_after_seconds``: set on 429s; wait this long before trying again.
    """

    def __init__(
        self,
        code: str,
        message: str,
        status: int = 0,
        request_id: Optional[str] = None,
        retry_after_seconds: Optional[float] = None,
        meta: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.request_id = request_id
        self.retry_after_seconds = retry_after_seconds
        self.meta = meta

    def to_dict(self) -> Dict[str, Any]:
        """``{"error": {"code", "message", "status", "request_id"?, "retry_after_seconds"?, "meta"?}}``: what the
        tools return to the model instead of raising."""
        error: Dict[str, Any] = {"code": self.code, "message": self.message, "status": self.status}
        if self.request_id is not None:
            error["request_id"] = self.request_id
        if self.retry_after_seconds is not None:
            error["retry_after_seconds"] = self.retry_after_seconds
        if self.meta is not None:
            error["meta"] = self.meta
        return {"error": error}

    def __repr__(self) -> str:
        return f"YapFactoryError(code={self.code!r}, status={self.status}, message={self.message!r})"


class MissingApiKeyError(RuntimeError):
    """No API key: pass ``api_key`` or set ``YAPFACTORY_API_KEY``."""

    def __init__(self) -> None:
        super().__init__(
            "Yap Factory API key missing: set YAPFACTORY_API_KEY or pass api_key. "
            "Make one at https://yapfactory.com/settings (AI agents)."
        )
