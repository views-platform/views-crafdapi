"""What the gate found: one finding per problem, and the report that holds them all (ADR-047).

A finding says which check found it, which of ADR-047's eight points the check serves, which part
of the delivery it is about (the forecast, the history, or both), whether it is a warning (served,
and the warning reported) or an error (not served), and what was found, in a sentence. The part
matters because the forecast is served without its history (ADR-046 §5): an error about the
history alone holds back the history, not the forecast. The report holds every finding of one run, the checks
that ran, and the checks switched off with the reason, so nothing disappears quietly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SEVERITIES = ("warning", "error")
PARTS = ("forecast", "history", "both")


@dataclass(frozen=True)
class Finding:
    check: str
    point: int        # ADR-047's point, 1 to 8
    part: str         # "forecast", "history" or "both"
    severity: str     # "warning" or "error"
    message: str


@dataclass(frozen=True)
class Report:
    findings: tuple[Finding, ...] = ()
    checks_run: tuple[str, ...] = ()
    not_run: tuple[tuple[str, str], ...] = field(default=())   # (check, why it is switched off)

    @property
    def errors(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == "error")

    @property
    def warnings(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == "warning")

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    @property
    def forecast_refused(self) -> bool:
        """An error about the forecast, or about both parts: the delivery is not served."""
        return any(f.part in ("forecast", "both") for f in self.errors)

    @property
    def history_refused(self) -> bool:
        """An error about the history alone: the forecast may be served without its history."""
        return any(f.part == "history" for f in self.errors)

    def to_dict(self) -> dict:
        """The report as plain data, for /health and the log."""
        return {
            "errors": [vars(f) for f in self.errors],
            "warnings": [vars(f) for f in self.warnings],
            "checks_run": list(self.checks_run),
            "not_run": [{"check": c, "why": why} for c, why in self.not_run],
        }
