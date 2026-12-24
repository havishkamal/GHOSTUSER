import json
from pathlib import Path

import pytest

from fakes import FakeBrowser, ScriptedModel
from ghostuser.agent import MAX_STEPS, load_report, run_agent
from ghostuser.checks import SuccessCheck
from ghostuser.schema import Action

PAGES = {
    "http://localhost/": ("Home", {"Next": "http://localhost/two", "Dud": None, "Broken": "BOOM",
                                   "Away": "BLOCK:https://evil.example/", "Also dud": None,
                                   "Third dud": None, "Fourth dud": None}),
    "http://localhost/two": ("Page two", {"Finish": "http://localhost/done", "Home": "http://localhost/"}),
    "http://localhost/done": ("All finished", {}),
}


def run(tmp_path, script, persona="first_timer", check=None, **kwargs):
    model = script if isinstance(script, ScriptedModel) else ScriptedModel(script)
    return run_agent(
        browser=FakeBrowser(PAGES, "http://localhost/"), model=model, start_url="http://localhost/",
        task="finish", persona_key=persona, check=check or SuccessCheck("All finished"),
        out_dir=tmp_path, **kwargs,
    )


def test_success_has_a_screenshot_per_step_and_saves_report(tmp_path):
    report = run(tmp_path, [("click", "Next"), ("click", "Finish")])
    assert report.succeeded and len(report.steps) == 2 and not report.failures
    assert all((tmp_path / s.screenshot).exists() for s in report.steps)
    assert (tmp_path / "final.png").exists()
    assert load_report(tmp_path) == report


def test_agents_claim_is_not_trusted(tmp_path):
    report = run(tmp_path, [("click", "Next"), "done"])
    assert report.outcome == "false_claim"
    assert report.failures[-1].step == 2


def test_check_already_true_is_rejected_before_calling_the_model(tmp_path):
    model = ScriptedModel([])
    report = run(tmp_path, model, check=SuccessCheck("Home"))
    assert report.outcome == "invalid_check" and not model.histories


def test_loop_is_stopped_on_third_repeat(tmp_path):
    script = [("click", "Next"), ("click", "Home")] * 3
    report = run(tmp_path, script)
    assert report.outcome == "loop" and len(report.steps) == 5


@pytest.mark.parametrize("persona,expected_steps", [("in_a_hurry", 2), ("first_timer", 4)])
def test_patience_depends_on_persona(tmp_path, persona, expected_steps):
    script = [("click", n) for n in ("Dud", "Also dud", "Third dud", "Fourth dud")]
    report = run(tmp_path, script, persona=persona)
    assert report.outcome == "gave_up" and len(report.steps) == expected_steps
    assert [f.kind for f in report.failures].count("no_effect") == expected_steps


def test_step_limit_cannot_exceed_15(tmp_path):
    script = [Action(action="scroll_down")] * 40

    class Moving(FakeBrowser):
        count = 0

        def act(self, action):
            self.count += 1
            self.pages = {self.url: (f"row {self.count}", {})}
            return "done"

    report = run_agent(
        browser=Moving({"http://localhost/": ("row 0", {})}, "http://localhost/"),
        model=ScriptedModel(script), start_url="http://localhost/", task="t",
        persona_key="first_timer", check=SuccessCheck("never"), out_dir=tmp_path, max_steps=99,
    )
    assert report.outcome == "max_steps" and len(report.steps) == MAX_STEPS == 15


def test_failed_action_is_recorded_and_agent_continues(tmp_path):
    model = ScriptedModel([("click", "Broken"), Action(action="click", element_id=99),
                           ("click", "Next"), ("click", "Finish")])
    report = run(tmp_path, model)
    assert report.succeeded
    assert [f.kind for f in report.failures] == ["action_failed", "action_failed"]
    assert "element is covered" in model.histories[1][0]
    assert "long trace" not in model.histories[1][0]


def test_blocked_navigation_stops_the_run(tmp_path):
    report = run(tmp_path, [("click", "Away")])
    assert report.outcome == "blocked" and "evil.example" in report.summary


def test_give_up_and_confusion_are_reported_with_their_source(tmp_path):
    report = run(tmp_path, [Action(action="give_up", reason="lost", confusion="no idea")])
    assert report.outcome == "gave_up"
    assert [(f.kind, f.source) for f in report.failures] == [("confusion", "agent"), ("gave_up", "code")]


def test_model_failure_still_produces_a_report(tmp_path):
    class Broken:
        name = "broken"

        def decide(self, *args):
            raise RuntimeError("quota exceeded")

    report = run_agent(
        browser=FakeBrowser(PAGES, "http://localhost/"), model=Broken(), start_url="http://localhost/",
        task="t", persona_key="first_timer", check=SuccessCheck("x"), out_dir=tmp_path,
    )
    assert report.outcome == "error" and "quota" in report.summary
    assert json.loads((tmp_path / "report.json").read_text())["outcome"] == "error"


def test_done_rechecks_a_page_that_finished_late(tmp_path):
    class Slow(FakeBrowser):
        def screenshot(self, path, highlight=None):
            super().screenshot(path, highlight)
            if Path(path).name == "step_02.png":  # content arrives while the model is thinking
                self.pages = {**self.pages, self.url: ("All finished", {})}

    report = run_agent(
        browser=Slow(PAGES, "http://localhost/"), model=ScriptedModel([("click", "Next"), "done"]),
        start_url="http://localhost/", task="t", persona_key="first_timer",
        check=SuccessCheck("All finished"), out_dir=tmp_path,
    )
    assert report.outcome == "success"
