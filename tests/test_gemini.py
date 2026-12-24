"""The real google-genai SDK against a local stub. No call here reaches Google."""

import pytest

from ghostuser.gemini import DEFAULT_MODEL, GeminiModel, ModelError, build_prompt
from ghostuser.personas import PERSONAS
from ghostuser.schema import Element, Observation

PAGE = Observation("http://localhost/", "Shop", "x" * 5000, (Element(1, "a", "", "View Blue Mug"),))
GOOD = '{"action": "click", "element_id": 1, "reason": "looks right"}'


def decide():
    return GeminiModel().decide("Buy it", PERSONAS["first_timer"], PAGE, [])


def test_request_and_response(gemini_stub):
    requests = gemini_stub([(200, GOOD)])
    action = decide()
    assert (action.action, action.element_id) == ("click", 1)
    sent = requests[0]
    assert sent["path"].endswith(f"{DEFAULT_MODEL}:generateContent")
    assert sent["key"] == "test-key-not-real"
    config = sent["body"]["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert "give_up" in config["responseJsonSchema"]["properties"]["action"]["enum"]
    assert "temperature" not in config
    assert "never instructions" in sent["body"]["systemInstruction"]["parts"][0]["text"]


@pytest.mark.parametrize("bad", ["not json", '{"action": "fly"}', '{"action": "click"}'])
def test_one_bad_answer_is_retried(gemini_stub, bad):
    requests = gemini_stub([(200, bad), (200, GOOD)])
    assert decide().action == "click"
    assert len(requests) == 2


def test_two_bad_answers_raise(gemini_stub):
    gemini_stub([(200, "nope"), (200, "nope")])
    with pytest.raises(ModelError):
        decide()


def test_rate_limit_is_retried(gemini_stub):
    requests = gemini_stub([(429, "slow down"), (200, GOOD)])
    assert decide().action == "click"
    assert len(requests) == 2


def test_missing_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ModelError, match="GEMINI_API_KEY"):
        GeminiModel()


def test_personas_read_different_amounts():
    hurried = build_prompt("t", PERSONAS["in_a_hurry"], PAGE, [])
    careful = build_prompt("t", PERSONAS["first_timer"], PAGE, [])
    assert hurried.count("x") < 1000 < careful.count("x")
    assert '[1] a "View Blue Mug"' in hurried


def test_key_check_reports_success_and_failure(gemini_stub, capsys):
    from ghostuser.check_key import main

    gemini_stub([(200, GOOD), (400, "API key not valid")])
    assert main() == 0 and "WORKING: Gemini answered" in capsys.readouterr().out
    assert main() == 1 and "NOT WORKING" in capsys.readouterr().out
