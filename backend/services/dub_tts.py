"""Client for the Voice Studio TTS service running at dub.lintware.com."""

from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

import requests

DUB_TTS_BASE_URL = "https://dub.lintware.com"
DUB_DEFAULT_PROFILE = "vas_default"


def synthesize_with_dub(
    text: str,
    output_path: Path,
    profile_id: str = DUB_DEFAULT_PROFILE,
    style: Optional[str] = None,
    base_url: Optional[str] = None,
) -> dict:
    service_url = (base_url or DUB_TTS_BASE_URL).rstrip("/")
    response = requests.post(
        f"{service_url}/api/speech/generate",
        data={
            "script": text,
            "profile_id": profile_id or DUB_DEFAULT_PROFILE,
            "emotion": "none",
            "style": "none",
            "prosody_expressive": "none",
            "prosody_speed": "none",
            "prosody_pitch": "none",
            "freeform_tokens": style or "",
            "temperature": "0.55",
            "max_new_tokens": "2048",
            "candidate_count": "1",
            "preset": "custom",
            "use_final_prompt_override": "0",
        },
        timeout=600,
    )
    response.raise_for_status()
    payload = response.json()
    candidates = payload.get("candidates") or []
    candidate = next((item for item in candidates if item.get("success")), candidates[0] if candidates else None)
    if not candidate:
        raise ValueError("Voice Studio TTS did not return a candidate.")
    if not candidate.get("success"):
        raise ValueError(candidate.get("error") or "Voice Studio TTS generation failed.")

    audio_url = candidate.get("mp3_url") or candidate.get("wav_url")
    if not audio_url:
        raise ValueError("Voice Studio TTS candidate did not include an audio URL.")

    audio_response = requests.get(urljoin(f"{service_url}/", audio_url), timeout=300)
    audio_response.raise_for_status()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(audio_response.content)
    return {
        "output_path": str(output_path),
        "provider": "dub",
        "profile_id": profile_id,
        "job_id": payload.get("job_id"),
        "candidate_id": candidate.get("candidate_id"),
        "audio_url": audio_url,
        "format": "mp3" if "mp3" in audio_url else "wav",
    }
