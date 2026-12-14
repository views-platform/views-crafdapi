"""The service's own memory, read from the system (#177).

The service runs under a memory limit (`MemoryMax` in its systemd unit). What systemd reports for
it (`MemoryCurrent`, `MemoryPeak`) also counts the system's copies of files the service has read
or written, which the system gives back whenever the program needs memory. So those figures sit
at the limit without saying whether the service is short of memory. Linux reports a process's own
share apart: `RssAnon` and `RssShmem` in `/proc/self/status`, memory the system cannot take back.
That is the number to judge by. It has no peak counter, so `Watch` samples it while a load runs.

Everything here answers None where the system does not say (another operating system, a missing
file): reporting memory must never fail a load or a health check.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)

_STATUS = Path("/proc/self/status")
_CGROUP = Path("/proc/self/cgroup")
_CGROUP_ROOT = Path("/sys/fs/cgroup")


def parse_status(text: str) -> Optional[dict]:
    """`{"own_mb", "mapped_files_mb"}` from the text of `/proc/<pid>/status`, in whole megabytes;
    None when the text does not hold `RssAnon`.

    - `own_mb`: `RssAnon` plus `RssShmem`, what the system cannot take back.
    - `mapped_files_mb`: `RssFile`, the files mapped into the program (the forecast's draws).
      The system can take these back. It is less than what systemd counts as file copies, which
      also holds files read and written without mapping (the bulk files, scratch folders)."""
    kb = {}
    for line in text.splitlines():
        name, _, rest = line.partition(":")
        if name in ("RssAnon", "RssFile", "RssShmem"):
            parts = rest.split()
            if parts and parts[0].isdigit():
                kb[name] = int(parts[0])
    if "RssAnon" not in kb:
        return None
    return {"own_mb": (kb["RssAnon"] + kb.get("RssShmem", 0)) // 1024,
            "mapped_files_mb": kb.get("RssFile", 0) // 1024}


def parse_limit(text: str) -> Optional[int]:
    """The memory limit in whole megabytes from the text of a cgroup's `memory.max`; None for
    `max` (no limit) or anything that is not a number."""
    value = text.strip()
    return int(value) // (1024 * 1024) if value.isdigit() else None


def _limit_files(cgroup_text: str) -> list[Path]:
    """Where memory limits that bind this process are written: its own cgroup's `memory.max` and
    every parent's, from the text of `/proc/self/cgroup` (the line `0::/system.slice/<unit>` of
    the unified hierarchy). A limit set on a parent binds as much as one set on the unit."""
    for line in cgroup_text.splitlines():
        if line.startswith("0::"):
            parts = [p for p in line[3:].strip().split("/") if p]
            return [_CGROUP_ROOT.joinpath(*parts[:n]) / "memory.max" for n in range(len(parts), 0, -1)]
    return []


def read() -> dict:
    """`{"own_mb", "mapped_files_mb", "limit_mb"}` for this process, each None where it cannot
    be read. The limit is the smallest set on the process's cgroup or any parent."""
    found = {"own_mb": None, "mapped_files_mb": None, "limit_mb": None}
    try:
        found.update(parse_status(_STATUS.read_text()) or {})
    except OSError:
        pass
    limits = []
    try:
        for limit_file in _limit_files(_CGROUP.read_text()):
            try:
                limit = parse_limit(limit_file.read_text())
            except OSError:
                continue
            if limit is not None:
                limits.append(limit)
    except OSError:
        pass
    found["limit_mb"] = min(limits) if limits else None
    return found


class Watch:
    """Samples the program's own memory while a block runs, and reports each reading.

        with memory.Watch(note):     # note(own_mb) is called about once a second, and at the end
            load()

    A reading taken after a step has ended misses what the step needed while it ran, and that
    is what gets a service killed. Sampling costs one small file read a second. A reading that
    fails is skipped; the watch never raises into the block."""

    def __init__(self, note: Callable[[int], None], seconds: float = 1.0):
        self._note, self._seconds = note, seconds
        self._done = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _sample(self) -> None:
        try:
            own = read()["own_mb"]
            if own is not None:
                self._note(own)
        except Exception as e:   # never the reason a load fails
            logger.debug("memory could not be sampled: %r", e)

    def _run(self) -> None:
        while not self._done.wait(self._seconds):
            self._sample()

    def __enter__(self) -> "Watch":
        self._thread = threading.Thread(target=self._run, name="memory-watch", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._done.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._sample()
