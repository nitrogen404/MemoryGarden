"""
domain/events.py — Domain events (Observer pattern).
Emitted after key state changes; consumed by downstream services.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from uuid import UUID
from datetime import datetime
from .models import Memory, GardenMode


@dataclass
class DomainEvent:
    event_id:   UUID     = field(default_factory=lambda: __import__('uuid').uuid4())
    occurred_at: datetime = field(default_factory=datetime.utcnow)

@dataclass
class MemoryCreatedEvent(DomainEvent):
    memory:  Memory     = None
    mode:    GardenMode = GardenMode.PERSONAL

@dataclass
class MemoryAnalyzedEvent(DomainEvent):
    memory_id:  UUID   = None
    confidence: float  = 0.0

@dataclass
class UnrecognizedPersonEvent(DomainEvent):
    memory_id:   UUID = None
    person_count: int = 0

@dataclass
class MatchFoundEvent(DomainEvent):
    user_a_id:    UUID  = None
    user_b_id:    UUID  = None
    match_score:  float = 0.0
    shared_count: int   = 0

@dataclass
class MemoryNeedsReviewEvent(DomainEvent):
    memory_id:  UUID  = None
    owner_id:   UUID  = None
    confidence: float = 0.0
