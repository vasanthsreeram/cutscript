"""
Transcription service. Default provider is LiteLLM grok-stt (not local Whisper).
"""

import logging
import os
from pathlib import Path
from typing import Optional

from services.transcribe_litellm import transcribe_file as transcribe_with_litellm

logger = logging.getLogger(__name__)

DEFAULT_PROVIDER = os.environ.get("CUTSCRIPT_STT_PROVIDER", "grok-stt")
LITELLM_PROVIDERS = {"grok-stt", "litellm", "xai-stt"}


def transcribe_audio(
    file_path: str,
    model_name: str = "grok-stt",
    provider: str = DEFAULT_PROVIDER,
    use_gpu: bool = True,
    use_cache: bool = True,
    language: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> dict:
    """
    Transcribe audio/video file and return word-level timestamps.

    Returns:
        dict with keys: words, segments, language
    """
    file_path = Path(file_path)
    if not file_path.is_file():
        raise FileNotFoundError(str(file_path))

    resolved = (provider or DEFAULT_PROVIDER).strip().lower()
    if resolved in {"whisperx", "whisper", "faster-whisper", "local"}:
        raise RuntimeError(
            f"Local Whisper provider {resolved!r} is disabled. Default is LiteLLM grok-stt."
        )

    logger.info("Transcribing with %s (model=%s): %s", resolved, model_name, file_path)
    if resolved not in LITELLM_PROVIDERS:
        logger.warning("Unknown provider %s, using grok-stt", resolved)
        resolved = "grok-stt"

    if use_cache:
        try:
            from utils.cache import load_from_cache, save_to_cache
        except ImportError:
            load_from_cache = save_to_cache = None  # type: ignore
        if load_from_cache:
            cached = load_from_cache(file_path, model_name, f"transcribe_{resolved}")
            if cached:
                logger.info("Using cached transcription")
                return cached
    else:
        save_to_cache = None  # type: ignore

    result = transcribe_with_litellm(
        file_path,
        language=language,
        api_key=api_key,
        base_url=base_url,
        model=model_name if model_name and model_name != "base" else None,
    )

    if use_cache and save_to_cache:
        save_to_cache(file_path, result, model_name, f"transcribe_{resolved}")

    return result
