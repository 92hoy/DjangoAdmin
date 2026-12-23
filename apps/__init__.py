"""Plug-and-play domain apps directory.

Each app under `apps/` is independent and communicates with `core/` only via
public base classes and registries (`BaseDomainModel`, `BasePortableAdmin`,
`dashboard_registry`). Domain apps MUST NOT import from each other.
"""
