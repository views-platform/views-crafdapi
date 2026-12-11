"""The bulk file (#203): written a few months at a time, read back as the one table."""

import pandas as pd
import pytest

from tests.conftest import make_fao_df
from tests.forecast.test_outcome_table import _relabel_months
from views_crafdapi.data.handlers import ForecastDataset
from views_crafdapi.forecast.serialize import bulk_file, outcome_table

pytestmark = pytest.mark.layer2_data

_TARGETS = ("pred_lr_ged_sb", "pred_lr_ged_ns", "pred_lr_ged_os")


def _datasets():
    """Five recorded months (595-599) before a two-month forecast (600-601)."""
    forecast = ForecastDataset(make_fao_df(seed=1, targets=_TARGETS))
    history = ForecastDataset(_relabel_months(
        make_fao_df(n_months=6, seed=2, targets=_TARGETS), [595, 596, 597, 598, 599, 600]
    ))
    return forecast, history


@pytest.mark.parametrize("level", ["grid", "admin1", "country"])
def test_the_file_written_in_parts_is_the_whole_table(tmp_path, monkeypatch, level):
    """Two months per part, so the seven months take four parts and one part mixes recorded and
    forecast months. Read back, the file is the table built in one go, types included."""
    monkeypatch.setattr(bulk_file, "MONTHS_PER_PART", 2)
    forecast, history = _datasets()
    path = bulk_file.write_bulk_file(tmp_path / "f.parquet", forecast, history, level, "sb", kind="mixed")
    back = pd.read_parquet(path)
    whole = outcome_table.build_outcome_table(forecast, history, level, "sb")
    assert sorted(back["month_id"].unique()) == list(range(595, 602))
    pd.testing.assert_frame_equal(back, whole.reset_index(drop=True), check_dtype=True)


def test_a_forecast_without_months_is_refused_not_written_empty(tmp_path, monkeypatch):
    """No months would write no table at all; served, that is an unreadable file."""
    monkeypatch.setattr(bulk_file, "bulk_months", lambda *a: [])
    forecast, history = _datasets()
    with pytest.raises(ValueError, match="no months"):
        bulk_file.write_bulk_file(tmp_path / "f.parquet", forecast, history, "admin1", "sb", kind="mixed")


# --- ADR-046: a forecast file and a history file per level and outcome ---------------------------

_COLUMN_COUNTS = {"grid": 20, "admin1": 17, "country": 15}   # ADR-046 §3, forecast files


@pytest.mark.parametrize("level", ["grid", "admin1", "country"])
def test_a_forecast_file_is_the_mixed_files_forecast_rows_without_the_recorded_deaths(tmp_path, monkeypatch, level):
    """ADR-046 §3: forecast months only, no `{outcome}_actual`, the values a slice serves."""
    monkeypatch.setattr(bulk_file, "MONTHS_PER_PART", 1)
    forecast, history = _datasets()
    path = bulk_file.write_bulk_file(tmp_path / "f.parquet", forecast, history, level, "sb", kind="forecast")
    back = pd.read_parquet(path)
    whole = outcome_table.build_outcome_table(forecast, history, level, "sb")
    expected = whole[whole["month_id"] >= 600].drop(columns=["sb_actual"]).reset_index(drop=True)
    assert len(back.columns) == _COLUMN_COUNTS[level] and "sb_actual" not in back.columns
    pd.testing.assert_frame_equal(back, expected, check_dtype=True)


@pytest.mark.parametrize("level", ["grid", "admin1", "country"])
def test_a_forecast_file_needs_no_history(tmp_path, level):
    """ADR-046 §5: the forecast is served when the recorded deaths are missing, so its file is
    written from the forecast alone, and is the same file as with the history."""
    forecast, history = _datasets()
    alone = pd.read_parquet(bulk_file.write_bulk_file(tmp_path / "a.parquet", forecast, None, level, "sb", kind="forecast"))
    beside = pd.read_parquet(bulk_file.write_bulk_file(tmp_path / "b.parquet", forecast, history, level, "sb", kind="forecast"))
    pd.testing.assert_frame_equal(alone, beside)


class _HistoryThatMustNotBeRead:
    """A history that fails on any use: a forecast file that reads it fails the test."""

    def __getattr__(self, name):
        raise AssertionError(f"the forecast file read the history ({name})")


def test_a_forecast_file_never_reads_the_history_beside_it(tmp_path):
    """A broken or slow history must not break or slow the forecast file (ADR-046 §5)."""
    forecast, _ = _datasets()
    bulk_file.write_bulk_file(tmp_path / "f.parquet", forecast, _HistoryThatMustNotBeRead(), "admin1", "sb", kind="forecast")


@pytest.mark.parametrize("level", ["grid", "admin1", "country"])
def test_a_history_file_is_the_mixed_files_recorded_rows(tmp_path, monkeypatch, level):
    """ADR-046 §4: recorded months only, the place and month columns, then `{outcome}_actual`.
    Month 600 is the forecast's first and the history's sparse newest month: not in the file."""
    monkeypatch.setattr(bulk_file, "MONTHS_PER_PART", 2)
    forecast, history = _datasets()
    path = bulk_file.write_bulk_file(tmp_path / "h.parquet", forecast, history, level, "ns", kind="history")
    back = pd.read_parquet(path)
    whole = outcome_table.build_outcome_table(forecast, history, level, "ns")
    columns = outcome_table.IDENTITY_COLUMNS[level] + ["ns_actual"]
    expected = whole[whole["month_id"] < 600][columns].reset_index(drop=True)
    assert list(back.columns) == columns
    assert sorted(back["month_id"].unique()) == [595, 596, 597, 598, 599]
    pd.testing.assert_frame_equal(back, expected, check_dtype=True)


def test_the_history_totals_agree_across_the_three_levels(tmp_path):
    """ADR-046 acceptance 3: admin-1 and country history are the grid's recorded deaths added up."""
    forecast, history = _datasets()
    read = {lv: pd.read_parquet(bulk_file.write_bulk_file(tmp_path / f"{lv}.parquet", forecast, history, lv, "os", kind="history"))
            for lv in ("grid", "admin1", "country")}
    grid = read["grid"].groupby(["month_id", "country_code"])["os_actual"].sum()
    country = read["country"].set_index(["month_id", "country_code"])["os_actual"].sort_index()
    admin1 = read["admin1"].groupby(["month_id", "country_code"])["os_actual"].sum()
    pd.testing.assert_series_equal(grid, country, check_names=False)
    pd.testing.assert_series_equal(admin1, country, check_names=False)


def test_an_unknown_kind_is_refused(tmp_path):
    forecast, history = _datasets()
    with pytest.raises(ValueError, match="unknown kind"):
        bulk_file.write_bulk_file(tmp_path / "f.parquet", forecast, history, "admin1", "sb", kind="both")
