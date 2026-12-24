"""Real browser + demo shop + fake model."""

from fakes import ScriptedModel
from ghostuser.checks import SuccessCheck
from ghostuser.cli import main
from ghostuser.runner import run_session

TO_REVIEW = [
    ("click", "View Blue Mug"), ("click", "Add to basket"), ("click", "Checkout"),
    ("type", "Full name", "Test User"), ("type", "Email", "test@example.com"), ("click", "Next"),
]


def shop_run(shop, tmp_path, script, persona, check=None):
    return run_session(
        url=shop + "/", task="Order the Blue Mug", persona_key=persona,
        check=check or SuccessCheck("Order confirmed", "/order/complete"),
        model=ScriptedModel(script), out_dir=tmp_path,
    )


def test_careful_user_finds_the_quiet_button(shop, tmp_path):
    report = shop_run(shop, tmp_path, TO_REVIEW + [("click", "Proceed without changes")], "first_timer")
    assert report.outcome == "success", report.summary
    assert len(report.steps) == 7 and not report.failures
    assert report.final_url == shop + "/order/complete"
    for step in report.steps:
        assert (tmp_path / step.screenshot).read_bytes().startswith(b"\x89PNG")


def test_hurried_user_is_caught_by_the_confusing_step(shop, tmp_path):
    trap = TO_REVIEW + [("click", "Continue")]
    report = shop_run(shop, tmp_path, trap * 3, "in_a_hurry")
    assert report.outcome == "loop", report.summary
    assert len(report.steps) == 15  # the third lap starts on the last step
    assert report.failures[-1].kind == "loop"


def test_wrong_claim_of_success_on_review_page(shop, tmp_path):
    report = shop_run(shop, tmp_path, TO_REVIEW + ["done"], "in_a_hurry")
    assert report.outcome == "false_claim"
    assert "/review" in report.final_url


def test_submitting_an_empty_form_has_no_effect(shop, tmp_path):
    script = TO_REVIEW[:3] + [("click", "Next"), ("click", "Next"), ("click", "Next")]
    report = shop_run(shop, tmp_path, script, "first_timer")
    assert report.outcome == "loop"
    assert [f.kind for f in report.failures] == ["no_effect", "no_effect", "loop"]


def test_cli_with_real_sdk_and_stub_server(shop, tmp_path, gemini_stub, capsys):
    gemini_stub()
    code = main(["--url", shop + "/", "--task", "Order the Blue Mug",
                 "--expect-text", "Order confirmed", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert out.count("STEP ") == 7 and "success:" in out


def test_cli_refuses_unconfirmed_site(tmp_path, gemini_stub, capsys):
    requests = gemini_stub()
    code = main(["--url", "https://example.com/", "--task", "t", "--expect-text", "x",
                 "--out", str(tmp_path / "run")])
    assert code == 2 and "not been confirmed" in capsys.readouterr().err
    assert not requests and not (tmp_path / "run").exists()
