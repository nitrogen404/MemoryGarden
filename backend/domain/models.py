"""
domain/models.py — Core domain entities for AI Memory Garden.
Pure Python dataclasses, no external dependencies.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4
from datetime import datetime


# ─── Enums ────────────────────────────────────────────────────────────────────

class Modality(str, Enum):
    TEXT  = "text"
    IMAGE = "image"
    AUDIO = "audio"
    MIXED = "mixed"

class GardenMode(str, Enum):
    DEMENTIA = "dementia"
    DATING   = "dating"
    PERSONAL = "personal"

class ArtifactCategory(str, Enum):
    OBJECT   = "object"
    ANIMAL   = "animal"
    FOOD     = "food"
    VEHICLE  = "vehicle"
    DOCUMENT = "document"
    SYMBOL   = "symbol"
    OTHER    = "other"

class MemoryStatus(str, Enum):
    PENDING        = "pending"
    ANALYZED       = "analyzed"
    NEEDS_REVIEW   = "needs_review"
    CONFIRMED      = "confirmed"
    REJECTED       = "rejected"


# ─── Value Objects ────────────────────────────────────────────────────────────

@dataclass
class Emotion:
    primary:  str   = "neutral"   # joy | nostalgia | sadness | anxiety | neutral
    valence:  float = 0.0         # -1.0 (negative) to +1.0 (positive)
    arousal:  float = 0.5         # 0.0 (calm) to 1.0 (excited)

    @property
    def is_positive(self) -> bool:
        return self.valence > 0.1

@dataclass
class TimeHint:
    era:        Optional[str] = None   # "1990s", "childhood"
    season:     Optional[str] = None
    time_of_day: Optional[str] = None
    confidence:  float = 0.0


# ─── Domain Entities ──────────────────────────────────────────────────────────

@dataclass
class Person:
    id:               UUID             = field(default_factory=uuid4)
    name:             Optional[str]    = None     # None = unidentified face
    role:             str              = "unknown" # mother | friend | partner | unknown
    approximate_age:  Optional[int]    = None
    face_embedding:   list[float]      = field(default_factory=list)
    appeared_in:      list[UUID]       = field(default_factory=list)   # Memory IDs
    created_at:       datetime         = field(default_factory=datetime.utcnow)

    @property
    def is_identified(self) -> bool:
        return self.name is not None


@dataclass
class Place:
    id:                  UUID         = field(default_factory=uuid4)
    label:               str          = "unknown"
    place_type:          str          = "unknown"  # indoor | outdoor | urban | nature
    geo_hint:            Optional[str] = None
    visual_descriptors:  list[str]    = field(default_factory=list)


@dataclass
class Artifact:
    id:                 UUID              = field(default_factory=uuid4)
    label:              str               = ""
    category:           ArtifactCategory  = ArtifactCategory.OTHER
    visual_descriptor:  str               = ""
    significance:       str               = "low"   # high | low
    bounding_hint:      Optional[str]     = None


@dataclass
class Event:
    id:              UUID       = field(default_factory=uuid4)
    label:           str        = ""    # birthday | dinner | first date | hospital visit
    temporal_hint:   Optional[str] = None
    linked_memories: list[UUID] = field(default_factory=list)


@dataclass
class Relationship:
    from_id:  UUID
    to_id:    UUID
    type:     str    # remembers | was_with | visited | caused | similar_to | matches
    weight:   float  = 1.0


# ─── Core Aggregate ───────────────────────────────────────────────────────────

@dataclass
class Memory:
    id:           UUID            = field(default_factory=uuid4)
    owner_id:     UUID            = field(default_factory=uuid4)
    modality:     Modality        = Modality.IMAGE
    status:       MemoryStatus    = MemoryStatus.PENDING
    confidence:   float           = 0.0        # 0.0–1.0 from vision model
    raw_text:     Optional[str]   = None       # transcribed or typed
    image_url:    Optional[str]   = None
    people:       list[Person]    = field(default_factory=list)
    places:       list[Place]     = field(default_factory=list)
    artifacts:    list[Artifact]  = field(default_factory=list)
    events:       list[Event]     = field(default_factory=list)
    emotion:      Emotion         = field(default_factory=Emotion)
    time_hint:    TimeHint        = field(default_factory=TimeHint)
    tags:         list[str]       = field(default_factory=list)
    created_at:   datetime        = field(default_factory=datetime.utcnow)

    @property
    def needs_review(self) -> bool:
        return self.confidence < 0.4

    @property
    def has_unidentified_people(self) -> bool:
        return any(not p.is_identified for p in self.people)

    def primary_place_label(self) -> str:
        return self.places[0].label if self.places else "unknown"

    def primary_person_name(self) -> str:
        identified = [p for p in self.people if p.is_identified]
        return identified[0].name if identified else "someone"


# ─── Garden ───────────────────────────────────────────────────────────────────

@dataclass
class Garden:
    id:         UUID         = field(default_factory=uuid4)
    owner_id:   UUID         = field(default_factory=uuid4)
    mode:       GardenMode   = GardenMode.PERSONAL
    name:       str          = "My Garden"
    memories:   list[UUID]   = field(default_factory=list)  # Memory IDs
    created_at: datetime     = field(default_factory=datetime.utcnow)


# ─── Analysis DTOs (Reka → Domain) ────────────────────────────────────────────

@dataclass
class VisionPerson:
    role:            str
    approximate_age: Optional[int] = None
    expression:      str = "neutral"

@dataclass
class VisionScene:
    label:       str
    place_type:  str
    descriptors: list[str] = field(default_factory=list)
    time_of_day: Optional[str] = None

@dataclass
class VisionObject:
    label:       str
    category:    str
    significance: str = "low"

@dataclass
class VisionSentiment:
    label:   str
    valence: float
    arousal: float

@dataclass
class VisionResult:
    people:          list[VisionPerson]  = field(default_factory=list)
    scenes:          list[VisionScene]   = field(default_factory=list)
    objects:         list[VisionObject]  = field(default_factory=list)
    sentiment:       VisionSentiment     = field(default_factory=lambda: VisionSentiment("neutral", 0.0, 0.5))
    time_hint:       TimeHint            = field(default_factory=TimeHint)
    tags:            list[str]           = field(default_factory=list)
    raw_response:    str                 = ""
    confidence:      float               = 0.0

    EMPTY: "VisionResult" = None  # set below

VisionResult.EMPTY = VisionResult(confidence=0.0)


# ─── Mapped entities bundle ───────────────────────────────────────────────────

@dataclass
class MemoryEntities:
    people:    list[Person]
    places:    list[Place]
    artifacts: list[Artifact]
    events:    list[Event]
    emotion:   Emotion
    time_hint: TimeHint
    tags:      list[str]
    confidence: float


# ─── Garden Actions ───────────────────────────────────────────────────────────

@dataclass
class GardenAction:
    type:    str
    payload: dict = field(default_factory=dict)

    # Factories
    @staticmethod
    def add_to_recall_chain(similar: list[Memory]) -> "GardenAction":
        return GardenAction("add_to_recall_chain", {"similar": [str(m.id) for m in similar]})

    @staticmethod
    def request_caregiver_confirmation(memory_id: UUID) -> "GardenAction":
        return GardenAction("request_caregiver_confirmation", {"memory_id": str(memory_id)})

    @staticmethod
    def propose_matches(matches: list[dict]) -> "GardenAction":
        return GardenAction("propose_matches", {"matches": matches})
