"""Detect an agent going round in circles."""

from __future__ import annotations

from collections import Counter


class LoopDetector:
    """A loop is the same action chosen on the same page state `limit` times.

    This also catches longer cycles (A -> B -> A -> B), because each state/action
    pair inside the cycle repeats.
    """

    def __init__(self, limit: int = 3):
        if limit < 2:
            raise ValueError("limit must be at least 2")
        self.limit = limit
        self._seen: Counter[tuple[str, str]] = Counter()

    def record(self, state: str, action: str) -> bool:
        """Record one choice. Returns True when it has become a loop."""
        self._seen[(state, action)] += 1
        return self._seen[(state, action)] >= self.limit
