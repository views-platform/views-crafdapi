# ADR-049: Recorded deaths per region and country come from event counts, not from adding up cells

**Status:** Proposed by a session on 2026-12-15. **Not yet read by the maintainer.** The decision it
rests on is his (see "The decision"); the design below is a proposal. Five points in it are his to
decide and are marked **[maintainer]**. Nothing here is built.
**Date:** 2026-12-15
**Deciders:** Simon (maintainer)
**Consulted:**
- issue #433 and the investigation in epic #451 (issues #452 to #458);
- views-datafactory: its ADR-058, its release 1.24.0, and its session's answers of 2026-12-15;
- views-postprocessing: its session's review, and its issue 384;
- ADR-046 (one bulk file per level and target), ADR-047 (the input gate), ADR-048 (the served
  delivery is kept apart).

**Amends, if accepted:**
- ADR-046, "What a history file holds" and acceptance point 3: region and country history are no
  longer the grid's recorded deaths added up;
- ADR-047, point 7: "the country totals of recorded deaths equal the sum of their cells" is no
  longer an example of levels adding up.

---

## In short

crafdapi serves recorded deaths at three levels: grid cell, region and country. Today it makes the
region and country numbers itself, by adding up grid cells by their label. That puts deaths in the
wrong country at borders. From now on crafdapi adds up nothing for recorded deaths. It serves the
region and country numbers that views-datafactory counts from the events themselves. They arrive as
two more files in each delivery. Forecasts are still added up from cells.

One promise to partners goes: **recorded deaths in grid cells no longer add up to regions and
countries.** One stays: **recorded deaths in regions add up to countries.**

## Words used here

| Word | Meaning |
|---|---|
| **Recorded deaths** | Deaths in organised violence as UCDP has recorded them, per month. crafdapi also calls this the history. |
| **Label** | The one region and the one country a grid cell is given: the one that covers most of it. |
| **Added up by label** | A country's number made by adding up the cells that carry its label. What crafdapi does today. |
| **Event count** | A country's number made by placing each recorded event by its own coordinates. What views-datafactory's tables hold since its release 1.24.0. |
| **Per-cell file** | The recorded-deaths file crafdapi receives today: one row per grid cell and month. |
| **Place tables** | The two new files: recorded deaths per country and month, and per region and month. |
| **The cut** | The last month for which the recorded deaths are complete. Later months are not delivered. |
| **Build facts** | Four values that say which views-datafactory build a file was made from: `contract_version`, `build_commit`, `source_digest`, and the cut month. |

## Why this is needed

A grid cell has one country. Fighting concentrates in border towns. So a cell on a border holds
deaths from two countries and gives them all to one.

views-datafactory measured it on UCDP's data for 1989 to 2024 (its ADR-058; read, not measured
here): 5.4% of all recorded deaths, 212,086, sit under a different country by label than by the
event's own coordinates. The United States gets 24,861 by label and 3,016 by events; the rest are
deaths on the Mexican side of the border. One cell on the border of Rwanda and Burundi holds
192,690 deaths.

Checked here on 2026-12-15, on the per-cell file delivered on 1 December: added up by label for
1990 to 2024, Burundi gets 29,719 (views-datafactory's own figure for the same method), against
50,934 by events.

Correcting the labels does not help. With the corrected labels of views-datafactory 1.24.0 the sum
by label for Burundi becomes 289,176 (read from views-datafactory). The method is the fault, not
the labels.

The tests could not see it. crafdapi's promise was "the levels add up", the code kept it, and about
1,800 tests confirmed the arithmetic. The requirement was wrong, not the code (Leveson 2011, ch. 2;
library claims C-10006, C-10011).

## The decision

**The maintainer, 2026-12-15 (recorded on issue #433):** crafdapi's recorded deaths per region and
per country come from views-datafactory's event counts. Forecasts stay added up from cells. The
per-cell recorded deaths do not change.

Everything below is the proposed way to do that.

## The design

### 1. crafdapi adds up nothing for recorded deaths

- Grid level: the per-cell file, as today.
- Region and country level: the place tables, served as delivered. No sum, no join of values, no
  correction is made in crafdapi.
- The place tables are never rebuilt from the cells, and the cells are never checked against them
  as if they had to match. By design they differ at borders.

### 2. The place tables arrive in the delivery, from views-postprocessing

Agreed with the views-postprocessing and views-datafactory sessions on 2026-12-15, and filed as
views-postprocessing issue 384. crafdapi reads no other source: one store, one interface.

| | Country table | Region table |
|---|---|---|
| Store category | `historical_country` | `historical_admin1` |
| Keys | `month_id`, `admin1_gaul0_code` | `month_id`, `admin1_gaul1_code`, `admin1_gaul0_code` |
| Recorded deaths | `lr_ged_sb`, `lr_ged_ns`, `lr_ged_os` | the same |
| Rows | every country, every month up to the cut | every region, every month up to the cut |

- The names are those of the per-cell file, so one name means one thing across a delivery.
- The category is never `historical`. crafdapi takes the newest document of that category as the
  per-cell file (`managers/prediction/manager.py`, `get_latest_file_id`).
- Each of the three files carries the build facts in its own file metadata.
- No month after the cut is delivered. In views-datafactory's own tables those months hold zeros,
  and nothing in the files names the cut (checked on its rehearsal tables: nine months of exact
  zeros). A reader that did not cut would serve months of peace.

### 3. The three files are one history, and are served whole or not at all above the grid

- crafdapi treats the per-cell file and the two place tables as **one history**: one download, one
  place in the disk cache, one identity (made from the three files' ids). The loader, the disk
  cache's two slots (ADR-048) and the bulk files' names keep their shape.
- Region and country recorded deaths are served only when both place tables are there and carry
  the same build facts as the per-cell file.
- When the place tables are missing, or their build facts differ, or a gate check on them fails:
  the per-cell history is judged alone, as today, and served at grid level. **Region and country
  recorded deaths are then not served. crafdapi never falls back to adding up cells.** A number
  that silently changes its meaning with what happened to arrive is worse than no number
  (Ousterhout 2018, ch. 14; C-883).
- **[maintainer] Until views-postprocessing delivers the place tables,** this means crafdapi serves
  no recorded deaths per region or country. The alternative is to keep the sums by label until the
  first delivery with tables. Proposed: serve none. Nobody uses the service yet, and with the
  corrected labels the sums get worse.

*The other design considered:* three separate kinds of history, each with its own slots, identity
and place in the loader. Rejected: it changes all thirteen places in crafdapi that assume one
history file, where this design changes about five (the store listing, the download, the reader,
the gate's view, and the function that makes a level's recorded deaths).

### 4. One small reader, separately tested

- A new, small piece reads a place table into plain arrays: months, place codes, one array per type
  of violence, and the build facts. No pandas.
- It is written and tested by itself, and then used by the one function that makes a level's
  recorded deaths (Feathers 2004, ch. 6, "Sprout Class"; C-8614).
- views-postprocessing has already turned views-datafactory's names into the delivery's names. So
  this reader translates nothing; it refuses a table whose columns are not the agreed ones.

### 5. What the gate checks on the place tables

New checks, each an error on the place tables alone (so a failure withholds region and country
recorded deaths, and nothing else):

| Check | What it catches |
|---|---|
| The three files carry the same build facts | tables and cells from different builds; a delivery that failed partway |
| The tables end at the cut, and at the per-cell file's last month | zeros served as peace; a stray month |
| Every place has a row in every month | a table that lists only places with events |
| Values are whole, not negative, not missing | a broken export |
| Every place the forecast knows is in the tables | forecast and tables made with different labels |
| Each country's deaths equal the sum of its regions' | the one promise that stays (see point 6) |

The world totals of the tables and of the cells are **not** compared as an error. They differ by
design: the tables also count events outside the delivered cells. Whether a loose warning is worth
having is settled from the production numbers (story #453, question M4). Too strict a check is
abandoned; too loose a one catches nothing (Beyer et al. 2016, ch. 26; C-6956).

Existing checks:
- `same_cells_in_both` stays as it is. It compares the forecast with the per-cell file.
- `quiet_places_stayed_quiet` keeps comparing like with like: the forecast added up by label
  against the per-cell file added up by label. It judges the models, not the labels. So the gate
  still adds up cells **inside itself**; that sum is never served.
- `revisions_are_listed` compares what is served with what was served before. The record of each
  delivery says how its recorded deaths were counted, and the check compares only like with like.
  Otherwise the first delivery after the change would list a revision in every country.

### 6. What crafdapi promises instead of "the levels add up"

| | Forecast | Recorded deaths |
|---|---|---|
| Grid cells add up to regions | yes, as before | **no** |
| Regions add up to countries | yes, as before | **yes** |

- "Regions add up to countries" holds for recorded deaths because views-datafactory gives each
  event its region and its country from one lookup, and refuses to publish its tables otherwise
  (read from its session, 2026-12-15). Checked here on its rehearsal tables: exact for all 29,376
  country-months, for each type of violence.
- The check that runs after every install (`data_checks.check_levels_add_up`, from the smoke test)
  is split in the same way.
- The partner guide says why the cells do not add up, with one example.

### 7. Places

- A place the forecast knows is always in the tables when both are made with the same labels (a
  unit has rows when it has a cell or an event). Point 5 checks it.
- **[maintainer] A place with recorded deaths and no forecast.** The tables hold places that have
  no grid cell of their own: 70 more countries and 535 more regions on the rehearsal tables (2018
  to 2026), among them, over the full period, The Gambia. Today crafdapi leaves such a place out
  and says nothing. Two ways:
  - *Leave them out, and say so:* the gate counts the deaths left out and the partner guide states
    the number. Costs nothing upstream. The country files then add up to less than the world.
  - *Serve them:* they get rows in the recorded-deaths files and none in the forecast files. This
    needs the places' names delivered too, since crafdapi takes names from the forecast today.

  Proposed: leave them out and say so, until the production numbers show how many deaths that is
  (story #453, question M2).
- **[maintainer] Events that fall in no country** (46 events and 353 deaths on UCDP GED 25.1, read
  from views-datafactory) are in no row. Proposed: left out, and stated in the partner guide.

### 8. Months

- views-datafactory's tables start in January 1989; the per-cell file starts in January 1990
  (checked on the file delivered on 1 December). Proposed: crafdapi serves the months all three
  files have. One first month for all recorded deaths.

### 9. What partners must be told

- **[maintainer] History and forecast are counted differently at region and country level.** A
  country's recorded deaths are placed by the events' coordinates. Its forecast is its cells added
  up. Where a border town lies in a cell labelled with the neighbour, the two will not meet. The
  size, country by country, is measured on the production tables (story #453, question M3).
- **[maintainer] Today's borders are used for every year.** An event of 2005 in today's South Sudan
  counts for South Sudan. The tables follow GAUL 2024; they do not follow UCDP's own country field,
  and the two disagree for 2.86% of events (read from views-datafactory).
- The event count is better than the sum by label. It is not exact. In UCDP's event data 31.1% of the
  events have a location that is only an administrative centre (Croicu 2026; C-4669), and reported locations are off by about one district (Weidmann 2015; C-4663).

### 10. What this does not decide

- Forecasts per region and country. They stay added up from cells (views-postprocessing issue 382
  investigates).
- Recorded history arriving as draws (the maintainer's plan). The place tables would then hold
  draws; "one history, three files" stays.
- One delivery described by a list of its files, as the forecast is. It is the better form for a
  set of files that belong together. It would change the contract kept in views-appwrite, so it is
  not taken now.

## Why this way

**Change it in small steps, behind tests that pin today's behaviour.** Before the function that
makes a level's recorded deaths is touched, tests record what it does now (Feathers 2004, ch. 13;
C-8602, C-8603). The new reader is new code beside the old (C-8614). The change of behaviour and
any change of structure are separate steps (Fowler 2018, ch. 2, "The Two Hats"; C-8821).

**Check the new against the old before switching.** The sums by label and the event counts are
compared on a real delivery, country by country, and every difference must be one that the border
effect explains (Fowler 2018, "Substitute Algorithm", C-8865; Newman 2021, parallel run, C-6662;
Kleppmann 2017, ch. 12, C-6981).

**A schema cannot see a change of meaning.** The columns keep their names and types while the
numbers under them change. Only tests on values catch that (Newman 2021, ch. 5; C-6671). An
upstream source can change what a field means without producing odd values (Breck et al. 2017;
C-10310). Hence the build facts, and a check that refuses a mixed set.

**Check from end to end, and only what would hurt users.** (Kleppmann 2017, ch. 12, C-6981; Beyer
et al. 2016, ch. 26, C-6955, C-6956.)

**Adding up over areas depends on how the areas are drawn.** (Gotway and Young 2002; C-4653,
C-4654.) A PRIO-GRID cell belongs to one country by rule (Tollefsen et al. 2012; C-7462). That rule
is the cause.

### Where this departs from the literature

- **No parallel run in service.** Newman's parallel run serves the old and the new side by side.
  Here the comparison is made once, in tests, on a real delivery. crafdapi serves nothing today and
  has no user, so there is no service to compare in.
- **No period with both.** The usual way to change a published interface is to offer old and new
  together for a time (Newman 2021, ch. 5, C-6672; Nygard 2007, ch. 18, C-1111). Here the old
  numbers are known to be wrong and nobody reads them; they are replaced in one release, with an
  entry in the changelog.
- **The translation of upstream names is done upstream**, in views-postprocessing, not in an
  adapter of crafdapi's own (Freeman and Pryce 2010, ch. 8; C-6345, C-6346). It already translates
  the per-cell file; a second translation here would be a second place for the same decision.

### What the literature does not settle

- Whether to place events by their coordinates or by cell. The library holds nothing that compares
  the two.
- Domain-driven design. The library has no claims from Evans; they were asked for on 2026-12-15.
  "One name means one thing" is cited here from Ousterhout instead.

All citations were read from the claims in the maintainer's library, not from the full texts.

## Consequences

**Good:**
- A country's recorded deaths are the deaths recorded in it, to the precision of the events.
- crafdapi owns less: the adding-up of recorded deaths goes, with its edge cases.
- The gate learns to refuse a history whose files do not belong together.

**Costs and risks:**
- **Three repositories change:** views-postprocessing (deliver the tables), crafdapi (read them),
  and the host that runs the delivery needs views-datafactory's reference credential, which is the
  maintainer's to provide.
- **A partner who adds up our grid file gets a different country total than our country file.** The
  guide must say so before the first key is given out.
- **History and forecast meet badly at some borders** (point 9).
- **crafdapi depends on the meaning of an upstream table.** views-datafactory changed the meaning
  of existing columns in a minor version once (1.2.0). The build facts say which build; they do not
  say what the columns mean.
- **More that can be missing.** Three files must arrive, not one.

## How to know it is done

- Tests written first, each failing before the change: the reader; the six gate checks, each shown
  to fail on a small broken table; region and country recorded deaths equal to the tables' rows,
  with expected values worked by hand and not computed by the code under test (Meszaros 2007;
  C-6211).
- The comparison of old and new on a real delivery, with every difference explained.
- The tests that state the old promise are changed, not deleted: `tests/forecast/test_bulk_file.py`
  (acceptance 3 of ADR-046), the golden file, `tests/test_smoke.py`, `tests/test_data_checks.py`.
- An independent audit plants errors in the new code and the tests catch them (Petrović and
  Ivanković 2018; C-6911).
- Every document that states the old promise is changed: `docs/api/README.md`,
  `docs/api/data_dictionary.md`, `docs/data_sources/recorded_deaths_ucdp.md`, the notebooks 01, 04
  and 05, `notebooks/README.md`, and the notes in ADR-046 and ADR-047.
- After the install: the smoke test passes with the split check; a country file's rows equal the
  delivered table's.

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
- Leveson, N. (2011). *Engineering a Safer World.* MIT Press. Ch. 2. Library claims C-10006, C-10011.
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
