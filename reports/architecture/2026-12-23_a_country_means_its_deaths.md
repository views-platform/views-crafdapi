# A country's number means the deaths in that country: the investigation's report

**Status:** being written story by story (epic #475). Part 1 is complete. **Nothing in this report
is built.**

Every statement is *checked* (run or read on the thing itself, in this investigation), *read* (taken
from a document or another repository), or *estimated*, and says which where it matters.

**What was measured, throughout:**
- the forecast: CRAF'd's run `chrome_box_forecasting_20261201_044415`, from its delivered files in
  views-models' output folder;
- the recorded deaths: the per-cell file delivered beside it,
  `historical_dataset_20261201_144054.parquet`, with the old cell labels;
- the truth for recorded deaths: views-datafactory's event-counted tables of build v1.24.1
  (`country_month.csv`, fetched by its session on 2026-12-16).

The forecast and the per-cell file come from an earlier views-datafactory build than the tables;
where that matters, it is said.

---

## Part 1. The analyst's contract, and today measured against it

### 1.1 What an analyst expects

Someone who downloads a country's numbers from crafdapi will assume, without being told:

| # | An analyst expects |
|---|---|
| E1 | Every country and region is a row, the small ones included |
| E2 | A country's recorded deaths are UCDP's deaths in that country |
| E3 | A country's forecast covers the same territory as its recorded deaths |
| E4 | Regions add up to their country, and countries to the world |
| E5 | A country's chances (of more than 25 deaths, and so on) come from the joint draws |
| E6 | History and forecast list the same places and join on one key |
| E7 | The country code joins to other data, and its oddities are stated |
| E8 | Every limitation is written down, with its size |

### 1.2 Today, against each

**E1. Every place is a row: no.**
- 202 of GAUL's 272 countries have a delivered cell, and so rows (checked on the forecast run).
  2,432 of GAUL's 3,114 regions have one; 682 do not (read: measured on the run's own geography file
  in this investigation's search of 2026-12-23).
- Seven UN member states have no row: Andorra, The Gambia, Liechtenstein, Luxembourg, Monaco, San
  Marino and Singapore (read, same measurement). The Gambia, Luxembourg and Singapore were checked:
  no cell carries their name; Senegal has 80 cells, Germany 200, Malaysia 145.
- So The Gambia has no forecast and no recorded deaths in crafdapi; its 14 cells count for Senegal.

**E2. A country's recorded deaths are UCDP's: no.** Region and country recorded deaths are the
delivered cells added up by their label (checked in code: `forecast/serialize/outcome_table.py`,
`_recorded_rows`). Against the event counts (checked, 2026-12-16 and 2026-12-23):

| Country | Recorded deaths by label | Counted from events | Period |
|---|---|---|---|
| Burundi, one-sided | 244 | 784 | 1994 |
| Rwanda, one-sided | 738,287 | 770,531 | 1994 |
| Israel | 51,959 | 2,616 | 1990 to October 2026 |
| Palestine | 26,314 | 71,669 | the same |
| United States | 24,330 | 3,045 | the same |
| Mexico | 130,488 | 151,721 | the same |

- 3.7% of all recorded deaths sit under another country in the two countings (half the summed
  differences per country, January 1990 to October 2026). views-datafactory's event-by-event figure
  is 5.4% (read, its ADR-058).
- At region level, regions with no delivered cell hold 234,315 recorded deaths, 5.4% of all; today
  they are counted in the neighbouring region whose label the cell carries.

**E3. The forecast covers the same territory as the recorded deaths: yes, and it is the wrong
territory for both.** Both are the same cells added up by the same labels. Expected deaths in the
first twelve forecast months (December 2026 to November 2027), three types of violence together, by
label (checked, draw by draw, on the run of 2026-12-01):

| Country | Expected deaths, 12 months | Chance of more than 25 state-based deaths in December 2026 |
|---|---|---|
| Israel | 5,716 | 0.86 |
| Palestine | 3,637 | 0.92 |
| Democratic Republic of the Congo | 4,151 | 0.85 |
| Mexico | 4,923 | 0.06 |
| Rwanda | 1,163 | 0.15 |
| United States | 880 | 0.06 |
| Egypt | 416 | 0.05 |
| Senegal | 334 | 0.06 |
| Burundi | 297 | 0.06 |
| The Gambia, Luxembourg, Singapore | no forecast | no forecast |

Israel's forecast is built from the cells labelled Israel, which hold Gaza's border cell: 35,002
recorded deaths in the three years to October 2026 by label, 151 by events (checked). The forecast
carries that fault into the future. A table of event counts cannot repair the forecast, because a
forecast has no events.

**E4. Regions add up to countries, and countries to the world: inside crafdapi yes; against UCDP's
world, no.**
- Inside crafdapi, a cell's country is its region's country, so regions add up to countries by
  construction (checked: `forecast/geography/metadata_table.py`).
- The world is short: 188 recorded deaths since 1990 lie outside the 64,742 delivered cells, and 380
  more lie in no country at all (checked against the event table; the 380 read from its `index.json`).
- The world totals per month differ from the event table's in 48 of 442 months, net 188 deaths, at
  most 29 in a month. Part of that may be the five weeks between the two builds.

**E5. Chances come from the joint draws: yes.** A country's draw is the sum of its cells' draws,
draw by draw, and every summary is read from those sums (checked in code:
`data/handlers/forecast_dataset.py`, `forecast/aggregate/reduction.py`, `forecast/summarize/draws.py`).
The sum is in 32-bit floating point, exact for whole numbers below 16,777,216 per draw. **This is
the one expectation that holds today, and the design must keep it.**

**E6. History and forecast list the same places and join on one key: yes, with a silent edge.**
Both use the GAUL code and the same labels. One edge (checked in code): the recorded deaths are
grouped by the history file's own labels, and a place the forecast does not know is then dropped
without a word. Today both files carry the same labels; the day they differ, deaths disappear.

**E7. The country code joins, and its oddities are stated: partly.**
- The key is the GAUL country code; each country gets the ISO3 code most of its cells carry; among
  the 202 served, no ISO3 code is shared (checked).
- Seven placeholder codes are served as they are, unstated: xAB, xAC, xAP, xHT, xIT, xJK, xMS
  (checked).
- The data dictionary says three ISO3 codes are shared (AUS, PYF, xFR). GAUL shares four (xUK too),
  and none of them is served (read, from views-datafactory's country table).

**E8. Every limitation is written down, with its size: partly.** The data dictionary states the rule
(a cell belongs to the country that covers most of it) and that small countries have no rows. It
does not name the seven missing UN members, give the size of the border error, mention the deaths
outside the cells, or say anything about world totals. Its sentence that each cell belongs to the
country covering most of it is false for about 286 border cells under the old labels (read,
views-datafactory issue 763).

### 1.3 Is the served forecast reconciled? Yes

The data-source page and the roadmap say the CRAF'd forecast is reconciled to the country models;
this had not been checked on the run itself. The run's own files settle it: all 108 forecast files of `chrome_box_forecasting_20261201_044415` carry
`spatial_level: pgm` and `reconciled: True` in their `views_frames` metadata (checked).

What that means: the run was scaled so that each country's labelled cells add up to the country
models' total. It was made on 2026-12-01, before views-datafactory's contract 1.2.0 (served from
2026-12-16), so the country models then learned from cells added up by label too (read: the
contract date is views-datafactory's). The problem of views-models#814, country models counting
another way than the cells, does not affect this run; it would affect the next reconciled run.

### 1.4 Summary of Part 1

| # | Holds today? | The number |
|---|---|---|
| E1 | no | 70 countries, 682 regions, 7 UN members without rows |
| E2 | no | Burundi 1994: 244 against 784; 3.7% to 5.4% of deaths under another country |
| E3 | same territory, wrong for both | Israel's forecast built on cells with 35,002 recorded deaths by label, 151 by events |
| E4 | inside yes, world no | 188 deaths outside cells, 380 in no country; 48 of 442 months differ |
| E5 | **yes** | chances from summed draws |
| E6 | yes, with a silent edge | unknown places dropped without a word |
| E7 | partly | seven placeholder ISO3 codes unstated |
| E8 | partly | sizes missing |

---

## Part 2. The backtest

*Added by story 3 (#478), when views-datafactory's extract of per-cell shares is here (expected by
2026-12-27, its estimate).*

## Part 3. The forecast, split

*Added by story 4 (#479).*

## Part 4. The places, the codes and the world totals

*Added by story 5 (#480).*
