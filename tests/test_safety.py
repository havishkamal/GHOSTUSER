import pytest

from ghostuser.safety import UnsafeURLError, UrlPolicy, is_local


@pytest.mark.parametrize("url", ["http://localhost:8000/", "http://127.0.0.1/x", "http://[::1]:5000"])
def test_localhost_is_always_allowed(url):
    UrlPolicy().require(url)
    assert is_local(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://localhost.evil.com",
        "http://127.0.0.1.nip.io",
        "http://192.168.1.10",
        "http://0.0.0.0:8000",
    ],
)
def test_other_hosts_need_confirmation(url):
    with pytest.raises(UnsafeURLError):
        UrlPolicy().require(url)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://localhost",
        "localhost:8000",
        "http://",
        "http://localhost@evil.com",
        "http://evil.com\\@localhost",
        "http://localhost:99999",
        "http://local host",
    ],
)
def test_bad_urls_are_rejected(url):
    with pytest.raises(UnsafeURLError):
        UrlPolicy().require(url)


def test_confirmation_covers_exactly_one_origin():
    policy = UrlPolicy(["https://shop.example.com/start"])
    assert policy.allows("https://shop.example.com/cart?x=1")
    assert policy.allows("https://SHOP.example.com:443/")
    assert not policy.allows("http://shop.example.com/")
    assert not policy.allows("https://shop.example.com:8443/")
    assert not policy.allows("https://example.com/")
    assert not policy.allows("https://pay.shop.example.com/")
