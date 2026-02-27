"""
services/event_bus.py — In-process synchronous EventBus.
Observer Pattern: decouples memory ingestion from downstream reactions.
"""
from __future__ import annotations
from collections import defaultdict
from typing import Callable
from domain.events import DomainEvent
from interfaces import EventBus


class InMemoryEventBus(EventBus):

    def __init__(self):
        self._handlers: dict[type, list[Callable]] = defaultdict(list)

    def subscribe(self, event_type: type, handler: Callable[[DomainEvent], None]) -> None:
        self._handlers[event_type].append(handler)

    def emit(self, event: DomainEvent) -> None:
        for handler in self._handlers.get(type(event), []):
            try:
                handler(event)
            except Exception as e:
                print(f"[EventBus] Handler error for {type(event).__name__}: {e}")

# Singleton
_bus: InMemoryEventBus | None = None

def get_event_bus() -> InMemoryEventBus:
    global _bus
    if _bus is None:
        _bus = InMemoryEventBus()
    return _bus
