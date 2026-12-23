# Re-baseline record: fractional draws no longer count as deaths (methodology v5)

ADR-023 requires a recorded before-and-after for every change to how the published numbers are
computed. This is the record for `crafdapi-methodology/5` (issue #485, 2026-12-23).

## What changed

A draw counts as more than `c` deaths when it rounds to more than `c`: from `c + 0.5` upwards
(`forecast/summarize/draws.py`). Before, any draw above `c` counted. This applies to:
- `p_gt0`, `p_gt25`, `p_gt100`, `p_gt500`, `p_gt1000`;
- which draws `mean_if_any` and `median_if_any` average.

These are unchanged:
- `mean` and `severe_scenario`;
- the values averaged, which are the draws as delivered;
- the columns, their names and their order.

The consistency check on every served table (`forecast/serialize/summary_checks.py`) changes with
it. `mean = p_gt0 x mean_if_any` becomes `0 <= mean - p_gt0 x mean_if_any < 0.5 x (1 - p_gt0)`,
because each draw that does not count as a death adds less than 0.5 to the mean.

**The input gate counts the same way.** Its check that no type of violence is empty in a month
(`no_target_month_is_all_zero`) counted a cell as having deaths if any draw was above 0. It now uses
the same rule (`gate/delivery.py`), so a forecast made only of tiny fractions fails as one of zeros
does. This changes which deliveries are accepted, not any served number.

## Why

The served CRAF'd run's draws are fractions in most cells: 31,203,784 of 596,662,272 sampled draws.
A country's draws, summed over its cells, are whole numbers: the smallest positive country draw is
exactly 1. So the run spreads each country's whole number of deaths over its cells as fractions.
Before this change, every cell had a chance of any deaths above 0, and the deaths "if there are
any" were a fraction of one death in a typical cell.

## Evidence

**Measured on 2026-12-23** on the served run `chrome_box_forecasting_20261201_044415`. The data
are the forecast's 1st month (564) and 12th month (575), all three types of violence, 1,024 draws
per row. Each table compares the summary code on `development` before this change (`old`) with
this change (`new`), on the same draws.
- Grid: every one of the 64,742 cells.
- Region and country: the cells summed by label, draw by draw, in 32-bit, as the service does.

**Grid cells, month 564, state-based violence:**

| Summary | Cells changed | Median before | Median after | Notes |
|---|---|---|---|---|
| `p_gt0` | 64,702 of 64,742 | 0.037 | 0.002 | largest change 0.43 |
| `p_gt25` | 602 | 0 | 0 | largest change 0.020 |
| `p_gt100` | 55 | 0 | 0 | largest change 0.006 |
| `p_gt500`, `p_gt1000` | 1, 2 | 0 | 0 | largest change 0.001 |
| `mean_if_any` | 64,702 | 0.11 | 2.44 | empty in 19,190 cells where no draw reaches 0.5 |
| `median_if_any` | 64,684 | 0.005 | 1.57 | same |
| `mean`, `severe_scenario`, `n_draws` | 0 | | | unchanged |

Non-state and one-sided violence, and month 575, show the same pattern:
- `p_gt0` changes in more than 64,600 cells, with a median of 0 to 0.002 after;
- `mean_if_any` has a median of 1.8 to 2.3 after, against 0.02 to 0.10 before;
- `mean_if_any` becomes empty in 19,957 to 37,430 cells.

**Regions (2,432), both months, all three types:**
- `p_gt0` changes in 2,389 to 2,408 regions. Its median falls from 0.087–0.104 to 0.031–0.044.
- `mean_if_any` changes in the same regions. Its median rises from 1.9–6.6 to 5.2–12.9.
- `mean_if_any` becomes empty in 9 to 32 regions.
- `p_gt25` changes in 117 to 258 regions, by at most 0.017.
- `mean` and `severe_scenario` do not change.

**Countries (202), both months, all three types:**
- `p_gt0`, `mean_if_any`, `median_if_any`, `mean` and `severe_scenario` do not change, because a
  country's draws are whole numbers.
- The chances of more than 25, 100, 500 or 1,000 deaths change in up to 38 countries, by at most
  0.025. Cause: the 32-bit sum of a country's fractions can come out as, for example, 25.0001 for a
  draw of 25. Before, that counted as more than 25; now it does not.

**The 32-bit sums, measured for the same run.** Region and country draws are summed in 32-bit
floating point (the views-frames grouping). For fractional draws that is not exact. Against a
64-bit sum, month 564:
- the largest difference in one summed draw is 0.87 deaths, in a country; relative to the draw it
  is at most 0.00006;
- the summaries move by at most 0.002 in a chance, 0.001 in a mean and 0.015 in a severe case;
- `mean_if_any` moves by up to 0.9 in a region where one draw sits next to 0.5.

This is small, and this change leaves it. Moving to 64-bit sums is step 4 of ADR-050 (proposed).
One consequence: a summed draw that should be exactly `c + 0.5` (for example 25.5) can come out of
the 32-bit sum as 25.499998 and not count. With whole-number draws there was half a death on each
side of every boundary; with fractions a summed draw can land on one. This affects single draws,
so a chance moves by at most one draw's share (1/1,024).

**The golden served slice** (`tests/forecast/golden/served_slice.json`, synthetic data) was
regenerated. Of its 608 values, only `sb_p_gt0`, `sb_mean_if_any` and `sb_median_if_any` moved,
at all three levels.

Scripts, in the session's scratch folder: `epic5/rebaseline.py`, `epic5/rebaseline_region.py`,
`epic5/country_p0.py`, `epic5/region_p0.py`, `epic5/f32_regions.py`.

## For partners

The partner-facing note is the changelog entry "Not yet released: tiny fractions of a death no
longer count as a death" (`docs/api/CHANGELOG.md`). The data dictionary states the rule under "How a
draw is counted".

## What this leaves

- **The consistency check is looser** (`summary_checks.py`): a fault that moves `mean` by less
  than `0.5 x (1 - p_gt0)` now passes, because the check cannot tell which draws were whole.
- **Why the run's draws are fractions is not asked of views-models.** The country sums are whole
  numbers, which points to the run spreading each country's deaths over its cells. That is not
  checked with views-models.

## Sign-off

The maintainer approved the approach on 2026-12-23 (issue #485). Under ADR-023, the change still
needs his sign-off in the pull request, naming it as a re-baseline, before it is merged.
