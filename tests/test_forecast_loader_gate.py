"""The input gate in the loading (#398, ADR-047): a delivery the gate refuses is not handed over,
an error about the recorded deaths alone holds back only them, warnings are served, and only a
served delivery becomes the one the next is compared with."""

import tomllib

import pytest

from tests.test_forecast_loader import _dataset, _history, _loader, _Service
from views_crafdapi.gate import Settings, SettingsError
from views_crafdapi.gate.checks import ALL_CHECKS
from views_crafdapi.gate.measurements import MeasurementStore
from views_crafdapi.gate.settings import DEFAULT_SETTINGS
from views_crafdapi.managers.bulk_files import BulkFiles
from views_crafdapi.managers.disk_cache import CrafdDiskCacheManager
from views_crafdapi.managers.forecast_loader import ForecastLoader

with open(DEFAULT_SETTINGS, "rb") as _f:
    _SHIPPED = tomllib.load(_f)

# The stand-in forecast starts in month 600, December 2029: a run made after the 20th of that month
# follows the 20th rule, one made in July 2026 does not.
RIGHT_RUN = "chrome_box_forecasting_20291225_040000"
WRONG_RUN = "chrome_box_forecasting_20260727_040000"
HISTORY = "historical_dataset_20291225_140000.parquet"


def _only(**severities):
    """The shipped settings with only the named checks switched on, at the given severity."""
    tables = {c.__name__: {"disabled": "not under test here"} for c in ALL_CHECKS}
    for name, severity in severities.items():
        tables[name] = {**_SHIPPED[name], "severity": severity}
    return Settings(tables)


class _NamedService(_Service):
    """The stand-in service, with the run's name and the history file's name the gate reads."""

    def __init__(self, disk, run_id=RIGHT_RUN):
        super().__init__(disk)
        self.run_id, self.history_name = run_id, HISTORY

    def get_latest_dataset(self, manager, key, category):
        ds = super().get_latest_dataset(manager, key, category)
        if category == "historical":
            self.disk.write("k" * 16, category, ds, ds.source_file_id, source_kind="wire",
                            provenance={"filename": self.history_name})
        return ds

    def served_forecast_provenance(self):
        return {"created_at": "2029-12-25", "run_id": self.run_id}


def _gated(tmp_path, settings, run_id=RIGHT_RUN):
    service = _NamedService(CrafdDiskCacheManager(tmp_path / "datasets"), run_id)
    loader, _, store, _ = _loader(tmp_path, service=service, gate_settings=settings)
    return loader, service, store


def _bulk_files(tmp_path):
    return list((tmp_path / "bulk").glob("*.parquet"))


def test_a_refused_first_delivery_serves_nothing(tmp_path):
    loader, _, _ = _gated(tmp_path, _only(first_month_follows_the_20th_rule="error"), run_id=WRONG_RUN)
    assert loader.refresh() is False
    assert loader.served() is None                       # every data request answers 503
    assert loader.gate_report().forecast_refused
    assert _bulk_files(tmp_path) == []                   # judged before anything is built
    assert MeasurementStore(tmp_path / "gate").latest() is None
    assert loader.failing_since() is None                # it loaded; it was judged unfit


def test_a_refused_later_delivery_leaves_the_one_served(tmp_path):
    loader, service, store = _gated(tmp_path, _only(first_month_follows_the_20th_rule="error"))
    assert loader.refresh()
    served = loader.served()
    service.forecast, service.run_id = _dataset(5, "fc2"), WRONG_RUN
    store.get_latest_manifest.return_value = {"fileId": "fc2"}
    assert loader.refresh() is False
    assert loader.served() is served
    assert loader.gate_report().forecast_refused
    assert MeasurementStore(tmp_path / "gate").latest()["run_id"] == RIGHT_RUN


def test_an_error_about_the_history_alone_serves_the_forecast_without_it(tmp_path):
    # the stand-in history has 4 cells; the shipped setting asks for 64,742
    loader, _, _ = _gated(tmp_path, _only(every_history_month_has_every_cell="error"))
    assert loader.refresh()
    assert loader.served().history is None
    report = loader.gate_report()
    assert report.history_refused and not report.forecast_refused
    assert {f.check for f in report.errors} == {"every_history_month_has_every_cell"}
    record = MeasurementStore(tmp_path / "gate").latest()
    assert record["run_id"] == RIGHT_RUN and record["history_name"] is None   # what was served


def test_warnings_alone_are_served_and_reported(tmp_path):
    loader, _, _ = _gated(tmp_path, _only(recorded_deaths_are_whole_numbers="warning"))
    assert loader.refresh()
    assert loader.served().history is not None
    assert loader.gate_report().warnings and not loader.gate_report().errors
    assert MeasurementStore(tmp_path / "gate").latest()["history_name"] == HISTORY


def test_a_refused_delivery_is_not_judged_again_until_the_hour_or_a_new_delivery(tmp_path, monkeypatch):
    import views_crafdapi.managers.forecast_loader as fl

    loader, service, store = _gated(tmp_path, _only(first_month_follows_the_20th_rule="error"), run_id=WRONG_RUN)
    loader.refresh()
    loads = len(service.loads)
    assert loader.refresh() is False and len(service.loads) == loads      # no reload every few minutes
    now = fl.time.time()
    monkeypatch.setattr(fl.time, "time", lambda: now + fl.RETRY_SECONDS + 1)
    loader.refresh()
    assert len(service.loads) > loads                                     # within the hour, again
    loads = len(service.loads)
    store.get_latest_manifest.return_value = {"fileId": "fc2"}
    service.forecast, service.run_id = _dataset(5, "fc2"), RIGHT_RUN
    assert loader.refresh() and len(service.loads) > loads                # a new delivery at once


def test_the_delivery_served_before_reaches_the_gate(tmp_path):
    loader, service, store = _gated(tmp_path, _only(run_is_newer_than_the_one_served="warning"))
    assert loader.refresh() and not loader.gate_report().findings
    service.forecast, service.run_id = _dataset(5, "fc2"), "chrome_box_forecasting_20291201_040000"
    store.get_latest_manifest.return_value = {"fileId": "fc2"}
    assert loader.refresh()
    assert "was made before" in loader.gate_report().warnings[0].message


def test_new_recorded_deaths_refused_beside_the_same_forecast_leave_the_good_ones_served(tmp_path):
    loader, service, store = _gated(tmp_path, _only(history_file_is_named_and_dated="error"))
    assert loader.refresh()
    served = loader.served()
    service.history = _history(7, "h2")
    store.get_latest_file_id.return_value = "h2"
    service.history_name = "historical_dataset.parquet"       # a name without a date
    assert loader.refresh() is False
    assert loader.served() is served and served.history is not None
    assert loader.gate_report().history_refused


def test_when_the_refused_delivery_is_withdrawn_health_reports_the_served_one_again(tmp_path):
    loader, service, store = _gated(tmp_path, _only(first_month_follows_the_20th_rule="error"))
    loader.refresh()
    served = loader.served()
    service.forecast, service.run_id = _dataset(5, "fc2"), WRONG_RUN
    store.get_latest_manifest.return_value = {"fileId": "fc2"}
    loader.refresh()
    assert loader.gate_report().has_errors
    store.get_latest_manifest.return_value = {"fileId": "fc1"}             # the bad run withdrawn
    assert loader.refresh() is False
    assert loader.gate_report() is served.gate_report and not loader.gate_report().has_errors


def test_settings_missing_a_check_stop_the_loader_at_start(tmp_path):
    with pytest.raises(SettingsError, match="no settings"):
        ForecastLoader(None, None, BulkFiles(tmp_path / "bulk"), "key", lambda k: None,
                       gate_settings=Settings({}), measurements=MeasurementStore(tmp_path / "gate"))


def test_a_gate_that_cannot_read_the_delivery_is_a_failed_load(tmp_path, monkeypatch):
    import views_crafdapi.managers.forecast_loader as fl

    def broken(*a, **kw):
        raise ValueError("cannot read")
    monkeypatch.setattr(fl.Delivery, "from_datasets", broken)
    loader, _, _ = _gated(tmp_path, _only())
    assert loader.refresh() is False
    assert loader.served() is None and loader.failing_since() is not None   # nothing unjudged served


def test_the_shipped_settings_refuse_the_stand_in_delivery(tmp_path):
    """The real settings, end to end: a few cells are not served. The run's wrong month is a warning
    since #415: the data check of the newest recorded month refuses a late start."""
    loader, _, _ = _gated(tmp_path, Settings.from_file(), run_id=WRONG_RUN)
    assert loader.refresh() is False
    report = loader.gate_report()
    assert "every_month_has_every_cell" in {f.check for f in report.errors}
    assert "first_month_follows_the_20th_rule" in {f.check for f in report.warnings}


def test_a_new_forecast_with_refused_recorded_deaths_is_served_without_them(tmp_path):
    """Only beside the same forecast are the good recorded deaths kept; a new forecast is served
    on its own, as with no recorded deaths at all (ADR-046 section 5)."""
    loader, service, store = _gated(tmp_path, _only(history_file_is_named_and_dated="error"))
    assert loader.refresh()
    service.forecast, service.history = _dataset(5, "fc2"), _history(7, "h2")
    service.history_name = "historical_dataset.parquet"       # a name without a date
    store.get_latest_manifest.return_value = {"fileId": "fc2"}
    store.get_latest_file_id.return_value = "h2"
    assert loader.refresh()
    assert loader.served().forecast.source_file_id == "fc2" and loader.served().history is None


def test_a_refusal_after_a_failed_load_is_not_reported_as_a_failing_load(tmp_path):
    loader, service, _ = _gated(tmp_path, _only(first_month_follows_the_20th_rule="error"), run_id=WRONG_RUN)
    load = service.get_latest_dataset

    def broken(*a, **kw):
        raise RuntimeError("store unreachable")
    service.get_latest_dataset = broken
    loader.refresh()
    assert loader.failing_since() is not None
    service.get_latest_dataset = load
    assert loader.refresh() is False
    assert loader.failing_since() is None and loader.gate_report().forecast_refused


def test_datasets_without_an_id_are_never_the_same_delivery():
    from views_crafdapi.managers.forecast_loader import _same_delivery

    class Unnamed:
        pass
    assert not _same_delivery(Unnamed(), Unnamed())
