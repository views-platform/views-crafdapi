# Recorded deaths from event counts: the investigation's report

**Status on 2026-12-16: complete.** Written story by story (epic #451, tracking issue #459).
**Nothing in this report is built.**

The design this report serves is ADR-049 (proposed, not yet read by the maintainer). Words such as
*per-cell file*, *place tables*, *stamp* and *build facts* are defined there.

Every statement is *checked* (run or read on the thing itself, in this investigation), *read*
(taken from a document or another repository), or *estimated*, and says which where it matters.

---

## Part 1. What was measured

**What was compared** (all checked on 2026-12-16; script `measure_served.py`, kept with the
session's working files, not in the repository):
- **the tables views-datafactory serves:** `country_month.csv` and `admin1_month.parquet` of its
  build v1.24.1 (`build_commit` 7053031, contract 1.2.0), fetched by its session on 2026-12-16 at
  08:05 UTC. Each file's checksum was compared with the one that session gave;
- **the per-cell file delivered to CRAF'd on 1 December 2026** (`historical_dataset_20261201_144054`),
  made from an earlier store, **with the old cell labels.**

So every comparison of the two mixes the method (events against labels) with five weeks between
the two builds. 1.3 shows that the five weeks changed almost nothing.

### 1.1 The tables are read here the way views-datafactory means them

Deaths 1989 to 2024, three types of violence together, from the served country table:

| | Read here | views-datafactory's own acceptance check of the same build |
|---|---|---|
| United States | 3,039 | 3,039 |
| Mexico | 141,230 | 141,230 |
| Rwanda | 794,105 | 794,105 |
| Burundi | 50,932 | 50,932 |

### 1.2 The layout

- Country table: 272 countries, every one in every month, months 109 to 564 (January 1989 to
  December 2026), 124,032 rows. Region table: 2,975 regions, 1,356,600 rows.
- No value is missing, negative or fractional.
- **The last month with any UCDP death is 562 (October 2026). Months 563 and 564 hold zeros.**
  Nothing in this build's files says so.
- **Each country's deaths equal the sum of its regions' in all 124,032 country-months.**
- The four made-up Azores codes are in the region table. The code -1 is in neither table.
- Every country and region in the tables has a name in views-datafactory's two name tables.
- The region file's own metadata carries `contract_version` and `build_commit`, and not
  `source_digest`. views-datafactory has added it for its next contract.

### 1.3 World totals: the tables and the cells agree closely

January 1990 to October 2026, the months both have:

| Type of violence | Cells (1 December) | Country table | Table / cells |
|---|---|---|---|
| State-based | 2,626,016 | 2,626,163 | 1.0001 |
| Non-state | 415,451 | 415,475 | 1.0001 |
| One-sided | 1,293,604 | 1,293,621 | 1.0000 |

- Month by month, where a type has 50 or more deaths (441 or 442 of 442 months): the ratio lies
  between 0.999 and 1.005 for state-based, 0.999 and 1.002 for one-sided, and 1.000 and 1.056 for
  non-state (its worst month: 249 against 263 deaths).
- The table holds 188 deaths more than the cells over the whole period: events outside the
  delivered cells.
- Events in no country at all: 380 deaths (state-based 260, one-sided 120), read from the build's
  `index.json`.

**For gate check 7:** a limit of 1% on each type's total over all months, and 10% on a month with
50 or more deaths, would have passed this history with room and would catch a doubled, emptied,
swapped or shifted table. These are proposed limits, not tested ones.

### 1.4 Places the forecast does not know

"Ours" is the per-cell file's set of places, which is also the forecast's: 202 countries and 2,432
regions, **with the old labels.** With the corrected labels 2,497 regions have a cell (read from
views-datafactory), so the region figures below will change with the next delivery.

| | In both | Only in the tables | Deaths only in the tables, 1990 to October 2026 |
|---|---|---|---|
| Countries | 202 | 70 | **14** (The Gambia 11) |
| Regions | 2,429 | 546 | **234,315, which is 5.4% of all recorded deaths** |

The largest regions the forecast does not know: Kigali 84,157; Banadir (Mogadishu) 22,369;
Damascus 12,867; Brazzaville 11,653; Maekel (Asmara) 8,685; Bujumbura 8,627; Khost 6,143.

**So leaving these regions out would drop one recorded death in twenty at region level, most of
them in capitals.** The rehearsal tables, which covered 2018 to 2026 only, had suggested 0.8%.

Three of our regions are not in the tables (3232, 3262, 3265, in Viet Nam): each loses its only
cell under the corrected labels (issue #453).

### 1.5 Country by country: where the two ways of counting differ

January 1990 to October 2026, cells added up by the **old** labels against the event counts:

- deaths that sit under another country in the two countings: 158,626, which is 3.7% of the world
  total. (This is half the summed differences per country. views-datafactory's 5.4% counts event
  by event and is the more exact figure.)
- of 103 countries with 100 or more deaths: 43 differ by more than a tenth, 15 by more than half,
  and 6 are identical.

| Country | By label | By events |
|---|---|---|
| Israel | 51,959 | 2,616 |
| Palestine | 26,314 | 71,669 |
| Democratic Republic of the Congo | 186,723 | 153,640 |
| United States of America | 24,330 | 3,045 |
| Burundi | 29,751 | 51,032 |
| Mexico | 130,488 | 151,721 |
| Rwanda | 775,869 | 794,111 |
| Russian Federation | 32,546 | 40,533 |

**For gate check 8:** these figures are for the old labels. The next delivery carries the
corrected ones, under which Burundi's sum by label is 289,176 and Rwanda's 539,848 (read from
views-datafactory). The share of deaths under another country will then be larger than 3.7%. **The
limits of check 8 cannot be set from this file.** They are set in the rehearsal on the first
delivery made with the corrected labels (2.6).

### 1.6 Where recorded deaths and a forecast will not join

After the change a country's recorded deaths are event counts, and its forecast is still its cells
added up. The last 36 complete months (November 2023 to October 2026) show where the two will
differ most at the month where one ends and the other begins:

| Country | Cells added up by label | Event count |
|---|---|---|
| Palestine | 18,681 | 53,534 |
| Israel | 35,002 | 151 |
| Russian Federation | 6,944 | 15,576 |
| Ukraine | 275,126 | 266,513 |
| Democratic Republic of the Congo | 13,628 | 18,756 |
| Rwanda | 4,220 | 7 |
| United States of America | 2,415 | 6 |
| Congo | 966 | 0 |

A forecast for Israel is made from cells that hold about 35,000 recorded deaths in three years.
The recorded deaths shown beside it will be 151. For Palestine it is the other way round. The
recorded deaths will be right, and the forecast will still carry the labels' fault. **This is the
most visible consequence of the change, and it is the maintainer's to weigh** (Part 4).

---

## Part 2. The tests, designed before any code

### 2.1 What the tests are for, and what they cannot show

The change replaces a number partners receive with another number under the same name. Three kinds
of mistake are possible, and they need three kinds of test:

| Mistake | Example | What catches it |
|---|---|---|
| The code does not do what the design says | a table matched by "newest", not by its stamp | unit tests, written to fail first |
| Something that worked before stops working | the forecast no longer survives a restart | tests that pin today's behaviour, written **before** the change |
| The design itself is wrong for the data | a limit of check 8 that refuses every real delivery | a run on a real delivery; no unit test can show this |

Tests show that the code meets its specification. They cannot show that the specification is
right (Leveson 2011, ch. 2; C-10006, C-10011), and nobody has shown that writing tests first
lowers the number of faults (Beck 2002, ch. 32; C-5767). The reason to write them first here is
narrower: a test that was never seen to fail may be unable to fail (Fowler 2018, ch. 4; C-8839).

**What these tests cannot show, stated in advance:**
- that event counts are the right numbers to serve. That was the maintainer's decision;
- the right limits for checks 7 and 8. Those come from the real tables (issue #453);
- how the store behaves when asked for a level. Only the real store shows that: one line in the
  smoke test after the install;
- memory and time at 1,024 draws on the server.

### 2.2 Tests that pin today's behaviour (written first, before any change)

Such a test records what the code does now, right or wrong, and not what it is supposed to do.
A change then shows up as a difference (Feathers 2004, ch. 13; C-8602, C-8603).

**Already there** (checked: each exists and passes on `development`):

| What is pinned | Where |
|---|---|
| Region and country recorded deaths are the cells added up | `tests/forecast/test_bulk_file.py`, `test_the_history_totals_agree_across_the_three_levels` |
| A region's recorded value is the sum of two named cells | `tests/test_api_endpoints.py`, `test_the_values_are_the_summaries_of_the_summed_samples` |
| A region whose cells are all missing stays missing, not 0 | `tests/forecast/test_outcome_table.py` |
| A place only the history knows is left out, at region level | `tests/forecast/test_outcome_table.py`, `test_a_place_only_the_history_knows_is_left_out_not_served_nameless` |
| The served slice, value for value | `tests/forecast/golden/served_slice.json` |
| The gate's sums by country, and the record of a delivery | `tests/gate/test_checks_change.py` |
| A refused history and a restart | `tests/test_restart_after_refusal.py` |
| The smoke test fails when recorded deaths do not add up | `tests/test_smoke.py` |

**Missing, and to be written before the first change:**

| # | Behaviour to pin | Why it matters for this change |
|---|---|---|
| P1 | The store is asked for the per-cell file by name, category `historical` and type `model`, and takes the newest answer whatever its level | the tables stay out of that answer only because of their type; the test asserts the question sent, since the stand-in for the store ignores it |
| P6 | A **country's** recorded value is the sum of its cells | pinned today for a region only (found by the third review) |
| P7 | A history folder holding files the reader does not know is read without complaint | going back to the release before depends on it |
| P2 | A place only the history knows is left out at **country** level too | today pinned at region level only |
| P3 | A kept recorded-deaths bulk file is served again without being rebuilt | the first install depends on it |
| P4 | A history slot in the disk cache is found by the per-cell file's id alone | the first install depends on it |
| P5 | One cell in each region and country in the shared recorded-deaths test file, and one region in each country in the shared forecast test data (`tests/conftest.py`, `make_history_bytes`, `make_fao_df`), make the sums at two levels the same number | a test built on them cannot tell the old method from the new, and "regions add up to countries" holds trivially; the small world of 2.3 fixes this |

P5 is not a test. It is a fault in the test data that every new test must avoid.

### 2.3 Expected values come from outside the code

A test whose expected value is computed by the code it tests repeats that code's mistakes
(Meszaros 2007, ch. 27; C-6211). "If the area should be 50, then say that it should be 50" (Beck
2002, ch. 29; C-5747).

**A small world worked by hand**, written into the tests as plain numbers:
- two countries, A and B; three regions with cells (A1, A2, B1) and one without a cell (A3, a
  capital inside a cell labelled A1);
- four cells, three months;
- one border cell labelled A that holds 7 deaths, of which 5 happened in B;
- so by label A has 5 more deaths than by events, and B has 5 fewer; region A3 has deaths and no
  cell; the world total is the same both ways.

The same small world gives the per-cell file, the two place tables and the forecast. Every test
below that names a number takes it from this world.

**Figures published by views-datafactory**, for the run on a real delivery (2.6): deaths for 1989
to 2024 counted from events are Burundi 50,934, Rwanda 794,080, United States 3,016 (read from its
ADR-058; it repeats them on its real tables after its run).

### 2.4 The test list

One list, made before the work starts, so that nothing is discovered by accident and each test is
added one at a time (Beck 2002, ch. 25; C-5725). Each test is written, seen to fail, and only then
made to pass (Freeman and Pryce 2010, ch. 1 and 5; C-6292, C-6324). The groups follow the order
of the build.

**A. A table is never taken for the per-cell file**

| # | The test says | It fails when |
|---|---|---|
| A1 | with a newer table of type `historical_table` in the store, the per-cell file is still the one taken, in all three places that ask (the loader's listing, the freshness check, the download) | one of the three asks without the type |
| A2 | before the install, one read of the real store shows the same | the real store treats the type differently from the stand-in |

**B. The reader of a place table**

| # | The test says | It fails when |
|---|---|---|
| B1 | the small world's country table reads to its months, codes and three arrays, as written | any value or its place is wrong |
| B2 | the build facts and the stamp are read from the file's metadata | they are taken from anywhere else |
| B3 | a table with another column, or one missing, is refused by name | the reader guesses |
| B4 | codes written as text are refused; whole-number and decimal codes read the same | "161" and 161.0 are treated alike or apart wrongly |
| B5 | no pandas is imported by the reader | pandas enters new code |

**C. Which files belong together**

| # | The test says | It fails when |
|---|---|---|
| C1 | the tables taken are the two the per-cell file names, although newer ones exist | "newest" is used |
| C2 | a per-cell file that names no tables cannot be loaded: nothing is written to the disk cache, and beside an unchanged forecast the history before stays served | a history without tables is served, or the good one is dropped |
| C3 | a named table that is not in the store: the same. When it arrives, the hourly retry asks **the store** again and loads the history | the retry reads only its cache (the fault the second review found) |
| C4 | one table there and one missing: the same as both missing | half a history is loaded |
| C5 | a table whose bytes do not match the checksum the per-cell file states cannot be loaded | the name alone is trusted |
| C6 | a table's download that breaks off leaves no folder and no partial file behind | a later read finds half a table |
| C7 | with a new forecast and recorded deaths that cannot be loaded, the forecast is served without recorded deaths, `/health` is degraded, and it is tried again within the hour | the forecast is held back, or the failure is silent |
| C8 | a restart in the state of C3 or C7 serves what the running service served | a running and a restarted service differ |
| C9 | when a history that can be loaded arrives, `/health` is healthy again | the alarm never clears |
| C10 | withdrawing the newest per-cell file gives the one before it **with the tables it names** | the withdrawn delivery's tables are used |
| C11 | with the disk cache emptied, the same three files are loaded again | a history id can mean two sets |
| C12 | the history's id, as the loader, the cache and the bulk files see it, is the per-cell file's id | a second identity appears |
| C13 | with a list of approved files set, a history loads only when its three ids are on it | a table is silently left out, or approval of one file is taken for three |
| C14 | a table that arrived damaged is fetched from the store again at the next retry; no file's bytes stay in the in-memory download cache after a failed load | a damaged table fails every retry until a restart |
| C15 | the tables are fetched and verified before the history's folder is written: after a failed load the newest place in the disk cache holds what it held before | a per-cell file is written alone and later read as a loaded history |

**D. The disk cache and the first install**

| # | The test says | It fails when |
|---|---|---|
| D1 | the two tables and their facts lie inside the history's folder and come back after a read | they are kept elsewhere |
| D2 | the history kept for a restart holds its tables; changing the newest slot does not change them | the kept copy shares a file that is written in place |
| D3 | a history folder without tables, as the release before leaves it, is loaded again from the store | the first install serves no recorded deaths |
| D4 | a recorded-deaths bulk file built by the release before is not served | the first install serves the sums by label |
| D5 | the forecast slot is untouched by all of this | the cache's format changed and the forecast is loaded again |
| D6 | the copy kept for restarts, when it has no tables, is treated the same way as D3; the rule sits where every reader of the cache passes | a restart serves a history without tables, or one of four readers skips the rule |
| D7 | the metadata of all three files comes back after a restart | a kept history cannot be judged again |
| D8 | the copy of the history a request works on holds the tables | a slice reads tables another request is using, or none |

**E. The gate's nine checks.** Each has one test where a small correct history passes and one where
a small broken one fails with a message that names what is wrong.

| # | The broken history | Check |
|---|---|---|
| E1 | the tables' build facts differ from the per-cell file's; the stamps differ; **the facts are missing from all three files** (which would otherwise compare as equal) | 1 |
| E2 | a table with a year more; with one month missing; with a zero-filled month after the last | 2 |
| E3 | a place twice in a month; a place missing in one month | 3 |
| E4 | a negative value; a missing value | 4 |
| E5 | a region the forecast knows is not in the table | 5 |
| E6 | a country that is not the sum of its regions | 6 |
| E7 | **every value zero**; every value doubled; two types of violence swapped; all months shifted by one | 7 |
| E8 | **the cells added up by label, delivered as the country table** | 8, lower limit |
| E9 | **the same, made from labels that differ in one cell** | 8, lower limit |
| E10 | two large countries' rows swapped | 8, upper limit |
| E11 | a value that is not a whole number | 9: a warning, and the history is served |
| E12 | a month with three deaths in one type of violence, one of them outside the delivered cells | 7 must **pass**: few deaths are not judged by a ratio alone |
| E13 | each limit of checks 7 and 8, exactly at it and just beyond | the limits are boundaries, not approximations |
| E14 | a broken settings file for the new checks stops the service at start | a check runs without its limits |
| E15 | the settings as shipped make checks 1 to 8 errors and name every limit | a check is made a warning, or loses its limit, and the tests with their own settings stay green |
| E16 | a country whose recorded deaths in the tables changed much since the delivery before is listed, as a warning; a contract version not seen before is reported | what is served is never compared with what was served |

**F. What is served**

| # | The test says | It fails when |
|---|---|---|
| F1 | a country's recorded deaths, as served, are the country table's row: A's number by events, not A's by label | cells are still added up |
| F2 | a region's likewise | as above |
| F3 | the grid level is unchanged, value for value | the per-cell path was touched |
| F4 | **with the tables refused, no region or country recorded deaths are served, and none are made by adding up cells** | the old method comes back as a fallback |
| F5 | beside an unchanged forecast, a history with a bad table leaves the history before it served, at all three levels | good numbers are replaced by none |
| F6 | after a restart in that state, the same is served | a running and a restarted service differ |
| F7 | with a new forecast and a bad table, the forecast is served without recorded deaths, and `/health` is degraded | a bad table passes quietly |
| F8 | the forecast per country is still the cells added up | the forecast path was touched |
| F9 | the recorded-deaths bulk files for regions and countries hold the tables' rows | the bulk path differs from the slice path |
| F10 | the golden file is written by hand from the small world. Today its test writes the file anew from the code when the file is missing; that is not used for this change | the expected values come from the code under test |

**G. Places** (the two ways of ADR-049 point 7; only the tests of the way the maintainer chooses
are written)

| # | If places without a forecast are served | If they are left out |
|---|---|---|
| G1 | region A3 has rows in the recorded-deaths file, with its name, and none in the forecast file | region A3 has no rows, and the gate reports how many deaths were left out |
| G2 | the regions served add up to their country | **the test states that they do not**, and by how much |
| G3 | a slice for A3 answers with recorded months and no forecast months | a slice for A3 answers "unknown place" |
| G4 | a place is never served without a name | as today |

**H. The checks run from outside**

| # | The test says | It fails when |
|---|---|---|
| H1 | `check_levels_add_up` for recorded deaths compares each country with its regions, and no longer cells with regions | the old promise is still checked |
| H2 | for the forecast it compares all three levels, as today | the forecast's promise was dropped by mistake |
| H3 | the smoke test fails when a country is not the sum of its regions | the remaining promise is not checked after an install |
| H4 | the notebook that joins a recorded-deaths file to its forecast file runs on the small world | places differ between the two files and the notebook stops |
| H5 | the rehearsal before an install runs the new release's download, checksums and gate on the store's real delivery, and reports what it would serve | the change is installed onto a delivery it refuses, with nothing to fall back on |

About 75 tests. That is an estimate from this list, not a count of anything written.

### 2.5 Tests that change, and tests that go

A test that fits the old structure is not kept beside the new one (Beck 2002, C-5784; Meszaros
2007, ch. 3, C-5859). Changed, not deleted, because each still says something true:

| Test | Today it says | It will say |
|---|---|---|
| `test_the_history_totals_agree_across_the_three_levels` | cells add up to regions and countries | regions add up to countries; cells do not, and the small world's border cell shows the difference |
| `test_the_values_are_the_summaries_of_the_summed_samples` | a country's recorded value is two cells added up | the forecast's is; the recorded value is the table's row |
| `test_a_region_whose_cells_are_all_missing_stays_missing` | a sum over missing cells is missing | removed for recorded deaths: the tables hold a number for every place and month (check 4) |
| the golden slice | sums by label | the tables' rows |
| `tests/test_smoke.py`, "sb_actual adds up" | three levels | regions to countries |

### 2.6 The run on a real delivery

The old sums and the new counts are compared once, on a real delivery, before the change is
released (Fowler 2018, "Substitute Algorithm", C-8865; Newman 2021, parallel run, C-6662). It is
a script in the repository's `scripts/`, run by hand; it needs files that are not in the
repository.

It must show:
1. the three published figures of 2.3, each within what views-datafactory says its own real tables
   give;
2. the share of all recorded deaths that sit under another country in the two countings, and the
   number of countries that differ by more than a set share: these two numbers become the limits
   of check 8;
3. the world totals per type of violence in the tables and in the cells: this becomes the limit of
   check 7;
4. the countries where recorded deaths and forecast will differ most. This list goes to the
   maintainer and into the partner guide;
5. all nine checks passing on the real history, and each of E7 to E10 failing when the real tables
   are damaged in that way.

Point 5 is the test of the limits. A limit that a unit test passes and a real delivery fails is
the mistake that made the service refuse a correct history, or serve a wrong one.

### 2.7 The audit by planted errors

After each build story with code, an agent that did not write the code plants errors in it, in its
own copy of the repository, and reports which ones the tests did not notice (Petrović and
Ivanković 2018; C-6911, C-6913). A planted error that changes nothing a user could see is not
counted (Jia and Harman 2009; C-6906).

Errors that must be among those planted, because each is a way this change could fail silently:
- the tables are taken by "newest", not by the names the per-cell file states;
- a checksum is computed and not compared;
- **when the tables are missing, the cells are added up** (the fallback the design forbids);
- a check of the nine is made a warning, or its limit is moved to where it can never trip;
- the lower limit of check 8 is removed;
- a first-install rule is skipped; the new mark is dropped from the bulk files' names;
- the type is left out of one of the three questions to the store.

In the last epic the same audit found 39 planted errors that tests written by the author had let
through (read from the post-mortem of 2026-12-14).

---

## Part 3. What could go wrong

Each item names what would catch it: a gate check of ADR-049 (point 5), a test of Part 2, a
sentence in the partner guide, or nothing, with the reason it is accepted. The planned change is
weighed before it is made, which is where changes most often go wrong (Leveson 2011, ch. 12;
C-10088).

### 3.1 Wrong numbers served

| # | What goes wrong | What catches it |
|---|---|---|
| R1 | Months after UCDP's last complete one are delivered as zeros and read as months without deaths | views-postprocessing cuts them; gate check 2; test E2 |
| R2 | A table arrives empty, doubled, with types of violence swapped, or shifted by a month | gate check 7; test E7 |
| R3 | The tables are the cells added up by label after all, exactly or nearly: the old method under the new name | gate check 8, lower limit; tests E8, E9 |
| R4 | Tables and cells come from different views-datafactory builds | gate check 1; test E1 |
| R5 | The files of two deliveries are paired, or the wrong one of two tables with the same name is taken | the per-cell file names its tables and their checksums; gate check 1; tests C1, C5, C10, C11 |
| R6 | The service falls back to adding up cells when the tables are missing | test F4; an error planted in the audit (2.7) |
| R7 | **The first install serves the old sums**, from bulk files built by the release before | the new mark in the files' names; test D4; a prediction written before the install |
| R8 | A table is taken for the per-cell file | the tables have a document type of their own, which today's question to the store already leaves out; tests P1, A1; the read of the real store before the install (A2) |
| R9 | Two countries' rows are swapped upstream | gate check 8, upper limit, for large countries (test E10). For small ones only the warning that compares with the delivery before (test E16). views-datafactory compares its tables with UCDP's own country field before it publishes |
| R10 | Deaths are placed in the wrong region of the right country | **not caught: accepted**, for the same reason |
| R11 | views-datafactory changes what a column means, without a new version, and the numbers still look plausible | gate check 8 guards the size of the difference, not its meaning. Two more signals: views-datafactory now keeps a list of who reads which column and asks each reader before a meaning changes (its issue 812, opened on this investigation's request; Breck et al. 2017, C-10310); and crafdapi reports a contract version it has not seen (test E16) |

### 3.2 Nothing served, or the service stuck

| # | What goes wrong | What catches it |
|---|---|---|
| R12 | A per-cell file is uploaded before its tables | it cannot be loaded; the monitor alarms; the hourly retry asks the store again; tests C3, C8 |
| R13 | A delivery's tables never arrive | the same, until a new delivery; the alarm stays on; tests C3, C7 |
| R14 | The first install finds a history without tables in the disk cache and serves no recorded deaths | such a folder is loaded again; test D3 |
| R15 | **The limits of checks 7 and 8 are wrong:** every real history is refused, or nothing is ever caught | set from the real tables, never from the small world; the run on a real delivery (2.6, point 5); tests E12, E13; looked at again after each delivery (issue #409) |
| R16 | crafdapi's change is installed before any delivery has tables: no history can be loaded | the read of the store before the install (test H5); the release order of ADR-049 point 10 |
| R17 | A fault in one table removes the recorded deaths at every level, the grid included | **accepted** (the price named in ADR-049 point 3). The monitor alarms; the runbook says what to do |
| R18 | The host that runs the delivery has no credential for views-datafactory's reference files | views-postprocessing builds and checks all three recorded-deaths files before it uploads anything, the forecast included; so no delivery is made, and crafdapi keeps serving what it has. The maintainer provides the credential |
| R19 | An upload breaks off after the forecast is in the store | crafdapi serves the new forecast without recorded deaths at once, `/health` degraded; test C7. This can happen today |
| R35 | The real store treats the document type differently from the test's stand-in, which checks only that a method exists | the read of the real store before the install (A2); the tests assert the question sent (P1) |
| R36 | **Going back to the release before** after the new one has run: the old release ignores the tables and serves the sums by label again, with no signal | a sentence in the runbook; test P7; a prediction written before any rollback |
| R37 | **A withdrawn delivery is served again from the copy kept for restarts.** A fault in today's code, found by this review | issue #461, fixed before this change is built |
| R38 | The alarm fires and the maintainer cannot tell from `/health` which file is missing | the message of "could not be loaded" names the per-cell file, the table and the reason; a runbook entry for each of the three reasons |
| R39 | **The first real delivery is refused** because a limit was set from the rehearsal tables | the run of 2.6 is made on the files in the store before the install |
| R40 | **The first install has nothing to fall back on.** The history kept by the release before has no tables. If the first load fails for any reason, recorded deaths disappear at every level where they were served | the rehearsal before the install (test H5); the remedy is to go back to the release before, which the runbook must say |
| R41 | A table that arrived damaged stays in the in-memory download cache and fails every retry | test C14 |
| R42 | While tables are missing, every hourly retry downloads the per-cell file and judges the forecast again | **accepted**: it exists today for a history that cannot be loaded, and ends with the next delivery |

### 3.3 Right numbers, wrongly understood

| # | What goes wrong | What catches it |
|---|---|---|
| R20 | A partner adds up the grid file and gets another country total than the country file | a sentence and an example in the partner guide, before the first key |
| R21 | A country's recorded deaths and its forecast do not join at the month where one ends and the other starts | not a fault in the data. The list of countries from the real delivery (2.6, point 4), in the guide; the maintainer's go-ahead is given with that list |
| R22 | The event count is read as exact | a sentence in the guide: locations are uncertain near borders (Weidmann 2015, C-4663; Croicu 2026, C-4669) |
| R23 | A reader takes `cm` to mean "added up from cells" | each table's metadata says how it was counted |
| R24 | Today's borders are applied to every year, and nobody says so | a sentence in the guide |
| R25 | Regions served do not add up to their country, because places without a forecast were left out | the maintainer's decision (ADR-049 point 7); tests G1, G2; smoke test H3 |
| R26 | A place is served with no name, or with two names | views-postprocessing refuses a delivery where one code has two names; test G4 |

### 3.4 The change itself

| # | What goes wrong | What catches it |
|---|---|---|
| R27 | The old promise, "the levels add up", is still stated or checked somewhere | the lists of documents and tests in ADR-049; tests H1 to H3; a search for the phrase in the last build story |
| R28 | A test passes on the shared test file because every cell is its own region and country | the small world of 2.3; P5 |
| R29 | The tests written by the author cannot fail | each is seen to fail first; the audit by planted errors (2.7) |
| R30 | The gate's own sums by label (for two older checks, the record of a delivery, and check 8) are taken for served numbers by a later change | the code names them for what they are; ADR-049 point 5 says they are never served |
| R31 | Three repositories release in the wrong order | the order is written in the build outline (Part 4) and in views-postprocessing issue 384 |
| R32 | Two deliveries within one second get the same stamp | **accepted**: deliveries are monthly, and the tables are found by the names the per-cell file states, not by the stamp |
| R33 | Recorded history later arrives as draws, and the tables' shape no longer fits | out of scope; named in ADR-049 point 11 |
| R34 | The design's central rule (ADR-049 point 3) is itself wrong | three independent reviews found it wrong three times; the fourth version is traced case by case in the record, and that table is reviewed once more (3.5) |

### 3.5 What the independent reviews added

Three reviewers that had not seen the author's reasoning read the design, and the third read
Parts 2 and 3 of this report as well. What they changed:

| Review | Found | Now |
|---|---|---|
| 1, on the design's first version | a table of zeros passed every check; leaving out places breaks "regions add up to countries"; a state with the grid served and the rest withheld does not fit the gate | checks 7 and 8; a decision for the maintainer; a history is served whole or refused whole |
| 2, on the second version | "newest per-cell file with newest tables" fails at the first install and in three other sequences; check 8 passed a near-copy of the old method | tables named by their per-cell file; the first-install rules; check 8 with two limits |
| 3, on the third version and this report | the waiting state "delivery not finished" was undefined in three situations; no test covered a restart in that state, one table missing, a missing set of build facts, or the shipped severities; the test named as pinning a country's value pins a region's; going back to the release before, the alarm's wording and the first real delivery were missing from this list; **today's withdrawal of a delivery is faulty** | no waiting state; tests C2 to C9, D6 to D8, E1, E15, E16, P6, P7, H5; items R35 to R39; issue #461 |

**The fourth review** read only the case table of ADR-049 point 3, traced through the code, not
run. Its first line: "The rule holds on today's code paths: no blocker." It found three gaps, now
in the record and in this report: the first install has no fallback (R40, H5); a damaged table
could stay in a download cache (R41, C14); and two rules hold only if they sit in one particular
place in the code (C15, D6). It confirmed that the hourly retry asks the store again, that a new
forecast is served when its history cannot be loaded, and that a restart serves what a running
service does.

---

## Part 4. The outline of the build, and the maintainer's decisions

### 4.1 The outline of the build

Small stories, each its own pull request. Stories 2 to 6 add tested code that nothing uses yet, so
`development` keeps working as today until story 7 (Feathers 2004, ch. 6; C-8613, C-8614). Only
story 7 changes what the service does (Fowler 2018, "The Two Hats"; C-8821).

| # | Story | Changes behaviour? |
|---|---|---|
| 0 | Repair the withdrawal of a delivery (issue #461): the test first | yes, a fault |
| 1 | Pin today's behaviour: the tests P1 to P7 of 2.2 | no, tests only |
| 2 | The small world of 2.3 as test data | no, tests only |
| 3 | The reader of a place table (tests B) | no, unused code |
| 4 | Fetching the two tables a per-cell file names, with their checksums (tests C, as far as they need no loader) | no, unused code |
| 5 | The gate's view of the tables, the nine checks and the two warnings, with their settings (tests E) | no, unused code |
| 6 | The tables inside the history's folder in the disk cache; the rule for a folder without tables (tests D) | no, unused code |
| 7 | **The switch:** the loader fetches three files; the checks run; a level's recorded deaths come from the tables; places, the slice route, the bulk files' new mark, the record of a delivery (tests A, C, F, G) | **yes** |
| 8 | The checks from outside and the documents: `data_checks`, the smoke test, the notebooks, the partner guide, the data dictionary, the changelog, the runbook, the notes in ADR-046 and ADR-047 (tests H) | yes, what partners read |
| 9 | The rehearsal on a real delivery with tables (2.6): the limits of checks 7 and 8, the list of countries of 1.6 for the guide | no, settings |
| 10 | Release and install, with predictions written first | |

- Each story with code: a code review, and an audit by planted errors (2.7).
- Story 7 is the only large one. It is where the first three versions of the design went wrong,
  and it gets the highest level of review the maintainer allows.
- **Story 9 cannot start before views-postprocessing has delivered a history with tables.**

**In other repositories:**
- views-postprocessing issue 384, to be edited: the per-cell file names its tables; document type
  `historical_table`; the stamp; the same months; all three files built and checked before any
  upload. Its session has agreed to each.
- views-datafactory: nothing.
- The host that runs the delivery needs views-datafactory's credential for its reference files.
  That is the maintainer's to provide.

### 4.2 The maintainer's decisions

Five, each with the proposal of ADR-049 and the number behind it.

| # | Decision | Proposed | The number |
|---|---|---|---|
| 1 | How the two tables are told apart from the per-cell file in the store | a document type of their own, `historical_table` | the two other routes need a release in crafdapi first, or one in views-pipeline-core |
| 2 | Places with recorded deaths and no forecast | serve them | left out, regions lose 234,315 deaths, 5.4% (1.4); countries lose 14 |
| 3 | The first month of recorded deaths | January 1990 at every level | the tables also have 1989 |
| 4 | Until deliveries carry the tables | keep serving the sums by label, as today | nobody holds a key |
| 5 | The go-ahead, knowing that recorded deaths and forecast will not join for some countries | to be given by the maintainer | Israel: 151 recorded against a forecast built on 35,002 (1.6) |

Decision 5 is a research question, and it may be the larger one: the same fault remains in the
forecast per country. That is views-postprocessing issue 382, and outside this change.
