"""Per-request context storage using `contextvars` (async- and thread-safe).

Allows audit logging and model services to retrieve the current actor, client IP,
and user agent without passing `request` down every service layer call.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class RequestContext:
    user: Any = None
    ip_address: str | None = None
    user_agent: str = ""


_request_context: ContextVar[RequestContext | None] = ContextVar(
    "portable_admin_request_context",
    default=None,
)


def get_current_context() -> RequestContext:
    """Return the active request context, or an empty context outside HTTP requests."""
    return _request_context.get() or RequestContext()


def extract_client_ip(request) -> str | None:
    """Extract client IP address safely considering reverse proxies."""
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    remote_addr = request.META.get("REMOTE_ADDR")
    return remote_addr.strip() if remote_addr else None


class RequestContextMiddleware:
    """Bind request metadata (actor, IP, user-agent) for the duration of a request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        ctx = RequestContext(
            user=user if getattr(user, "is_authenticated", False) else None,
            ip_address=extract_client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000],
        )
        token = _request_context.set(ctx)
        try:
            return self.get_response(request)
        finally:
            _request_context.reset(token)
