"""Small deliveries for testing the gate's checks one at a time: plain arrays, no dataset."""

import numpy as np

from views_crafdapi.gate.delivery import Delivery, ForecastView, HistoryView, _Rows

TARGETS = ("pred_lr_ged_sb", "pred_lr_ged_ns", "pred_lr_ged_os")
HISTORY_TARGETS = ("lr_ged_sb", "lr_ged_ns", "lr_ged_os")
# A run made on 25 December 2026, after UCDP's update: it starts in December 2026 (564), and its
# recorded deaths are complete to November (563). Consistent with the 20th rule (#383).
RUN = "chrome_box_forecasting_20261225_040000"
HISTORY_NAME = "historical_dataset_20261225_140000.parquet"
FIRST = 564


def rows(months, cells, country=None, admin1=None):
    month_of_row = np.repeat(np.asarray(months, dtype=np.int64), cells)
    n = month_of_row.size
    return _Rows(month_of_row=month_of_row, cell_of_row=np.tile(np.arange(100, 100 + cells), len(months)),
                 country_of_row=np.full(n, 10.0) if country is None else np.asarray(country, dtype=float),
                 admin1_of_row=np.full(n, 1.0) if admin1 is None else np.asarray(admin1, dtype=float))


def forecast(months=(FIRST, FIRST + 1), cells=4, draws=10, targets=TARGETS, run_id=RUN, values=None, **places):
    """`values`: a function (target, rows, draws) -> array, or None for draws of 0 and 200."""
    r = rows(months, cells, **places)
    def make(target):
        if values is not None:
            return np.asarray(values(target, r.month_of_row.size, draws), dtype=np.float32)
        out = np.zeros((r.month_of_row.size, draws), dtype=np.float32)
        out[:, -1] = 200.0          # every cell has deaths in one draw
        return out
    return ForecastView(run_id=run_id, targets=tuple(targets), rows=r, _draws_of=make)


def history(months=(FIRST - 2, FIRST - 1), cells=4, targets=HISTORY_TARGETS, name=HISTORY_NAME, values=None, record=None, **places):
    r = rows(months, cells, **places)
    def make(target):
        if values is not None:
            return np.asarray(values(target, r.month_of_row), dtype=float)
        return np.full(r.month_of_row.size, 3.0)
    return HistoryView(name=name, record=record, targets=tuple(targets), rows=r, _values_of=make)


def delivery(forecast_view=None, history_view="default"):
    return Delivery(forecast=forecast_view or forecast(),
                    history=history() if history_view == "default" else history_view)
