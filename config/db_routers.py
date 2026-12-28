"""Backwards-compatible import path. The router now ships with `core/`."""

from core.db_routers import DomainDatabaseRouter

__all__ = ["DomainDatabaseRouter"]
