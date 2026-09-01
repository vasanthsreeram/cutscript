"""Split a timed transcript into sequential pieces via LiteLLM / any chat provider."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import List, Optional

import requests

logger = logging.getLogger(__name__)


def _litellm_key() -> str:
    for name in ("LITELLM_API_KEY", "LINTWARE_API_KEY", "CUTSCRIPT_STT_KEY"):
        value = os.environ.get(name)
        if value:
            return value
    for path in (
        Path(__file__).resolve().parent / ".secrets" / "litellm_key",
        Path(__file__).resolve().parent.parent / ".secrets" / "litellm_key",
        Path.home() / ".openclaw/workspace-personal-brand/cutscript/backend/.secrets/litellm_key",
    ):
        if path.is_file():
            text = path.read_text().strip()
            if text:
                return text
    return ""


def _chat_complete(prompt: str, model: str, api_key: str, base_url: str) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    resp = requests.post(
        url,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "You split talks into chapters. Return only valid JSON."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=180,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"LiteLLM chat HTTP {resp.status_code}: {resp.text[:400]}")
    payload = resp.json()
    return (((payload.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()


def _bucket_words(words: List[dict], window: float = 25.0) -> List[dict]:
    buckets: List[dict] = []
    if not words:
        return buckets
    cur = {
        "i0": words[0]["index"],
        "i1": words[0]["index"],
        "start": float(words[0].get("start") or 0),
        "end": float(words[0].get("end") or 0),
        "parts": [str(words[0].get("word") or "")],
    }
    for w in words[1:]:
        end = float(w.get("end") or cur["end"])
        if end - cur["start"] > window and cur["parts"]:
            buckets.append(
                {
                    "i0": cur["i0"],
                    "i1": cur["i1"],
                    "start": cur["start"],
                    "end": cur["end"],
                    "text": " ".join(cur["parts"]),
                }
            )
            cur = {
                "i0": w["index"],
                "i1": w["index"],
                "start": float(w.get("start") or end),
                "end": end,
                "parts": [str(w.get("word") or "")],
            }
        else:
            cur["i1"] = w["index"]
            cur["end"] = end
            cur["parts"].append(str(w.get("word") or ""))
    if cur["parts"]:
        buckets.append(
            {
                "i0": cur["i0"],
                "i1": cur["i1"],
                "start": cur["start"],
                "end": cur["end"],
                "text": " ".join(cur["parts"]),
            }
        )
    return buckets


def split_into_pieces(
    words: List[dict],
    provider: str = "litellm",
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    target_pieces: int = 10,
) -> dict:
    """Return sequential pieces that cover the whole talk."""
    if not words:
        return {"pieces": []}

    buckets = _bucket_words(words)
    listing = "\n".join(
        f"[{b['i0']}-{b['i1']}] {b['start']:.0f}-{b['end']:.0f}s: {b['text'][:240]}"
        for b in buckets
    )
    duration = float(words[-1].get("end") or 0)
    n = max(4, min(int(target_pieces or 10), 20))

    prompt = f"""Split this timed talk into about {n} sequential PIECES that cover the WHOLE recording ({duration:.0f}s).

Rules:
- Pieces must be in time order and cover start→end with no big gaps.
- No overlapping pieces.
- Merge tiny buckets; split topic changes.
- Each piece: 30s–8min unless the talk is shorter.

Buckets (wordIndex range, seconds, text):
{listing}

Return ONLY JSON:
{{"pieces":[{{"title":"short title","startWordIndex":int,"endWordIndex":int,"startTime":float,"endTime":float,"summary":"one line"}}]}}
"""

    resolved_provider = provider
    resolved_model = model
    resolved_key = api_key or ""
    resolved_base = base_url
    if provider in ("ollama", "grok-stt", "litellm", "", None) or not api_key:
        key = api_key or _litellm_key()
        if key:
            resolved_provider = "litellm"
            resolved_model = model if model and model not in ("base", "grok-stt") else "grok-4.5"
            resolved_key = key
            resolved_base = base_url or os.environ.get("LITELLM_BASE_URL") or "https://llm.lintware.com/v1"

    raw = _chat_complete(
        prompt=prompt,
        model=resolved_model or "grok-4.5",
        api_key=resolved_key,
        base_url=resolved_base or "https://llm.lintware.com/v1",
    )

    pieces = []
    try:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start >= 0 and end > start:
            parsed = json.loads(raw[start:end])
            pieces = parsed.get("pieces") or []
    except json.JSONDecodeError:
        logger.error("split JSON parse failed: %s", raw[:300])

    cleaned = []
    last_end = -1
    for item in pieces:
        try:
            i0 = int(item.get("startWordIndex") or 0)
            i1 = int(item.get("endWordIndex") or i0)
        except (TypeError, ValueError):
            continue
        i0 = max(0, min(i0, len(words) - 1))
        i1 = max(i0, min(i1, len(words) - 1))
        if i1 <= last_end:
            continue
        cleaned.append(
            {
                "title": str(item.get("title") or f"Piece {len(cleaned) + 1}")[:80],
                "summary": str(item.get("summary") or "")[:240],
                "startWordIndex": i0,
                "endWordIndex": i1,
                "startTime": round(float(words[i0].get("start") or 0), 3),
                "endTime": round(float(words[i1].get("end") or 0), 3),
            }
        )
        last_end = i1

    if not cleaned:
        # fallback: even chunks
        chunk = max(1, len(words) // max(n, 1))
        for i in range(0, len(words), chunk):
            j = min(len(words) - 1, i + chunk - 1)
            cleaned.append(
                {
                    "title": f"Part {len(cleaned) + 1}",
                    "summary": " ".join(w.get("word") or "" for w in words[i : i + 8]),
                    "startWordIndex": i,
                    "endWordIndex": j,
                    "startTime": round(float(words[i].get("start") or 0), 3),
                    "endTime": round(float(words[j].get("end") or 0), 3),
                }
            )

    return {"pieces": cleaned, "provider": resolved_provider, "model": resolved_model}
