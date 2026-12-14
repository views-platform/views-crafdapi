"""Disk-based cache for ForecastDataset VALUES with file-locking and schema versioning.

Persists the dataset's **value** (the `(N,S)` frame store + geo table + index + manifest,
via `ForecastDataset.to_value`/`from_value`), NOT a pickled object — so there is no
`pickle.load` on the cache read path and the cache version no longer
churns with the class signature. Extracted from CrafdApiManager.
"""

import hashlib
import hmac
import json
import logging
import os
import secrets
import shutil
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from views_crafdapi.data.handlers import ForecastDataset

import filelock

from views_crafdapi.version import installed_version

logger = logging.getLogger(__name__)

# S6a (#208): `source_kind` + `provenance` round-trip so a disk-served forecast keeps its kind
# (the §4.4 zero-manifest guard) and its lineage. Listing them here also auto-bumps
# CACHE_SCHEMA_VERSION (see _derive_cache_schema_version), invalidating pre-S6 caches on read.
_META_FIELDS = ("columns", "file_id", "provenance", "rows", "source_kind", "timestamp", "ttl_days")
# #170: `written_by` names the build that wrote the slot, so /health can say whether the
# entry being served was produced by the code now running. Deliberately NOT in the fingerprint:
# `read` tolerates its absence (a slot from an older build reads as written_by None), and
# bumping the schema would delete every slot on deploy — the last-good copy included.
_OPTIONAL_META_FIELDS = ("written_by",)
# The version of the code in THIS process, fixed at import. `installed_version()` reads the
# checkout on disk, which a deploy changes before the restart: read at write time, a still-running
# old build would stamp its slots with the new version — the false "fix is in effect" this is for.
_RUNNING_VERSION = installed_version()


def _derive_cache_schema_version() -> int:
    """Derive the cache schema version from the metadata sidecar layout + the on-disk
    VALUE format version (`value_format._VALUE_SCHEMA_VERSION`).

    Depends on the stable `data.value_format` leaf, not the volatile `ForecastDataset`
    module (the S11 SDP-inversion fix). Decoupled from `ForecastDataset.__init__`'s
    signature: a class rename/refactor no longer invalidates the cache —
    only an actual change to the meta layout or the persisted value format does.
    """
    from views_crafdapi.data.value_format import _VALUE_SCHEMA_VERSION

    fingerprint = f"{_META_FIELDS}|{_VALUE_SCHEMA_VERSION}"
    return int(hashlib.sha256(fingerprint.encode()).hexdigest()[:8], 16)


CACHE_SCHEMA_VERSION: int = _derive_cache_schema_version()

_DEFAULT_TTL_SECONDS: int = int(3.5 * 7 * 24 * 3600)  # 3.5 weeks


class CrafdDiskCacheManager:
    """Manages dataset-value caching on local disk with file-locking and TTL."""

    _SALT_FILE = ".partition_salt"

    def __init__(
        self,
        cache_dir: Path,
        ttl_seconds: int = _DEFAULT_TTL_SECONDS,
    ) -> None:
        self._cache_dir = cache_dir
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._ttl_seconds = ttl_seconds
        self._one_process_lock: Optional[filelock.FileLock] = None   # taken by sweep_scratch
        self._salt_cache: Optional[bytes] = None
        # Resolve the partition salt once, at construction (startup), so _partition() stays a pure,
        # non-raising computation on the per-request serve path (#341 review, finding 1).
        self._salt()

    @property
    def ttl_seconds(self) -> int:
        return self._ttl_seconds

    @property
    def cache_dir(self) -> Path:
        return self._cache_dir

    def _salt(self) -> bytes:
        """The server-side partition salt — read-or-created once, stored beside the cache
        (``.partition_salt``). Write-once and shared by every worker on this box, so the partition
        label is stable across workers and restarts (#323). Resolved eagerly at construction so
        ``_partition`` never does I/O on the per-request serve path.

        If the salt cannot be read/created (read-only dir, ENOSPC, lock timeout) the cache **degrades
        to a process-local ephemeral salt** — a cold cache, never a 500 (#341 review, finding 1). The
        salt file must survive a cache-dir clear: deleting it under running workers splits the
        partition namespace until they restart (#341 review, finding 3)."""
        if self._salt_cache is not None:
            return self._salt_cache
        salt_path = self._cache_dir / self._SALT_FILE
        try:
            lock = filelock.FileLock(str(salt_path) + ".lock", timeout=30)
            with lock:
                if salt_path.exists():
                    self._salt_cache = salt_path.read_bytes()
                else:
                    salt = secrets.token_bytes(32)
                    tmp = salt_path.with_name(self._SALT_FILE + ".tmp")
                    tmp.write_bytes(salt)
                    os.replace(tmp, salt_path)
                    self._salt_cache = salt
        except Exception as e:
            logger.warning(
                "partition salt unavailable (%s); using an ephemeral per-process salt "
                "(disk cache degrades to cold, never a 500)", e
            )
            self._salt_cache = secrets.token_bytes(32)
        return self._salt_cache

    def _partition(self, api_key_hash: str) -> str:
        """The on-disk partition label for a caller. Derived from the caller's key-hash via the
        server-side salt (HMAC-SHA256) so the label is neither the key material nor derivable
        from it without the salt (#323). Deterministic — same key-hash -> same label; distinct
        key-hashes -> distinct labels."""
        return hmac.new(self._salt(), api_key_hash.encode(), hashlib.sha256).hexdigest()[:16]

    _ONE_PROCESS_LOCK = ".one_process.lock"   # held by the process that swept at start (#243)

    # ADR-048: each kind of data has two slots. The newest slot holds the delivery as last
    # downloaded; the served slot holds the delivery partners are getting, and changes only when
    # the loader hands a delivery over (keep_as_served). Both share one lock.
    SERVED = "_served"

    def _value_dir(self, api_key_hash: str, category: str, slot: str = "") -> Path:
        return self._cache_dir / f"{self._partition(api_key_hash)}_{category}{slot}_value"

    def _meta_path(self, api_key_hash: str, category: str, slot: str = "") -> Path:
        return self._cache_dir / f"{self._partition(api_key_hash)}_{category}{slot}_meta.json"

    def _lock_path(self, api_key_hash: str, category: str) -> Path:
        return self._cache_dir / f"{self._partition(api_key_hash)}_{category}.lock"

    def _cleanup_legacy_label(self, api_key_hash: str, category: str) -> None:
        """Remove pre-#323 cache entries labelled by the RAW key-hash (the old, unsalted scheme),
        now that the label is salted. Best-effort — a cache is re-derivable; never fatal."""
        if self._partition(api_key_hash) == api_key_hash:  # astronomically unlikely collision
            return
        for suffix in ("_value", "_meta.json", ".lock", "_dataset.pkl"):
            self._cleanup(self._cache_dir / f"{api_key_hash}_{category}{suffix}")

    def read(self, api_key_hash: str, category: str,
             enforce_ttl: bool = True, served: bool = False) -> Optional[Dict[str, Any]]:
        """Read a dataset reconstructed from its disk-cached value: the newest slot, or with
        ``served=True`` the served slot (ADR-048).

        An entry older than the TTL is a **miss, not a deletion** (#157). The slot is the
        only copy of the last-good run, and the last-good fallback is bounded by the freshness SLA
        (ADR-033 §6), not by this TTL — so it reads with ``enforce_ttl=False``. Deleting on expiry
        silently cut its 45-day window to the 24.5-day TTL in two ways: the fallback's own read
        deleted the slot (a refused run), and with no manifest at all the ordinary disk-tier read
        ran first and deleted it (NoRun). Both paths need the slot to survive expiry, so the
        deletion is gone, not merely skipped for one caller. One slot per (key, category) is
        overwritten on the next write, so leaving an expired one in place costs nothing. A
        schema-version mismatch still deletes: that slot cannot be loaded at all.

        Returns:
            Dict with 'dataset', 'file_id', 'timestamp', 'source_kind', 'provenance' and
            'written_by' (the version of the build that wrote the slot), or None on a miss:
            absent, expired, lock contention, or a slot that cannot be loaded (logged at error,
            e.g. a geo table written by an older schema).
        """
        from views_crafdapi.data.handlers import ForecastDataset

        slot = self.SERVED if served else ""
        value_dir = self._value_dir(api_key_hash, category, slot)
        meta_path = self._meta_path(api_key_hash, category, slot)
        lock_path = self._lock_path(api_key_hash, category)

        if not value_dir.exists() or not meta_path.exists():
            return None

        try:
            lock = filelock.FileLock(lock_path, timeout=30)
            with lock:
                with open(meta_path, "r") as f:
                    meta = json.load(f)

                cached_version = meta.get("schema_version")
                if cached_version != CACHE_SCHEMA_VERSION:
                    logger.warning(
                        "Disk cache schema version mismatch for %s: "
                        "expected %s, found %s. Invalidating.",
                        category,
                        CACHE_SCHEMA_VERSION, cached_version,
                    )
                    self._cleanup(value_dir, meta_path)
                    return None

                cache_age = time.time() - meta.get("timestamp", 0)
                if enforce_ttl and cache_age > self._ttl_seconds:
                    logger.info(
                        "Disk cache expired for %s (age: %.1f days); kept for the "
                        "SLA-bounded last-good fallback",
                        category, cache_age / 86400,
                    )
                    return None

                # S6b-1 (#208): mmap the sample store so a disk-served run pages on demand rather
                # than loading the whole (N,S) block resident — combined with per-month serving
                # (summarize streams months), this keeps the serve-side working set to ~one
                # month. Read-only; every serving read copies (astype/fancy-index) before any math.
                # (POSIX: an in-flight serve's memmap survives a concurrent cache-invalidation
                # rmtree — the unlinked inode stays live until the mapping is GC'd. Host is Linux.)
                dataset = ForecastDataset.from_value(value_dir, mmap=True)
                # Which delivery this is, for files built from it (`BulkFiles`, #203). Copies
                # of the dataset keep it.
                dataset.source_file_id = meta.get("file_id")

            # #168: the bytes passed the plausibility checks when they were written; nothing since has
            # checked they still do. Re-run the same gate, so a disk read can never serve what
            # ingest would refuse. Every caller inherits it, including the last-good fallback
            # (which then answers 503) and the post-adopt read-backs. Outside the lock: the scan
            # takes ~1-2 s, and the memmap keeps reading these bytes even if a writer replaces
            # the slot meanwhile (see above). A failing slot is refused but KEPT: the next ingest
            # overwrites it anyway, it is the evidence of what went wrong, and deleting it would
            # destroy the only last-good copy if a later release tightened a rule.
            try:
                dataset.validate_value_plausibility()
                dataset.validate_metadata_plausibility()
            except ValueError as e:
                logger.error(
                    "Disk cache slot %s fails the plausibility gate; refusing it "
                    "(kept for inspection): %s",
                    category, e,
                )
                return None

            logger.info(
                "Disk cache hit for %s (file_id: %s, age: %.1f days)",
                category,
                meta.get("file_id"), cache_age / 86400,
            )
            return {
                "dataset": dataset,
                "file_id": meta.get("file_id"),
                "timestamp": meta.get("timestamp"),
                # S6a (#208): default legacy so a pre-S6 meta (should already be invalidated by
                # the schema bump) still repopulates a safe kind; provenance may be absent.
                "source_kind": meta.get("source_kind", "legacy"),
                "provenance": meta.get("provenance"),
                "written_by": meta.get("written_by"),
            }
        except filelock.Timeout:
            logger.warning("Disk cache lock for %s held by another worker; treating as a miss",
                           category)
            return None
        except Exception as e:
            # A slot that exists but cannot be loaded (corrupt, or an old-schema geo table)
            # is a miss: the normal tier rebuilds from source; the last-good fallback answers 503.
            # Logged at error with the traceback: it is never expected.
            logger.error("Disk cache slot %s is unloadable, treating as a miss: %s",
                         category, e, exc_info=True)
            return None

    def write(self, api_key_hash: str, category: str, dataset: "ForecastDataset", file_id: str,
              source_kind: str = "legacy", provenance: Optional[Dict[str, Any]] = None) -> bool:
        """Write a dataset's VALUE to disk cache (no pickle).

        S6a (#208): ``source_kind`` ("wire"/"legacy") and ``provenance`` round-trip through the
        meta so a disk-served forecast restores the §4.4 cache-identity kind and its lineage.

        Returns:
            True if successful, False otherwise.
        """
        value_dir = self._value_dir(api_key_hash, category)
        tmp_dir = self._cache_dir / f"{self._partition(api_key_hash)}_{category}_value.tmp"
        meta_path = self._meta_path(api_key_hash, category)
        lock_path = self._lock_path(api_key_hash, category)

        try:
            lock = filelock.FileLock(lock_path, timeout=30)
            with lock:
                self._cleanup_legacy_label(api_key_hash, category)
                # Write to a temp dir then atomically rename into place, so a crashed
                # write never leaves a torn value dir for the next reader.
                if tmp_dir.exists():
                    shutil.rmtree(tmp_dir)
                dataset.to_value(tmp_dir)
                # #157: drop the old meta BEFORE the old data, so a kill anywhere below
                # leaves "no meta" (a miss), never the new arrays under the previous run's identity.
                meta_path.unlink(missing_ok=True)
                if value_dir.exists():
                    shutil.rmtree(value_dir)
                os.replace(tmp_dir, value_dir)

                meta = {
                    "schema_version": CACHE_SCHEMA_VERSION,
                    "file_id": file_id,
                    "timestamp": time.time(),
                    "rows": len(dataset.dataframe),
                    "columns": list(dataset.dataframe.columns),
                    "ttl_days": self._ttl_seconds / 86400,
                    "source_kind": source_kind,
                    "provenance": provenance,
                    "written_by": _RUNNING_VERSION,
                }
                self._write_meta(meta_path, meta)

                logger.info(
                    "Wrote disk cache for %s (file_id: %s, rows: %d)",
                    category, file_id, len(dataset.dataframe),
                )
                return True
        except Exception as e:
            logger.warning("Failed to write disk cache: %s", e)
            return False

    def keep_as_served(self, api_key_hash: str, category: str, file_id: Optional[str] = None) -> bool:
        """Make the served slot hold what the newest slot holds now (ADR-048). The files are
        hard-linked, not copied: no time and no disk space while both slots hold one delivery. A
        later download replaces the newest slot by removing its names and renaming new files into
        place, never by writing into the old files, so the served slot's files stay as they were.
        The previous served delivery is deleted: at most two deliveries of a kind are kept.
        With `file_id`, only when the newest slot holds that delivery. Returns False, logged, when
        it could not be done; the newest slot is then unchanged."""
        value_dir, meta_path = self._value_dir(api_key_hash, category), self._meta_path(api_key_hash, category)
        served_dir = self._value_dir(api_key_hash, category, self.SERVED)
        served_meta = self._meta_path(api_key_hash, category, self.SERVED)
        tmp_dir = self._cache_dir / f"{self._partition(api_key_hash)}_{category}{self.SERVED}_value.tmp"
        try:
            with filelock.FileLock(self._lock_path(api_key_hash, category), timeout=30):
                if not value_dir.exists() or not meta_path.exists():
                    return False
                with open(meta_path) as f:
                    meta = json.load(f)
                if file_id is not None and meta.get("file_id") != file_id:
                    logger.error("Not keeping %s as served: the newest slot holds %s, not %s",
                                 category, meta.get("file_id"), file_id)
                    return False
                if tmp_dir.exists():
                    shutil.rmtree(tmp_dir)
                shutil.copytree(value_dir, tmp_dir, copy_function=os.link)
                served_meta.unlink(missing_ok=True)   # the meta goes before the data
                if served_dir.exists():
                    shutil.rmtree(served_dir)
                os.replace(tmp_dir, served_dir)
                self._write_meta(served_meta, meta)
                logger.info("Kept %s %s as the served delivery", category, meta.get("file_id"))
                return True
        except Exception as e:
            logger.error("Could not keep %s as the served delivery: %r", category, e)
            self._cleanup(tmp_dir)
            return False

    def served_file_id(self, api_key_hash: str, category: str) -> Optional[str]:
        """The store id of the delivery in the served slot, from its meta alone, or None."""
        try:
            with open(self._meta_path(api_key_hash, category, self.SERVED)) as f:
                return json.load(f).get("file_id")
        except (OSError, ValueError):
            return None

    def drop_served(self, api_key_hash: str, category: str) -> None:
        """Remove the served slot of a kind (nothing of it is served any more)."""
        try:
            with filelock.FileLock(self._lock_path(api_key_hash, category), timeout=30):
                self._cleanup(self._meta_path(api_key_hash, category, self.SERVED),
                              self._value_dir(api_key_hash, category, self.SERVED))
        except Exception as e:
            logger.error("Could not remove the served %s: %r", category, e)

    def sweep_scratch(self) -> int:
        """Remove what a killed load left in the cache folder: every entry whose name ends in
        `.tmp` (staging folders, half-written slots, half-written meta files, a half-written
        salt). Call it once, when the service starts and before the first load: nothing of this
        process is being written then. A forecast's staging folder is tens of gigabytes; without
        this each kill during a load leaves one behind for good (#243).

        Another process may be writing in the same folder (a second service started by hand), and
        its scratch entries look the same. So the sweep first takes a lock on the folder, held
        for as long as this object lives; if another process holds it, nothing is removed and an
        error says so. Returns how many entries are really gone; what could not be removed is
        logged as an error."""
        if self._one_process_lock is None:
            lock = filelock.FileLock(self._cache_dir / self._ONE_PROCESS_LOCK)
            try:
                lock.acquire(timeout=0)
            except filelock.Timeout:
                logger.error("Another process uses the dataset cache %s: its scratch entries are left "
                             "alone, and so are any a killed load left behind", self._cache_dir)
                return 0
            self._one_process_lock = lock
        removed, remaining = 0, []
        for entry in self._cache_dir.glob("*.tmp"):
            self._cleanup(entry)
            if entry.exists():
                remaining.append(entry.name)
            else:
                removed += 1
        if removed:
            logger.warning("Removed %d scratch entries a stopped load left in the dataset cache", removed)
        if remaining:
            logger.error("%d scratch entries in the dataset cache could not be removed: %s",
                         len(remaining), sorted(remaining)[:10])
        return removed

    def staging_dir(self, api_key_hash: str, category: str) -> Path:
        """S6b-2 (#208): a same-filesystem staging dir the wire assembler writes into, so
        :meth:`write_value_dir` can adopt it with an atomic ``os.replace``. **Unique per call**
        (uuid) so concurrent ingests — and :meth:`write`'s own ``_value.tmp`` — never share or
        clobber this path; the caller must :meth:`discard_staging` it on any failure path."""
        staging = self._cache_dir / f"{self._partition(api_key_hash)}_{category}_value.{uuid.uuid4().hex}.tmp"
        staging.mkdir(parents=True, exist_ok=True)
        return staging

    def discard_staging(self, staging_dir: Path) -> None:
        """Remove a staging dir — a no-op once :meth:`write_value_dir` has adopted (moved) it, so
        a failed assembly never leaks its full-N preallocated ``values.npy``."""
        shutil.rmtree(staging_dir, ignore_errors=True)

    def write_value_dir(self, api_key_hash: str, category: str, value_dir_src: Path, file_id: str,
                        rows: int, columns: Optional[list] = None, source_kind: str = "wire",
                        provenance: Optional[Dict[str, Any]] = None) -> bool:
        """S6b-2 (#208): adopt an ALREADY-assembled value-dir (written by the wire assembler,
        month-by-month) into the cache slot — the streaming counterpart of :meth:`write`, which
        would need a full in-RAM dataset to call ``to_value``. Atomic rename + meta write; keyed
        on ``file_id`` (the manifest fileId) exactly like :meth:`write`."""
        value_dir = self._value_dir(api_key_hash, category)
        meta_path = self._meta_path(api_key_hash, category)
        lock_path = self._lock_path(api_key_hash, category)
        try:
            lock = filelock.FileLock(lock_path, timeout=30)
            with lock:
                self._cleanup_legacy_label(api_key_hash, category)
                meta_path.unlink(missing_ok=True)  # before the data — see `write`
                if value_dir.exists():
                    shutil.rmtree(value_dir)
                os.replace(value_dir_src, value_dir)  # atomic (same filesystem)
                meta = {
                    "schema_version": CACHE_SCHEMA_VERSION,
                    "file_id": file_id,
                    "timestamp": time.time(),
                    "rows": rows,
                    "columns": list(columns) if columns is not None else [],
                    "ttl_days": self._ttl_seconds / 86400,
                    "source_kind": source_kind,
                    "provenance": provenance,
                    "written_by": _RUNNING_VERSION,
                }
                self._write_meta(meta_path, meta)
                logger.info(
                    "Adopted disk cache value-dir for %s (file_id: %s, rows: %d)",
                    category, file_id, rows,
                )
                return True
        except Exception as e:
            logger.warning("Failed to adopt disk cache value dir: %s", e)
            return False

    def check_file_id(self, api_key_hash: str, category: str, expected_file_id: str) -> bool:
        """Check if disk cache has the expected file_id (for cache invalidation)."""
        meta_path = self._meta_path(api_key_hash, category)
        if not meta_path.exists():
            return False
        try:
            with open(meta_path, "r") as f:
                meta = json.load(f)
            return meta.get("file_id") == expected_file_id
        except Exception as e:
            logger.warning("Failed to check disk cache file_id: %s", e)
            return False

    @staticmethod
    def _write_meta(meta_path: Path, meta: Dict[str, Any]) -> None:
        """Write the sidecar atomically: a reader — including the lock-free ``check_file_id`` —
        sees the previous state (here: no meta) or the complete new one, never a torn file."""
        tmp = meta_path.with_name(meta_path.name + ".tmp")
        try:
            with open(tmp, "w") as f:
                json.dump(meta, f)
                f.flush()
                os.fsync(f.fileno())  # the old meta is already gone, so this is the only copy
            os.replace(tmp, meta_path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    @staticmethod
    def _cleanup(*paths: Path) -> None:
        for p in paths:
            try:
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    p.unlink(missing_ok=True)
            except Exception as err:
                logger.warning("Failed to clean stale cache entry: %s", err)
