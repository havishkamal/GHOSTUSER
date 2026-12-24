"""Which sites may the agent visit?

Localhost is always allowed. Every other origin (scheme + host + port) must be
explicitly confirmed by the user. The same rule is applied to the start URL and
to every page navigation made during a run.
"""

from __future__ import annotations

from urllib.parse import urlsplit

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_DEFAULT_PORTS = {"http": 80, "https": 443}


class UnsafeURLError(ValueError):
    """The URL is malformed or has not been allowed."""


def origin_of(url: str) -> tuple[str, str, int]:
    """Return (scheme, host, port) or raise UnsafeURLError."""
    url = url.strip()
    # Browsers read "\" as "/", Python does not. Refuse rather than disagree.
    if "\\" in url or any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise UnsafeURLError("URL contains spaces, control characters or backslashes.")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise UnsafeURLError(f"Malformed URL: {url!r}") from exc
    scheme = parts.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        raise UnsafeURLError(f"Only http and https URLs are allowed, got {url!r}.")
    if parts.username is not None or parts.password is not None:
        raise UnsafeURLError("URLs with a user name or password are not allowed.")
    host = (parts.hostname or "").rstrip(".")
    if not host:
        raise UnsafeURLError(f"URL has no host: {url!r}")
    return scheme, host, port if port is not None else _DEFAULT_PORTS[scheme]


def is_local(url: str) -> bool:
    return origin_of(url)[1] in LOCAL_HOSTS


class UrlPolicy:
    """Localhost plus the origins the user confirmed they may test."""

    def __init__(self, confirmed_urls: tuple[str, ...] | list[str] = ()):
        self._confirmed = {origin_of(u) for u in confirmed_urls}

    def allows(self, url: str) -> bool:
        try:
            origin = origin_of(url)
        except UnsafeURLError:
            return False
        return origin[1] in LOCAL_HOSTS or origin in self._confirmed

    def require(self, url: str) -> None:
        origin_of(url)  # gives a specific message for malformed URLs
        if not self.allows(url):
            raise UnsafeURLError(
                f"{url} is not localhost and has not been confirmed. Only test sites "
                "you own or have permission to test, and confirm the URL first."
            )
