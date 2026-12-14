"""Story #396's checks (ADR-047 points 6 and 7): the right months by the 20th rule, and the parts of
a delivery agreeing. Each passes on a good small delivery and fails on a broken one."""

import numpy as np
import pytest

from tests.gate import _build as b
from views_crafdapi.gate import Settings
from views_crafdapi.gate import checks as c
from views_crafdapi.gate.settings import DEFAULT_SETTINGS

SHIPPED = Settings.from_file(DEFAULT_SETTINGS)


def limits(check, **override):
    return {**SHIPPED.of(check).limits, **override}


# --- the 20th rule, by the run's date -----------------------------------------------------------

@pytest.mark.parametrize("made, first, ok", [
    ("20261201", 563, True),    # before the 20th: the month before (November)
    ("20261201", 564, False),   # the run served today (#383): one month late
    ("20261219", 563, True),
    ("20261220", 563, True),    # on the update day: either
    ("20261220", 564, True),
    ("20261221", 564, True),    # the day after, inside the margin: either
    ("20261221", 563, True),
    ("20261222", 564, True),    # after: its own month
    ("20261222", 563, False),
    ("20270105", 564, True),    # January, before the 20th: December
])
def test_the_forecasts_first_month_follows_the_runs_date(made, first, ok):
    check = c.first_month_follows_the_20th_rule
    view = b.forecast(months=(first, first + 1), run_id=f"chrome_box_forecasting_{made}_044415")
    assert (check(b.delivery(view), limits(check)) == []) is ok


def test_a_run_without_a_readable_date_cannot_be_judged():
    check = c.first_month_follows_the_20th_rule
    assert "cannot be read" in check(b.delivery(b.forecast(run_id="chrome_box_forecasting")), limits(check))[0]


# --- the 20th rule, by the history's date -------------------------------------------------------

@pytest.mark.parametrize("months, ok, words", [
    ((561, 562), True, None),               # complete to October, gathered on 1 December
    ((561, 562, 563), True, None),          # plus November's stray events: normal
    ((560, 561), False, "end in month 561, before the last complete month 562"),
    ((562, 563, 564), False, "reach month 564, beyond"),
])
def test_the_recorded_deaths_reach_the_last_complete_month(months, ok, words):
    check = c.last_complete_month_follows_the_20th_rule
    view = b.history(months=months, name="historical_dataset_20261201_144054.parquet")
    found = check(b.delivery(history_view=view), limits(check))
    assert (found == []) is ok and (ok or words in found[0])


# --- X1: the check that would have stopped #383 -------------------------------------------------

def test_the_delivery_of_1_december_2026_is_refused():
    """Its forecast starts in December (564); its recorded deaths, gathered on 1 December, are
    complete to October (562). It must start in November."""
    check = c.forecast_starts_after_the_last_complete_month
    december = b.delivery(b.forecast(months=(564, 565), run_id="chrome_box_forecasting_20261201_044415"),
                          b.history(months=(561, 562, 563), name="historical_dataset_20261201_144054.parquet"))
    found = check(december, limits(check))
    assert "starts in month 564" in found[0] and "complete only to month 562" in found[0]
    assert c.first_month_follows_the_20th_rule(december, limits(c.first_month_follows_the_20th_rule))


def test_a_run_corrected_by_hand_passes():
    """The same delivery made with the first month set to November (views-models#805)."""
    check = c.forecast_starts_after_the_last_complete_month
    corrected = b.delivery(b.forecast(months=(563, 564), run_id="chrome_box_forecasting_20261214_040000"),
                           b.history(months=(561, 562, 563), name="historical_dataset_20261214_140000.parquet"))
    assert check(corrected, limits(check)) == []
    assert c.first_month_follows_the_20th_rule(corrected, limits(c.first_month_follows_the_20th_rule)) == []


def test_without_history_the_first_month_is_judged_by_the_run_alone():
    assert c.forecast_starts_after_the_last_complete_month(b.delivery(history_view=None),
                                                          limits(c.forecast_starts_after_the_last_complete_month)) == []


# --- 7. The parts agree -------------------------------------------------------------------------

def test_a_cell_that_changes_country_between_months_fails():
    check = c.places_are_the_same_every_month
    assert check(b.delivery(), {}) == []
    moved = b.forecast(cells=4, country=[10, 10, 20, 20, 10, 10, 20, 10])     # cell 103 moves
    assert check(b.delivery(moved), {}) == ["1 forecast cells change country between months"]
    regions = b.forecast(cells=4, admin1=[1, 1, 2, 2, 1, 2, 2, 2])           # cell 101 moves region
    assert check(b.delivery(regions), {}) == ["1 forecast cells change region between months"]


def test_the_forecast_and_the_history_must_cover_the_same_cells_and_places():
    check = c.same_cells_in_both
    assert check(b.delivery(), {}) == []
    fewer = b.history(cells=3)
    assert "1 forecast cells have no recorded deaths, e.g. [103]" in check(b.delivery(history_view=fewer), {})[0]
    more = b.history(cells=5)
    assert "1 cells with recorded deaths are not forecast, e.g. [104]" in check(b.delivery(history_view=more), {})[0]
    elsewhere = b.history(cells=4, country=[10, 10, 10, 10, 10, 10, 10, 30])
    assert "1 cells have a different country" in check(b.delivery(history_view=elsewhere), {})[0]


def test_a_gap_between_the_recorded_and_the_forecast_months_fails():
    check = c.recorded_months_reach_the_forecast
    assert check(b.delivery(), {}) == []
    behind = b.history(months=(560, 561))
    assert "months 562 to 563 with neither" in check(b.delivery(history_view=behind), {})[0]


def test_the_396_checks_step_aside_without_history():
    for check in (c.last_complete_month_follows_the_20th_rule, c.same_cells_in_both,
                  c.recorded_months_reach_the_forecast):
        assert check(b.delivery(history_view=None), limits(check)) == []


def test_a_forecast_starting_earlier_than_the_history_allows_is_not_refused_here():
    """Run made 19 December (starts in November), history gathered 22 December (complete to
    November): the recorded deaths are cut at November, so nothing is wrong for a partner."""
    check = c.forecast_starts_after_the_last_complete_month
    straddling = b.delivery(b.forecast(months=(563, 564), run_id="chrome_box_forecasting_20261219_230000"),
                            b.history(months=(562, 563), name="historical_dataset_20261222_010000.parquet"))
    assert check(straddling, limits(check)) == []
    assert c.first_month_follows_the_20th_rule(straddling, limits(c.first_month_follows_the_20th_rule)) == []


def test_a_badly_named_history_does_not_refuse_the_forecast():
    """The bad name is the history checks' finding; the forecast is judged by its run's date."""
    check = c.forecast_starts_after_the_last_complete_month
    unnamed = b.delivery(history_view=b.history(name="historical_dataset_20261225.parquet"))
    assert check(unnamed, limits(check)) == []
    assert c.last_complete_month_follows_the_20th_rule(unnamed, limits(c.last_complete_month_follows_the_20th_rule))


def test_an_empty_delivery_is_not_called_a_date_problem():
    empty = b.delivery(b.forecast(months=()), b.history(months=()))
    assert c.first_month_follows_the_20th_rule(empty, limits(c.first_month_follows_the_20th_rule)) == []
    assert c.last_complete_month_follows_the_20th_rule(empty, limits(c.last_complete_month_follows_the_20th_rule)) == []


def test_a_cell_with_three_countries_is_one_cell_that_moved():
    moved = b.forecast(months=(564, 565, 566), cells=2, country=[10, 10, 10, 20, 10, 30])
    assert c.places_are_the_same_every_month(b.delivery(moved), {}) == ["1 forecast cells change country between months"]


def test_the_shipped_20th_rule_is_the_same_in_every_check():
    """The rule's numbers are written in three tables; a change to one alone would make the checks
    contradict each other, so the shipped file keeps them equal."""
    tables = [SHIPPED.of(check).limits for check in (c.first_month_follows_the_20th_rule,
              c.last_complete_month_follows_the_20th_rule, c.forecast_starts_after_the_last_complete_month)]
    assert len({(t["update_day"], t["margin_days"]) for t in tables}) == 1
    assert tables[1]["date_pattern"] == tables[2]["date_pattern"]


# --- closing the gaps a mutation test found (story #396) -----------------------------------------

_ON_THE_20TH = "historical_dataset_20261220_120000.parquet"    # complete to October or November


@pytest.mark.parametrize("months, ok", [((561, 562), True), ((562, 563, 564), True), ((560, 561), False)])
def test_a_history_gathered_on_the_update_day_may_be_complete_to_either_month(months, ok):
    check = c.last_complete_month_follows_the_20th_rule
    view = b.history(months=months, name=_ON_THE_20TH)
    assert (check(b.delivery(history_view=view), limits(check)) == []) is ok


def test_on_the_update_day_the_later_complete_month_counts_for_the_forecast():
    check = c.forecast_starts_after_the_last_complete_month
    delivery = b.delivery(b.forecast(months=(564, 565)), b.history(months=(562, 563), name=_ON_THE_20TH))
    assert check(delivery, limits(check)) == []


def test_cells_without_a_region_are_not_cells_that_moved():
    view = b.forecast(cells=4, admin1=[np.nan] * 8)
    assert c.places_are_the_same_every_month(b.delivery(view), {}) == []


def test_cells_without_a_region_in_both_parts_are_not_a_difference():
    both_unknown = b.delivery(b.forecast(cells=4, admin1=[np.nan, 1, 1, 1] * 2),
                              b.history(cells=4, admin1=[np.nan, 1, 1, 1] * 2))
    assert c.same_cells_in_both(both_unknown, {}) == []


def test_a_cell_in_another_region_only_is_a_difference():
    other_region = b.delivery(b.forecast(cells=4), b.history(cells=4, admin1=[1, 1, 1, 1, 1, 1, 1, 9]))
    assert c.same_cells_in_both(other_region, {}) == ["1 cells have a different region in the forecast and the "
                                                      "recorded deaths, e.g. [103]"]


def test_the_forecasts_first_month_is_the_one_compared_with_the_history():
    from tests.gate.test_checks_identity_coverage_values import _with_rows
    forecast = _with_rows(b.forecast(cells=4), [564] * 4 + [565] * 4, [100, 101, 102, 103, 100, 101, 102, 199])
    assert c.same_cells_in_both(b.delivery(forecast), {}) == []


def test_a_gap_of_one_month_fails():
    one_month_short = b.delivery(b.forecast(months=(564, 565)), b.history(months=(561, 562)))
    assert "months 563 to 563" in c.recorded_months_reach_the_forecast(one_month_short, {})[0]


def test_the_data_check_refuses_and_the_date_checks_explain_in_the_shipped_settings():
    """#415: the recorded deaths decide whether a late-starting forecast is served; the dates in
    names, which a late UCDP update can fool, only warn."""
    assert SHIPPED.of(c.forecast_starts_after_the_last_complete_recorded_month).severity == "error"
    for check in (c.first_month_follows_the_20th_rule, c.last_complete_month_follows_the_20th_rule,
                  c.forecast_starts_after_the_last_complete_month):
        assert SHIPPED.of(check).severity == "warning", check.__name__



# --- #415: the newest recorded month judged by its data ------------------------------------------

def _history_ending(newest, newest_cells, months_before=12, cells=4, name=b.HISTORY_NAME):
    """Recorded deaths from `newest - months_before` to `newest`: every cell has deaths in each month
    before the newest; in the newest, only the first `newest_cells` cells do."""
    months = tuple(range(newest - months_before, newest + 1))
    def values(target, month_of_row):
        out = np.ones(month_of_row.size)
        newest_rows = np.flatnonzero(month_of_row == newest)
        out[newest_rows[newest_cells:]] = 0.0
        return out
    return b.history(months=months, cells=cells, values=values, name=name)


DATA = c.forecast_starts_after_the_last_complete_recorded_month


@pytest.mark.parametrize("newest, newest_cells, first, ok", [
    (563, 1, 564, False),    # December 2026: November is stray, so the forecast must start in November
    (563, 1, 563, True),     # the same delivery, corrected by hand
    (563, 20, 564, True),    # November complete: December is right
    (563, 2, 564, True),     # 2 of 20 cells: exactly 10%, complete (the limit is inclusive)
    (563, 1, 565, True),     # history lags two months: the history's problem, not judged here
    (563, 1, 562, True),     # earlier than needed: no stray month is served as recorded
])
def test_the_newest_month_is_judged_by_its_cells_with_deaths(newest, newest_cells, first, ok):
    delivery = b.delivery(b.forecast(months=(first, first + 1)), _history_ending(newest, newest_cells, cells=20))
    found = DATA(delivery, limits(DATA))
    assert (found == []) is ok, found


def test_a_late_update_cannot_hide_a_late_start():
    """The run is dated the 22nd, after the update day and its margin, so the date checks expect it
    to start in its own month. But UCDP's update was late: the history's newest month is stray. The
    data check refuses; the date checks, now warnings, do not."""
    run = "chrome_box_forecasting_20261222_040000"
    history = _history_ending(563, 1, cells=20, name="historical_dataset_20261222_010000.parquet")
    delivery = b.delivery(b.forecast(months=(564, 565), run_id=run), history)
    assert c.first_month_follows_the_20th_rule(delivery, limits(c.first_month_follows_the_20th_rule)) == []
    assert "month 563 has 1 cells with deaths against a median of 20" in DATA(delivery, limits(DATA))[0]


def test_without_deaths_in_the_year_before_the_newest_month_counts_as_complete():
    quiet = b.history(months=tuple(range(551, 564)), values=lambda t, m: np.zeros(m.size))
    assert DATA(b.delivery(b.forecast(months=(564, 565)), quiet), limits(DATA)) == []


def test_the_data_check_steps_aside_without_history_or_months():
    assert DATA(b.delivery(history_view=None), limits(DATA)) == []
    assert DATA(b.delivery(b.forecast(months=())), limits(DATA)) == []


def test_a_history_shorter_than_a_year_is_not_judged():
    short = _history_ending(563, 1, months_before=11, cells=20)
    assert DATA(b.delivery(b.forecast(months=(564, 565)), short), limits(DATA)) == []



def _history_with_counts(counts_by_month: dict, cells=40):
    """Recorded deaths where month m has deaths in its first counts_by_month[m] cells."""
    months = tuple(sorted(counts_by_month))
    def values(target, month_of_row):
        out = np.zeros(month_of_row.size)
        for m, n in counts_by_month.items():
            out[np.flatnonzero(month_of_row == m)[:n]] = 1.0
        return out
    return b.history(months=months, cells=cells, values=values)


def test_the_usual_count_is_the_median_of_exactly_the_twelve_months_before():
    """Eleven months of 20 cells and one of 40: median 20, mean 21.7, max 40, min 20. A newest month
    of 2.1 cells would be stray against any of them; 3 cells is stray only against the mean (>2.17)
    or the max (>4) if they were used. Month 550, outside the window, has 0 cells: counting it
    would make the median 20 still but the min 0."""
    counts = {m: 20 for m in range(551, 563)}
    counts[555] = 40
    counts[550] = 0
    counts[563] = 2           # 10% of the median 20: complete; below 10% of the mean or the max
    delivery = b.delivery(b.forecast(months=(564, 565)), _history_with_counts(counts))
    assert DATA(delivery, limits(DATA)) == []
    counts[563] = 1           # 5%: stray against the median; and not saved by a min of 0
    delivery = b.delivery(b.forecast(months=(564, 565)), _history_with_counts(counts))
    assert DATA(delivery, limits(DATA)) == [
        "the forecast starts in month 564, but month 563 has 1 cells with deaths against a median of 20 "
        "in the year before: it holds only stray events, so month 562 is the last complete one and the "
        "forecast must start in month 563"]


def test_just_under_the_shipped_limit_is_stray():
    counts = {m: 100 for m in range(551, 563)}
    counts[563] = 9           # 9% of 100
    delivery = b.delivery(b.forecast(months=(564, 565)), _history_with_counts(counts, cells=100))
    assert DATA(delivery, limits(DATA))


def test_a_history_without_months_is_not_judged():
    assert DATA(b.delivery(b.forecast(months=(564, 565)), b.history(months=())), limits(DATA)) == []


def test_neither_the_least_month_nor_a_thirteenth_month_sets_the_usual_count():
    """Six months of 10 cells and six of 30: median 20, least 10. Month 550, outside the year, has
    0 cells: counted, the median would fall to 10. A newest month of 1 cell is 5% of 20: stray. Against
    10 (the least, or the median with month 550) it would be exactly 10%: complete."""
    counts = {m: (10 if m % 2 else 30) for m in range(551, 563)}
    counts[550], counts[563] = 0, 1
    delivery = b.delivery(b.forecast(months=(564, 565)), _history_with_counts(counts))
    assert DATA(delivery, limits(DATA))
