"""The service loads the forecast itself, before any partner asks (#208, ADR-044).

At start, and then every few minutes, the loader asks the store whether a new forecast or new
recorded deaths have been delivered. When they have, it loads them with the server's own read
key, judges them with the input gate (ADR-047), builds the bulk files, and only then hands the new
data to the routes in one step. A delivery the gate refuses is not handed over: the one already
served stays, or, before the first, every data request answers 503.
Partners are always answered from data that is already loaded; while nothing has been loaded yet
they get a 503.

The loading runs in a worker thread, so requests keep being answered meanwhile. The routes run on
the event loop. The two must never use the same pandas objects at the same time: a pandas index
builds its lookup table on first use, and two threads doing that at once read a half-built table
(measured: 8 wrong answers in 30, #224). So the thread hands over datasets read freshly from the
disk cache, which nothing on the event loop has touched, and after the hand-over it never uses
them again.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from dataclasses import dataclass, replace
from typing import Callable, Optional

from views_crafdapi.forecast.serialize import outcome_table
from views_crafdapi.forecast.serialize.bulk_file import write_bulk_file
from views_crafdapi.gate import Delivery, Gate, Report, Settings
from views_crafdapi.gate.checks import ALL_CHECKS
from views_crafdapi.gate.measurements import MeasurementStore, measure
from views_crafdapi.managers import memory
from views_crafdapi.managers.dataset_service import _served_entry, _withdrawn_by_operator

logger = logging.getLogger(__name__)

# How often the store is asked whether something new was delivered. A delivery arrives once a
# month, so a few minutes' delay is invisible; each check is two small metadata queries.
DEFAULT_CHECK_MINUTES = 5.0

# The server's read key, `crafdapi-server` in the platform registry (views-appwrite). systemd reads
# it from a file of its own, apart from the other APPWRITE_* settings (ADR-044).
SERVER_KEY_ENV = "APPWRITE_CRAFDAPI_SERVER_API_KEY"


def read_server_key() -> Optional[str]:
    """The server's read key, or None, logged, when it is not set: the service then starts but
    never loads, and answers 503. The key itself is never logged."""
    key = (os.getenv(SERVER_KEY_ENV) or "").strip()
    if not key:
        logger.critical("%s is not set: the forecast cannot be loaded", SERVER_KEY_ENV)
        return None
    return key


def check_minutes() -> float:
    """Minutes between checks, from `CRAFDAPI_CHECK_MINUTES`: 1 to 60, else the default."""
    raw = os.getenv("CRAFDAPI_CHECK_MINUTES")
    if not raw:
        return DEFAULT_CHECK_MINUTES
    try:
        value = float(raw)
    except ValueError:
        value = None
    if value is None or not 1.0 <= value <= 60.0:
        logger.warning("CRAFDAPI_CHECK_MINUTES=%r is not a number of minutes from 1 to 60; using %s",
                       raw, DEFAULT_CHECK_MINUTES)
        return DEFAULT_CHECK_MINUTES
    return value


# A delivery that could not be served completely (the newest run refused, by the service or the gate,
# or no history) is tried again at most this often, not at every check: a refused run is several
# gigabytes to read and judge.
RETRY_SECONDS = 3600.0


@dataclass(frozen=True)
class Served:
    """What the routes answer from: one forecast and, if it could be loaded, its history, with
    what /health reports about them, all taken at the hand-over."""

    forecast: object
    history: Optional[object]
    loaded_at: float
    provenance: Optional[dict] = None      # the served run's record (its creation time)
    entry: Optional[dict] = None           # which build wrote the served disk slot
    serving_state: Optional[dict] = None   # degraded or not, when it was handed over
    gate_report: Optional[Report] = None   # what the gate found in it (ADR-047)


class ForecastLoader:
    """Loads with the server key and hands over complete, fresh data to the routes."""

    def __init__(self, dataset_service, disk_cache, bulk_files,
                 server_key: Optional[str], make_manager: Callable[[str], object], *,
                 gate_settings: Settings, measurements: MeasurementStore):
        # A setting missing or wrong is our mistake, not the data's: the service stops at start.
        gate_settings.require_every_check(ALL_CHECKS)
        self._gate_settings = gate_settings
        self._measurements = measurements
        self._gate_report: Optional[Report] = None   # the last delivery judged, served or not
        self._refused: Optional[tuple] = None        # (delivery ids, retry time) of a refused delivery
        self._own_memory_peak_mb: Optional[int] = None   # the highest sampled since start (#177)
        self._service = dataset_service
        self._disk_cache = disk_cache
        self._bulk_files = bulk_files
        self._key = server_key
        self._make_manager = make_manager
        self._served: Optional[Served] = None
        self._seen: Optional[tuple] = None        # the delivery ids last handed over
        self._retry_at: Optional[float] = None    # when an incomplete hand-over is tried again
        self._stopping = threading.Event()
        self._failed_at: Optional[float] = None   # the last check that could not load, if failing

    def served(self) -> Optional[Served]:
        """The data the routes answer from, or None before the first complete load. Read on the
        event loop; replaced in one assignment by the loader."""
        return self._served

    def failing_since(self) -> Optional[float]:
        """When checks started failing to load what was delivered, or None. /health reports it:
        partners are still served the data already loaded, but the newest delivery is not in it."""
        return self._failed_at

    def gate_report(self) -> Optional[Report]:
        """What the gate found in the last delivery it judged, or None before the first. /health
        shows it; an error in it means the delivery judged was refused, in whole or its history."""
        return self._gate_report

    def own_memory_peak_mb(self) -> Optional[int]:
        """The program's own memory at its highest since start, in megabytes: sampled about once
        a second while a load runs, and at every reading given to `note_own_memory`. None before
        the first reading, or where the system does not say."""
        return self._own_memory_peak_mb

    def note_own_memory(self, own_mb: Optional[int]) -> None:
        """Keep the highest reading of the program's own memory (called by the watch during a
        load, and by /health with its own reading)."""
        if own_mb is not None:
            self._own_memory_peak_mb = max(own_mb, self._own_memory_peak_mb or 0)

    def _note_memory(self, step: str) -> None:
        """Log the program's own memory after a heavy step of a load, with the highest sampled
        so far (#177). The line starts with `loader:`, so it is among those read after an
        install. Never raises: a figure that cannot be read is not worth a failed load."""
        try:
            now = memory.read()
            if now["own_mb"] is None:
                return
            self.note_own_memory(now["own_mb"])
            limit = f"{now['limit_mb'] / 1024:.1f} GB" if now["limit_mb"] else "not known"
            logger.info("loader: memory after %s: own %.1f GB now, %.1f GB at its highest since start; "
                        "mapped files %.1f GB; limit %s",
                        step, now["own_mb"] / 1024, self._own_memory_peak_mb / 1024,
                        (now["mapped_files_mb"] or 0) / 1024, limit)
        except Exception as e:
            logger.warning("loader: memory could not be read after %s: %r", step, e)

    def stop(self) -> None:
        """Ask a running load to stop at its next step (at shutdown)."""
        self._stopping.set()

    def refresh(self) -> bool:
        """Load what is new, if anything. Returns True when new data was handed over.

        Never raises: a failure is logged, the data already served stays, and the next check
        tries again. While it runs, the program's own memory is sampled about once a second, so
        the highest a load needed is known even when a step gave it back before it ended (#177).
        """
        if self._key is None or self._stopping.is_set():
            return False
        with memory.Watch(self.note_own_memory):
            return self._refresh()

    def _refresh(self) -> bool:
        try:
            manager = self._make_manager(self._key)
            delivered = self._delivered_ids(manager)
            if self._served is not None and delivered == self._seen and self._refused is not None:
                # The refused delivery is gone from the store and the served one is the newest
                # again: /health reports on what is served, not on a delivery no longer offered.
                self._refused, self._gate_report = None, self._served.gate_report
                self._failed_at = None
            if self._served is not None and delivered == self._seen and (
                    self._retry_at is None or time.time() < self._retry_at):
                return False
            if self._refused is not None and delivered == self._refused[0] and time.time() < self._refused[1]:
                return False   # the gate refused this delivery; judging it again would find the same
            forecast = self._service.get_latest_dataset(manager, self._key, "forecast")
            self._note_memory("the forecast")
            history_failed = False
            try:
                history = self._service.get_latest_dataset(manager, self._key, "historical")
                self._note_memory("the recorded deaths")
            except Exception as e:   # the forecast is still served; see below for which history
                logger.error("loader: the recorded deaths could not be loaded: %s", e)
                history, history_failed = None, True
            (forecast, _), (history, history_provenance) = (self._fresh(forecast, "forecast"),
                                                             self._fresh(history, "historical"))
            if forecast is None or self._stopping.is_set():
                return False
            run_id = (self._service.served_forecast_provenance() or {}).get("run_id")
            delivery, report = self._judge(forecast, history, run_id, history_provenance)
            self._note_memory("the gate")
            self._gate_report = report
            # New recorded deaths that the gate refuses, or that could not be loaded at all, are
            # treated alike: beside an unchanged forecast, the good ones already served stay.
            history_unusable = report.history_refused or history_failed
            if self._served is None and (report.forecast_refused or history_unusable):
                # After a restart: nothing is served, and the newest delivery is refused. Serve
                # the delivery kept apart as served instead, if it still passes (ADR-048). A
                # failure here falls through to the refusal below, so the refused delivery is
                # still judged again only within the hour.
                try:
                    if self._serve_the_kept_delivery(forecast, report, delivered):
                        if history_failed:   # /health: the newest recorded deaths are not in it
                            self._failed_at = time.time()
                        return True
                except Exception as e:
                    logger.error("loader: the delivery kept as served could not be served: %r", e)
            keeps_good_history = (history_unusable and self._served is not None
                                  and self._served.history is not None
                                  and _same_delivery(forecast, self._served.forecast))
            if report.forecast_refused or keeps_good_history:
                # Not handed over. For new recorded deaths that are unusable beside an unchanged
                # forecast, handing over would replace the good ones served now with none.
                self._refused = (delivered, time.time() + RETRY_SECONDS)
                if history_failed and not report.forecast_refused:
                    # Nothing was judged unfit: the newest file could not be loaded. /health says
                    # so through `forecast_loading`, as for any delivery that failed to load.
                    self._failed_at = self._failed_at or time.time()
                    logger.error("loader: the newest recorded deaths could not be loaded; those "
                                 "served before stay, beside forecast %s", getattr(forecast, "source_file_id", None))
                    return False
                self._failed_at = None   # it loaded; it was judged unfit, which /health reports
                logger.error("loader: the gate refused %s %s; %s",
                             "forecast" if report.forecast_refused else "the recorded deaths beside forecast",
                             getattr(forecast, "source_file_id", None),
                             "the delivery served before stays" if self._served else "nothing is served")
                return False
            self._refused = None
            if report.history_refused:   # the forecast is served without it (ADR-046 §5)
                logger.error("loader: the gate refused the recorded deaths; the forecast is served without them")
                history = None
            return self._hand_over(forecast, history, delivery, report,
                                   provenance=self._service.served_forecast_provenance(),
                                   seen=delivered, keep_as_served=True)
        except Exception as e:
            logger.error("loader: loading failed; the data already served stays: %r", e)
            self._failed_at = self._failed_at or time.time()
            return False

    def _serve_the_kept_delivery(self, newest_forecast, newest_report: Report, delivered: tuple) -> bool:
        """After a restart, the newest delivery was refused: hand over the delivery kept in the
        served slots instead, judged again (ADR-048). For a refused forecast, the kept forecast
        and its recorded deaths; for refused recorded deaths beside the same forecast, the newest
        forecast with the kept recorded deaths. Returns True when something was handed over; the
        refusal of the newest delivery stays what /health reports, and it is judged again within
        the hour.

        A kept file the operator has withdrawn since (quarantined, or left off an active approval
        list) is not used (#461): the kept copy must not undo a withdrawal. A withdrawn kept history
        is not replaced here by the newest one: the forecast is served without recorded deaths
        until the next judgement, within the hour."""
        key_hash = self._service.api_key_hash(self._key)
        newest_id = getattr(newest_forecast, "source_file_id", None)
        if newest_report.forecast_refused:
            kept = self._disk_cache.read(key_hash, "forecast", enforce_ttl=False, served=True)
            if kept is None or kept.get("file_id") == newest_id:
                return False
            if _withdrawn_by_operator(kept.get("file_id")):
                logger.error("loader: the forecast kept as served, %s, is withdrawn; it is not served",
                             kept.get("file_id"))
                return False
            forecast, provenance = kept["dataset"], dict(kept.get("provenance") or {})
            entry = _served_entry(kept)
        else:
            # Only beside the same forecast: a new forecast is served without recorded deaths by
            # the normal path, which also keeps it as served.
            if self._disk_cache.served_file_id(key_hash, "forecast") != newest_id or newest_id is None:
                return False
            forecast = newest_forecast
            provenance = dict(self._service.served_forecast_provenance() or {})
            entry = self._service.served_forecast_entry()
        kept_history = self._disk_cache.read(key_hash, "historical", enforce_ttl=False, served=True)
        if kept_history is not None and _withdrawn_by_operator(kept_history.get("file_id")):
            logger.error("loader: the recorded deaths kept as served, %s, are withdrawn; they are not "
                         "served", kept_history.get("file_id"))
            kept_history = None
        if kept_history is None and not newest_report.forecast_refused:
            return False
        history = kept_history["dataset"] if kept_history else None
        history_provenance = dict(kept_history.get("provenance") or {}) if kept_history else {}
        delivery, report = self._judge(forecast, history, provenance.get("run_id"), history_provenance)
        if report.forecast_refused:
            return False
        if report.history_refused:
            history = None
        self._refused = (delivered, time.time() + RETRY_SECONDS)
        self._failed_at = None
        logger.error("loader: the newest delivery is refused; serving the delivery kept as served: "
                     "forecast %s, history %s", getattr(forecast, "source_file_id", None),
                     getattr(history, "source_file_id", None))
        seen = (getattr(forecast, "source_file_id", None) if newest_report.forecast_refused else delivered[0],
                getattr(history, "source_file_id", None))
        # /health keeps reporting the refusal of the newest delivery (set by refresh); the kept
        # delivery's own report goes with it in Served.
        return self._hand_over(forecast, history, delivery, report, provenance=provenance, seen=seen,
                               keep_as_served=False, entry=entry)

    def _hand_over(self, forecast, history, delivery: Delivery, report: Report, *,
                   provenance: Optional[dict], seen: tuple, keep_as_served: bool,
                   entry: Optional[dict] = None) -> bool:
        """Build the bulk files, then hand the delivery to the routes in one step. With
        `keep_as_served`, the delivery also becomes the one kept in the served slots (ADR-048)."""
        if self._stopping.is_set():
            return False
        # The record is read now, before the hand-over: afterwards the routes read these
        # datasets, and this thread must not (see the module's docstring).
        record = self._measure(delivery if history is not None else replace(delivery, history=None))
        self._build_bulk_files(forecast, history)
        self._note_memory("the bulk files")
        if self._stopping.is_set():
            return False
        state = dict(self._service.forecast_serving_state() or {})
        previous = self._served
        self._served = Served(
            forecast=forecast, history=history, loaded_at=time.time(),
            provenance=provenance,
            entry=entry if entry is not None else self._service.served_forecast_entry(),
            serving_state=state,
            gate_report=report,
        )
        self._seen = seen
        # The newest run refused (the last good one served), or no history: try again within
        # the hour, not at every check.
        incomplete = state.get("degraded") or history is None
        self._retry_at = time.time() + RETRY_SECONDS if incomplete else None
        # Keep the previous delivery's files: a download that began before the hand-over may
        # still open one. They go at the next new delivery.
        keep = [(forecast, history)] + ([(previous.forecast, previous.history)] if previous else [])
        try:
            self._bulk_files.remove_other_deliveries(keep)
        except Exception as e:   # a clean-up failure is not a failed load
            logger.error("loader: removing old bulk files failed: %r", e)
        self._failed_at = None
        self._remember(record)
        if keep_as_served:
            self._keep_as_served(forecast, history)
        logger.info("loader: forecast %s and history %s are served",
                    getattr(forecast, "source_file_id", None),
                    getattr(history, "source_file_id", None))
        return True

    def _keep_as_served(self, forecast, history) -> None:
        """Make the served slots hold the delivery just handed over (ADR-048). A failure is
        logged: the delivery is served; only the fallback after a restart is lost."""
        key_hash = self._service.api_key_hash(self._key)
        if not self._disk_cache.keep_as_served(key_hash, "forecast", getattr(forecast, "source_file_id", None)):
            # Never pair the old kept forecast with new recorded deaths: keep none of either.
            logger.error("loader: the served delivery could not be kept on disk; a restart while a "
                         "delivery is refused would serve nothing")
            self._disk_cache.drop_served(key_hash, "forecast")
            self._disk_cache.drop_served(key_hash, "historical")
            return
        if history is None or not self._disk_cache.keep_as_served(
                key_hash, "historical", getattr(history, "source_file_id", None)):
            self._disk_cache.drop_served(key_hash, "historical")

    def _delivered_ids(self, manager) -> tuple:
        """The store's ids of the newest forecast manifest and the newest history file."""
        manifest = manager.get_latest_manifest()
        forecast_id = manifest.get("fileId") if isinstance(manifest, dict) else None
        history_id = manager.get_latest_file_id({"category": "historical"})
        history_id = history_id if isinstance(history_id, str) else None
        # One line per check, naming what each listing found. With the server key it is the
        # request that proves `rows.read` (ADR-044); the download line proves `files.read`.
        logger.info("loader: store listing: newest forecast manifest %s, newest history file %s",
                    forecast_id or "NONE", history_id or "NONE")
        if forecast_id is None:
            # An empty listing looks the same whether nothing was delivered or the key may not
            # read the table. Say both, so neither is taken for a quiet month.
            logger.error("loader: the store listed no forecast delivery: none was delivered, or "
                         "the server key cannot read the delivery table (rows.read)")
        return (forecast_id, history_id)

    def _judge(self, forecast, history, run_id: Optional[str], history_provenance: dict) -> tuple[Delivery, Report]:
        """Run the gate on the loaded delivery, compared with the record of the delivery served
        before. Every finding is logged. A gate that cannot even be built from the delivery raises,
        and the load counts as failed: nothing unjudged is ever handed over."""
        delivery = Delivery.from_datasets(
            forecast, history,
            run_id=run_id,
            history_name=history_provenance.get("filename"),
            previous=self._measurements.latest(),
        )
        report = Gate(self._gate_settings, delivery).run()
        for finding in report.findings:
            log = logger.error if finding.severity == "error" else logger.warning
            log("gate: %s (%s, %s): %s", finding.check, finding.part, finding.severity, finding.message)
        logger.info("gate: %d checks run, %d errors, %d warnings, %d switched off",
                    len(report.checks_run), len(report.errors), len(report.warnings), len(report.not_run))
        return delivery, report

    @staticmethod
    def _measure(delivery: Delivery) -> Optional[dict]:
        """The record of a delivery about to be served, or None, logged, when it cannot be made."""
        try:
            return measure(delivery)
        except Exception as e:   # the delivery is still served; the next comparison is lost, not the data
            logger.error("loader: the record of the delivery could not be made: %r", e)
            return None

    def _remember(self, record: Optional[dict]) -> None:
        """Keep the record of the delivery just served, for the next one to be compared with. Only
        a served delivery is kept: a refused one must never become the one the next is judged by."""
        if record is None:
            return
        try:
            self._measurements.save(record)
        except Exception as e:
            logger.error("loader: the record of the served delivery could not be kept: %r", e)

    def _fresh(self, dataset, category: str) -> tuple:
        """The same delivery read again from the disk cache: new objects that nothing else uses,
        with the provenance stored beside it (the history file's name). Returns (dataset, provenance).

        If the disk holds a different delivery, or none, the loaded dataset shares its pandas
        index with the service's cache, and so possibly with what the routes are reading. It is
        handed over only at the first load, when the routes are reading nothing; later the hand-over
        is refused and tried again at the next check.
        """
        if dataset is None:
            return None, {}
        key_hash = self._service.api_key_hash(self._key)
        disk = self._disk_cache.read(key_hash, category, enforce_ttl=False)
        fresh = disk["dataset"] if disk else None
        if fresh is not None and getattr(fresh, "source_file_id", None) == getattr(dataset, "source_file_id", None):
            return fresh, dict(disk.get("provenance") or {})
        if self._served is None:
            logger.warning("loader: no matching %s on disk; handing over the loaded copy at first load", category)
            return dataset, {}
        raise RuntimeError(f"no matching {category} on disk to hand over safely")

    def _build_bulk_files(self, forecast, history) -> None:
        """Build the bulk files before the hand-over, so no partner waits for one (ADR-046): a
        forecast file per level and outcome always, and a history file where the history holds
        the outcome and has months before the forecast. Without a history the forecast files are still built and served. A file
        that fails is logged and built on its first download instead."""
        for outcome in outcome_table.outcomes(forecast):
            kinds = ["forecast"]
            try:   # a broken history must never keep the forecast from being served (ADR-046 §5)
                if (history is not None and outcome_table.target_for(history, outcome) is not None
                        and outcome_table.recorded_months(forecast, history)):
                    kinds.append("history")
            except Exception as e:
                logger.error("loader: history bulk files for %s not built: %r", outcome, e)
            for level in outcome_table.LEVELS:
                for kind in kinds:
                    if self._stopping.is_set():
                        return
                    source = history if kind == "history" else None
                    try:
                        self._bulk_files.get(
                            forecast, source, level, outcome, kind=kind,
                            build=lambda p, lv=level, oc=outcome, k=kind, h=source: write_bulk_file(
                                p, forecast, h, lv, oc, kind=k),
                        )
                    except Exception as e:
                        logger.error("loader: %s bulk file %s %s not built: %r", kind, level, outcome, e)

    async def run(self, minutes: float) -> None:
        """Check at start, then every `minutes`, in a worker thread. Runs until cancelled. Before
        the first check, what a killed load left in the dataset cache is removed (#243)."""
        try:
            await asyncio.to_thread(self._disk_cache.sweep_scratch)
        except Exception as e:   # a clean-up failure never keeps the service from loading
            logger.error("loader: removing leftover scratch entries failed: %r", e)
        while not self._stopping.is_set():
            await asyncio.to_thread(self.refresh)
            # Wait in short steps, so a stop at shutdown is seen within a second.
            end = time.monotonic() + minutes * 60
            while not self._stopping.is_set() and time.monotonic() < end:
                await asyncio.sleep(min(1.0, end - time.monotonic()))


def _same_delivery(a, b) -> bool:
    """Whether two loaded datasets are the same delivery (the store's id of what they came from)."""
    a_id, b_id = getattr(a, "source_file_id", None), getattr(b, "source_file_id", None)
    return a_id is not None and a_id == b_id

