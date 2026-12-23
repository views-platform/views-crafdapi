# A country's number means the deaths in that country: the investigation's report

**Status:** being written story by story (epic #475). Parts 1 and 4 are complete. **Nothing in this report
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

**E4. Regions add up to countries, and countries to the world: only if the delivery's labels nest;
against UCDP's world, no.**
- A cell's country and its region are read from two separate labels (`admin1_gaul0_code` and
  `admin1_gaul1_code`; checked: `forecast/geography/metadata_table.py`, `LEVELS`). Regions add up to
  countries only if every region's cells carry one country, which nothing checks. A region whose
  cells name two countries makes every admin-1 request fail at the moment it is asked
  (`outcome_table.place_identity`). *Corrected on 2026-12-23: the first version of this part said
  "by construction", which is not what the code does (found by the review of ADR-050).*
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
| E4 | only if the labels nest (unchecked); world no | 188 deaths outside cells, 380 in no country; 48 of 442 months differ |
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

All checked on 2026-12-23 (script `places_codes_totals.py`, kept with the session's working files),
on views-datafactory's served tables of build v1.24.1 (its country and region tables and its two
name tables) against the per-cell file of 2026-12-01, January 1990 to October 2026, three types of
violence together. GAUL's lists differ a little between views-datafactory's builds: this build lists
2,975 regions; its contract 1.5.0 lists 3,110 (read, from this investigation's search).

### 4.1 The places

| | GAUL lists | With a delivered cell today | Without | Deaths in those without |
|---|---|---|---|---|
| Countries | 272 | 202 | 70 | **14**: The Gambia 11, a disputed area 2, Puerto Rico 1 |
| Regions | 2,975 | 2,432 (3 of them not in this build's list) | 546 | **234,315 in 147 regions, 5.4% of all** |

- **Countries:** 67 of the 70 without a cell had no recorded death in 37 years. Leaving them out
  loses 14 deaths. But an analyst looking for The Gambia, Luxembourg or Singapore finds nothing,
  and cannot tell "no row" from "no deaths".
- **Regions:** this is where the loss is large. The largest are capitals (Kigali, Mogadishu,
  Damascus, Brazzaville; Part 1). Today their deaths are counted in the neighbouring region whose
  label the cell carries; the country total is unchanged.
- The three regions of ours that are not in this build's list (Viet Nam's 3232, 3262 and 3265) each
  lose their only cell under the corrected labels (read, views-datafactory).

**Which places could get a forecast** depends on the shares (story 3): a place gets a forecast if it
has a share of at least one delivered cell. A place none of whose territory lies in a delivered cell
(an island outside PRIO-GRID's land, for example Puerto Rico; read, views-datafactory issue 668) can
only ever have recorded deaths.

### 4.2 Deaths that belong to no place

380 recorded deaths lie in no GAUL country at all (state-based 260, one-sided 120; events at sea or
outside GAUL's polygons; read from the build's `index.json`). No method can give them a country.
They belong in the analyst's documentation as a number.

### 4.3 The codes

- **The key stays the GAUL country code.** It is unique and it is what both tables carry.
- **ISO3 codes in GAUL:** four are shared by more than one country: xFR (five French islands), xUK
  (Akrotiri and Dekelia), AUS (Australia and the Ashmore and Cartier Islands), PYF (French
  Polynesia and Clipperton Island). Sixteen are placeholders starting with x, one of them `xxx`.
- **Among the 202 countries served today** no ISO3 code is shared, and seven placeholders are
  served: xAB, xAC, xAP, xHT, xIT, xJK, xMS.
- **If every GAUL country is served** (story 6 decides), the shared codes arrive with it: a join on
  ISO3 would then duplicate rows for those four codes. The analyst must be told to join on the GAUL
  code, and which codes are placeholders.
- The data dictionary today names three shared codes (AUS, PYF, xFR). xUK is missing.

### 4.4 The world totals

| | January 1990 to October 2026 |
|---|---|
| Months in which the event table and the delivered cells differ | 48 of 442 |
| Net difference | 188 more deaths in the table |
| Months in which the table has more, and fewer | 46, and 2 |
| Largest difference in a month | +29, and -8 |
| Deaths in no country (in neither) | 380 |

- The table counts events that lie in GAUL's territory but outside the delivered cells (PRIO-GRID's
  land leaves some out). Part of the difference may also be the five weeks between the two builds.
- **What follows for the design:** the forecast's world is the sum of its cells, and will stay so,
  because a forecast exists only for cells. The recorded world, counted from events, is slightly
  larger. The two can be made to agree only by documenting the difference, not by forcing it: the
  analyst is told that recorded totals include a few hundred deaths in places the forecast does not
  cover, and how many.
