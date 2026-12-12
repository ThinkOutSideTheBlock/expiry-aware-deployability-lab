"""Deterministic logical time for the event-driven simulator."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class TimePhase(IntEnum):
    """Ordering phases within a logical day.

    DAYTIME events occur during the stated day. END_OF_DAY events run after all
    DAYTIME events on that day. The distinction preserves the v0.1 boundary
    rule: an operation on its stated expiry day remains valid through that day.
    """

    DAYTIME = 0
    END_OF_DAY = 100


@dataclass(frozen=True, order=True, slots=True)
class SimTime:
    """A totally ordered logical timestamp represented as day plus phase."""

    day: int
    phase: int = int(TimePhase.DAYTIME)

    def __post_init__(self) -> None:
        if isinstance(self.day, bool) or not isinstance(self.day, int):
            raise TypeError("day must be an integer")
        if isinstance(self.phase, bool) or not isinstance(self.phase, int):
            raise TypeError("phase must be an integer")
        if self.day < 0:
            raise ValueError("day cannot be negative")
        if self.phase < 0:
            raise ValueError("phase cannot be negative")

    @classmethod
    def end_of_day(cls, day: int) -> SimTime:
        """Return the end-of-day timestamp for ``day``."""
        return cls(day=day, phase=int(TimePhase.END_OF_DAY))

    def next_day(self) -> SimTime:
        """Return the start of the following logical day."""
        return SimTime(day=self.day + 1, phase=int(TimePhase.DAYTIME))
