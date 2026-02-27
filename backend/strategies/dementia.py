"""
strategies/dementia.py — DementiaGardenStrategy.
Focuses on recall, caregiver prompts, and identifying unfamiliar people.
Strategy Pattern: swappable with DatingGardenStrategy.
"""
from __future__ import annotations
from interfaces import GardenModeStrategy, MemoryRepository
from domain.models import Memory, GardenMode, GardenAction


class DementiaGardenStrategy(GardenModeStrategy):

    @property
    def mode(self) -> GardenMode:
        return GardenMode.DEMENTIA

    async def on_memory_created(self, memory: Memory, repo: MemoryRepository) -> GardenAction:
        # Low confidence → ask caregiver to confirm
        if memory.needs_review:
            return GardenAction.request_caregiver_confirmation(memory.id)

        # Find similar memories to build recall chain
        similar = await repo.find_similar(memory, limit=5)
        return GardenAction.add_to_recall_chain(similar)

    def score_compatibility(self, memory_a: Memory, memory_b: Memory) -> float:
        """
        Not used in Dementia mode, but implemented for interface compliance.
        (Liskov Substitution Principle)
        """
        return 0.0

    def generate_recall_prompt(self, memory: Memory) -> str:
        """Generates a gentle recall prompt for the patient UI."""
        place = memory.primary_place_label()
        person = memory.primary_person_name()
        era = memory.time_hint.era or "a while ago"
        emotion_word = {
            "joy": "a wonderful time",
            "nostalgia": "a special moment",
            "sadness": "a meaningful day",
            "anxiety": "a challenging time",
        }.get(memory.emotion.primary, "a memory")

        if memory.people and memory.places:
            return f"Do you remember {place}? You had {emotion_word} with {person} {era}."
        elif memory.places:
            return f"Do you remember visiting {place}? It was {emotion_word} {era}."
        elif memory.people:
            return f"Do you remember spending time with {person}? You had {emotion_word} together."
        else:
            artifacts = [a.label for a in memory.artifacts if a.significance == "high"]
            if artifacts:
                return f"Do you remember the {artifacts[0]}? It was from {era}."
            return f"This memory is from {era}. Does it look familiar?"
