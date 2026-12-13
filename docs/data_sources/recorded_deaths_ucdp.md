# Data source: the recorded deaths (UCDP)

*What is known about the recorded deaths crafdapi serves beside the forecast: where they come from,
when they arrive, what is normal for them, and their known odd behaviour. For the maintainer, and
for whoever designs the checks a delivery must pass. Facts are marked **checked** (looked at on the
thing itself, with the date) or **read** (taken from a document, named).*

---

## What they are

- **Deaths in organised violence recorded by the Uppsala Conflict Data Program (UCDP),** in three
  types: state-based, non-state and one-sided, as UCDP defines them.
- **Assigned to PRIO-GRID cells** and prepared by views-datafactory. views-datafactory owns that
  preparation; a problem with it is raised there, as an issue.
- **Delivered to crafdapi with each forecast** as one file, `historical_dataset_<date>.parquet`.
  Checked 2026-12-13 on the file delivered with the run of 1 December 2026:
  - the columns are `month_id`, `priogrid_id`, `lr_ged_sb`, `lr_ged_ns`, `lr_ged_os`, the cell's
    coordinates, and its GAUL codes and names from country down to admin-2;
  - the months run from January 1990 (121) to November 2026 (563);
  - every month has all 64,742 land cells;
  - the file carries no record of which UCDP version or which views-datafactory build it came
    from.
- **Regions and countries** are made in crafdapi by adding up the cells. Each cell belongs to the one
  region and country that cover most of it. So small countries without a cell of their own have no
  rows: The Gambia and Luxembourg are absent among the 202 countries (checked 2026-12-11). Totals
  differ from UCDP's own country totals.

## When they arrive

- **The rule** (the maintainer, 2026-12-11, #383):
  - UCDP's update arrives about the 20th of month T1, never before, sometimes a little later;
  - it holds the full month T0, the month before;
  - it may also hold a few stray events after T0, which do not count.
- **So the last complete month is always the month before the month of the update.** Any month
  after it is incomplete, whatever the file holds.
- **The newest month in a delivered file is often one of these stray months.** In the file of
  1 December 2026 (checked 2026-12-13):

| Month | Cells with state-based deaths | State-based deaths |
|---|---|---|
| October 2026 (562) | 541 | 11,047 |
| November 2026 (563) | 3 | 240 |

  October is complete. November holds stray events only.
- **views-datafactory's store marks the stray month as its last valid month** (read: the
  views-datafactory session, 2026-12-11, #383). Its `last_valid_month_id` was 563 for this
  delivery. No field in the delivery names the last *complete* month.

## What is normal

- **Past months change.** UCDP first publishes candidate figures and later replaces them with final
  ones. Some events are withdrawn. The changes between candidate and final show no systematic
  direction (read: Hegre et al. 2020, on UCDP Candidate). One withdrawal left 2,878 deaths in the
  published figures for four and a half months (read: the views-datafactory session, 2026-12-11).
  So a past month's figure can differ between two deliveries, and that alone is not an error.
- **Whole numbers.** No recorded value in the grid file of the December 2026 delivery is fractional
  (checked 2026-12-11).
- **Most cells, most months: zero.** A complete month has a few hundred cells with deaths (about 500
  to 570 for state-based deaths in recent months, checked 2026-12-11). Far fewer is the sign of an
  incomplete month, not of a peaceful one.
- **Never judge a month from one type alone.** Look at all three types, and at the number of cells
  with any deaths compared with the months before (read: the note on the newest month, August
  2026).

## Known odd behaviour

- **The stray-month problem above.** A run that treats the stray month as recorded starts its
  forecast one month late (see `forecast_deliveries.md`).
- **Six Azores cells have made-up negative region codes,** four codes from -3727 to -3730, because
  FAO's map leaves out those islands (read: `docs/api/data_dictionary.md`).
- **The file does not say which build it came from,** so two deliveries cannot be told apart by
  their source version (checked 2026-12-13, above).
