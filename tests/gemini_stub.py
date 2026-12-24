"""A local stand-in for the Gemini REST API. It is NOT Gemini: it lets the real
google-genai SDK run end to end without a key or network access.

The "model" clicks through the demo shop by reading element names from the prompt.
"""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SHOP_PRIORITY = [
    ("click", "Proceed without changes"), ("type", "Full name"), ("type", "Email"),
    ("click", "Next"), ("click", "Checkout"), ("click", "Add to basket"), ("click", "View Blue Mug"),
]
VALUES = {"Full name": "Test User", "Email": "test@example.com"}


def shop_brain(prompt: str) -> str:
    listing = prompt.split("<visible_elements>")[1]
    for action, name in SHOP_PRIORITY:
        match = re.search(rf'\[(\d+)\] \w+(?: \([\w-]+\))? "{re.escape(name)}"(.*)', listing)
        if match and not (action == "type" and "value=" in match.group(2)):
            return json.dumps({"action": action, "element_id": int(match.group(1)),
                               "text": VALUES.get(name, ""), "reason": "stub"})
    return json.dumps({"action": "give_up", "reason": "stub found nothing"})


def make_stub(replies: list | None = None):
    """replies: optional list of (status, text) served in order; then shop_brain."""
    queue = list(replies or [])
    requests: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append({"path": self.path, "body": body,
                             "key": self.headers.get("x-goog-api-key")})
            prompt = body["contents"][0]["parts"][0]["text"]
            status, text = queue.pop(0) if queue else (200, shop_brain(prompt))
            payload = (
                {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]},
                                 "finishReason": "STOP"}]}
                if status == 200
                else {"error": {"code": status, "message": text, "status": "ERROR"}}
            )
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler), requests
