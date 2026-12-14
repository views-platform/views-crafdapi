# Monitoring: setting up crafdapi's two Better Stack monitors

*For the maintainer. How to create, check and re-create the two monitors that watch crafdapi. The
decisions behind them are ADR-032 (Better Stack, email alerts) and ADR-041 (the old-forecast alarm
lives in Better Stack). This page holds no key and no email address: keys are in Bitwarden, and
the alerts mailbox is the email address of the Better Stack account.*

**Who is alerted (since 2026-12-07).** Every alert from the VIEWS services goes to one mailbox that
is used for alerts and nothing else: the email address of the Better Stack account. Better Stack
emails the "primary responder", and on the free plan that is the account itself. There is **no
second recipient for now**: the maintainer decided on 2026-12-07 that governance comes first. That
departs from ADR-032, which asks for at least two people; the decision record is to be changed
later. crafdapi has been **in service** since 2026-12-07, so its alerts count.

crafdapi has two alarms, for two different questions:

| Monitor | Question | Check | Key |
|---|---|---|---|
| `views-crafdapi - answers` | Is the service up? | `GET https://crafdapi.viewsforecasting.org/ping` answers `200` | none |
| `views-crafdapi - forecast current` | Is what it serves current and complete? | `GET https://crafdapi.viewsforecasting.org/health` answers with a body containing `"status":"healthy"` | our own reader key, `partner-views-...` (ADR-040) |

`/health` answers `200` even when the forecast is old, missing or incomplete; it says so in its body
(`"status":"degraded"`). That is why the second monitor reads the body, and why the first one does
not: an alert from `answers` always means the service is down, never that the data is old.

Both monitors live in the same Better Stack account as views-faoapi's (account details: views-faoapi
`reports/ops/betterstack_deployment.md`, section 2). The free plan is enough: it checks every 3
minutes, reads a body for a keyword, sends custom request headers, and alerts by email.

## 1. `views-crafdapi - answers`

This monitor exists (created 2026-08-06 as "crafdapi /ping (liveness)", renamed
`views-crafdapi - answers` on 2026-12-07). Do not create a second one: two monitors on one URL send
two emails per outage. Create it with these settings only when re-creating it (a new account, or
another tool).

In Better Stack: **Monitors → Create monitor**.

1. **Alert us when:** the URL becomes unavailable.
2. **URL:** `https://crafdapi.viewsforecasting.org/ping`
3. **Check every:** 3 minutes.
4. **SSL/TLS verification:** on (it also catches an expired certificate).
5. **Regions:** Europe, North America, Asia, Australia.
6. **Recovery period:** 3 minutes. **Confirmation period:** immediate.
7. **How should we escalate incidents?** Notify the primary responder, by **e-mail** only. **If the
   primary responder doesn't acknowledge the incident:** Do nothing.
8. **Name:** `views-crafdapi - answers`. Save.

It should turn green within a few minutes.

## 2. `views-crafdapi - forecast current`

**Created 2026-12-07,** after the first clean delivery (`chrome_box_forecasting_20261201_044415`)
was loaded; it turned green at once. The steps below are for re-creating it.

Create it **only after the first forecast delivered into CRAF'd's own Appwrite project has been
loaded** (ADR-041, "When"). Before that, `/health` honestly reports `degraded` (nothing loaded, or no
recorded deaths), and the monitor would alarm from the start.

**Monitors → Create monitor**:

1. **Alert us when:** the URL does not contain a keyword.
2. **URL:** `https://crafdapi.viewsforecasting.org/health`
3. **Keyword:** `"status":"healthy"` (with the quotes and no space, exactly as `/health` writes it).
   The monitor alerts when the keyword is **absent**: a degraded answer, an error, or no answer.
4. **Request headers** (under the advanced settings): name `X-API-Key`, value our reader key
   `partner-views-...`, copied from Bitwarden. Never paste it anywhere else.
5. **Check every:** 3 minutes. **SSL/TLS verification:** on. Same regions and recovery as the
   `views-crafdapi - answers`, but a **confirmation period of 10 minutes**: after every restart (each
   release) the service answers before its first load is done, and `/health` reads `degraded`
   (`forecast_loaded: false`) for under a minute from the disk cache. Without the delay, every
   release would send a false alarm. (The very first delivery, with nothing loaded before it,
   took about 16 minutes at 1,024 draws, beyond this delay: expect the alarm then, see
   `RELEASE_RUNBOOK.md` section 1.)
6. **How should we escalate incidents?** As for `views-crafdapi - answers`: the primary responder,
   by e-mail only; if not acknowledged, Do nothing.
7. **Name:** `views-crafdapi - forecast current`. Save.

Before saving, check that the key works, on your own machine, in bash. This line prompts for the
key; paste it alone:
```bash
read -rsp "key: " KEY; echo
```
```bash
curl -s -H @<(printf 'X-API-Key: %s\n' "$KEY") https://crafdapi.viewsforecasting.org/health; unset KEY
```
The body must contain `"status":"healthy"`. (The header is passed from a file descriptor, so the
key does not appear in the process list.)

## 3. Check that an alert actually reaches you

A monitor that never alerts proves nothing. Once for each monitor:

1. Edit the monitor and break it on purpose: for `forecast current`, change the keyword to
   `"status":"never"`; for `answers`, change the URL to
   `https://crafdapi.viewsforecasting.org/ping-does-not-exist`.
2. Wait: up to 6 minutes for `answers`, up to 15 for `forecast current` (its 10-minute
   confirmation comes first). An email must arrive in the alerts mailbox.
3. Put the setting back. A recovery email must follow within about 6 minutes.

If no email arrives, alerts are not reaching anyone. Check the Better Stack account's email address
first: it is the address alerts go to.

**Drills done.** `views-crafdapi - forecast current`, 2026-12-07: keyword broken at 04:42 CET; the
"new incident" email reached the alerts mailbox at 04:52, after the 10-minute confirmation; keyword
restored; the "resolved" email arrived at 05:12. The email showed the service's real answer
(healthy, serving `chrome_box_forecasting_20261201_044415`), so the key in the header works.
`views-crafdapi - answers` has not been drilled by itself since its rename; an account-wide test the
same day delivered a "new incident" and a "resolved" email to the alerts mailbox (#355).

## 4. When an alert arrives

- **`answers` alerts:** the service is down. On the server, follow `RELEASE_RUNBOOK.md` section 2
  ("The API is down").
- **`forecast current` alerts while `answers` is green:** the service is up but its data is not
  right. `/health` says which:
  - `forecast_freshness.is_stale` true: the forecast is older than the freshness limit; a monthly
    delivery was missed (`RELEASE_RUNBOOK.md` section 3).
  - `forecast_freshness.is_stale` null, or `forecast_freshness` holding `error`: the forecast's
    age cannot be measured (no usable creation date, or the lookup failed), so nothing says it is
    current. Read the service log ("Forecast age UNKNOWN" or "freshness check failed").
  - `appwrite_connected` false: Appwrite answered with an error other than a refused key, or could
    not be reached, so the next delivery cannot be loaded. Check Appwrite's status; the loader's log shows its failed
    checks.
  - `forecast_loaded` false: expected for a few minutes after a restart (the monitor's 10-minute
    confirmation covers it); longer, and the service cannot load: read the service log on the
    server (`sudo journalctl -u views-crafdapi -n 100`).
  - `forecast_loading` present: the newest delivery could not be loaded; the previous one is
    served. Read the service log.
  - `history_loaded` false: the recorded deaths are missing, so bulk files and slices of past
    months answer 503 until the history loads. Read the log; two lines tell the causes apart:
    - `The recorded deaths are refused: the file is not in the form ...`: the delivered file is
      not what the service reads (every month holding every cell, sorted by month and cell). The
      service refuses it instead of reading it whole into memory. For views-datafactory to correct.
    - `The recorded deaths could not be loaded: reading the file failed (...)`: a fault on the
      server (a full disk, for example) or in the service; the reason is in the brackets.

    Beside an unchanged forecast, the recorded deaths served before stay served meanwhile, and
    `forecast_loading` is present instead.
  - `forecast_serving_state` with `degraded`: the newest delivery was refused and the last good one
    is served (ADR-033); the log names the reason.
  - `memory` is reported and never degrades `/health`: `own_mb` is the program's own memory,
    `own_peak_mb` its highest since the start (sampled each second during loads), `limit_mb` the
    service's limit. See `RELEASE_RUNBOOK.md` section 1.
  - `gate.errors` not empty: the input gate refused the last delivery it judged (ADR-047). Each
    error names its check, the part it is about, and what it found. An error about the forecast,
    or both parts: that delivery is not served, and the one before stays (before the first
    delivery, every data request answers 503). An error about the history alone: the forecast is
    served without its recorded deaths. What to do: `RELEASE_RUNBOOK.md` section 3, "The gate
    refused a delivery". `gate.warnings` alone never alarm.
  - No JSON body at all, or `{"detail": ...}`:
    - **401:** the reader key in the monitor's header was refused: expired or revoked. Put the
      current key in the header (section 5).
    - **503 `Metadata store unavailable`:** Appwrite could not be asked while the key was checked
      (for example just after a restart, when no key check is remembered yet).
    - **503 `Service unhealthy`:** `/health` itself failed; read the service log.
    - **500 `Server configuration error`:** a required `APPWRITE_*` setting is missing on the
      server (`RELEASE_RUNBOOK.md` section 4).
- **`forecast current` alerts and `answers` too:** it is an outage; start with `answers`.

Not caught by either monitor: the reminder the old GitHub job gave on the 22nd when a month's
delivery had not arrived. The forecast-health monitor alarms only once the served forecast is older
than the freshness limit (45 days).

## 5. Keep it working

- **When our reader key is renewed** (once a year, `PARTNER_KEYS.md`), update the `X-API-Key`
  header in `views-crafdapi - forecast current` the same day, before the old key expires, and repeat the
  curl check in section 2.
- **The GitHub job this monitor replaces** (`.github/workflows/data-freshness.yml`) was removed on
  2026-11-28: it had been disabled since 2026-11-25 and its key is no longer accepted. From then
  until 2026-12-07, when `views-crafdapi - forecast current` was created, nothing alerted on an old
  forecast.
- **To move away from Better Stack:** create the same two checks in another tool (a URL that must
  answer, a URL whose body must contain `"status":"healthy"` with one request header), then delete
  these. Revoke the reader key stored at Better Stack and make a new one (ADR-041). The rule for
  "too old" lives in crafdapi, not in the monitor, so nothing else moves.
