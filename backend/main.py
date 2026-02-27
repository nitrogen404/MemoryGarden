"""
main.py — FastAPI application for AI Memory Garden.
"""
import os
from uuid import UUID
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from domain.models import GardenMode
from services.garden_service import GardenService

app = FastAPI(title="AI Memory Garden API", version="1.0.0")

app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

# Singleton service
_service: GardenService | None = None

def get_service() -> GardenService:
    global _service
    if _service is None:
        _service = GardenService()
    return _service


@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


# ── Memory Ingestion ───────────────────────────────────────────────────────────

@app.post("/memory/image")
async def ingest_image(
    file:     UploadFile = File(...),
    owner_id: str  = Form(...),
    mode:     str  = Form("personal"),
    caption:  str  = Form(""),
):
    """Upload a photo — Reka Vision analyzes it and adds it to the garden."""
    contents = await file.read()
    if not contents:
        raise HTTPException(400, "Empty file")

    try:
        garden_mode = GardenMode(mode)
    except ValueError:
        garden_mode = GardenMode.PERSONAL

    result = await get_service().ingest_image(
        image_bytes=contents,
        owner_id=UUID(owner_id),
        mode=garden_mode,
        metadata={"caption": caption or None, "image_url": None},
    )
    return result


class TextMemoryRequest(BaseModel):
    owner_id: str
    text:     str
    mode:     str = "personal"

@app.post("/memory/text")
async def ingest_text(body: TextMemoryRequest):
    """Add a text-based memory description."""
    try:
        garden_mode = GardenMode(body.mode)
    except ValueError:
        garden_mode = GardenMode.PERSONAL

    result = await get_service().ingest_text(
        text=body.text,
        owner_id=UUID(body.owner_id),
        mode=garden_mode,
    )
    return result


# ── Garden Queries ─────────────────────────────────────────────────────────────

@app.get("/garden/{owner_id}/graph")
async def get_graph(owner_id: str):
    """Returns {nodes, edges} for vis.js graph visualisation."""
    return await get_service().get_garden_graph(UUID(owner_id))


@app.get("/garden/{owner_id}/memories")
async def get_memories(owner_id: str, limit: int = 50):
    return await get_service().get_memories(UUID(owner_id), limit)


# ── Matching ──────────────────────────────────────────────────────────────────

@app.get("/match")
async def match_gardens(owner_a: str, owner_b: str):
    """Dating mode: compute compatibility score between two gardens."""
    result = await get_service().match_gardens(UUID(owner_a), UUID(owner_b))
    return result


@app.post("/match/visual")
async def visual_similarity(
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
):
    """Compare two images visually via Reka Vision."""
    a = await file_a.read()
    b = await file_b.read()
    score = await get_service().compare_images(a, b)
    return {"similarity_score": score}


# ── Caregiver ─────────────────────────────────────────────────────────────────

class LabelPersonRequest(BaseModel):
    memory_id:  str
    person_id:  str
    name:       str
    owner_id:   str

@app.post("/memory/label-person")
async def label_person(body: LabelPersonRequest):
    """Caregiver names an unidentified person in a memory."""
    result = await get_service().label_person(
        memory_id=UUID(body.memory_id),
        person_id=UUID(body.person_id),
        name=body.name,
        owner_id=UUID(body.owner_id),
    )
    if not result:
        raise HTTPException(404, "Memory not found")
    return result
