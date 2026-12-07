# ADR-045: crafdapi's alerts go to one mailbox, from two Better Stack monitors, with no second recipient for now

**Status:** Not yet read and accepted by the maintainer. Written 2026-12-07 from the work of that
day. Until the maintainer has read it, this is a session's record of the decisions, not a decision.
**Date:** 2026-12-07
**Deciders:** Simon (maintainer)
**Consulted:** the alerts work across the VIEWS services on 6–7 December 2026 (see "Other
repositories" below); ADR-032 (uptime monitoring and alerting); ADR-041 (the alarm for an old
forecast lives in Better Stack); ADR-040 (the kinds of key)
**Amends:** ADR-032, gate G3 (alerts to more than one person), for now. **Extends:** ADR-041.

---

## What this record covers, and what it does not

This record states what was decided **for views-crafdapi**: what, why and how. That is its whole
purpose.

The decisions were made on the same day as related decisions in other VIEWS repositories. Those are
named under "Other repositories", as they stood on 2026-12-07, so a reader can see the context. This
record does **not** track them. Each repository owns its own decisions, and any of them may be
changed or replaced later by a record there. If that happens, nothing here needs to change, and
this record is not wrong because of it. What binds this repository is what is written in this
repository.

---

## Context

**Alerts about crafdapi did not reach anyone who acted on them.** Until November 2026 the alarm
for an old forecast was a daily GitHub job, `.github/workflows/data-freshness.yml`. It opened a
GitHub issue and commented on it every day. Issue #153 collected 57 daily comments, and nobody was
assigned for three weeks. Its monthly reminder on the 22nd, for a delivery not yet arrived, never
fired once, and nobody noticed (found by the alerts review of 2026-12-07, from the job's run times). Alerts that did go by email landed in the maintainer's work inbox,
among all other mail.

**From 2026-11-28 to 2026-12-07 nothing alerted on an old forecast at all.** The GitHub job was
removed on 2026-11-28 (PR #336), as ADR-041 decided. The Better Stack monitor that replaces it
could not be created before a forecast was loaded: until then `/health` truthfully reports
`degraded`, and the monitor would have alarmed from the start. The first clean CRAF'd forecast was
delivered and loaded on 2026-12-01.

**The tools set limits.** On its free plan, Better Stack emails only the account's own user, the
"primary responder". Sending alerts to any other address ("Outgoing e-mails") needs a paid plan,
and so does choosing another person as responder. Colleagues invited to the account receive
nothing. The maintainer keeps the free plan.

**The maintainer runs the monitoring of every VIEWS service alone,** with no allocated hours. His
requirement, 2026-12-07: the right signals to the right place; not alerts everywhere, not no
alerts, and not wrong alerts; no websites he has to remember to check.

---

## Decision

1. **crafdapi is in service** (the maintainer, 2026-12-07). Its alerts count and are acted on. A
   product enters service when the maintainer says so.

2. **Every crafdapi alert goes to one mailbox, used for alerts and nothing else,** and to no other
   place. That mailbox is the email address of the maintainer's Better Stack account; Better Stack
   emails the primary responder, so alerts go there and only there. The maintainer's work address
   receives no crafdapi alert.

3. **There is no second recipient for now.** Governance comes first (the maintainer, 2026-12-07).
   This departs from ADR-032 gate G3, which asks for alerts to more than one person. ADR-032 is not
   rewritten; this record amends it on that one point until a second person is named.

4. **crafdapi has two monitors, both in Better Stack, both named `<service> - <what it checks>`:**

   | Monitor | Question | Check |
   |---|---|---|
   | `views-crafdapi - answers` | Is the service up? | `GET /ping` answers `200` |
   | `views-crafdapi - forecast current` | Is what it serves current and complete? | `GET /health` contains `"status":"healthy"`, with our reader key |

   Both check every 3 minutes from four regions. Both email the primary responder and, if an
   incident is not acknowledged, do nothing more.

5. **The forecast monitor waits 10 minutes before it alerts** (its confirmation period), so a
   restart at a release does not send a false alarm. The rule for "too old" stays in crafdapi
   (`/health`, a 45-day limit), as ADR-041 decided; the monitor only looks for one word.

6. **The forecast monitor sends crafdapi's own reader key,** `partner-views-2026-11`, in its
   `X-API-Key` header. It has exactly a partner's scopes (`buckets.read`, `files.read`,
   `rows.read`), and it is neither the server's key nor any partner's (ADR-040). It is stored only
   in the monitor's settings at Better Stack, and the key itself is kept in Bitwarden.

7. **No GitHub job of crafdapi raises alarms or holds a key.** This confirms ADR-041 and extends it:
   no check of crafdapi runs in GitHub and reports elsewhere either, because that would put a key
   back into GitHub.

8. **Every alert is fired once by hand and seen to arrive before it is trusted,** and again after
   any change to it.

9. **The repository never writes the mailbox's address.** It is public. The guides call it "the
   email address of the Better Stack account".

---

## Why

- **One mailbox that holds nothing else, because mixed mail is skimmed.** Alerts that arrive among
  other mail, or too often, are skimmed, and the real ones are missed (Beyer et al. 2016, *Site
  Reliability Engineering*, ch. 6). crafdapi's own record shows it: 57 comments, nobody acting.
- **Through the account's own address, because nothing else is free.** On the free plan the
  account's user is the only address Better Stack will email. Changing that address is two fields'
  work if the mailbox ever moves.
- **No second recipient, because there is no second person yet.** The rule in ADR-032 G3 is right
  in principle: one person away means an outage goes unseen. It is set aside, not dropped, until
  governance names a second person.
- **Better Stack and not GitHub, because GitHub is for code** (ADR-041), because GitHub's scheduler
  starts jobs hours late or not at all (measured on views-faoapi's daily job, 2026-12-06), and because a check from outside sees what a partner sees.
- **A reader key of our own, because the monitor should test what a partner can do,** with nothing
  more: a refused or expired partner-type key shows up as an alert.
- **A drill before trusting an alert, because an alert can be silent for months.** Only a test
  shows that it reaches someone (Beyer et al. 2018, *The Site Reliability Workbook*, ch. 4).
- **No address in the repository, because the repository is public,** and an address in a public
  file draws spam.

---

## How it was carried out

| Date | What | Who |
|---|---|---|
| 2026-11-25 | The GitHub job switched off: its key came from the shared Appwrite project, which crafdapi stopped accepting. | maintainer |
| 2026-11-28 | The GitHub job and its tests removed (PR #336). | crafdapi session |
| 2026-11-29 | The job's GitHub secret deleted. | maintainer |
| 2026-12-01 | The first clean CRAF'd forecast delivered and loaded; `/health` reports healthy. | views-models, crafdapi |
| 2026-12-07 | All alerts moved to the alerts mailbox; the `/ping` monitor renamed `views-crafdapi - answers`. | maintainer |
| 2026-12-07 | `views-crafdapi - forecast current` created. It turned green at once. | maintainer |
| 2026-12-07 | Drill: keyword broken at 04:42 CET; the alert reached the mailbox at 04:52; keyword restored; the "resolved" email arrived at 05:12. | maintainer |
| 2026-12-07 | Guides updated: `deployment/MONITORING.md`, `deployment/RELEASE_RUNBOOK.md`, launch-list item E2 (PR #356, issue #355). | crafdapi session |
| 2026-12-07 | The old shared-project keys `crafd-caller-read` and `crafdapi-probe` deleted; the dead copy of the second removed from the maintainer's local settings file. | maintainer |

The monitors' settings, how to re-create them, and what to do when each alerts are in
`deployment/MONITORING.md`.

---

## Consequences

- One place to look: the alerts mailbox. Nothing about crafdapi has to be checked on a website.
- A full outage sends two alerts, one from each monitor. That is accepted: it costs one extra email.
- While the maintainer is away, nobody receives crafdapi's alerts. Partners would not hear of a
  problem from VIEWS until he is back. This is the price of decision 3.
- If the mailbox is ever moved, the change is the email of the Better Stack account; nothing in
  crafdapi changes.
- If Better Stack is left, both monitors are re-created elsewhere from `deployment/MONITORING.md`,
  and the reader key stored there is revoked and replaced.
- When the reader key is renewed (once a year), the monitor's header must be updated the same day.

---

## Not decided here

These are open, each tracked:

- **A check of what partners actually receive** (issue #357). `/health` can say healthy while the
  served tables are wrong; views-faoapi served empty tables for 8 weeks that way. The proposal is to
  put a few checks of the served values into `/health`, so the existing monitor sees them. Not
  decided and not built.
- **The response time CRAF'd's partners can expect, and what happens while the maintainer is
  away** (issue #358). It involves outside parties; the maintainer decides.
- **A dated reminder for the monthly delivery.** The old job's reminder on the 22nd is caught by
  neither monitor. Its dates are not set.
- **Drilling `views-crafdapi - answers` by itself** since its rename. An account-wide test the same
  day did reach the mailbox.
- **A second recipient,** once governance names one. Then decision 3 lapses and ADR-032 G3 applies
  again.

---

## Other repositories, as they stood on 2026-12-07

Named for context only. These are not tracked here and may have been changed or replaced since.

- **A platform-wide decision on alerting** across the VIEWS services, written after this record:
  `<repository and ADR number to be added>`. It is to state the shared rules (one mailbox, every
  alert once, monitors for always-on services and heartbeats for batch jobs).
- **views-faoapi, ADR-032** (the same uptime decision as crafdapi's ADR-032), and the change to its
  gate G3: `<ADR number to be added>`. views-faoapi moved its own check of served values into
  `/health` (its issue #764), rather than keeping a GitHub job.
- **views-datafactory, ADR-051** (healthchecks.io for the monthly batch, Better Stack for its status
  page), and its change: `<ADR number to be added>`.
- **views-publicapi:** a daily GitHub check reporting to a Better Stack heartbeat, a different
  choice from decision 7 here, left to the platform-wide decision.
- **The record of the work of 6–7 December:** views-publicapi
  `reports/2026-12-07_alerts_one_mailbox_report.md`, and the proposal "Alerts across the VIEWS
  services" (Claude Docs).
