"""Pluggable demo-data seeder registry.

Domain apps can register optional mock-data seeders without `core/` ever
importing from `apps/`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

SeederFn = Callable[[Any], None]


class DemoSeedRegistry:
    def __init__(self) -> None:
        self._seeders: list[tuple[str, SeederFn]] = []

    def register(self, key: str, fn: SeederFn) -> None:
        self._seeders = [(k, f) for k, f in self._seeders if k != key]
        self._seeders.append((key, fn))

    def run_all(self, actor: Any) -> list[str]:
        executed: list[str] = []
        for key, fn in self._seeders:
            fn(actor)
            executed.append(key)
        return executed


demo_seed_registry = DemoSeedRegistry()
