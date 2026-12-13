"""The gate's skeleton (ADR-047, epic #401, story #394): its settings, its one way in, its report,
and the plain view of a delivery its checks read."""

import ast
from pathlib import Path

import numpy as np
import pytest

from tests.conftest import make_fao_df
from views_crafdapi.data.handlers import ForecastDataset
from views_crafdapi.gate import Delivery, Gate, Settings, SettingsError
from views_crafdapi.gate.checks import ALL_CHECKS, serves
from views_crafdapi.gate.settings import DEFAULT_SETTINGS

_TARGETS = ("pred_lr_ged_sb", "pred_lr_ged_ns")


def _delivery():
    return Delivery.from_datasets(ForecastDataset(make_fao_df(n_months=3, targets=_TARGETS)), None,
                                  run_id="chrome_box_forecasting_20261221_040000", history_name=None)


# Three small checks for the gate to run. They stand in for the real ones of later stories.
@serves(4)
def finds_nothing(delivery, limits):
    return []


@serves(5)
def finds_two(delivery, limits):
    return [f"first problem, limit {limits['limit']}", "second problem"]


@serves(6)
def breaks(delivery, limits):
    raise KeyError("month_id")


_TABLES = {
    "finds_nothing": 'severity = "error"',
    "finds_two": 'severity = "warning"\nlimit = 7',
    "breaks": 'severity = "warning"',
}


def _only(*checks, **replace):
    """Settings for exactly these checks; `replace` swaps one check's table."""
    return Settings.from_text("\n".join(
        f"[{c.__name__}]\n{replace.get(c.__name__, _TABLES[c.__name__])}" for c in checks))


SETTINGS = _only(finds_nothing, finds_two, breaks)


# --- the settings: wrong settings stop the gate when it is built, every problem named -----------

@pytest.mark.parametrize("settings, words", [
    (_only(finds_nothing, finds_two), "breaks: no settings"),
    (_only(finds_nothing, finds_two, breaks, breaks='disabled = ""'), "breaks: switched off without a reason"),
    (_only(finds_nothing, finds_two, breaks, breaks='severity = "fatal"'), "breaks: severity must be one of warning, error"),
    (_only(finds_nothing, finds_two, breaks, breaks='disabled = "later"\nseverity = "fatal"'),
     "breaks: severity must be one of warning, error"),
    (Settings.from_text("[finds_nothing]\nseverity = 'error'\n[finds_two]\nseverity = 'warning'\nlimit = 1\n"
                        "[breaks]\nseverity = 'warning'\n[no_such_check]\nseverity = 'error'\n"),
     "no_such_check: settings for a check that does not exist"),
])
def test_unusable_settings_stop_the_gate_when_it_is_built(settings, words):
    with pytest.raises(SettingsError, match=words):
        Gate(settings, _delivery(), checks=[finds_nothing, finds_two, breaks])


def test_every_settings_problem_is_named_at_once():
    text = "[finds_nothing]\nseverity = 'loud'\n[stray]\nseverity = 'error'\n"
    with pytest.raises(SettingsError) as raised:
        Gate(Settings.from_text(text), _delivery(), checks=[finds_nothing, finds_two])
    message = str(raised.value)
    assert "finds_nothing: severity" in message and "finds_two: no settings" in message
    assert "stray: settings for a check that does not exist" in message


def test_the_shipped_settings_match_the_shipped_checks():
    """gate.toml and ALL_CHECKS agree: the service's own gate can be built."""
    Settings.from_file(DEFAULT_SETTINGS).require_every_check(ALL_CHECKS)


# --- the one way in: every check runs, every finding is collected, nothing raises -------------

def test_run_calls_every_check_and_collects_every_finding():
    report = Gate(SETTINGS, _delivery(), checks=[finds_nothing, finds_two, breaks]).run()
    assert report.checks_run == ("finds_nothing", "finds_two", "breaks")
    assert [(f.check, f.point, f.severity) for f in report.findings] == [
        ("finds_two", 5, "warning"), ("finds_two", 5, "warning"), ("breaks", 6, "error")]
    assert report.findings[0].message == "first problem, limit 7"


def test_a_check_that_breaks_is_an_error_whatever_its_severity():
    """A broken check must never let a delivery through unchecked (`breaks` is set to warning)."""
    report = Gate(_only(breaks), _delivery(), checks=[breaks]).run()
    assert report.has_errors and "could not run: KeyError" in report.errors[0].message


def test_a_check_switched_off_is_listed_with_its_reason_and_not_run():
    settings = _only(finds_nothing, finds_two, finds_two='disabled = "needs history"')
    report = Gate(settings, _delivery(), checks=[finds_nothing, finds_two]).run()
    assert report.checks_run == ("finds_nothing",) and report.not_run == (("finds_two", "needs history"),)
    assert report.to_dict()["not_run"] == [{"check": "finds_two", "why": "needs history"}]


def test_warnings_alone_are_not_errors():
    report = Gate(_only(finds_two), _delivery(), checks=[finds_two]).run()
    assert len(report.warnings) == 2 and not report.has_errors


@serves(5)
def returns_nothing(delivery, limits):
    pass   # forgot `return []`


@serves(5)
def returns_one_sentence(delivery, limits):
    return "a sentence, not a list"


@pytest.mark.parametrize("check", [returns_nothing, returns_one_sentence])
def test_a_check_returning_the_wrong_thing_is_an_error_not_a_crash(check):
    settings = Settings.from_text(f"[{check.__name__}]\nseverity = 'warning'")
    report = Gate(settings, _delivery(), checks=[check]).run()
    assert len(report.errors) == 1 and "could not run" in report.errors[0].message


def unmarked(delivery, limits):
    return []


def test_a_check_without_its_point_stops_the_gate_when_it_is_built():
    with pytest.raises(TypeError, match="unmarked"):
        Gate(Settings.from_text("[unmarked]\nseverity = 'error'"), _delivery(), checks=[unmarked])


def test_two_checks_with_one_name_stop_the_gate():
    with pytest.raises(SettingsError, match="finds_two: two checks share this name"):
        Gate(_only(finds_two), _delivery(), checks=[finds_two, finds_two])


def test_settings_changed_after_the_gate_is_built_do_not_reach_run():
    tables = {"finds_two": {"severity": "warning", "limit": 7}}
    gate = Gate(Settings(tables), _delivery(), checks=[finds_two])
    tables["finds_two"]["severity"] = "fatal"
    assert {f.severity for f in gate.run().findings} == {"warning"}


def test_a_check_must_serve_one_of_the_eight_points():
    with pytest.raises(ValueError, match="points 1 to 8"):
        serves(9)


# --- the delivery view: plain arrays, read a month at a time ----------------------------------

def test_the_view_holds_the_forecast_as_plain_arrays():
    ds = ForecastDataset(make_fao_df(n_cells=4, n_months=3, n_samples=10, targets=_TARGETS))
    view = Delivery.from_datasets(ds, None, run_id="r1", history_name=None).forecast
    assert view.run_id == "r1" and view.targets == _TARGETS
    assert list(view.rows.months) == [600, 601, 602]
    assert view.draws("pred_lr_ged_sb", 601).shape == (4, 10)
    np.testing.assert_array_equal(view.draws("pred_lr_ged_sb", 601),
                                  ds._sample_array("pred_lr_ged_sb")[view.rows.rows_of(601)])
    assert sorted(set(view.rows.country_of_row)) == [10.0, 20.0]


def test_the_view_holds_the_history_and_its_record():
    forecast = ForecastDataset(make_fao_df(targets=_TARGETS))
    history = ForecastDataset(make_fao_df(seed=3, targets=_TARGETS))
    view = Delivery.from_datasets(forecast, history, run_id=None, history_name="historical_dataset_20261221_140000.parquet",
                                  history_record={"region": "land_gaul"}).history
    assert view.name.startswith("historical_dataset_") and view.record == {"region": "land_gaul"}
    assert view.recorded("pred_lr_ged_ns", 600).shape == (4,)


def test_place_codes_that_are_not_numbers_become_empty_for_the_checks_to_find():
    """A broken geography still gives a view; judging it is the checks' work."""
    df = make_fao_df(targets=_TARGETS)
    df["admin1_gaul0_code"] = ["10", "n/a", "20", "20"] * 2
    view = Delivery.from_datasets(ForecastDataset(df), None, run_id=None, history_name=None).forecast
    codes = view.rows.country_of_row
    assert np.isnan(codes).sum() == 2 and set(codes[~np.isnan(codes)]) == {10.0, 20.0}


def test_a_month_not_in_the_delivery_has_no_rows():
    view = _delivery().forecast
    assert view.rows.rows_of(999).size == 0 and view.draws("pred_lr_ged_sb", 999).shape[0] == 0


def test_no_history_is_a_view_without_history_not_an_error():
    assert Delivery.from_datasets(ForecastDataset(make_fao_df(targets=_TARGETS)), None,
                                  run_id=None, history_name=None).history is None


def test_no_gate_module_imports_pandas():
    """pandas is leaving the pipeline (maintainer, 2026-12-11): the gate never imports it."""
    gate_dir = Path(__file__).parents[2] / "src" / "views_crafdapi" / "gate"
    for path in gate_dir.glob("*.py"):
        tree = ast.parse(path.read_text())
        imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        assert "pandas" not in imported, f"{path.name} imports pandas"


# --- closing the gaps a mutation test found (story #394) --------------------------------------

@serves(7)
def finds_one(delivery, limits):
    return [f"limits seen: {sorted(limits)}"]


@serves(5)
def returns_numbers(delivery, limits):
    return [1, 2]


def test_a_finding_carries_its_checks_severity():
    report = Gate(Settings.from_text("[finds_one]\nseverity = 'error'\nlimit = 3"), _delivery(),
                  checks=[finds_one]).run()
    assert [(f.severity, f.point) for f in report.findings] == [("error", 7)] and report.has_errors


def test_a_checks_limits_hold_only_its_own_keys():
    report = Gate(Settings.from_text("[finds_one]\nseverity = 'warning'\nlimit = 3"), _delivery(),
                  checks=[finds_one]).run()
    assert report.findings[0].message == "limits seen: ['limit']"


def test_a_check_returning_other_things_than_sentences_is_an_error():
    report = Gate(Settings.from_text("[returns_numbers]\nseverity = 'warning'"), _delivery(),
                  checks=[returns_numbers]).run()
    assert report.has_errors and "not a list of sentences" in report.errors[0].message


@pytest.mark.parametrize("table, words", [
    ("disabled = true", "switched off without a reason"),
    ("limit = 7", "severity must be one of warning, error, not None"),
])
def test_a_table_without_a_reason_or_a_severity_stops_the_gate(table, words):
    with pytest.raises(SettingsError, match=words):
        Gate(Settings.from_text(f"[finds_two]\n{table}"), _delivery(), checks=[finds_two])


def test_point_zero_is_not_a_point():
    with pytest.raises(ValueError, match="points 1 to 8"):
        serves(0)


def test_the_report_as_data_keeps_errors_and_warnings_apart():
    report = Gate(_only(finds_two, breaks), _delivery(), checks=[finds_two, breaks]).run()
    as_data = report.to_dict()
    assert [e["check"] for e in as_data["errors"]] == ["breaks"]
    assert [w["check"] for w in as_data["warnings"]] == ["finds_two", "finds_two"]


def test_rows_are_grouped_by_month_whatever_their_order():
    from views_crafdapi.gate.delivery import _Rows

    months = np.array([602, 600, 601, 600, 602, 601, 602])
    rows = _Rows(month_of_row=months, cell_of_row=np.arange(7), country_of_row=np.zeros(7),
                 admin1_of_row=np.zeros(7))
    assert list(rows.months) == [600, 601, 602]
    assert {m: sorted(rows.rows_of(m)) for m in (600, 601, 602)} == {600: [1, 3], 601: [2, 5], 602: [0, 4, 6]}


def test_each_target_is_read_from_its_own_array():
    ds = ForecastDataset(make_fao_df(n_months=2, targets=_TARGETS))
    forecast = Delivery.from_datasets(ds, ds, run_id=None, history_name=None).forecast
    history = Delivery.from_datasets(ds, ds, run_id=None, history_name=None).history
    first, second = (forecast.draws(t, 600) for t in _TARGETS)
    assert not np.array_equal(first, second)
    np.testing.assert_array_equal(second, ds._sample_array(_TARGETS[1])[forecast.rows.rows_of(600)])
    assert not np.array_equal(history.recorded(_TARGETS[0], 600), history.recorded(_TARGETS[1], 600))


def test_the_history_view_is_built_from_the_history_not_the_forecast():
    forecast = ForecastDataset(make_fao_df(n_cells=4, n_months=2, targets=_TARGETS))
    history = ForecastDataset(make_fao_df(n_cells=3, n_months=4, seed=5, targets=("pred_lr_ged_os",)))
    view = Delivery.from_datasets(forecast, history, run_id=None, history_name=None).history
    assert view.targets == ("pred_lr_ged_os",) and list(view.rows.months) == [600, 601, 602, 603]
    assert view.rows.rows_of(603).size == 3


def test_a_missing_place_column_is_empty_not_zero():
    from types import SimpleNamespace

    from views_crafdapi.gate.delivery import _rows_of

    geo = make_fao_df(targets=()).drop(columns=["admin1_gaul0_code"])
    rows = _rows_of(SimpleNamespace(geo_metadata=geo))
    assert np.isnan(rows.country_of_row).all() and not np.isnan(rows.admin1_of_row).any()
