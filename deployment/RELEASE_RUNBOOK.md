# Release runbook: running views-crafdapi on its server

*For the maintainer. crafdapi runs alone on its own server, as the `views-crafdapi` service on
`127.0.0.1:8001`, behind nginx, at `https://crafdapi.viewsforecasting.org` (ADR-039).*

This page covers seven things:

0. cutting a release (choosing the version, moving it to `main`, tagging it), on your own computer;
1. releasing a new version onto the server;
2. what to do when the API is down;
3. what to do when it serves an old forecast;
4. setting up a new server;
5. adding or renewing the server's own read key;
6. what is gone, and how to bring the service back, when the server itself is lost.

Nothing monthly is done by hand here. (Since 2026-12-07 a Better Stack monitor,
`views-crafdapi - forecast current`, alerts when the served forecast is old or incomplete, and
`views-crafdapi - answers` alerts when the service is down. Both email the alerts mailbox:
`deployment/MONITORING.md`.) The forecast reaches this API from upstream:
views-datafactory supplies the data, views-models runs the chain, the models are built on
views-pipeline-core and each lives in its own repository (such as views-baseline or
views-hydranet), and views-postprocessing (which may be renamed views-delivery) delivers the result
into this API's storage. (As of 1 December 2026 that last step is not live yet. The parts it
needs are built: views-postprocessing can write into CRAF'd's own Appwrite project since its
release 1.5.0. What is missing is in views-models: the delivery is not switched on there, and no
forecast has been produced for it yet. Until the first delivery, every data request answers `503`.)

**Before the first partner key is handed out,** work through `deployment/CRAFD_LAUNCH_READY_LIST.md`.

**Paste one line at a time.** The hazard is not specific to `read`: any line that prompts,
including `sudo` asking for your password, reads the rest of a pasted block as its answer. That has
corrupted the deploy-tag file before.

## 0. Cut a release (~30 min, on your own computer)

A release is a version number that names one exact state of the code. Everything here happens on
GitHub and on your own computer; nothing touches the server until section 1. Do the steps in
order. If any check fails, stop. Before step 5, nothing has changed on `main` and the release can
simply be abandoned. If step 6 fails after the merge in step 5, do not tag: `main` then holds an
untagged merge, which is harmless (the server only ever runs tags). Do step 7 (merge `main` back
into `development`) anyway, then fix the cause in `development` and cut the next PATCH number from
step 1.

How the branches work: all changes are merged into `development` first. `main` holds only what
has been released. A release moves `development` into `main` in one merge, the tag is put on that
merge, and then `main` is merged back into `development` so the two stay in step. Never commit to
`main` directly, and merge into `main` only from `development`. Nothing on GitHub enforces this:
`main` has no branch protection, so it rests on following these steps. (v0.7.0 went through a
separate release branch; releases since use `development` itself.) An urgent fix takes the same
path: a pull request into `development`, then a PATCH release.

### Step 1. Check that `development` is ready

- Every pull request meant for this release is merged into `development`, and the tests passed
  on GitHub for the last of them (the green tick on the commit).
- No pull request in the release is still a draft or waiting for a decision.
- List what has changed since the last release; you need it in steps 2 and 4:

```bash
git fetch origin --tags
git log --oneline --first-parent vPREV..origin/development
```

(`vPREV` is the newest existing tag; `git tag --sort=-v:refname | head -1` prints it.)

### Step 2. Choose the version number

The number is `0.MINOR.PATCH` (for example `0.7.0`).

- **Raise MINOR, set PATCH to 0** (`0.7.0` → `0.8.0`) when a partner can see a difference: a route,
  column, level or outcome added, removed or renamed, a change in what a column means, or a change
  to the key a partner needs.
- **Raise PATCH** (`0.7.0` → `0.7.1`) when partners see no difference: fixes, documentation,
  monitoring, internal changes.
- When unsure, raise MINOR. A number that promises too little breaks a partner by surprise.

Never reuse a number that has been tagged before, even for a release that was abandoned.

### Step 3. Bump the version, through a pull request into `development`

On a new branch from `development`, change the version in two files:

```bash
git switch -c release/vX.Y.Z origin/development
```

Edit `pyproject.toml`: `version = "X.Y.Z"`. Then update the lock file to match, and check that
only the two version lines changed:

```bash
uv lock
git diff --stat
```

`git diff --stat` must list `pyproject.toml` and `uv.lock`, each with `2 +-` (one line removed, one added). If `uv.lock` shows
more, `uv lock` changed other packages too: stop, undo it with
`git checkout -- uv.lock pyproject.toml`, and ask before going on.

Partner-visible changes are added to `docs/api/CHANGELOG.md` as they are merged. Check now that
every one from step 1 is there, and add any that is missing; then `git diff --stat` also lists
`docs/api/CHANGELOG.md`, and nothing else. Commit and push:

```bash
git commit -am "release(vX.Y.Z): bump version"
git push -u origin release/vX.Y.Z
```

Open a pull request from `release/vX.Y.Z` into `development`. Merge it when its tests pass.

### Step 4. Open the release pull request: `development` into `main`

On GitHub, open a pull request with **base `main`** and **compare `development`**. Title:
`release: vX.Y.Z to main`. In its description, write for your future self:

- the list from step 1, in plain words;
- whether partners see a difference (and so whether `docs/api/CHANGELOG.md` was updated);
- anything the server needs for this release beyond section 1: a new key, a new setting, a
  changed unit file, a first start that takes longer than usual.

Read the pull request's list of changed files once. Everything in it should be something you
recognise from step 1. Wait for the tests to pass.

### Step 5. Merge it with a merge commit

Merge with **"Create a merge commit"**. Do not choose "Squash and merge" or "Rebase and merge":
both rewrite the commits, and then `main` and `development` disagree about history from that point
on. Do not delete the `development` branch when GitHub offers it.

### Step 6. Tag the merge on `main` and push the tag

```bash
git fetch origin
git log --oneline -1 origin/main
git show origin/main:pyproject.toml | grep '^version'
```

The first line must be the merge from step 5 (`Merge pull request #NNN from
views-platform/development`). The second must print `version = "X.Y.Z"`.

Make the tag on your own computer first, and check that the tagged code declares the same version
as the tag, the way the server will:

```bash
git tag -a vX.Y.Z -m "vX.Y.Z" origin/main
git switch --detach vX.Y.Z
uv run pytest tests/test_version.py -q
git switch -
```

The test must pass (not "skipped"). If it fails, delete the local tag (`git tag -d vX.Y.Z`), do
not push it, and follow the failure path at the top of this section: step 7, then a new PATCH
number. (The test's own failure text says to re-cut the tag; do not.) Only if it passes, push the
tag:

```bash
git push origin vX.Y.Z
```

**Never move or re-create a tag once it is pushed.** The server may already have fetched it, and a
re-made tag with the same name has caused a failed release before (the 2026-08-15 incident
described in `scripts/checkout-deploy-tag.sh`). If a
tagged release is wrong, release a new number. (The server's error message for a mismatch still
suggests re-cutting the tag; do not.)

### Step 7. Merge `main` back into `development`

The merge from step 5 exists only on `main`. Bring it into `development` through a pull request,
or the next release's pull request will fail its "behind" check:

```bash
git switch -c sync/main-after-vX.Y.Z origin/development
git merge --no-ff --no-edit origin/main
git push -u origin sync/main-after-vX.Y.Z
```

The merge must finish without conflicts (it only adds the release merge). Open a pull request from
`sync/main-after-vX.Y.Z` into `development`, and merge it with a merge commit when its tests pass.

### Step 8. Check that nothing was lost between the branches

```bash
git fetch origin
git merge-base --is-ancestor origin/main origin/development && echo "main is inside development: good"
```

If it does not print the second half, stop and ask: `main` has a change that `development` lacks.

The release is cut. Section 1 puts it on the server.

## 1. Release a new version (~10 min)

The tag must already exist on GitHub (section 0). Replace `vX.Y.Z` with it everywhere below, by
hand. An unedited `vX.Y.Z` fails safely: no such tag exists.

**ON THE BOX** (`ssh` first), as your own user. Write the version to deploy:

```bash
echo vX.Y.Z | sudo -u views-crafdapi-deploy tee /home/views-crafdapi-deploy/.views-crafdapi-deploy-tag
```

Check what landed in the file. Expect exactly your tag, then `\n`. If it shows anything else, stop.

```bash
sudo od -c /home/views-crafdapi-deploy/.views-crafdapi-deploy-tag
```

**Before the restart: the settings file.** It must be rebuilt when the release pins a newer
registry edition (`REGISTRY_PIN_TAG` in `src/views_crafdapi/seam_contract.py`) or needs a setting
the server lacks, and whenever it still holds a key: since #263 it holds coordinates only. This
prints how many key lines it holds (a number, never a value); anything but `0` means rebuild:

```bash
sudo grep -c 'API_KEY=' /home/views-crafdapi-deploy/.env.crafdapi
```

To rebuild, copy the setup script and the pinned registry to the server's `/tmp`, exactly as in
section 4, step 2 (the script cannot be run from the service account's home, which your user
cannot read). Then **ON THE BOX**, with the same tag you wrote above:

```bash
RELEASE_TAG=vX.Y.Z bash /tmp/crafd-bootstrap.sh part2
```

It writes the tag file again, checks the tag out and syncs its packages in the service's own
checkout (as the restart below would anyway), and replaces the settings file only once the new one
is complete. Then check that the key-line count above prints `0`.

Restart, then check the version. Both `version` and `deployed_tag` should name your tag. The
service may answer `502` for a few seconds while it restarts. After a restart it loads the forecast
by itself before answering data requests; until then those answer `503`. From the disk cache this
takes under a minute (measured 2026-12-07: 30 to 60 seconds). After a new delivery it takes
longer, and longer the more draws the forecast has. Measured on the server for the first delivery,
`chrome_box_forecasting_20261201_044415` with 1,024 draws, on 2026-12-01: the service found it at
13:41:00, six seconds after its manifest landed; the first bulk file was built at 13:50:48 and the
last at 13:56:36, when the forecast was served. About 16 minutes in all, with the service's memory
peaking at 16.6 GB (its limit is 24 GB). A later delivery does not interrupt service: the forecast
already loaded is served until the new one is ready. Only the first delivery, with nothing loaded
before it, means about a quarter of an hour of `503`.

A release that changes the bulk files rebuilds them all at the first start, even from the disk
cache. Measured on 2026-12-12, installing v0.10.0 (18 files instead of 9) with the same delivery:
data was served again 8 minutes after the restart. `systemctl show views-crafdapi -p MemoryPeak`
then read 24 GiB, the whole limit. That figure also counts the system's copies of files read and
written, which it gives back whenever the program needs memory: afterwards the program's own memory
(`anon` in `/sys/fs/cgroup/system.slice/views-crafdapi.service/memory.stat`) was 4.5 GB and the file
copies 20.3 GB, and the service had not been restarted (`NRestarts=0`). So read the program's
own memory, not `MemoryPeak`, to judge whether the service is short of memory. (Whether the 16.6 GB
above was measured the same way is not known.)

The service reports its own memory itself (#177). While a load runs it samples its own memory
about once a second, so the highest a step needed is known even when the step gave it back. After
each heavy step the log has a line such as `loader: memory after the gate: own 4.5 GB now, 9.1 GB
at its highest since start; mapped files 3.0 GB; limit 24.0 GB`, and `/health` has a `memory`
section: `own_mb` (now), `own_peak_mb` (the highest since the start) and `limit_mb`. "Mapped
files" is only the part of the file copies that is mapped into the program (the forecast's
draws); systemd's figure also counts files read and written. If `own_peak_mb` comes within a few
thousand of `limit_mb`, the next heavier delivery may get the service killed: decide before it
arrives.

```bash
sudo systemctl restart views-crafdapi
```

The restart checked out the new tag. Check whether the tag changed the service's unit file (its
start command or stop limits, #236). This shows the difference, or nothing if there is none:

```bash
sudo diff /etc/systemd/system/views-crafdapi.service /home/views-crafdapi-deploy/views-crafdapi/deployment/views-crafdapi.service
```

Only if it showed a difference: install it and restart once more. The forecast loads again, so
data requests answer `503` for up to a minute. (To see why the file changed: `git log -p
vOLD..vX.Y.Z -- deployment/views-crafdapi.service` in the checkout, where vOLD is the tag served
before.)

```bash
sudo cp /home/views-crafdapi-deploy/views-crafdapi/deployment/views-crafdapi.service /etc/systemd/system/views-crafdapi.service && sudo systemctl daemon-reload && sudo systemctl restart views-crafdapi
```

```bash
curl -s https://crafdapi.viewsforecasting.org/version
```

Then run the full check, **ON THE BOX**, as the service account:

```bash
sudo -iu views-crafdapi-deploy
```

```bash
cd views-crafdapi
```

This line prompts for our own reader key from the `crafdapi` project (Bitwarden:
`partner-views-...`, ADR-040). Paste it alone:

```bash
read -rsp "reader key: " CRAFD_KEY; echo; export CRAFD_KEY
```

Then the smoke test. Replace `RUN_ID` with the forecast run that should be served (the delivery's
name, for example `chrome_box_forecasting_20261112_210150`); it checks that this run is served and
that the data is right (months, summaries, and totals adding up from grid cells to countries):

```bash
.venv/bin/python scripts/smoke.py --expect-tag vX.Y.Z --expect-run RUN_ID --expect-draws 1024
```

Expect `ALL PASS`. Then `exit`.

**To roll back,** do the same steps with the previous tag. If the unit-file check then shows a
difference, keep the installed unit file unless the release you are undoing changed it and that
change is the problem. (The #236 unit file works with every tag from v0.5.1 on: all pin uvicorn
0.37.0, which accepts its flags.)

## 2. The API is down

A `502` for a few seconds after a restart is normal. A `502` that lasts minutes means the service
refuses to start and keeps retrying. **ON THE BOX**, this line names the cause:

```bash
sudo journalctl -u views-crafdapi -n 60 --no-pager | grep -E "deploy-gate|FATAL|oom"
```

If it prints nothing, the service has not started recently, so the cause is elsewhere: read the
last lines in full with `sudo journalctl -u views-crafdapi -n 60 --no-pager`.

`deploy-gate: serving tag ...` means it started. If that line contains `origin NOT checked`, the
fetch from GitHub failed at the start (a `WARN deploy-gate:` line above it says how), and the server
runs the tag it already had. That is right unless the tag was re-made on GitHub meanwhile: then
restart once the fetch works again. The lines starting `deploy-gate: git:` are git's own words. If
they name a `.lock` file under `.git`: the gate removes the locks a fetch takes (under `refs/`,
`packed-refs.lock`, `shallow.lock`, `FETCH_HEAD.lock`) once they are a minute old; any other lock,
such as `index.lock`, delete by hand if no git is running. A line with `oom` means it ran out of
memory and was stopped; systemd restarts it on its own. A `FATAL deploy-gate:` line names what is wrong,
usually a tag that does not exist on GitHub. Fix it (write a good tag, section 1), or restart:

```bash
sudo systemctl restart views-crafdapi
```

If the restart is refused because the service is `failed` (it gave up after 30 tries), clear that
first, then restart:

```bash
sudo systemctl reset-failed views-crafdapi
```

## 3. The API serves an old forecast

crafdapi serves the latest forecast it finds in storage. If it is old, the new one has not been
delivered. Deliveries are started from views-models (views-postprocessing only carries them here):
ask there. Nothing in this repository needs to
change.

### The gate refused a delivery

Every delivery is judged by the input gate before it is served (ADR-047). `/health` shows what it
found in its `gate` section, and the service log has one line per finding (`gate: <check> ...`).

1. **Read each error.** It names the check (a function in `src/views_crafdapi/gate/checks.py`),
   the part (`forecast`, `history` or `both`) and what was found, in a sentence.
2. **Decide whose mistake it is.**
   - **The delivery is wrong** (a run from the wrong month, missing cells, the wrong ensemble):
     nothing changes here. Tell views-models, as a GitHub issue. The delivery served before stays
     until a correct one arrives; the loader picks that up within minutes.
   - **The setting is wrong** (a limit that a correct delivery breaks, or an upstream fact that
     changed, such as the number of draws): change the check's table in
     `src/views_crafdapi/gate/gate.toml`, by a pull request and a release (section 0, then 1). A
     check may be switched off only with a reason: `disabled = "why"`.
3. A refused delivery is judged again within the hour, or at once when a new one is delivered.

**A restart while a delivery is refused** serves the delivery served before (ADR-048). The disk
cache keeps it in its own slot, named `..._served_...`, until a delivery passes the gate. After a
restart the log says `loader: the newest delivery is refused; serving the delivery kept as served`,
and `/health` stays degraded, naming the refused run. Deleting the served slot is safe, but then a
restart while a delivery is refused serves nothing until a correct delivery arrives.

**The first install of v0.12.0 or later, while a delivery is refused,** is such a restart without
a served slot: the slot is made only when a delivery is handed over by the new code. Withdraw the
refused delivery first (below), or expect 503 until a correct delivery arrives.

While a delivery is refused, the disk holds two deliveries of each kind (about 29 GB each for a
forecast at 1,024 draws, estimated). Check the free space before a release with `df -h /home`.

To withdraw a delivery you do not want served for another reason, put its id on the one line
`APPWRITE_CRAFD_QUARANTINED_FILE_IDS` of the server's settings file, then restart. A forecast is
withdrawn by its manifest id (in the log line `loader: store listing: newest forecast manifest
<id>`), a recorded-deaths file by its store id. **Several ids go on that one line, separated by
commas.** Do not add a second line: the service reads only the last line of a setting, so a second
line silently undoes the first withdrawal.
```bash
sudo grep APPWRITE_CRAFD_QUARANTINED_FILE_IDS /home/views-crafdapi-deploy/.env.crafdapi   # what is withdrawn now
sudoedit /home/views-crafdapi-deploy/.env.crafdapi    # one line: APPWRITE_CRAFD_QUARANTINED_FILE_IDS=<id>,<id>
sudo systemctl restart views-crafdapi
```
Remove an id once a correct delivery is served.

A withdrawn delivery is never served again from the slot kept for restarts, nor from the ordinary
cache when the store cannot be reached: the log says `the forecast kept as served, <id>, is
withdrawn` or `the recorded deaths kept as served, <id>, are withdrawn`. Deleting the slot is not
needed (#461).

The gate keeps a small record of the newest three deliveries it served, in `cache/gate/` beside the
disk cache, to compare the next delivery with. They can be deleted; the next delivery is then
judged without a comparison.

## 4. Set up a new server (once per server, ~1 hour)

You need a fresh Ubuntu server you can `ssh` into with `sudo`. The server's own read key comes in
section 5; our reader key (Bitwarden, `partner-views-...`) is needed only for the smoke test.

1. **The domain.** Ask the administrator of `viewsforecasting.org` to point the `A` record for
   `crafdapi.viewsforecasting.org` at the new server's IP address. Check with
   `dig +short crafdapi.viewsforecasting.org`.
2. **The service account.** From your laptop, copy the setup script and the views-appwrite
   registry over (the registry holds the Appwrite project, bucket and table ids):
   ```bash
   scp deployment/bootstrap.sh <you>@<server>:/tmp/crafd-bootstrap.sh
   ```
   The registry must be the edition this repository pins (`REGISTRY_PIN_TAG` in
   `src/views_crafdapi/seam_contract.py`, today `appwrite-seam-v1.9.0`), not whatever your
   views-appwrite checkout happens to hold. Take it from the tag:
   ```bash
   git -C ../views-appwrite fetch --tags --quiet && git -C ../views-appwrite show appwrite-seam-v1.9.0:docs/ADRs/platform/coordinate_registry.toml > /tmp/coordinate_registry.toml
   ```
   ```bash
   scp /tmp/coordinate_registry.toml <you>@<server>:/tmp/coordinate_registry.toml
   ```
   Then, **ON THE BOX**, run `bash /tmp/crafd-bootstrap.sh part1`. It prints a public key.
3. **The deploy key.** On GitHub, open views-crafdapi → Settings → Deploy keys → Add deploy key.
   Paste the printed key. Leave "write access" unticked.
4. **The code and settings.** **ON THE BOX**, build. The setup script reads the registry from
   step 2 and writes the settings file (no key goes into it).
   ```bash
   RELEASE_TAG=vX.Y.Z bash /tmp/crafd-bootstrap.sh part2
   ```
5. **The service.** `bash /tmp/crafd-bootstrap.sh part3` installs it. It does not start it yet.
6. **nginx.** Install nginx and certbot:
   ```bash
   sudo apt install -y nginx certbot python3-certbot-nginx
   ```
   Then create `/etc/nginx/sites-available/crafdapi`:
   ```nginx
   server {
       server_name crafdapi.viewsforecasting.org;
       location / {
           proxy_pass http://127.0.0.1:8001;
           proxy_set_header Host $host;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }
   ```
   Then enable it:
   ```bash
   sudo ln -s /etc/nginx/sites-available/crafdapi /etc/nginx/sites-enabled/crafdapi
   ```
   ```bash
   sudo nginx -t && sudo systemctl reload nginx
   ```
7. **The certificate,** only once step 1 works, and the server's firewall lets in ports 80 and
   443. certbot also sets up its own renewal:
   ```bash
   sudo certbot --nginx -d crafdapi.viewsforecasting.org
   ```
8. **The server's read key,** as in section 5.
9. **Start it,** then check it as in section 1:
   ```bash
   sudo systemctl enable --now views-crafdapi
   ```

## 5. The server's own read key (once per server, and once a year)

The service reads the forecast with a key of its own (ADR-044, which calls it `crafdapi-server`; its
console name is `server-` plus the month it was made, today `server-2026-11`). Partner keys
only decide who gets in. Without the server key the service starts but serves nothing: every data
request answers `503`.

1. **Create it** in the Appwrite console, in CRAF'd's project: *Overview → API keys → Create API
   key* (as in `PARTNER_KEYS.md`, section 1). Name: `server-` plus the year and month, for example
   `server-2026-11`. Expiry: one year, and not on 2027-10-29 (the day FAO's
   server key expires), so the two never need renewing on the same day. Scopes: `files.read` and
   `rows.read`, nothing else. Save it in Bitwarden under the same name. (`crafdapi-server` is this
   key's role, the name ADR-040, ADR-044, the code and the registry use; `server-YYYY-MM` is the
   console's name for the current one.)
2. **Put it on the server.** **ON THE BOX**, copy the setup script over if it is not there
   (section 4, step 2). This line prompts for the key; paste it alone:
   ```bash
   read -rsp "server key: " APPWRITE_CRAFDAPI_SERVER_API_KEY; echo; export APPWRITE_CRAFDAPI_SERVER_API_KEY
   ```
   ```bash
   bash /tmp/crafd-bootstrap.sh serverkey
   ```
   ```bash
   unset APPWRITE_CRAFDAPI_SERVER_API_KEY
   ```
3. **Restart and check:**
   ```bash
   sudo systemctl restart views-crafdapi
   ```
   Then read the service log. It must show the two requests the key's two scopes are for: a line
   `loader: store listing: newest forecast manifest ...` naming a manifest (not `NONE`), and
   `downloaded ...: N bytes` lines. If the listing says `NONE`, the key may lack `rows.read`; if a
   download fails, it may lack `files.read`. Before the project's first delivery `NONE` is
   expected, so the two scopes can only be proven once a delivery has landed (ready list, B3).
   ```bash
   sudo journalctl -u views-crafdapi -n 100 | grep -E "store listing|downloaded"
   ```
   Then run the full check as in section 1 once a forecast has been delivered; before that every
   data request answers `503` and the smoke test fails, which says nothing about the key.

**Renewing it:** create a new key as in step 1, put it on the server as in step 2, restart, check,
and only then delete the old key in the console.


## 6. The server is lost: what is gone, and how to bring the service back

This section is for the day the server itself is gone. Read it once now, while nothing is wrong,
so that it is familiar on the day it is needed.

**The most important thing first: no forecast is lost if the server dies.** The forecasts and the
recorded deaths are not kept on the server. They are kept in CRAF'd's own Appwrite project. The
server only holds a working copy that it prepared for itself, and it prepares that copy again, by
itself, without anyone asking.

**This section has never been tried.** It was written on 2026-11-30 from what the rest of this
runbook says. Every duration in it is an estimate unless it says "measured". The first time
someone follows it for real, or as a rehearsal, they should correct it here.

### First, which situation is this?

Three different things can look the same from the outside, because in all three the address
`https://crafdapi.viewsforecasting.org` stops answering. Only the third one is what this section is
about.

1. **The service has stopped, but the server is fine.** You can still log in to the server with
   `ssh`. This is the common case. Go to section 2, "The API is down". Do not rebuild anything.
2. **The server does not answer, but it still exists.** You cannot log in, but the server is still
   listed in the Hetzner console. It may be restarting after an update, or it may have hung. Open
   the Hetzner console, look at the server's status and its graphs, and restart it from there if it
   is stuck. When it comes back, the service starts by itself. Check it as in section 1. Do not
   rebuild anything.
3. **The server is gone for good.** It was deleted, its disk is destroyed, or it cannot be made to
   start again. This is the situation the rest of this section describes.

If you are not sure which one it is, treat it as number 1 or 2 first. Rebuilding takes hours, and
it is the wrong answer to a service that only needs a restart.

### What is kept where, and what happens to it

The table lists everything the service needs in order to run. For each thing it says where the
real copy lives, and what the loss of the server means for it.

| What | Where the real copy lives | If the server is gone |
|---|---|---|
| The forecasts and the recorded deaths | CRAF'd's Appwrite project | Nothing is lost. The new server downloads them again by itself. |
| The server's prepared copy of the forecast, and the bulk files | Only on the server, in `apis/un_crafd/cache` | Lost, and it does not matter. The service builds them again by itself after it starts. This is what takes the longest: see "How long it takes" below. |
| The program itself | GitHub, as numbered releases | Nothing is lost. The new server fetches the release you name. |
| The partners' keys | Appwrite | Nothing is lost, and nothing changes for partners. Their keys are checked against Appwrite, not against anything on the server. Once the service is back at the same address, every key works as before. No partner has to do anything. |
| Our own reader key, used for testing | Appwrite, and Bitwarden | Nothing is lost. |
| The server's own key, which it uses to read the forecast | In a file on the server, and in Bitwarden under the name `server-` plus year and month | The file is lost. Take the key from Bitwarden and install it again (section 5, step 2). If it is not in Bitwarden, make a new one (section 5, step 1) and delete the old one in the Appwrite console afterwards. |
| The settings file, which names the Appwrite project, the storage and the table | Written by the setup script from the registry in views-appwrite | The file is lost, and it does not matter. The setup script writes it again. It holds no key. |
| The key the server uses to fetch the program from GitHub (GitHub calls it a "deploy key") | Its secret half exists only on the server | Lost. The setup script makes a new one, and you add it on GitHub (section 4, step 3). Afterwards, delete the old one on GitHub, so that only the key of the living server remains. |
| The web server's setup (nginx) | Only on the server, typed in by hand from section 4, step 6 | Lost. Type it in again; the whole text is in section 4. |
| The certificate that makes `https` work | Only on the server, issued free of charge by Let's Encrypt | Lost. A new one is issued in a few minutes (section 4, step 7). Let's Encrypt limits how often the same certificate may be issued within one week, so do not repeat that step many times in a row if something else is wrong. |
| The web address `crafdapi.viewsforecasting.org` | With whoever administers `viewsforecasting.org` | The address itself is not lost. But it points at the old server's number (its IP address). If the new server gets a different number, the administrator must change the record. **This is the one step that depends on another person.** |
| The service's log files | Only on the server | Lost for good. If you later want to find out why the server died, the logs of its last hours will not be there. |
| The alarms | At Better Stack, not on the server | Nothing is lost. Both monitors, and the reader key in the forecast monitor's header, stay at Better Stack. |

In one sentence: the server holds nothing that cannot be made again, except its own log files.

### What partners notice

- **While the server is gone:** every request fails. Depending on the moment, a partner sees a
  connection error or a timeout. There is no partial service.
- **After the new server starts:** the service answers again at once on its two open routes,
  `/ping` and `/version`. Every request for data answers `503` with the text "No forecast is
  available right now. Try again later." until the forecast has been downloaded and prepared.
- **After that:** everything is as before. The same keys, the same addresses, the same numbers.

A partner whose own program retries after a `503` needs to do nothing at all. It is still kind,
and expected, to tell partners what happened: see "Afterwards" below.

### Two ways back

**Way A: build a new server from nothing.** This always works, because everything needed is
described in sections 4 and 5 and nothing on the old server is required. It is the way this
section describes step by step.

**Way B: restore the server from a Hetzner backup.** This is faster, because a restored server
already contains the program, the settings, the server's own key, the web server's setup and the
certificate. It is only possible if backups were switched on for the server **before** it was
lost.

> **Not known as of 2026-11-30: whether backups are switched on for this server.** Only the
> maintainer can see this, in the Hetzner console: open the server and look under "Backups". Until
> this line is replaced by "checked on <date>: on" or "checked on <date>: off", assume Way B is not
> available and plan with Way A.

Two things to confirm in Hetzner's own documentation before relying on Way B, because they decide
whether it helps at all:

- Whether a server's backups are deleted together with the server. If they are, a backup helps
  when the disk is damaged, and does not help when the server was deleted by mistake. A
  "snapshot", which Hetzner stores separately from the server, would survive a deletion.
- Whether the new or restored server keeps the same number (IP address). If it does, the web
  address keeps working and nobody else needs to be asked. If it does not, the address must be
  changed as in step 2 below.

A restored server holds the forecast copy of the night the backup was made. That is harmless: when
the service starts, it looks in Appwrite, sees whether a newer forecast has been delivered, and
loads it.

### Way A, step by step

Do the steps in this order. Each one names the section that holds the exact commands. As
everywhere in this runbook: paste one line at a time.

1. **Rent a new server at Hetzner.** The lost one was of the type CCX33, with 32 GB of memory and
   a 225 GB disk, running Ubuntu, in the Nuremberg location. Take the same type. The memory matters:
   the service is allowed to use up to 24 GB, and that allowance is written for a 32 GB server. The
   disk matters less: a forecast with 1,024 draws needs about 30 GB of it.
2. **Point the web address at the new server.** If the new server has a different number (IP
   address) from the old one, ask the administrator of `viewsforecasting.org` to change the record
   for `crafdapi.viewsforecasting.org` (section 4, step 1). Do this early, because it is the only
   step where you wait for somebody else, and the change can take a while to reach everyone. You
   can carry on with steps 3 to 6 while you wait.
3. **Create the service's account and fetch the program** (section 4, steps 2 to 4). When the
   setup script asks which release to install, name the release that was running. If you do not
   remember which one that was, take the newest release listed on GitHub.
4. **Install the service** (section 4, step 5). It is installed and not started yet.
5. **Set up the web server** (section 4, step 6).
6. **Install the server's own key** (section 5, step 2), with the key from Bitwarden.
7. **Get the certificate** (section 4, step 7). This only works once step 2 has taken effect,
   that is, once `dig +short crafdapi.viewsforecasting.org` prints the new server's number.
8. **Start the service** (section 4, step 9).
9. **Wait for the forecast to load.** Nobody has to do anything. The service finds the newest
   forecast in Appwrite, downloads it and prepares it. During this time `/version` answers and data
   requests answer `503`. To watch it:
   ```bash
   sudo journalctl -u views-crafdapi -f | grep "loader:"
   ```
   The line `loader: forecast ... and history ... are served` means it is done. Press Ctrl-C to
   stop watching; that does not stop the service.
10. **Check it** with the smoke test, exactly as after a release (section 1). Expect `ALL PASS`.

### How long it takes

Nobody has timed a rebuild. These are the pieces, so that you can judge the day yourself.

| Piece | How long | How we know |
|---|---|---|
| Renting the server | a few minutes | estimate |
| The change of the web address | from minutes to several hours | it depends on when the administrator answers, and on how long the old record is remembered by other computers |
| Steps 3 to 8 | about one hour of work | the estimate at the top of section 4; not timed |
| Downloading and preparing a forecast with 1,024 draws, and building the nine bulk files | about 16 minutes | measured on the server for the first delivery, 2026-12-01 (section 1) |

Taken together: **expect about one and a half hours from the moment you start until partners get
data again, plus whatever time the change of the web address takes** (estimated: the rebuild steps
are not timed; the loading is). Write the real numbers here after the first time.

A forecast with fewer draws loads much faster. With 128 draws, the same two pieces took about two
minutes and about three minutes.

### Afterwards

1. **Remove what belonged to the dead server.** On GitHub, delete the old deploy key (views-crafdapi
   → Settings → Deploy keys). If you made a new server key instead of reusing the one from
   Bitwarden, delete the old one in the Appwrite console.
2. **Tell the partners.** One short message: when the service was unavailable, that no data was
   lost or changed, and that they need to do nothing.
3. **Correct this section.** Replace the estimates with what you measured, and add any step that
   was missing. A recovery section that was true once is worth more than one that was only
   reasoned out.
4. **If you can, find out why the server was lost,** and write one line about it here. The server's
   own logs are gone, so the Hetzner console's status page and any message from Hetzner are the
   places to look.

### What you can do today, so that the day is easier

None of this is urgent. Each takes a few minutes.

- **Look in Bitwarden for the server's own key** (`server-` plus year and month). If it is there,
  step 6 above is one paste. If it is not, the recovery still works, with one more step.
- **Look in the Hetzner console whether backups are on,** and replace the "not known" line above
  with what you find.
- **Know who administers `viewsforecasting.org`,** and how to reach them on a weekend. Step 2 above
  is the only one you cannot do alone.
