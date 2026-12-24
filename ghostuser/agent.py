"""The observe -> decide -> act loop."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Protocol

from .checks import SuccessCheck
from .loops import LoopDetector
from .personas import PERSONAS, Persona
from .schema import (
    ELEMENT_ACTIONS,
    Action,
    FailurePoint,
    Observation,
    RunReport,
    Step,
)

MAX_STEPS = 15


class Model(Protocol):
    name: str

    def decide(self, task: str, persona: Persona, page: Observation, history: list[str]) -> Action: ...


class Browser(Protocol):
    def observe(self) -> Observation: ...
    def full_text(self) -> str: ...
    def screenshot(self, path: Path, highlight: int | None = None) -> None: ...
    def act(self, action: Action) -> str: ...
    def take_blocked(self) -> list[str]: ...


def _label(action: Action, page: Observation) -> str:
    """Stable, readable description; element ids change between pages, names do not."""
    if action.action not in ELEMENT_ACTIONS:
        return action.action
    element = page.element(action.element_id)
    target = f'{element.tag} "{element.name}"' if element else f"unknown element {action.element_id}"
    if element and sum((e.tag, e.name) == (element.tag, element.name) for e in page.elements) > 1:
        same = [e.id for e in page.elements if (e.tag, e.name) == (element.tag, element.name)]
        target += f" #{same.index(element.id) + 1}"
    if action.action == "click":
        return f"click {target}"
    suffix = " and press Enter" if action.press_enter else ""
    return f'{action.action} "{action.text}" into {target}{suffix}'


def run_agent(
    *,
    browser: Browser,
    model: Model,
    start_url: str,
    task: str,
    persona_key: str,
    check: SuccessCheck,
    out_dir: Path,
    max_steps: int = MAX_STEPS,
    on_step: Callable[[Step], None] | None = None,
) -> RunReport:
    """Run one session on a browser that is already on the start page.

    Always writes report.json to out_dir and returns the report, including when
    the model or browser fails part-way.
    """
    persona = PERSONAS[persona_key]
    max_steps = max(1, min(max_steps, MAX_STEPS))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report = RunReport(
        url=start_url,
        task=task,
        persona=persona_key,
        expected_text=check.expected_text,
        expected_url=check.expected_url,
        model=model.name,
    )
    try:
        _loop(report, browser, model, task, persona, check, out_dir, max_steps, on_step)
    except Exception as exc:  # keep the evidence gathered so far
        report.outcome = "error"
        report.summary = f"{type(exc).__name__}: {exc}"
    finally:
        _finish(report, browser, out_dir)
    return report


def _loop(report, browser, model, task, persona, check, out_dir, max_steps, on_step) -> None:
    def fail(kind: str, detail: str, source: str = "code") -> None:
        number = report.steps[-1].number if report.steps else 0
        report.failures.append(FailurePoint(number, kind, detail, source))

    def stop(outcome: str, summary: str) -> None:
        report.outcome, report.summary = outcome, summary

    page = browser.observe()
    blocked = browser.take_blocked()
    if blocked:
        fail("blocked_navigation", blocked[0])
        return stop("blocked", f"The start page tried to open {blocked[0]}, which is not allowed.")
    if check.passed(page.url, browser.full_text()):
        return stop("invalid_check", "Choose a text or URL that appears only after the task is done.")

    loops = LoopDetector()
    history: list[str] = []
    stuck = 0

    for number in range(1, max_steps + 1):
        action = model.decide(task, persona, page, history)
        label = _label(action, page)
        step = Step(number, page.url, label, action.reason, action.confusion, screenshot=f"step_{number:02d}.png")
        report.steps.append(step)
        highlight = action.element_id if action.action in ELEMENT_ACTIONS else None
        browser.screenshot(out_dir / step.screenshot, highlight)
        if action.confusion:
            fail("confusion", action.confusion, source="agent")

        def record() -> None:
            history.append(f"{number}. on {step.url}: {label} -> {step.result}")
            if on_step:
                on_step(step)

        if action.action == "give_up":
            step.result = "gave up"
            record()
            fail("gave_up", action.reason or "no reason given")
            return stop("gave_up", f"Gave up at step {number}: {action.reason}")

        if action.action == "done":
            # The page may have finished loading while the model was thinking: look again.
            if check.passed(browser.observe().url, browser.full_text()):
                step.result = "claimed done, and the success check passed"
                record()
                return stop("success", f"Completed in {number} step(s).")
            step.ok, step.result = False, "claimed done, but the success check did not pass"
            record()
            fail("false_claim", step.result)
            return stop("false_claim", f"At step {number} the agent believed it had finished. It had not.")

        if loops.record(page.signature(), label):
            step.ok, step.result = False, "not executed: same action on the same page for the 3rd time"
            record()
            fail("loop", f"Repeated '{label}' on {page.url}")
            return stop("loop", f"Stuck in a loop at step {number} on {page.url}.")

        before = page.signature()
        error = ""
        if action.action in ELEMENT_ACTIONS and page.element(action.element_id) is None:
            error = f"there is no element with id {action.element_id}"
        else:
            try:
                step.result = browser.act(action)
            except Exception as exc:
                error = str(exc).splitlines()[0]

        page = browser.observe()
        blocked = browser.take_blocked()
        if blocked:
            step.ok, step.result = False, f"blocked navigation to {blocked[0]}"
            record()
            fail("blocked_navigation", blocked[0])
            return stop("blocked", f"Step {number} tried to open {blocked[0]}, which is not allowed.")

        if error:
            step.ok, step.result = False, f"action failed: {error}"
            fail("action_failed", f"{label}: {error}")
        elif page.signature() == before:
            step.ok, step.result = False, "nothing visibly changed"
            fail("no_effect", f"'{label}' had no visible effect")

        if check.passed(page.url, browser.full_text()):
            step.ok = True
            step.result = step.result or "done"
            record()
            return stop("success", f"Completed in {number} step(s).")

        record()
        stuck = 0 if step.ok else stuck + 1
        if stuck >= persona.patience:
            fail("gave_up", f"{stuck} actions in a row got nowhere")
            return stop("gave_up", f"Ran out of patience at step {number} on {page.url}.")

    fail("max_steps", f"Not finished after {max_steps} steps")
    stop("max_steps", f"Still not finished after {max_steps} steps. Last page: {page.url}")


def _finish(report: RunReport, browser: Browser, out_dir: Path) -> None:
    try:
        report.final_url = browser.observe().url
        browser.screenshot(out_dir / "final.png")
        report.final_screenshot = "final.png"
    except Exception:
        pass  # the browser may be the thing that failed
    (out_dir / "report.json").write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")


def load_report(out_dir: Path) -> RunReport:
    data = json.loads((Path(out_dir) / "report.json").read_text(encoding="utf-8"))
    data["steps"] = [Step(**s) for s in data["steps"]]
    data["failures"] = [FailurePoint(**f) for f in data["failures"]]
    return RunReport(**data)
