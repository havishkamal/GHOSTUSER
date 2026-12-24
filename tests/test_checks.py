import pytest

from ghostuser.checks import SuccessCheck


def test_text_ignores_case_and_whitespace():
    assert SuccessCheck("Order  Confirmed").passed("http://x/", "your\norder confirmed!")
    assert not SuccessCheck("Order confirmed").passed("http://x/", "order pending")


@pytest.mark.parametrize(
    "expected,url,result",
    [
        ("/done", "http://localhost/done", True),
        ("/done", "http://localhost/done/?id=3", True),
        ("/done", "http://localhost/not-done", False),
        ("/done", "http://localhost/done-later", False),
        ("/done", "http://localhost/login?next=/done", False),
        ("/done?ok=1", "http://localhost/done?ok=0", False),
        ("http://localhost:8000/done", "http://localhost:8000/done", True),
        ("http://localhost:8000/done", "http://localhost:9000/done", False),
        ("/#/thanks", "http://localhost/#/thanks", True),
        ("/#/thanks", "http://localhost/#/cart", False),
    ],
)
def test_url_matching(expected, url, result):
    assert SuccessCheck(expected_url=expected).passed(url, "") is result


def test_both_conditions_must_hold():
    check = SuccessCheck("Thanks", "/done")
    assert check.passed("http://localhost/done", "Thanks")
    assert not check.passed("http://localhost/done", "Error")
    assert not check.passed("http://localhost/cart", "Thanks")


@pytest.mark.parametrize("text,url", [("", ""), ("   ", ""), ("", "done")])
def test_unusable_conditions_are_rejected(text, url):
    with pytest.raises(ValueError):
        SuccessCheck(text, url)
