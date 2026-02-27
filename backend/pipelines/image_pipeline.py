"""
pipelines/image_pipeline.py — ImageIngestionPipeline.
Orchestrates: validate → Reka analyze → map → Neo4j save → emit event.
SRP: coordinates only, never analyzes directly.
"""
from __future__ import annotations
import asyncio
from uuid import UUID
from datetime import datetime

from interfaces import IngestionPipeline, VisionModelClient, MemoryRepository, DomainMapper, EventBus
from domain.models import Memory, Modality, MemoryStatus
from domain.events import MemoryCreatedEvent, UnrecognizedPersonEvent, MemoryNeedsReviewEvent

MAX_IMAGE_SIZE = 20 * 1024 * 1024   # 20 MB
ALLOWED_TYPES  = {b"\xff\xd8\xff": "jpeg", b"\x89PNG": "png", b"GIF8": "gif",
                  b"RIFF": "webp", b"\x00\x00\x00": "mp4"}


class ImageIngestionPipeline(IngestionPipeline):

    def __init__(
        self,
        vision:  VisionModelClient,
        mapper:  DomainMapper,
        repo:    MemoryRepository,
        bus:     EventBus,
        mode_label: str = "personal",
    ):
        self._vision = vision
        self._mapper = mapper
        self._repo   = repo
        self._bus    = bus
        self._mode   = mode_label

    async def validate(self, raw_data: bytes | str) -> tuple[bool, str]:
        if not isinstance(raw_data, bytes):
            return False, "Image pipeline requires bytes input"
        if len(raw_data) == 0:
            return False, "Empty image"
        if len(raw_data) > MAX_IMAGE_SIZE:
            return False, f"Image too large: {len(raw_data)//1024}KB > 20MB"
        return True, "ok"

    async def ingest(self, raw_data: bytes | str, owner_id: UUID, metadata: dict = {}) -> Memory:
        valid, reason = await self.validate(raw_data)
        if not valid:
            raise ValueError(f"Validation failed: {reason}")

        # 1. Call Reka Vision (with timeout + retry)
        vision_result = await _with_retry(
            lambda: self._vision.analyze(raw_data),
            retries=3, timeout=15.0
        )

        # 2. Map to domain entities
        entities = self._mapper.map(vision_result)

        # 3. Assemble Memory aggregate
        memory = Memory(
            owner_id=owner_id,
            modality=Modality.IMAGE,
            status=MemoryStatus.NEEDS_REVIEW if entities.confidence < 0.4 else MemoryStatus.ANALYZED,
            confidence=entities.confidence,
            raw_text=metadata.get("caption"),
            image_url=metadata.get("image_url"),
            people=entities.people,
            places=entities.places,
            artifacts=entities.artifacts,
            events=entities.events,
            emotion=entities.emotion,
            time_hint=entities.time_hint,
            tags=entities.tags,
        )

        # 4. Persist
        saved = await self._repo.save(memory)

        # 5. Emit events (Observer pattern)
        self._bus.emit(MemoryCreatedEvent(memory=saved))

        if saved.has_unidentified_people:
            self._bus.emit(UnrecognizedPersonEvent(
                memory_id=saved.id,
                person_count=len([p for p in saved.people if not p.is_identified])
            ))

        if saved.needs_review:
            self._bus.emit(MemoryNeedsReviewEvent(
                memory_id=saved.id,
                owner_id=saved.owner_id,
                confidence=saved.confidence,
            ))

        return saved


# ─── Retry + timeout helper ───────────────────────────────────────────────────

async def _with_retry(fn, retries: int = 3, timeout: float = 15.0, backoff: float = 1.5):
    last_err = None
    for attempt in range(retries):
        try:
            return await asyncio.wait_for(fn(), timeout=timeout)
        except asyncio.TimeoutError:
            last_err = TimeoutError(f"Vision API timed out after {timeout}s")
        except Exception as e:
            last_err = e
        if attempt < retries - 1:
            await asyncio.sleep(backoff ** attempt)
    print(f"[Pipeline] All retries failed: {last_err}")
    # Return empty result so pipeline doesn't crash
    from domain.models import VisionResult
    return VisionResult(confidence=0.0)
