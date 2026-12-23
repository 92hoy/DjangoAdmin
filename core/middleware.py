"""Per-request context storage using `contextvars` (async- and thread-safe).

Allows audit logging and model services to retrieve the current actor, client IP,
and user agent without passing `request` down every service layer call.
"""

from __future__ import annotations

import ipaddress
import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse

logger = logging.getLogger(__name__)

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@dataclass(slots=True)
class RequestContext:
    user: Any = None
    ip_address: str | None = None
    user_agent: str = ""
    request_id: str = ""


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


def resolve_request_id(request) -> str:
    """Accept a valid upstream X-Request-ID or generate a compact correlation ID."""
    incoming = (request.META.get("HTTP_X_REQUEST_ID") or "").strip()
    if incoming and _REQUEST_ID_PATTERN.match(incoming):
        return incoming
    return uuid4().hex[:16]


def _is_ip_allowed(client_ip: str | None, allowlist: list[str]) -> bool:
    if not client_ip:
        return False
    try:
        ip_obj = ipaddress.ip_address(client_ip)
    except ValueError:
        return False

    for entry in allowlist:
        candidate = entry.strip()
        if not candidate:
            continue
        try:
            if "/" in candidate:
                if ip_obj in ipaddress.ip_network(candidate, strict=False):
                    return True
            elif ip_obj == ipaddress.ip_address(candidate):
                return True
        except ValueError:
            logger.warning("Ignoring invalid ADMIN_ALLOWED_IPS entry: %s", candidate)
    return False


class RequestContextMiddleware:
    """Bind request metadata (actor, IP, user-agent, request_id) for the duration of a request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        request_id = resolve_request_id(request)
        request.request_id = request_id
        ctx = RequestContext(
            user=user if getattr(user, "is_authenticated", False) else None,
            ip_address=extract_client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000],
            request_id=request_id,
        )
        token = _request_context.set(ctx)
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            return response
        finally:
            _request_context.reset(token)


class AdminIPAllowlistMiddleware:
    """Optionally restrict Admin UI and API access to specific IPs or CIDR ranges.

    Disabled when `settings.ADMIN_ALLOWED_IPS` is empty. `/api/v1/health/` is always
    exempt so load balancer and container orchestrator probes keep working.
    """

    HEALTH_CHECK_PATH = "/api/v1/health/"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        allowlist = list(getattr(settings, "ADMIN_ALLOWED_IPS", []) or [])
        if not allowlist:
            return self.get_response(request)

        path = request.path
        if path == self.HEALTH_CHECK_PATH:
            return self.get_response(request)

        admin_prefix = f"/{settings.ADMIN_URL_PREFIX.lstrip('/')}"
        protected = path.startswith(admin_prefix) or path.startswith("/api/v1/")
        if not protected:
            return self.get_response(request)

        client_ip = extract_client_ip(request)
        if _is_ip_allowed(client_ip, allowlist):
            return self.get_response(request)

        logger.warning("Blocked unauthorized IP %s accessing %s", client_ip, path)
        try:
            from core.models import AdminAuditLog

            AdminAuditLog.objects.create(
                actor=None,
                actor_username="",
                action=AdminAuditLog.Action.SECURITY_BLOCK,
                app_label="core",
                model_name="ip_allowlist",
                object_id="",
                object_repr=f"Blocked IP {client_ip or 'unknown'} on {path}"[:255],
                changes={"path": path, "method": request.method, "reason": "ip_not_in_allowlist"},
                ip_address=client_ip if client_ip else None,
                user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000],
            )
        except Exception:
            logger.exception("Failed to write SECURITY_BLOCK audit log")

        if path.startswith("/api/"):
            return JsonResponse(
                {"detail": "Access denied: client IP is not allowed."},
                status=403,
            )
        return HttpResponseForbidden("Access denied: client IP is not allowed.")
