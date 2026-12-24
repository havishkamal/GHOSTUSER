"""Wire the safety check, browser and agent together."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

from .agent import MAX_STEPS, Model, run_agent
from .browser import open_browser
from .checks import SuccessCheck
from .safety import UrlPolicy
from .schema import RunReport, Step


def new_run_dir(persona_key: str, root: str | Path = "runs") -> Path:
    return Path(root) / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{persona_key}"


def run_session(
    *,
    url: str,
    task: str,
    persona_key: str,
    check: SuccessCheck,
    model: Model,
    out_dir: Path,
    confirmed_urls: tuple[str, ...] | list[str] = (),
    headed: bool = False,
    max_steps: int = MAX_STEPS,
    on_step: Callable[[Step], None] | None = None,
) -> RunReport:
    policy = UrlPolicy(confirmed_urls)
    policy.require(url)  # before a browser is even started
    with open_browser(policy, headed=headed) as browser:
        browser.goto(url)
        return run_agent(
            browser=browser, model=model, start_url=url, task=task, persona_key=persona_key,
            check=check, out_dir=out_dir, max_steps=max_steps, on_step=on_step,
        )
