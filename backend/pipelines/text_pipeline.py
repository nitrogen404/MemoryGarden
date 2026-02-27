"""
pipelines/text_pipeline.py — TextIngestionPipeline.
Extracts entities from free-text memory descriptions using an LLM.
"""
from __future__ import annotations
import os
import json
import asyncio
from uuid import UUID

from interfaces import IngestionPipeline, MemoryRepository, EventBus
from domain.models import (
    Memory, Modality, MemoryStatus, Person, Place, Artifact,
    Emotion, TimeHint, ArtifactCategory
)
from domain.events import MemoryCreatedEvent

TEXT_EXTRACTION_PROMPT = """
Extract memory entities from this text. Return ONLY JSON:
{
  "people": [{"role": "mother|friend|unknown", "name": "<if mentioned or null>"}],
  "places": [{"label": "<place name>", "place_type": "indoor|outdoor|urban|nature"}],
  "objects": [{"label": "<object>", "significance": "high|low"}],
  "sentiment": {"label": "joy|nostalgia|sadness|anxiety|neutral", "valence": <float>, "arousal": <float>},
  "time_hint": {"era": "<decade or null>", "season": "<season or null>"},
  "tags": ["<keyword>"]
}
Text: "{text}"
"""


class TextIngestionPipeline(IngestionPipeline):

    def __init__(self, repo: MemoryRepository, bus: EventBus, openai_key: str = ""):
        self._repo = repo
        self._bus  = bus
        self._openai_key = openai_key

    async def validate(self, raw_data: bytes | str) -> tuple[bool, str]:
        if not isinstance(raw_data, str):
            try:
                raw_data = raw_data.decode("utf-8")
            except Exception:
                return False, "Text pipeline requires string input"
        if len(raw_data.strip()) < 5:
            return False, "Text too short"
        return True, "ok"

    async def ingest(self, raw_data: bytes | str, owner_id: UUID, metadata: dict = {}) -> Memory:
        if isinstance(raw_data, bytes):
            raw_data = raw_data.decode("utf-8")

        valid, reason = await self.validate(raw_data)
        if not valid:
            raise ValueError(reason)

        entities = await self._extract_entities(raw_data)

        memory = Memory(
            owner_id=owner_id,
            modality=Modality.TEXT,
            status=MemoryStatus.ANALYZED,
            confidence=0.75,
            raw_text=raw_data,
            people=entities.get("people", []),
            places=entities.get("places", []),
            artifacts=entities.get("artifacts", []),
            emotion=entities.get("emotion", Emotion()),
            time_hint=entities.get("time_hint", TimeHint()),
            tags=entities.get("tags", []),
        )

        saved = await self._repo.save(memory)
        self._bus.emit(MemoryCreatedEvent(memory=saved))
        return saved

    async def _extract_entities(self, text: str) -> dict:
        if self._openai_key:
            try:
                return await self._llm_extract(text)
            except Exception as e:
                print(f"[TextPipeline] LLM extraction failed: {e}")
        return self._keyword_extract(text)

    async def _llm_extract(self, text: str) -> dict:
        import openai
        client = openai.AsyncOpenAI(api_key=self._openai_key)
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": TEXT_EXTRACTION_PROMPT.format(text=text)}],
            temperature=0.1,
        )
        raw = resp.choices[0].message.content
        data = json.loads(raw)
        return _parse_text_entities(data)

    def _keyword_extract(self, text: str) -> dict:
        """Simple keyword fallback — no API needed."""
        text_lower = text.lower()
        people, places, artifacts, tags = [], [], [], []

        roles = ["mom", "mother", "dad", "father", "friend", "sister", "brother", "partner", "wife", "husband"]
        for role in roles:
            if role in text_lower:
                people.append(Person(role=role))

        place_hints = {"park": "outdoor", "beach": "outdoor", "kitchen": "indoor",
                       "backyard": "outdoor", "hospital": "indoor", "school": "indoor",
                       "office": "indoor", "restaurant": "indoor", "mountain": "nature"}
        for place, ptype in place_hints.items():
            if place in text_lower:
                places.append(Place(label=place, place_type=ptype))

        emotion = Emotion(primary="nostalgia", valence=0.5, arousal=0.4)
        for word, sentiment in [("happy", ("joy", 0.8)), ("sad", ("sadness", -0.7)),
                                 ("miss", ("nostalgia", 0.3)), ("love", ("joy", 0.9))]:
            if word in text_lower:
                emotion = Emotion(primary=sentiment[0], valence=sentiment[1])
                break

        tags = [w for w in text_lower.split() if len(w) > 4][:5]

        return {"people": people, "places": places, "artifacts": artifacts,
                "emotion": emotion, "time_hint": TimeHint(), "tags": tags}


def _parse_text_entities(data: dict) -> dict:
    from uuid import uuid4
    people = [Person(role=p.get("role","unknown"), name=p.get("name")) for p in data.get("people",[])]
    places = [Place(label=p.get("label",""), place_type=p.get("place_type","unknown")) for p in data.get("places",[])]
    artifacts = [Artifact(label=o.get("label",""), significance=o.get("significance","low")) for o in data.get("objects",[])]
    sent = data.get("sentiment", {})
    emotion = Emotion(primary=sent.get("label","neutral"), valence=float(sent.get("valence",0.0)), arousal=float(sent.get("arousal",0.5)))
    th = data.get("time_hint", {})
    time_hint = TimeHint(era=th.get("era"), season=th.get("season"))
    return {"people": people, "places": places, "artifacts": artifacts,
            "emotion": emotion, "time_hint": time_hint, "tags": data.get("tags",[])}
