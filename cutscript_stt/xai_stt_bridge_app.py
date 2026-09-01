#!/usr/bin/env python3
"""OpenAI-compatible STT shim for xAI Grok /v1/stt via LiteLLM (py3.13, no cgi).

Forwards word-level timestamps so grok-stt clients (CutScript) can edit by text.
"""
from __future__ import annotations

import email
import email.policy
import json
import os
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import error, request
from urllib.parse import urlparse

XAI_STT_URL = os.environ.get("XAI_STT_URL", "https://api.x.ai/v1/stt").strip()
XAI_API_KEY = os.environ.get("XAI_API_KEY", "").strip()
BRIDGE_API_KEY = os.environ.get("BRIDGE_API_KEY", "").strip()
HOST = os.environ.get("BRIDGE_HOST", "0.0.0.0")
PORT = int(os.environ.get("BRIDGE_PORT", "8080"))
MAX_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(80 * 1024 * 1024)))
UPSTREAM_TIMEOUT = int(os.environ.get("XAI_STT_TIMEOUT", "180"))


def _json(handler: BaseHTTPRequestHandler, code: int, payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _authorized(handler: BaseHTTPRequestHandler) -> bool:
    if not BRIDGE_API_KEY:
        return True
    auth = handler.headers.get("Authorization", "")
    if auth == f"Bearer {BRIDGE_API_KEY}":
        return True
    if handler.headers.get("api-key") == BRIDGE_API_KEY:
        return True
    if handler.headers.get("x-api-key") == BRIDGE_API_KEY:
        return True
    return False


def _parse_multipart(content_type: str, body: bytes) -> dict:
    """Return {name: (filename|None, bytes)} for multipart/form-data."""
    if "multipart/form-data" not in content_type:
        raise ValueError(f"expected multipart/form-data, got {content_type!r}")
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode()
    msg = email.message_from_bytes(header + body, policy=email.policy.default)
    out: dict = {}
    if not msg.is_multipart():
        raise ValueError("not multipart after parse")
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        cd = part.get("Content-Disposition", "") or ""
        if "form-data" not in cd:
            continue
        name = part.get_param("name", header="content-disposition")
        filename = part.get_param("filename", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            raw = part.get_payload()
            payload = raw.encode("utf-8", "replace") if isinstance(raw, str) else (raw or b"")
        if isinstance(payload, str):
            payload = payload.encode("utf-8", "replace")
        out[str(name)] = (filename, payload)
    return out


def _normalize_words(raw) -> list | None:
    if not isinstance(raw, list):
        return None
    words = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or item.get("word") or "").strip()
        if not text:
            continue
        row = {
            "text": text,
            "word": text,
            "start": item.get("start"),
            "end": item.get("end"),
        }
        if "speaker" in item:
            row["speaker"] = item["speaker"]
        if item.get("confidence") is not None:
            row["confidence"] = item["confidence"]
        words.append(row)
    return words


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        print("[%s] %s" % (self.log_date_time_string(), fmt % args), flush=True)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/health", "/healthz"):
            return _json(self, 200, {"ok": True, "service": "xai-stt-bridge", "forwards_words": True})
        if path == "/v1/models":
            return _json(
                self,
                200,
                {
                    "object": "list",
                    "data": [
                        {"id": "whisper-1", "object": "model", "created": 0, "owned_by": "xai-stt-bridge"},
                        {"id": "grok-stt", "object": "model", "created": 0, "owned_by": "xai-stt-bridge"},
                    ],
                },
            )
        return _json(self, 404, {"error": {"message": "not found", "type": "not_found"}})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path not in ("/v1/audio/transcriptions", "/audio/transcriptions"):
            return _json(self, 404, {"error": {"message": f"unsupported path {path}", "type": "not_found"}})
        if not _authorized(self):
            return _json(self, 401, {"error": {"message": "unauthorized", "type": "auth_error"}})
        if not XAI_API_KEY:
            return _json(self, 500, {"error": {"message": "XAI_API_KEY not configured on bridge", "type": "server_error"}})
        try:
            ctype = self.headers.get("Content-Type", "")
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return _json(self, 400, {"error": {"message": "empty body", "type": "invalid_request"}})
            if length > MAX_BYTES:
                return _json(self, 413, {"error": {"message": "file too large", "type": "invalid_request"}})
            raw_body = self.rfile.read(length)
            fields = _parse_multipart(ctype, raw_body)
            if "file" not in fields:
                return _json(self, 400, {"error": {"message": "missing multipart field 'file'", "type": "invalid_request"}})
            filename, raw = fields["file"]
            filename = filename or "audio.wav"
            if len(raw) > MAX_BYTES:
                return _json(self, 413, {"error": {"message": "file too large", "type": "invalid_request"}})
            language = None
            if "language" in fields:
                language = fields["language"][1].decode("utf-8", "replace").strip() or None
            if not language:
                language = "en"

            boundary = "----LintLabsXaiSttBridge7MA4"
            parts = []
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\n{language}\r\n".encode()
            )
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"format\"\r\n\r\ntrue\r\n".encode()
            )
            lower = str(filename).lower()
            mime = "application/octet-stream"
            for ext, m in [
                (".ogg", "audio/ogg"),
                (".mp3", "audio/mpeg"),
                (".wav", "audio/wav"),
                (".webm", "audio/webm"),
                (".m4a", "audio/mp4"),
            ]:
                if lower.endswith(ext):
                    mime = m
                    break
            parts.append(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                    f"Content-Type: {mime}\r\n\r\n"
                ).encode()
            )
            body = b"".join(parts) + raw + f"\r\n--{boundary}--\r\n".encode()
            req = request.Request(
                XAI_STT_URL,
                data=body,
                method="POST",
                headers={
                    "Authorization": f"Bearer {XAI_API_KEY}",
                    "Content-Type": f"multipart/form-data; boundary={boundary}",
                    "User-Agent": "lintlabs-xai-stt-bridge/1.1",
                },
            )
            try:
                with request.urlopen(req, timeout=UPSTREAM_TIMEOUT) as resp:
                    upstream = resp.read().decode("utf-8", "replace")
            except error.HTTPError as e:
                upstream = e.read().decode("utf-8", "replace")
                return _json(
                    self,
                    502,
                    {
                        "error": {
                            "message": f"xAI STT HTTP {e.code}: {upstream[:500]}",
                            "type": "upstream_error",
                            "code": e.code,
                        }
                    },
                )
            try:
                data = json.loads(upstream)
            except json.JSONDecodeError:
                return _json(
                    self,
                    502,
                    {"error": {"message": f"xAI STT non-json: {upstream[:300]}", "type": "upstream_error"}},
                )
            text = (data.get("text") or "").strip() if isinstance(data, dict) else ""
            out = {"text": text, "task": "transcribe"}
            if isinstance(data, dict):
                if data.get("language"):
                    out["language"] = data["language"]
                if data.get("duration") is not None:
                    out["duration"] = data["duration"]
                words = _normalize_words(data.get("words"))
                if words is not None:
                    out["words"] = words
                if isinstance(data.get("channels"), list):
                    out["channels"] = data["channels"]
            return _json(self, 200, out)
        except Exception as e:
            traceback.print_exc()
            return _json(self, 500, {"error": {"message": str(e), "type": "server_error"}})


def main() -> None:
    if not XAI_API_KEY:
        print("WARN: XAI_API_KEY empty at start", flush=True)
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"xai-stt-bridge listening on {HOST}:{PORT} -> {XAI_STT_URL} max={MAX_BYTES} timeout={UPSTREAM_TIMEOUT}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
