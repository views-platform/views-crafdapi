# ADR-047: What must be known about incoming data before it is served

**Status:** Draft, 2026-12-13. Not yet read and accepted by the maintainer.
**Date:** 2026-12-13
**Deciders:** Simon (maintainer)
**Consulted:** the literature survey on issue #384, the incident in #383, ADR-033 (the last good
run stays served), ADR-044 (the service loads the forecast itself), ADR-046 (the bulk files)
**Amends:** ADR-042 (the documents this repository keeps): adds the data source descriptions.

---

## What this record covers

What crafdapi must know about a delivery before it serves it: the forecast, and the recorded deaths
served beside it. It states *what must be true*, not *how to test it*. The individual checks, their
thresholds, the code that runs them and the file that configures them are decided later, from this
record and from the data source descriptions (`docs/data_sources/`).

---

## Context

On 2026-12-11 it was found that the served forecast starts one month late, and that its recorded
deaths show November 2026's few early reports as a recorded month (#383). The run passed every
check crafdapi has, and the service reported itself healthy. Those checks are spread over the code,
and almost all of them ask whether a file is well formed, not whether its data is right (#384).

The literature surveyed for #384 agrees on a few points:
- check each delivery on its own, and against the previous one;
- check for yourself rather than rely on the source's own checks;
- report every failure, each with a severity;
- keep alerts few and precise, because checks that cry wolf get switched off.

---

## Decision

### 1. Before a delivery is served, crafdapi must know eight things about it

1. **What it is.** Which run or build it comes from, when it was made, and from which inputs.
   Whether it is the delivery expected: neither a repeat of an older one nor a stray.
2. **That it arrived whole and unchanged.** Every piece the delivery declares is present, and each
   is the piece that was sent.
3. **That it keeps its promised form.** The structure, the names, the types and the units are the
   ones agreed with the source, and this version of the service can read them.
4. **That it covers everything it should.** Every place and every month that should be there is
   there, at every level, for every target. Nothing was silently dropped.
5. **That its values are possible, and not empty of meaning.** Nothing impossible: no negative
   counts, and no chances outside 0 to 1. Nothing degenerate: no target or month that is all zero,
   all missing or constant where that cannot be real.
6. **That its months are the right months.** The forecast starts in the month its source's rules
   say it should, given when it was made and which recorded months were complete then. The recorded
   deaths end at the last complete month. The two meet without a gap or an overlap.
7. **That its parts agree.** Forecast and recorded deaths fit each other. The levels add up where
   they should. One delivery does not contradict itself.
8. **How it differs from the delivery before.** Change from the last delivery is visible and can
   be explained. Revisions to past recorded months are expected, and are shown, not hidden. A
   sudden large change is flagged.

These hold for every source. What each one means for a particular source (which months, which
places, which inputs, which revisions are normal) is written in that source's description.

### 2. How crafdapi acts on what it knows

- **It checks for itself.** A source's own checks, labels or promises are not taken as proof of any
  of the eight. A source can be right by its own needs and wrong for ours, as #383 showed.
- **Every check runs by itself,** when a delivery arrives and before it is served. A check that
  runs only by hand does not count as knowing.
- **Every result is reported together,** each as passed, a warning or an error, with enough detail
  to see what failed and why.
- **An error means the delivery is not served.** The last delivery that passed stays served
  (ADR-033), and the reason is reported. **A warning means it is served, and the warning is
  reported.**
- **Alerts are few and precise.** Each check must trace back to one of the eight points above and
  to a fact in a source description. A check that cannot be explained is not added.
- **Limits are settings.** Thresholds and allowed ranges can be changed without changing code, and
  every change to them is reviewed and versioned like code.

### 3. Each source has a description

Every source crafdapi takes data from has a description in `docs/data_sources/`, written for the
maintainer and for whoever designs the checks. It records what is known about that source, which
may be more than this record asks for: how it is made, when it arrives, what is normal for it, and
its known odd behaviour.

There are two today:
- the forecast deliveries;
- the recorded deaths, from the Uppsala Conflict Data Program (UCDP).

A new source gets its description before crafdapi serves its data.

### 4. Not decided here

- The individual checks, their thresholds and their severities.
- The design of the code that runs them, and the format of its configuration.
- What is checked upstream (views-models, views-datafactory). That is theirs to decide. crafdapi
  checks for itself either way.

---

## Why

- **Knowing comes before checking.** A list of checks without a statement of what they are meant
  to establish grows by accident, and nobody can tell which checks matter. The survey's strongest
  warning is about checks that cannot be explained: they raise alarms nobody trusts, and are
  switched off (Breck et al. 2019, sec. 3; Beyer et al., *Site Reliability Engineering*, ch. 26).
- **The eight points cover what the literature checks,** one level up:
  - a declared form, coverage and allowed values (Breck et al. 2019, sec. 3; Schelter et al. 2018,
    sec. 3.1);
  - comparison with earlier deliveries (Breck et al. 2019, sec. 4; Schelter et al. 2018,
    sec. 3.4);
  - not trusting upstream (Breck et al. 2017, sec. V and VII-B);
  - degenerate values (Mittermaier 2025: an all-zero forecast can score almost perfectly).

  Point 6, the months, comes from #383.
- **Two severities, every result reported together.** Schelter et al. 2018 (sec. 1) end every check
  in an error or a warning. Fowler 2014 argues that expected failures of outside data should be
  collected and reported together, and that checking should be kept apart from deciding what to
  do.
- **An error keeps the last good delivery** because the service already behaves so for other
  failures (ADR-033). A partner then gets an older forecast that is right rather than a newer one
  that is wrong.
- **Separate descriptions per source** because the eight points are the same for every source, but
  what they mean is not. Facts about a source change more often than this record should.

---

## Consequences

- Two new documents, the source descriptions. ADR-042's table gets one row for them.
- The checks crafdapi runs today (listed in #384) are to be measured against the eight points when
  the checks are designed. Some will stay as they are; some content checks that now run only by
  hand (the smoke test, notebook 07) will need to run at arrival.
- Until the checks exist, a delivery like the one in #383 is still served. This record does not
  change that by itself.

---

## How to know it is done

This record is a decision, not code. It is done when the maintainer has read and accepted it, and
the two source descriptions with it. The checks built later are judged against it: each check names
the point it serves, and each of the eight points is served by at least one check per source, or
the description says why it cannot be.
