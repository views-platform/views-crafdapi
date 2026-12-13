# Data source: the forecast deliveries

*What is known about the forecasts crafdapi serves: what they are, how and when they arrive, what
is normal for them, and their known odd behaviour. For the maintainer, and for whoever designs the
checks a delivery must pass. Facts are marked **checked** (looked at on the thing itself, with the
date) or **read** (taken from a document, named).*

---

## What a delivery is

- **A run of the `chrome_box` ensemble,** made in views-models and delivered by it. views-models owns
  the run; a problem with its content is raised there, as an issue.
- **Three targets:** state-based, non-state and one-sided deaths, named `lr_ged_sb`, `lr_ged_ns`
  and `lr_ged_os` in the delivery, served as `sb`, `ns` and `os` (checked 2026-12-12, the run's
  manifest).
- **36 forecast months,** one after the other (checked 2026-12-12, the manifest's
  `expected_months`).
- **64,742 grid cells in every month:** the PRIO-GRID cells on land (checked 2026-12-12: the
  manifest's `expected_cell_count`, and 2,330,712 rows in the served grid file, which is
  64,742 × 36).
- **1,024 draws per cell and month** for each target (checked 2026-12-01 on the first delivery;
  the smoke test reported 1,024 on 2026-12-12).
- **The grid is the only level delivered.** Regions and countries are made in crafdapi by adding up
  the cells' draws, then summarised. The country level equals the country-level model's totals,
  because the ensemble reconciles the cells to the countries draw by draw before delivery (read:
  earlier sessions with views-models, December 2026).
- **The members:** eight models, four of them conflict models and four mixture baselines, all with
  the same seed (read: discussion with views-models, December 2026). The baselines draw from a
  global pool, which can give a quiet country noticeable expected deaths. Canada's 107 expected
  deaths in the first delivery were traced to this. That is a property of the model design, not a
  data error.

## What a delivery is made of

Checked 2026-12-12 on `chrome_box_forecasting_20261201_044415`:

| Piece | What it holds |
|---|---|
| The manifest (`<run>__manifest.json`) | the run's name, the wire-contract version (`1.5`), the targets, the 36 months, the cell count, and every shard with its target, month and checksum |
| 108 shards (`<run>__<target>__m<month>.arrow.parquet`) | one target in one month: the draws of every cell |
| The sidecar (`<run>__sidecar.parquet`) | the geography of every cell (country and region codes and names), with its checksum in the manifest |
| The recorded deaths (`historical_dataset_<date>.parquet`) | delivered with the run; see `recorded_deaths_ucdp.md` |

The run's name has the form `<ensemble>_forecasting_<YYYYMMDD>_<HHMMSS>`, the time it was made
(read: run names). The name is the only record of that time in the manifest (checked 2026-12-12:
the manifest has no field for it).

## How and when it arrives

- **Monthly.** views-models uploads the delivery into CRAF'd's own Appwrite project. crafdapi checks
  every five minutes, finds it, loads it, builds the bulk files and only then serves it (ADR-044).
- **When it should be made:** after UCDP's update for the previous month has arrived. That is about
  the 20th of the month (see `recorded_deaths_ucdp.md`).
- **Which month it should start with:**
  - a run made on or after the 21st of a month: that month;
  - a run made before the 20th: the month before. The update for the previous month has not
    arrived yet, so that month is still unrecorded and is the first one to forecast.
- **Known fault (checked 2026-12-11, #383):** views-models takes the first forecast month from the
  calendar month on which the run is made, whatever the day (`config_partitions.py` in the
  `chrome_box` ensemble and the CRAF'd delivery). So a run made before the 20th starts one month
  late. It also treats the last, still unrecorded month as recorded. The run served today,
  `chrome_box_forecasting_20261201_044415`, made on 1 December, starts in December instead of
  November.

## What is normal

- **Most cells, most months: no deaths.** The draws are mostly zero. A cell's expected deaths are
  usually tiny. A forecast of zeros everywhere would still look plausible to a score, so all-zero
  months or targets are suspicious, not reassuring.
- **Draws are counts:** never negative, never missing, never infinite. crafdapi refuses a run that
  breaks this today (checked in code, `plausibility.py`).
- **Some rows have no usable draws.** Their summaries are empty, with `n_draws` 0. A whole month of
  them is not normal.
- **From one month to the next,** a new delivery covers months shifted by one, and most places'
  forecasts change little. No measured range for "little" exists yet.

## Known odd behaviour

- **The first month's rule above is broken upstream** until views-models changes it (#383).
- **The mixture baselines spread deaths to quiet places** (see "The members").
- **A run's date and its first month can disagree** without anything noticing. The one check of
  them, in notebook 07 (`check_forecast_month_fits_its_date`), allows the first month to be the run's
  own month or the month before, whatever the day. So it passes a run that starts one month late
  (checked 2026-12-11).
