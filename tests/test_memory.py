"""#177: the service reports its own memory, apart from the file copies systemd counts with it."""

import sys
import threading
import time

import pytest

from views_crafdapi.managers import memory

linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc")

# As the server's kernel writes it (shortened), and as its memory limit file holds 24 GiB.
STATUS = """Name:\tuvicorn
VmPeak:\t30123456 kB
VmHWM:\t25165824 kB
VmRSS:\t24117248 kB
RssAnon:\t 4194304 kB
RssFile:\t19398656 kB
RssShmem:\t  524288 kB
Threads:\t12
"""


def test_the_programs_own_share_and_the_mapped_files_are_told_apart():
    """Own = what the system cannot take back: 4 GB of its own plus 0.5 GB shared."""
    assert memory.parse_status(STATUS) == {"own_mb": 4608, "mapped_files_mb": 18944}


@pytest.mark.parametrize("text", ["", "Name:\tuvicorn\nVmRSS:\t100 kB\n", "RssAnon:\tmany kB\n"])
def test_a_status_without_the_figure_gives_none(text):
    assert memory.parse_status(text) is None


def test_figures_missing_from_the_status_count_as_zero():
    assert memory.parse_status("RssAnon:\t2048 kB\n") == {"own_mb": 2, "mapped_files_mb": 0}


@pytest.mark.parametrize("text, expected", [("25769803776\n", 24576), ("max\n", None), ("", None), ("-1", None)])
def test_the_limit(text, expected):
    assert memory.parse_limit(text) == expected


def test_limits_are_looked_for_on_the_unit_and_on_every_parent():
    paths = [str(p) for p in memory._limit_files("0::/system.slice/views-crafdapi.service\n")]
    assert paths == ["/sys/fs/cgroup/system.slice/views-crafdapi.service/memory.max",
                     "/sys/fs/cgroup/system.slice/memory.max"]
    assert memory._limit_files("12:memory:/old/style\n") == []
    # The unified line is not always the first one.
    mixed = "12:memory:/old/style\n1:name=systemd:/x\n0::/system.slice/unit\n"
    assert [p.name for p in memory._limit_files(mixed)] == ["memory.max", "memory.max"]
    assert memory._limit_files(mixed)[0].parent.name == "unit"


def _fake_system(tmp_path, monkeypatch, unit_limit, parent_limit):
    status, cgroup = tmp_path / "status", tmp_path / "cgroup"
    (tmp_path / "slice" / "unit").mkdir(parents=True, exist_ok=True)
    status.write_text(STATUS)
    cgroup.write_text("0::/slice/unit\n")
    (tmp_path / "slice" / "unit" / "memory.max").write_text(unit_limit)
    (tmp_path / "slice" / "memory.max").write_text(parent_limit)
    monkeypatch.setattr(memory, "_STATUS", status)
    monkeypatch.setattr(memory, "_CGROUP", cgroup)
    monkeypatch.setattr(memory, "_CGROUP_ROOT", tmp_path)


def test_reading_gives_all_three(tmp_path, monkeypatch):
    _fake_system(tmp_path, monkeypatch, "25769803776\n", "max\n")
    assert memory.read() == {"own_mb": 4608, "mapped_files_mb": 18944, "limit_mb": 24576}


def test_a_smaller_limit_on_a_parent_is_the_one_that_binds(tmp_path, monkeypatch):
    _fake_system(tmp_path, monkeypatch, "max\n", "8589934592\n")
    assert memory.read()["limit_mb"] == 8192
    _fake_system(tmp_path, monkeypatch, "25769803776\n", "8589934592\n")
    assert memory.read()["limit_mb"] == 8192


def test_what_cannot_be_read_is_none_and_never_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "_STATUS", tmp_path / "missing")
    monkeypatch.setattr(memory, "_CGROUP", tmp_path / "missing")
    assert memory.read() == {"own_mb": None, "mapped_files_mb": None, "limit_mb": None}


def test_a_cgroup_without_a_limit_file_and_a_status_without_the_figure_give_none(tmp_path, monkeypatch):
    _fake_system(tmp_path, monkeypatch, "25769803776\n", "max\n")
    (tmp_path / "slice" / "unit" / "memory.max").unlink()
    (tmp_path / "slice" / "memory.max").unlink()
    assert memory.read() == {"own_mb": 4608, "mapped_files_mb": 18944, "limit_mb": None}
    (tmp_path / "status").write_text("Name:\tuvicorn\n")
    assert memory.read() == {"own_mb": None, "mapped_files_mb": None, "limit_mb": None}


@linux_only
def test_on_this_machine_the_own_share_is_a_positive_number():
    assert memory.read()["own_mb"] > 0


# --- the watch: what a block needed while it ran --------------------------------------------------

def test_the_watch_sees_memory_a_block_needed_and_gave_back(monkeypatch):
    """The block needs 20 GB while it runs and is back at 5 GB when it ends. A reading taken at
    the end would say 5 GB; the watch has seen 20."""
    now = {"own_mb": 5120}
    monkeypatch.setattr(memory, "read", lambda: dict(now))
    seen = []
    with memory.Watch(seen.append, seconds=0.01):
        now["own_mb"] = 20480
        deadline = time.monotonic() + 5
        while 20480 not in seen and time.monotonic() < deadline:
            time.sleep(0.01)
        now["own_mb"] = 5120
    assert max(seen) == 20480 and seen[-1] == 5120      # the last reading is taken at the end


def test_the_watch_stops_with_its_block(monkeypatch):
    monkeypatch.setattr(memory, "read", lambda: {"own_mb": 1})
    before = threading.active_count()
    with memory.Watch(lambda mb: None, seconds=0.01):
        assert threading.active_count() == before + 1
    assert threading.active_count() == before


@pytest.mark.parametrize("reading", ["raises", "says nothing"])
def test_the_watch_never_raises_into_its_block(monkeypatch, reading):
    def read():
        if reading == "raises":
            raise RuntimeError("no /proc here")
        return {"own_mb": None}
    monkeypatch.setattr(memory, "read", read)
    seen = []
    with memory.Watch(seen.append, seconds=0.01):
        time.sleep(0.05)
    assert seen == []


def test_the_watch_does_not_swallow_the_blocks_own_error(monkeypatch):
    monkeypatch.setattr(memory, "read", lambda: {"own_mb": 1})
    with pytest.raises(ValueError):
        with memory.Watch(lambda mb: None, seconds=0.01):
            raise ValueError("the load failed")
