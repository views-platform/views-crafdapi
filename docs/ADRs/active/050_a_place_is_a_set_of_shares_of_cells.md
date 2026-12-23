# ADR-050: A place is a set of shares of cells

**Status:** Proposed by a session on 2026-12-23. **Not yet read by the maintainer.** Nothing here is
built. Four points are his to decide and are marked **[maintainer]**. One number is still being
measured: which kind of share best reproduces the recorded truth (issue #478). The design does not
depend on the answer; one input table does.
**Date:** 2026-12-23
**Deciders:** Simon (maintainer)
**Supersedes, if accepted:** ADR-049 (parked, unread): it covered recorded deaths only.
**Amends, if accepted:** ADR-046 (what a history file holds; acceptance point 3), ADR-047 (point 7:
"the country totals of recorded deaths equal the sum of their cells").
**Consulted:**
- the investigation of epic #475: its report `reports/architecture/2026-12-23_a_country_means_its_deaths.md`;
- views-faoapi's ADR-047, "One register of places" (its release 1.17.0, 2026-12-23), reviewed on
  2026-12-23;
- views-datafactory's ADR-058 (events belong to the country of their coordinates) and its open
  question on serving each cell's area share per country.

---

## In short

Today twelve files in crafdapi each decide, in their own way, which country and region a grid cell
belongs to. This record replaces all of them with **one table**: for each grid cell, the share of
it that belongs to each region. A region's forecast is the share-weighted sum of its cells' draws,
draw by draw; a country is the sum of its regions. Today's behaviour is the special case where
every share is 0 or 1, so the change is made in two steps: first the code, with today's numbers
unchanged; then the table, which changes the numbers.

Recorded deaths per region and country are not computed at all: they are served as views-datafactory
counts them, from the events.

## Words used here

| Word | Meaning |
|---|---|
| **Cell** | A PRIO-GRID cell, about 55 km across. The forecast exists only per cell: 1,024 draws per cell and month. |
| **Place** | A GAUL region (admin 1) or a GAUL country (admin 0), known by its GAUL code. |
| **Share** | The fraction of a cell that belongs to a region. A cell's shares add up to one. |
| **Share table** | The table of all shares: one row per (cell, region) the cell touches. |
| **Basis** | What a share measures: today **label** (the whole cell to the one region that covers most of it); later **area** or **population**. |
| **Register** | The list of places: code, name, ISO3, parent country, and how much of the forecast's cells each holds. |
| **Event counts** | views-datafactory's tables of recorded deaths per region and country, each event counted where it happened. |

## Why this is needed

**What an analyst expects, and gets today** (measured in the report, part 1):

| # | An analyst expects | Today |
|---|---|---|
| E1 | Every country and region is a row | 70 countries and 682 regions have none |
| E2 | A country's recorded deaths are UCDP's deaths in that country | Burundi, one-sided, 1994: 244 by label, 784 by events |
| E3 | A country's forecast covers the same territory as its recorded deaths | the same labels for both: the same territory, wrong for both |
| E4 | Regions add up to their country, countries to the world | inside crafdapi yes; 188 recorded deaths lie outside the cells |
| E5 | A country's chances come from the joint draws | **yes**: this holds and must keep holding |
| E6 | History and forecast list the same places and join on one key | yes, with a silent drop of unknown places |
| E7 | The country code joins to other data, oddities stated | seven placeholder ISO3 codes, unstated |
| E8 | Every limitation is written down, with its size | sizes missing |

**Why the code is the problem as well as the numbers.** The decision "which cells make up this place"
is made in the slice route, the bulk files, the gate's view of a delivery, the delivery record, two
gate checks, the dataset class, the reduction to levels, the data checks and the notebooks' helpers.
That is the design fault Ousterhout calls information leakage: one decision reflected in many
modules (2018, ch. 5; library claim C-849). It is also the decision most likely to change, and it
should be confined to a small amount of code (Parnas 1994; C-8930).

**Why views-faoapi's register is not enough.** views-faoapi made one register of places, keyed by
the GAUL code, and serves recorded deaths from the event counts everywhere. That fixes identity and
history. Its forecast per country stays cells added up by label (its ADR-047 §3), so at border
countries history and forecast now cover different territory. Measured on CRAF'd's run of
2026-12-01: Israel's forecast expects 5,716 deaths in its first year, built from cells that hold
35,002 recorded deaths by label over the last three years; Israel's recorded deaths by events in
those years are 151. This record keeps views-faoapi's register and fixes the forecast's territory.

## The decision

### 1. One table says what each place is made of

The geography of a delivery is one table:

| cell | region | share |
|---|---|---|

- Each region belongs to exactly one country (GAUL nests them), so a country is made of its
  regions and needs no table of its own.
- **A cell's shares add up to one.** Today, on the basis **label**, each cell has one row with share
  1. On the basis **area**, a border cell has two or more rows.
- The table is a weight matrix: cells by regions. Turning cell values into region values is that
  matrix applied to them, the summing matrix of hierarchical forecasting generalised to fractions
  (Hyndman et al. 2011, C-2608; proportional allocation, Gotway and Young 2002, C-4676).
- The cell level is the identity matrix. **There is no special case** for any level (Ousterhout,
  ch. 10, "define errors out of existence"; C-834).

### 2. The forecast for a place is one weighted sum inside each draw

For each month and type of violence:
- a region's draws are the share-weighted sum of its cells' draws, draw by draw;
- a country's draws are the sum of its regions' draws, draw by draw;
- every summary (the mean, the chances of more than 0, 1, 25 and more deaths, the severe scenario)
  is read from those draws, as today.

Applying a linear map to each draw gives a draw of the mapped distribution (Panagiotelis et al.
2023, C-1546), so the chances stay right (E5). The sums are made in 64-bit floating point, because
shares make the draws fractional and 32-bit sums are exact only for whole numbers.

**What a fractional share does to "more than 0".** A small place with a small share of a cell that
often has a death gets a high chance of more than 0 deaths, even though its expected deaths are
tiny. That is correct for its draws, and misleading to read. The size is measured in issue #479;
the analyst is told.

### 3. Recorded deaths per place are served as counted

Recorded deaths per region and country are views-datafactory's event counts, value for value, as
views-faoapi serves them since its release 1.16.0. crafdapi adds nothing up. The grid level stays the
per-cell file.

So recorded deaths and the forecast are made in two ways: one from events, one from cells. On the
basis **label** they cover different territory at borders; on a better basis they come closer. **How
close is the measurement of issue #478**, and the analyst is told it per country (point 6).

### 4. The register of places

One register per delivery, keyed by the GAUL code, as in views-faoapi's ADR-047:
- the places are views-datafactory's: every GAUL country and region, with its name and ISO3, whether
  or not a cell touches it (E1);
- **coverage**: the sum of a place's shares over the forecast's cells. Coverage 0 means no forecast
  is made there; coverage 0.3 means the place holds a third of a cell's worth of the forecast;
- ISO3 is served for one country at most: AUS for Australia, PYF for French Polynesia, the shared
  placeholders xFR and xUK for none (views-faoapi's rule, adopted). The key is the GAUL code (E7);
- the register is built once per delivery and never changes afterwards.

### 5. What the delivery carries, and who owns what

| Owner | Publishes |
|---|---|
| views-datafactory, the custodian of geography | the share table, on a named basis; the place list with names and ISO3; the event counts |
| views-postprocessing | delivers them unchanged beside the forecast and the per-cell recorded deaths, all from one build |
| crafdapi | reads them through one adapter, checks them, and serves |

- One custodian owns the authoritative copy and publishes versions (Helland 2005; C-6474). The
  files are the canonical data model between the three repositories, modelling only what crosses
  between them (Hohpe and Woolf 2003; C-6579). views-faoapi can read the same files.
- Each file says what it is: the build it came from and, for the share table, its basis. A receiver
  must be able to tell a label table from an area table (a format indicator; Hohpe and Woolf, C-6631).
- **[maintainer]** views-datafactory publishing the share table widens its interface by one table.
  Its ADR-058 names that table as the way to split border cells. Until it is published, crafdapi
  builds the table on the basis **label** from the labels the cells carry today: same code, same
  numbers as now.

### 6. What the analyst is told

The data dictionary and the partner guide state, with numbers from the report:
- every place is a row; a place with coverage 0 has recorded deaths and no forecast;
- recorded deaths are counted where each event happened; forecasts are cells split by shares on the
  named basis;
- per country, how far the forecast's territory and the recorded deaths' territory apart are: the
  share of the country's recorded deaths, 2016 to 2025, that its cells on the same shares would have
  given (issue #478);
- the 380 recorded deaths that lie in no country, and the deaths outside the forecast's cells;
- join on the GAUL code; the ISO3 codes served, and the placeholders.

Datasheets for datasets ask for exactly this kind of statement of composition and limits (Gebru et
al. 2021; C-5554).

## How the code looks

The architecture should say what the service does (Martin 2017, ch. 21: an architecture should
"scream its use cases"; C-1125). One new package, `places`, with three small parts:

| Part | What it is | Depends on |
|---|---|---|
| `places/geography.py` | `Geography`: an immutable value holding the register and the share table as arrays; one function `read_geography(files)` that builds it from a delivery and refuses what does not fit | numpy, pyarrow |
| `places/by_place.py` | pure functions: `draws_by_place(cell_draws, geography, level)` and `recorded_deaths_by_place(event_counts, geography, level)` | numpy only |
| `places/register.py` | the register's rules: names, served ISO3, coverage | numpy only |

- **The core knows nothing of files, the store or HTTP** (the dependency rule; Martin 2017, ch. 22;
  C-1135). `by_place.py` takes arrays and returns arrays. A test enforces that it imports nothing
  but numpy (Ford et al. 2022: principles without enforcement are aspirations; C-9188).
- **One adapter translates the upstream files into these terms** (Freeman and Pryce 2010, ch. 8;
  C-6346), and it is the only place that reads upstream column names. It is a partial boundary,
  a function and a value, not a set of interfaces and classes (Martin 2017, ch. 24: full boundaries
  are expensive; C-1165).
- **Checked once, at the edge.** `read_geography` refuses a share below 0, a cell whose shares do
  not add up to one, a region under two countries, a forecast cell missing from the table, a place
  the event counts name and the register lacks. What passes it cannot be wrong in those ways, so
  nothing after it checks again (Ousterhout, ch. 10; C-830). The gate calls the same function.
- **No pandas.** Arrays in, arrays out. The served files are written as today.
- **No weighting strategies.** The basis is a property of the table, not of the code (Gamma et al.
  1994 describe Strategy, C-10289; a table makes it unnecessary). Changing from label to area changes
  a file, not a line of code.
- views-frames' grouping takes one country per cell and no weights. The weighted sum is one sparse
  matrix product, written here (about twenty lines, estimated). If views-faoapi takes this design, it
  can move to views-frames then, not before.

**What it replaces:** `outcome_table.place_identity` and its ISO3 rule, the place parts of
`schema.IDENTITY_SOURCE`, `reduction.encode_level_codes` and the level grouping in
`joint_sum_to_level`, `geography/metadata_table.py`, the level branch of `_recorded_rows`, and the
country totals of `gate/delivery.py`. The gate's checks that add up cells by label for their own
comparisons (`quiet_places_stayed_quiet`, `revisions_are_listed`) read the same `Geography`.

## The gate

Errors, each refusing the delivery:
- the share table fails `read_geography` (point above);
- the share table, the forecast and the recorded deaths come from different builds;
- the event counts: views-faoapi's checks (every place known, regions add up to countries, months
  as the per-cell file's) and its world-total check (1% of each type over the whole record);
- **the old method under a new name:** on the same shares, the event counts and the recorded deaths
  per cell differ country by country within limits measured in issue #478. A table that is the cells
  added up by label passes a world-total check and fails this one.

## Two other designs considered

- **views-faoapi's register, with the forecast left on labels.** Fixes identity and history; leaves
  E3 broken where it matters most, at the borders with the most deaths.
- **A list of exception cells** (the four chosen for FAO on 2026-12-16). Measured on recorded deaths,
  2016 to 2025: the misplaced share falls from 5.05% to 1.83%, but 27 of 73 countries with 100 or more
  deaths stay off by more than a tenth (issue #478). It is a patch on a label, and the labels remain.
  On this design it is simply a share table with four rows changed.

## How it is built, in steps

1. **Characterisation:** tests that pin today's served numbers on real deliveries (Feathers 2004,
   ch. 13; C-8602).
2. **The code, numbers unchanged:** `places` built, today's labels read as a share table on the basis
   label, every route and file switched to it. The pinned numbers must not change by one digit. A
   structural change only (Fowler 2018, "two hats"; C-8821).
3. **Recorded deaths from the event counts.**
4. **The share table on the measured basis,** once views-datafactory publishes it and the maintainer
   has decided. Only the numbers change.
5. **The documents and the partner guide.**

## Decisions for the maintainer

1. **[maintainer]** The contract: a place's number means the deaths in that place's territory, for
   recorded deaths and forecast alike.
2. **[maintainer]** Whether views-datafactory publishes the share table.
3. **[maintainer]** The basis: label, area, population or past events, from issue #478.
4. **[maintainer]** Whether views-faoapi takes the same design.

## Where this departs from the literature

- Splitting a total by fixed proportions is biased, even when the total is not (Hyndman et al.
  2011; C-2609). Here the forecast is made per cell and only split; the bias is in where within a
  cell the deaths fall, and issue #478 measures it on recorded deaths.
- No literature in the library compares area and population shares for conflict deaths; the
  backtest is this record's own evidence.
- Domain-driven design's anticorruption layer is cited second-hand (through Freeman and Pryce); the
  library holds no claims from Evans.

All citations were read from the claims in the maintainer's library, not from the full texts.

## Consequences

**Good:**
- One decision, one place. A new basis is a new file.
- The Gambia, Luxembourg and Singapore get a forecast on an area basis; a place with coverage 0 is
  marked, not missing.
- History and forecast describe the same places, and the analyst is told how far apart their
  territories are.

**Costs and risks:**
- One more table in the delivery, owned upstream.
- Fractional draws: "more than 0" is high for small places with small shares (point 2).
- Memory: a sparse matrix of about 65,000 to 130,000 entries (estimated: one per cell, more at
  borders) per delivery, applied to each month's draws.
- Until views-datafactory publishes the table, only the code improves, not the numbers.

## How to know it is done

- The pinned numbers of step 1 are unchanged after step 2.
- Invariants tested on random tables: a cell's shares add up to one; regions add up to their
  country; the world's forecast equals the sum of its cells; on the label basis every result equals
  today's.
- `by_place.py` imports only numpy, and a test says so.
- After step 4, E1 to E8 measured again, each with its number.
- An independent review of this record against the code, before step 1.
