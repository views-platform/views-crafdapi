# ADR-050: A place is a set of shares of cells

**Status:** Proposed by a session on 2026-12-23, rewritten the same day after two independent reviews
against the code (see "How this record was checked"). **Not yet read by the maintainer.** Nothing
here is built. Five points are his to decide and are marked **[maintainer]**. One number is still
being measured: which kind of share best reproduces the recorded truth (issue #478). The design does
not depend on the answer; one input table does.
**Date:** 2026-12-23
**Deciders:** Simon (maintainer)
**Supersedes, if accepted:** ADR-049 (parked, unread): it covered recorded deaths only.
**Amends, if accepted:** ADR-046 (what a history file holds; acceptance point 3); ADR-047 (point 7,
"the country totals of recorded deaths equal the sum of their cells").
**Consulted:**
- the investigation of epic #475 and its report,
  `reports/architecture/2026-12-23_a_country_means_its_deaths.md`;
- views-faoapi's ADR-047, "One register of places" (its release 1.17.0), reviewed on 2026-12-23;
- views-datafactory's ADR-058 and its open question on serving each cell's area share per country.

---

## In short

Today twelve files in crafdapi each decide, in their own way, which country and region a grid cell
belongs to. This record replaces all of them with **one table**: for each grid cell, the share of
it that belongs to each region and country. A region's or country's forecast is the share-weighted
sum of its cells' draws, draw by draw. Today's behaviour is the case in which every share is 0 or 1,
so the change can be made in steps: first the code, with today's numbers unchanged; then the
recorded deaths, from the event counts; then the shares, which change the forecast's numbers.

## Words used here

| Word | Meaning |
|---|---|
| **Cell** | A PRIO-GRID cell, about 55 km across. The forecast exists only per cell: 1,024 draws per cell and month. |
| **Place** | A GAUL region (admin 1) or a GAUL country (admin 0), known by its GAUL code. |
| **Share** | The fraction of a cell that belongs to a place. A cell's shares at one level add up to one. |
| **Share table** | All shares: one row per (cell, region, country) the cell touches, with its share. |
| **Basis** | What a share measures: today **label** (the whole cell to the region and country of its labels); later **area** or **population**. |
| **Register** | The list of places: code, name, ISO3, a region's country, and its coverage. |
| **Coverage** | A place's shares summed over the forecast's cells: how many cells' worth of the forecast it holds. |
| **Event counts** | views-datafactory's tables of recorded deaths per region and country, each event counted where it happened. |

## Why this is needed

**What an analyst expects, and gets today** (the report, part 1):

| # | An analyst expects | Today |
|---|---|---|
| E1 | Every country and region is a row | 70 countries and 682 regions have none |
| E2 | A country's recorded deaths are UCDP's deaths in that country | Burundi, one-sided, 1994: 244 by label, 784 by events |
| E3 | A country's forecast covers the same territory as its recorded deaths | the same labels for both: the same territory, wrong for both |
| E4 | Regions add up to their country, countries to the world | only if the delivery's two labels nest, which nothing checks; 188 recorded deaths lie outside the cells |
| E5 | A country's chances come from the joint draws | **yes**: this holds and must keep holding |
| E6 | History and forecast list the same places and join on one key | yes, with a silent drop of unknown places |
| E7 | The country code joins to other data, oddities stated | seven placeholder ISO3 codes, unstated |
| E8 | Every limitation is written down, with its size | sizes missing |

**Why the code is part of the problem.** A cell's country and its region are read from two separate
labels (`forecast/geography/metadata_table.py`, `LEVELS`), and the decision "which cells make up
this place" is then made again in the slice route, the bulk files, the dataset class and its
reduction to levels, the gate's view of a delivery, the delivery record, the gate's checks and the
data checks. That is what Ousterhout calls information leakage: one decision reflected in many
modules (2018, ch. 5; library claim C-849). It is also the decision most likely to change, and
should be confined to a small amount of code (Parnas 1994; C-8930). A symptom: a region whose cells
name two countries today makes every admin-1 request fail at the moment it is asked
(`outcome_table.place_identity`), instead of being refused when the delivery arrives.

**Why views-faoapi's register is not enough.** views-faoapi made one register of places and serves
recorded deaths from the event counts everywhere. That fixes identity and history. Its forecast per
country stays cells added up by label (its ADR-047 §3), so at border countries history and forecast
now cover different territory. Measured on CRAF'd's run of 2026-12-01: Israel's forecast expects
5,716 deaths in its first year, built from cells that hold 35,002 recorded deaths by label over the
last three years; Israel's recorded deaths by events in those years are 151.

## The decision

### 1. One table says what each place is made of

The geography of a delivery is one table: cell, region, country, share.
- **A cell's shares add up to one**, at the region level and at the country level.
- **Regions nest in countries:** each region lies in exactly one country, so a country's share of a
  cell is the sum of its regions' shares. A table in which a region lies in two countries is refused.
- On the basis **label**, each cell has one row with share 1: the region and country of its labels.
  On the basis **area**, a border cell has a row for each region it touches.
- The table is a weight matrix, cells by places; turning cell values into place values is that matrix
  applied to them, the summing matrix of hierarchical forecasting generalised to fractions (Hyndman
  et al. 2011, C-2608; proportional allocation, Gotway and Young 2002, C-4676).
- **The grid level does not use it.** A cell's values are served per cell, as today. A grid row's
  region column names the region that holds the largest share of the cell, and its country column
  names that region's country, so the two never contradict each other. On the basis label this is
  the label, as today.

### 2. The forecast for a place is one weighted sum inside each draw

For each month and type of violence, a place's draws are the share-weighted sum of its cells' draws,
draw by draw; every summary is read from those draws, as today. Applying a linear map to each draw
gives a draw of the mapped distribution (Panagiotelis et al. 2023, C-1546), so the chances stay right
(E5).

- **On the basis label** the weights are 0 and 1, and the result is today's: the same cells summed in
  the same order, in the same 32-bit floating point as today.
- **The draws are already fractions today.** On the served run of 2026-12-01, 31 million of 597
  million sampled draws are fractions (checked on 2026-12-23; issue #485), because the run is
  reconciled, meaning its cells were scaled. So today's 32-bit sums are not exact, and a 64-bit sum would
  change the last digits. Moving to 64-bit sums is therefore not part of the structural step; it is
  its own step, with the change measured and dated.
- **What "at least one death" means is not decided here.** Fractional draws already make every
  served cell's chance of any deaths positive (issue #485). That is a fault of today's summaries,
  for every level, the grid included, and it is decided in issue #485. Shares make more fractions,
  so the effect at places is measured in issue #479; this record follows whatever rule #485 sets.

### 3. Recorded deaths per place are served as counted

Recorded deaths per region and country are views-datafactory's event counts, value for value, as
views-faoapi serves them since its release 1.16.0. The grid level stays the per-cell file.

So recorded deaths and the forecast are made in two ways: one from events, one from cells. On the
basis label they cover different territory at borders; on a better basis they come closer. How close
is the measurement of issue #478, and the analyst is told it per country (point 7).

**Between step 3 and step 4 this is the design rejected under "Two other designs considered":**
recorded deaths from events beside a forecast on labels, as in views-faoapi today. At Israel, for
example, the forecast's cells hold 35,002 recorded deaths by label over three years, and the event
counts hold 151. How long that lasts depends on reconciliation (section 6). Meanwhile the only
remedy is to tell the analyst the gap, per country.

### 4. The register of places

One register per delivery, keyed by the GAUL code. Its rules follow views-faoapi's ADR-047; its code
is crafdapi's own (views-faoapi's is written on pandas, which crafdapi does not take into new code):
- **the places:** every place the share table or the event counts name, with its name and ISO3 from
  views-datafactory's list of places, whether or not it has coverage (E1). Today three regions the
  cells carry are missing from that list: Viet Nam's 3232, 3262 and 3265 (checked on 2026-12-23,
  list of build v1.24.1). Until the list carries them, the register records them as problems and the
  gate refuses every delivery, so step 3 waits for views-datafactory to add them;
- **coverage** as defined above: 0 means no forecast is made there; 0.5 means half a cell's worth;
- **ISO3** served for one country at most: AUS for Australia, PYF for French Polynesia, the shared
  placeholders xFR and xUK for none;
- **it records, it does not decide:** a code with two names, a region in two countries, a place the
  share table or the event counts name that the list lacks, a forecast cell missing from the share
  table: each is recorded as a problem, and the gate refuses the delivery (section "The gate");
- built once per delivery, never changed afterwards, and kept with the delivery it belongs to.

### 5. What the delivery carries, and who owns what

| Owner | Publishes |
|---|---|
| views-datafactory, the custodian of geography | the share table, on a named basis; the list of places with names and ISO3; the event counts; all three stating the build they come from |
| views-postprocessing | delivers them unchanged beside the forecast and the per-cell recorded deaths |
| crafdapi | reads them through one adapter, records what does not fit, and serves what passes the gate |

- One custodian owns the authoritative copy and publishes versions (Helland 2005; C-6474). The files
  are the canonical data model between the three repositories, modelling only what crosses between
  them (Hohpe and Woolf 2003; C-6579). views-faoapi can read the same files.
- The share table says its basis, so a receiver can tell a label table from an area table (a format
  indicator; Hohpe and Woolf, C-6631).
- crafdapi reads the new files through the same store reader as the forecast and the history, as
  files the delivery declares. There is no second path to storage.
- **[maintainer]** views-datafactory publishing the share table and the list of places widens its
  interface by two tables. Its ADR-058 names the share table as the way to split border cells.

### 6. Reconciliation

The served CRAF'd run is reconciled: its cells are scaled so that each country's labelled cells add
up to the country models' total (the report, part 1.3, checked on the run's files). On the basis
label crafdapi's country forecast is therefore the country models' total. **On any other basis it is
not:** splitting border cells moves part of a country's reconciled forecast to its neighbour.

- crafdapi serves, as a country's forecast, the share-weighted sum of its cells, always. One number,
  computed one way, consistent with its regions and its cells.
- Reconciliation and crafdapi's shares then disagree unless the reconciliation upstream uses the same
  share table. That belongs to views-models (its issue 814, which already found that reconciling to
  country totals counted from events harms border cells).
- **[maintainer]** Whether the CRAF'd ensemble keeps reconciling, and if so on which geography. Until
  that is decided, crafdapi does not move beyond the basis label for CRAF'd's forecast.

### 7. What the analyst is told

The data dictionary and the partner guide state, with numbers from the report:
- every place is a row; a place with coverage 0 has recorded deaths and no forecast; coverage is the
  last column of the region and country files, so every existing column keeps its position;
- recorded deaths are counted where each event happened; forecasts are cells split by shares on the
  named basis; the basis and the build are named in each file's response headers;
- per country, how far apart the forecast's territory and the recorded deaths' territory are: the
  share of the country's recorded deaths, 2016 to 2025, that its cells on the same shares give
  (issue #478);
- what a grid row's region and country columns mean: the place holding most of the cell, so summing
  grid rows by them does not give a region's or country's figure;
- what "at least one death" means, as issue #485 decides it;
- whether the forecast is reconciled, and to what;
- the 380 recorded deaths that lie in no country, and the deaths outside the forecast's cells;
- join on the GAUL code; the ISO3 codes served, and the placeholders;
- a dated changelog entry at each step that changes a number.

Datasheets for datasets ask for this statement of composition and limits (Gebru et al. 2021; C-5554).

## How the code looks

The architecture should say what the service does (Martin 2017, ch. 21: an architecture should
"scream its use cases"; C-1125). One new package, `places`:

| Part | What it is | Depends on |
|---|---|---|
| `places/geography.py` | `Geography`: an immutable value holding the register and the share table as arrays, with the list of problems found; `read_geography(...)` builds it from a delivery | numpy, pyarrow |
| `places/by_place.py` | pure functions: `draws_by_place(cell_draws, geography, level)`, and the same for one value per cell | numpy |
| `places/register.py` | the register's rules: names, served ISO3, coverage, problems | numpy |

- **The core knows nothing of files, the store or HTTP** (the dependency rule; Martin 2017, ch. 22;
  C-1135): `by_place.py` takes arrays and returns arrays.
- **One adapter translates the upstream files into these terms** (Freeman and Pryce 2010, ch. 8;
  C-6346), the only code that reads upstream column names. A partial boundary, a function and a
  value, not a set of interfaces and classes (Martin 2017, ch. 24: full boundaries are expensive;
  C-1165).
- **Problems are recorded, the gate decides** (views-faoapi's model): `read_geography` never raises on
  inconsistent data; the routes serve only a `Geography` from a delivery the gate has passed.
- **No pandas; no new dependency.** The weighted sum is written with numpy: group the share table's
  rows by place, gather and weight the cells' draws, and add them up, a block of places at a time to
  bound memory (about thirty lines, estimated). scipy is not a dependency and is not added.
- **No weighting strategies.** The basis is a property of the table, not of the code (Gamma et al.
  1994 describe Strategy, C-10289; a table makes it unnecessary).
- views-frames' grouping takes one place per cell and no weights. If views-faoapi takes this design,
  the weighted sum can move to views-frames then, not before.

**Memory, estimated for one month and type at 1,024 draws:** the cells' draws in 32-bit, 265 MB, as
today; converted to 64-bit, 530 MB; the weighted gather, done in blocks, bounded by the block size.
Today's grid summaries already hold about 1.6 GB of 64-bit arrays per month (`summarize_draws`,
scaled from its 128-draw figure). Measured in issue #479 before anything is built.

**What it replaces** (over steps 2 to 4): `outcome_table.place_identity` and its ISO3 rule; the place parts of
`schema.IDENTITY_SOURCE`; `geography/metadata_table.py` (`LEVELS`, `resolve_level_cells`);
`reduction.encode_level_codes` and the level grouping in `joint_sum_to_level`; the level aggregation
of `ForecastDataset` (`_get_pg_cells`, `_aggregate_distributions`, `_frame_native_joint_sum`);
`outcome_table.cells_read` (the slice budget then counts the distinct cells with a share in the places
asked for); the place check of the slice route; the level branch of `_recorded_rows` (replaced by the
event counts in step 3); the country totals of `gate/delivery.py`; `data_checks.check_levels_add_up`
and the smoke test's coverage check (rewritten for shares and event counts in step 3).

## The gate

New checks, each with the step that adds it and the part of the delivery it refuses. A refused part
keeps the delivery already served in its place (after a restart, the copy kept under ADR-048).

| Check | Added in | Refuses |
|---|---|---|
| `geography_agrees`: the register records no problem (a region in two countries, a code with two names, a forecast cell without a share, shares that do not add up to one) | step 2 | the forecast |
| the event counts: every place is in the register of the forecast they are served with; regions add up to countries; the per-cell file's months; world totals within 1% of the cells' over the whole record (views-faoapi's checks) | step 3 | the history |

- **Step 2 adds `geography_agrees` without changing what is served:** on the current delivery no
  region's cells name two countries (checked on 2026-12-23, 2,432 regions). Today such a delivery
  would fail only admin-1 requests, at the moment they are asked; from step 2 it is refused when it
  arrives.
- **The event counts are checked against the register they are served with,** not against a build
  number. So when a new forecast is served beside a kept history, the history check runs again on
  the new register, and refuses if a place no longer fits.
- Refusing the history also withholds the per-cell recorded deaths, although the grid does not use
  the event counts. One part per set of files keeps the gate as it is.
- The checks that read cell labels (`every_cell_has_a_place`, `places_are_the_same_every_month`,
  `same_cells_in_both`) stay while the basis is label and are removed in step 4, when the share table
  comes from views-datafactory.
- **Not adopted:** a check that the event counts are not secretly cells added up by label. Per
  country it would refuse every country whose deaths legitimately match, such as islands; and on an
  area basis no measurement shows it can tell the two apart. Where the event counts come from is
  views-datafactory's to guarantee, and views-faoapi's checks above cover the rest.

## Two other designs considered

- **views-faoapi's register, with the forecast left on labels.** Fixes identity and history; leaves
  E3 broken where it matters most, at the borders with the most deaths.
- **A list of exception cells** (the four chosen for FAO on 2026-12-16). On recorded deaths, 2016 to
  2025, the misplaced share falls from 5.05% to 1.83%, but 27 of 73 countries with 100 or more deaths
  stay off by more than a tenth (issue #478). On this design it is a share table with four rows
  changed.

## How it is built, in steps

Each step is one kind of change (Fowler 2018, "two hats"; C-8821).

1. **Characterisation:** tests that pin today's served numbers on real deliveries, computed with
   today's 32-bit arithmetic (Feathers 2004, ch. 13; C-8602).
2. **The code, numbers unchanged.** `places` built; the share table on the basis label made from the
   cells' own labels; the register built from the cells' labels with today's ISO3 rule (the one most
   of a country's cells carry); every forecast route and file switched to it, summing in 32-bit in
   the same order as today; `geography_agrees` added. Recorded deaths, columns and headers are not
   touched. The pinned numbers must not change by one digit.
3. **Recorded deaths from the event counts.** The register from views-datafactory's list of places:
   every place becomes a row (E1); names and ISO3 follow the list; the coverage column and the
   response headers naming the basis and the build are added; the event-count checks of the gate;
   the data checks and the smoke test change with it. Needs: views-datafactory's list carrying
   Viet Nam's three regions; views-postprocessing delivering the list and the event counts;
   decision 2.
4. **The share table on the measured basis,** once views-datafactory publishes it and the maintainer
   has decided the basis (decision 3) and reconciliation (decision 4). Sums in 64-bit. The forecast's
   numbers change; the label checks of the gate are removed.
5. **The documents and the partner guide,** with each step's changelog entry.

## Decisions for the maintainer

1. **[maintainer]** The contract: a place's number means the deaths in that place's territory, for
   recorded deaths and forecast alike.
2. **[maintainer]** Whether views-datafactory publishes the share table and the list of places.
3. **[maintainer]** The basis: label, area, population or past events, from issue #478.
4. **[maintainer]** Reconciliation for CRAF'd: keep it, and on which geography (section 6).
5. **[maintainer]** Whether views-faoapi takes the same design.

## Where this departs from the literature

- Splitting a total by fixed proportions is biased even when the total is not (Hyndman et al. 2011;
  C-2609). Here the forecast is made per cell and only split; the bias lies in where within a cell
  the deaths fall, and issue #478 measures it on recorded deaths.
- No source in the library compares area and population shares for conflict deaths; the backtest is
  this record's own evidence.
- Domain-driven design's anticorruption layer is cited second-hand, through Freeman and Pryce; the
  library holds no claims from Evans.

All citations were read from the claims in the maintainer's library, not from the full texts.

## How this record was checked

An independent reviewer read the first version against the code on 2026-12-23. It found two
blockers, both corrected above: step 2 would have changed the served places (now the register comes
from the cells' labels in step 2 and from views-datafactory's list in step 3); and the record said
nothing of reconciliation (now section 6). It also found: 32-bit against 64-bit sums (settled by
the second review, below); recorded deaths changed in step 2 (now left to step 3); a cell's country and region read
from two separate labels, which the investigation's report had wrongly called "by construction" (now
point 1 refuses a region in two countries, and the report is corrected); the error model (now
"record, the gate decides"); the gate's parts, the kept copy and the old label checks (now the table
in "The gate"); scipy absent (now numpy only); the memory estimate (now the working arrays); what
fractional draws do to `mean_if_any` and `median_if_any` (now "at least one death" means a draw of 1
or more); the grid rows' place columns (now the place holding most of the cell); a "same build"
check that needed data no forecast file carries (now between views-datafactory's own files).

A second independent review read the rewrite on 2026-12-23. It found no fault in step 2's numbers,
on the condition that the draws are whole. Checked on data, they are not (issue #485). Step 2 now
keeps today's 32-bit sums, and 64-bit sums move to step 4. It also found:
- no step in which the register's problems start refusing deliveries (now `geography_agrees` arrives in step 2, and
  on the current delivery it refuses nothing, checked);
- step 3's dependencies unstated (now listed, including Viet Nam's three regions missing from the
  list, checked);
- "at least one death" decided before it was measured, and silent on the grid (now left to issue
  #485, for every level);
- a gate check that could not be built (now dropped, with the reason);
- a same-build check that the loader's separate parts would break (now the event counts are checked
  against the register they are served with);
- the column and headers in no step (now step 3);
- grid rows naming a region outside their country (now the largest region and its country);
- the interim state between steps 3 and 4 unstated (now said under section 3);
- the reading of the new files unspecified (now the same store reader, no second path).

**Not yet checked:** the record after the second review has not been reviewed a third time; the
memory figures and the effect of shares on the summaries are estimates until issue #479 measures
them.

## Consequences

**Good:**
- One decision, one place. A new basis is a new file.
- On an area basis The Gambia, Luxembourg and Singapore get a forecast; a place with coverage 0 is a
  row that says so.
- History and forecast describe the same places, and the analyst is told how far apart their
  territories are.

**Costs and risks:**
- Two more tables in the delivery, owned upstream.
- A forecast on shares no longer equals a reconciled country total (section 6).
- Shares make more fractional draws, which the rule of issue #485 must handle at places too.
- Until views-datafactory publishes the tables, only the code improves (step 2) and the recorded
  deaths (step 3), not the forecast's territory.

## How to know it is done

- The pinned numbers of step 1 are unchanged after step 2.
- Invariants tested on random share tables: a cell's shares add up to one; regions add up to their
  country; the forecast summed over all places equals the sum of its cells; on the label basis every
  result equals today's.
- After step 4, E1 to E8 measured again, each with its number.
- An independent review of this record against the code, before step 1.
