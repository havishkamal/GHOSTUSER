"""The two simulated user types."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    key: str
    label: str
    patience: int  # consecutive failed or ineffective actions before quitting
    text_budget: int  # characters of page text this user reads
    instructions: str


PERSONAS = {
    "first_timer": Persona(
        key="first_timer",
        label="First-time visitor",
        patience=4,
        text_budget=4000,
        instructions=(
            "You have never seen this site. You read labels and explanations carefully, "
            "you do not know internal jargon, and you do not assume what a vague button "
            "does. When wording is unclear, say so in 'confusion'."
        ),
    ),
    "in_a_hurry": Persona(
        key="in_a_hurry",
        label="Someone in a hurry",
        patience=2,
        text_budget=800,
        instructions=(
            "You are busy and impatient. You skim, click the most prominent button that "
            "looks right without reading the small print, and give up quickly when the "
            "site slows you down. When something costs you time, say so in 'confusion'."
        ),
    ),
}
