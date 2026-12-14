# ADR-047: What must be known about incoming data before it is served

**Status:** Accepted by the maintainer on 2026-12-13, with the two source descriptions.
**Date:** 2026-12-13
**Deciders:** Simon (maintainer)
**Consulted:**
- the literature survey on issue #384;
- the incident in #383, the forecast that starts one month late;
- ADR-033, the rule that keeps the last good forecast served;
- ADR-044, the service loads each delivery itself;
- ADR-046, the bulk files.

**Amends:** ADR-042, the list of documents this repository keeps: it adds the data source
descriptions.

**Amended by:** ADR-048 (accepted 2026-12-14): "keep the last good delivery" (§2) holds after a
restart too.

---

## In short

Before crafdapi serves a new forecast, and the recorded deaths that come with it, it must know eight
things about them. This record names those eight. It also says how crafdapi acts on what it finds:
- it checks for itself, every time, without a person;
- each problem is a *warning* (serve, but say so) or an *error* (do not serve, keep the last good
  forecast).

It does **not** say how each of the eight is tested. That comes later, in a separate step, once this
record and the source descriptions are accepted.

## Words used here

| Word | Meaning here |
|---|---|
| **Delivery** | What arrives from upstream once a month: one forecast run, plus the file of recorded deaths that comes with it. |
| **Source** | Where a kind of data comes from. crafdapi has two today: the forecast deliveries from views-models, and the recorded deaths from UCDP, prepared by views-datafactory. |
| **Check** | One test of a delivery, run by a program, for example "every month has 64,742 cells". Not decided in this record. |
| **Warning** | A finding that is reported, while the delivery is still served. |
| **Error** | A finding that stops the delivery from being served. |
| **Threshold** | A limit a check compares against, for example "no more than 5% change". |
| **Source description** | A document in `docs/data_sources/` saying what is known about one source. |

---

## Why this is needed now

**What happened.** On 2026-12-11 we found that the forecast being served starts one month late
(issue #383). Its recorded deaths show November 2026 as a recorded month, though November had barely
been reported when the data was collected: 240 state-based deaths in 3 grid cells, against 11,047 in
541 cells for October.

**Why nothing noticed.** The delivery passed every check crafdapi has, and the service reported
itself healthy. Issue #384 lists those checks. There are about six of them, spread over the code,
and almost all ask only whether a file is well formed: the right columns, the right number of rows,
no broken file. None asks whether the data is *right*: the right months, plausible values, or what
changed since last month.

**What the literature says.** The survey on #384 read eleven sources on checking data in production
systems. They agree on four points:
1. check each delivery on its own, and also against the one before;
2. check for yourself, and do not rely on the source's own checks;
3. report every problem, each with a severity;
4. keep alerts few and precise, because checks that raise false alarms get switched off.

---

## Decision

### 1. Before a delivery is served, crafdapi must know eight things about it

Each point is a question crafdapi must be able to answer "yes" to. An example follows each, to show
what the point means. The examples are not the checks; those are chosen later.

1. **What it is.** Which run or build it comes from, when it was made, and from which inputs; and
   that it is the delivery expected, neither a repeat of an older one nor a stray.
   *Example: the run's name and date are known, and it is newer than the one served now.*
2. **That it arrived whole and unchanged.** Every piece the delivery says it has is present, and each
   piece is the one that was sent.
   *Example: the 108 forecast files the delivery lists are all there, and each matches its
   checksum.*
3. **That it keeps its promised form.** The structure, names, types and units are the ones agreed
   with the source, and this version of crafdapi can read them.
   *Example: the columns are the agreed ones, and the values are numbers of deaths, not logarithms.*
4. **That it covers everything it should.** Every place and every month that should be there is
   there, at every level and for every target. Nothing was silently dropped.
   *Example: all 64,742 land cells in each of the 36 forecast months.*
5. **That its values are possible, and not empty of meaning.** Nothing impossible, such as a
   negative count or a chance above 1. Nothing degenerate: no target or month that is all zero, all
   missing, or the same everywhere where that cannot be real.
   *Example: a forecast month with zero expected deaths everywhere in the world is not believable.*
6. **That its months are the right months.** The forecast starts in the month its source's rules
   say, given when it was made and which recorded months were complete at that time. The recorded
   deaths end at the last complete month. The two meet without a gap or an overlap.
   *Example: a run made on 1 December must start in November (the case in #383).*
7. **That its parts agree.** The forecast and the recorded deaths fit each other. Levels add up
   where they should, for example grid cells to countries. One delivery does not contradict
   itself.
   *Example: the country totals of recorded deaths equal the sum of their cells.*
8. **How it differs from the delivery before.** Change from last month is visible and can be
   explained. Past recorded months may be revised, which is normal, but the revision is shown, not
   hidden. A sudden large change is flagged.
   *Example: a country whose expected deaths jump tenfold from one delivery to the next is
   reported.*

The eight hold for every source. **What each one means for a particular source** (which months,
which places, what counts as a normal revision) is written in that source's description, not here.

### 2. How crafdapi acts on what it finds

- **It checks for itself.** A source's own checks, labels or promises are not taken as proof of any
  of the eight. A source can be right for its own purposes and wrong for ours. In #383,
  views-datafactory labelled November as its last valid month, and by its own definition that was
  correct; for a forecast it was the wrong month to treat as recorded.
- **Checks run by themselves,** each time a delivery arrives and before it is served. A check that
  someone has to remember to run, like today's smoke test or notebook 07, does not count.
- **All results are reported together.** Every check's result is passed, warning or error, with
  enough detail to see what failed and why. Not only the first failure.
- **An error means the delivery is not served.** The last delivery that passed stays served, and the
  reason is reported. This is what crafdapi already does when a delivery cannot be loaded at all
  (ADR-033).
- **A warning means the delivery is served, and the warning is reported.**
- **Alerts are few and precise.** Every check must be explained by one of the eight points above and
  by a fact in a source description. A check nobody can explain is not added.
- **Limits are settings, not code.** Thresholds and allowed ranges can be changed without changing
  the program. Every change to them is reviewed and recorded, like a change to code.

### 3. Each source has a description

Every source crafdapi takes data from has a description in `docs/data_sources/`, written for the
maintainer and for whoever designs the checks. It records what is known about that source:
- how it is made;
- when it arrives;
- what is normal for it;
- its known odd behaviour.

It may say more than this record asks for. There are two today:
- `forecast_deliveries.md`, the forecasts;
- `recorded_deaths_ucdp.md`, the recorded deaths.

A new source gets its description before crafdapi serves its data.

### 4. What this record does not decide

- **The individual checks,** their thresholds and whether each is a warning or an error.
- **The code that runs them,** its design and the format of its settings.
- **What views-models or views-datafactory check** in their own repositories. That is theirs to
  decide. crafdapi checks for itself either way.

---

## Why

**Why decide what to know before deciding what to check.** A list of checks written without a
statement of what they are meant to establish grows by accident. Nobody can tell which checks
matter, and which can go. The sources warn hardest about checks that cannot be explained: they raise
alarms nobody trusts, and are then switched off (Breck et al. 2019, sec. 3; Beyer et al., *Site
Reliability Engineering*, ch. 26).

**Why these eight points.** They are what the literature checks, said one level up, plus one point
learned here:

| Point | Where it comes from |
|---|---|
| 1, 2, 3 (what it is, whole, form) | the "schema" checks every source describes: a declared form, checked on each batch (Breck et al. 2019, sec. 3; Schelter et al. 2018, sec. 3.1) |
| 4 (coverage) | the same sources' completeness checks: no feature or row silently dropped |
| 5 (possible values, not degenerate) | allowed ranges (same sources); with this many zeros, an all-zero forecast scores almost perfectly (Mittermaier 2025) |
| 6 (the right months) | our own incident, #383; no source covers it, because it is specific to forecasts made from monthly records |
| 7 (parts agree) | the end-to-end checks of Kleppmann, *Designing Data-Intensive Applications*, ch. 12; our levels must add up |
| 8 (change from last delivery) | comparison between batches (Breck et al. 2019, sec. 4; Schelter et al. 2018, sec. 3.4; Breck et al. 2017, Model 6) |

**Why check for ourselves.** Breck et al. 2017 (sec. VII-B) found teams relying on a larger upstream
team to catch data problems. They were exposed, because the smaller team's needs differed. #383 is
that case.

**Why two severities, and why report everything.** Schelter et al. 2018 (sec. 1) end every check in
an error or a warning. Fowler 2014 argues two things:
- failures in data from outside are expected, so they should be collected and reported together,
  not stopped at the first;
- finding problems should be kept apart from deciding what to do about them.

**Why an error keeps the last good forecast.** A partner then gets an older forecast that is right,
rather than a newer one that is wrong. The service already behaves this way when a delivery fails to
load (ADR-033), so this extends a rule partners already rely on.

**Why separate source descriptions.** The eight points are the same for every source, but what they
mean differs from source to source. Facts about a source also change more often than this decision
should. Keeping them apart lets each be updated on its own.

---

## Consequences

What changes once this record is accepted, and what does not.

**Documents.**
- `docs/data_sources/` is added, with the two descriptions.
- ADR-042, the record of which documents this repository keeps, lists them. Without that, ADR-042
  would forbid a new kind of document.

**The checks that exist today.** The six or so places listed in #384 stay as they are for now. When
the checks are designed, each of today's checks is placed under one of the eight points. Then:
- some stay as they are, for example the file checksums (point 2);
- some move from "run by hand" to "run on arrival", for example the smoke test's comparison of the
  months (point 6), now only run after an install;
- the gaps are filled. Nothing today covers point 8, and point 6 is covered only loosely.

**What partners notice.** Nothing until the checks exist. After that, a bad delivery is no longer
served. Partners keep the previous forecast, and `/health` says why. A delivery with only warnings
is served as today.

**What the maintainer notices.** A report for every delivery, with every check's result.
Errors and warnings reach the alerts mailbox, the one decided in ADR-045. The thresholds become
settings to review, like code.

**The risk this record accepts.** Until the checks are built, a delivery like the one in #383 is
still served. This record does not change that by itself; it decides what the checks must
establish.

**Work it creates, in order:**
1. accept this record and the two source descriptions;
2. design the checks: which check serves which point, for each source; its threshold and severity;
   the code and its settings file;
3. build and release them.

---

## How to know it is done

This record is a decision, not code. **It is done when the maintainer has read and accepted it,**
together with the two source descriptions.

The checks built later are judged against it:
- every check names the point it serves;
- every one of the eight points is served by at least one check for each source, or that source's
  description says why it cannot be.
