"""The gate's checks (ADR-047). One small function each, beside the gate, testable on its own.

A check takes the delivery and its own limits from the settings file, and returns a list of
problems, each a sentence; an empty list means all is well. It never raises for bad data: bad data
is expected, and is what the check is for. Each check is marked with the ADR-047 point it serves:

    @serves(6)
    def forecast_starts_after_the_last_complete_month(delivery, limits) -> list[str]: ...

Adding a check: write the function here, add it to ALL_CHECKS, and give it a table in gate.toml.
The checks themselves arrive in later stories (epic #401); this module starts with none.
"""

from __future__ import annotations

from typing import Callable


def serves(point: int) -> Callable:
    """Mark a check with the ADR-047 point (1 to 8) it serves; the report shows it."""
    if not 1 <= point <= 8:
        raise ValueError(f"ADR-047 has points 1 to 8, not {point}")

    def mark(check: Callable) -> Callable:
        check.point = point
        return check
    return mark


ALL_CHECKS: list[Callable] = []
