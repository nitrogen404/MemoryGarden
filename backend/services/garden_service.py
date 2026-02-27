"""
services/garden_service.py — Main application orchestrator.
Wires all interfaces together. API layer calls this only.
"""
from __future__ import annotations
import os
from uuid import UUID

from interfaces import MemoryRepository, GardenModeStrategy, MemorySearchClient
from domain.models import Memory, GardenMode, GardenAction
from domain.events import MemoryCreatedEvent, UnrecognizedPersonEvent

from adapters.reka_vision import create_vision_client
from adapters.neo4j_repo import create_repository
from adapters.domain_mapper import DefaultDomainMapper
from pipelines.image_pipeline import ImageIngestionPipeline
from pipelines.text_pipeline import TextIngestionPipeline
from strategies.dementia import DementiaGardenStrategy
from strategies.dating import DatingGardenStrategy
from services.event_bus import get_event_bus


class GardenService:
    """
    Single entry point for all garden operations.
    Composes all dependencies — avoids tight coupling in API layer.
    """

    def __init__(self):
        # External clients
        self._vision  = create_vision_client(os.getenv("REKA_API_KEY", ""))
        self._repo    = create_repository(
            os.getenv("NEO4J_URI", ""),
            os.getenv("NEO4J_USER", "neo4j"),
            os.getenv("NEO4J_PASSWORD", ""),
        )
        self._mapper  = DefaultDomainMapper()
        self._bus     = get_event_bus()

        # Pipelines (Factory via direct init for hackathon simplicity)
        self._image_pipeline = ImageIngestionPipeline(
            vision=self._vision, mapper=self._mapper,
            repo=self._repo, bus=self._bus,
        )
        self._text_pipeline = TextIngestionPipeline(
            repo=self._repo, bus=self._bus,
            openai_key=os.getenv("OPENAI_API_KEY", ""),
        )

        # Strategies dict — Strategy Pattern registry
        self._strategies: dict[GardenMode, GardenModeStrategy] = {
            GardenMode.DEMENTIA: DementiaGardenStrategy(),
            GardenMode.DATING:   DatingGardenStrategy(),
        }

        # Wire events
        self._bus.subscribe(MemoryCreatedEvent, self._on_memory_created)

    def _on_memory_created(self, event: MemoryCreatedEvent):
        """Called synchronously after every memory save."""
        print(f"[Garden] Memory created: {event.memory.id} | "
              f"confidence={event.memory.confidence:.2f} | "
              f"emotion={event.memory.emotion.primary}")

    # ── Public API ─────────────────────────────────────────────────────────────

    async def ingest_image(self, image_bytes: bytes, owner_id: UUID,
                           mode: GardenMode = GardenMode.PERSONAL,
                           metadata: dict = {}) -> dict:
        memory = await self._image_pipeline.ingest(image_bytes, owner_id, metadata)
        action = await self._run_strategy(memory, mode)
        recall_prompt = self._get_strategy(mode).generate_recall_prompt(memory) if mode != GardenMode.PERSONAL else None
        return _memory_to_response(memory, action, recall_prompt)

    async def ingest_text(self, text: str, owner_id: UUID,
                          mode: GardenMode = GardenMode.PERSONAL) -> dict:
        memory = await self._text_pipeline.ingest(text, owner_id, {})
        action = await self._run_strategy(memory, mode)
        recall_prompt = self._get_strategy(mode).generate_recall_prompt(memory) if mode != GardenMode.PERSONAL else None
        return _memory_to_response(memory, action, recall_prompt)

    async def get_garden_graph(self, owner_id: UUID) -> dict:
        return await self._repo.get_garden_graph(owner_id)

    async def get_memories(self, owner_id: UUID, limit: int = 50) -> list[dict]:
        memories = await self._repo.find_by_owner(owner_id, limit)
        return [_memory_to_card(m) for m in memories]

    async def match_gardens(self, owner_a: UUID, owner_b: UUID) -> dict:
        shared = await self._repo.merge_gardens(owner_a, owner_b)
        score = min(len(shared) * 0.08, 1.0)
        icebreaker = self._generate_icebreaker(shared)
        return {"score": round(score, 2), "shared": shared, "icebreaker": icebreaker}

    async def compare_images(self, img_a: bytes, img_b: bytes) -> float:
        return await self._vision.compare(img_a, img_b)

    async def label_person(self, memory_id: UUID, person_id: UUID, name: str, owner_id: UUID):
        memory = await self._repo.find_by_id(memory_id)
        if not memory or memory.owner_id != owner_id:
            return None
        for p in memory.people:
            if p.id == person_id:
                p.name = name
        await self._repo.save(memory)
        return _memory_to_card(memory)

    # ── Private helpers ────────────────────────────────────────────────────────

    def _get_strategy(self, mode: GardenMode) -> GardenModeStrategy | None:
        return self._strategies.get(mode)

    async def _run_strategy(self, memory: Memory, mode: GardenMode) -> GardenAction | None:
        strategy = self._get_strategy(mode)
        if strategy:
            return await strategy.on_memory_created(memory, self._repo)
        return None

    def _generate_icebreaker(self, shared: list[dict]) -> str:
        if not shared:
            return "You'd have a lot to discover about each other."
        labels = [s["label"] for s in shared[:3]]
        label_str = ", ".join(labels)
        return f"You both have memories connected to: {label_str}. That's a great place to start."


# ─── Response formatters ──────────────────────────────────────────────────────

def _memory_to_response(memory: Memory, action: GardenAction | None, recall_prompt: str | None) -> dict:
    return {
        "memory_id": str(memory.id),
        "status": memory.status.value,
        "confidence": round(memory.confidence, 3),
        "emotion": {
            "primary": memory.emotion.primary,
            "valence": memory.emotion.valence,
        },
        "people": [{"id": str(p.id), "role": p.role, "name": p.name,
                    "identified": p.is_identified} for p in memory.people],
        "places": [{"label": p.label, "type": p.place_type} for p in memory.places],
        "artifacts": [{"label": a.label, "significance": a.significance}
                      for a in memory.artifacts],
        "tags": memory.tags,
        "time_hint": {"era": memory.time_hint.era, "season": memory.time_hint.season},
        "needs_review": memory.needs_review,
        "has_unidentified_people": memory.has_unidentified_people,
        "action": action.__dict__ if action else None,
        "recall_prompt": recall_prompt,
    }


def _memory_to_card(memory: Memory) -> dict:
    return {
        "id": str(memory.id),
        "modality": memory.modality.value,
        "status": memory.status.value,
        "confidence": round(memory.confidence, 2),
        "emotion": memory.emotion.primary,
        "places": [p.label for p in memory.places],
        "people": [p.name or f"{p.role} (unidentified)" for p in memory.people],
        "tags": memory.tags[:5],
        "text": memory.raw_text,
        "image_url": memory.image_url,
        "created_at": memory.created_at.isoformat(),
    }
