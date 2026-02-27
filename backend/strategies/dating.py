"""
strategies/dating.py — DatingGardenStrategy.
Matches users by memory overlap: shared places, emotions, artifacts.
Strategy Pattern: swappable with DementiaGardenStrategy.
"""
from __future__ import annotations
from interfaces import GardenModeStrategy, MemoryRepository
from domain.models import Memory, GardenMode, GardenAction


class DatingGardenStrategy(GardenModeStrategy):

    @property
    def mode(self) -> GardenMode:
        return GardenMode.DATING

    async def on_memory_created(self, memory: Memory, repo: MemoryRepository) -> GardenAction:
        """In Dating Mode, new memories trigger re-scoring of potential matches."""
        # Find similar memories across ALL users (cross-garden)
        # In a real implementation this queries Neo4j across owner_ids
        similar = await repo.find_similar(memory, limit=10)
        if not similar:
            return GardenAction("indexed", {"memory_id": str(memory.id)})

        # Group by owner and compute match scores
        matches = {}
        for other in similar:
            oid = str(other.owner_id)
            if oid == str(memory.owner_id):
                continue
            score = self.score_compatibility(memory, other)
            if oid not in matches or matches[oid]["score"] < score:
                matches[oid] = {"owner_id": oid, "score": round(score, 3),
                                "sample_memory_id": str(other.id)}

        top_matches = sorted(matches.values(), key=lambda x: x["score"], reverse=True)[:5]
        return GardenAction.propose_matches(top_matches)

    def score_compatibility(self, memory_a: Memory, memory_b: Memory) -> float:
        """
        Weighted scoring:
          - Same emotion primary:    +0.35
          - Shared tags:             +0.30 (proportional)
          - Same place type:         +0.20
          - Shared high artifacts:   +0.15 (proportional)
        """
        score = 0.0

        # Emotion match
        if memory_a.emotion.primary == memory_b.emotion.primary:
            score += 0.35

        # Tag overlap
        tags_a = set(memory_a.tags)
        tags_b = set(memory_b.tags)
        if tags_a and tags_b:
            overlap = len(tags_a & tags_b) / max(len(tags_a | tags_b), 1)
            score += 0.30 * overlap

        # Place type match
        places_a = {p.place_type for p in memory_a.places}
        places_b = {p.place_type for p in memory_b.places}
        if places_a & places_b:
            score += 0.20

        # High-significance artifact overlap
        arts_a = {a.label.lower() for a in memory_a.artifacts if a.significance == "high"}
        arts_b = {a.label.lower() for a in memory_b.artifacts if a.significance == "high"}
        if arts_a and arts_b:
            overlap = len(arts_a & arts_b) / max(len(arts_a | arts_b), 1)
            score += 0.15 * overlap

        return min(score, 1.0)

    def generate_recall_prompt(self, memory: Memory) -> str:
        """Generates a dating icebreaker based on this memory."""
        tags = memory.tags[:3]
        place = memory.primary_place_label()
        emotion = memory.emotion.primary

        tag_str = ", ".join(tags) if tags else "similar experiences"

        prompts = {
            "joy": f"You both love {tag_str}. Ask them about their best {place} memory.",
            "nostalgia": f"You both treasure memories of {tag_str}. Start with: 'What's a place you'd love to revisit?'",
            "sadness": f"You've both navigated {tag_str}. A deep conversation awaits.",
            "anxiety": f"You've both faced challenges. This could be a meaningful connection.",
        }
        return prompts.get(emotion, f"You share an interest in {tag_str}. Say hello!")
