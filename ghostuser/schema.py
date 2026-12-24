"""Data passed between the browser, the model, the agent and the report."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

ActionName = Literal["click", "type", "select", "scroll_down", "scroll_up", "back", "done", "give_up"]
ELEMENT_ACTIONS = frozenset({"click", "type", "select"})


class Action(BaseModel):
    """One step chosen by the model."""

    action: ActionName
    element_id: int | None = None
    text: str = Field(default="", max_length=500)
    press_enter: bool = False
    reason: str = ""
    confusion: str = ""


@dataclass(frozen=True)
class Element:
    id: int
    tag: str
    kind: str  # input type or ARIA role
    name: str  # what a user would call it
    value: str = ""
    options: tuple[str, ...] = ()

    def describe(self) -> str:
        parts = [f"[{self.id}] {self.tag}"]
        if self.kind:
            parts.append(f"({self.kind})")
        parts.append(f'"{self.name}"' if self.name else "(no visible label)")
        if self.value:
            parts.append(f'value="{self.value}"')
        if self.options:
            parts.append(f"options={list(self.options)}")
        return " ".join(parts)


@dataclass(frozen=True)
class Observation:
    url: str
    title: str
    text: str
    elements: tuple[Element, ...]
    can_scroll_down: bool = False
    can_scroll_up: bool = False
    scroll_y: int = 0

    def element(self, element_id: int | None) -> Element | None:
        return next((e for e in self.elements if e.id == element_id), None)

    def signature(self) -> str:
        """Identifies a page state. Includes field values so typing counts as change."""
        body = "|".join(f"{e.tag}:{e.name}:{e.value}" for e in self.elements)
        return f"{self.url}#{self.scroll_y}#{hash((self.text, body))}"


@dataclass
class Step:
    number: int
    url: str
    action: str  # human-readable
    reason: str = ""
    confusion: str = ""
    result: str = ""
    ok: bool = True
    screenshot: str = ""  # file name inside the run folder


@dataclass
class FailurePoint:
    step: int
    kind: str
    detail: str
    source: str = "code"  # "code" = measured, "agent" = the model's opinion


OUTCOMES = {
    "success": "Success: the expected text/URL was found",
    "false_claim": "Failed: the agent claimed success but the check did not pass",
    "gave_up": "Failed: the user gave up",
    "loop": "Failed: the agent was going in circles",
    "max_steps": "Failed: step limit reached",
    "blocked": "Stopped: the site tried to leave the allowed URLs",
    "invalid_check": "Not run: the success condition was already true on the first page",
    "error": "Error: the run could not be completed (not a verdict on the site)",
}


@dataclass
class RunReport:
    url: str
    task: str
    persona: str
    expected_text: str
    expected_url: str
    outcome: str = "error"
    summary: str = ""
    model: str = ""
    final_url: str = ""
    final_screenshot: str = ""
    steps: list[Step] = field(default_factory=list)
    failures: list[FailurePoint] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return self.outcome == "success"
