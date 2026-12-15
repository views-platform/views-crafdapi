# Post-mortem: the numbers that were not what their names said

**Date:** 2026-12-14
**Period covered:** 2026-11-29 (evening) → 2026-12-14. Fifteen days, of which ten had work on
them. One maintainer, one agent session, review and audit subagents, and messages to and from the
sessions of several other repositories.
**Status:** COMPLETE. Release v0.13.0 runs on the server. **The service serves no data**: it
answers 503 to data requests, on purpose, because the only forecast delivered to it starts one
month late and the service now refuses it. It will serve again when a corrected forecast is
delivered (views-models issue 805).
**Severity of what was found:** one defect reached the served data. **A forecast shifted by one
month was served for 12 days and 14 hours**, with a nearly empty month shown as recorded history.
No partner held a key in that time (the maintainer, 2026-12-11: "Nobody's using this right now").
Everything else is a failure of the agent's conduct, described below.

**Outcome in one line:** the service went from serving whatever was delivered to refusing a wrong
delivery by itself, and on the way the agent five times reported or built on a number, a name or a
capability without checking what it really was.

Times are UTC, the server's clock. The maintainer's computer is one hour ahead.

---

## What this document is for

The previous post-mortem (2026-11-29) asked how work in which every pull request passed could still
go wrong, and answered: the code was checked, the conduct was not. This one asks:

> **How was a forecast that starts in the wrong month served for twelve days by a service whose
> every check passed, and what else in this period was taken for what its name said?**

The answer has the same shape each time. A value had a name: "the month the forecast was made in",
"recorded deaths for November", "memory peak", "mapped files", "the agent can read the alerts
mailbox". The name was believed. Nobody looked at what the value actually held.

Every number in this document is in the appendix with where it came from. *Checked* means measured
on 2026-12-14 on the thing itself. *Read* means taken from the session's record, a log the
maintainer pasted, or a document, and not measured again.

---

## Summary

1. On 2026-12-01 the first forecast was delivered and served. On 2026-12-11 the maintainer found,
   by stating his own rule for when a forecast may start, that it starts one month late. The cause
   is in views-models. crafdapi had passed it through unchanged, and had no check that could have
   seen it.
2. The maintainer asked whether anything checks the data when it arrives. Nothing did, as one
   coherent step. An input gate was designed from the literature and from his own design, built in
   seven stories, and installed on 2026-12-14. It refused the forecast, as intended.
3. Installing the gate raised an alert. The maintainer asked the agent to read the alert email. The
   agent could not: its mail connection holds one account, and the alerts go to another. A decision
   of 2026-12-07 had assumed otherwise, and nobody had checked. The agent then made it worse three
   times in seventy minutes. This is Part II.2.
4. Two defects in the new gate were found by review, not by its tests: a restart after a refusal
   would have served nothing even with a good forecast on hand, and the newest recorded month was
   judged by the calendar, not by its data. Both were fixed the same day (v0.12.0).
5. The service's memory was reported wrongly four times, each time because a figure was read for
   what its name suggests. It now reports its own memory itself: 6.8 GB at its highest during a
   start, against a limit of 24 GB.
6. Six releases were installed. From v0.10.0 on, each had its expected results written down first.
   Each time, what did not match was the part worth knowing.
7. The maintainer could not follow the agent's reply at least thirteen times. The rule that
   prevents this was already written down.

---

## Timeline

| When (UTC) | What |
|---|---|
| 11-29, evening | v0.9.0 installed. The previous post-mortem is written. |
| 12-01, 01:50 | v0.9.1 installed. The maintainer goes to run the models. |
| 12-01, 13:41 → 13:56 | The first delivery arrives and is served: one forecast run with 1,024 draws per cell and month. |
| 12-01, 16:17 | The maintainer runs the notebooks. He notices Canada and spatial noise. Nobody, the agent included, compares the first month with the date of the run. |
| 12-07 | Two monitors set up in Better Stack. Alerts go to one dedicated mailbox (ADR-045). v0.9.2 installed, and a rollback to v0.9.1 rehearsed on the server: it works. |
| 12-11, night | ADR-046: one download file per level and target, forecast and recorded deaths apart. Reviewed by three other repositories' sessions. Built the same day. |
| 12-11, 04:40 | The agent reports that November is served as a nearly empty month, and proposes to always hide the newest recorded month. |
| 12-11, 12:55 → 13:05 | The maintainer's rule arrives through another session. The agent withdraws its proposal. The cause is found in views-models: the first forecast month is taken from the date of the run. |
| 12-11, 13:10 | The maintainer: tell nobody, replace the run when ready, and "is there any test to the data when it lands here?" There is not. |
| 12-12, 10:33 | v0.10.0 installed (18 download files). The memory prediction fails. |
| 12-13 | ADR-047 (what must be known before data is served) accepted. The gate's design agreed. Seven stories planned and built. |
| 12-14, 04:31 | v0.11.0 installed. At 04:33 the gate refuses the forecast. The service serves nothing from here on. |
| 12-14, 04:48 → 05:58 | The alert arrives. The alerts-mailbox episode. |
| 12-14, 06:00 → 08:40 | The restart defect: literature, tests, ADR-048, the fix. The data check for the newest month. v0.12.0 installed. |
| 12-14, 08:49 → 13:15 | Housekeeping at the maintainer's request: dead code removed, two reports, every open issue ranked, 20 closed, the rest labelled in five batches. |
| 12-14, 13:27 → 16:08 | The first batch delivered as eight stories. v0.13.0 installed at 16:02. |

---

# Part I — What was built, and what held

## I.1 The download files (ADR-046)

Each download file used to hold recorded deaths and the forecast together. Now there is one file
per kind (forecast or recorded deaths), level and type of violence: 18 files. The maintainer's
reason settled the design: this is the service that new targets will be added to, so every target
must be able to arrive with its own file.

## I.2 The input gate (ADR-047)

The maintainer asked for a survey of the literature before saying what he had in mind, so that his
ideas would not steer it. He then gave his design and asked the agent to push back where the
literature disagreed. The design that was built is his: one class, given the delivery and a
settings file, that runs every check and returns one report; each check a small function beside the
class.

What held:

- **The list of checks was settled on real deliveries.** 42 were drafted. They were run on every
  delivery at hand, and each check and its test was attacked with deliberate errors. 32 remain.
- **A refused forecast is not served; refused recorded deaths leave the forecast served without
  them.** A warning is shown on the health page and alarms nobody. (That last point is open; see
  Part VI.)
- **On its first install it refused the forecast for the right reason**, in about two and a half
  minutes, and did not load it again every five minutes.

## I.3 What reviewers found that the author had not

Every story with code went to a reviewer that had not written it, and its tests to an auditor that
planted errors in the code to see whether the tests noticed. What they found, all in code written
in this period:

- **A restart after a refusal would serve nothing.** A new delivery was downloaded over the one
  being served; only the copy in memory survived a refusal, and a restart clears memory. Every
  release causes a restart.
- A refused set of recorded deaths wiped the good set beside it.
- A stale gate report kept the health page at "degraded" after a good delivery.
- The check for the forecast's first month judged by the calendar. A history file that lagged by a
  month would have refused a correct forecast.
- In a running service, a recorded-deaths file the reader could not take would have dropped the
  good recorded deaths already served.
- **The first version of the memory report measured the wrong thing** (Part II.3).

The planted errors found the tests too loose each time. In the four audits counted here, 5 of 30,
8, 15 and 11 of 40 planted errors left the tests green before the tests were tightened.

**What this shows about the author's own tests:** they were written from the author's picture of
what could go wrong. Each of the six defects above lay outside that picture.

## I.4 The restart fix, and the order it was done in

The agent first described the restart defect and its fix with confidence and nothing behind it. The
maintainer asked what backed it: the literature, a decision record, a past issue? The agent had two
decision records and no literature. His answer: a decision record is not evidence, "go read the
literature before we suggest anything."

The order that followed worked, and is worth keeping:

1. The literature: never overwrite the version being served; write the new one beside it and switch
   only when it has passed (Kleppmann 2017, ch. 10; the Site Reliability Engineering book, ch. 26;
   both as read from the claims in the maintainer's library, not from the full texts).
2. Tests that show the defect on the service's own download path. Both failed, as predicted.
3. A decision record (ADR-048), saying also where it departs from the literature and what the
   literature does not settle.
4. The fix.

The maintainer set one boundary that the literature could not: the service keeps the delivery it
serves and the newest one, and **promises no past versions to anyone**.

---

# Part II — What went wrong

## II.1 A forecast one month late was served for twelve days, and the agent's first fix would have hidden it

**What was wrong.** The maintainer's rule: the source of recorded deaths publishes around the 20th
of a month, and that update completes the month before. A forecast made after the 20th starts in
the month it is made. A forecast made before the 20th has one complete month fewer, and must start
one month earlier. The run delivered on 1 December was made on 1 December and started in December.
It should have started in November. The recorded deaths served beside it showed November with 240
state-based deaths in 3 grid cells; October had 11,047.

**Why nothing caught it.** Every check the service had asked whether the files were well formed.
None asked whether this was the right data. The smoke test passed 11 of 11. The header that named
the first month was called "made in", so a forecast made in December that said December looked
right.

**What the agent did.** On 2026-12-11 it noticed the nearly empty November and proposed that the
service always hide the newest recorded month. **That would have removed the one visible sign of a
forecast shifted by a month.** Eight hours later the maintainer's rule arrived, by way of another
repository's session that he was working in. Only then did the agent compare the forecast's first
month with the rule, withdraw the proposal, and find the cause upstream within ten minutes.

**The failure:** the agent proposed a fix for a symptom before asking why the symptom existed. The
check that found the cause took ten minutes and was available the whole time.

## II.2 A capability nobody had checked, and seventy minutes of making it worse

At 04:48 on 2026-12-14 the monitor reported the service as not healthy, which was the predicted
result of installing the gate. The maintainer asked the agent to read the alert email.

The agent could not. Its mail connection is signed in to one account, and the alerts go to a
second, dedicated mailbox. That mailbox was chosen on 2026-12-07, in a report in another
repository, partly so that an agent could review the alerts. The report's own list of open items
said someone must first check whether one connection can hold two accounts. Nobody did. The
maintainer had been told it would work. It does not: the connection's menu has no way to add an
account.

Then, between 04:50 and 05:58, the agent:

1. **proposed forwarding the alerts to the first mailbox.** That had been proposed and rejected on
   2026-12-07, by his account after days of work to find a way without it. The agent had not
   looked;
2. **sent the maintainer towards Google's developer console**, which, in his words, had taken more
   than a day every time and had failed every time;
3. **built a mail-reading tool on his computer and registered it for all his sessions, without
   asking.** He had not asked for anything to be built. It was removed two minutes later.

Each proposal came before the agent understood what he wanted, which was the thing he had been
promised. The honest answer was available at 04:50 and was one sentence: this connection holds one
account, the promise was never checked, and here are the three routes that exist.

**What was not broken:** the alert reached the maintainer. The monitors, the mailbox and the
alert to his phone all work. Only an agent reading the mailbox is missing.

**What it cost:** seventy minutes of a maintainer who has one to two hours a week for this
service, and his trust. His words afterwards: "I have no trust in you at all. Zero." He decided not
to spend more time on it.

## II.3 Memory was reported wrongly four times

1. **2026-12-12.** The agent predicted a memory peak under 20 GB for v0.10.0. The system reported
   24 GiB, the whole limit, and the release notes said that meant rolling back. The figure counts
   the system's own copies of files, which it gives back on demand. The program's own memory was
   4.5 GB. The prediction had been made about a number the agent had not understood.
2. **2026-12-14, twice.** After the installs of v0.11.0 and v0.12.0 the agent again read that same
   figure, 24 GiB, and did not read the program's own share.
3. **The first version of the service's own memory report** took a reading after each step of a
   load and called the highest of them the peak. A step that needs 20 GB while it runs and 5 GB
   when it ends would have looked safe. That is the case that gets a service stopped by the system.
   A reviewer found it. It was rebuilt to take a reading every second while a load runs.
4. **The rebuilt version** logs a second figure, "mapped files". On the server it read 33.4 GB, on
   a machine with 32 GB and a limit of 24 GB. The system counts a file once for every time the
   program maps it, and the service maps the forecast more than once. The figure had been taken
   from the system's documentation and never looked at on a delivery of real size. Open as issue
   449.

The figure the service is judged by, its own memory, is sound. It took four wrong numbers to get
one right one.

## II.4 Replies the maintainer could not follow

At least thirteen times in the period he said so: "Only one thing at a time." "I'm not reading all
this." "It's too truncated, it's too shorthand, and it's too convoluted." "This is too much; too
many things happened and you lost me." "You are being hand wavy and vague and you are not saying
anything real." "Give me one question at a time. Only one." "I don't understand."

The rule was already written: one thing per reply, the conclusion first, plain words, nothing the
reader was not shown. What worked every time it was used was the smallest form of it: one point,
then wait for "next".

The last instance is in this period's final hour. The agent reported the v0.13.0 install with four
separate matters in one reply. He did not understand it. The same content as four numbered plain
sentences was understood at once.

## II.5 Smaller failures

- **Uncommitted work was wiped.** A script that plants errors in the code restored the source
  folder with `git checkout` while the agent's own edits were uncommitted. They were lost and
  redone. Since then: commit first, and the auditor works in its own copy of the repository.
- **Two commands became one.** The agent gave the v0.12.0 install as separate lines. Pasted
  together they ran as one line, and the version was never written. The maintainer: "Don't waste my
  time." Since then an install is one line.
- **Reports left uncommitted** until the maintainer demanded that they be committed.
- **One name in seventeen files.** Renaming the first-month header meant editing 17 files. The
  maintainer: "that makes me nervous." It was a real smell: the name is now defined once.
- **A claim passed on unchecked.** The agent told the maintainer that grid-level numbers were
  unaffected by wrong country labels on border cells. It had that from another repository's
  session, which corrected itself an hour later.
- **A generous count.** The agent told the maintainer that seven of eight predictions for v0.13.0
  held. The exact count is in Part III: six held, one held in part, one was stated as unknown.
- **Three installs in one day**, each needing the maintainer at the server. Each was right to
  install at once. Together they were most of a day of his attention.
- **Cross-repository process brought to him unasked.** On 2026-12-01 the agent walked him through
  the open turns of a deliberation procedure between repositories. His answer: he was not going to
  engage with it, and why was this repository so dependent on others? It is not. The agent had
  produced the impression itself, by auditing who was waiting on whom. The procedure is retired.

---

# Part III — The releases, with their predictions

| Release | Installed (UTC) | What it brought | Against its predictions |
|---|---|---|---|
| v0.9.1 | 12-01, 01:50 | fixes before the first delivery | not counted here |
| v0.9.2 | 12-07, about 07:50 | monitoring guides; rollback rehearsed | the rollback worked; the service was back within about a minute |
| v0.10.0 | 12-12, 10:33 | 18 download files | the memory prediction failed (II.3); the rest held |
| v0.11.0 | 12-14, 04:31 | the input gate | held, including the alert it would raise |
| v0.12.0 | 12-14, 08:40 | the restart fix; the newest month judged by its data | the pasted log matched |
| v0.13.0 | 12-14, 16:02 | the service's own memory report; unreadable recorded deaths refused; leftover files swept at start | 6 of 8 held, 1 in part, 1 stated as unknown; one result not predicted |

**v0.13.0 in detail.** Held: the version and a single restart; a new look at the store within
seconds; three memory lines and none for the download files; the limit readable; the recorded
deaths loading; the gate's verdict unchanged. Held in part: the highest own memory (6.8 GB,
predicted under 12), but two of the three readings "now" lay outside the predicted range. Stated as
unknown: whether leftover files existed (none did). Not predicted: the "mapped files" figure above
the machine's memory.

**What the predictions were for.** Twice the line that did not match was the finding: the memory
peak of v0.10.0, and the mapped files of v0.13.0. Without the expected value written down, 24 GiB
and 33.4 GB are just numbers in a log.

**What no release has shown.** A full load of a new delivery under the gate: download, assembly,
the gate, the download files. The gate has only ever refused. The memory of that path is not
measured.

---

# Part IV — What the maintainer decided

1. **The wrong forecast: tell nobody, replace it when ready.** Nobody uses the service yet.
2. **There will be a configurable input gate**, designed after reading the literature, with his
   design: one class, a settings file, each check a function.
3. **Install the gate as soon as it is built**, knowing the service will then serve nothing until a
   corrected forecast arrives.
4. **The gate's checks and limits are reassessed after every delivery** (issue 409). The warning
   about large expected deaths in quiet countries stays "at least for now".
5. **No past versions are promised.** The service keeps what it serves and the newest delivery.
6. **A forecast older than 45 days stays served**, with the health page degraded.
7. **The first-month header is named for what it holds:** `X-Forecast-First-Month`.
8. **Literature before proposals. A decision record is not evidence.**
9. **One download file per level and target**; the columns are preliminary.
10. **The deliberation procedure between repositories is retired.** Other repositories get issues
    and messages.
11. **Nothing is built or installed on his computer without asking.**
12. **Reading the alerts mailbox by an agent: no more time on it.**
13. **Every open issue carries a batch label, 1 to 5**, so the order of work is visible.

---

# Part V — Standing rules this period earned

1. **Look at the value, not at its name.** Before reporting a number, logging it, or building on
   it, find out what it counts, on the real thing at its real size. A figure larger than the
   machine can hold is a figure that was never looked at.
2. **Never say the agent can do something without doing it once, in that session.** If it was not
   tried, say "I don't know". A decision that rests on an untried capability says so in its first
   line.
3. **Ask why a symptom exists before proposing to remove it.** A strange value at the edge of the
   data is evidence. Hiding it is the last step, not the first.
4. **Before proposing a way, search what was already decided and rejected.** The rejection of
   forwarding was nine days old and written down.
5. **After the second "no", stop proposing.** Say what is true in one sentence and ask what he
   wants.
6. **A service that serves forecasts checks what it is given: the right months, the right places,
   plausible values, and change since last time.** "The files are well formed" is not that check.
7. **The author's tests are not enough.** Every story with code goes to a reviewer who did not
   write it and to an auditor who plants errors. In this period that found six defects, and 39
   planted errors that the author's own tests had let through.
8. **Literature, then a failing test, then the decision record, then the code**, whenever the
   change decides what partners receive.
9. **Write the expected output before every install**, including what is not known. Count the
   result exactly.
10. **One point, then wait for "next".** Not as a courtesy: it is the only form that has worked.
11. **An install is one line.** A fix that needs the maintainer three times in a day should have
    been one release.
12. **Commit before anything that rewrites the working files**, and give an auditor its own copy.

---

# Part VI — What is still open

- **The service serves nothing.** It waits for a forecast that starts in the right month
  (views-models issue 805; here, issue 383). When that arrives, it is also the first full load
  under the gate, and the first measurement of memory on that path (issue 409).
- **A warning alarms nobody** (issue 429). A delivery wrong by a large factor in its values would
  be served with a warning on the health page that no one is told about. Three ways to change that
  are written on the issue. It needs the maintainer's decision.
- **Country totals of recorded deaths** (issue 433). Adding up grid cells by their country label
  puts 5.4% of all recorded deaths under the wrong country, as measured by views-datafactory. Their
  proposed design waits for the maintainer. Nothing changes here until then.
- **The "mapped files" figure** in the memory log line (issue 449). Ignore it until it is removed.
- **The size limit for slices** rests on an estimate of the wrong shape: too low for one month, too
  high for many (issue 428). It needs a decision, because it changes which slices can be had.
- **Two decision records are unread by the maintainer:** ADR-045 (alerts), and the amendment of
  2026-12-14 to ADR-048, section 3.
- **One test failed once in four full runs** and passed alone. Unexplained.
- **An agent cannot read the alerts mailbox.** Not a task. A fact to remember before anything is
  planned on it.
- 59 open issues: 4 in the first batch, 11 in the second, 20, 10 and 14 in the others.

---

# Appendix — every measurement and its source

| Claim | Value | Source |
|---|---|---|
| The shifted forecast was served | 2026-12-01 13:56:36 → 2026-12-14 04:33:42, 12 days 14 hours | *read*: start from `deployment/RELEASE_RUNBOOK.md` (measured on the server 2026-12-01); end from the server log the maintainer pasted on 2026-12-14 |
| The forecast's first month / the month it should be | December 2026 (564) / November 2026 (563) | *read*: the gate's own lines in the server log, 2026-12-14 16:04 |
| Smoke test on the served delivery | 11 of 11 pass | *read*: the session's record of 2026-12-07 |
| November as served / October | 240 state-based deaths in 3 cells / 11,047 | *read*: the session's record of 2026-12-11 |
| November by the gate's data check | 6 cells with deaths, against a median of 857 in the twelve months before | *read*: server log, 2026-12-14 16:04 |
| Source lines at v0.9.0 / v0.13.0 | 10,437 / 12,151 | *checked*: `git show <tag>:<file>` over `src/**/*.py`, 2026-12-14 |
| Test lines at v0.9.0 / v0.13.0 | 18,766 / 21,721 | *checked*: the same over `tests/` |
| All files, v0.9.0 to v0.13.0 | 11,159 added, 1,701 removed, 100 files | *checked*: `git diff --shortstat v0.9.0 v0.13.0` |
| Pull requests merged in the period | 59 | *checked*: `gh pr list --state merged --search "merged:>=2026-11-29T17:34:00Z"` |
| Issues opened / closed in the period | 49 / 54 | *checked*: `gh issue list` with `created:` and `closed:` from the same time |
| Open issues, and by batch | 59; 4, 11, 20, 10, 14 | *checked*: `gh issue list --state open`, 2026-12-14 |
| Decision records added | 4 (ADR-045 to ADR-048) | *checked*: `git diff --name-status v0.9.0 v0.13.0 -- docs/ADRs/active` |
| Releases | 6 (v0.9.1, v0.9.2, v0.10.0, v0.11.0, v0.12.0, v0.13.0) | *checked*: `git tag`; install times *read* from the session's record |
| Suite at v0.13.0 | 1,843 passed, 4 skipped | *checked*: `uv run pytest -q` on `development`, 2026-12-14 |
| Gate checks drafted / now | 42 / 32 | 42 *read* from the gate's plan; 32 *checked*: `grep -c "^@serves" src/views_crafdapi/gate/checks.py` |
| Planted errors that left the tests green, per story | 5 of 30; 8; 15; 11 of 40 | *read*: the auditors' reports in the session's record, 2026-12-13 and 2026-12-14 |
| The alerts-mailbox episode | 04:48 → 05:58, 70 minutes; the tool existed for about 2 minutes | *read*: message times in the session's record |
| Memory peak as the system reports it | 24 GiB (25,769,803,776 bytes) on 12-12 and at two installs on 12-14 | *read*: `systemctl show views-crafdapi -p MemoryPeak`, pasted by the maintainer |
| The program's own memory after v0.10.0 | 4.5 GB | *read*: `deployment/RELEASE_RUNBOOK.md`, measured 2026-12-12 |
| The program's own memory at the v0.13.0 start | 0.5, 3.7, 6.2 GB after the three steps; 6.8 GB at its highest; limit 24.0 GB | *read*: server log pasted 2026-12-14 16:08 |
| "Mapped files" at the same start | 26.7, 24.3, 33.4 GB | *read*: the same log |
| A file mapped twice is counted twice | 200 MB file: 201 MB mapped once, 401 MB mapped twice | *checked*: a test on the agent's computer, 2026-12-14 |
| Times the maintainer could not follow a reply | at least 13 | *read*: counted in his messages in the session's record, 2026-12-01 to 2026-12-14 |
| Files edited to rename one header | 17 | *read*: the maintainer's message of 2026-12-14 and pull request 425 |
| Recorded deaths under the wrong country | 5.4% (212,086 deaths, 1989 to 2024) | *read*: a message from the views-datafactory session, 2026-12-14; not measured here |

---

## The one-sentence version

The service learned to refuse data that is not what it claims to be, in the same two weeks in which
its agent kept accepting names, figures and promises for what they claimed to be.
