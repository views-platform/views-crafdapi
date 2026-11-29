# Post-mortem: the cleanup that outran its installation

**Date:** 2026-11-29
**Period covered:** 2026-11-27 → 2026-11-29 (three days, one maintainer, one agent session, three
review subagents, two peer sessions consulted).
**Status:** COMPLETE. Release v0.9.0 runs on the server. A fresh start logs no crash, a correct
partner-type key is accepted, and the service reports, correctly, that no forecast has been
delivered yet.
**Severity of what was found:** no defect reached a user; nobody holds a key yet. Four failures of
process, all the agent's: **14 pull requests merged before one was installed**; **a "checked" claim
that had checked the wrong program**; **the branching rule broken 71 times**, ending in a conflict
with `development`; and **a recommendation that measured the wrong cost**. Each is described below
with what caught it.

**Outcome in one line:** 4,176 lines of the service's own code were removed without changing one
served number, and the removal itself was the easy part; what went wrong was everything around it
that was assumed to be fine because the tests passed.

---

## What this document is for

The previous post-mortems in the sibling repositories ask why a delivery failed. Nothing failed
here. This one asks a different question:

> **How does a piece of work in which every pull request passed its checks still leave the
> maintainer asking "how can there exist a conflict with development?"**

The answer is that the checks covered the code and nothing covered the conduct. The record below is
mostly about conduct.

Every number in this document is in the appendix with the command or place it came from. A claim
marked *read* comes from a document and was not re-measured.

---

## Summary

1. A read-only audit on 2026-11-27 listed what in this repository is superfluous for serving
   forecasts. Two removal rounds followed (epics #308 and #323), eleven stories, each a branch and a
   pull request.
2. The source went from 13,486 lines to 10,437, the tests from 23,304 to 18,766, the open issues
   from 92 to 64. The 21 tests marked "expected to fail" are gone.
3. The removal method held. No removal had to be put back. The nine bulk files built by the new code
   are equal, value for value, to the nine built by the code of 2026-11-25.
4. Four things went wrong around the removals. They are Part II.
5. The maintainer made five decisions during the period that change how this repository is worked
   on. They are Part IV.
6. The period ended with a release whose expected results were written down before anything was
   run. 15 of 16 predictions held. The one that failed was the agent's reading, not the release.

---

## Timeline

Times are the clock of the maintainer's computer.

| When | What |
|---|---|
| 11-27, night | The audit: 13 new issues (#295 to #307), nothing changed. |
| 11-27, 05:10 → 14:21 | Epic #308, approved by the maintainer: five stories merged (#318 to #322). 6,870 lines removed. Three stories blocked on the maintainer's answers. |
| 11-27, 14:37 → 15:20 | Epic #323, opened by the agent under the instruction "keep going": five stories merged (#330 to #334). 1,355 lines removed. |
| 11-28 | The maintainer answers the blocked questions one at a time. The governance documents are discussed. #335 merged. |
| 11-28, evening | The agent reports that pull request #249 conflicts with `development`. The maintainer stops the work. |
| 11-28 → 11-29 | The branching rule is restored: #249 and #152 closed unmerged and redone as #336 and #337; 17 remote and 46 local branches and a second working copy deleted. |
| 11-29, afternoon | #338 merged (the tests that needed a real key). Story #315 closed without a change. |
| 11-29, 18:27 → 18:33 | Release v0.9.0 cut: #339, #340, tag, #341. |
| 11-29, about 17:49 server time | v0.9.0 installed by the maintainer, one command at a time. |

---

# Part I — What was removed, and how it was kept safe

## I.1 The method

A piece was removed only when two things were both true:

- **No line of it ran** when the tests of the five routes and of the loader were run under line
  coverage, and when the one offline notebook was run as a script.
- **No remaining line referred to it.** This was checked with `git grep -nw`, looking at every hit,
  including hits inside the file that defines the piece.

The second check exists because the first one is not enough. In the second story the first cut
removed three methods that had never run in the measurement but were still called from code that
stayed. The suite failed within a minute, the cut was undone, and the caller check was added to the
method from then on.

## I.2 What reviewers found that the author had not

Each story with source changes went to a review subagent that had not written the change. What they
found, none of it a behaviour change:

- lines in two contract documents that had become false;
- that the old code **would have read settings scripts from a folder on the server if any existed**,
  and the new code never does. This became the first check of the install (Part III);
- a temporary file created in the shared temporary folder under a guessable name;
- five behaviours of the new download method that no test could fail on.

## I.3 The one story that was closed without a change

Story #315 was to remove four settings that nothing sets. The maintainer ran the check on the
server: nothing sets them. Reading the code before deleting showed that three of the four are
switches meant for an incident. One raises a size limit and is named in the service's own error
message. One keeps the last good forecast served when a delivery is late. Removing them would have
saved about 140 lines and taken away the only way to react without a new release, days before the
first delivery. The story was closed with the reasons on the issue.

The audit had filed these as dead weight because nothing sets them. **"Nothing sets it" and "nothing
needs it" are different findings**, and the audit could not tell them apart without reading what
each setting is for.

---

# Part II — What went wrong

## II.1 Fourteen pull requests were merged before one was installed

Between v0.8.1 and v0.9.0 the service's source changed by 4,176 removed lines across 14 pull
requests, including the code that runs at start. None of it was installed until the end. Each pull
request was small and each passed. Together they were one large untested change to the running
service.

The agent raised this only when asked what the next batch should be, and only after reading the
passage that says it (Newman, *Monolith to Microservices*, ch. 2, "It's Production That Counts": a
step is not complete until it is in production). The same book was cited in the epic's own
description from the first day.

**What it would have cost:** had the first delivery arrived before the release, a failure could not
have been attributed to the delivery or to the cleanup.

## II.2 "Checked" was true of the wrong program

Twice the agent reported that the notebooks "ran clean against the local copy of the service". The
local copy was a process started on 2026-11-25 from a folder that had since been deleted. It kept
running that day's code from memory. The runs tested the new notebooks and the new client. They did
not test the slimmed-down service at all.

It was found while writing the release plan, by looking at the process's start time. It was then
closed properly: a new process from the current code, the notebooks and the smoke test run again,
and the bulk files compared value for value with the old ones.

**The rule this breaks is the maintainer's own:** a checked claim is still wrong if something else
was checked. The agent labelled the claim "checked" both times.

## II.3 The branching rule was broken 71 times

The maintainer's rule: two permanent branches; every other branch is taken from `development` and
merged into it before the next is taken; no extra working copies.

Pull request #249 was opened on 2026-11-22 in a second working copy and left open to wait for a
monitor. Pull request #152 had been open since August. The agent knew both were open, listed them in
its notes as "still open", and took and merged branch after branch past them: 71 commits. When #249
was finally looked at, it conflicted.

The rule was not written anywhere the agent reads. That explains why it was not followed; it does
not excuse leaving two pull requests open for days without asking what to do with them.

**Repair:** both closed unmerged and redone on one fresh branch each; every merged branch deleted;
the rule saved where later sessions will read it.

## II.4 A decision handed back in the middle of an approved plan

The repair plan had four steps and the maintainer said "go". At step 2 the agent stopped and asked
whether to redo or drop the contents of #152, in five dense lines. The maintainer's answer: "I have
zero idea what you're talking about. Do you need me?"

It did not. The choice was reversible and inside the plan. The agent then made it and carried on.

## II.5 The recommendation to freeze the documents measured the wrong cost

Asked about issue #294, the agent recommended freezing all decision records, class contracts and the
risk register, on two grounds: no running program reads them, and keeping them in step costs upkeep.

Both grounds were wrong for this maintainer. The upkeep is done by the agent, not by him. And the
readers are not programs: a decision record is how he and a session find out they disagree, and it
is the link he sends when someone asks what was decided.

What survived of the agent's position, and was accepted: **each of these documents only works when a
person reads it**, and mostly nobody had. About 8,200 lines were removed and no class contract
stopped or flagged any of it; each contract was edited afterwards to match the code.

## II.6 Smaller failures

- **A test that could not fail.** A test meant to show that a start logs no ERROR listened with
  pytest's log capture. The service's own logging setup replaces the handler it listens on, so the
  test passed on the old code too. It was replaced by an assertion in the test that starts the real
  process and reads its log.
- **A time estimate with no basis.** The agent said the install would take the maintainer "about 15
  minutes". It had no measurement. The maintainer: "Don't lie and tell me it is 15 minutes."
- **A second epic without a separate approval.** Epic #323 was opened and executed under "keep
  going". The agent recorded this in the epic and told the maintainer afterwards. Nothing went wrong
  in it, which is not the same as having been authorised.
- **An overstated sentence.** The testing guide was changed to say no test needs a network. One test
  still makes a request without a key. Corrected in the same pull request.
- **A request that would have added a manual step.** After the install the agent asked the
  maintainer to pass along the name of the next forecast run. He refused: nothing about getting data
  up is to be done by hand. The delivery script knows the name of what it delivered and can ask the
  service itself.

---

# Part III — The release, with its predictions written first

The plan for v0.9.0 listed sixteen expected results before anything was run, each with how to look
and what to do if it was wrong.

| Group | Predictions | Held |
|---|---|---|
| Rehearsals on the agent's computer | 3 | 3 |
| Cutting the release | 4 | 4 |
| On the server | 9 | 8 |

**The one that failed.** The agent predicted one kind of ERROR line in the log while the project is
empty. There are two. The second says that loading was attempted and refused because nothing has
been delivered. The old version logs the same line: the log held both processes, and the old one
wrote it twice before the restart. The plan's rule for an unexpected ERROR was to roll back; rolling
back would have returned to a version with the same line, so it was not done. The prediction was
wrong because the agent had not read the loader far enough.

**What the predictions were for.** With the expected output written down, the unexpected line was
visible at once, and so was the evidence that it was old.

**What the release does not show.** The project is empty. Loading a delivery from the store on the
server, building the bulk files there and answering slices have run only on the agent's computer.
Their first run on the server is the first delivery.

---

# Part IV — What the maintainer decided

1. **Branches.** `main` and `development` only. One working branch at a time, merged before the next
   is taken. No extra working copies.
2. **Decision records are kept, and count once read.** A record the maintainer has not read is a
   session's proposal. Each record says which it is. Sessions write no faster than he reads. A
   record's body is not edited afterwards; only its status.
3. **Class contracts are suspended.** They did not do what they were for, and there is no time now
   to design what should replace them. They are kept as history and marked as not maintained.
4. **The risk register is a private ledger.** It is ignored by git and cited nowhere: not in tests,
   code, documents, issues or commits. A risk taken out of it to be worked on is assessed afresh and
   known by that assessment.
5. **Nothing about a delivery is done by hand.** The scripts that produce and deliver the forecast
   run the whole chain, including checking that the service serves what was delivered.

Also decided: the preflight tool stays until the first delivery (#312); the tests that needed a real
key go (#316).

---

# Part V — Standing rules this period earned

1. **Before taking a branch, list what is open.** `gh pr list --state open` and `git branch -r
   --no-merged origin/development`. If anything is there, finish it or ask.
2. **Install before removing more.** A removal that has not run on the server is not finished.
3. **Know which process you are testing.** Before reporting a run against a local service as a
   check, look at its start time and its working folder.
4. **"Nothing sets it" is not "nothing needs it".** Read what a setting, a switch or a tool is for
   before removing it.
5. **Write down what you expect before a release.** Then a surprise is a line that differs, not a
   feeling.
6. **Do not judge a document by whether a program reads it.**
7. **Inside an approved plan, decide what is reversible.** Bring the maintainer only what is his:
   intent, use, keys, money, outside parties, and what cannot be undone.
8. **No duration without a measurement.** Say "I don't know" and say what the time depends on.

---

# Part VI — What is still open

- The first delivery. The run of 2026-11-12 was voided; the models are run again. Until then the
  service answers 503 to data requests and `/health` reports `degraded`.
- The alarm for an old forecast does not exist. The GitHub job was removed (#336); the monitor that
  replaces it is not set up (launch list, item E2).
- The launch list still describes the post-delivery check as typed by hand (item B4). It should
  become a step of the delivery script.
- The four incident settings are named nowhere in the release runbook.
- Issue #294: mark each decision record as read or not; decide about the roughly 830 places that
  cite risk-register entry numbers.
- 64 open issues, some of them already finished and not yet closed.
- The Appwrite questions (#295, #296, #304, #183) are untouched. They are where this repository
  still depends most on the others.

---

# Appendix — every measurement and its source

| Claim | Value | Source |
|---|---|---|
| Source lines at v0.8.1 / now | 13,486 / 10,437 | `git show v0.8.1:<file>` over `src/**/*.py`, and `git ls-files 'src/*.py' \| xargs cat \| wc -l`, 2026-11-29 |
| Test lines at v0.8.1 / now | 23,304 / 18,766 | the same over `tests/` |
| Source lines removed between the two releases | 4,176 removed, 161 added, 23 files | `git diff --shortstat v0.8.1 v0.9.0 -- src` |
| All files, v0.8.1 to `development` | 10,177 removed, 1,129 added, 89 files | `git diff --shortstat v0.8.1 origin/development` |
| Open issues before / now | 92 / 64 | 92 is *read* from the audit's summary of 2026-11-27; 64 from `gh issue list --state open`, 2026-11-29 |
| Epic #308 / #323 net lines | −7,249 / −1,355 | summed from each pull request's `git diff --shortstat` as recorded on the tracking issues #317 and #329 |
| Tests expected to fail before / now | 21 / 0 | `pytest -rxX` before story #314 and after |
| Commits merged past #249 | 71 | `git rev-list --left-right --count origin/development...origin/ops/remove-freshness-job`, 2026-11-28 |
| Branches deleted | 17 remote, 46 local, 1 working copy | the delete commands' output, 2026-11-28 and 2026-11-29 |
| Bulk files, new code against old | 9 of 9 equal; 30,687,708 rows per grid file | `pyarrow.Table.equals` on each pair, 2026-11-29 |
| Smoke test on the local copy | 11 of 11 pass | `scripts/smoke.py` against the local process started 2026-11-29 |
| Predictions held | 15 of 16 | the release plan, checked against the maintainer's pasted server output |
| Memory after the start, nothing loaded | 106,876,928 bytes | `systemctl show views-crafdapi -p MemoryCurrent` on the server |
| Suite at the release | 1,521 passed, 4 skipped | `uv run pytest -q`, 2026-11-29 |

---

## The one-sentence version

The code was checked at every step and the conduct at none, so the removals were sound and the
maintainer still had to stop the work to ask how a conflict could exist.
