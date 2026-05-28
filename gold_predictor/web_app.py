from __future__ import annotations

import argparse
import json
import logging
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from modules.pipeline import run_prediction

ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
REPORT_PATH = ROOT / "data" / "latest_report.md"
CACHE_PATH = ROOT / "data" / "latest_web_payload.json"
REFRESH_INTERVAL_SECONDS = 300
CACHE_SCHEMA_VERSION = "two_week_monte_carlo_v2"

_CACHE_LOCK = threading.Lock()
_CACHE: dict | None = None
_CACHE_TIME = 0.0
_REFRESHING = False


def load_disk_cache() -> dict | None:
    if not CACHE_PATH.is_file():
        return None
    try:
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        if cached.get("schema_version") != CACHE_SCHEMA_VERSION:
            return None
        return cached
    except Exception:
        logging.exception("Failed to read prediction cache")
        return None


def get_cached_payload() -> dict | None:
    global _CACHE, _CACHE_TIME
    with _CACHE_LOCK:
        if _CACHE is not None:
            return _CACHE
    cached = load_disk_cache()
    if cached:
        with _CACHE_LOCK:
            _CACHE = cached
            _CACHE_TIME = CACHE_PATH.stat().st_mtime
    return cached


def refresh_payload() -> None:
    global _CACHE, _CACHE_TIME, _REFRESHING
    with _CACHE_LOCK:
        if _REFRESHING:
            return
        _REFRESHING = True
    try:
        payload = run_prediction(output_path=str(REPORT_PATH))["web"]
        payload["schema_version"] = CACHE_SCHEMA_VERSION
        payload["cache"] = {
            "updated_at": time.time(),
            "mode": "fresh",
        }
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        with _CACHE_LOCK:
            _CACHE = payload
            _CACHE_TIME = time.time()
    except Exception:
        logging.exception("Prediction refresh failed")
    finally:
        with _CACHE_LOCK:
            _REFRESHING = False


def refresh_payload_async() -> None:
    thread = threading.Thread(target=refresh_payload, daemon=True)
    thread.start()


def is_cache_stale() -> bool:
    with _CACHE_LOCK:
        return not _CACHE_TIME or (time.time() - _CACHE_TIME) >= REFRESH_INTERVAL_SECONDS


class GoldPredictorHandler(BaseHTTPRequestHandler):
    """Small standard-library web server for the predictor dashboard."""

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html")
            return
        if parsed.path == "/health":
            self._send_json({"status": "ok", "service": "gold_predictor"})
            return
        if parsed.path == "/api/prediction":
            self._send_prediction()
            return
        if parsed.path == "/report.md":
            self._send_file(REPORT_PATH, content_type="text/markdown; charset=utf-8")
            return
        if parsed.path.startswith("/static/"):
            requested = STATIC_DIR / parsed.path[len("/static/") :]
            self._send_file(requested)
            return
        self.send_error(404, "Not found")

    def log_message(self, format: str, *args: object) -> None:
        logging.getLogger("gold_predictor.web").info(format, *args)

    def _send_prediction(self) -> None:
        try:
            payload = get_cached_payload()
            if payload is None:
                refresh_payload()
                payload = get_cached_payload()
            elif is_cache_stale():
                refresh_payload_async()

            if payload is None:
                raise RuntimeError("Prediction data is not ready.")

            payload = dict(payload)
            payload["served_at"] = time.time()
            payload["cache_status"] = "stale-refreshing" if is_cache_stale() else "fresh"
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception as exc:
            logging.exception("Prediction request failed")
            body = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def _send_json(self, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str | None = None) -> None:
        resolved = path.resolve()
        allowed_roots = (STATIC_DIR.resolve(), ROOT.resolve())
        if not any(str(resolved).startswith(str(root)) for root in allowed_roots) or not resolved.is_file():
            self.send_error(404, "Not found")
            return

        body = resolved.read_bytes()
        guessed_type = content_type or mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
        if guessed_type.startswith("text/") and "charset" not in guessed_type:
            guessed_type += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", guessed_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the gold predictor website.")
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
    parser.add_argument("--verbose", action="store_true", help="Show server and data-source warning logs.")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.ERROR,
        format="%(levelname)s:%(name)s:%(message)s",
    )

    server = ThreadingHTTPServer((args.host, args.port), GoldPredictorHandler)
    if get_cached_payload() is None:
        refresh_payload_async()
    print(f"Gold predictor website running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")


if __name__ == "__main__":
    main()
