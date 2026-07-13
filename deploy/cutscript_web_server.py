#!/usr/bin/env python3
"""Serve the built CutScript frontend and proxy API calls to FastAPI."""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import http.client
import os
import sys
import urllib.parse

BACKEND_HOST = os.environ.get("CUTSCRIPT_BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = int(os.environ.get("CUTSCRIPT_BACKEND_PORT", "8642"))
FRONTEND_DIST = Path(os.environ.get("CUTSCRIPT_FRONTEND_DIST", "frontend/dist")).resolve()
API_PREFIXES = ("/ai/", "/audio/", "/captions", "/export", "/file", "/health", "/transcribe", "/upload")


class CutScriptHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIST), **kwargs)

    def do_GET(self):
        if self._is_api_path():
            self._proxy()
            return
        requested = FRONTEND_DIST / urllib.parse.urlparse(self.path).path.lstrip("/")
        if requested.is_file():
            super().do_GET()
            return
        self.path = "/index.html"
        super().do_GET()

    def do_HEAD(self):
        if self._is_api_path():
            self._proxy()
            return
        super().do_HEAD()

    def do_POST(self):
        self._proxy()

    def do_OPTIONS(self):
        self._proxy()

    def _is_api_path(self):
        path = urllib.parse.urlparse(self.path).path
        return path.startswith(API_PREFIXES)

    def _proxy(self):
        body = None
        content_length = self.headers.get("Content-Length")
        if content_length:
            body = self.rfile.read(int(content_length))

        headers = {key: value for key, value in self.headers.items() if key.lower() != "host"}
        conn = http.client.HTTPConnection(BACKEND_HOST, BACKEND_PORT, timeout=300)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            self.send_response(resp.status)
            for key, value in resp.getheaders():
                if key.lower() not in {"connection", "transfer-encoding"}:
                    self.send_header(key, value)
            self.end_headers()
            self.wfile.write(data)
        finally:
            conn.close()


if __name__ == "__main__":
    if not FRONTEND_DIST.is_dir():
        sys.exit(f"Frontend build not found: {FRONTEND_DIST}")
    port = int(os.environ.get("PORT", "8789"))
    server = ThreadingHTTPServer(("127.0.0.1", port), CutScriptHandler)
    print(f"Serving CutScript on http://127.0.0.1:{port}", flush=True)
    server.serve_forever()
