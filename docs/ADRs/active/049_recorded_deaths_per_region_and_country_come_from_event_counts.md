# ADR-049: Recorded deaths per region and country come from event counts, not from adding up cells

**Status:** Proposed by a session on 2026-12-15, and rewritten twice the same day after two
independent reviews (see "How this record was checked"). **Not yet read by the maintainer.** The
decision it rests on is his (see "The decision"). The design is a proposal. Six points in it are
his to decide and are marked **[maintainer]**. Nothing here is built.
**Date:** 2026-12-15
**Deciders:** Simon (maintainer)
**Consulted:**
- issue #433, and the investigation in epic #451: the measurements are on issue #453, the agreed
  delivery on issue #454;
- views-datafactory: its ADR-058 and its release 1.24.0;
- views-postprocessing: its issue 384;
- ADR-046 (one bulk file per level and target), ADR-047 (the input gate), ADR-048 (the served
  delivery is kept apart).

**Amends, if accepted:**
- ADR-046, section 4 ("the admin-1 and country totals are sums over the grid file's cells only";
  "for admin 1 and country this is the grid cells' recorded deaths added up"), its consequence
  that history files are "one grouping of the cell history", and acceptance point 3;
- ADR-047, point 7: "the country totals of recorded deaths equal the sum of their cells" stops
  being an example of levels that add up.

ADR-046 section 5, ADR-047 section 2 and ADR-048 section 3 are **not** amended: a history that is
refused or cannot be loaded is handled exactly as they say. This record widens what "the history"
is: ADR-048's word list calls a delivery "one recorded-deaths file"; it becomes three.

---

## In short

crafdapi serves recorded deaths at three levels: grid cell, region and country. Today it makes the
region and country numbers itself, by adding up grid cells by their label. That puts deaths in the
wrong country at borders. Under this record crafdapi adds up nothing for recorded deaths. It serves
the region and country numbers that views-datafactory counts from the events themselves. They
arrive as two more files in each delivery. Forecasts are still added up from cells.

One promise to partners goes: recorded deaths in grid cells no longer add up to regions and
countries. One can stay: recorded deaths in regions add up to countries. It stays only if every
place in the tables is served, which is one of the maintainer's decisions (point 7).

## Words used here

| Word | Meaning |
|---|---|
| **Recorded deaths** | Deaths in organised violence as UCDP has recorded them, per month. crafdapi also calls this the history. |
| **Label** | The one region and the one country a grid cell is given: the one that covers most of it. |
| **Added up by label** | A country's number made by adding up the cells that carry its label. What crafdapi does today. |
| **Event count** | A country's number made by placing each recorded event by its own coordinates. What views-datafactory's tables hold since its release 1.24.0. |
| **Per-cell file** | The recorded-deaths file crafdapi receives today: one row per grid cell and month. |
| **Place tables** | The two new files: recorded deaths per country and month, and per region and month. |
| **A history** | From this record on: the per-cell file and the two place tables of one delivery, together. |
| **Build facts** | Three values views-datafactory writes on what it publishes, to say which of its builds it came from: `contract_version`, `build_commit` and `source_digest`. Since its contract 1.2.0 its cell store and its tables carry the same three. |
| **Stamp** | The date and time in a delivered file's name, as in `historical_dataset_20261201_144054.parquet`. |
| **Rehearsal tables** | A copy of the two tables that views-datafactory made on 2026-12-15 with the code of its release 1.24.0, for the months of 2018 to 2026 only. Same layout as the real ones; not the numbers partners will get. It was made from an older download of UCDP's data, whose last complete month is March 2026; that is why its last nine months are zeros. The real tables did not exist yet. |

## Why this is needed

A grid cell has one country. Fighting concentrates in border towns. So a cell on a border holds
deaths from two countries and gives them all to one.

views-datafactory measured it on UCDP's data for 1989 to 2024 (its ADR-058; read from that record,
not measured here):
- 5.4% of all recorded deaths, 212,086, sit under a different country by label than by the event's
  own coordinates;
- the United States gets 24,861 by label and 3,016 by events; the rest are deaths on the Mexican
  side of the border;
- Burundi gets 29,719 by label and 50,934 by events.

Checked here on 2026-12-15, on the per-cell file delivered on 1 December: added up by label for
January 1990 to December 2024, the three types of violence together, Burundi gets 29,719. So this
repository reads that file the way views-datafactory does.

Correcting the labels does not help. One cell on the border of Rwanda and Burundi holds 192,690
deaths (read from ADR-058). views-datafactory's release 1.24.0 corrects the labels of 288 cells,
and Burundi's sum by label then becomes 289,176 (read from views-datafactory's issue 770; that the
rise comes from that one cell changing hands is this record's reading of the two figures). The method is the fault, not the labels.

The tests could not see it. crafdapi's promise was "the levels add up", the code kept it, and
about 1,800 tests confirmed the arithmetic. The requirement was wrong, not the code (Leveson 2011,
ch. 2; library claims C-10006, C-10011).

## The decision

**The maintainer, 2026-12-15 (recorded on issue #433):** crafdapi's recorded deaths per region and
per country come from views-datafactory's event counts. Forecasts stay added up from cells. The
per-cell recorded deaths do not change.

Everything below is the proposed way to do that.

## The design

### 1. crafdapi adds up nothing for recorded deaths

- Grid level: the per-cell file, as today.
- Region and country level: the values of the place tables, unchanged. crafdapi makes no sum and no
  correction.
- The place tables are never rebuilt from the cells.

### 2. The place tables arrive in the delivery, from views-postprocessing

The outline was agreed with views-postprocessing and views-datafactory on 2026-12-15 (issue #454)
and filed as views-postprocessing issue 384. crafdapi reads no other source: one store, one
interface. The reviews of this record changed four things in it, listed at the end of this point.

| | Per-cell file | Country table | Region table |
|---|---|---|---|
| Store category | `historical` | `historical` | `historical` |
| Level (`loa`) | `pgm` | `cm` | **[maintainer]** a new word; proposed `admin1_month` |
| File name | `historical_dataset_<stamp>.parquet` | the same stamp in its name | the same stamp in its name |
| Keys | as today | `month_id`, `admin1_gaul0_code` | `month_id`, `admin1_gaul1_code`, `admin1_gaul0_code` |
| Recorded deaths | `lr_ged_sb`, `lr_ged_ns`, `lr_ged_os` | the same | the same |

- **The three files are told apart by the store's level field, not by new categories.**
  views-pipeline-core refuses any category other than `forecast` and `historical` at upload
  (checked by views-postprocessing in the installed release 3.6.0). New categories would mean a
  change and a release in a third repository. The level field already exists and means the level.
  - **[maintainer]** This route, or new categories with a views-pipeline-core release. Proposed:
    this route.
  - No word for "region, per month" exists on the platform beside `pgm` and `cm` (searched by
    views-postprocessing in five repositories). views-datafactory calls the table `admin1_month`.
  - crafdapi must then ask the store for the per-cell file by category **and** level. Today it asks
    by category only and takes the newest (`managers/prediction/manager.py`, `get_latest_file_id`),
    so a table would be taken for the per-cell file. This filter changes nothing today, and is
    released and installed before the first delivery with tables.
- **The three files of one delivery carry the same stamp in their names:** the date and time that
  the per-cell file's name already holds. The stamp is what says "these three belong together".
- The column names are those of the per-cell file, so one name means one thing in a delivery.
- **The three files cover the same months:** exactly the months of the per-cell file as built.
  views-datafactory's own tables start a year earlier (January 1989 against January 1990), and
  hold zeros, not blanks, after its last complete month, with nothing in the files to say where the
  zeros start (checked on the rehearsal tables, whose last nine months are exact zeros).
  views-postprocessing delivers neither the earlier year nor the zeros. Since views-datafactory's
  release 1.23.0 that last complete month is also where views-postprocessing cuts the per-cell file
  (read from both repositories), so the three files end in the same month.
- **Each file carries the build facts in its Parquet file metadata, each taken from the source that
  file was made from:** the per-cell file's from views-datafactory's cell store, the tables' from
  its `index.json`. If one set of values were written onto all three, comparing them would prove
  nothing.
- **Each table's metadata says how it was counted:** from events, not added up from cells. In
  views-models `cm` names a country made by adding up cells; the same word here names the same
  level made another way.
- **views-postprocessing uploads the two tables first and the per-cell file last.**

Changed since issue 384 was filed, and to be written into it after the maintainer has seen this
record: the level field in place of new categories; the shared stamp; the same months; the order of
the uploads. views-postprocessing has agreed to the last three in outline (issue #454).

### 3. A history is three files, served whole or refused whole

- **Which files:** crafdapi takes the newest per-cell file, as today, and the country table and the
  region table that carry its stamp. Never "the newest table".
- **A history's identity stays the per-cell file's id.** One per-cell file has exactly one stamp,
  and so exactly one pair of tables. So:
  - withdrawing a history by its id works as today: the per-cell file before it is taken, with its
    own tables;
  - a history loaded again after the disk cache was lost is the same three files;
  - a repair is a new delivery: three new files with a new stamp.
- **A per-cell file whose tables are not in the store is an unfinished delivery.** crafdapi does
  not load it, refuses nothing, and keeps serving what it serves. It looks again at the next check.
  With the tables uploaded first this does not happen in a normal delivery. If the tables are still
  missing after an hour, it is reported as an error on `/health`, as a refused history is.
- The two tables are small (estimated: under 1.5 million rows together). They are kept inside the
  history's folder in the disk cache, with their build facts. The cache's record format does not
  change, and a history kept for a restart (ADR-048) holds everything needed to judge it again.
- **A history whose tables cannot be read, do not carry the same build facts as its per-cell file,
  or fail a check of point 5, is a refused history.** It is handled exactly as today (ADR-047
  section 2, ADR-048 section 3): the forecast is served without recorded deaths; beside an
  unchanged forecast, the history already served stays served, in a running service and after a
  restart; `/health` is degraded and the monitor alarms.
- **crafdapi never adds up cells when the tables are missing.** A number that changes its meaning
  with what happened to arrive is worse than no number (Ousterhout 2018, ch. 14; C-883).
- There is no state in which the grid level is served and the other two are withheld. So the gate
  needs no new kind of finding and the routes no new refusal.

**The first install.** When this is installed, the service will already hold a history loaded by
the release before: a per-cell file with no tables in its folder, and recorded-deaths files for
regions and countries built by adding up cells. Two rules make the install safe:
- a history folder without tables is treated as not in the cache, and loaded again from the store;
- the recorded-deaths bulk files get a new mark in their names, so a file built by an earlier
  release is never served. Today a kept file is named by the forecast's and the per-cell file's ids
  only and is served without being rebuilt (`managers/bulk_files.py`).

*The other designs considered, and why not:*
- *Three separate kinds of history,* each with its own slots, identity and place in the loader. It
  touches every place that assumes one history file.
- *Grid served, regions and countries withheld, when only the tables fail* (the first version of
  this record). The gate knows only "forecast", "history" and "both"; beside an unchanged forecast
  it would replace good served numbers with none, which ADR-048 forbids; and a running service and
  a restarted one could serve different things.
- *The newest per-cell file with the newest tables* (the second version). A table that arrives
  after its per-cell file was refused for ever; one history id could mean two sets of files; and
  withdrawing a history left its tables in use.

**What this changes in crafdapi** (about ten places): the store listing and the download, to fetch
three files; the streaming reader, to read the build facts before the downloaded file is deleted;
a reader for the tables; the gate's view of the history and its new checks; the function that
makes a level's recorded deaths (`outcome_table._recorded_rows`); the place lists and names; the
slice route's check of place ids; the bulk files' names.

**The price, plainly:** in a normal month the forecast is new too. A fault in one table then
removes the recorded deaths at every level, grid included, until a new delivery arrives.

### 4. One small reader, separately tested

- A new, small piece reads a place table into plain arrays: months, place codes, one array per type
  of violence, and the build facts. No pandas.
- It is written and tested by itself, and then used by the one function that makes a level's
  recorded deaths (Feathers 2004, ch. 6, "Sprout Class"; C-8614).
- views-postprocessing has already turned views-datafactory's names into the delivery's names. So
  this reader translates nothing. It refuses a table whose columns are not the agreed ones.

### 5. What the gate checks on the place tables

All are checks on the history: an error refuses the history (point 3).

| # | Check | What it catches | Severity |
|---|---|---|---|
| 1 | The three files carry the same build facts | tables and cells made from different views-datafactory builds | error |
| 2 | The tables have exactly the per-cell file's months | an added year; a zero-filled month after the per-cell file's last; a missing month | error |
| 3 | Exactly one row for every place in every month, and the same places in every month | a table that lists only places with events; a place twice | error |
| 4 | Values are not negative and not missing | a broken export | error |
| 5 | Every place the forecast knows is in the tables | forecast and tables made with different labels | error |
| 6 | Each country's deaths equal the sum of its regions', within a small relative tolerance | the one promise that stays (point 6) | error |
| 7 | **World totals:** per type of violence, the world's deaths in the country table are close to the world's deaths in the cells | all zeros; values doubled; types swapped; months shifted | error |
| 8 | **Country by country:** the two ways of counting agree for most countries and differ for some. The number of countries that differ by more than a set share, and the share of all deaths that sit under another country, both lie between a lower and an upper limit | the cells added up by label delivered as event counts, exactly or nearly; countries' codes swapped; deaths moved between countries | error |
| 9 | Values are whole numbers | as for the cells today | warning |

- **Checks 7 and 8 tie the tables' values to something.** Without them the gate would check only
  the tables' form: a table holding zero in every row passes checks 1 to 6 (found by the first
  review). A check that only asked "is anything different from the sum by label" would pass a
  table made by the old method from slightly different labels (found by the second review). So
  check 8 has a lower and an upper limit.
- **Their limits are set from the real tables before anything is built** (issue #453, questions M3
  and M4). Check 7 is not judged by a ratio alone where a type of violence has few deaths in a
  month: one event would move the ratio. Too strict a check gets switched off; too loose a one
  catches nothing (Beyer et al. 2016, ch. 26; C-6956).
- Check 8 is judged over all months together.
- Whether the newest month is complete is still judged on the per-cell file, by its data (the check
  added for issue #415). Check 2 gives the tables the same newest month.

**Not caught by any check, and accepted:** deaths moved between two regions of one country; two
small countries' codes swapped; a place missing from the tables in every month that the forecast
does not know. views-datafactory checks its own tables before publishing, against UCDP's own
country field. crafdapi does not repeat that.

Existing checks, all unchanged:
- `same_cells_in_both` compares the forecast with the per-cell file.
- `quiet_places_stayed_quiet` compares like with like: the forecast added up by label against the
  per-cell file added up by label. It judges the models, not the labels.
- `revisions_are_listed`, and the record of each delivery it reads, use the per-cell file added up
  by label.

So the gate still adds up cells **inside itself**: for these two comparisons, for the record, and
for check 8. That sum is never served.

### 6. What crafdapi promises instead of "the levels add up"

| | Forecast | Recorded deaths |
|---|---|---|
| Grid cells add up to regions | yes, as before | **no** |
| Regions add up to countries | yes, as before | **yes, if every place in the tables is served** (point 7) |

- "Regions add up to countries" holds in the tables because views-datafactory gives each event its
  region and its country from one lookup, and refuses to publish otherwise (recorded on issue
  #454). Checked here on the rehearsal tables: each country's deaths equal the sum of its regions'
  in all 29,376 country-months (272 countries, 108 months, months without deaths included), for
  each type of violence.
- The check run after every install (`data_checks.check_levels_add_up`, from the smoke test) is
  split in the same way: for the forecast, cells against regions and against countries, as today;
  for recorded deaths, each country against the sum of its regions only.

### 7. Places

- A place the forecast knows is always in the tables when both are made with the same labels: a
  region or country has rows when it has a cell or an event. Check 5 holds it.
- **[maintainer] A place with recorded deaths and no forecast.** The tables hold places that have
  no grid cell of their own, because they are smaller than a cell or lie inside one that a larger
  neighbour covers. Today such a place has no row, and its deaths are served under the neighbour
  whose label the cell carries. Measured on the rehearsal tables, 2018 to 2024, three types
  together:
  - countries: 70 are only in the table. They hold 1 death;
  - regions: 535 are only in the table. They hold 9,655 deaths, 0.8% of the world's 1,138,284, all
    but one of them inside countries the forecast does know. The largest: Banadir (Mogadishu)
    1,975; El Nabatieh 1,735; Kapisa 1,304; Khost 1,024; Damascus 988; Beirut 446.

  Two ways:
  - **Serve them (proposed).** The recorded-deaths files hold every place in the tables; the
    forecast files hold the places with cells. Regions then add up to countries. It needs more
    from the delivery: each place's names and its country's ISO code in the tables. crafdapi takes
    them from the forecast today, and never serves a place without a name. This is **not** in
    issue 384. It also needs a slice route that accepts a place the forecast does not know, and a
    change to the notebook that joins a recorded-deaths file to its forecast file.
  - *Leave them out.* Nothing more is delivered. But the served regions then add up to less than
    their country (Somalia without Mogadishu), and the promise of point 6 is not made.
- The four made-up region codes for the Azores (-3727 to -3730), which the forecast carries, are in
  the tables (checked on the rehearsal tables).

### 8. Months

- **[maintainer]** Recorded deaths start in January 1990 at every level, as the per-cell file does,
  although views-datafactory has 1989 per country and region. Proposed: one first month for all
  recorded deaths; check 2 holds it. The alternative is twelve more months at two of the three
  levels, and check 2 would then say so.

### 9. What the partner guide must say

Not decisions, but sentences that must be in the guide before the first key is given out:
- Recorded deaths in grid cells do not add up to regions and countries, with one example.
- A country's recorded deaths and its forecast are counted in two ways, and differ where a border
  town lies in a cell labelled with the neighbour. The size, country by country, comes from the
  real tables (issue #453, question M3).
- Today's borders (GAUL 2024) are used for every year: an event of 2005 in today's South Sudan
  counts for South Sudan. The cells' labels already work this way. The tables do not follow UCDP's
  own country field; the two disagree for 2.86% of events (read from ADR-058).
- Events that fall in no country are in no row: 46 events and 353 deaths in UCDP's data for 1989 to
  2024 (read from ADR-058).
- The event count is better than the sum by label, and not exact. In UCDP's event data 31.1% of
  events have a location that is only an administrative centre (Croicu 2026; C-4669), and reported
  locations are off by about one district (Weidmann 2015; C-4663).

### 10. When it is released

- First, alone: the store filter of point 2. It changes nothing a partner receives.
- crafdapi's main change is released when a delivery with place tables exists. Before that, every
  delivery would be an unfinished one.
- **[maintainer] Until then,** crafdapi keeps serving region and country recorded deaths added up
  by label, as release 0.13.0 does. With the corrected labels those sums are worse for some
  countries. The alternative is to withhold recorded deaths at those two levels until the tables
  arrive, which is a small change of its own. Nobody holds a key today. Proposed: keep, and decide
  again if a key is to be given out before the tables arrive.
- **[maintainer] The go-ahead for the release** is given with the measured difference between
  recorded deaths and forecast per country in hand (issue #453, question M3).
- The old numbers are not served beside the new ones for a time. They are known to be wrong and
  nobody reads them. The changelog says what changed.

### 11. What this does not decide

- Forecasts per region and country. They stay added up from cells (views-postprocessing issue 382
  investigates).
- Recorded history arriving as draws (the maintainer's plan). The place tables would then hold
  draws. ADR-046 says the history's summaries will be "computed by the same code from the history's
  draws"; for regions and countries that sentence will need another look then.
- One delivery described by a list of its files, as the forecast is. It is the better form for
  files that belong together: the shared stamp, the order of uploads and the unfinished delivery of
  point 3 exist only because there is no such list. It changes the contract kept in views-appwrite,
  so it is not taken now.

## Why this way

**Change it in small steps, behind tests that pin today's behaviour.** Before the function that
makes a level's recorded deaths is touched, tests record what it does now (Feathers 2004, ch. 13;
C-8602, C-8603). The new reader is new code beside the old (C-8614). The change of behaviour and
any change of structure are separate steps (Fowler 2018, ch. 2, "The Two Hats"; C-8821).

**Check the new against the old before switching.** The sums by label and the event counts are
compared on a real delivery, country by country, and every difference must be one that a border
explains (Fowler 2018, "Substitute Algorithm", C-8865; Newman 2021, parallel run, C-6662;
Kleppmann 2017, ch. 12, C-6981).

**A schema cannot see a change of meaning.** The columns keep their names and types while the
numbers under them change. Only tests on values catch that (Newman 2021, ch. 5; C-6671). An
upstream source can change what a field means without producing odd values (Breck et al. 2017;
C-10310). Hence the build facts, and checks 7 and 8.

**Check from end to end, and only what would hurt users** (Kleppmann 2017, ch. 12, C-6981; Beyer et
al. 2016, ch. 26, C-6955, C-6956).

**Adding up over areas depends on how the areas are drawn** (Gotway and Young 2002; C-4653,
C-4654). A PRIO-GRID cell belongs to one country by rule (Tollefsen et al. 2012; C-7462). That rule
is the cause.

### Where this departs from the literature

- **No parallel run in service.** Newman's parallel run serves the old and the new side by side.
  Here the comparison is made once, in tests, on a real delivery. crafdapi has no user today.
- **No period with both.** The usual way to change a published interface is to offer old and new
  together for a time (Newman 2021, ch. 5, C-6672; Nygard 2007, ch. 18, C-1111). See point 10.
- **The translation of upstream names is done upstream,** in views-postprocessing, not in an
  adapter of crafdapi's own (Freeman and Pryce 2010, ch. 8; C-6345, C-6346). It already translates
  the per-cell file; a second translation here would be a second place for the same decision.

### What the literature does not settle

- Whether to place events by their coordinates or by cell. The library holds nothing that compares
  the two.
- Domain-driven design. The library had no claims from Evans on 2026-12-15; they were asked for.
  "One name means one thing" is cited from Ousterhout instead.

All citations were read from the claims in the maintainer's library, not from the full texts.

## How this record was checked

Two independent reviewers, neither of which had seen the author's reasoning, checked this record
against the code on 2026-12-15.

**The first** found four serious faults in the first version:
1. leaving out places the forecast does not know breaks "regions add up to countries" (now a
   decision for the maintainer, with the consequence stated: point 7);
2. a table of zeros passed all six checks then proposed (checks 7 and 8 were added);
3. a state with the grid served and the other levels withheld does not fit the gate or ADR-048
   (point 3 was rewritten);
4. "the tables end at the last complete month" contradicted the per-cell file as delivered on
   1 December, whose newest month was an incomplete one (check 2 now compares the files with each
   other).

**The second** confirmed that fault 3 was gone, and found that the second version's rule, "the
newest per-cell file with the newest tables", failed in four sequences of events: the first
install; tables that arrive after their per-cell file; a history loaded again after the cache was
lost; and a history withdrawn by its id. The shared stamp of point 2 and the two rules for the
first install replace it. It also showed that check 8, as first written, would pass a table made
by the old method from slightly different labels, and that check 7 would misjudge months with few
deaths.

**Still not checked:**
- anything on the real tables, and so every limit of checks 7 and 8;
- the third version of point 3 (the stamp, the unfinished delivery, the first install). It has not
  been reviewed. The investigation's next independent review covers it (issue #457);
- whether views-postprocessing can give the three files one stamp. It has agreed to the months and
  the order of uploads in outline; the stamp was not yet asked when this was written.

## Consequences

**Good:**
- A country's recorded deaths are the deaths recorded in it, to the precision of the events.
- crafdapi owns less: the adding-up of recorded deaths goes from what is served.
- The gate learns to refuse a history whose files do not belong together.

**Costs and risks:**
- **Two repositories change:** views-postprocessing (deliver the tables) and crafdapi (read them).
  views-datafactory does not change: it publishes the tables already.
- **One action only the maintainer can take:** the host that runs the delivery needs
  views-datafactory's credential for its reference files.
- **A partner who adds up our grid file gets a different country total than our country file.**
- **Recorded deaths and forecast differ at some borders** (point 9).
- **crafdapi depends on the meaning of an upstream table.** In views-datafactory's contract 1.2.0
  the death columns of these tables changed from sums over cells to event counts, with a minor
  version step (read from its release notes). The build facts say which build; they do not say
  what the columns mean. Check 8 is the only guard, and it guards the size of the difference, not its meaning.
- **More can be missing.** Three files must arrive, not one. In a normal month a fault in one
  table removes the recorded deaths at every level, grid included (point 3).
- **A repair of a history is always a new delivery of all three files.** A table replaced under an
  old stamp is not looked at.
- **The first install needs its two rules** (point 3), or it serves the old numbers.

## How to know it is done

- Tests written first, each failing before the change: the reader; the nine gate checks, each
  shown to fail on a small broken table, among them a table of zeros, a table that is the cells
  added up by label, and one made that way from slightly different labels; the unfinished
  delivery; the first install onto a history loaded by the release before; region and country recorded deaths equal to the tables' rows, with expected
  values worked by hand and not computed by the code under test (Meszaros 2007; C-6211).
- The comparison of old and new on a real delivery, with every difference explained.
- The tests of today's behaviour are changed, not deleted:
  `tests/forecast/test_bulk_file.py` (acceptance 3 of ADR-046), `tests/forecast/test_outcome_table.py`,
  the golden file and `tests/forecast/test_served_output_golden.py`, `tests/test_api_endpoints.py`,
  `tests/test_smoke.py`, `tests/test_data_checks.py`, `tests/test_metadata_contract.py`,
  `tests/test_restart_after_refusal.py`, and the tests of the notebooks 04, 05 and 07.
- An independent audit plants errors in the new code and the tests catch them (Petrović and
  Ivanković 2018; C-6911).
- Every document that states the old promise is changed: `docs/api/README.md`,
  `docs/api/data_dictionary.md`, `docs/data_sources/recorded_deaths_ucdp.md`, the notebooks 01, 02,
  04, 05 and 07, `notebooks/README.md`, the runbook, and the notes in ADR-046 and ADR-047.
- After the install, on a delivery with tables: the smoke test passes with the split check, and a
  country's recorded deaths as served equal the delivered table's row for that country and month.

## References

- Beyer, B., Jones, C., Petoff, J., & Murphy, N. R. (eds.) (2016). *Site Reliability Engineering.*
  O'Reilly. Ch. 26. Library claims C-6955, C-6956.
- Breck, E., Cai, S., Nielsen, E., Salib, M., & Sculley, D. (2017). The ML test score. *IEEE Big
  Data.* Library claim C-10310.
- Croicu (2026). Geospatial precision in conflict data (filed in the library as
  `Croicu2026_GeospatialPrecisionConflictData`). Library claim C-4669.
- Feathers, M. (2004). *Working Effectively with Legacy Code.* Prentice Hall. Chs. 6 and 13. Library
  claims C-8602, C-8603, C-8614.
- Fowler, M. (2018). *Refactoring*, 2nd ed. Addison-Wesley. Chs. 2 and 7. Library claims C-8821,
  C-8865.
- Freeman, S., & Pryce, N. (2010). *Growing Object-Oriented Software, Guided by Tests.*
  Addison-Wesley. Ch. 8. Library claims C-6345, C-6346.
- Gotway, C. A., & Young, L. J. (2002). Combining incompatible spatial data. *Journal of the
  American Statistical Association*, 97. Library claims C-4653, C-4654.
- Kleppmann, M. (2017). *Designing Data-Intensive Applications.* O'Reilly. Ch. 12. Library claim
  C-6981.
- Leveson, N. (2011). *Engineering a Safer World.* MIT Press. Ch. 2. Library claims C-10006,
  C-10011.
- Meszaros, G. (2007). *xUnit Test Patterns.* Addison-Wesley. Ch. 27. Library claim C-6211.
- Newman, S. (2021). *Building Microservices*, 2nd ed. O'Reilly. Chs. 3 and 5. Library claims
  C-6662, C-6671, C-6672.
- Nygard, M. (2007). *Release It!* Pragmatic Bookshelf. Ch. 18. Library claim C-1111.
- Ousterhout, J. (2018). *A Philosophy of Software Design.* Yaknyam Press. Ch. 14. Library claim
  C-883.
- Petrović, G., & Ivanković, M. (2018). State of mutation testing at Google. *ICSE-SEIP.* Library
  claim C-6911.
- Tollefsen, A. F., Strand, H., & Buhaug, H. (2012). PRIO-GRID: a unified spatial data structure.
  *Journal of Peace Research*, 49. Library claim C-7462.
- Weidmann, N. B. (2015). On the accuracy of media-based conflict event data. *Journal of Conflict
  Resolution*, 59. Library claim C-4663.
