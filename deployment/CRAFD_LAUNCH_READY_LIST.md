# Ready list: launching crafdapi for CRAF'd's partners

*For the maintainer. What must be true before the first partner key is handed out (#257). It
follows the definition of done agreed on 2026-11-25. Each item says when it can be done, who
does it, how to check it, and its status on the date shown. Re-check an item before ticking it.*

## After the models have run: what happens here, and how to see it

Nothing has to be done in this repository or on the server. This is what to expect.

1. **Within five minutes of the delivery, the service finds it** and starts loading. It checks
   CRAF'd's Appwrite project every five minutes by itself.
2. **Then it needs time before data is served.** With 1,024 draws: about 16 minutes (measured on
   the server for the first delivery, 2026-12-01: found 13:41:00, served 13:56:36). Until it is
   ready, every data request answers `503`. That is expected, not a fault.
3. **To watch it,** on the server:
   ```bash
   sudo journalctl -u views-crafdapi -f | grep "loader:"
   ```
   The line `loader: forecast ... and history ... are served` means it is ready. Ctrl-C stops the
   watching, not the service.
4. **To see whether data can be fetched,** from any computer, with our reader key
   (`partner-views-...`, in Bitwarden) in the variable `CRAFD_KEY`:
   ```bash
   curl -s -H "X-API-Key: $CRAFD_KEY" https://crafdapi.viewsforecasting.org/health
   ```
   It should show `"status":"healthy"` and the delivered run's name in `served_run`. Then, in a
   checkout of this repository, with the run's name and its number of draws:
   ```bash
   uv run python scripts/smoke.py --expect-run RUN_NAME --expect-draws 1024
   ```
   It should end with `ALL PASS`.
5. **Then look at the data:** notebook `01_quickstart.ipynb`, from another computer.
6. **If the log shows `metadata search raised ValidationError`,** the cause is described in issue
   349, and it is not the delivery's fault.

After that, the rest of this list (rows B4 onwards) leads to the partners getting their keys.

**The rule:** CRAF'd runs from its own server (159.69.0.79) and reads only the `crafdapi` Appwrite
project (`6af4d7fa00255ed9cc67`). Anything of CRAF'd's elsewhere (the shared project, the FAO
server) is an error to remove, never a fallback.

**Why a written list:** "You might not think you need to maintain a ready list if you are a solo
SA or the only person on the project. The opposite is true" (Limoncelli et al. 2017, *The
Practice of System and Network Administration*, ch. 19). "The first release is usually the one
that carries the highest risk; it needs careful planning" (Humble and Farley 2010, *Continuous
Delivery*, ch. 10).

**Who:** **S** = Simon (needs logins or a decision). **C** = the crafdapi session. **PC / PP / VM**
= the views-pipeline-core, views-postprocessing, views-models sessions.

**When:** **now**, **after A** (the forecast is delivered), **after B1** (the new version is on the
server), **before keys** (before the first partner key goes out).

**Status (2026-12-07):** *done*, *partly*, *not done*, or *unknown*.

**Where it stands on 2026-12-07.** The first clean forecast was delivered on 2026-12-01 and is
served; both alarms exist and the forecast alarm was tested. What remains before the first partner
key (E4): only the recovery section tried once (D2, tracked in issue #367). B4, B5, B6, C2, D1 and
E5 were done on 2026-12-07.

## The keys (in the `crafdapi` project, created by S on 2026-11-25)

| Console name | Scopes | Used by |
|---|---|---|
| `server-2026-11` | `files.read`, `rows.read` | the service itself (`.env.crafdapi-server-key`, ADR-044) |
| `publisher-2026-11` | `tables.read`, `tables.write`, `rows.read`, `rows.write`, `buckets.read`, `files.read`, `files.write` | the delivery (views-postprocessing) |
| `partner-views-2026-11` | `buckets.read`, `files.read`, `rows.read` | us: the smoke test, the notebooks, the forecast-health monitor |
| two external partners' keys | same | the first two partner organisations (which ones: Bitwarden only; this repository is public, `PARTNER_KEYS.md`) |

All five expire in November 2027 (one year). The holder of the old `crafd-caller-read` gets a sixth key at E4, created then by the same procedure. Renewal of all of them is item E5.

## A. The forecast reaches the `crafdapi` project

| # | What must be true | When | Who | How to check | Status |
|---|---|---|---|---|---|
| A1 | The `crafd` table in `file_metadata` and the bucket `crafd_bucket` exist in the `crafdapi` project with every declared column. | — | C, S typed the key | a read-only listing with `publisher-2026-11` | done (2026-11-25: 13 of 13 columns, 3 indexes, 0 rows, bucket exists) |
| A2 | views-pipeline-core moves the delivery's calls to the new Appwrite API (#603, #604) and releases. | now | PC | the release exists | done: views-pipeline-core 3.6.0 released; #603 and #604 closed (checked 2026-11-29) |
| A3 | views-postprocessing writes into the `crafdapi` project with `publisher-2026-11` (#327). | after A2 | PP | its tests and a dry run | done: views-postprocessing 1.5.0 released; #327 closed 2026-11-27 (checked 2026-11-29; its dry run was not checked from here) |
| A4 | views-models delivers a new `chrome_box` run (1,024 draws) into the `crafdapi` project (the run of 2026-11-12 was voided on the maintainer's decision; the models are run again and the new run's name is not known yet), together with the recorded deaths built at delivery from views-datafactory ≥ 1.18.1, and re-arms `deliveries/un_crafd.py` (#721). | after A3 | VM | a forecast manifest row and a `historical` row in `crafd` | done 2026-12-01: `chrome_box_forecasting_20261201_044415`, 1,024 draws, with its recorded deaths (views-models, read); the service reports it as `served_run` (checked) |

## B. The new version serves it

| # | What must be true | When | Who | How to check | Status |
|---|---|---|---|---|---|
| B0 | The holder of `crafd-caller-read` (see Bitwarden) knows it stops working at B1, when the service starts accepting only `crafdapi` keys, and that their new key comes with E4, once the data is proved (from B1 until then they have no access). | before B1 | S, C drafts the message | they have been told | done 2026-11-25: S says nobody uses it, so no one to tell |
| B1 | The four stories this release needs are merged (#262 data checks, #263 old key removed, #264 notebooks, #265 served-vs-delivered check). Then the release is cut (`RELEASE_RUNBOOK.md` section 0) and installed (section 1, including the unit-file step and the settings-file step, so the server's settings name the `crafdapi` project and hold no key: the section's key-line count must print `0`). It answers 503 until A4, so section 1's smoke test fails until then: that is expected and is no reason to roll back; check only `/version` now, and run the smoke test at B4. | after the four merges and B0 | C cuts, S on the server | `/version` names the new tag | done: v0.8.0 installed 2026-11-25 (key-line count 0; the new unit file installed); v0.9.0 installed 2026-11-29; the newest release is the one to check with `/version` |
| B2 | The server key `server-2026-11` is installed (section 5). Its two scopes are proven only after A4, by B3's log lines (the row listing names the manifest; a file downloads): before a delivery, "nothing delivered" and "a missing scope" look the same in the log. | with B1 | S on the server, C guides | proven at B3 | done 2026-12-01: both scopes proven by the first load: the listing found the delivery (`rows.read`) and its files were downloaded (`files.read`), because the run is served (checked) |
| B3 | Within 5 minutes of A4 the service notices the delivery (it checks every 5 minutes) and then loads it by itself, which also proves B2's key. Loading and building the bulk files took about 16 minutes at 1,024 draws (measured on the server, 2026-12-01). | after A4 | — | the log names the manifest and a downloaded file | done 2026-12-01: the service found and loaded the delivery by itself; delivered about 13:45 UTC, served when checked at about 16:20 UTC. The exact time it took was not read from the server log (B6) |
| B4 | The smoke test passes with `partner-views-2026-11`: `--expect-tag vX.Y.Z --expect-run RUN_ID --expect-draws 1024`, where `RUN_ID` is the name of the run delivered in A4 (it also checks months, summaries and totals adding up across levels). | after B3 | C, S on the server | `ALL PASS` | done 2026-12-07: `ALL PASS`, 11 of 11, run from the maintainer's computer against the live service with `partner-views-2026-11`, `--expect-tag v0.9.1 --expect-run chrome_box_forecasting_20261201_044415 --expect-draws 1024` (checked) |
| B5 | Served summaries match the delivered draws: `scripts/check_served_against_delivered.py` on a few delivered shards. | after B3 | C, S on the server | `ALL MATCH` | done 2026-12-07: `ALL MATCH` on 9 shards (first, middle and last forecast month for sb, ns and os); largest relative gap 1.0e-07, draws equal. Run from the maintainer's computer against the live service, on the delivery's files staged in views-models, which match the delivery's manifest checksums 108 of 108 (checked) |
| B6 | The first load is timed and its peak memory recorded (#180); a bulk download and slices timed (#228). | after B3 | C | the service log; `systemctl status` | done 2026-12-07, from the server's log: the first delivery was found at 13:41:00 on 2026-12-01 and served at 13:56:36 (about 16 minutes); the service's memory peaked at 16.6 GB of its 24 GB limit. A bulk download and slices were timed by the smoke test (a repeat forecast slice 1.2 s); #228 stays open for a fuller measurement |
| B6a | The server has room for the delivery: at 1,024 draws the prepared data took 27 GB on the maintainer's computer (2026-11-29), plus about 3 GB of downloaded files. | before A4 | S | `df -h /home/views-crafdapi-deploy` shows at least 40 GB free | done 2026-11-29: 214 GB free of 225 GB |
| B7 | The memory cap fits the dedicated server. | — | — | `MemoryMax` in the unit file | done (24 GB of 32) |

## C. It is right, seen from another machine

| # | What must be true | When | Who | How to check | Status |
|---|---|---|---|---|---|
| C1 | From another machine, notebooks 01 and 02 run against the live service with `partner-views-2026-11` and `CRAFD_EXPECTED_RUN` / `CRAFD_EXPECTED_DRAWS` set: every check in section 4 of 01 passes, and the maps in 02 (world, Nigeria, Ukraine) look right. | after B4 | S | the notebooks' own output | done 2026-12-01: the maintainer ran the notebooks against the live service from his own computer, with the reader key; maps and checks seen (screenshots) |
| C2 | The executed notebooks are stored with their outputs and released as the next PATCH version. | after C1 | C | the notebooks on GitHub show outputs | done 2026-12-07: notebooks 01 and 02 stored with their outputs and released in v0.9.2 |

## D. It can be put back

| # | What must be true | When | Who | How to check | Status |
|---|---|---|---|---|---|
| D1 | A rollback tried once between two releases that both read the `crafdapi` project: from C2's release back to B1's, and forward again. Rolling back to v0.7.0 is not a valid test: it reads the old shared project. | after C2, before keys | S on the server, C guides | `/version` names each tag; the smoke test passes on each | done 2026-12-07: v0.9.2 installed, rolled back to v0.9.1 and forward to v0.9.2 again; each time `/version` named the tag, the forecast was served again within about a minute, and the smoke test passed (`ALL PASS`) on v0.9.1 and v0.9.2 |
| D2 | Recovery is written down and tried once: what is lost if the server dies (no forecast data; it lives in Appwrite), how long a rebuild or a restore from the Hetzner backup takes. | before keys | C writes, S tries the restore | a short section in the runbook | written 2026-11-30 (`RELEASE_RUNBOOK.md`, section 6); not yet tried, kept as issue #367 (the maintainer, 2026-12-07: no capacity today); whether Hetzner backups are on is not known |

## E. Partners, monitors, and removing the old

E8 comes only after B0 and E2–E7; E4 only after B4, B5, C1, D1, D2, E2, E5 and E6 (B6's timings may follow the keys).

| # | What must be true | When | Who | How to check | Status |
|---|---|---|---|---|---|
| E2 | Better Stack: `views-crafdapi - answers` (the `/ping` monitor, renamed 2026-12-07) and `views-crafdapi - forecast current` (created with `partner-views-2026-11`) both alert the alerts mailbox, and a test alert was received (`deployment/MONITORING.md`). Check by hand that no monitor still sends an old key. | after B4 | S | alert emails received | done 2026-12-07: `forecast current` created and drilled (alert 04:52 CET, resolved 05:12); the account-wide test of the same day reached the alerts mailbox; the monitor list holds no other crafdapi monitor with a key |
| E3 | The old GitHub freshness job is switched off at B1 (from then on its shared-project key is refused, so it would raise a false alarm every day): disable the workflow in GitHub Actions. The job's file was removed on 2026-11-28 (ahead of E2, on S's yes; it was already off). Its repository secret `APPWRITE_DATASTORE_API_KEY` is still to be deleted. | at B1 | S | no job and no secret | done: job removed 2026-11-28; secret deleted 2026-11-29 |
| E4 | The partners, and the holder from B0, receive their keys by the written procedure (`deployment/PARTNER_KEYS.md`), only after the data is proved with our own key and it can be put back. | after B4, B5, C1, D1, D2, E2, E5 and E6 | S sends, C prepares | their first successful request | not done |
| E5 | A dated reminder to renew every key in the table, and the sixth from E4, before they expire, with a named owner. | before keys | S | the reminder exists | done 2026-12-07: an event on 2027-10-15 in the maintainer's calendar, with an email and a pop-up a week before; it names each key, how to renew it, and that the forecast monitor's header must be updated the same day. Owner: the maintainer. It sits outside the alerts mailbox, by the maintainer's choice |
| E6 | crafdapi stopped on the FAO server; its old deploy key removed on GitHub. | now | S, C guides | `curl --resolve crafdapi.viewsforecasting.org:443:46.224.231.85 https://crafdapi.viewsforecasting.org/ping` must not answer 200 | done 2026-11-25: it answers 502; the old deploy key is deleted |
| E7 | The registry records which project each container is in (views-appwrite #201), so the two `crafd_bucket`s can be told apart. | before E8 | the views-appwrite session | the registry edition | not done |
| E8 | After one day served from the `crafdapi` project, and only after B0 and E2–E7: the old `crafd_bucket` and its collection deleted from the shared project; `crafd-caller-read` and `crafdapi-probe` revoked, and `crafdapi-probe` removed from the server's `.env.crafdapi` (if still there) and from the local `.env`; crafdapi's cache on the FAO server deleted. | a day after B4, and after B0, E2–E7 | S, C guides | the shared project holds nothing of CRAF'd's | partly: `crafd-caller-read` and `crafdapi-probe` deleted 2026-12-07, and the local copy removed. Not done: the old `crafd_bucket` and its collection in the shared project, and crafdapi's cache on the FAO server |
| E9 | The runbook describes what was actually done during the launch; any surprise becomes a line in this list. | at the end | C | the runbook and this list | not done |

## After the launch

Any surprise during the launch becomes a new line here, so the next launch does not repeat it
(Limoncelli ch. 19, "Organizational Learning"). Keep the list short: drop lines that no longer
apply (same chapter, "LRC Maintenance").
