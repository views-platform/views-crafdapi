# ADR-048: The delivery being served is kept apart from the newest one

**Status:** Accepted by the maintainer on 2026-12-14; §3 amended the same day (#435), not yet read by the maintainer.
**Date:** 2026-12-14
**Deciders:** Simon (maintainer)
**Consulted:**
- issue #407, and the two tests that show the problem (`tests/test_restart_after_refusal.py`);
- ADR-033, the rule that keeps the last good forecast served;
- ADR-044, the service loads each delivery itself;
- ADR-047, the input gate.

**Amends:**
- ADR-033 §6: the last good delivery stays served after a restart too;
- ADR-047 §2: "keep the last good delivery" holds after a restart too.

---

## In short

crafdapi keeps two copies of each kind of data on its disk: the **newest** delivery, as downloaded,
and the delivery **being served** to partners. A new delivery never replaces the one being served
until the input gate has passed it. After a restart, if the newest delivery is refused, crafdapi
serves the one kept apart.

This is a safeguard for operation, not an archive. crafdapi keeps at most these two deliveries of
each kind, and promises partners no past versions.

## Words used here

| Word | Meaning |
|---|---|
| **Delivery** | One forecast run, or one recorded-deaths file, as the store holds it. |
| **Disk cache** | The folder on the server where crafdapi keeps each loaded delivery, so it does not download it again after a restart. |
| **Slot** | One place in the disk cache for one kind of data. Before this record there was one slot per kind: the forecast, and the recorded deaths. |
| **The gate** | The input gate of ADR-047: the checks a delivery must pass before it is served. |
| **Restart** | The service stopping and starting again: at every release, at a reboot, or after a crash. Everything in memory is lost; the disk cache stays. |

## Why this is needed now

ADR-033 says that when a new delivery cannot be served, the last good one stays served. ADR-047
says the same for a delivery the gate refuses. Both hold while the service runs, because the last
good delivery is still in memory. **Neither holds after a restart.**

The reason is the disk cache. A new delivery is downloaded into the same slot as the delivery being
served, and replaces it there. The gate judges it only afterwards. So when the gate refuses it, the
only copy of the good delivery left is the one in memory. After a restart:
1. the slot holds only the refused delivery;
2. the gate refuses it again;
3. nothing is served, and every data request answers 503, until a correct delivery arrives.

The same happens to recorded deaths refused beside an unchanged forecast. After a restart, the
forecast is served with no recorded deaths at all.

Both cases were shown on 2026-12-14 by two tests on the service's own download path
(`tests/test_restart_after_refusal.py`). A restart is not rare: every release causes one. Since the
gate was installed (v0.11.0, 2026-12-14), a refusal is expected whenever a delivery is wrong. The
next delivery is due in January 2027.

## Decision

### 1. Two slots for each kind of data

For the forecast, and for the recorded deaths, the disk cache has two slots:
- **the newest slot**, as today: the download writes each new delivery there, replacing what was
  there before;
- **the served slot**: the delivery partners are getting now.

### 2. The served slot changes only when a delivery passes the gate

When the loader hands a delivery over to the routes, it makes the served slot hold that delivery.
It links the newest slot's files into the served slot (a hard link: a second name for the same file
on disk), so this costs neither time nor disk space while both slots hold the same delivery. When
a later download replaces the newest slot, it removes the old names and renames new files into
place; it never writes into the old files. The files under the served slot's names therefore stay
unchanged.

A delivery the gate refuses never reaches the served slot.

### 3. After a restart, a refused newest delivery falls back to the served slot

When the gate refuses the newest delivery and nothing is being served (after a restart), the loader
loads the served slot, judges it with the gate again, and serves it if it passes. The same holds for
recorded deaths refused beside the same forecast: the recorded deaths of the served slot are served.

*Amended 2026-12-14 (#435):* recorded deaths that could not be loaded at all (a file the service
cannot read, or a failed download) are treated like recorded deaths the gate refused. Beside the
same forecast, the ones already served stay served and stay in the served slot, in a running
service and after a restart; `/health` then reports that the newest delivery could not be loaded.

`/health` stays degraded while the newest delivery is refused, as ADR-047 says, so the alert still
fires.

### 4. Nothing older is kept, and nothing is promised

- At most two deliveries of each kind are on disk: the one served, and the newest while it differs.
  When a delivery passes the gate, the served slot moves to it and the previous one is deleted.
- crafdapi promises partners no versioned data and no past forecasts. Keeping a past version for
  partners would be a separate decision, outside the scope of the pipeline at this point (the
  maintainer, 2026-12-14).

### 5. What this record does not decide

- How many past deliveries to keep beyond the one served: none, for now.
- Naming each delivery by its own identity in the disk cache, which the literature prefers (see
  "Why"). This record names the slots by their role instead; see "Where this departs from the
  literature".

## Why

**Serve the old version until the new one is ready, and keep it until then.** Kleppmann describes
how a read-only server publishes the output of a batch job: it "keeps serving requests from the old
data files while the new files are copied to local disk, then atomically switches over to querying
the new files; if anything goes wrong, it can easily switch back to the old files, since they are
still there and immutable" (Kleppmann 2017, ch. 10, p. 413; library claim C-6978). crafdapi is such
a server: a monthly batch delivery, served read-only. With immutable outputs, a bad result is undone
by switching "back to previous output files" (same chapter, pp. 412–414; C-984). Overwriting the
version served in place loses that.

**A copy that is updated automatically is no protection.** Google's SRE book observes that copies
kept in step automatically pass a bad version on to every copy; protection against errors in the
application comes from a copy that is not served and not overwritten (Beyer et al. 2016, ch. 26,
"Challenges of Maintaining Data Integrity Deep and Wide"; C-6953). Here, the newest slot is the copy
that follows every download; the served slot is the one that does not.

**"Current" is not a stable name.** Helland argues that data must be immutable and uniquely
identified, and that "anything called current is not stable" (Helland 2005, §3.3; C-6472). One slot
per kind, holding whatever arrived last, is exactly such a "current". It is what breaks here.

### Where this departs from the literature

Helland's argument leads to naming each delivery by its own identity, keeping each under its own
name, and pointing to the one served. This record names the two slots by their role, newest and
served, instead. That leaves the download code unchanged and keeps the number of deliveries on disk
at two. It is a simplification. If crafdapi ever keeps more than two deliveries, they should be named
by identity.

### What the literature does not settle

- How many old versions to keep. None of the sources says; the maintainer's scope (§4) does.
- What to keep when a data check fails. Breck et al. (2019) describe checking incoming data for
  machine learning in production (C-10249 to C-10256), but not what to serve once a check fails.

All citations above were read from the claims in the maintainer's library, not from the full texts.

## Consequences

**Good:**
- A refused delivery no longer takes the service down at the next restart.
- Recorded deaths refused beside an unchanged forecast no longer remove the good ones after a
  restart.
- The download code is unchanged.

**Costs and risks:**
- **Disk.** While the newest delivery differs from the one served (a refusal waiting for a correct
  delivery), the server holds two full deliveries of each kind: about 29 GB each for a forecast at
  1,024 draws (estimated). The download already holds two for a moment today, while a new delivery
  is written beside the old one. The difference is that after a refusal, both stay until a correct
  delivery arrives. The free disk on the server is to be checked before install (`df -h`).
- **Hard links need one filesystem.** Both slots are in the same folder, so they are on the same
  filesystem.
- **One more thing on disk to understand.** The runbook says what the served slot is, and that
  deleting it is safe but removes the fallback.
- **The recovery in RELEASE_RUNBOOK section 3** (withdrawing a refused run by its id after a
  restart) is no longer needed for this case. It stays for a run the maintainer wants withdrawn for
  other reasons.

## How to know it is done

- `tests/test_restart_after_refusal.py`: test 1 (a refused forecast, then a restart, serves the
  delivery served before) and test 2 (refused recorded deaths, then a restart, keep the good ones)
  pass. Both failed before this change.
- The tests that a plain restart, a good new delivery, a refusal followed by a correct delivery, and
  a refused first delivery behave as before, all pass.
- A test shows that at most two deliveries of each kind are on disk after any sequence.
- The existing tests of ADR-033's fallback and of the operator's withdrawal of a run still pass.

## References

- Beyer, B., Jones, C., Petoff, J., & Murphy, N. R. (eds.) (2016). *Site Reliability Engineering:
  How Google Runs Production Systems.* O'Reilly. Ch. 26, "Data Integrity: What You Read Is What You
  Wrote", by R. Blum and R. Singh. Library claim C-6953.
- Breck, E., Polyzotis, N., Roy, S., Whang, S. E., & Zinkevich, M. (2019). Data validation for
  machine learning. *Proceedings of the 2nd SysML Conference*, Palo Alto. Library claims C-10249 to
  C-10256.
- Helland, P. (2005). Data on the outside versus data on the inside. *Conference on Innovative Data
  Systems Research (CIDR).* §3.3. Library claim C-6472.
- Kleppmann, M. (2017). *Designing Data-Intensive Applications.* O'Reilly. Ch. 10, "Batch
  Processing", pp. 412–414 ("The Output of Batch Workflows"). Library claims C-984, C-6978.
