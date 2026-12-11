"""Minimal web UI for the Milestone 3 search system.

Thin front end over the evaluated retrieval modules: ``basic`` and
``improved`` use ``milestone2/queries.py``; the M3 setups (``semantics``,
``negation``, ``direction``, ``everything``) use ``milestone3/queries.py``.
It never writes results/qrels files and exposes no retrieval parameters.

Usage:
    python milestone3/app.py [port]
"""

import base64
import importlib.util
import os
import sys
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import queries  # noqa: E402  Milestone 3 semantic retrieval
import web  # noqa: E402  HTML rendering

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)

_m2_spec = importlib.util.spec_from_file_location(
    "milestone2_queries", os.path.join(ROOT, "milestone2", "queries.py")
)
m2queries = importlib.util.module_from_spec(_m2_spec)
_m2_spec.loader.exec_module(m2queries)  # Milestone 2 lexical baselines

SEARCHES = {
    "basic": lambda q: m2queries.search(q, "basic"),
    "improved": lambda q: m2queries.search(q, "improved"),
    "semantics": lambda q: queries.search(q, "semantics"),
    "negation": lambda q: queries.search(q, "negation"),
    "direction": lambda q: queries.search(q, "direction"),
    "everything": lambda q: queries.search(q, "everything"),
}

SETUP_INFO = (
    ("basic", "Basic", "BM25 over review text"),
    ("improved", "Improved", "phrase match with slop 3"),
    ("semantics", "Semantics", "dense kNN + lexical rerank"),
    ("negation", "Negation", "negation-aware ranking"),
    ("direction", "Direction", "direction of comparison analyzer"),
    ("everything", "Everything", "negation + direction ranking"),
)
DEFAULT_SETUP = "semantics"

CHUNK_GROUPING = (
    ("sum", "Sums scores of review chunks"),
    ("max", "Considers the best chunk"),
)
DEFAULT_CHUNK_GROUPING = "sum"
CHUNKED_SETUPS = {"semantics", "negation", "direction", "everything"}

STATIC_FILES = {
    "/static/style.css": ("style.css", "text/css; charset=utf-8"),
    "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
}

# A transparent 1x1 PNG. Browsers cache favicons per origin and keep showing the
# old one after its file is deleted, so explicit blank icons replace the cache.
BLANK_ICON = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR4"
    "nGNgAAIAAAUAAXpeqz8AAAAASUVORK5CYII="
)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/health":
            self.send_response(204)
            self.end_headers()
            return
        if parsed.path == "/favicon.ico":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(BLANK_ICON)))
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.end_headers()
            self.wfile.write(BLANK_ICON)
            return
        if parsed.path in STATIC_FILES:
            self.serve_static(*STATIC_FILES[parsed.path])
            return
        if parsed.path != "/":
            self.send_error(404)
            return

        params = parse_qs(parsed.query)
        q = params.get("q", [""])[0].strip()
        setup = params.get("setup", [DEFAULT_SETUP])[0]
        if setup not in SEARCHES:
            setup = DEFAULT_SETUP
        chunk_grouping = params.get(
            "chunk_grouping", [DEFAULT_CHUNK_GROUPING]
        )[0]
        if chunk_grouping not in {name for name, _ in CHUNK_GROUPING}:
            chunk_grouping = DEFAULT_CHUNK_GROUPING

        body, status = self.build_body(q, setup, chunk_grouping)
        page = web.page(
            q, SETUP_INFO, setup, CHUNK_GROUPING, chunk_grouping,
            setup in CHUNKED_SETUPS, body,
        )
        data = page.encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def build_body(self, q, setup, chunk_grouping):
        if not q:
            return web.empty_state(), 200

        started = time.perf_counter()
        try:
            if setup in CHUNKED_SETUPS:
                docs = queries.search(q, setup, chunk_grouping=chunk_grouping)
            else:
                docs = SEARCHES[setup](q)
        except SystemExit as e:
            return web.error(f"Solr error: {e}"), 502
        except urllib.error.URLError as e:
            reason = getattr(e, "reason", e)
            return (
                web.error(
                    f"Could not reach Solr at http://localhost:8983 ({reason})."
                ),
                502,
            )
        except Exception as e:  # noqa: BLE001 - surface the message in the UI
            return web.error(f"{type(e).__name__}: {e}"), 500

        elapsed_ms = (time.perf_counter() - started) * 1000
        if not docs:
            return web.no_results(q), 200
        return web.results(
            docs, q, setup,
            chunk_grouping if setup in CHUNKED_SETUPS else None,
            elapsed_ms,
        ), 200

    def serve_static(self, filename, content_type):
        path = os.path.join(BASE, "static", filename)
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    try:
        server = HTTPServer(("127.0.0.1", port), Handler)
    except OSError as e:
        sys.exit(
            f"Port {port} is unavailable ({e.strerror}). "
            f"Stop the other server or pick another port, e.g. "
            f"python milestone3/app.py {port + 1}"
        )
    print(f"Serving on http://127.0.0.1:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
