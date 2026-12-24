"""Playwright wrapper: what the agent can see and do, fenced to allowed URLs."""

from __future__ import annotations

import html
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Route, sync_playwright

from .safety import UrlPolicy
from .schema import Action, Element, Observation

VIEWPORT = {"width": 1280, "height": 800}
ACTION_TIMEOUT_MS = 4000
MAX_ELEMENTS = 60

# Lists what a user could interact with *right now*: on screen, not hidden and
# not covered by something else. Each gets a data-ghost-id used to act on it.
_SNAPSHOT_JS = """
(limit) => {
  document.querySelectorAll('[data-ghost-id]').forEach(e => e.removeAttribute('data-ghost-id'));
  const clean = s => (s || '').replace(/\\s+/g, ' ').trim().slice(0, 100);
  const selector = 'a[href], button, input:not([type=hidden]), select, textarea, summary, ' +
    '[role=button], [role=link], [role=tab], [role=menuitem], [role=checkbox], [onclick]';
  const out = [];
  for (const el of document.querySelectorAll(selector)) {
    if (out.length >= limit) break;
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (r.width < 1 || r.height < 1 || el.disabled) continue;
    if (s.visibility !== 'visible' || Number(s.opacity) < 0.05) continue;
    const left = Math.max(r.left, 0), right = Math.min(r.right, innerWidth);
    const top = Math.max(r.top, 0), bottom = Math.min(r.bottom, innerHeight);
    if (right <= left || bottom <= top) continue;
    const hit = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
    const labels = el.labels ? Array.from(el.labels) : [];
    if (!hit || !(el.contains(hit) || labels.some(l => l.contains(hit)))) continue;

    const tag = el.tagName.toLowerCase();
    const type = tag === 'input' ? el.type : (el.getAttribute('role') || '');
    const labelledBy = (el.getAttribute('aria-labelledby') || '').split(' ')
      .map(id => (document.getElementById(id) || {}).innerText || '').join(' ');
    const img = el.querySelector('img[alt]');
    let name = clean(el.getAttribute('aria-label')) || clean(labelledBy) ||
      clean(labels.map(l => l.innerText).join(' '));
    if (!name && ['submit', 'button', 'reset'].includes(type) && tag === 'input') name = clean(el.value);
    if (!name && !['input', 'select', 'textarea'].includes(tag)) name = clean(el.innerText);
    name = name || clean(el.getAttribute('placeholder')) || clean(img && img.alt) ||
      clean(el.getAttribute('title'));

    let value = '', options = [];
    if (type === 'checkbox' || type === 'radio') value = el.checked ? 'checked' : '';
    else if (type === 'password') value = el.value ? '********' : '';
    else if (tag === 'select') {
      value = clean((el.selectedOptions[0] || {}).text);
      options = Array.from(el.options).slice(0, 20).map(o => clean(o.text));
    } else if ((tag === 'input' && !['submit', 'button', 'reset'].includes(type)) || tag === 'textarea') {
      value = clean(el.value);
    }
    const id = out.length + 1;
    el.setAttribute('data-ghost-id', String(id));
    out.push({id, tag, kind: type, name, value, options});
  }
  const root = document.scrollingElement || document.documentElement;
  return {
    elements: out,
    text: (document.body ? document.body.innerText : '').replace(/\\n\\s*\\n+/g, '\\n').trim(),
    scrollY: Math.round(scrollY),
    canDown: scrollY + innerHeight < root.scrollHeight - 2,
    canUp: scrollY > 2,
  };
}
"""

_REDIRECT_PAGE = (
    '<!doctype html><meta name="ghost-redirect"><meta http-equiv="refresh" content="0;url={}">'
)


class BrowserSession:
    """One isolated browser context. Use through `open_browser`."""

    def __init__(self, context, policy: UrlPolicy):
        self._policy = policy
        self._blocked: list[str] = []
        self._dialogs: list[str] = []
        context.route("**/*", self._guard)
        context.on("page", self._adopt)
        self._context = context
        self.page: Page = context.new_page()

    # -- safety -----------------------------------------------------------
    def _guard(self, route: Route) -> None:
        """Check every page navigation, including each redirect hop."""
        request = route.request
        if not request.is_navigation_request():
            return route.continue_()
        try:
            main_frame = request.frame.parent_frame is None
        except PlaywrightError:
            main_frame = True  # a new tab's first request has no frame yet
        try:
            if not self._policy.allows(request.url):
                return self._block(route, request.url, main_frame)
            # Redirects followed by the browser are not routed again, so follow
            # them one hop at a time and turn each into a new, checked navigation.
            response = route.fetch(max_redirects=0, timeout=20_000)
            location = response.headers.get("location")
            if 300 <= response.status < 400 and location:
                target = urljoin(request.url, location)
                if not self._policy.allows(target):
                    return self._block(route, target, main_frame)
                if response.status in (307, 308) and request.method != "GET":
                    return route.abort()  # would need to resend the body; not supported
                return route.fulfill(
                    status=200,
                    content_type="text/html",
                    body=_REDIRECT_PAGE.format(html.escape(target, quote=True)),
                )
            route.fulfill(response=response)
        except PlaywrightError:
            try:
                route.abort()
            except PlaywrightError:
                pass  # the page closed underneath us

    def _block(self, route: Route, url: str, main_frame: bool) -> None:
        if main_frame:
            self._blocked.append(url)
        route.fulfill(status=204, body="")  # 204 keeps the user on the current page

    def take_blocked(self) -> list[str]:
        out, self._blocked = self._blocked, []
        return out

    # -- page tracking ----------------------------------------------------
    def _adopt(self, page: Page) -> None:
        """Follow new tabs, as a user would."""
        page.on("dialog", self._on_dialog)
        self.page = page

    def _on_dialog(self, dialog) -> None:
        self._dialogs.append(f"{dialog.type}: {dialog.message[:200]}")
        dialog.accept()

    def _current(self) -> Page:
        if self.page.is_closed() and self._context.pages:
            self.page = self._context.pages[-1]
        return self.page

    def _settle(self) -> None:
        page = self._current()
        page.wait_for_timeout(250)
        page = self._current()
        try:
            page.wait_for_load_state("domcontentloaded", timeout=10_000)
            page.wait_for_function(
                "!document.querySelector('meta[name=ghost-redirect]')", timeout=10_000
            )
            page.wait_for_load_state("networkidle", timeout=3_000)
        except PlaywrightError:
            pass  # busy pages never go idle; work with what is there
        # A blocked new tab is left blank: close it and stay where the user was.
        page = self._current()
        if self._blocked and page.url in ("", "about:blank") and len(self._context.pages) > 1:
            page.close()

    def goto(self, url: str) -> None:
        self._policy.require(url)
        try:
            response = self.page.goto(url, wait_until="domcontentloaded", timeout=20_000)
        except PlaywrightError as exc:
            if self._blocked:
                return  # reported by the agent
            raise RuntimeError(f"Could not open {url}: {str(exc).splitlines()[0]}") from exc
        if response is not None and response.status >= 400:
            raise RuntimeError(f"Could not open {url}: HTTP {response.status}")
        self._settle()

    # -- what the agent sees and does --------------------------------------
    def _snapshot(self) -> dict:
        try:
            return self._current().evaluate(_SNAPSHOT_JS, MAX_ELEMENTS)
        except PlaywrightError:  # a navigation replaced the document mid-call
            self._settle()
            return self._current().evaluate(_SNAPSHOT_JS, MAX_ELEMENTS)

    def observe(self) -> Observation:
        data = self._snapshot()
        page = self._current()
        elements = tuple(
            Element(**{**e, "options": tuple(e["options"])}) for e in data["elements"]
        )
        text = data["text"]
        if self._dialogs:
            text = "".join(f"[popup dialog {d}]\n" for d in self._dialogs) + text
            self._dialogs = []
        return Observation(
            page.url, page.title(), text, elements, data["canDown"], data["canUp"], data["scrollY"]
        )

    def full_text(self) -> str:
        return self._current().evaluate("document.body ? document.body.innerText : ''")

    def screenshot(self, path: Path, highlight: int | None = None) -> None:
        page = self._current()
        target = page.locator(f'[data-ghost-id="{highlight}"]') if highlight else None
        if target is not None and target.count():
            target.evaluate("e => { e.dataset.ghostStyle = e.style.outline; e.style.outline = '4px solid #e5007d'; }")
        try:
            page.screenshot(path=str(path))
        finally:
            if target is not None and target.count():
                target.evaluate("e => { e.style.outline = e.dataset.ghostStyle; delete e.dataset.ghostStyle; }")

    def act(self, action: Action) -> str:
        page = self._current()
        target = page.locator(f'[data-ghost-id="{action.element_id}"]')
        if action.action == "click":
            target.click(timeout=ACTION_TIMEOUT_MS)
        elif action.action == "type":
            target.fill(action.text, timeout=ACTION_TIMEOUT_MS)
            if action.press_enter:
                target.press("Enter", timeout=ACTION_TIMEOUT_MS)
        elif action.action == "select":
            target.select_option(label=action.text, timeout=ACTION_TIMEOUT_MS)
        elif action.action in ("scroll_down", "scroll_up"):
            sign = 1 if action.action == "scroll_down" else -1
            page.evaluate("s => window.scrollBy({top: s * innerHeight * 0.8, behavior: 'instant'})", sign)
        elif action.action == "back":
            page.go_back(wait_until="domcontentloaded", timeout=10_000)
            if page.url == "about:blank":
                page.go_forward(wait_until="domcontentloaded", timeout=10_000)
                raise RuntimeError("there is no previous page")
        else:
            raise ValueError(f"cannot perform {action.action!r}")
        self._settle()
        return "done"


@contextmanager
def open_browser(policy: UrlPolicy, headed: bool = False):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not headed)
        try:
            context = browser.new_context(
                viewport=VIEWPORT, accept_downloads=False, service_workers="block"
            )
            yield BrowserSession(context, policy)
        finally:
            browser.close()
