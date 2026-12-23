# ADR-046: One bulk file per level and target, with forecast and history kept apart

**Status:** Decided by the maintainer on 2026-12-11 (issue #370); read by him and approved for merging
the same day (PR #371). Built and released in v0.10.0, installed on 2026-12-12; the acceptance list
below was checked on the live service the same day (issue #379).
**Date:** 2026-12-11
**Deciders:** Simon (maintainer)
**Consulted:** ADR-043 (the bulk files), ADR-044 (the service loads the forecast itself), the data
dictionary (`docs/api/data_dictionary.md`), measurements on the first CRAF'd delivery, and how two
sister services serve the same data (see "Other services" at the end)
**Supersedes:** ADR-043 §1 (one file per outcome and level, holding both recorded and forecast
months) and §3 (a bulk file is refused when the recorded deaths are missing). ADR-043 §2 was
already amended by ADR-044.

---

## Who decided what

The maintainer decided the layout on 2026-12-11: forecast and history in separate files, one file
per level and target, and a new target is new files (§1, §2, and the rule for history in §4). The
reasons in "Why" are his: new targets never change existing files, history and forecast and each
level can change independently, and partners keep getting what they asked for. The references to
the literature, and the details of how (the exact addresses and headers, the `410` answer for the
old address, the forecast staying served without the history, the acceptance list), were proposed
while drafting this record, for the maintainer to confirm or change when reading it.

---

## What this record covers

What crafdapi's bulk download will look like: which files exist, what each holds, how they are
named and addressed, how the set grows when new targets arrive, and how partners move from today's
files. It is written for whoever builds it and for a partner's engineer who builds against it.

"Target" here means one forecast quantity, such as state-based deaths. The API's own word for it
is **outcome** (`sb`, `ns`, `os` today), and the addresses keep that word.

---

## Context

**Today (ADR-043):** nine bulk files, one per level (`grid`, `admin1`, `country`) and outcome
(`sb`, `ns`, `os`), at `GET /bulk/{level}/{outcome}`. Each file holds every recorded month since
January 1990 and then every forecast month. A recorded month has `{outcome}_actual` filled and the
summary columns empty; a forecast month the other way round.

**What that costs, measured on the first CRAF'd delivery** (`chrome_box_forecasting_20261201_044415`,
1,024 draws; checked 2026-12-01): the grid file for one outcome has 30,752,450 rows, of which
2,330,712 are forecast rows (7.6%), and is 206 MB. A partner who wants only the forecast downloads
about 13 times the rows it needs. Without the forecast's history included, the same grid forecast
is about 75 MB (estimated 2026-12-11 from the same file).

**Two things the maintainer made clear on 2026-12-11:**

1. **crafdapi is the experimental API.** New targets arrive here first: the three types of
   violence now, impact targets later. The number of targets will keep growing.
2. **History will also come as draws.** The recorded deaths will later be represented by draws
   from a distribution of the true number, covering measurement, aleatoric and epistemic
   uncertainty. crafdapi will serve summaries of those draws, likely with the forecast's columns,
   never the draws themselves.

So history will be as rich as the forecast, and the list of targets is open-ended. A file layout
must let both grow without changing what a partner already downloads.

---

## Decision

### 1. One forecast file and one history file per level and target

| Level | Forecast | History |
|---|---|---|
| Grid cell | `/bulk/forecast/grid/{outcome}` | `/bulk/history/grid/{outcome}` |
| Admin 1 | `/bulk/forecast/admin1/{outcome}` | `/bulk/history/admin1/{outcome}` |
| Country | `/bulk/forecast/country/{outcome}` | `/bulk/history/country/{outcome}` |

With today's three outcomes that is **18 files**. Each is one `GET` request with the partner's key
in the `X-API-Key` header, and each answers with one Parquet file.

Each file says where it came from, in headers, because forecast and history are loaded separately
and can come from different deliveries (§5):

- a forecast file: `X-Forecast-Run` (the run that made it) and `X-Forecast-First-Month` (the first
  month it covers, such as `2026-12`; named `X-Forecast-Made-In` until 2026-12-14);
- a history file: `X-History-Last-Month`, the last recorded month it holds.

Normally the history's last month is the month before the forecast's first. When it is not, the two
come from different deliveries, and `/health` says which is behind.

A combination that does not exist, such as a target with no grid level or no recorded history,
answers `404` with a message naming the combinations that do exist.

### 2. A new target is new files; existing files never change shape

A new outcome adds up to six files (forecast and history at each level where it exists) and nothing
else. No column is ever added to, removed from or renamed in an existing file to make room for a new
target. That is what makes the API safe to grow: adding a target never breaks code a partner wrote
against the files it already uses.

A change to an existing file's columns is a change partners see. It needs a MINOR release, an entry
in `docs/api/CHANGELOG.md`, and a methodology version (`METHODOLOGY_VERSION`, today
`crafdapi-methodology/4`) when the way a value is computed changes.

### 3. What a forecast file holds

One row per place and forecast month: every place at that level, every month of the forecast (36
today), nothing else. Below, `s` stands for the file's outcome code: `sb` (state-based violence),
`ns` (non-state) or `os` (one-sided). So in the state-based file `s_p_gt25` is `sb_p_gt25`, the
chance of more than 25 deaths in that place and month; `p_gt` reads "probability of greater than".

**The columns below are preliminary.** They are today's columns. Columns may be added, removed or
changed before or after this layout is built. What this record fixes is the layout (one file per
level, target and kind) and the rule in §2 for how a column change reaches partners, not the list
of columns itself. Columns, in this order (today's columns, without `{outcome}_actual`):

| Columns | Grid | Admin 1 | Country |
|---|---|---|---|
| Place | `priogrid_id`, `latitude`, `longitude`, `admin1_code`, `admin1_name`, `country_code`, `country_name`, `country_iso3` | `admin1_code`, `admin1_name`, `country_code`, `country_name`, `country_iso3` | `country_code`, `country_name`, `country_iso3` |
| Month | `month` (`2026-12`), `month_id` | the same | the same |
| Values, for outcome `s` | `s_p_gt0`, `s_p_gt25`, `s_p_gt100`, `s_p_gt500`, `s_p_gt1000`, `s_mean`, `s_mean_if_any`, `s_median_if_any`, `s_severe_scenario`, `n_draws` | the same | the same |
| Count | 20 columns | 17 | 15 |

What each value means is in the data dictionary; this record does not change any of them.

> **Amended 2026-12-23 (issue #485):** a draw counts as more than `c` deaths when it rounds to more
> than `c`, that is from `c + 0.5` upwards, in `s_p_gt{c}`, `s_mean_if_any` and `s_median_if_any`.
> Delivered draws can be fractions, and a draw of 0.001 counted as "a death" before. `s_mean` and
> `s_severe_scenario` are unchanged. The columns and their order are unchanged. Method version 5
> (ADR-023); the measured change is in `reports/2026-12-23_fractional_draws_rebaseline.md`. Every
value is a count of deaths or a chance between 0 and 1, never a logarithm or a scaled number. A
country or region is the sum of its cells' draws, summarised afterwards; it can never be rebuilt by
adding up the grid file's summaries.

### 4. What a history file holds

One row per place and recorded month, from January 1990 to the month before the forecast starts.

**The history file is replaced whole with each delivery, and earlier months can change.** The
recorded deaths are revised after they are first published: preliminary figures are replaced by
final releases, and events are withdrawn. A partner who keeps an old copy and adds only the newest
month will hold wrong numbers; download the whole file again.

The admin-1 and country totals are sums over the grid file's cells only. They are not the country's
total as the source of the recorded deaths counts it; the data dictionary says where and why they
differ.

- **Now, while the recorded deaths are one number:** the place and month columns of that level,
  then `{outcome}_actual`. For admin 1 and country this is the grid cells' recorded deaths added up
  per place and month, so the totals agree across the three levels.
- **Later, when history comes as draws:** the same place and month columns, then the same value
  columns as the forecast file (§3), computed by the same code from the history's draws. Whether
  `{outcome}_actual` stays beside them is decided then. Either way it is a change partners see,
  made by the rule in §2.

### 5. When files are built, and what happens when part of a delivery is missing

All files of a delivery are built once, when the delivery is loaded and before it is served
(ADR-044), and then sent from disk.

The two kinds are now independent:

- if the recorded deaths cannot be loaded, the **forecast files are still served**, and only the
  history files answer `503` ("The recorded deaths are unavailable right now. Try again later.");
- if the forecast cannot be loaded, the previous forecast stays served (ADR-033, ADR-044), beside
  the newer history. The headers of §1 show it.

This replaces ADR-043 §3, under which a missing history made every bulk file unavailable.

### 6. Moving partners from today's files

- Today's `GET /bulk/{level}/{outcome}` is removed. It answers `410 Gone` with a message naming the
  two new addresses for that level and outcome for at least three months after the release, until
  a date stated in the changelog, then `404`.
- The change ships as a MINOR release (0.10.0 or later) with a changelog entry, a rewritten bulk
  section in the partner guide, the notebooks changed to the new addresses, and the Python client's
  method taking the kind: `client.download_bulk("forecast", level, outcome)`.
- It is cheapest before the first partner key is handed out (launch list, item E4). If partners
  already hold keys, they are told before the release.

### 7. Not changed here

- The slice route, `GET /slice/{level}/{outcome}`, still answers both recorded and forecast months
  in one table. Whether it should split the same way is not decided.
- The summary columns themselves (data dictionary, ADR-034).
- The three levels.
- A marker on each file saying how old the forecast is. `/health` reports the forecast's age, and
  the maintainer's alert watches it (ADR-041); whether partners need it on every file is not decided
  here.
- A route listing every file that exists. Not added (decided by the maintainer on 2026-12-11): a
  partner should read what a new target means before using it, so the files that exist are listed
  for partners in a release note, and in the changelog and the partner guide; the `404` message of
  §1 names what exists.

---

## Why

The layout follows from one question: **what will change, and what should a change touch?** In
crafdapi three things will change, each for its own reasons and at its own time: the list of
targets (new targets, impact targets among them), how history is represented (one recorded number
now, summaries of draws later), and how each level is built. The design keeps each of those changes
inside its own files.

- **A new target never changes an existing file.** It adds six files and nothing else. Martin
  describes the Open-Closed Principle at the level of architecture: separate what changes for
  different reasons so that some parts are protected from changes in others (*Clean Architecture*,
  ch. 8, "A Thought Experiment"). Newman's first way of avoiding breaking changes in a service's
  interface is the same: add new things, do not change or remove old ones (*Building
  Microservices*, 2nd ed., ch. 5, "Avoiding Breaking Changes", "Expansion Changes"). In the API
  where new targets keep arriving, that is the property that matters most.
- **History and forecast can change independently.** History will come as draws, likely summarised
  with the forecast's columns, but that symmetry is expected, not certain. With separate files, the
  history's columns can change without any change to a forecast file, and the reverse. This is the
  Common Closure Principle: gather what changes for the same reasons at the same times, and separate
  what changes at different times for different reasons (*Clean Architecture*, ch. 13, "Component
  Cohesion"; it is the Single Responsibility Principle of ch. 7 restated for components). Parnas
  makes the same point about software in general: estimate which changes are likely, and confine
  each to a small part of the system ("Software Aging", 1994, sec. 6, "Design for change").
- **Each level can change independently.** How the grid, admin-1 or country files are built can
  change without touching the other levels' files.
- **Partners get what they asked for, no more and nothing different.** A partner who downloads the
  state-based forecast for countries gets exactly that, and its file does not change because another
  target or the history did. Martin's Common Reuse Principle: do not force users to depend on things
  they do not need (*Clean Architecture*, ch. 13), with ch. 10 ("ISP and Architecture") on the
  trouble that unneeded baggage causes. Hohpe and Woolf give the same rule for data passed between
  systems: each channel carries one type of data, so the receiver knows what it gets (*Enterprise
  Integration Patterns*, ch. 4, "Datatype Channel"). Today's mixed files break that rule: a row may
  be a forecast or a recorded month, and the reader must tell them apart.
- **The number of files stays reasonable.** Six per target: 18 today, 30 with two impact targets
  added, each one request. The cost of many small files is the list of addresses; the cost of few
  wide files is that every change reaches every partner.
- **Each target can have its own number of draws.** In a per-target file that is one `n_draws`
  column, as today.
- **The forecast no longer depends on the history being available,** so a missing history file
  takes only the history away.
- **Working the same as views-faoapi is not a reason in either direction.** The differences are
  listed at the end of this record so they are known. Ousterhout warns that consistency taken too
  far, forcing dissimilar things into the same approach, creates complexity (*A Philosophy of
  Software Design*, ch. 17, sec. 17.3). views-faoapi serves one partner with a fixed set of
  targets; crafdapi is the experimental API whose targets grow.

**What the literature says against it, and why it does not apply here.** Hohpe and Woolf warn that
a separate channel for every version of a data format multiplies channels and configuration
(*Enterprise Integration Patterns*, ch. 5, "Format Indicator"). The split here is by kind of data
(target, forecast or history, level), not by version; a later change of a file's columns is made
under the rule in §2, not by adding a file per version. Ousterhout advises bringing pieces together
when they are always used together (ch. 9); forecast and history are not always used together, and
three targets are often not.

**What it costs:** 18 files today instead of 9, and more with every target. A partner who wants all
three outcomes downloads three files and joins them on place and month. The partner guide shows
how.

---

## Consequences

- More files to build at each delivery. The history files are cheap: one grouping of the cell
  history per outcome. Building today's nine files took about 16 minutes on the server for the first
  delivery (measured 2026-12-01); the eighteen should take about the same, since the forecast work
  is unchanged and history is added up rather than summarised. This is to be measured, not assumed.
- More disk per delivery: the forecast and history files together hold about what today's files do;
  splitting adds no data.
- The smoke test, the served-against-delivered check and the notebooks change with the addresses.
- The test that a bulk file equals the slice of the same outcome and level now compares the
  forecast file with the slice's forecast months, and the history file with its recorded months.

---

## Acceptance: how to know it is done

1. All 18 addresses answer `200` with a Parquet file for the current delivery, and the old address
   answers `410` with the new addresses named.
2. Each forecast file has exactly the columns of §3, one row per place and forecast month, and no
   recorded month. Each history file has exactly the columns of §4, one row per place and recorded
   month, and no forecast month.
3. The admin-1 and country history totals equal the grid history's, month by month and outcome by
   outcome.
4. The forecast files equal the slices' forecast months, value for value.
5. With the history made unavailable on purpose, the forecast files are still served and the history
   files answer `503`. With a newer history and the previous forecast served, the headers of §1
   show the mismatch.
6. The smoke test, notebooks 01 to 07 and the served-against-delivered check pass against the new
   files.
7. The changelog, the partner guide and the data dictionary say what changed, in partners' words.

---

## Other services, as they stood on 2026-12-11

Named for context only. Not tracked here; each may change by its own records. Matching them is not
a goal of this record: crafdapi is the experimental API, and the differences are noted, not
removed.

- **views-faoapi** (its ADR-045, 2026-12-07): six bulk
  files, forecast and history apart at three levels, each forecast file holding all three types of
  violence side by side. crafdapi keeps one file per target instead, because its targets will grow.
- **views-publicapi** (its FORMAT.md and SPECS.md, branch development at 5305af5): one forecast file
  per outcome and level, nine in all, and no history in the download; recorded outcomes are on its
  slice route only. crafdapi's forecast files have the same grouping; crafdapi adds history files.
