"""xAI Grok Speech-to-Text and Text-to-Speech helpers."""

import mimetypes
import os
from pathlib import Path
from typing import Optional

import requests

XAI_BASE_URL = "https://api.x.ai/v1"
XAI_DEFAULT_VOICE = "eve"


def _api_key(api_key: Optional[str] = None) -> str:
    resolved_key = api_key or os.environ.get("XAI_API_KEY")
    if not resolved_key:
        raise ValueError("xAI API key is required. Set XAI_API_KEY or provide api_key.")
    return resolved_key


def _base_url(base_url: Optional[str] = None) -> str:
    return (base_url or os.environ.get("XAI_BASE_URL") or XAI_BASE_URL).rstrip("/")


def _word_segments(words: list[dict], text: str, duration: Optional[float]) -> list[dict]:
    if not words:
        return [{
            "id": 0,
            "start": 0,
            "end": round(float(duration or 0), 3),
            "text": text,
            "words": [],
        }]

    segments = []
    current_words = []
    current_text = []
    segment_start = words[0]["start"]

    for word in words:
        current_words.append(word)
        current_text.append(word["word"])
        segment_duration = word["end"] - segment_start
        ends_sentence = word["word"].rstrip().endswith((".", "!", "?"))

        if ends_sentence or segment_duration >= 8:
            segments.append({
                "id": len(segments),
                "start": round(segment_start, 3),
                "end": round(word["end"], 3),
                "text": " ".join(current_text).strip(),
                "words": current_words,
            })
            current_words = []
            current_text = []
            segment_start = word["end"]

    if current_words:
        segments.append({
            "id": len(segments),
            "start": round(current_words[0]["start"], 3),
            "end": round(current_words[-1]["end"], 3),
            "text": " ".join(current_text).strip(),
            "words": current_words,
        })

    return segments


def transcribe_with_xai(
    audio_path: Path,
    language: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    diarize: bool = False,
    filler_words: bool = True,
) -> dict:
    mime_type = mimetypes.guess_type(audio_path.name)[0] or "application/octet-stream"
    data = [("filler_words", str(filler_words).lower())]
    if language:
        data.extend([("language", language), ("format", "true")])
    if diarize:
        data.append(("diarize", "true"))

    with audio_path.open("rb") as audio_file:
        response = requests.post(
            f"{_base_url(base_url)}/stt",
            headers={"Authorization": f"Bearer {_api_key(api_key)}"},
            data=data,
            files={"file": (audio_path.name, audio_file, mime_type)},
            timeout=300,
        )
    response.raise_for_status()
    payload = response.json()

    words = []
    for item in payload.get("words", []):
        word = {
            "word": str(item.get("text") or item.get("word") or "").strip(),
            "start": round(float(item.get("start") or 0), 3),
            "end": round(float(item.get("end") or 0), 3),
            "confidence": float(item.get("confidence") or 1),
        }
        if "speaker" in item:
            word["speaker"] = str(item["speaker"])
        if word["word"]:
            words.append(word)

    text = payload.get("text", "")
    return {
        "words": words,
        "segments": _word_segments(words, text, payload.get("duration")),
        "language": payload.get("language") or language or "auto",
        "provider": "xai-stt",
    }


def synthesize_with_xai(
    text: str,
    output_path: Path,
    voice: str = XAI_DEFAULT_VOICE,
    language: str = "en",
    audio_format: str = "mp3",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> dict:
    codec = audio_format.lower().lstrip(".")
    response = requests.post(
        f"{_base_url(base_url)}/tts",
        headers={
            "Authorization": f"Bearer {_api_key(api_key)}",
            "Content-Type": "application/json",
        },
        json={
            "text": text,
            "voice_id": voice,
            "language": language,
            "output_format": {"codec": codec},
        },
        timeout=300,
    )
    response.raise_for_status()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(response.content)
    return {"output_path": str(output_path), "format": codec, "voice": voice, "provider": "xai-tts"}
