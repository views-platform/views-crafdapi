# views-crafdapi: test review (2026-12-14)

At `development` after PR #425. Read-only. "Checked" means run or read in the code that day;
"estimated" means a judgement not verified. Inputs: `reports/architecture/2026-12-14_repo_assimilation.md`,
`docs/CICs/` (formally suspended since 2026-11-28, still the stated promises), the docstrings of the
classes without a contract, ADR-005 and ADR-048.

## 1. Baseline (checked)

1,792 passed, 4 skipped, 0 failed, in 155 s.

## 2. Coverage (checked, lines and branches)

92.5% overall. The modules that decide what partners get: `forecast_loader.py` 95.3%,
`disk_cache.py` 93.5%, `api.py` 92.7%, `dataset_service.py` 94.6%, `bulk_files.py` 98.2%,
`gate/checks.py` 99.1%, `client.py` 99.0%. Lowest: `data/handlers/grid_dataset.py` 77.0%.

## 3. Category balance (estimated from test names; tests carry no markers)

Of 1,402 test functions: about 905 green (works as intended), 263 beige (realistic misuse and
degraded states), 234 red (attempts to break it). The data handlers and the plotting helpers have
almost no red tests. ADR-005's own examples still describe faoapi's HDI/MAP era.

## 4. Five lenses

- **Beck (tests drive and protect change).** Strong. Features arrive with their tests, the suite
  runs in under three minutes, and the newest parts were mutation-tested. Weak spot: some tests
  check a setting or an object's identity instead of the behaviour they name (below).
- **Feathers (tests that pin behaviour; tests that cannot fail).** Three tests were shown, by
  changing the code, to stay green when their behaviour broke (M2, M3, M5 below). Two more are
  weak by setup (a schema-mismatch test whose empty folder makes the read fail anyway; a "copy"
  test that checks only the type).
- **Nygard (faults at the boundaries).** The weakest area. Every mock of the store is a bare
  `MagicMock`, never `spec=`'d (0 in `tests/`): renaming the store method the loader calls
  (`get_latest_manifest`) left all 1,792 tests green (M6, checked). The mocks never answer slowly,
  never block, never return an unexpected shape. Existing fault tests: store errors and timeouts
  raised, malformed manifest JSON, bad hashes, disk full while writing the meta, a crash between
  the folder swap and the meta write, a failing bulk build, a cut-off client download.
- **Kleppmann (data correctness under concurrency and crashes).** The handover that prevents the
  #224 wrong answers (routes and loader never sharing a dataset) has no real guard: handing over a
  shallow copy instead of a fresh read left every loader test green (M5, checked). No test has
  routes reading while the loader hands over. The new served slot (ADR-048) has no crash test for
  its meta-before-data order, and nothing checks its files keep their bytes after a newer download
  (the test runs use identical values).
- **Leveson (constraints the contracts never stated).** The suite cannot test these; they belong
  in the contracts or ADRs:
  1. **A 100-fold units error is served with a warning nobody is paged for.** The gate's change
     checks are warnings by design (ADR-047), and warnings raise no alarm. Register C-369.
  2. **Partners cannot tell from an answer that it is old or a fallback.** The maintainer decided
     (2026-12-14) that a forecast past 45 days stays served with `/health` degraded; only
     `/health` says so, and partners do not read `/health`. The first-month header lets a careful
     partner infer the age; nothing states that this is the intended signal.
  3. **The CrafdApiManager contract describes another service:** the old bulk address, the old
     header and field names, response keys that no longer exist, per-key cache isolation that ended
     with ADR-044, and no word about restarts (ADR-048). Tracked in #424.

## 5. Contract alignment (checked)

| Contract | Promises tested | Untested or weak |
|---|---|---|
| CrafdApiManager | 30 | 503 before the first load tested on one slice route only, not `/bulk`; 404/422 before 503 untested; "no route reads with the partner's key" weak (only the key check is mocked); `/health`'s 503 when the store cannot check a key tested only below the route; fields left out of `/health` before the first load partly untested |
| DatasetService | 15 of 15 | — (drift: still names `/provenance`, `/historical`) |
| ForecastDataset | 10 of 10 | — (drift: names two test files that do not exist) |
| ForecastLoader (docstring) | about 22 | a delivery whose record cannot be made is still served: untested |
| Gate, Settings, Report (docstrings) | all | — |
| CrafdDiskCacheManager (docstring) | about 12 | `keep_as_served` crash order untested |
| BulkFiles (docstring) | all | — |
| ADR-048 "How to know it is done" | 6 | "at most two deliveries after any sequence": one sequence, forecast only; the served slot's bytes: weak |

## 6. Gaps, by priority

**High (quality gaps, each proven by a code change that left the tests green):**
1. **Store mocks accept any method.** M6: production would fail on every load; the suite stays
   green. Fix: `create_autospec(PredictionStoreManager)` in the shared fixtures.
2. **A revoked partner key is never shown to expire.** M2: a key remembered forever passes every
   test; the tests clear the cache by hand. Fix: a test with a faked clock.
3. **The #224 protection is unguarded.** M5: handing over a dataset that shares its index passes.
   Fix: assert the handed-over dataset shares no index or buffers with the loaded one.

**Medium:**
4. The gate never runs on the way to a route in HTTP tests (`gate_off()` everywhere): a refusal
   is never tested as a partner's answer.
5. `keep_as_served`'s crash order, and the served slot keeping its bytes after a newer download.
6. 503 before the first load on `/bulk`; 404/422 before the 503.
7. The loader's stop check in its wait (M3) hidden by a tiny test interval; the slice
   serialisation tested by how the route is written, not by concurrent requests.

**Missing fault tests:** a slow or hanging store during a load; store answers of unexpected
shape at the loader; disk full while writing a value folder; a crash between the gate record and
`keep_as_served`; routes reading during a handover; two partners building one bulk file at once;
memory pressure; a client download that ends short without an error.

**Contract gaps:** the three Leveson items above.

## 7. Summary

A large, fast, mostly strong suite: what partners receive is tested by exact ids, values, status
codes and file names, and the newest code was mutation-tested. Its blind spot is the boundary:
the store is mocked as perfect and unchecked, so the suite cannot see a wrong call, a slow store or
an odd answer, and two promises that protect correctness (key revocation, no shared datasets) are
asserted only by proxy. **The Nygard lens revealed the most gaps.** The most important findings for
partners are Leveson's: warnings that never alarm, and stale data that only `/health` reveals.

**Register-compatible (High):**
- Store mocks unchecked against the real interface — Tier 2; trigger: renaming or changing the
  signature of any `PredictionStoreManager` method the loader or service calls; location
  `tests/conftest.py`, `tests/test_api_endpoints.py`, `tests/test_forecast_loader.py`.
- Partner-key expiry untested — Tier 2; trigger: a change to `_valid_keys` or the key check;
  location `src/views_crafdapi/managers/api.py` (`_check_partner_key`).
- The fresh-read handover unguarded — merges into register C-375.
