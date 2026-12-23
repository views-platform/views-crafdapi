"""Story #395's checks (ADR-047 points 1, 3, 4, 5): each passes on a good small delivery and fails
on a broken one, called on its own, as the design intends."""

import numpy as np
import pytest

from tests.gate import _build as b
from views_crafdapi.gate import Gate, Settings
from views_crafdapi.gate import checks as c
from views_crafdapi.gate.settings import DEFAULT_SETTINGS

SHIPPED = Settings.from_file(DEFAULT_SETTINGS)


def limits(check, **override):
    """The shipped limits of `check`, with test-sized overrides."""
    return {**SHIPPED.of(check).limits, **override}


# --- 1. What it is ------------------------------------------------------------------------------

@pytest.mark.parametrize("run_id, words", [
    (None, "does not have the agreed form"),
    ("chrome_box_20261221", "does not have the agreed form"),
    ("chrome_box_forecasting_20261341_040000", "no date and time that can be read"),
    ("rusty_bucket_forecasting_20261125_114242", "ensemble 'rusty_bucket'"),
])
def test_a_run_without_a_proper_name_or_from_another_ensemble_fails(run_id, words):
    check = c.run_is_named_dated_and_expected
    assert check(b.delivery(b.forecast()), limits(check)) == []
    assert words in check(b.delivery(b.forecast(run_id=run_id)), limits(check))[0]


def test_an_ensemble_name_with_digits_is_a_proper_name():
    check = c.run_is_named_dated_and_expected
    found = check(b.delivery(b.forecast(run_id="chrome_box2_forecasting_20261221_040000")), limits(check))
    assert found == ["the run comes from ensemble 'chrome_box2', not one of ['chrome_box']"]


def test_a_pattern_with_an_optional_time_does_not_break_the_check():
    check = c.run_is_named_dated_and_expected
    lim = limits(check, pattern=r"(?P<ensemble>[a-z_]+?)_forecasting_(?P<date>\d{8})(?:_(?P<time>\d{6}))?")
    assert "no date and time" in check(b.delivery(b.forecast(run_id="chrome_box_forecasting_20261221")), lim)[0]


def test_a_history_file_without_a_dated_name_fails():
    check = c.history_file_is_named_and_dated
    assert check(b.delivery(), limits(check)) == []
    assert check(b.delivery(history_view=b.history(name="history.parquet")), limits(check))
    assert check(b.delivery(history_view=None), limits(check)) == []   # no history: not this check's job


# --- 3. Form ------------------------------------------------------------------------------------

def test_missing_or_extra_targets_fail():
    check = c.targets_are_the_agreed_ones
    assert check(b.delivery(), limits(check)) == []
    found = check(b.delivery(b.forecast(targets=("pred_lr_ged_sb", "pred_lr_ged_xx"))), limits(check))
    assert "lacks target pred_lr_ged_ns" in found[0] and any("unexpected target pred_lr_ged_xx" in f for f in found)


def test_logarithms_instead_of_counts_fail():
    check = c.values_are_counts_not_logarithms
    assert check(b.delivery(), limits(check)) == []
    logs = b.forecast(values=lambda t, n, d: np.full((n, d), np.log1p(200)))
    assert "too small for counts" in check(b.delivery(logs), limits(check))[0]
    renamed = b.forecast(targets=("pred_ln_ged_sb",))
    assert "not named as a count" in check(b.delivery(renamed), limits(check))[0]


def test_history_targets_must_be_the_agreed_ones():
    check = c.history_columns_are_the_agreed_ones
    assert check(b.delivery(), limits(check)) == []
    assert "lack lr_ged_os" in check(b.delivery(history_view=b.history(targets=("lr_ged_sb", "lr_ged_ns"))), limits(check))[0]


# --- 4. Coverage --------------------------------------------------------------------------------

def test_too_few_or_gapped_forecast_months_fail():
    check = c.the_forecast_has_its_months
    assert check(b.delivery(b.forecast(months=(600, 601))), limits(check, months=2)) == []
    found = check(b.delivery(b.forecast(months=(600, 602))), limits(check, months=3))
    assert "has 2 months, not 3" in found[0] and "skips months [601]" in found[1]


def test_a_month_short_of_cells_fails():
    check = c.every_month_has_every_cell
    assert check(b.delivery(b.forecast(cells=4)), limits(check, cells=4)) == []
    assert "not 5" in check(b.delivery(b.forecast(cells=4)), limits(check, cells=5))[0]


def test_a_repeated_cell_is_not_counted_twice():
    check = c.every_month_has_every_cell
    view = b.forecast(cells=4)
    view.rows.cell_of_row[1] = view.rows.cell_of_row[0]     # 4 rows, 3 distinct cells in month 600
    assert "3 distinct cells in 4 rows" in check(b.delivery(view), limits(check, cells=4))[0]


def test_the_wrong_number_of_draws_fails_in_any_month():
    check = c.every_cell_has_its_draws
    assert check(b.delivery(b.forecast(draws=10)), limits(check, draws=10)) == []
    assert len(check(b.delivery(b.forecast(draws=10)), limits(check, draws=1024))) == 3   # every target
    view = b.forecast(months=(600, 601), draws=10)
    full = view._draws_of
    object.__setattr__(view, "_draws_of", lambda t: full(t))
    view._arrays["pred_lr_ged_sb"] = full("pred_lr_ged_sb")
    from views_crafdapi.gate.delivery import MonthSummary
    view._arrays[("summary", "pred_lr_ged_sb", 601)] = MonthSummary(4, 9, 200.0, 4, 0, {})   # month 601 short
    found = check(b.delivery(view), limits(check, draws=10))
    assert found == ["target pred_lr_ged_sb has 9 draws per cell in month 601 (1 months wrong), not 10"]


def test_cells_without_a_place_or_with_unknown_negative_codes_fail():
    check = c.every_cell_has_a_place
    good = b.forecast(cells=4, admin1=[1, 1, -3727, 2] * 2)
    assert check(b.delivery(good), limits(check)) == []
    bad = b.forecast(cells=4, country=[10, np.nan, 10, 10] * 2, admin1=[1, -5, np.nan, 2] * 2)
    found = check(b.delivery(bad), limits(check))
    assert "2 forecast rows have no country code" in found[0] and "2 forecast rows have no region code" in found[1]
    assert "[-5.0]" in found[2]
    near = b.forecast(cells=4, admin1=[1, 1, -3727.6, 2] * 2)
    assert "[-3727.6]" in check(b.delivery(near), limits(check))[0]


def test_a_delivery_without_recorded_deaths_is_reported():
    check = c.recorded_deaths_are_present
    assert check(b.delivery(), {}) == [] and check(b.delivery(history_view=None), {})


def test_history_months_must_start_right_and_run_without_a_gap():
    check = c.history_months_run_without_a_gap
    assert check(b.delivery(history_view=b.history(months=(121, 122, 123))), limits(check)) == []
    found = check(b.delivery(history_view=b.history(months=(122, 124))), limits(check))
    assert "start in month 122, not 121" in found[0] and "skip months [123]" in found[1]


def test_a_history_month_short_of_cells_fails():
    check = c.every_history_month_has_every_cell
    assert check(b.delivery(history_view=b.history(cells=4)), limits(check, cells=4)) == []
    assert "do not have 5 distinct cells" in check(b.delivery(history_view=b.history(cells=4)), limits(check, cells=5))[0]


# --- 5. Values ----------------------------------------------------------------------------------

def test_a_target_month_with_too_few_cells_with_deaths_fails():
    check = c.no_target_month_is_all_zero
    assert check(b.delivery(b.forecast(cells=4)), limits(check, fewest_cells=4)) == []
    def quiet_ns(target, n, d):
        out = np.zeros((n, d))
        if target != "pred_lr_ged_ns":
            out[:, 0] = 5.0
        return out
    found = check(b.delivery(b.forecast(cells=4, values=quiet_ns)), limits(check, fewest_cells=1))
    assert len(found) == 2 and all("pred_lr_ged_ns" in f and "only 0 cells" in f for f in found)


def test_a_target_month_of_tiny_fractions_has_no_cells_with_deaths():
    """#485: a draw of 0.001 is not a death. A target whose every draw is a tiny fraction is as
    empty as one of zeros, and fails the same way."""
    check = c.no_target_month_is_all_zero
    def fractional_ns(target, n, d):
        out = np.full((n, d), 0.001 if target == "pred_lr_ged_ns" else 0.0)
        if target != "pred_lr_ged_ns":
            out[:, 0] = 5.0
        return out
    found = check(b.delivery(b.forecast(cells=4, values=fractional_ns)), limits(check, fewest_cells=1))
    assert len(found) == 2 and all("pred_lr_ged_ns" in f and "only 0 cells" in f for f in found)


def test_a_draw_of_exactly_one_half_counts_as_a_death():
    """0.5 rounds to one death, so a target whose draws are 0.5 has cells with deaths."""
    check = c.no_target_month_is_all_zero
    found = check(b.delivery(b.forecast(cells=4, values=lambda t, n, d: np.full((n, d), 0.5))),
                  limits(check, fewest_cells=4))
    assert found == []


def test_cells_with_missing_draws_are_reported():
    check = c.few_rows_without_usable_draws
    assert check(b.delivery(), limits(check)) == []
    def some_missing(target, n, d):
        out = np.ones((n, d))
        out[0, 0] = np.nan
        return out
    assert "1 cells have missing" in check(b.delivery(b.forecast(values=some_missing)), limits(check, largest_share=0.1))[0]
    all_missing = b.forecast(values=lambda t, n, d: np.full((n, d), np.nan))
    assert "no cell has usable draws" in check(b.delivery(all_missing), limits(check))[0]


def test_negative_or_missing_recorded_deaths_fail():
    check = c.recorded_deaths_are_possible
    assert check(b.delivery(), {}) == []
    def bad(target, months):
        out = np.full(months.size, 2.0)
        out[0], out[1] = -1.0, np.nan
        return out
    found = check(b.delivery(history_view=b.history(values=bad, targets=("lr_ged_sb",))), {})
    assert found == ["lr_ged_sb: 1 recorded values are negative", "lr_ged_sb: 1 recorded values are missing"]


def test_fractional_recorded_deaths_are_reported():
    check = c.recorded_deaths_are_whole_numbers
    assert check(b.delivery(), {}) == []
    fractional = b.history(values=lambda t, m: np.full(m.size, 2.5), targets=("lr_ged_sb",))
    assert "8 recorded values are not whole numbers" in check(b.delivery(history_view=fractional), {})[0]


def test_a_month_far_quieter_than_its_year_is_reported():
    check = c.complete_months_look_complete
    months = tuple(range(500, 515))      # 15 months; month 513 has few deaths, 514 is the newest
    def counts(target, month_of_row):
        out = np.where(np.arange(month_of_row.size) % 4 == 0, 0.0, 1.0)     # 3 of 4 cells
        out[month_of_row == 513] = 0.0
        out[(month_of_row == 513) & (np.arange(month_of_row.size) % 4 == 1)] = 1.0   # 1 of 4 cells
        return out
    view = b.history(months=months, values=counts)
    found = check(b.delivery(history_view=view), limits(check))
    assert len(found) == 1 and "recorded month 513 has 1 cells" in found[0]
    calm = b.history(months=months)
    assert check(b.delivery(history_view=calm), limits(check)) == []


def test_the_year_before_is_twelve_calendar_months_not_twelve_entries():
    """With months missing (H7's business), the window must not reach further back than a year."""
    check = c.complete_months_look_complete
    months = tuple(range(480, 495)) + tuple(range(500, 514))
    def busy_then_quiet(target, month_of_row):
        return np.where(month_of_row < 495, 1.0, np.where(np.arange(month_of_row.size) % 4 == 0, 1.0, 0.0))
    # Months 500 to 512 have 1 cell with deaths; 480 to 494 had 4. A positional window would compare
    # month 505 with 493 to 504; a calendar window has too few months before 512 to judge.
    assert check(b.delivery(history_view=b.history(months=months, values=busy_then_quiet)), limits(check)) == []


def test_an_infinite_recorded_value_is_not_counted_as_a_death():
    view = b.history(months=(598,), values=lambda t, m: np.array([np.inf, 0.0, 0.0, 1.0]))
    assert view.cells_with_deaths(598) == 1


def test_the_newest_month_is_not_judged_here():
    """Its emptiness is the month checks' business (#396), not this check's."""
    check = c.complete_months_look_complete
    months = tuple(range(500, 514))
    def newest_empty(target, month_of_row):
        return np.where(month_of_row == 513, 0.0, 1.0)
    assert check(b.delivery(history_view=b.history(months=months, values=newest_empty)), limits(check)) == []


# --- the part each check judges ----------------------------------------------------------------

def test_history_checks_judge_the_history_and_forecast_checks_the_forecast():
    """An error about the history alone must not hold back the forecast (ADR-046 §5)."""
    history_checks = {"history_file_is_named_and_dated", "history_columns_are_the_agreed_ones",
                      "recorded_deaths_are_present", "history_months_run_without_a_gap",
                      "every_history_month_has_every_cell", "recorded_deaths_are_possible",
                      "recorded_deaths_are_whole_numbers", "complete_months_look_complete"}
    history_checks |= {"last_complete_month_follows_the_20th_rule", "history_is_not_older_than_the_last",
                       "history_grew_by_one_month", "revisions_are_listed", "recorded_months_reach_the_forecast"}
    both = {"forecast_starts_after_the_last_complete_month", "same_cells_in_both", "quiet_places_stayed_quiet",
            "forecast_starts_after_the_last_complete_recorded_month"}
    for check in c.ALL_CHECKS:
        expected = "history" if check.__name__ in history_checks else "both" if check.__name__ in both else "forecast"
        assert check.part == expected, check.__name__


def _small_tables(**changes):
    """The shipped settings, with limits sized to the small test delivery."""
    small = {"the_forecast_has_its_months": {"months": 2}, "every_month_has_every_cell": {"cells": 4},
             "every_cell_has_its_draws": {"draws": 10}, "history_months_run_without_a_gap": {"first_month": 562},
             "every_history_month_has_every_cell": {"cells": 4}, "no_target_month_is_all_zero": {"fewest_cells": 4}}
    tables = {}
    for check in c.ALL_CHECKS:
        s = SHIPPED.of(check)
        tables[check.__name__] = {"severity": s.severity, **s.limits, **small.get(check.__name__, {}),
                                  **changes.get(check.__name__, {})}
    return tables


def test_a_broken_history_refuses_the_history_not_the_forecast():
    broken = _small_tables(history_months_run_without_a_gap={"first_month": 121})
    report = Gate(Settings(broken), b.delivery()).run()
    assert [f.check for f in report.errors] == ["history_months_run_without_a_gap"]
    assert report.history_refused and not report.forecast_refused


def test_a_broken_forecast_refuses_the_forecast():
    report = Gate(Settings(_small_tables(every_cell_has_its_draws={"draws": 1024})), b.delivery()).run()
    assert report.forecast_refused and not report.history_refused


# --- all of them together, through the gate ---------------------------------------------------

def test_the_shipped_gate_passes_a_good_delivery_of_the_agreed_shape():
    """With limits sized to a small delivery, every story-2 check passes: no false alarms."""
    report = Gate(Settings(_small_tables()), b.delivery()).run()
    assert report.findings == () and len(report.checks_run) == len(c.ALL_CHECKS)


# --- closing the gaps a mutation test found (story #395) -----------------------------------------

from views_crafdapi.gate.delivery import ForecastView, HistoryView, _Rows   # noqa: E402
from views_crafdapi.gate.report import Finding, Report   # noqa: E402


def _with_rows(view, month_of_row, cell_of_row):
    """The same view, with its rows replaced (for duplicated or odd rows)."""
    n = len(month_of_row)
    rows = _Rows(month_of_row=np.asarray(month_of_row), cell_of_row=np.asarray(cell_of_row),
                 country_of_row=np.full(n, 10.0), admin1_of_row=np.full(n, 1.0))
    if isinstance(view, ForecastView):
        return ForecastView(run_id=view.run_id, targets=view.targets, rows=rows, _draws_of=view._draws_of)
    return HistoryView(name=view.name, record=view.record, targets=view.targets, rows=rows, _values_of=view._values_of)


def test_a_name_with_anything_after_it_is_not_the_agreed_form():
    assert c.run_is_named_dated_and_expected(b.delivery(b.forecast(run_id=b.RUN + "x")),
                                             limits(c.run_is_named_dated_and_expected))
    named = b.history(name=b.HISTORY_NAME + ".bak")
    assert c.history_file_is_named_and_dated(b.delivery(history_view=named), limits(c.history_file_is_named_and_dated))


def test_a_history_name_with_an_impossible_date_fails():
    named = b.history(name="historical_dataset_20261341_140000.parquet")
    assert c.history_file_is_named_and_dated(b.delivery(history_view=named), limits(c.history_file_is_named_and_dated))


def test_the_largest_plausible_draw_is_a_boundary_not_a_failure():
    check = c.values_are_counts_not_logarithms
    exactly = b.forecast(values=lambda t, n, d: np.full((n, d), 100.0))
    just_below = b.forecast(values=lambda t, n, d: np.full((n, d), 99.0))
    assert check(b.delivery(exactly), limits(check)) == [] and check(b.delivery(just_below), limits(check))


def test_counts_in_any_month_are_found_not_only_in_the_first():
    check = c.values_are_counts_not_logarithms
    def logs_then_counts(target, n, d):
        out = np.full((n, d), 5.0)
        out[n // 2:, 0] = 300.0     # the second month holds counts
        return out
    assert check(b.delivery(b.forecast(values=logs_then_counts)), limits(check)) == []


def test_extra_history_columns_fail():
    check = c.history_columns_are_the_agreed_ones
    extra = b.history(targets=b.HISTORY_TARGETS + ("lr_ged_xx",))
    assert "unexpected lr_ged_xx" in check(b.delivery(history_view=extra), limits(check))[0]


def test_too_many_forecast_months_or_draws_fail():
    assert c.the_forecast_has_its_months(b.delivery(b.forecast(months=(600, 601, 602))),
                                         limits(c.the_forecast_has_its_months, months=2))
    assert c.every_cell_has_its_draws(b.delivery(b.forecast(draws=12)), limits(c.every_cell_has_its_draws, draws=10))


def test_a_cell_repeated_in_a_month_fails_even_when_every_cell_is_present():
    view = _with_rows(b.forecast(cells=4), [600] * 5 + [601] * 4, [100, 101, 102, 103, 103, 100, 101, 102, 103])
    assert "4 distinct cells in 5 rows" in c.every_month_has_every_cell(b.delivery(view), limits(c.every_month_has_every_cell, cells=4))[0]
    history = _with_rows(b.history(cells=4), [598] * 4 + [599] * 4, [100, 101, 102, 102, 100, 101, 102, 103])
    assert c.every_history_month_has_every_cell(b.delivery(history_view=history),
                                                limits(c.every_history_month_has_every_cell, cells=4))


def test_region_code_zero_is_not_an_unexplained_negative_code():
    view = b.forecast(cells=4, admin1=[0, 1, 1, 1] * 2)
    assert c.every_cell_has_a_place(b.delivery(view), limits(c.every_cell_has_a_place)) == []


def test_a_history_that_starts_too_early_fails():
    early = b.history(months=(120, 121, 122))
    assert "start in month 120" in c.history_months_run_without_a_gap(b.delivery(history_view=early),
                                                                       limits(c.history_months_run_without_a_gap))[0]


def test_the_largest_share_of_missing_draws_is_a_boundary():
    check = c.few_rows_without_usable_draws
    def one_of_eight_rows(target, n, d):
        out = np.ones((n, d))
        out[0, 0] = np.nan         # 1 of 4 cells in month 600: exactly a quarter
        return out
    assert check(b.delivery(b.forecast(values=one_of_eight_rows)), limits(check, largest_share=0.25)) == []


def test_zero_recorded_deaths_are_possible_and_infinite_ones_are_not():
    check = c.recorded_deaths_are_possible
    zeros = b.history(values=lambda t, m: np.zeros(m.size), targets=("lr_ged_sb",))
    assert check(b.delivery(history_view=zeros), {}) == []
    infinite = b.history(values=lambda t, m: np.where(np.arange(m.size) == 0, np.inf, 1.0), targets=("lr_ged_sb",))
    assert check(b.delivery(history_view=infinite), {}) == ["lr_ged_sb: 1 recorded values are missing"]


def test_a_missing_recorded_value_is_not_counted_as_a_fraction():
    missing = b.history(values=lambda t, m: np.where(np.arange(m.size) == 0, np.nan, 2.0), targets=("lr_ged_sb",))
    assert c.recorded_deaths_are_whole_numbers(b.delivery(history_view=missing), {}) == []


def _months_with_cells(counts_by_month):
    """A history whose months have the given numbers of cells with deaths, out of 100 cells."""
    months = tuple(counts_by_month)
    def values(target, month_of_row):
        out = np.zeros(month_of_row.size)
        for m, k in counts_by_month.items():
            idx = np.flatnonzero(month_of_row == m)[:k]
            out[idx] = 1.0
        return out
    return b.history(months=months, cells=100, values=values)


def test_a_month_is_judged_only_with_a_full_year_before_it():
    check = c.complete_months_look_complete
    eleven = {m: 50 for m in range(500, 511)} | {511: 5, 512: 50}
    twelve = {m: 50 for m in range(500, 512)} | {512: 5, 513: 50}
    assert check(b.delivery(history_view=_months_with_cells(eleven)), limits(check)) == []
    assert "recorded month 512 has 5 cells" in check(b.delivery(history_view=_months_with_cells(twelve)), limits(check))[0]


def test_the_share_of_the_years_median_is_the_limit():
    check = c.complete_months_look_complete
    above_half = {m: 50 for m in range(500, 512)} | {512: 30, 513: 50}     # 60% of the median
    assert check(b.delivery(history_view=_months_with_cells(above_half)), limits(check)) == []


def test_the_year_is_judged_by_its_median_not_its_mean():
    check = c.complete_months_look_complete
    one_big_month = {m: 10 for m in range(500, 511)} | {511: 100, 512: 6, 513: 10}   # median 10, mean 17.5
    assert check(b.delivery(history_view=_months_with_cells(one_big_month)), limits(check)) == []


def test_deaths_in_any_target_count_for_the_cell():
    view = b.history(months=(563,), values=lambda t, m: np.array([0, 0, 0, 1.0]) if t == "lr_ged_os" else np.zeros(4))
    assert view.cells_with_deaths(563) == 1


def test_an_infinite_draw_is_not_the_largest_draw():
    view = b.forecast(values=lambda t, n, d: np.where(np.arange(n)[:, None] == 0, np.inf, 5.0) * np.ones((n, d)))
    assert view.month_summary("pred_lr_ged_sb", 564).largest == 5.0


def test_an_error_about_both_parts_refuses_the_forecast_not_only_the_history():
    report = Report(findings=(Finding("x", 6, "both", "error", "starts a month late"),))
    assert report.forecast_refused and not report.history_refused


def test_a_missing_history_is_served_as_the_shipped_settings_say():
    """With the shipped settings, no recorded deaths is a warning: the forecast is still served."""
    tables = _small_tables()
    report = Gate(Settings(tables), b.delivery(history_view=None)).run()
    assert not report.has_errors and [w.check for w in report.warnings] == ["recorded_deaths_are_present"]
