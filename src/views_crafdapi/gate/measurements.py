"""What the gate remembers of each delivery, to compare the next one with (ADR-047 point 8).

A small record per delivery: its names, its months, and its totals per target, month and country,
for the forecast's expected deaths and for the recorded deaths. Kept as one JSON file per delivery
beside the disk cache; only the newest few are kept. The record is plain data (dicts of numbers),
so the comparison checks read it without knowing how it was made.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from views_crafdapi.gate.delivery import Delivery

KEEP = 3   # records kept; the newest is the one a new delivery is compared with


def measure(delivery: Delivery) -> dict:
    """The record of one delivery. Reading the forecast's months reuses the measurements the checks
    already made (`ForecastView.month_summary`)."""
    f = delivery.forecast
    record = {
        "run_id": f.run_id,
        "forecast_months": [int(m) for m in f.rows.months],
        "forecast_expected_deaths": {
            t: {str(int(m)): {str(k): v for k, v in f.month_summary(t, m).expected_deaths_by_country.items()}
                for m in f.rows.months}
            for t in f.targets},
        "history_name": None,
        "history_months": [],
        "recorded_deaths": {},
    }
    h = delivery.history
    if h is not None:
        record["history_name"] = h.name
        record["history_months"] = [int(m) for m in h.rows.months]
        record["recorded_deaths"] = {
            t: {str(int(m)): {str(k): v for k, v in h.deaths_by_country(t, m).items()} for m in h.rows.months}
            for t in h.targets}
    return record


class MeasurementStore:
    """One JSON file per delivery in `directory`, named by order of saving."""

    def __init__(self, directory: Path):
        self._directory = Path(directory)

    def latest(self) -> Optional[dict]:
        """The newest readable record. A damaged file (cut short, not JSON) is skipped, so one bad
        file cannot stop every later gate run."""
        for path in sorted(self._directory.glob("delivery_*.json"), reverse=True):
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                continue
        return None

    def save(self, record: dict) -> Optional[Path]:
        """Write the record whole (under a temporary name, then renamed), and keep the newest few.
        The same delivery saved again (after a restart) is not written twice, so the record of the
        delivery before is not pushed out by copies. Returns the path, or None when not written."""
        newest = self.latest()
        if newest and (newest.get("run_id"), newest.get("history_name")) == (record.get("run_id"), record.get("history_name")):
            return None
        self._directory.mkdir(parents=True, exist_ok=True)
        files = sorted(self._directory.glob("delivery_*.json"))
        number = int(files[-1].stem.split("_")[1]) + 1 if files else 1
        path = self._directory / f"delivery_{number:06d}.json"
        handle, scratch = tempfile.mkstemp(dir=self._directory, suffix=".json.tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as f:
                json.dump(record, f)
            os.replace(scratch, path)
        finally:
            Path(scratch).unlink(missing_ok=True)    # gone already when the rename succeeded
        for old in sorted(self._directory.glob("delivery_*.json"))[:-KEEP]:
            old.unlink(missing_ok=True)
        return path
