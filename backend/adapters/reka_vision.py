"""
adapters/reka_vision.py — THE star integration.
Implements VisionModelClient using Reka's multimodal API.
Adapter Pattern: Reka SDK → VisionModelClient interface.
"""
from __future__ import annotations
import base64
import json
import asyncio
import re
from typing import Optional

from interfaces import VisionModelClient
from domain.models import (
    VisionResult, VisionPerson, VisionScene, VisionObject,
    VisionSentiment, TimeHint
)

# ─── Structured extraction prompt ─────────────────────────────────────────────
MEMORY_EXTRACTION_PROMPT = """
Analyze this image from the perspective of a memory preservation system.
Extract as much emotional and contextual detail as possible.

Return ONLY valid JSON, no extra text:
{
  "people": [
    {
      "role": "mother|father|friend|partner|child|sibling|unknown",
      "approximate_age": <integer or null>,
      "expression": "happy|sad|laughing|serious|neutral|tearful|excited"
    }
  ],
  "scenes": [
    {
      "label": "<descriptive place name e.g. 'backyard barbecue', 'hospital room', 'beach at sunset'>",
      "place_type": "indoor|outdoor|urban|nature|mixed",
      "descriptors": ["<visual detail>", "<visual detail>"],
      "time_of_day": "morning|afternoon|evening|night|unknown"
    }
  ],
  "objects": [
    {
      "label": "<object name>",
      "category": "animal|food|vehicle|document|symbol|object|other",
      "significance": "high|low"
    }
  ],
  "sentiment": {
    "label": "joy|nostalgia|sadness|anxiety|pride|tenderness|neutral",
    "valence": <float -1.0 to 1.0>,
    "arousal": <float 0.0 to 1.0>
  },
  "time_hint": {
    "era": "<decade or life period e.g. '1990s', 'childhood', null>",
    "season": "spring|summer|autumn|winter|unknown|null",
    "confidence": <float 0.0 to 1.0>
  },
  "tags": ["<keyword>", "<keyword>"],
  "overall_confidence": <float 0.0 to 1.0>
}
"""

SIMILARITY_PROMPT = """
Compare these two images and return a JSON object:
{
  "similarity_score": <float 0.0 to 1.0>,
  "shared_elements": ["<element>"],
  "reasoning": "<brief explanation>"
}
Score 1.0 = virtually identical scenes/people, 0.0 = completely unrelated.
"""


class RekaVisionAdapter(VisionModelClient):
    """
    Adapter Pattern: wraps the Reka SDK behind VisionModelClient.
    OCP: swap Reka for any other vision model by swapping this class only.
    """

    def __init__(self, api_key: str, model: str = "reka-flash"):
        import reka
        self._client = reka.Reka(api_key=api_key)
        self._model = model

    def _encode_image(self, image: bytes) -> str:
        return base64.b64encode(image).decode("utf-8")

    async def analyze(self, image: bytes, prompt: str = MEMORY_EXTRACTION_PROMPT) -> VisionResult:
        """
        Sends image to Reka Vision and returns a typed VisionResult.
        Falls back to VisionResult.EMPTY on any error.
        """
        try:
            b64 = self._encode_image(image)
            response = await asyncio.to_thread(
                self._client.chat.create,
                model=self._model,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
                        },
                        {
                            "type": "text",
                            "text": prompt
                        }
                    ]
                }]
            )
            raw = response.responses[0].message.content
            return VisionResultParser.parse(raw)

        except Exception as e:
            print(f"[Reka] analyze error: {e}")
            return VisionResult(confidence=0.0, raw_response=str(e))

    async def compare(self, img_a: bytes, img_b: bytes) -> float:
        """
        Visual similarity between two images. Used in Dating Mode matching.
        Returns 0.0–1.0.
        """
        try:
            b64_a = self._encode_image(img_a)
            b64_b = self._encode_image(img_b)
            response = await asyncio.to_thread(
                self._client.chat.create,
                model=self._model,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_a}"}},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_b}"}},
                        {"type": "text", "text": SIMILARITY_PROMPT}
                    ]
                }]
            )
            raw = response.responses[0].message.content
            data = _extract_json(raw)
            return float(data.get("similarity_score", 0.0))

        except Exception as e:
            print(f"[Reka] compare error: {e}")
            return 0.0


class MockVisionAdapter(VisionModelClient):
    """
    Demo fallback — returns rich mock data when Reka key is missing.
    Lets the full pipeline run end-to-end without API calls.
    """

    MOCK_RESPONSES = [
        VisionResult(
            people=[VisionPerson(role="mother", approximate_age=55, expression="laughing")],
            scenes=[VisionScene(label="backyard barbecue", place_type="outdoor",
                               descriptors=["green grass", "picnic table", "summer light"], time_of_day="afternoon")],
            objects=[VisionObject(label="birthday cake", category="food", significance="high"),
                     VisionObject(label="golden retriever", category="animal", significance="high")],
            sentiment=VisionSentiment(label="joy", valence=0.92, arousal=0.75),
            time_hint=TimeHint(era="1990s", season="summer", confidence=0.8),
            tags=["family", "birthday", "summer", "celebration"],
            confidence=0.91,
        ),
        VisionResult(
            people=[VisionPerson(role="friend", approximate_age=25, expression="excited"),
                    VisionPerson(role="partner", approximate_age=27, expression="happy")],
            scenes=[VisionScene(label="beach at sunset", place_type="outdoor",
                               descriptors=["golden light", "ocean waves", "sand"], time_of_day="evening")],
            objects=[VisionObject(label="surfboard", category="object", significance="low")],
            sentiment=VisionSentiment(label="nostalgia", valence=0.78, arousal=0.55),
            time_hint=TimeHint(era="2010s", season="summer", confidence=0.7),
            tags=["beach", "sunset", "friends", "travel"],
            confidence=0.87,
        ),
    ]

    _idx = 0

    async def analyze(self, image: bytes, prompt: str = "") -> VisionResult:
        await asyncio.sleep(0.5)  # simulate latency
        result = self.MOCK_RESPONSES[self._idx % len(self.MOCK_RESPONSES)]
        MockVisionAdapter._idx += 1
        return result

    async def compare(self, img_a: bytes, img_b: bytes) -> float:
        await asyncio.sleep(0.3)
        return 0.73  # mock similarity


# ─── Parser ───────────────────────────────────────────────────────────────────

class VisionResultParser:
    @staticmethod
    def parse(raw: str) -> VisionResult:
        try:
            data = _extract_json(raw)

            people = [
                VisionPerson(
                    role=p.get("role", "unknown"),
                    approximate_age=p.get("approximate_age"),
                    expression=p.get("expression", "neutral"),
                )
                for p in data.get("people", [])
            ]

            scenes = [
                VisionScene(
                    label=s.get("label", "unknown"),
                    place_type=s.get("place_type", "unknown"),
                    descriptors=s.get("descriptors", []),
                    time_of_day=s.get("time_of_day"),
                )
                for s in data.get("scenes", [])
            ]

            objects = [
                VisionObject(
                    label=o.get("label", "object"),
                    category=o.get("category", "other"),
                    significance=o.get("significance", "low"),
                )
                for o in data.get("objects", [])
            ]

            sent = data.get("sentiment", {})
            sentiment = VisionSentiment(
                label=sent.get("label", "neutral"),
                valence=float(sent.get("valence", 0.0)),
                arousal=float(sent.get("arousal", 0.5)),
            )

            th = data.get("time_hint", {})
            time_hint = TimeHint(
                era=th.get("era"),
                season=th.get("season"),
                confidence=float(th.get("confidence", 0.0)),
            )

            return VisionResult(
                people=people,
                scenes=scenes,
                objects=objects,
                sentiment=sentiment,
                time_hint=time_hint,
                tags=data.get("tags", []),
                confidence=float(data.get("overall_confidence", 0.5)),
                raw_response=raw,
            )

        except Exception as e:
            print(f"[VisionResultParser] parse error: {e}\nRaw: {raw[:200]}")
            return VisionResult(confidence=0.3, raw_response=raw)


def _extract_json(text: str) -> dict:
    """Extract JSON from Reka response that may have markdown fences."""
    # Try direct parse first
    try:
        return json.loads(text)
    except Exception:
        pass
    # Try extracting from ```json ... ```
    match = re.search(r"```(?:json)?\s*([\s\S]+?)\s*```", text)
    if match:
        return json.loads(match.group(1))
    # Find first { ... }
    start = text.find("{")
    end = text.rfind("}") + 1
    if start != -1 and end > start:
        return json.loads(text[start:end])
    raise ValueError("No JSON found in response")


# ─── Factory ──────────────────────────────────────────────────────────────────

def create_vision_client(api_key: str) -> VisionModelClient:
    """Returns real Reka adapter if key present, else mock for demo."""
    if api_key and api_key.strip():
        try:
            return RekaVisionAdapter(api_key)
        except Exception as e:
            print(f"[Vision] Reka init failed ({e}), using mock")
    print("[Vision] No REKA_API_KEY — using MockVisionAdapter")
    return MockVisionAdapter()
