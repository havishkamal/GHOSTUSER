"""Success is decided here, by code, never by the model's own claim."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit


def _squash(text: str) -> str:
    return " ".join(text.split()).casefold()


@dataclass(frozen=True)
class SuccessCheck:
    """Expected visible text and/or expected URL. If both are set, both must match.

    expected_url may be a path ("/order/complete") or a full URL. The path must
    match exactly (a trailing slash is ignored). A query string or #fragment is
    compared only when you include one.
    """

    expected_text: str = ""
    expected_url: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "expected_text", self.expected_text.strip())
        object.__setattr__(self, "expected_url", self.expected_url.strip())
        if not self.expected_text and not self.expected_url:
            raise ValueError("Give an expected text or an expected URL.")
        if self.expected_url and not self.expected_url.startswith(("/", "http://", "https://")):
            raise ValueError("Expected URL must start with '/', 'http://' or 'https://'.")

    def passed(self, url: str, visible_text: str) -> bool:
        if self.expected_text and _squash(self.expected_text) not in _squash(visible_text):
            return False
        return not self.expected_url or self._url_matches(url)

    def _url_matches(self, url: str) -> bool:
        want, got = urlsplit(self.expected_url), urlsplit(url)
        if want.scheme and (want.scheme.lower(), want.netloc.lower()) != (
            got.scheme.lower(),
            got.netloc.lower(),
        ):
            return False
        if (want.path.rstrip("/") or "/") != (got.path.rstrip("/") or "/"):
            return False
        if want.query and want.query != got.query:
            return False
        return not want.fragment or want.fragment == got.fragment
