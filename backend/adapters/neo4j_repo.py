"""
adapters/neo4j_repo.py — Neo4j implementation of MemoryRepository.
Repository Pattern. Falls back to in-memory store if Neo4j is unavailable.
"""
from __future__ import annotations
import json
from typing import Optional
from uuid import UUID, uuid4
from datetime import datetime

from interfaces import MemoryRepository
from domain.models import Memory, Modality, MemoryStatus, Emotion, TimeHint, Person, Place, Artifact


class Neo4jMemoryRepository(MemoryRepository):

    def __init__(self, uri: str, user: str, password: str):
        from neo4j import GraphDatabase
        self._driver = GraphDatabase.driver(uri, auth=(user, password))

    async def save(self, memory: Memory) -> Memory:
        import asyncio
        await asyncio.to_thread(self._save_sync, memory)
        return memory

    def _save_sync(self, memory: Memory):
        with self._driver.session() as session:
            # Create/merge the Memory node
            session.run("""
                MERGE (m:Memory {id: $id})
                SET m.owner_id    = $owner_id,
                    m.modality    = $modality,
                    m.status      = $status,
                    m.confidence  = $confidence,
                    m.raw_text    = $raw_text,
                    m.image_url   = $image_url,
                    m.emotion     = $emotion,
                    m.tags        = $tags,
                    m.created_at  = $created_at
            """,
            id=str(memory.id), owner_id=str(memory.owner_id),
            modality=memory.modality.value, status=memory.status.value,
            confidence=memory.confidence, raw_text=memory.raw_text,
            image_url=memory.image_url,
            emotion=json.dumps({"primary": memory.emotion.primary,
                                "valence": memory.emotion.valence,
                                "arousal": memory.emotion.arousal}),
            tags=memory.tags,
            created_at=memory.created_at.isoformat(),
            )

            # Create Person nodes + relationships
            for person in memory.people:
                session.run("""
                    MERGE (p:Person {id: $pid})
                    SET p.name = $name, p.role = $role, p.age = $age
                    WITH p
                    MATCH (m:Memory {id: $mid})
                    MERGE (m)-[:RECALLS]->(p)
                """, pid=str(person.id), name=person.name, role=person.role,
                    age=person.approximate_age, mid=str(memory.id))

            # Create Place nodes
            for place in memory.places:
                session.run("""
                    MERGE (pl:Place {id: $plid})
                    SET pl.label = $label, pl.place_type = $ptype,
                        pl.descriptors = $desc
                    WITH pl
                    MATCH (m:Memory {id: $mid})
                    MERGE (m)-[:TOOK_PLACE_AT]->(pl)
                """, plid=str(place.id), label=place.label, ptype=place.place_type,
                    desc=place.visual_descriptors, mid=str(memory.id))

            # Create Artifact nodes
            for artifact in memory.artifacts:
                session.run("""
                    MERGE (a:Artifact {id: $aid})
                    SET a.label = $label, a.category = $cat, a.significance = $sig
                    WITH a
                    MATCH (m:Memory {id: $mid})
                    MERGE (m)-[:CONTAINS]->(a)
                """, aid=str(artifact.id), label=artifact.label,
                    cat=artifact.category.value, sig=artifact.significance,
                    mid=str(memory.id))

    async def find_by_id(self, memory_id: UUID) -> Optional[Memory]:
        import asyncio
        return await asyncio.to_thread(self._find_by_id_sync, memory_id)

    def _find_by_id_sync(self, memory_id: UUID) -> Optional[Memory]:
        with self._driver.session() as session:
            result = session.run(
                "MATCH (m:Memory {id: $id}) RETURN m", id=str(memory_id)
            )
            record = result.single()
            if not record:
                return None
            return _row_to_memory(record["m"])

    async def find_by_owner(self, owner_id: UUID, limit: int = 50) -> list[Memory]:
        import asyncio
        return await asyncio.to_thread(self._find_by_owner_sync, owner_id, limit)

    def _find_by_owner_sync(self, owner_id: UUID, limit: int) -> list[Memory]:
        with self._driver.session() as session:
            result = session.run(
                "MATCH (m:Memory {owner_id: $oid}) RETURN m ORDER BY m.created_at DESC LIMIT $lim",
                oid=str(owner_id), lim=limit,
            )
            return [_row_to_memory(r["m"]) for r in result]

    async def find_similar(self, memory: Memory, limit: int = 5) -> list[Memory]:
        import asyncio
        return await asyncio.to_thread(self._find_similar_sync, memory, limit)

    def _find_similar_sync(self, memory: Memory, limit: int) -> list[Memory]:
        # Find memories sharing Place or Person nodes
        with self._driver.session() as session:
            result = session.run("""
                MATCH (m:Memory {id: $mid})-[:TOOK_PLACE_AT|RECALLS]->(shared)
                <-[:TOOK_PLACE_AT|RECALLS]-(other:Memory)
                WHERE other.id <> $mid AND other.owner_id = $oid
                RETURN DISTINCT other, count(shared) as overlap
                ORDER BY overlap DESC LIMIT $lim
            """, mid=str(memory.id), oid=str(memory.owner_id), lim=limit)
            return [_row_to_memory(r["other"]) for r in result]

    async def merge_gardens(self, owner_a: UUID, owner_b: UUID) -> list[dict]:
        import asyncio
        return await asyncio.to_thread(self._merge_gardens_sync, owner_a, owner_b)

    def _merge_gardens_sync(self, owner_a: UUID, owner_b: UUID) -> list[dict]:
        with self._driver.session() as session:
            # Find shared Place and Artifact nodes between two users
            result = session.run("""
                MATCH (a:Memory {owner_id: $aid})-[:TOOK_PLACE_AT|CONTAINS]->(shared)
                      <-[:TOOK_PLACE_AT|CONTAINS]-(b:Memory {owner_id: $bid})
                RETURN labels(shared)[0] as type, shared.label as label, count(*) as count
                ORDER BY count DESC LIMIT 20
            """, aid=str(owner_a), bid=str(owner_b))
            return [{"type": r["type"], "label": r["label"], "count": r["count"]} for r in result]

    async def update_status(self, memory_id: UUID, status: str) -> None:
        import asyncio
        await asyncio.to_thread(self._update_status_sync, memory_id, status)

    def _update_status_sync(self, memory_id: UUID, status: str):
        with self._driver.session() as session:
            session.run("MATCH (m:Memory {id: $id}) SET m.status = $s",
                        id=str(memory_id), s=status)

    async def get_garden_graph(self, owner_id: UUID) -> dict:
        import asyncio
        return await asyncio.to_thread(self._get_garden_graph_sync, owner_id)

    def _get_garden_graph_sync(self, owner_id: UUID) -> dict:
        nodes, edges = [], []
        with self._driver.session() as session:
            result = session.run("""
                MATCH (m:Memory {owner_id: $oid})-[r]->(n)
                RETURN m, type(r) as rel, n, labels(n)[0] as node_type
                LIMIT 200
            """, oid=str(owner_id))
            seen_ids = set()
            for record in result:
                m = record["m"]
                n = record["n"]
                rel = record["rel"]
                node_type = record["node_type"]
                if m["id"] not in seen_ids:
                    nodes.append({"id": m["id"], "label": m.get("raw_text", "Memory")[:30] or "Memory",
                                  "type": "Memory", "emotion": m.get("emotion", "")})
                    seen_ids.add(m["id"])
                node_id = n.get("id", n.get("label", str(uuid4())))
                if node_id not in seen_ids:
                    nodes.append({"id": node_id, "label": n.get("label", n.get("name", node_type)),
                                  "type": node_type})
                    seen_ids.add(node_id)
                edges.append({"from": m["id"], "to": node_id, "label": rel})
        return {"nodes": nodes, "edges": edges}


# ─── In-memory fallback ───────────────────────────────────────────────────────

class InMemoryRepository(MemoryRepository):
    """Used when Neo4j is unavailable. Full demo runs without a DB."""

    def __init__(self):
        self._store: dict[str, Memory] = {}

    async def save(self, memory: Memory) -> Memory:
        self._store[str(memory.id)] = memory
        return memory

    async def find_by_id(self, memory_id: UUID) -> Optional[Memory]:
        return self._store.get(str(memory_id))

    async def find_by_owner(self, owner_id: UUID, limit: int = 50) -> list[Memory]:
        return [m for m in self._store.values()
                if str(m.owner_id) == str(owner_id)][:limit]

    async def find_similar(self, memory: Memory, limit: int = 5) -> list[Memory]:
        # Simple: same owner, same emotion primary
        others = [m for m in self._store.values()
                  if str(m.owner_id) == str(memory.owner_id)
                  and m.id != memory.id
                  and m.emotion.primary == memory.emotion.primary]
        return others[:limit]

    async def merge_gardens(self, owner_a: UUID, owner_b: UUID) -> list[dict]:
        a_tags = set(t for m in self._store.values()
                     if str(m.owner_id) == str(owner_a) for t in m.tags)
        b_tags = set(t for m in self._store.values()
                     if str(m.owner_id) == str(owner_b) for t in m.tags)
        shared = a_tags & b_tags
        return [{"type": "Tag", "label": t, "count": 1} for t in list(shared)[:10]]

    async def update_status(self, memory_id: UUID, status: str) -> None:
        if m := self._store.get(str(memory_id)):
            m.status = MemoryStatus(status)

    async def get_garden_graph(self, owner_id: UUID) -> dict:
        nodes, edges = [], []
        for m in self._store.values():
            if str(m.owner_id) != str(owner_id):
                continue
            mid = str(m.id)
            label = (m.raw_text or "Memory")[:30]
            nodes.append({"id": mid, "label": label, "type": "Memory",
                          "emotion": m.emotion.primary})
            for p in m.people:
                pid = str(p.id)
                nodes.append({"id": pid, "label": p.name or f"{p.role} (unknown)", "type": "Person"})
                edges.append({"from": mid, "to": pid, "label": "RECALLS"})
            for pl in m.places:
                plid = str(pl.id)
                nodes.append({"id": plid, "label": pl.label, "type": "Place"})
                edges.append({"from": mid, "to": plid, "label": "TOOK_PLACE_AT"})
            for a in m.artifacts:
                if a.significance == "high":
                    aid = str(a.id)
                    nodes.append({"id": aid, "label": a.label, "type": "Artifact"})
                    edges.append({"from": mid, "to": aid, "label": "CONTAINS"})
        # Deduplicate nodes
        seen = set()
        unique_nodes = []
        for n in nodes:
            if n["id"] not in seen:
                unique_nodes.append(n)
                seen.add(n["id"])
        return {"nodes": unique_nodes, "edges": edges}


# ─── Factory ──────────────────────────────────────────────────────────────────

def _row_to_memory(row) -> Memory:
    """Convert a Neo4j node record to a Memory domain object."""
    emotion_data = {}
    try:
        emotion_data = json.loads(row.get("emotion", "{}"))
    except Exception:
        pass
    return Memory(
        id=UUID(row["id"]),
        owner_id=UUID(row["owner_id"]),
        modality=Modality(row.get("modality", "image")),
        status=MemoryStatus(row.get("status", "analyzed")),
        confidence=float(row.get("confidence", 0.0)),
        raw_text=row.get("raw_text"),
        image_url=row.get("image_url"),
        emotion=Emotion(
            primary=emotion_data.get("primary", "neutral"),
            valence=emotion_data.get("valence", 0.0),
            arousal=emotion_data.get("arousal", 0.5),
        ),
        tags=list(row.get("tags", [])),
    )


def create_repository(uri: str, user: str, password: str) -> MemoryRepository:
    if uri and password:
        try:
            repo = Neo4jMemoryRepository(uri, user, password)
            return repo
        except Exception as e:
            print(f"[Neo4j] Connection failed ({e}), using InMemoryRepository")
    print("[Neo4j] No credentials — using InMemoryRepository")
    return InMemoryRepository()
