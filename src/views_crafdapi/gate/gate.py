"""The gate: one front door that runs every check on a delivery and returns one report (ADR-047).

    report = Gate(Settings.from_file(), delivery).run()
    if report.has_errors: keep the last good delivery served; otherwise serve it.

The gate only reports; the caller decides. Every check in the list runs, every time: a check
without settings stops the gate when it is built (`Settings.require_every_check`), and a check
switched off on purpose is listed in the report with its reason. A check that raises is a bug in
the check, or data it was not written for; either way it becomes an error finding, so one broken
check never hides the others and never lets a delivery through unchecked.
"""

from __future__ import annotations

from typing import Callable, Sequence

from views_crafdapi.gate.checks import ALL_CHECKS
from views_crafdapi.gate.delivery import Delivery
from views_crafdapi.gate.report import Finding, Report
from views_crafdapi.gate.settings import Settings


class Gate:
    def __init__(self, settings: Settings, delivery: Delivery,
                 checks: Sequence[Callable] = ALL_CHECKS):
        unmarked = [c.__name__ for c in checks
                     if not isinstance(getattr(c, "point", None), int) or not hasattr(c, "part")]
        if unmarked:   # our mistake, like a broken setting: stop when the gate is built
            raise TypeError(f"checks without an ADR-047 point (@serves): {', '.join(unmarked)}")
        settings.require_every_check(checks)
        self._settings = settings
        self._delivery = delivery
        self._checks = tuple(checks)

    def run(self) -> Report:
        findings, ran, not_run = [], [], []
        for check in self._checks:
            name, point, part = check.__name__, check.point, check.part
            settings = self._settings.of(check)
            if settings.disabled:
                not_run.append((name, settings.disabled))
                continue
            ran.append(name)
            try:
                problems = check(self._delivery, settings.limits)
                if not isinstance(problems, (list, tuple)) or not all(isinstance(p, str) for p in problems):
                    raise TypeError(f"returned {type(problems).__name__}, not a list of sentences")
            except Exception as e:   # a check that breaks must not let the delivery through
                findings.append(Finding(name, point, part, "error", f"the check could not run: {e!r}"))
                continue
            findings += [Finding(name, point, part, settings.severity, problem) for problem in problems]
        return Report(findings=tuple(findings), checks_run=tuple(ran), not_run=tuple(not_run))
