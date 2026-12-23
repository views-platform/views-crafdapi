"""One delivery, as the gate's checks see it: plain numpy arrays, and the facts that came with it.

This is the only gate module that reads the loaded datasets; the checks read only this view, so
they are tested with small arrays and never depend on how the service stores a forecast. Rows are
read as the datasets hold them, one row per cell and month; the draws and the recorded deaths are
read one month at a time, because the whole grid's draws do not fit in memory (the forecast's draws
are memory-mapped from the disk cache).

Nothing here judges the data. A view of a broken delivery is still built: deciding whether it is
broken is the checks' work.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from views_crafdapi.forecast.serialize import outcome_table, schema
from views_crafdapi.forecast.summarize.draws import HALF_A_DEATH

_MONTH, _CELL = "month_id", "priogrid_id"
_COUNTRY = schema.IDENTITY_SOURCE["country_code"]
_ADMIN1 = schema.IDENTITY_SOURCE["admin1_code"]


@dataclass(frozen=True)
class _Rows:
    """Which cell and month each row is about, and the cell's place codes (NaN where none).

    The rows of each month are found once, when the view is built, so a check that walks every
    month of a decades-long history reads each row once, not once per month."""

    month_of_row: np.ndarray
    cell_of_row: np.ndarray
    country_of_row: np.ndarray
    admin1_of_row: np.ndarray
    _by_month: dict = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        order = np.argsort(self.month_of_row, kind="stable")
        months, starts = np.unique(self.month_of_row[order], return_index=True)
        stops = list(starts[1:]) + [len(order)]
        object.__setattr__(self, "_by_month",
                           {int(m): order[a:b] for m, a, b in zip(months, starts, stops)})

    @property
    def months(self) -> np.ndarray:
        return np.fromiter(self._by_month, dtype=np.int64)

    def rows_of(self, month: int) -> np.ndarray:
        return self._by_month.get(int(month), np.empty(0, dtype=np.int64))


@dataclass(frozen=True)
class ForecastView:
    run_id: Optional[str]           # the run's name, from its manifest
    targets: tuple[str, ...]        # as the dataset names them, e.g. pred_lr_ged_sb
    rows: _Rows
    _draws_of: Callable[[str], np.ndarray]   # target -> (rows, draws)
    _arrays: dict = field(default_factory=dict, repr=False, compare=False)

    def draws(self, target: str, month: int) -> np.ndarray:
        """The draws of every cell in `month` for `target`: (cells, draws). The target's array is
        fetched once (memory-mapped for a delivered forecast), then sliced a month at a time."""
        if target not in self._arrays:
            self._arrays[target] = self._draws_of(target)
        return np.asarray(self._arrays[target][self.rows.rows_of(month)])

    def month_summary(self, target: str, month: int) -> "MonthSummary":
        """Measurements of one target in one month, read once and shared by every check that
        needs them (the draws of a whole month are hundreds of megabytes)."""
        key = ("summary", target, int(month))
        if key not in self._arrays:
            draws = self.draws(target, month)
            if draws.ndim != 2 or draws.size == 0:
                self._arrays[key] = MonthSummary(cells=draws.shape[0], draws_per_cell=0, largest=0.0,
                                                 cells_with_any_deaths=0, cells_not_all_finite=0,
                                                 expected_deaths_by_country={})
            else:
                finite = np.isfinite(draws)
                usable = np.where(finite, draws, 0)
                self._arrays[key] = MonthSummary(
                    cells=draws.shape[0],
                    draws_per_cell=draws.shape[1],
                    largest=float(np.max(draws, where=finite, initial=0.0)),
                    cells_with_any_deaths=int(np.count_nonzero(np.any(usable >= HALF_A_DEATH, axis=1))),
                    cells_not_all_finite=int(np.count_nonzero(~np.all(finite, axis=1))),
                    expected_deaths_by_country=_totals_by_country(
                        usable.mean(axis=1), self.rows.country_of_row[self.rows.rows_of(month)]),
                )
        return self._arrays[key]


@dataclass(frozen=True)
class MonthSummary:
    """What one target's draws in one month measure; the checks judge it."""

    cells: int
    draws_per_cell: int
    largest: float                 # the largest finite draw
    cells_with_any_deaths: int     # cells with at least one draw counting as a death (0.5 or more, #485)
    cells_not_all_finite: int      # cells with at least one missing or infinite draw
    expected_deaths_by_country: dict   # country code -> the sum of its cells' mean draws


@dataclass(frozen=True)
class HistoryView:
    name: Optional[str]             # the delivered file's name, historical_dataset_<date>.parquet
    record: Optional[dict]          # the facts its store record carries (written upstream), if any
    targets: tuple[str, ...]
    rows: _Rows
    _values_of: Callable[[str], np.ndarray]  # target -> (rows,)
    _arrays: dict = field(default_factory=dict, repr=False, compare=False)

    def recorded(self, target: str, month: int) -> np.ndarray:
        """The recorded deaths of every cell in `month` for `target`; the target's column is
        fetched once, then sliced a month at a time."""
        if target not in self._arrays:
            self._arrays[target] = self._values_of(target)
        return np.asarray(self._arrays[target][self.rows.rows_of(month)])

    def deaths_by_country(self, target: str, month: int) -> dict:
        """Recorded deaths in `month` for `target`, added up by country code."""
        key = ("by_country", target, int(month))
        if key not in self._arrays:
            values = self.recorded(target, month)
            self._arrays[key] = _totals_by_country(np.where(np.isfinite(values), values, 0),
                                                   self.rows.country_of_row[self.rows.rows_of(month)])
        return self._arrays[key]

    def cells_with_deaths(self, month: int) -> int:
        """How many cells recorded any deaths in `month`, in any of the targets together."""
        key = ("cells_with_deaths", int(month))
        if key not in self._arrays:
            rows = self.rows.rows_of(month)
            any_deaths = np.zeros(rows.size, dtype=bool)
            for target in self.targets:
                values = self.recorded(target, month)
                any_deaths |= np.where(np.isfinite(values), values, 0) > 0
            self._arrays[key] = int(np.count_nonzero(any_deaths))
        return self._arrays[key]


@dataclass(frozen=True)
class Delivery:
    forecast: ForecastView
    history: Optional[HistoryView]   # None when the recorded deaths could not be loaded
    previous: Optional[dict] = None  # the measurements of the delivery served before (measurements.py)

    @classmethod
    def from_datasets(cls, forecast_ds, history_ds, *, run_id: Optional[str],
                      history_name: Optional[str], history_record: Optional[dict] = None,
                      previous: Optional[dict] = None) -> "Delivery":
        """Build the view from the datasets the loader holds. The run's name and the history
        file's name must be passed, even as None, so a caller cannot forget them by accident:
        a missing name fails the naming checks."""
        forecast = ForecastView(
            run_id=run_id,
            targets=tuple(forecast_ds.targets),
            rows=_rows_of(forecast_ds),
            _draws_of=forecast_ds._sample_array,
        )
        history = None
        if history_ds is not None:
            history = HistoryView(
                name=history_name,
                record=history_record,
                targets=tuple(history_ds.targets),
                rows=_rows_of(history_ds),
                _values_of=lambda target: outcome_table._recorded_values(history_ds, target),
            )
        return cls(forecast=forecast, history=history, previous=previous)


def _rows_of(dataset) -> _Rows:
    geo = dataset.geo_metadata
    index = geo.index

    def codes(column: str) -> np.ndarray:
        """The column as numbers; a value that is not a number becomes NaN, for a check to find."""
        if column not in geo.columns:
            return np.full(len(geo), np.nan)
        values = geo[column].to_numpy()
        try:
            return np.asarray(values, dtype=float)
        except (TypeError, ValueError):
            return np.array([_as_number(v) for v in values], dtype=float)

    return _Rows(
        month_of_row=np.asarray(index.get_level_values(_MONTH).to_numpy(), dtype=np.int64),
        cell_of_row=np.asarray(index.get_level_values(_CELL).to_numpy(), dtype=np.int64),
        country_of_row=codes(_COUNTRY),
        admin1_of_row=codes(_ADMIN1),
    )


def _as_number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _totals_by_country(values: np.ndarray, countries: np.ndarray) -> dict:
    """`values` added up per country code; cells without a country are left out."""
    known = np.isfinite(countries)
    codes, index = np.unique(countries[known], return_inverse=True)
    totals = np.bincount(index, weights=values[known], minlength=codes.size)
    return {int(code): float(total) for code, total in zip(codes, totals)}
