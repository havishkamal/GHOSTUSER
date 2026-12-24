"""Real Chromium against local servers."""

import socket

import pytest

from ghostuser.browser import open_browser
from ghostuser.safety import UnsafeURLError, UrlPolicy
from ghostuser.schema import Action


@pytest.fixture
def browser():
    with open_browser(UrlPolicy()) as session:
        yield session


def named(page, name):
    return next(e for e in page.elements if e.name == name)


def outside(base):
    """A second server reached by an address that is NOT in the allow list."""
    port = base.rsplit(":", 1)[1]
    return f"http://127.0.0.2:{port}"


def test_only_what_a_user_can_see_is_listed(browser, web):
    base, _ = web({"/": (200, {}, """
      <button>Seen</button>
      <button style="display:none">Gone</button>
      <button style="visibility:hidden">Invisible</button>
      <button style="opacity:0">Transparent</button>
      <button disabled>Disabled</button>
      <div style="position:relative"><button>Covered</button>
        <div style="position:absolute;inset:0;background:#000"></div></div>
      <label>Email <input type="email"></label>
      <input type="password" placeholder="Secret" value="hunter2">
      <select aria-label="Size"><option>S</option><option>M</option></select>
      <div style="height:2000px"></div><button>Far below</button>""")})
    browser.goto(base + "/")
    page = browser.observe()
    assert [e.name for e in page.elements] == ["Seen", "Email", "Secret", "Size"]
    assert named(page, "Secret").value == "********"
    assert named(page, "Size").options == ("S", "M")
    assert page.can_scroll_down and not page.can_scroll_up

    browser.act(Action(action="scroll_down"))
    browser.act(Action(action="scroll_down"))
    browser.act(Action(action="scroll_down"))
    assert "Far below" in [e.name for e in browser.observe().elements]


def test_type_select_and_screenshot(browser, web, tmp_path):
    base, _ = web({"/": (200, {}, """<input aria-label="Name">
      <select aria-label="Size"><option>S</option><option>M</option></select>""")})
    browser.goto(base + "/")
    page = browser.observe()
    browser.act(Action(action="type", element_id=named(page, "Name").id, text="Ada"))
    browser.act(Action(action="select", element_id=named(page, "Size").id, text="M"))
    after = browser.observe()
    assert (named(after, "Name").value, named(after, "Size").value) == ("Ada", "M")
    assert after.signature() != page.signature()
    browser.screenshot(tmp_path / "shot.png", highlight=1)
    assert (tmp_path / "shot.png").read_bytes().startswith(b"\x89PNG")


def test_back_on_first_page_is_an_error(browser, shop):
    browser.goto(shop + "/")
    with pytest.raises(RuntimeError, match="no previous page"):
        browser.act(Action(action="back"))
    assert browser.observe().url == shop + "/"


def test_post_redirect_and_back_work_through_the_guard(browser, shop):
    browser.goto(shop + "/review?name=A&email=a%40b.co")
    page = browser.observe()
    browser.act(Action(action="click", element_id=named(page, "Proceed without changes").id))
    assert browser.observe().url == shop + "/order/complete"
    assert "Order confirmed" in browser.full_text()
    browser.act(Action(action="back"))
    assert "/review" in browser.observe().url


def test_cookies_set_on_a_redirect_survive(browser, web):
    base, _ = web({
        "/login": (302, {"Location": "/home", "Set-Cookie": "who=ghost; Path=/"}, ""),
        "/home": (200, {}, "<p id=c></p><script>c.textContent=document.cookie</script>"),
    })
    browser.goto(base + "/login")
    assert "who=ghost" in browser.full_text()


@pytest.mark.parametrize("how", ["link", "redirect", "script"])
def test_leaving_the_allowed_sites_is_blocked_before_any_request(browser, web, how):
    # 127.0.0.2 is loopback but deliberately NOT on the allow list.
    try:
        probe = socket.socket()
        probe.bind(("127.0.0.2", 0))
        probe.close()
    except OSError:
        pytest.skip("this OS has no 127.0.0.2 loopback address")
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from conftest import serving

    hits = []

    class Outside(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    with serving(ThreadingHTTPServer(("127.0.0.2", 0), Outside)) as other:
        target = outside(other) + "/secret"
        html = {
            "link": f'<a href="{target}">Go</a>',
            "redirect": '<a href="/hop">Go</a>',
            "script": f"<button onclick=\"location.href='{target}'\">Go</button>",
        }[how]
        base, _ = web({"/": (200, {}, html), "/hop": (302, {"Location": target}, "")})
        browser.goto(base + "/")
        browser.observe()  # assigns element ids, as the agent loop does
        browser.act(Action(action="click", element_id=1))
        assert browser.take_blocked() == [target]
        assert hits == []
        assert browser.observe().url == base + "/"


def test_unconfirmed_start_url_is_refused(browser):
    with pytest.raises(UnsafeURLError):
        browser.goto("https://example.com/")


def test_http_error_on_start_page_is_reported(browser, shop):
    with pytest.raises(RuntimeError, match="HTTP 404"):
        browser.goto(shop + "/nope")


def test_dialogs_are_accepted_and_shown_to_the_agent(browser, web):
    base, _ = web({"/": (200, {}, "<button onclick=\"alert('Out of stock')\">Buy</button>")})
    browser.goto(base + "/")
    browser.observe()
    browser.act(Action(action="click", element_id=1))
    assert "Out of stock" in browser.observe().text


def test_new_tab_is_followed(browser, web):
    base, _ = web({"/": (200, {}, '<a href="/next" target="_blank">Open</a>'),
                   "/next": (200, {}, "<p>Second tab</p>")})
    browser.goto(base + "/")
    browser.observe()
    browser.act(Action(action="click", element_id=1))
    assert browser.observe().url == base + "/next"


@pytest.mark.parametrize("markup", [
    '<a href="https://example.com/" target="_blank">Open</a>',
    "<button onclick=\"window.open('https://example.com/')\">Open</button>",
])
def test_new_tab_to_a_disallowed_site_is_blocked(browser, web, markup):
    base, _ = web({"/": (200, {}, markup)})
    browser.goto(base + "/")
    browser.observe()
    browser.act(Action(action="click", element_id=1))
    assert browser.take_blocked() == ["https://example.com/"]
