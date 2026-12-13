# Data source: the forecast deliveries

*For the maintainer, and for whoever designs the checks a delivery must pass. It says what is known
about the forecasts crafdapi serves: what they are, what a delivery is made of, when it should
arrive, what is normal, and its known odd behaviour. Each fact is marked **checked** (looked at on
the thing itself, on the date given) or **read** (taken from a document or a person, named).*

## In short

Once a month, views-models runs its ensemble of forecasting models and uploads the result into
CRAF'd's storage. crafdapi picks it up within five minutes, prepares the downloads, and serves them.
A delivery covers three types of violence, 36 months ahead, for every land grid cell, as 1,024
possible futures per cell and month.

The month a forecast starts in should depend on when it was made: before or after UCDP's monthly
update around the 20th. views-models does not follow that rule today, so a forecast made early in a
month starts one month late.

## Words used here

| Word | Meaning |
|---|---|
| **Run** | One execution of the models, producing one forecast. Named like `chrome_box_forecasting_20261201_044415`: the ensemble, then the date and time it was made. |
| **Ensemble** | Several models whose forecasts are combined into one. Ours is called `chrome_box`. |
| **Draw** | One possible future for one cell and month, sampled from the models. Each cell and month has 1,024. crafdapi summarises them (chances, expected deaths) and never serves the draws themselves. |
| **Grid cell** | A square of the PRIO-GRID, about 55 km across at the equator. Only cells on land are used: 64,742 of them. |
| **Target** | One quantity being forecast. There are three: state-based, non-state and one-sided deaths. |
| **Manifest** | The delivery's list of contents: what the run is and which files belong to it, each with a checksum. |
| **Shard** | One file of the delivery: the draws for one target in one month. |
| **Sidecar** | The file saying where each cell is: its country and region. |
| **Checksum** | A short fingerprint of a file. If a file changes on the way, its fingerprint no longer matches. |
| **Appwrite** | The storage service the delivery is uploaded to, in CRAF'd's own project. |

---

## What a delivery is

- **A run of the `chrome_box` ensemble,** made and delivered by views-models. views-models owns the
  run; a problem with its content is raised there, as a GitHub issue.
- **Three targets:** state-based, non-state and one-sided deaths. In the delivery they are named
  `lr_ged_sb`, `lr_ged_ns` and `lr_ged_os`; crafdapi serves them as `sb`, `ns` and `os` (checked
  2026-12-12, the run's manifest).
- **36 forecast months,** one after the other, with no gap (checked 2026-12-12, the manifest).
- **64,742 land grid cells in every month** (checked 2026-12-12: the manifest says so, and the
  served grid file has 2,330,712 rows, which is 64,742 × 36).
- **1,024 draws per cell and month** for each target (checked: 2026-12-01 on the first delivery, and
  again by the smoke test on 2026-12-12).
- **Only the grid level is delivered.** crafdapi makes the regions and countries itself, by adding up
  the cells' draws before summarising them. The country totals match the country-level models,
  because the ensemble makes the cells add up to the countries, draw by draw, before delivery (read:
  views-models, December 2026).
- **The ensemble has eight members:** four conflict models and four simpler "mixture baseline"
  models, all started with the same random seed (read: views-models, December
  2026). The baselines draw partly from a pool of the whole world's history. So even a peaceful
  country can get noticeable expected deaths. In the first delivery, Canada's 107 expected deaths
  were traced to this. It is a property of the model design, not a data error, and changing it is a
  research decision.

## What a delivery is made of

Checked 2026-12-12 on the run `chrome_box_forecasting_20261201_044415`:

| Piece | File name | What it holds |
|---|---|---|
| The manifest | `<run>__manifest.json` | the run's name; the version of the delivery format (`1.5`); the three targets; the 36 months; the number of cells; and every shard with its target, month and checksum |
| 108 shards | `<run>__<target>__m<month>.arrow.parquet` | three targets × 36 months; each holds the draws of every cell for one target and month |
| The sidecar | `<run>__sidecar.parquet` | each cell's country and region codes and names; its checksum is in the manifest |
| The recorded deaths | `historical_dataset_<date>.parquet` | delivered with the run; described in `recorded_deaths_ucdp.md` |

**When the run was made** is written only in its name. The manifest has no field for it (checked
2026-12-12).

## How and when it arrives

- **Monthly.** views-models uploads the delivery into CRAF'd's project in Appwrite. crafdapi looks
  every five minutes, finds it, loads it, builds the download files, and only then serves it. Until
  then it keeps serving the previous forecast (ADR-044).
- **When a run should be made:** after UCDP's update for the previous month has arrived, about the
  20th of the month. See `recorded_deaths_ucdp.md` for why.
- **Which month the forecast should start with:**

| The run is made | The last complete month of recorded deaths | The forecast should start in |
|---|---|---|
| on or after about the 21st of a month | the month before | **this month** |
| before the 20th of a month | two months before | **the month before** |

  *Example: a run made on 25 November starts in November. A run made on 1 December also starts in
  November, because UCDP's figures for November have not arrived yet.*
- **Known fault (checked 2026-12-11, issue #383):** views-models takes the first forecast month from
  the calendar month of the day the run is made, whatever the day. The code is `config_partitions.py`,
  in the `chrome_box` ensemble and in the CRAF'd delivery. So a run made before the 20th starts one
  month late. It also treats the last, still unreported month as if it were recorded. The run served
  today, made on 1 December, starts in December instead of November.

## What is normal

- **Most cells, in most months, have no deaths.** Most draws are zero, and a cell's expected deaths
  are usually tiny. A forecast of zero everywhere would still look good to many scores. So an all-zero
  month or target is suspicious, not reassuring.
- **Draws are counts of deaths:** never negative, never missing, never infinite. crafdapi already
  refuses a run that breaks this (checked in the code, `plausibility.py`).
- **Some rows have no usable draws.** Their summaries are empty, and `n_draws` is 0. A whole month of
  them is not normal.
- **From one delivery to the next,** the months move on by one, and most places' forecasts change
  little. How little is normal has not been measured yet.

## Known odd behaviour

- **The first month can be one month late,** until views-models changes the rule (above, #383).
- **The mixture baselines give quiet places some expected deaths** (see "What a delivery is").
- **A check of the run's date against its first month exists, but is too loose.** Notebook 07 runs
  `check_forecast_month_fits_its_date`, by hand. It accepts a first month equal to the month of the
  run's date or the month before, whatever the day. So it passes a run that starts one month late
  (checked 2026-12-11).
