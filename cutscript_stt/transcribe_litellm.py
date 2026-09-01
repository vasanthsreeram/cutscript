"""LiteLLM grok-stt client for CutScript.

Calls https://llm.lintware.com/v1/audio/transcriptions (model grok-stt).
Chunks long media so the 25–80MB / 120s gateway limits are not the only path.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    from services.stt_map import map_stt_response, merge_results, offset_result
except ImportError:  # local package / unit tests
    from stt_map import map_stt_response, merge_results, offset_result

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://llm.lintware.com/v1"
DEFAULT_MODEL = "grok-stt"
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}
# Keep each request well under the STT bridge timeout and size cap.
CHUNK_SECONDS = 90.0
HTTP_TIMEOUT = 180
MAX_SINGLE_SECONDS = 90.0


def _api_key(api_key: Optional[str] = None) -> str:
    if api_key:
        return api_key
    for name in ("LITELLM_API_KEY", "LINTWARE_API_KEY", "CUTSCRIPT_STT_KEY"):
        value = os.environ.get(name)
        if value:
            return value
    here = Path(__file__).resolve().parent
    for path in (
        here / ".secrets" / "litellm_key",
        here.parent / ".secrets" / "litellm_key",
        here.parent / "backend" / ".secrets" / "litellm_key",
        Path.home() / ".openclaw/workspace-personal-brand/cutscript/backend/.secrets/litellm_key",
    ):
        if path.is_file():
            text = path.read_text().strip()
            if text:
                return text
    raise ValueError(
        "LiteLLM API key required. Set LITELLM_API_KEY or write backend/.secrets/litellm_key"
    )


def _base_url(base_url: Optional[str] = None) -> str:
    raw = (base_url or os.environ.get("LITELLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    if raw.endswith("/audio/transcriptions"):
        return raw[: -len("/audio/transcriptions")]
    return raw


def _model(model: Optional[str] = None) -> str:
    return model or os.environ.get("LITELLM_STT_MODEL") or DEFAULT_MODEL


def _tool(name: str) -> str:
    """Resolve ffmpeg/ffprobe even when LaunchAgent PATH lacks Homebrew."""
    found = shutil.which(name)
    if found:
        return found
    for candidate in (
        Path("/opt/homebrew/bin") / name,
        Path("/usr/local/bin") / name,
        Path("/usr/bin") / name,
    ):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise FileNotFoundError(f"{name} is not installed (need ffmpeg/ffprobe for extract/chunk)")


def media_duration_seconds(path: Path) -> float:
    proc = subprocess.run(
        [
            _tool("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(proc.stdout.strip())


def extract_audio_chunk(src: Path, dest: Path, start: float, duration: float) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        _tool("ffmpeg"),
        "-y",
        "-ss",
        f"{start:.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(src),
        "-map_chapters",
        "-1",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg extract failed: {proc.stderr[-800:]}")


def _multipart(fields: list[tuple[str, str]], file_field: str, filename: str, data: bytes, mime: str) -> tuple[bytes, str]:
    boundary = "----CutScriptLiteLLM7MA4"
    parts: list[bytes] = []
    for name, value in fields:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode()
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode()
    )
    body = b"".join(parts) + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def transcribe_audio_bytes(
    filename: str,
    data: bytes,
    *,
    language: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
    offset: float = 0.0,
) -> dict:
    """POST one audio blob to LiteLLM grok-stt and map the JSON through stt_map."""
    fields = [
        ("model", _model(model)),
        ("response_format", "verbose_json"),
        ("timestamp_granularities[]", "word"),
    ]
    if language:
        fields.append(("language", language))
    body, content_type = _multipart(fields, "file", filename, data, "audio/wav")
    url = f"{_base_url(base_url)}/audio/transcriptions"
    req = Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {_api_key(api_key)}",
            "Content-Type": content_type,
            "User-Agent": "cutscript-litellm-stt/1.0",
        },
    )
    last_err: Exception | None = None
    raw = ""
    status = 0
    for attempt in range(4):
        try:
            with urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                raw = resp.read().decode("utf-8", "replace")
                status = resp.status
            last_err = None
            break
        except HTTPError as exc:
            err_body = exc.read().decode("utf-8", "replace")[:800]
            last_err = RuntimeError(f"LiteLLM STT HTTP {exc.code}: {err_body}")
            if exc.code not in (429, 500, 502, 503) or attempt == 3:
                raise last_err from exc
            time.sleep(2 ** attempt)
            req = Request(
                url,
                data=body,
                method="POST",
                headers={
                    "Authorization": f"Bearer {_api_key(api_key)}",
                    "Content-Type": content_type,
                    "User-Agent": "cutscript-litellm-stt/1.0",
                },
            )
        except URLError as exc:
            last_err = RuntimeError(f"LiteLLM STT request failed: {exc}")
            if attempt == 3:
                raise last_err from exc
            time.sleep(2 ** attempt)
            req = Request(
                url,
                data=body,
                method="POST",
                headers={
                    "Authorization": f"Bearer {_api_key(api_key)}",
                    "Content-Type": content_type,
                    "User-Agent": "cutscript-litellm-stt/1.0",
                },
            )
    if last_err:
        raise last_err

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"LiteLLM STT non-JSON ({status}): {raw[:300]}") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("LiteLLM STT returned a non-object")
    if payload.get("error"):
        raise RuntimeError(f"LiteLLM STT error: {payload['error']}")

    mapped = map_stt_response(payload, language_fallback=language, offset=0.0)
    if offset:
        mapped = offset_result(mapped, offset)
    return mapped


def transcribe_file(
    file_path: str | Path,
    *,
    language: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
    chunk_seconds: float = CHUNK_SECONDS,
    max_single_seconds: float = MAX_SINGLE_SECONDS,
) -> dict:
    """Extract/chunk media and transcribe via LiteLLM grok-stt."""
    src = Path(file_path)
    if not src.is_file():
        raise FileNotFoundError(f"File not found: {src}")

    duration = media_duration_seconds(src)
    logger.info("transcribe_file provider=grok-stt path=%s duration=%.2fs", src, duration)

    starts: list[float]
    if duration <= max_single_seconds:
        starts = [0.0]
        lengths = [duration]
    else:
        starts = []
        lengths = []
        t = 0.0
        while t < duration - 0.05:
            starts.append(t)
            lengths.append(min(chunk_seconds, duration - t))
            t += chunk_seconds

    progress_path = src.with_suffix(src.suffix + ".stt-progress.json")
    parts_by_start: dict[float, dict] = {}
    if progress_path.is_file():
        try:
            saved = json.loads(progress_path.read_text())
            if saved.get("path") == str(src) and abs(float(saved.get("duration") or 0) - duration) < 0.5:
                for item in saved.get("chunks") or []:
                    if isinstance(item, dict) and isinstance(item.get("result"), dict):
                        parts_by_start[float(item["start"])] = item["result"]
                logger.info("resuming STT progress: %s chunks", len(parts_by_start))
        except Exception as exc:
            logger.warning("could not resume progress file: %s", exc)
            parts_by_start = {}

    def _write_progress() -> None:
        payload = {
            "path": str(src),
            "duration": duration,
            "chunks": [
                {"start": start, "result": parts_by_start[start]}
                for start in sorted(parts_by_start)
            ],
        }
        progress_path.write_text(json.dumps(payload))

    with tempfile.TemporaryDirectory(prefix="cutscript-stt-") as tmp:
        tmp_path = Path(tmp)
        for i, (start, length) in enumerate(zip(starts, lengths)):
            if start in parts_by_start:
                logger.info("skip cached chunk %s start=%.2f", i, start)
                continue
            wav = tmp_path / f"chunk-{i:04d}.wav"
            extract_audio_chunk(src, wav, start, length)
            mapped = transcribe_audio_bytes(
                wav.name,
                wav.read_bytes(),
                language=language,
                api_key=api_key,
                base_url=base_url,
                model=model,
                offset=start,
            )
            logger.info(
                "chunk %s/%s start=%.2f words=%s",
                i + 1,
                len(starts),
                start,
                len(mapped.get("words") or []),
            )
            parts_by_start[start] = mapped
            _write_progress()

    ordered = [parts_by_start[s] for s in starts if s in parts_by_start]
    result = merge_results(ordered, language=language)
    if progress_path.is_file():
        progress_path.unlink(missing_ok=True)
    return result
