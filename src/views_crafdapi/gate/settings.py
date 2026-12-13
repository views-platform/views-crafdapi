"""The gate's settings, read from a TOML file (ADR-047: limits are settings, reviewed like code).

Every check has one table in the file, named after the check:

    [no_target_month_is_all_zero]
    severity = "error"            # or "warning"
    fewest_cells = 50             # the check's own limits, any further keys

    [change_from_last_delivery]
    disabled = "needs a stored history of earlier deliveries"

A setting that is wrong is our mistake, not the data's, so it stops the gate when the gate is
built, with every problem named at once: a check without a table, a table for a check that does not
exist, a severity that is neither warning nor error, a check switched off without a reason.
"""

from __future__ import annotations

import copy
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

from views_crafdapi.gate.report import SEVERITIES

# The settings the gate ships with, beside this file.
DEFAULT_SETTINGS = Path(__file__).with_name("gate.toml")


class SettingsError(ValueError):
    """The settings cannot be used. The message lists every problem found."""


@dataclass(frozen=True)
class CheckSettings:
    severity: Optional[str]     # None when the check is switched off
    limits: dict                # every key of the check's table except severity and disabled
    disabled: Optional[str]     # why the check is switched off; None when it runs


class Settings:
    def __init__(self, tables: dict):
        self._tables = copy.deepcopy(tables)   # a later change to the caller's dict cannot reach run()

    @classmethod
    def from_file(cls, path: Path = DEFAULT_SETTINGS) -> "Settings":
        with open(path, "rb") as f:
            return cls(tomllib.load(f))

    @classmethod
    def from_text(cls, text: str) -> "Settings":
        return cls(tomllib.loads(text))

    def require_every_check(self, checks: Iterable[Callable]) -> None:
        """Raise SettingsError naming every problem, or return when each check can be run or is
        switched off with a reason."""
        names = [check.__name__ for check in checks]
        problems = [f"{name}: two checks share this name, so they would share one table"
                    for name in sorted({n for n in names if names.count(n) > 1})]
        for name in dict.fromkeys(names):
            table = self._tables.get(name)
            if not isinstance(table, dict):
                problems.append(f"{name}: no settings")
                continue
            if "disabled" in table:
                reason = table["disabled"]
                if not isinstance(reason, str) or not reason.strip():
                    problems.append(f"{name}: switched off without a reason")
            if ("disabled" not in table or "severity" in table) and table.get("severity") not in SEVERITIES:
                problems.append(f"{name}: severity must be one of {', '.join(SEVERITIES)}, "
                                f"not {table.get('severity')!r}")
        for name in sorted(set(self._tables) - set(names)):
            problems.append(f"{name}: settings for a check that does not exist")
        if problems:
            raise SettingsError("The gate's settings cannot be used: " + "; ".join(problems))

    def of(self, check: Callable) -> CheckSettings:
        table = dict(self._tables[check.__name__])
        disabled = table.pop("disabled", None)
        severity = table.pop("severity", None)
        return CheckSettings(severity=None if disabled else severity, limits=table, disabled=disabled)
