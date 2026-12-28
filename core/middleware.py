"""Per-request context storage using `contextvars` (async- and thread-safe).

Allows audit logging and model services to retrieve the current actor, client IP,
and user agent without passing `request` down every service layer call.
"""

from __future__ import annotations

import ipaddress
import logging
import re
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse
from django.urls import NoReverseMatch, reverse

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


def _parse_ip(raw: str) -> str | None:
    """Normalize an address (dropping ports and IPv4-mapped prefixes), or None if invalid."""
    candidate = raw.strip()
    if candidate.startswith("["):
        candidate = candidate[1:].split("]")[0]
    elif candidate.count(":") == 1:
        candidate = candidate.split(":")[0]
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        return None
    return str(getattr(address, "ipv4_mapped", None) or address)


def extract_client_ip(request) -> str | None:
    """Return the client IP, trusting `X-Forwarded-For` only as far as configured.

    Clients can send any `X-Forwarded-For` they like and each proxy appends the address
    it saw, so only the last `TRUSTED_PROXY_COUNT` entries are trustworthy. With the
    default of 0 the header is ignored.
    """
    proxy_count = int(getattr(settings, "TRUSTED_PROXY_COUNT", 0) or 0)
    if proxy_count > 0:
        hops = [hop for hop in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if hop.strip()]
        if len(hops) >= proxy_count:
            return _parse_ip(hops[-proxy_count])
    return _parse_ip(request.META.get("REMOTE_ADDR", ""))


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

    Disabled when `settings.ADMIN_ALLOWED_IPS` is empty. Admin and Core API routes are
    always covered; `settings.ADMIN_IP_PROTECTED_PREFIXES` adds more. The health check
    is exempt so load balancer and container orchestrator probes keep working.
    """

    @staticmethod
    def _protected_prefixes() -> tuple[str, ...]:
        prefixes = [reverse("admin:index"), *getattr(settings, "ADMIN_IP_PROTECTED_PREFIXES", [])]
        # The Core API is optional in host projects
        with suppress(NoReverseMatch):
            prefixes.append(reverse("auth-token-obtain").removesuffix("auth/token/"))
        return tuple(prefixes)

    @staticmethod
    def _is_health_check(path: str) -> bool:
        try:
            return path == reverse("health-check")
        except NoReverseMatch:
            return False

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        allowlist = list(getattr(settings, "ADMIN_ALLOWED_IPS", []) or [])
        if not allowlist:
            return self.get_response(request)

        path = request.path
        if self._is_health_check(path) or not path.startswith(self._protected_prefixes()):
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

        if not path.startswith(reverse("admin:index")):
            return JsonResponse(
                {"detail": "Access denied: client IP is not allowed."},
                status=403,
            )
        return HttpResponseForbidden("Access denied: client IP is not allowed.")
