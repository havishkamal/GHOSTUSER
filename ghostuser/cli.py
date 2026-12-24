"""Command line entry point. The Streamlit app runs this as a subprocess."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import Error as PlaywrightError

from .agent import MAX_STEPS
from .checks import SuccessCheck
from .gemini import GeminiModel
from .personas import PERSONAS
from .runner import new_run_dir, run_session


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ghostuser", description="Find where users get stuck.")
    parser.add_argument("--url", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--persona", choices=PERSONAS, default="first_timer")
    parser.add_argument("--expect-text", default="")
    parser.add_argument("--expect-url", default="")
    parser.add_argument(
        "--confirm-url", action="append", default=[],
        help="Confirm you may test this site (repeatable). Not needed for localhost.",
    )
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--headed", action="store_true", help="Show the browser window.")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252
        stream.reconfigure(encoding="utf-8", errors="replace")
    load_dotenv(Path(".env"))
    out_dir = args.out or new_run_dir(args.persona)
    try:
        report = run_session(
            url=args.url, task=args.task, persona_key=args.persona,
            check=SuccessCheck(args.expect_text, args.expect_url), model=GeminiModel(),
            out_dir=out_dir, confirmed_urls=args.confirm_url, headed=args.headed,
            max_steps=args.max_steps,
            on_step=lambda step: print("STEP " + json.dumps(asdict(step)), flush=True),
        )
    except (ValueError, RuntimeError, PlaywrightError) as exc:  # e.g. Chromium not installed
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"REPORT {out_dir}")
    print(f"{report.outcome}: {report.summary}")
    return 0 if report.succeeded else 1


if __name__ == "__main__":
    sys.exit(main())
