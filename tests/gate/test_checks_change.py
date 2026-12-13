"""Story #397's checks (ADR-047 point 8): what changed since the delivery served before, read from
the small record the gate keeps of each delivery (gate/measurements.py)."""

import numpy as np
import pytest

from tests.gate import _build as b
from views_crafdapi.gate import Settings
from views_crafdapi.gate import checks as c
from views_crafdapi.gate.delivery import Delivery
from views_crafdapi.gate.measurements import KEEP, MeasurementStore, measure
from views_crafdapi.gate.settings import DEFAULT_SETTINGS

SHIPPED = Settings.from_file(DEFAULT_SETTINGS)
CHANGE_CHECKS = [c.run_is_newer_than_the_one_served, c.months_moved_on_by_one, c.world_total_changed_little,
                 c.few_countries_jumped, c.history_is_not_older_than_the_last, c.history_grew_by_one_month,
                 c.revisions_are_listed]


def limits(check, **override):
    return {**SHIPPED.of(check).limits, **override}


def _with_previous(current, previous_delivery):
    return Delivery(forecast=current.forecast, history=current.history, previous=measure(previous_delivery))


def _scaled(factor, months=(564, 565), run_id=b.RUN):
    """A forecast whose every cell has `factor` times the deaths of the default one."""
    def values(target, n, d):
        out = np.zeros((n, d))
        out[:, -1] = 200.0 * factor
        return out
    return b.forecast(months=months, run_id=run_id, values=values)


# --- the record and its store -------------------------------------------------------------------

def test_the_record_holds_names_months_and_totals_by_country():
    record = measure(b.delivery())
    assert record["run_id"] == b.RUN and record["forecast_months"] == [564, 565]
    assert record["history_name"] == b.HISTORY_NAME and record["history_months"] == [562, 563]
    # 4 cells, mean draw 200/10 = 20 each, all in country 10
    assert record["forecast_expected_deaths"]["pred_lr_ged_sb"]["564"] == {"10": pytest.approx(80.0)}
    assert record["recorded_deaths"]["lr_ged_os"]["563"] == {"10": 12.0}


def test_the_store_gives_back_the_newest_and_keeps_only_a_few(tmp_path):
    store = MeasurementStore(tmp_path)
    assert store.latest() is None
    for n in range(KEEP + 2):
        store.save({"run_id": f"r{n}"})
    assert store.latest() == {"run_id": f"r{KEEP + 1}"}
    assert len(list(tmp_path.glob("delivery_*.json"))) == KEEP and not list(tmp_path.glob("*.tmp"))


def test_without_a_previous_delivery_nothing_is_compared():
    for check in CHANGE_CHECKS:
        assert check(b.delivery(), limits(check)) == [], check.__name__


# --- the forecast ------------------------------------------------------------------------------

def test_an_older_run_than_the_one_served_is_reported():
    check = c.run_is_newer_than_the_one_served
    older = b.delivery(b.forecast(run_id="chrome_box_forecasting_20261125_040000"))
    assert "was made before" in check(_with_previous(older, b.delivery()), limits(check))[0]
    assert check(_with_previous(b.delivery(), older), limits(check)) == []
    assert check(_with_previous(b.delivery(), b.delivery()), limits(check)) == []    # the same run again


@pytest.mark.parametrize("months, ok", [((564, 565), True), ((565, 566), True), ((566, 567), False), ((563, 564), False)])
def test_the_forecast_moves_on_by_at_most_a_month(months, ok):
    check = c.months_moved_on_by_one
    now = b.delivery(b.forecast(months=months))
    assert (check(_with_previous(now, b.delivery()), limits(check)) == []) is ok


def test_a_world_total_that_doubles_is_reported():
    check = c.world_total_changed_little
    tripled = b.delivery(_scaled(3))
    found = check(_with_previous(tripled, b.delivery()), limits(check, smallest_world_total=10))
    assert len(found) == 6 and "went from 80 to 240" in found[0]       # 3 targets x 2 months
    assert check(_with_previous(b.delivery(_scaled(1.5)), b.delivery()), limits(check, smallest_world_total=10)) == []
    assert check(_with_previous(tripled, b.delivery()), limits(check, smallest_world_total=1000)) == []


def test_a_country_that_jumps_tenfold_is_reported():
    check = c.few_countries_jumped
    jumped = b.delivery(_scaled(20))
    found = check(_with_previous(jumped, b.delivery()), limits(check))
    assert "6 country-months changed by more than 10.0 times" in found[0] and "80.0 to 1,600.0" in found[0]
    assert check(_with_previous(b.delivery(_scaled(5)), b.delivery()), limits(check)) == []


def test_a_quiet_country_with_noticeable_expected_deaths_is_reported():
    check = c.quiet_places_stayed_quiet
    quiet_history = b.history(values=lambda t, m: np.zeros(m.size))
    found = check(b.delivery(history_view=quiet_history), limits(check))
    assert "1 countries without recorded deaths" in found[0] and "country 10" in found[0]
    assert check(b.delivery(), limits(check)) == []                     # it had recorded deaths


# --- the recorded deaths -----------------------------------------------------------------------

def test_older_recorded_deaths_than_those_served_are_reported():
    check = c.history_is_not_older_than_the_last
    older = b.delivery(history_view=b.history(name="historical_dataset_20261101_140000.parquet"))
    assert "are older than" in check(_with_previous(older, b.delivery()), limits(check))[0]


@pytest.mark.parametrize("months, ok", [((562, 563), True), ((563, 564), True), ((564, 565), False)])
def test_the_recorded_deaths_grow_by_at_most_a_month(months, ok):
    check = c.history_grew_by_one_month
    now = b.delivery(history_view=b.history(months=months))
    assert (check(_with_previous(now, b.delivery()), limits(check)) == []) is ok


def test_revisions_are_counted_and_old_ones_listed_apart():
    check = c.revisions_are_listed
    months = tuple(range(530, 564))
    before = b.delivery(history_view=b.history(months=months))
    def revised(target, month_of_row):
        out = np.full(month_of_row.size, 3.0)
        out[month_of_row == 535] = 30.0      # old: 28 months before the newest
        out[month_of_row == 560] = 30.0      # recent
        out[month_of_row == 563] = 99.0      # the newest month: stray events, not a revision
        return out
    now = b.delivery(history_view=b.history(months=months, values=revised))
    found = check(_with_previous(now, before), limits(check, smallest_change=50))
    assert found[0].startswith("6 country-months")          # 2 months x 3 targets, 4 cells x 27 = 108 each
    assert "3 of them are more than 24 months old" in found[1] and "535" in found[1]
    assert check(_with_previous(before, before), limits(check)) == []


def test_change_checks_without_history_step_aside():
    for check in (c.history_is_not_older_than_the_last, c.history_grew_by_one_month, c.revisions_are_listed,
                  c.quiet_places_stayed_quiet):
        assert check(_with_previous(b.delivery(history_view=None), b.delivery()), limits(check)) == []


def test_every_change_check_is_a_warning_in_the_shipped_settings():
    """Until real deliveries show what is normal; an older run may be a deliberate rollback."""
    severities = {SHIPPED.of(check).severity for check in CHANGE_CHECKS + [c.quiet_places_stayed_quiet]}
    assert severities == {"warning"}


def test_the_same_delivery_is_recorded_once(tmp_path):
    store = MeasurementStore(tmp_path)
    store.save({"run_id": "a", "history_name": "h1"})
    assert store.save({"run_id": "a", "history_name": "h1"}) is None
    assert store.save({"run_id": "b", "history_name": "h1"}) is not None
    assert len(list(tmp_path.glob("delivery_*.json"))) == 2


def test_a_damaged_record_is_skipped_for_the_one_before(tmp_path):
    store = MeasurementStore(tmp_path)
    store.save({"run_id": "a"})
    (tmp_path / "delivery_000002.json").write_text('{"run_id": "b", "cut sh')
    assert store.latest() == {"run_id": "a"}


def test_a_failed_write_leaves_no_scratch_file(tmp_path):
    with pytest.raises(TypeError):
        MeasurementStore(tmp_path).save({"run_id": "a", "not json": object()})
    assert list(tmp_path.iterdir()) == []


def test_a_target_that_vanished_is_reported():
    check = c.world_total_changed_little
    fewer = b.delivery(b.forecast(targets=("pred_lr_ged_sb", "pred_lr_ged_ns")))
    found = check(_with_previous(fewer, b.delivery()), limits(check))
    assert found == ["target pred_lr_ged_os was in the delivery before but is not in this one"]


# --- closing the gaps a mutation test found (story #397) -----------------------------------------

def _countries(values_by_country, months=(564, 565), cells=4):
    """A forecast whose cell i belongs to country codes[i] and has mean draw values_by_country[code]."""
    codes = list(values_by_country)
    country = [codes[i % len(codes)] for i in range(cells)] * len(months)
    def values(target, n, d):
        out = np.zeros((n, d))
        out[:, 0] = [values_by_country[country[i]] * d for i in range(n)]
        return out
    return b.forecast(months=months, cells=cells, country=country, values=values)


def test_a_world_total_that_collapses_is_reported():
    check = c.world_total_changed_little
    found = check(_with_previous(b.delivery(), b.delivery(_scaled(3))), limits(check, smallest_world_total=10))
    assert "went from 240 to 80" in found[0]


def test_world_totals_at_the_limits():
    check = c.world_total_changed_little
    assert check(_with_previous(b.delivery(_scaled(2)), b.delivery()), limits(check, smallest_world_total=10)) == []   # exactly 2x
    assert check(_with_previous(b.delivery(_scaled(3)), b.delivery()), limits(check, smallest_world_total=240))       # max equals the minimum


def test_a_country_that_falls_or_drops_out_is_reported():
    check = c.few_countries_jumped
    before = b.delivery(_countries({10: 100.0, 20: 100.0}))
    fell = b.delivery(_countries({10: 100.0, 20: 1.0}))
    assert "country 20: 200.0 to 2.0" in check(_with_previous(fell, before), limits(check))[0]
    gone = b.delivery(_countries({10: 100.0}))
    assert "country 20: 200.0 to 0.0" in check(_with_previous(gone, before), limits(check))[0]


def test_small_counts_are_not_judged_and_the_factor_is_a_boundary():
    check = c.few_countries_jumped
    assert check(_with_previous(b.delivery(_countries({10: 1.0})), b.delivery(_countries({10: 0.0}))),
                 limits(check, factor=2)) == []          # 4 deaths at most: below smallest_count 5
    nine = b.delivery(_countries({10: 2.25}))           # 9 deaths: (9+1)/(0+1) = 10, exactly the factor
    assert check(_with_previous(nine, b.delivery(_countries({10: 0.0}))), limits(check)) == []


def _history_series(months, value_of_month, cells=4, country=None):
    def values(target, month_of_row):
        return np.array([value_of_month(int(m)) for m in month_of_row], dtype=float)
    return b.history(months=months, cells=cells, values=values, country=country)


def test_downward_revisions_and_countries_gone_from_a_month_are_counted():
    check = c.revisions_are_listed
    months = tuple(range(550, 564))
    before = b.delivery(history_view=_history_series(months, lambda m: 50.0))
    lower = b.delivery(history_view=_history_series(months, lambda m: 10.0 if m == 555 else 50.0))
    assert check(_with_previous(lower, before), limits(check))[0].startswith("3 country-months")
    gone = b.delivery(history_view=_history_series(months, lambda m: 50.0,
                                                   country=[10, 10, 10, 10] * 13 + [30, 30, 30, 30]))
    # the last month's cells moved to country 30, but the last month is the stray one: not counted
    assert check(_with_previous(gone, before), limits(check)) == []


def test_the_previous_newest_month_is_skipped_on_its_own():
    """The delivery before held a stray newest month (563); now 563 is complete. Not a revision."""
    check = c.revisions_are_listed
    before = b.delivery(history_view=_history_series(tuple(range(550, 564)), lambda m: 1.0 if m == 563 else 50.0))
    now = b.delivery(history_view=_history_series(tuple(range(550, 565)), lambda m: 50.0))
    assert check(_with_previous(now, before), limits(check)) == []


def test_the_current_newest_month_is_skipped_on_its_own():
    check = c.revisions_are_listed
    before = b.delivery(history_view=_history_series(tuple(range(550, 565)), lambda m: 50.0))
    now = b.delivery(history_view=_history_series(tuple(range(550, 564)), lambda m: 1.0 if m == 563 else 50.0))
    assert check(_with_previous(now, before), limits(check)) == []


def test_the_shipped_smallest_revision():
    check = c.revisions_are_listed
    months = tuple(range(550, 564))
    before = b.delivery(history_view=_history_series(months, lambda m: 50.0))
    by_15 = b.delivery(history_view=_history_series(months, lambda m: 65.0 if m == 555 else 50.0))   # +60 per country
    by_10 = b.delivery(history_view=_history_series(months, lambda m: 60.0 if m == 555 else 50.0))   # +40 per country
    assert check(_with_previous(by_15, before), limits(check)) and check(_with_previous(by_10, before), limits(check)) == []


def test_a_revision_exactly_recent_months_old_is_not_old():
    check = c.revisions_are_listed
    months = tuple(range(530, 564))
    before = b.delivery(history_view=_history_series(months, lambda m: 50.0))
    now = b.delivery(history_view=_history_series(months, lambda m: 80.0 if m == 539 else 50.0))   # 563 - 539 = 24
    assert len(check(_with_previous(now, before), limits(check))) == 1


def test_the_same_history_again_is_not_older():
    check = c.history_is_not_older_than_the_last
    assert check(_with_previous(b.delivery(), b.delivery()), limits(check)) == []


def test_recorded_deaths_going_back_a_month_are_reported():
    check = c.history_grew_by_one_month
    back = b.delivery(history_view=b.history(months=(561, 562)))
    assert "moved by -1" in check(_with_previous(back, b.delivery()), limits(check))[0]


def test_quiet_means_no_deaths_within_the_years_set():
    check = c.quiet_places_stayed_quiet
    months = tuple(range(500, 564))                               # newest 563; five years back: after 503
    long_ago = b.delivery(history_view=_history_series(months, lambda m: 1.0 if m == 503 else 0.0))
    recently = b.delivery(history_view=_history_series(months, lambda m: 1.0 if m == 504 else 0.0))
    assert check(long_ago, limits(check)) and check(recently, limits(check)) == []


def test_the_quiet_level_is_a_boundary_and_the_whole_first_year_counts():
    check = c.quiet_places_stayed_quiet
    quiet = _history_series((562, 563), lambda m: 0.0)
    def first_year(level_per_month, months=tuple(range(564, 577))):
        def values(target, n, d):
            out = np.zeros((n, d))
            if target == "pred_lr_ged_sb":
                out[4:, 0] = level_per_month / 4 * d          # nothing in the first month
            return out
        return b.forecast(months=months, values=values)
    # sb only, 1 death a month in months 2..13; the first year (months 1..12) holds 11
    delivery = b.delivery(first_year(1.0), quiet)
    assert check(delivery, limits(check, level=11))           # exactly the level
    assert check(delivery, limits(check, level=12)) == []     # the 13th month is not in the first year


def test_the_same_run_with_new_recorded_deaths_is_recorded(tmp_path):
    store = MeasurementStore(tmp_path)
    store.save({"run_id": "a", "history_name": "h1"})
    assert store.save({"run_id": "a", "history_name": "h2"}) is not None


def test_cells_without_a_country_are_left_out_of_the_totals():
    record = measure(b.delivery(b.forecast(cells=4, country=[10, np.nan, 10, 10] * 2),
                                b.history(cells=4, country=[10, np.nan, 10, 10] * 2)))
    assert record["forecast_expected_deaths"]["pred_lr_ged_sb"]["564"] == {"10": pytest.approx(60.0)}
    assert record["recorded_deaths"]["lr_ged_sb"]["563"] == {"10": 9.0}


def test_missing_recorded_deaths_do_not_spoil_a_countrys_total():
    view = b.history(values=lambda t, m: np.where(np.arange(m.size) == 0, np.nan, 2.0))
    assert view.deaths_by_country("lr_ged_sb", 562) == {10: 6.0}



# --- the empirical round (#399) ------------------------------------------------------------------

def test_the_largest_jumps_are_the_examples():
    check = c.few_countries_jumped
    before = b.delivery(_countries({10: 100.0, 20: 1.0, 30: 2.0}, cells=3))
    now = b.delivery(_countries({10: 1.0, 20: 100.0, 30: 1000.0}, cells=3))
    found = check(_with_previous(now, before), limits(check, smallest_count=5))[0]
    # 3 targets x 2 months: the five largest changes are all country 30's (2 to 1,000)
    assert found.startswith("18 country-months") and found.count("country 30: 2.0 to 1,000.0") == 5


def test_the_shipped_floor_applies_to_the_larger_value():
    """A conflict starting or ending counts; a peaceful country swinging below the floor does not."""
    check = c.few_countries_jumped
    quiet, loud = b.delivery(_countries({10: 0.5})), b.delivery(_countries({10: 15.0}))   # 2 and 60 a month
    assert check(_with_previous(loud, quiet), limits(check))            # starts: 2 to 60
    assert check(_with_previous(quiet, loud), limits(check))            # ends: 60 to 2
    assert check(_with_previous(b.delivery(_countries({10: 10.0})), quiet), limits(check)) == []   # 2 to 40
