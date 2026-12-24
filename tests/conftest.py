import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # for `import fakes`

import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from demo_site.server import make_server


@contextmanager
def serving(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="session")
def shop():
    with serving(make_server(0)) as base:
        yield base


@pytest.fixture
def web():
    """Serve custom pages: web({path: (status, headers, html)}) -> (base_url, hits)."""
    contexts = []

    def start(routes):
        hits = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                status, headers, body = routes.get(self.path, (404, {}, "missing"))
                self.send_response(status)
                for key, value in {"Content-Type": "text/html", **headers}.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body.encode())

            do_POST = do_GET

            def log_message(self, *args):
                pass

        context = serving(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        contexts.append(context)
        return context.__enter__(), hits

    yield start
    for context in contexts:
        context.__exit__(None, None, None)


@pytest.fixture
def gemini_stub(monkeypatch):
    """Point the real SDK at a local stub: gemini_stub(replies) -> requests list."""
    from gemini_stub import make_stub

    contexts = []
    for name in ("GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_GENAI_USE_ENTERPRISE",
                 "GEMINI_MODEL", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                 "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")

    def start(replies=None):
        server, requests = make_stub(replies)
        context = serving(server)
        contexts.append(context)
        monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", context.__enter__())
        monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
        return requests

    yield start
    for context in contexts:
        context.__exit__(None, None, None)
