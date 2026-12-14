"""The gate's checks (ADR-047). One small function each, beside the gate, testable on its own.

A check takes the delivery and its own limits from the settings file, and returns a list of
problems, each a sentence; an empty list means all is well. It never raises for bad data: bad data
is expected, and is what the check is for. Each check is marked with the ADR-047 point it serves:

    @serves(6, part="both")
    def forecast_starts_after_the_last_complete_month(delivery, limits) -> list[str]: ...

Adding a check: write the function here, add it to ALL_CHECKS, and give it a table in gate.toml.
The names F1, H7 and so on are the draft list's, on issue #384.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Callable, Optional

import numpy as np

from views_crafdapi.gate.report import PARTS


def serves(point: int, part: str = "forecast") -> Callable:
    """Mark a check with the ADR-047 point (1 to 8) it serves, and the part of the delivery it
    judges: "forecast", "history" or "both". The report shows both."""
    if not 1 <= point <= 8:
        raise ValueError(f"ADR-047 has points 1 to 8, not {point}")
    if part not in PARTS:
        raise ValueError(f"a check judges one of {PARTS}, not {part!r}")

    def mark(check: Callable) -> Callable:
        check.point, check.part = point, part
        return check
    return mark


# --- helpers: read a name; never judge ---------------------------------------------------------

def _named(name: Optional[str], pattern: str) -> Optional[re.Match]:
    return re.fullmatch(pattern, name) if name else None


def _date_in(match: re.Match) -> Optional[datetime]:
    """The date and time a name carries (groups `date`, YYYYMMDD, and `time`, HHMMSS), or None."""
    try:
        return datetime.strptime(match["date"] + match["time"], "%Y%m%d%H%M%S")
    except (IndexError, TypeError, ValueError):   # a group missing, or optional and unmatched
        return None


def _months_missing(months: np.ndarray) -> list[int]:
    if months.size == 0:
        return []
    return sorted(set(range(int(months.min()), int(months.max()) + 1)) - {int(m) for m in months})


# --- 1. What it is ------------------------------------------------------------------------------

@serves(1)
def run_is_named_dated_and_expected(delivery, limits) -> list[str]:
    """F1 and F2: the run's name has the agreed form, the date and time in it can be read, and the
    ensemble it names is one we serve. One check, so the name's form is written once."""
    run_id = delivery.forecast.run_id
    match = _named(run_id, limits["pattern"])
    if match is None:
        return [f"the run's name {run_id!r} does not have the agreed form"]
    problems = []
    if _date_in(match) is None:
        problems.append(f"the run's name {run_id!r} carries no date and time that can be read")
    if match["ensemble"] not in limits["ensembles"]:
        problems.append(f"the run comes from ensemble {match['ensemble']!r}, not one of {limits['ensembles']}")
    return problems


@serves(1, part="history")
def history_file_is_named_and_dated(delivery, limits) -> list[str]:
    """H1: the recorded deaths' file name has the agreed form, with a date that can be read."""
    if delivery.history is None:
        return []
    if not delivery.history.name:
        return ["the recorded deaths' file name is not known, so when they were gathered cannot be judged"]
    match = _named(delivery.history.name, limits["pattern"])
    if match is None or _date_in(match) is None:
        return [f"the recorded deaths' file {delivery.history.name!r} has no name with a readable date"]
    return []


# --- 3. Form ------------------------------------------------------------------------------------

@serves(3)
def targets_are_the_agreed_ones(delivery, limits) -> list[str]:
    """F7: exactly the agreed targets, and no others."""
    have, want = set(delivery.forecast.targets), set(limits["targets"])
    problems = [f"the forecast lacks target {t}" for t in sorted(want - have)]
    return problems + [f"the forecast has an unexpected target {t}" for t in sorted(have - want)]


@serves(3)
def values_are_counts_not_logarithms(delivery, limits) -> list[str]:
    """F8: each target's name says it holds counts, and its largest draws are of a size only counts
    reach (a logarithm of deaths stays below about 15)."""
    problems = []
    for target in delivery.forecast.targets:
        if limits["count_marker"] not in target:
            problems.append(f"target {target} is not named as a count ({limits['count_marker']!r})")
            continue
        largest = max((delivery.forecast.month_summary(target, m).largest
                       for m in delivery.forecast.rows.months), default=0.0)
        if largest < limits["least_plausible_largest_draw"]:
            problems.append(f"target {target}'s largest draw is {largest:g}, too small for counts of deaths "
                            f"(at least {limits['least_plausible_largest_draw']} expected)")
    return problems


@serves(3, part="history")
def history_columns_are_the_agreed_ones(delivery, limits) -> list[str]:
    """H5: the recorded deaths have exactly the agreed targets."""
    if delivery.history is None:
        return []
    have, want = set(delivery.history.targets), set(limits["targets"])
    problems = [f"the recorded deaths lack {t}" for t in sorted(want - have)]
    return problems + [f"the recorded deaths have an unexpected {t}" for t in sorted(have - want)]


# --- 4. Coverage --------------------------------------------------------------------------------

@serves(4)
def the_forecast_has_its_months(delivery, limits) -> list[str]:
    """F9: the agreed number of forecast months, one after the other."""
    months = delivery.forecast.rows.months
    problems = []
    if months.size != limits["months"]:
        problems.append(f"the forecast has {months.size} months, not {limits['months']}")
    missing = _months_missing(months)
    if missing:
        problems.append(f"the forecast skips months {missing[:6]}")
    return problems


@serves(4)
def every_month_has_every_cell(delivery, limits) -> list[str]:
    """F10: each forecast month has the expected number of distinct cells, counted against the
    settings, not against the run's own manifest."""
    rows = delivery.forecast.rows
    problems = []
    for month in rows.months:
        cells = np.unique(rows.cell_of_row[rows.rows_of(month)])
        if cells.size != limits["cells"] or rows.rows_of(month).size != limits["cells"]:
            problems.append(f"forecast month {month} has {cells.size} distinct cells in "
                            f"{rows.rows_of(month).size} rows, not {limits['cells']}")
    return problems


@serves(4)
def every_cell_has_its_draws(delivery, limits) -> list[str]:
    """F11: each target, in each month, has the agreed number of draws per cell."""
    problems = []
    for target in delivery.forecast.targets:
        wrong = {int(m): delivery.forecast.month_summary(target, m).draws_per_cell
                 for m in delivery.forecast.rows.months
                 if delivery.forecast.month_summary(target, m).draws_per_cell != limits["draws"]}
        if wrong:
            month, found = next(iter(wrong.items()))
            problems.append(f"target {target} has {found} draws per cell in month {month} "
                            f"({len(wrong)} months wrong), not {limits['draws']}")
    return problems


@serves(4)
def every_cell_has_a_place(delivery, limits) -> list[str]:
    """F12: each cell has a country and a region code; codes below zero only where allowed."""
    rows = delivery.forecast.rows
    problems = []
    no_country = int(np.isnan(rows.country_of_row).sum())
    no_region = int(np.isnan(rows.admin1_of_row).sum())
    if no_country:
        problems.append(f"{no_country} forecast rows have no country code")
    if no_region:
        problems.append(f"{no_region} forecast rows have no region code")
    negative = set(rows.admin1_of_row[rows.admin1_of_row < 0].tolist())   # compared as they are
    unexpected = sorted(negative - {float(code) for code in limits["allowed_negative_region_codes"]})
    if unexpected:
        problems.append(f"region codes below zero that are not known exceptions: {unexpected[:6]}")
    return problems


@serves(4, part="history")
def recorded_deaths_are_present(delivery, limits) -> list[str]:
    """The recorded deaths came with the delivery. Without them the forecast is still served
    (ADR-046 §5), so this is a warning by default."""
    return [] if delivery.history is not None else ["no recorded deaths came with this delivery"]


@serves(4, part="history")
def history_months_run_without_a_gap(delivery, limits) -> list[str]:
    """H7: the history starts in the agreed first month and has no gap. Whether it reaches the
    right last month is judged by the month checks (story #396), against the run's date."""
    if delivery.history is None:
        return []
    months = delivery.history.rows.months
    problems = []
    if months.size == 0 or int(months.min()) != limits["first_month"]:
        first = int(months.min()) if months.size else None
        problems.append(f"the recorded deaths start in month {first}, not {limits['first_month']}")
    missing = _months_missing(months)
    if missing:
        problems.append(f"the recorded deaths skip months {missing[:6]}")
    return problems


@serves(4, part="history")
def every_history_month_has_every_cell(delivery, limits) -> list[str]:
    """H8: each recorded month has the expected number of distinct cells."""
    if delivery.history is None:
        return []
    rows = delivery.history.rows
    wrong = [int(m) for m in rows.months
             if rows.rows_of(m).size != limits["cells"]
             or np.unique(rows.cell_of_row[rows.rows_of(m)]).size != limits["cells"]]
    if wrong:
        return [f"{len(wrong)} recorded months do not have {limits['cells']} distinct cells, "
                f"for example {wrong[:6]}"]
    return []


# --- 5. Values ----------------------------------------------------------------------------------

@serves(5)
def no_target_month_is_all_zero(delivery, limits) -> list[str]:
    """F14: each target, in each month, has enough cells with deaths in some draws. A forecast of
    zero everywhere can still score well, so emptiness is suspicious, not reassuring."""
    problems = []
    for target in delivery.forecast.targets:
        for month in delivery.forecast.rows.months:
            found = delivery.forecast.month_summary(target, month).cells_with_any_deaths
            if found < limits["fewest_cells"]:
                problems.append(f"target {target}, month {month}: only {found} cells have any deaths "
                                f"in any draw (at least {limits['fewest_cells']} expected)")
    return problems


@serves(5)
def few_rows_without_usable_draws(delivery, limits) -> list[str]:
    """F15: cells with missing or infinite draws are rare, and no month is made only of them."""
    problems = []
    for target in delivery.forecast.targets:
        for month in delivery.forecast.rows.months:
            summary = delivery.forecast.month_summary(target, month)
            if summary.cells and summary.cells_not_all_finite == summary.cells:
                problems.append(f"target {target}, month {month}: no cell has usable draws")
            elif summary.cells and summary.cells_not_all_finite / summary.cells > limits["largest_share"]:
                problems.append(f"target {target}, month {month}: {summary.cells_not_all_finite} cells "
                                f"have missing or infinite draws")
    return problems


@serves(5, part="history")
def recorded_deaths_are_possible(delivery, limits) -> list[str]:
    """H9: no recorded value is negative or missing."""
    if delivery.history is None:
        return []
    problems = []
    for target in delivery.history.targets:
        negative = missing = 0
        for month in delivery.history.rows.months:
            values = delivery.history.recorded(target, month)
            negative += int(np.count_nonzero(values < 0))
            missing += int(np.count_nonzero(~np.isfinite(values)))
        if negative:
            problems.append(f"{target}: {negative} recorded values are negative")
        if missing:
            problems.append(f"{target}: {missing} recorded values are missing")
    return problems


@serves(5, part="history")
def recorded_deaths_are_whole_numbers(delivery, limits) -> list[str]:
    """H10: recorded deaths are whole numbers (fractions may come later; a warning by default)."""
    if delivery.history is None:
        return []
    problems = []
    for target in delivery.history.targets:
        fractions = sum(int(np.count_nonzero(np.isfinite(v) & (v != np.round(v))))
                        for v in (delivery.history.recorded(target, m) for m in delivery.history.rows.months))
        if fractions:
            problems.append(f"{target}: {fractions} recorded values are not whole numbers")
    return problems


@serves(5, part="history")
def complete_months_look_complete(delivery, limits) -> list[str]:
    """H11: each recorded month before the newest has a normal number of cells with deaths, against
    the median of the year before it, all types together. Far fewer means an incomplete month, not
    a peaceful one. The newest month is judged by the month checks, not here."""
    if delivery.history is None:
        return []
    months = [int(m) for m in delivery.history.rows.months][:-1]
    counts = {m: delivery.history.cells_with_deaths(m) for m in months}
    problems = []
    for month in months:
        before = [counts[m] for m in range(month - 12, month) if m in counts]   # the 12 calendar months
        if len(before) < 12:
            continue
        usual = float(np.median(before))
        if usual > 0 and counts[month] < limits["least_share_of_the_years_median"] * usual:
            problems.append(f"recorded month {month} has {counts[month]} cells with deaths, against a "
                            f"median of {usual:g} in the year before")
    return problems


# --- 6. The right months ----------------------------------------------------------------------
#
# The rule (the maintainer, 2026-12-11, #383): UCDP's update arrives about the 20th of month T1 and
# completes month T0, the month before. So a run made after the update starts in its own month, and
# one made before it starts in the month before; the last complete month of recorded deaths is the
# month before the forecast's first. Around the update day itself either answer is accepted.

def _month_id(year: int, month: int) -> int:
    """VIEWS' month number: January 1980 is 1."""
    return (year - 1980) * 12 + month


def _dated(name: Optional[str], pattern: str) -> Optional[datetime]:
    match = re.search(pattern, name) if name else None
    return _date_in(match) if match else None


def _first_months_allowed(made: datetime, update_day: int, margin: int) -> set[int]:
    """The first forecast month(s) a run made on `made` may start with, by the 20th rule."""
    own = _month_id(made.year, made.month)
    if made.day < update_day:
        return {own - 1}
    if made.day > update_day + margin:
        return {own}
    return {own - 1, own}            # on the update day itself, or just after: either


def _last_complete_months(made: datetime, update_day: int, margin: int) -> set[int]:
    """The last complete month(s) of recorded deaths, for data gathered on `made`."""
    return {m - 1 for m in _first_months_allowed(made, update_day, margin)}


@serves(6)
def first_month_follows_the_20th_rule(delivery, limits) -> list[str]:
    """F17: the forecast starts in the month its run's date implies by the 20th rule."""
    months = delivery.forecast.rows.months
    if months.size == 0:
        return []        # no months at all: the coverage checks report it
    made = _dated(delivery.forecast.run_id, limits["date_pattern"])
    if made is None:
        return [f"the run's date cannot be read from {delivery.forecast.run_id!r}, so its months cannot be judged"]
    allowed = _first_months_allowed(made, limits["update_day"], limits["margin_days"])
    first = int(months.min())
    if first not in allowed:
        return [f"the forecast starts in month {first}, but a run made on {made:%Y-%m-%d} must start in "
                f"{' or '.join(map(str, sorted(allowed)))}"]
    return []


@serves(6, part="history")
def last_complete_month_follows_the_20th_rule(delivery, limits) -> list[str]:
    """H12: the recorded deaths reach the last complete month their file's date implies, and hold at
    most the month after it (the stray events of the update, which are not served as recorded)."""
    if delivery.history is None:
        return []
    months = delivery.history.rows.months
    if months.size == 0:
        return []        # no months at all: the coverage checks report it
    made = _dated(delivery.history.name, limits["date_pattern"])
    if made is None:
        return [f"the recorded deaths' date cannot be read from {delivery.history.name!r}"]
    complete = _last_complete_months(made, limits["update_day"], limits["margin_days"])
    newest = int(months.max())
    if newest < min(complete):
        return [f"the recorded deaths end in month {newest}, before the last complete month "
                f"{min(complete)} for data gathered on {made:%Y-%m-%d}"]
    if newest > max(complete) + 1:
        return [f"the recorded deaths reach month {newest}, beyond the month after the last complete one "
                f"({max(complete)}) for data gathered on {made:%Y-%m-%d}"]
    return []


@serves(6, part="both")
def forecast_starts_after_the_last_complete_month(delivery, limits) -> list[str]:
    """X1: the forecast does not start later than the month after the last complete month of
    recorded deaths. The check that would have stopped #383: a run that treats a barely reported
    month as recorded, and so starts a month late.

    Only that direction fails. A forecast starting earlier is harmless here, because the recorded
    deaths are served only up to the month before the forecast; whether the run's own first month
    is right is F17's question. A history whose date cannot be read is the history checks'
    finding (H1, H12), so it does not refuse the forecast here."""
    if delivery.history is None or delivery.forecast.rows.months.size == 0:
        return []
    made = _dated(delivery.history.name, limits["date_pattern"])
    if made is None:
        return []
    complete = max(_last_complete_months(made, limits["update_day"], limits["margin_days"]))
    first = int(delivery.forecast.rows.months.min())
    if first - 1 > complete:
        return [f"the forecast starts in month {first}, but the recorded deaths are complete only to month "
                f"{complete}: month {complete + 1} is not recorded yet, so the forecast must start there"]
    return []


@serves(6, part="both")
def forecast_starts_after_the_last_complete_recorded_month(delivery, limits) -> list[str]:
    """The forecast does not start right after a month of recorded deaths that holds only stray
    early events, judged by the data itself, not by any date (#415). This is the shift of #383:
    the newest recorded month, the one before the forecast's first, is incomplete, so the forecast
    starts one month late.

    The newest month is incomplete when its cells with any deaths, all types together, are below a
    share of the median of the 12 months before it (docs/data_sources/recorded_deaths_ucdp.md).
    Judged only when the newest recorded month is the month before the forecast's first:
    - recorded deaths that end earlier only lag, and are the history's problem
      (recorded_months_reach_the_forecast), so the forecast is served without them (ADR-046 §5);
    - recorded deaths that reach the forecast's first month or later serve no stray month as
      recorded; a forecast starting early is the date checks' warning, because a run made just
      before UCDP's update, with recorded deaths gathered just after, rightly starts there."""
    h, f = delivery.history, delivery.forecast
    if h is None or h.rows.months.size == 0 or f.rows.months.size == 0:
        return []
    newest, first = int(h.rows.months.max()), int(f.rows.months.min())
    if newest != first - 1:
        return []
    present = set(h.rows.months.tolist())
    before = [h.cells_with_deaths(m) for m in range(newest - 12, newest) if m in present]
    if len(before) < 12:
        return []          # too short a history to say what is usual
    usual = float(np.median(before))
    found = h.cells_with_deaths(newest)
    if found < limits["least_share_of_the_years_median"] * usual:
        return [f"the forecast starts in month {first}, but month {newest} has {found} cells with deaths "
                f"against a median of {usual:g} in the year before: it holds only stray events, so month "
                f"{newest - 1} is the last complete one and the forecast must start in month {newest}"]
    return []


# --- 7. The parts agree -------------------------------------------------------------------------

@serves(7)
def places_are_the_same_every_month(delivery, limits) -> list[str]:
    """Each forecast cell has the same country and region in every month, so regions and countries
    add up the same way in every month."""
    rows = delivery.forecast.rows
    problems = []
    for name, codes in (("country", rows.country_of_row), ("region", rows.admin1_of_row)):
        pairs = np.unique(np.stack([rows.cell_of_row, np.nan_to_num(codes, nan=-1e18)]), axis=1)
        _, places_per_cell = np.unique(pairs[0], return_counts=True)
        moved = int(np.count_nonzero(places_per_cell > 1))   # cells, not extra pairs
        if moved:
            problems.append(f"{moved} forecast cells change {name} between months")
    return problems


@serves(7, part="both")
def same_cells_in_both(delivery, limits) -> list[str]:
    """X2: the forecast and the recorded deaths cover the same cells, with the same place codes."""
    if delivery.history is None or delivery.forecast.rows.months.size == 0 or delivery.history.rows.months.size == 0:
        return []
    f, h = delivery.forecast.rows, delivery.history.rows
    f_rows, h_rows = f.rows_of(int(f.months.min())), h.rows_of(int(h.months.max()))
    f_cells, h_cells = f.cell_of_row[f_rows], h.cell_of_row[h_rows]
    problems = []
    only_f, only_h = np.setdiff1d(f_cells, h_cells), np.setdiff1d(h_cells, f_cells)
    if only_f.size:
        problems.append(f"{only_f.size} forecast cells have no recorded deaths, e.g. {only_f[:5].tolist()}")
    if only_h.size:
        problems.append(f"{only_h.size} cells with recorded deaths are not forecast, e.g. {only_h[:5].tolist()}")
    for name, f_codes, h_codes in (("country", f.country_of_row, h.country_of_row),
                                   ("region", f.admin1_of_row, h.admin1_of_row)):
        f_map = dict(zip(f_cells.tolist(), f_codes[f_rows].tolist()))
        h_map = dict(zip(h_cells.tolist(), h_codes[h_rows].tolist()))
        differ = [c for c in f_map.keys() & h_map.keys()
                  if not (f_map[c] == h_map[c] or (np.isnan(f_map[c]) and np.isnan(h_map[c])))]
        if differ:
            problems.append(f"{len(differ)} cells have a different {name} in the forecast and the recorded "
                            f"deaths, e.g. {sorted(differ)[:5]}")
    return problems


@serves(7, part="history")
def recorded_months_reach_the_forecast(delivery, limits) -> list[str]:
    """X3: the recorded deaths reach at least the month before the forecast starts, so no month has
    neither recorded nor forecast deaths. (Months from the forecast's first on are not served as
    recorded.) About the history: a gap here means the recorded deaths lag, and the forecast is
    served without them. A forecast that starts one month late, after a stray month, is refused by
    forecast_starts_after_the_last_complete_recorded_month; a longer gap is judged here only."""
    if delivery.history is None or delivery.forecast.rows.months.size == 0 or delivery.history.rows.months.size == 0:
        return []
    first, newest = int(delivery.forecast.rows.months.min()), int(delivery.history.rows.months.max())
    if newest < first - 1:
        return [f"the recorded deaths end in month {newest}, leaving months {newest + 1} to {first - 1} "
                f"with neither recorded nor forecast deaths"]
    return []


# --- 8. Change from the delivery before -----------------------------------------------------------
#
# `delivery.previous` is the record of the delivery served before (gate/measurements.py), or None
# for the first delivery, when there is nothing to compare and these checks find nothing. (Whether
# forecast and history fit each other is points 6 and 7's question, not a change.)

def _shared_totals(current: dict, previous: dict):
    """(target, month, current totals, previous totals) for the months both deliveries forecast;
    totals are {country: deaths}, with the previous record's text keys turned back into numbers."""
    for target, months in previous.items():
        for month, totals in months.items():
            if month in current.get(target, {}):
                yield target, int(month), current[target][month], {int(k): v for k, v in totals.items()}


def _forecast_totals(delivery) -> dict:
    f = delivery.forecast
    return {t: {str(int(m)): f.month_summary(t, m).expected_deaths_by_country for m in f.rows.months}
            for t in f.targets}


@serves(8)
def run_is_newer_than_the_one_served(delivery, limits) -> list[str]:
    """F3: the run was made after the run served before. An older run may be a stray, or a deliberate
    rollback to the last good run, so it is reported, not refused (a warning by default)."""
    before = delivery.previous
    if not before or not before.get("run_id"):
        return []
    made, made_before = (_dated(r, limits["date_pattern"]) for r in (delivery.forecast.run_id, before["run_id"]))
    if made and made_before and made < made_before:
        return [f"the run {delivery.forecast.run_id} was made before the run served now, {before['run_id']}"]
    return []


@serves(8)
def months_moved_on_by_one(delivery, limits) -> list[str]:
    """F20: the forecast's first month is the previous one, or the month after it."""
    before = delivery.previous
    if not before or not before.get("forecast_months") or delivery.forecast.rows.months.size == 0:
        return []
    moved = int(delivery.forecast.rows.months.min()) - min(before["forecast_months"])
    if moved not in (0, 1):
        return [f"the forecast's first month moved by {moved} months since the delivery before, not 0 or 1"]
    return []


@serves(8)
def world_total_changed_little(delivery, limits) -> list[str]:
    """F21: the world's expected deaths in each month both deliveries forecast changed by at most a
    factor, where there are enough deaths to judge."""
    before = delivery.previous
    if not before:
        return []
    current = _forecast_totals(delivery)
    problems = [f"target {t} was in the delivery before but is not in this one"
                for t in sorted(set(before["forecast_expected_deaths"]) - set(current))]
    for target, month, now, then in _shared_totals(current, before["forecast_expected_deaths"]):
        a, b = sum(now.values()), sum(then.values())
        if max(a, b) >= limits["smallest_world_total"] and max(a, b) > limits["largest_ratio"] * max(min(a, b), 1e-9):
            problems.append(f"target {target}, month {month}: the world's expected deaths went from {b:,.0f} to {a:,.0f}")
    return problems


@serves(8)
def few_countries_jumped(delivery, limits) -> list[str]:
    """F22: countries whose expected deaths in a month both deliveries forecast changed by more than
    a factor, where the larger of the two is enough deaths to judge. So a conflict starting (3 to
    400) or ending (400 to 3) counts, and a country that drops to nothing or vanishes counts as 0.
    The examples are the largest changes, in deaths."""
    before = delivery.previous
    if not before:
        return []
    jumps = []
    for target, month, now, then in _shared_totals(_forecast_totals(delivery), before["forecast_expected_deaths"]):
        for country in now.keys() | then.keys():
            a, b = now.get(country, 0.0), then.get(country, 0.0)
            if max(a, b) >= limits["smallest_count"] and (max(a, b) + 1) / (min(a, b) + 1) > limits["factor"]:
                jumps.append((target, month, country, b, a))
    if not jumps:
        return []
    jumps.sort(key=lambda j: abs(j[4] - j[3]), reverse=True)
    examples = "; ".join(f"{t} {m} country {c}: {b:,.1f} to {a:,.1f}" for t, m, c, b, a in jumps[:5])
    return [f"{len(jumps)} country-months changed by more than {limits['factor']} times since the delivery "
            f"before, e.g. {examples}"]


@serves(7, part="both")
def quiet_places_stayed_quiet(delivery, limits) -> list[str]:
    """F23: the forecast agrees with the recorded deaths about quiet places. Countries with no
    recorded deaths for years, but noticeable expected deaths in the forecast's first year (as the
    mixture baselines can give: Canada, December 2026), all types of violence together."""
    h, f = delivery.history, delivery.forecast
    if h is None or h.rows.months.size == 0 or f.rows.months.size == 0:
        return []
    newest = int(h.rows.months.max())
    recent = [m for m in h.rows.months if newest - 12 * limits["years_quiet"] < m <= newest]
    noisy = set()
    for target in h.targets:
        for month in recent:
            noisy |= {c for c, v in h.deaths_by_country(target, month).items() if v > 0}
    first_year = sorted(int(m) for m in f.rows.months)[:12]
    expected: dict = {}
    for target in f.targets:
        for month in first_year:
            for country, v in f.month_summary(target, month).expected_deaths_by_country.items():
                expected[country] = expected.get(country, 0.0) + v
    loud = sorted((v, c) for c, v in expected.items() if c not in noisy and v >= limits["level"])
    if not loud:
        return []
    examples = ", ".join(f"country {c}: {v:,.0f}" for v, c in reversed(loud[-5:]))
    return [f"{len(loud)} countries without recorded deaths for {limits['years_quiet']} years are forecast "
            f"at least {limits['level']} deaths in the first year, all types together, e.g. {examples}"]


@serves(8, part="history")
def history_is_not_older_than_the_last(delivery, limits) -> list[str]:
    """H2: the recorded deaths were gathered no earlier than those served before."""
    before, h = delivery.previous, delivery.history
    if not before or not before.get("history_name") or h is None:
        return []
    made, made_before = (_dated(n, limits["date_pattern"]) for n in (h.name, before["history_name"]))
    if made and made_before and made < made_before:
        return [f"the recorded deaths {h.name} are older than those served before, {before['history_name']}"]
    return []


@serves(8, part="history")
def history_grew_by_one_month(delivery, limits) -> list[str]:
    """H14: the recorded deaths' newest month is the previous one, or the month after it."""
    before, h = delivery.previous, delivery.history
    if not before or not before.get("history_months") or h is None or h.rows.months.size == 0:
        return []
    moved = int(h.rows.months.max()) - max(before["history_months"])
    if moved not in (0, 1):
        return [f"the recorded deaths' newest month moved by {moved} months since the delivery before, not 0 or 1"]
    return []


@serves(8, part="history")
def revisions_are_listed(delivery, limits) -> list[str]:
    """H15: country-months whose recorded deaths changed since the delivery before. Revisions are
    normal (UCDP replaces early figures), so this lists them; an old month revised is flagged apart.
    The newest month of either delivery holds stray events, so it is left out."""
    before, h = delivery.previous, delivery.history
    if not before or not before.get("recorded_deaths") or h is None or h.rows.months.size == 0:
        return []
    newest = int(h.rows.months.max())
    skip = {str(newest), str(max(before.get("history_months") or [newest]))}
    now = {t: {str(int(m)): h.deaths_by_country(t, m) for m in h.rows.months if str(int(m)) not in skip}
           for t in h.targets}
    changed, old = 0, []
    for target, month, a_totals, b_totals in _shared_totals(now, before["recorded_deaths"]):
        for country in a_totals.keys() | b_totals.keys():
            a, b = a_totals.get(country, 0.0), b_totals.get(country, 0.0)
            if abs(a - b) >= limits["smallest_change"]:
                changed += 1
                if newest - month > limits["recent_months"]:
                    old.append((target, month, country, b, a))
    problems = []
    if changed:
        problems.append(f"{changed} country-months of recorded deaths changed by at least "
                        f"{limits['smallest_change']} since the delivery before")
    if old:
        examples = "; ".join(f"{t} {m} country {c}: {b:,.0f} to {a:,.0f}" for t, m, c, b, a in old[:5])
        problems.append(f"{len(old)} of them are more than {limits['recent_months']} months old, e.g. {examples}")
    return problems


ALL_CHECKS: list[Callable] = [
    run_is_named_dated_and_expected,
    history_file_is_named_and_dated,
    targets_are_the_agreed_ones,
    values_are_counts_not_logarithms,
    history_columns_are_the_agreed_ones,
    the_forecast_has_its_months,
    every_month_has_every_cell,
    every_cell_has_its_draws,
    every_cell_has_a_place,
    recorded_deaths_are_present,
    history_months_run_without_a_gap,
    every_history_month_has_every_cell,
    no_target_month_is_all_zero,
    few_rows_without_usable_draws,
    recorded_deaths_are_possible,
    recorded_deaths_are_whole_numbers,
    complete_months_look_complete,
    first_month_follows_the_20th_rule,
    last_complete_month_follows_the_20th_rule,
    forecast_starts_after_the_last_complete_month,
    places_are_the_same_every_month,
    same_cells_in_both,
    recorded_months_reach_the_forecast,
    forecast_starts_after_the_last_complete_recorded_month,
    run_is_newer_than_the_one_served,
    months_moved_on_by_one,
    world_total_changed_little,
    few_countries_jumped,
    quiet_places_stayed_quiet,
    history_is_not_older_than_the_last,
    history_grew_by_one_month,
    revisions_are_listed,
]
