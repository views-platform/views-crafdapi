# Data source: the recorded deaths (UCDP)

*For the maintainer, and for whoever designs the checks a delivery must pass. It says what is known
about the recorded deaths crafdapi serves beside the forecast: where they come from, when they
arrive, what is normal, and their known odd behaviour. Each fact is marked **checked** (looked at on
the thing itself, on the date given) or **read** (taken from a document or a person, named).*

## In short

The recorded deaths are UCDP's counts of people killed in organised violence, placed on the grid by
views-datafactory. They come with every forecast, as one file holding every month since January
1990.

Two things matter most:
1. **The newest month in the file is usually not complete.** UCDP's update for a month arrives
   around the 20th of the next month. Any later month in the file holds only a few stray early
   reports, and must not be treated as recorded.
2. **Past months change.** UCDP revises its figures, so the same month can differ between two
   deliveries.

## Words used here

| Word | Meaning |
|---|---|
| **UCDP** | The Uppsala Conflict Data Program, which records deaths in organised violence worldwide. |
| **Candidate figures** | UCDP's first, monthly release of a month's events. Later replaced by final figures. |
| **T0, T1** | Two consecutive months. T1 is the month in which UCDP's update arrives; T0 is the month before, the one the update completes. |
| **Stray events** | The few events after T0 that happen to be in an update. They do not make that month recorded. |
| **`month_id`** | VIEWS' number for a month: January 1980 is 1, and each month adds 1. November 2026 is 563. |
| **GAUL** | The UN Food and Agriculture Organization's map of countries and their regions, which gives the codes for regions and countries. |

---

## What they are

- **Deaths in organised violence, recorded by UCDP,** in three types: state-based, non-state and
  one-sided, as UCDP defines them.
- **Placed on PRIO-GRID cells and prepared by views-datafactory.** views-datafactory owns that work;
  a problem with it is raised there, as a GitHub issue.
- **Delivered to crafdapi with each forecast,** as one file named `historical_dataset_<date>.parquet`.
  Checked 2026-12-13 on the file delivered with the run of 1 December 2026:
  - its columns are `month_id`, `priogrid_id`, `lr_ged_sb`, `lr_ged_ns`, `lr_ged_os`, the cell's
    coordinates, and the cell's GAUL codes and names from country down to the second level of
    regions;
  - its months run from January 1990 (121) to November 2026 (563);
  - every month has all 64,742 land cells;
  - **neither the file nor its store record names the UCDP release or the views-datafactory build
    it came from.**
- **The file's store record carries a few facts of its own,** written by views-postprocessing in the
  record's `description`. Checked 2026-12-13 on the record of the file delivered on 14 August 2026:
  `lookup_version` (the cell-to-region lookup used, `land_gaul@f74d3b2b`), `region` (`land_gaul`),
  `expected_cell_count` and `actual_cell_count` (both 64,742), and `unmapped_count` (0). crafdapi
  keeps the record but does not read these facts yet.
- **Regions and countries are made in crafdapi** by adding up the cells. Each cell counts for the one
  region and country that cover most of it. So:
  - small countries without a cell of their own have no rows; The Gambia and Luxembourg are absent
    among the 202 countries served (checked 2026-12-11);
  - totals here differ from UCDP's own country totals.

## When they arrive

**The rule** (the maintainer, 2026-12-11, issue #383):
- UCDP's update arrives about the 20th of month T1, never before, sometimes a little later;
- it holds the full month T0, the month before;
- it may also hold a few stray events after T0, which do not count.

So **the last complete month is always the month before the month in which the update arrived.**
Any later month in the file is incomplete, whatever it holds.

**In practice, the newest month in the file is a stray month.** In the file delivered on 1 December
2026 (checked 2026-12-13):

| Month | Cells with state-based deaths | State-based deaths | Complete? |
|---|---|---|---|
| October 2026 (562) | 541 | 11,047 | yes |
| November 2026 (563) | 3 | 240 | no: stray events only |

**views-datafactory marks the stray month as its last valid month** (read: views-datafactory, on
2026-12-11, issue #383). For this delivery its `last_valid_month_id` was 563, November. Nothing in
the delivery names the last *complete* month, which was 562, October. By views-datafactory's own
definition the label is right. It is still the wrong month to treat as recorded when making or
serving a forecast.

## What is normal

- **Past months change between deliveries.** UCDP first publishes candidate figures and later
  replaces them with final ones, and some events are withdrawn.
  - The changes from candidate to final show no systematic direction (read: Hegre et al. 2020, on
    UCDP Candidate).
  - One withdrawal once left 2,878 deaths in the published figures for four and a half months
    before it was corrected (read: views-datafactory, 2026-12-11).

  So a different figure for a past month, on its own, is not an error.
- **Whole numbers.** No recorded value in the grid file of the December 2026 delivery is a fraction
  (checked 2026-12-11).
- **Most cells, in most months, have no deaths.** A complete month has a few hundred cells with
  state-based deaths: between about 500 and 570 in recent months (checked 2026-12-11, months 558 to
  562). Far fewer means an incomplete month, not a peaceful one.
- **Judge a month on all three types,** and on the number of cells with any deaths against the
  months before, never on one type's total alone. In the delivery of August 2026, the newest month
  had 6 cells with any event against 572 the month before, and one type's total was 0 while the
  others were not (read: a measurement of that delivery, August 2026).

## Known odd behaviour

- **The stray month.** A forecast run that treats it as recorded starts one month late; see
  `forecast_deliveries.md`.
- **Six Azores cells have made-up negative region codes:** four codes, from -3727 to -3730. FAO's
  map leaves out those islands, so they were added from another map with codes that cannot be
  mistaken for FAO's (read: `docs/api/data_dictionary.md`).
- **Two deliveries cannot be told apart by source version,** because the file does not record it
  (checked 2026-12-13, above).
