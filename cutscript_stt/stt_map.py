"""Map xAI / LiteLLM grok-stt JSON to CutScript editor words and segments.

This module is the shipped transform. Mini CutScript imports the same file
as backend/services/stt_map.py — keep those copies identical.
"""

from __future__ import annotations

from typing import Any, Optional


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _word_text(item: dict) -> str:
    return str(item.get("text") or item.get("word") or "").strip()


def _timed_word(item: dict, offset: float = 0.0) -> Optional[dict]:
    text = _word_text(item)
    if not text:
        return None
    start = _as_float(item.get("start")) + offset
    end = _as_float(item.get("end")) + offset
    if end <= start:
        end = start + 0.01
    word = {
        "word": text,
        "start": round(start, 3),
        "end": round(end, 3),
        "confidence": _as_float(item.get("confidence"), 1.0),
    }
    if "speaker" in item and item["speaker"] is not None:
        word["speaker"] = str(item["speaker"])
    return word


def build_segments(
    words: list[dict],
    text: str,
    duration: Optional[float],
) -> list[dict]:
    """Group timed words into sentence-ish segments. No words → one untimed blob."""
    if not words:
        return [
            {
                "id": 0,
                "start": 0.0,
                "end": round(_as_float(duration), 3),
                "text": (text or "").strip(),
                "words": [],
            }
        ]

    segments: list[dict] = []
    current_words: list[dict] = []
    current_text: list[str] = []
    segment_start = words[0]["start"]

    for word in words:
        current_words.append(word)
        current_text.append(word["word"])
        segment_duration = word["end"] - segment_start
        ends_sentence = word["word"].rstrip().endswith((".", "!", "?"))
        if ends_sentence or segment_duration >= 8:
            segments.append(
                {
                    "id": len(segments),
                    "start": round(segment_start, 3),
                    "end": round(word["end"], 3),
                    "text": " ".join(current_text).strip(),
                    "words": list(current_words),
                }
            )
            current_words = []
            current_text = []
            segment_start = word["end"]

    if current_words:
        segments.append(
            {
                "id": len(segments),
                "start": round(current_words[0]["start"], 3),
                "end": round(current_words[-1]["end"], 3),
                "text": " ".join(current_text).strip(),
                "words": list(current_words),
            }
        )
    return segments


def offset_result(result: dict, offset: float) -> dict:
    """Shift every start/end in a mapped result by `offset` seconds."""
    if not offset:
        return result
    words = []
    for item in result.get("words") or []:
        words.append(
            {
                **item,
                "start": round(_as_float(item.get("start")) + offset, 3),
                "end": round(_as_float(item.get("end")) + offset, 3),
            }
        )
    segments = []
    for seg in result.get("segments") or []:
        seg_words = []
        for item in seg.get("words") or []:
            seg_words.append(
                {
                    **item,
                    "start": round(_as_float(item.get("start")) + offset, 3),
                    "end": round(_as_float(item.get("end")) + offset, 3),
                }
            )
        segments.append(
            {
                **seg,
                "start": round(_as_float(seg.get("start")) + offset, 3),
                "end": round(_as_float(seg.get("end")) + offset, 3),
                "words": seg_words,
            }
        )
    out = dict(result)
    out["words"] = words
    out["segments"] = segments
    return out


def merge_results(parts: list[dict], language: Optional[str] = None) -> dict:
    """Concatenate chunk results in order."""
    words: list[dict] = []
    segments: list[dict] = []
    lang = language
    for part in parts:
        words.extend(part.get("words") or [])
        for seg in part.get("segments") or []:
            copied = dict(seg)
            copied["id"] = len(segments)
            segments.append(copied)
        lang = lang or part.get("language")
    return {
        "words": words,
        "segments": segments,
        "language": lang or "en",
        "provider": "grok-stt",
    }


def map_stt_response(
    payload: dict,
    language_fallback: Optional[str] = None,
    offset: float = 0.0,
) -> dict:
    """Pure mapper: LiteLLM/xAI STT JSON → CutScript {words, segments, language}.

    Word timings come only from the `words` array. A payload with no `words`
    does not invent timestamps from the transcript blob.
    """
    if not isinstance(payload, dict):
        raise TypeError("STT payload must be a dict")

    words: list[dict] = []
    for item in payload.get("words") or []:
        if not isinstance(item, dict):
            continue
        mapped = _timed_word(item, offset=offset)
        if mapped is not None:
            words.append(mapped)

    text = str(payload.get("text") or "")
    duration = payload.get("duration")
    language = payload.get("language") or language_fallback or "en"
    return {
        "words": words,
        "segments": build_segments(words, text, None if duration is None else _as_float(duration)),
        "language": language,
        "provider": "grok-stt",
    }
