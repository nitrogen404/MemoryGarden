"""
adapters/domain_mapper.py — VisionResult → typed domain entities.
SRP: only maps. Does not call APIs or touch the DB.
"""
from __future__ import annotations
from uuid import uuid4

from interfaces import DomainMapper
from domain.models import (
    VisionResult, MemoryEntities,
    Person, Place, Artifact, Event, Emotion, TimeHint,
    ArtifactCategory,
)

_CATEGORY_MAP = {
    "animal":   ArtifactCategory.ANIMAL,
    "food":     ArtifactCategory.FOOD,
    "vehicle":  ArtifactCategory.VEHICLE,
    "document": ArtifactCategory.DOCUMENT,
    "symbol":   ArtifactCategory.SYMBOL,
    "object":   ArtifactCategory.OBJECT,
}


class DefaultDomainMapper(DomainMapper):

    def map(self, result: VisionResult) -> MemoryEntities:
        people = [
            Person(
                id=uuid4(),
                name=None,              # Named later by user/caregiver
                role=p.role,
                approximate_age=p.approximate_age,
            )
            for p in result.people
        ]

        places = [
            Place(
                id=uuid4(),
                label=s.label,
                place_type=s.place_type,
                visual_descriptors=s.descriptors,
            )
            for s in result.scenes
        ]

        artifacts = [
            Artifact(
                id=uuid4(),
                label=o.label,
                category=_CATEGORY_MAP.get(o.category, ArtifactCategory.OTHER),
                visual_descriptor=o.label,
                significance=o.significance,
            )
            for o in result.objects
        ]

        emotion = Emotion(
            primary=result.sentiment.label,
            valence=result.sentiment.valence,
            arousal=result.sentiment.arousal,
        )

        return MemoryEntities(
            people=people,
            places=places,
            artifacts=artifacts,
            events=[],          # Events inferred later by garden service
            emotion=emotion,
            time_hint=result.time_hint,
            tags=result.tags,
            confidence=result.confidence,
        )
