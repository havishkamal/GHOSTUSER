"""One real request to Gemini, to confirm the key and model work."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

from .gemini import GeminiModel
from .personas import PERSONAS
from .schema import Element, Observation


def main() -> int:
    load_dotenv(Path(".env"))
    page = Observation(
        "http://localhost/", "Key check", "Press the OK button.", (Element(1, "button", "", "OK"),)
    )
    try:
        model = GeminiModel()
        print(f"Asking {model.name} ...")
        action = model.decide("Press the OK button", PERSONAS["first_timer"], page, [])
    except Exception as exc:
        print(f"NOT WORKING: {type(exc).__name__}: {str(exc)[:600]}")
        return 1
    print(f"WORKING: Gemini answered with the action '{action.action}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
