"""Test doubles: a model that follows a script and an in-memory browser."""

from __future__ import annotations

from pathlib import Path

from ghostuser.schema import Action, Element, Observation


class ScriptedModel:
    """Picks elements by their visible name, like the real model picks from the list."""

    name = "fake-scripted-model"

    def __init__(self, script: list[tuple | str], repeat_last: bool = False):
        self.script = list(script)
        self.repeat_last = repeat_last
        self.histories: list[list[str]] = []

    def decide(self, task, persona, page, history) -> Action:
        self.histories.append(list(history))
        if not self.script:
            raise AssertionError("fake model ran out of script")
        item = self.script[0] if self.repeat_last and len(self.script) == 1 else self.script.pop(0)
        if isinstance(item, Action):
            return item
        if isinstance(item, str):
            return Action(action=item, reason="scripted")
        kind, name, *text = item
        matches = [e for e in page.elements if e.name == name]
        if not matches:
            raise AssertionError(f"no element {name!r} among {[e.name for e in page.elements]}")
        return Action(action=kind, element_id=matches[0].id, text=text[0] if text else "", reason="scripted")


class FakeBrowser:
    """Pages: {url: (text, {button name: destination url or None})}."""

    def __init__(self, pages: dict, start: str):
        self.pages, self.url = pages, start
        self.blocked: list[str] = []

    def observe(self) -> Observation:
        text, links = self.pages[self.url]
        elements = tuple(Element(i, "button", "", name) for i, name in enumerate(links, 1))
        return Observation(self.url, "fake", text, elements)

    def full_text(self) -> str:
        return self.pages[self.url][0]

    def screenshot(self, path: Path, highlight=None) -> None:
        Path(path).write_bytes(b"fake png")

    def act(self, action: Action) -> str:
        _, links = self.pages[self.url]
        if action.action == "click":
            target = list(links.values())[action.element_id - 1]
            if target == "BOOM":
                raise RuntimeError("element is covered\nlong trace")
            if target and target.startswith("BLOCK:"):
                self.blocked.append(target[6:])
            elif target:
                self.url = target
        return "done"

    def take_blocked(self) -> list[str]:
        out, self.blocked = self.blocked, []
        return out
