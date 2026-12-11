"""The bulk files for one outcome at one level, as Parquet.

ADR-046 gives each level and outcome two files, built from the same table a slice draws from
(`outcome_table.build_outcome_table`), so a file and a slice cannot disagree:

- the **forecast** file: every place, every forecast month, the summary columns; no recorded
  deaths. It needs no history.
- the **history** file: every place, every recorded month before the forecast, the recorded
  deaths (`{outcome}_actual`).
- the **mixed** file (ADR-043, retired by ADR-046): both in one table, every recorded month and
  then every forecast month. Kept until the routes move to the two files above.

The table is built and written a few months at a time. At grid level it has one row per cell
and month, decades of history included: tens of millions of rows, which do not fit in memory
as one pandas table (measured 2026-11-21: past 11 GB before it was stopped).
"""

from __future__ import annotations

from pathlib import Path
from typing import Union

import pyarrow as pa
import pyarrow.parquet as pq

from views_crafdapi.forecast.serialize import outcome_table, schema

# Months built and written at a time. At grid level a month is one row per cell (about 65,000),
# so a year is under a million rows.
MONTHS_PER_PART = 12

# The kinds of file (ADR-046 §1). "mixed" is ADR-043's, served until the routes move.
KINDS = ("forecast", "history", "mixed")


def bulk_months(forecast_ds, historical_ds, kind: str) -> list[int]:
    """The months in a file of `kind`: the forecast's, the recorded months before the forecast,
    or both."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind of bulk file: {kind!r}")
    forecast = set(outcome_table.forecast_months(forecast_ds)) if kind != "history" else set()
    recorded = (set(outcome_table.recorded_months(forecast_ds, historical_ds))
                if kind != "forecast" else set())
    return sorted(forecast | recorded)


def file_columns(level: str, outcome: str, kind: str) -> list[str]:
    """The columns of a file of `kind`, in order: the place and month, then the forecast's summary
    columns (forecast), the recorded deaths (history), or all of them (mixed)."""
    identity = outcome_table.IDENTITY_COLUMNS[level]
    values = outcome_table.value_columns(outcome)
    recorded = schema.actual_col(outcome)
    if kind == "forecast":
        return identity + [c for c in values if c != recorded]
    if kind == "history":
        return identity + [recorded]
    return identity + values


def write_bulk_file(
    path: Union[str, Path], forecast_ds, historical_ds, level: str, outcome: str, *, kind: str,
) -> Path:
    """Write the file of `kind` for `outcome` at `level` to `path` as Parquet. Returns the path.

    A forecast file is written from the forecast alone; `historical_ds` may be None. For a history
    or mixed file the caller checks first that `historical_ds` holds the outcome: a file whose
    recorded deaths are empty would read as "nothing recorded" (the slice refuses in the same case).
    """
    path = Path(path)
    # A forecast file never reads the history, so it cannot depend on one.
    history = historical_ds if kind != "forecast" else None
    months = bulk_months(forecast_ds, history, kind)
    if not months:
        raise ValueError(f"no months to write: the {kind} file would hold none")
    identity = outcome_table.place_identity(forecast_ds, level)
    columns = file_columns(level, outcome, kind)
    writer = None
    try:
        for start in range(0, len(months), MONTHS_PER_PART):
            part = outcome_table.build_outcome_table(
                forecast_ds, history, level, outcome,
                months=months[start:start + MONTHS_PER_PART], identity=identity,
            )[columns]
            # The first part fixes the column types; every later part is written with them, so
            # a part where a column happens to be all empty cannot change its type.
            table = pa.Table.from_pandas(
                part, preserve_index=False, schema=writer.schema if writer else None
            )
            if writer is None:
                writer = pq.ParquetWriter(path, table.schema)
            writer.write_table(table)
    finally:
        if writer is not None:
            writer.close()
    return path
