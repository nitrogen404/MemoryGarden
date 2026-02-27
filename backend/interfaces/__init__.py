"""
interfaces/__init__.py
All abstract base classes — dependencies point inward to domain, never outward.
SOLID: Dependency Inversion Principle throughout.
"""
from abc import ABC, abstractmethod
from typing import Callable, Optional
from uuid import UUID

from domain.models import (
    Memory, Garden, VisionResult, MemoryEntities, GardenAction, GardenMode
)
from domain.events import DomainEvent


# ── 1. VisionModelClient ──────────────────────────────────────────────────────
class VisionModelClient(ABC):
    """Isolates Reka (or any vision model) from domain logic. OCP-safe."""

    @abstractmethod
    async def analyze(self, image: bytes, prompt: str) -> VisionResult: ...

    @abstractmethod
    async def compare(self, img_a: bytes, img_b: bytes) -> float:
        """Visual similarity score 0.0–1.0. Used in Dating Mode matching."""
        ...


# ── 2. MemoryRepository ──────────────────────────────────────────────────────
class MemoryRepository(ABC):
    """Neo4j (or any graph DB) behind a clean interface."""

    @abstractmethod
    async def save(self, memory: Memory) -> Memory: ...

    @abstractmethod
    async def find_by_id(self, memory_id: UUID) -> Optional[Memory]: ...

    @abstractmethod
    async def find_by_owner(self, owner_id: UUID, limit: int = 50) -> list[Memory]: ...

    @abstractmethod
    async def find_similar(self, memory: Memory, limit: int = 5) -> list[Memory]: ...

    @abstractmethod
    async def merge_gardens(self, owner_a: UUID, owner_b: UUID) -> list[dict]:
        """Find shared nodes between two users' memory graphs."""
        ...

    @abstractmethod
    async def update_status(self, memory_id: UUID, status: str) -> None: ...

    @abstractmethod
    async def get_garden_graph(self, owner_id: UUID) -> dict:
        """Returns {nodes, edges} for frontend vis.js graph."""
        ...


# ── 3. GardenModeStrategy ────────────────────────────────────────────────────
class GardenModeStrategy(ABC):
    """Strategy Pattern: Dementia vs Dating vs Personal — no if-else sprawl."""

    @abstractmethod
    async def on_memory_created(self, memory: Memory, repo: MemoryRepository) -> GardenAction: ...

    @abstractmethod
    def score_compatibility(self, memory_a: Memory, memory_b: Memory) -> float: ...

    @abstractmethod
    def generate_recall_prompt(self, memory: Memory) -> str:
        """Human-readable prompt for caregiver UI or dating icebreaker."""
        ...

    @property
    @abstractmethod
    def mode(self) -> GardenMode: ...


# ── 4. IngestionPipeline ─────────────────────────────────────────────────────
class IngestionPipeline(ABC):
    """SRP: one pipeline per modality, orchestrates but doesn't analyze."""

    @abstractmethod
    async def ingest(self, raw_data: bytes | str, owner_id: UUID, metadata: dict) -> Memory: ...

    @abstractmethod
    async def validate(self, raw_data: bytes | str) -> tuple[bool, str]: ...


# ── 5. MemorySearchClient ────────────────────────────────────────────────────
class MemorySearchClient(ABC):
    """Senso.ai (or any semantic store) for natural language memory queries."""

    @abstractmethod
    async def search(self, query: str, owner_id: UUID, limit: int = 5) -> list[dict]: ...

    @abstractmethod
    async def ingest_memory(self, memory: Memory) -> None: ...

    @abstractmethod
    async def generate_recap(self, owner_id: UUID, topic: str) -> str:
        """'Previously in your garden...' — Senso generate API."""
        ...


# ── 6. AudioProcessor ────────────────────────────────────────────────────────
class AudioProcessor(ABC):
    """Modulate SDK adapter for voice memories."""

    @abstractmethod
    async def transcribe(self, audio: bytes) -> str: ...

    @abstractmethod
    async def extract_emotion(self, audio: bytes) -> dict: ...


# ── 7. EventBus ──────────────────────────────────────────────────────────────
class EventBus(ABC):
    """Observer Pattern: loose coupling between ingestion and downstream logic."""

    @abstractmethod
    def subscribe(self, event_type: type, handler: Callable[[DomainEvent], None]) -> None: ...

    @abstractmethod
    def emit(self, event: DomainEvent) -> None: ...


# ── 8. DomainMapper ──────────────────────────────────────────────────────────
class DomainMapper(ABC):
    """Converts raw VisionResult → typed domain entities."""

    @abstractmethod
    def map(self, result: VisionResult) -> MemoryEntities: ...
