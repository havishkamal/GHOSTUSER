"""A tiny local shop with ONE deliberately confusing step.

The trap is on /review: the big green "Continue" button abandons the order and
returns to the shop. The button that really places it is a small grey link-like
button labelled "Proceed without changes".

Run:  python -m demo_site.server --port 8000
"""

from __future__ import annotations

import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

STYLE = """
body{font-family:system-ui,sans-serif;max-width:640px;margin:32px auto;padding:0 16px;color:#1c2430}
.btn{display:inline-block;background:#157347;color:#fff;border:0;border-radius:8px;
     padding:14px 34px;font-size:18px;text-decoration:none;cursor:pointer}
.quiet{background:none;border:0;color:#8a8f98;font-size:12px;text-decoration:underline;cursor:pointer}
input{display:block;margin:4px 0 14px;padding:8px;width:280px}
.card{border:1px solid #d8dce3;border-radius:10px;padding:16px;margin:12px 0}
"""


def page(title: str, body: str) -> str:
    return (
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{title}</title>"
        f"<style>{STYLE}</style></head><body><h1>{title}</h1>{body}</body></html>"
    )


HOME = page(
    "Mug Shop",
    "<div class='card'><h2>Blue Mug</h2><p>$12</p><a class='btn' href='/product'>View Blue Mug</a></div>"
    "<p><a href='/about'>About us</a></p>",
)
ABOUT = page("About us", "<p>We sell mugs.</p><a href='/'>Back to shop</a>")
PRODUCT = page(
    "Blue Mug",
    "<p>A sturdy 350 ml mug. $12</p><a class='btn' href='/cart'>Add to basket</a>"
    "<p><a href='/'>Back to shop</a></p>",
)
CART = page(
    "Your basket",
    "<p>1 × Blue Mug — $12</p><a class='btn' href='/checkout'>Checkout</a>"
    "<p><a href='/'>Keep shopping</a></p>",
)
CHECKOUT = page(
    "Your details",
    "<form method='get' action='/review'>"
    "<label for='n'>Full name</label><input id='n' name='name' required>"
    "<label for='e'>Email</label><input id='e' name='email' type='email' required>"
    "<button class='btn' type='submit'>Next</button></form>",
)
DONE = page("Thank you", "<p>Order confirmed. Your Blue Mug is on its way.</p><a href='/'>Back to shop</a>")


def review(name: str) -> str:
    return page(
        "Review",
        f"<p>Deliver 1 × Blue Mug to {escape(name) or 'you'}.</p>"
        "<p><a class='btn' href='/'>Continue</a></p>"  # the trap: this leaves checkout
        "<form method='post' action='/order'>"
        "<button class='quiet' type='submit'>Proceed without changes</button></form>",
    )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        pages = {"/": HOME, "/about": ABOUT, "/product": PRODUCT, "/cart": CART,
                 "/checkout": CHECKOUT, "/order/complete": DONE}
        if parts.path == "/review":
            self._send(200, review(parse_qs(parts.query).get("name", [""])[0]))
        elif parts.path in pages:
            self._send(200, pages[parts.path])
        else:
            self._send(404, page("Not found", "<a href='/'>Back to shop</a>"))

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if urlsplit(self.path).path != "/order":
            return self._send(404, page("Not found", ""))
        self.send_response(303)
        self.send_header("Location", "/order/complete")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send(self, status: int, body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:
        pass


def make_server(port: int = 8000) -> ThreadingHTTPServer:
    """Bound to 127.0.0.1 only, so it is never exposed to the network."""
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    server = make_server(parser.parse_args().port)
    print(f"Demo shop on http://127.0.0.1:{server.server_port}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
