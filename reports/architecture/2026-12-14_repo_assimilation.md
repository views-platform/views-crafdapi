# views-crafdapi: how the repository works (assimilation, 2026-12-14)

At `development` after PR #420 (v0.12.0 plus a comment cleanup). Every count below was measured on
2026-12-14 unless marked *read* (taken from a document) or *estimated*.

## 1. Repository structure

| Folder | Role |
|---|---|
| `src/views_crafdapi/` | the package: 12,067 lines of Python |
| `src/views_crafdapi/managers/` | the running service: `api.py` (FastAPI app, routes, `/health`), `forecast_loader.py` (loads and hands over each delivery), `dataset_service.py` (downloads and assembles deliveries), `disk_cache.py` (the on-disk slots), `bulk_files.py`, `appwrite/` and `prediction/` (the store) |
| `src/views_crafdapi/gate/` | the input gate (ADR-047): `checks.py`, `gate.py`, `delivery.py`, `report.py`, `settings.py`, `gate.toml`, `measurements.py` |
| `src/views_crafdapi/forecast/` | delivery reading (`ingestion/`), summaries and aggregation (`summarize/`, `aggregate/`), the served tables (`serialize/`: `outcome_table.py`, `bulk_file.py`, `schema.py`), geography |
| `src/views_crafdapi/data/` | the pandas-based dataset classes (`ForecastDataset`, `_GridDataset`) and the on-disk value format |
| `src/views_crafdapi/` (top) | the partner client (`client.py`), notebook helpers (`plotting.py`, `data_checks.py`, `time.py`), the smoke test (`smoke.py`), preflight (`preflight.py`) |
| `tests/` | 21,311 lines; 1,402 test functions; 1,792 test cases with parameters |
| `deployment/` | the systemd unit, runbook, monitoring, bootstrap |
| `scripts/` | smoke, preflight, deploy-tag checkout, served-against-delivered check |
| `docs/` | ADRs (`docs/ADRs/active/`, 001–048), intent contracts (`docs/CICs/`), API docs, data-source descriptions |
| `notebooks/` | the analyst's notebooks |
| `apis/`, `graphify-out/` | local caches only; not in git |

**Entry points.** The service: `uvicorn views_crafdapi.managers.api:create_app --factory`, one
process, from `deployment/views-crafdapi.service` (memory limit 24 GB, no swap). Operators:
`scripts/smoke.py`, `scripts/preflight_run.py`. Partners: `views_crafdapi.client`.

## 2. Dependencies

- **External:** FastAPI/Starlette/uvicorn, the Appwrite SDK (19.2.0), pandas, numpy, pyarrow,
  views-frames (summaries and frame transport), filelock, cachetools, PyYAML, requests, pydantic.
- **Internal direction:** `managers` → `gate`, `forecast`, `data`; `gate` → `forecast`; `preflight` →
  `managers`, `forecast`, `data`. **`data` and `forecast` import each other** (13 imports one way,
  3 the other): a cycle.
- **Outside the repository:** the Appwrite project `crafdapi` (the store: manifests, shards,
  sidecars, history files, partner keys); views-models and views-postprocessing (who deliver);
  views-datafactory (the recorded deaths); the platform registry (pinned contract version,
  `seam_contract.py`).

## 3. Execution flow

1. **Start.** `create_app` builds `CrafdApiManager`: the caches, `DatasetService`, `BulkFiles`, the
   gate's settings (checked at once: a bad `gate.toml` stops the service), and `ForecastLoader`.
   The lifespan starts `ForecastLoader.run` as a task. Data routes answer 503 until the first
   hand-over.
2. **Every 5 minutes** (`CRAFDAPI_CHECK_MINUTES`), in a worker thread, `ForecastLoader.refresh`:
   1. asks the store for the newest forecast manifest and history file (`_delivered_ids`);
   2. skips if nothing is new, or if the same delivery was refused within the hour;
   3. `DatasetService.get_latest_dataset`: the forecast from its manifested wire run, assembled a
      month at a time into the disk cache's newest slot (`WireRunAssembler`); the recorded deaths
      from the newest loose parquet file, streamed into its slot;
   4. reads both back fresh from disk (`_fresh`);
   5. **the gate** judges them, against the record of the delivery served before;
   6. refused forecast: not handed over. After a restart, the delivery kept in the served slot is
      judged and served instead (ADR-048). Refused history alone: the forecast is served without it,
      or beside an unchanged forecast the good history stays;
   7. builds the bulk files (`_build_bulk_files`), hands over one `Served` snapshot, keeps the
      record, makes the served slots hold this delivery.
3. **Requests.** `/bulk/{kind}/{level}/{outcome}` streams a prebuilt parquet; `/slice/{level}/{outcome}`
   computes a slice from the served snapshot within a size budget; `/health` reports store
   reachability, freshness, serving state, the gate's report and the served run; `/version`,
   `/ping`. Partner keys are checked against the store and remembered for a minute.

## 4. Core data structures

- **`ForecastDataset`** (`data/handlers/forecast_dataset.py`): a pandas index and geo table plus
  per-target `(rows, draws)` numpy stores, memory-mapped from a disk value folder.
- **Disk cache slots** (`disk_cache.py`): per kind, a newest slot and a served slot, each a value
  folder plus a meta JSON (file id, provenance, the build that wrote it).
- **`Served`** (`forecast_loader.py`): the one snapshot routes read: forecast, history, provenance,
  serving state, gate report. Replaced in one assignment.
- **Gate:** `Delivery` (numpy-only view), `Finding`/`Report`, `Settings` from `gate.toml`, and the
  per-delivery record (`measurements.py`, the newest three, JSON).
- **Bulk files:** one parquet per kind (forecast/history), level and outcome, named by delivery.

## 5. Invariants and assumptions

| Invariant | Where it holds | How it could fail silently |
|---|---|---|
| The loader thread never touches a dataset after handing it over; routes never touch one being loaded | `forecast_loader.py` docstring; `_fresh` re-reads from disk | Nothing enforces it. A new code path reading `Served` objects in the thread brings back the measured race of #224 (wrong answers). |
| One process | the unit starts uvicorn without `--workers` | A second worker would load and judge every delivery twice and double memory. |
| A slot's meta is deleted before its data, and data replaced by rename | `disk_cache.write`, `write_value_dir`, `keep_as_served` | A writer that edits files in place would also change the served slot's hard-linked files. |
| The served and newest slots are on one filesystem | both in `cache/datasets/` | A cache folder split across filesystems breaks the hard links; the served slot is then dropped (logged). |
| UCDP's update arrives about the 20th; the newest recorded month is usually stray | the gate's month checks; `docs/data_sources/recorded_deaths_ucdp.md` | A change in UCDP's schedule; the data check of #415 limits the damage. |
| `gate.toml` lists every check | checked at start | — (fails loudly) |
| Forecasts come only from manifested wire runs; history still from loose files | `dataset_service.py` | History as draws will change this path (read: maintainer, December 2026). |

## 6. Tests

- **Run 2026-12-14:** 1,792 passed, 4 skipped, 0 failed (100 to 135 s).
- **Coverage, lines and branches:** 92.5% overall. Lowest: `data/handlers/grid_dataset.py` 77.0%,
  `managers/log.py` 78.1%, `managers/appwrite/metadata.py` 79.7%, `managers/prediction/manager.py`
  85.5%, `managers/appwrite/manager.py` 86.9%. The gate's modules are 100% except `checks.py`
  and `delivery.py` (high 90s).
- **Layers (file markers):** data 35 files, HTTP 3, infrastructure 33, audit 4.
- **Mutation-tested this month:** the gate's checks, the loader's gate wiring and ADR-048's
  restart tests, each by an independent audit; survivors were closed.
- **Not tested here:** behaviour at 1,024 draws on the service's own path (the disk needed is
  about 29 GB per delivery; measured only on the server); memory at the limit; the store's real
  permissions (tested on the server by the smoke test).
- **Intent contracts** (`docs/CICs/`) exist for nine classes. There is none for `ForecastLoader`,
  the gate, `BulkFiles` or `CrafdDiskCacheManager`; those rely on docstrings.

## 7. Technical risks (ordered by what would change a maintainer's next step)

| ID | Tier | Risk | Trigger | Location |
|---|---|---|---|---|
| R1 | 2 | **Memory at the limit.** `MemoryPeak` reached 24 GiB, the limit, at both installs; `MemoryCurrent` 23 GB. Both count file copies; the program's own share was never read. If it is near the limit, a heavier delivery is killed, restarted and killed again. | a delivery with more draws, targets or months | `deployment/views-crafdapi.service`; tracked #409 |
| R2 | 2 | **The thread-safety rule is a convention.** Routes and the loader must not share pandas objects; nothing enforces it. | any change to the loader or `Served` | `managers/forecast_loader.py` |
| R3 | 3 | **The gate's limits rest on four deliveries.** | each monthly delivery | `gate/gate.toml`; tracked #409 |
| R4 | 3 | **The first install of v0.12.0+ while a delivery is refused has no served slot** (documented in the runbook). | an install during a refusal | `deployment/RELEASE_RUNBOOK.md` §3 |
| R5 | 3 | **`data` and `forecast` import each other.** | a change to the dataset classes | `data/handlers/*`, `forecast/*` |
| R6 | 3 | **Complexity in the busiest code:** `_register_routes` 43, `get_latest_dataset` 40, `ForecastDataset.summarize` 27. | every route or `/health` change | tracked #421, #423 |
| R7 | 3 | **History still arrives as a loose file** on a separate download path; history as draws will rewrite it. | the history-as-draws delivery | `managers/dataset_service.py`; tracked #423 |
| R8 | 4 | **Contracts missing for the newest classes** (loader, gate, disk cache, bulk files). | a contract-based review (`/test-review`) | `docs/CICs/` |
| R9 | 4 | **Low coverage in the pandas grid class** (77%). | changes before it is replaced | `data/handlers/grid_dataset.py`; tracked #423 |

Not code risks, but they decide what partners get: the forecast's large expected deaths in quiet
places (views-models#807), and no correct run since the gate was installed (views-models#805).

## 8. Summary

crafdapi is a single-process FastAPI service that serves one monthly forecast and its recorded
deaths to partner organisations. A loader thread checks the Appwrite store every five minutes,
downloads a new delivery into an on-disk cache, judges it with a configurable input gate, builds
the bulk files, and hands one immutable snapshot to the routes; a refused delivery leaves the
previous one served, also across restarts. The code is well tested (1,792 tests, 92.5% coverage,
the newest parts mutation-tested). Its weak points are operational (memory at the limit, a
thread-safety rule enforced by convention) and structural (three very complex functions in the
busiest files, an import cycle, and contracts that stop short of the newest classes).
