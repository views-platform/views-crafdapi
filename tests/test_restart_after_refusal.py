"""#407: after the input gate refuses a delivery, a restart must still serve the delivery served
before (ADR-033: the last good one stays; ADR-047). These tests run the service's real download
path on small stand-in deliveries, as the existing restart test does
(`TestDegradedFallbackAcrossARestart` in test_api_endpoints.py).

Scope (the maintainer, 2026-12-14): crafdapi promises no versioned data. On disk it keeps at most
the delivery served and one newer delivery while that one is judged."""

import json
import tomllib
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI

from tests.conftest import make_fao_df, make_history_bytes, store_stand_in
from tests.forecast._wire_fixtures import make_wire_run
from tests.test_dataset_service_fallback import _iso
from views_crafdapi.data.handlers import ForecastDataset
from views_crafdapi.gate import Settings
from views_crafdapi.gate.checks import ALL_CHECKS
from views_crafdapi.gate.measurements import MeasurementStore
from views_crafdapi.gate.settings import DEFAULT_SETTINGS
from views_crafdapi.managers.api import CrafdApiManager
from views_crafdapi.managers.forecast_loader import ForecastLoader
from views_crafdapi.managers.prediction import SHARD_ARTIFACT_TYPE, SIDECAR_ARTIFACT_TYPE

pytestmark = pytest.mark.layer4_infra

# Run A comes from the agreed ensemble; run B from another, so the gate refuses B and only B.
RUN_A = "chrome_box_forecasting_20261225_040000"
RUN_B = "rusty_bucket_forecasting_20261226_040000"


def _only_the_ensemble_check(ensembles=None) -> Settings:
    with open(DEFAULT_SETTINGS, "rb") as f:
        shipped = tomllib.load(f)
    tables = {c.__name__: {"disabled": "not under test here"} for c in ALL_CHECKS}
    tables["run_is_named_dated_and_expected"] = dict(shipped["run_is_named_dated_and_expected"])
    if ensembles is not None:
        tables["run_is_named_dated_and_expected"]["ensembles"] = ensembles
    return Settings(tables)


def _history_file(name: str):
    """A recorded-deaths file as the store holds it: its bytes, and its store record."""
    record = MagicMock(file_id=name, source="datafactory", methodology_version="v1", file_hash="h",
                       created_at=_iso(5), filename=HISTORY_NAMES[name])
    record.to_dict.return_value = {"file_id": name, "filename": HISTORY_NAMES[name]}
    return make_history_bytes(drop_row=5 if name == "h_hole" else None), record


# h1 is named as agreed; h2 has no date in its name, so the gate refuses it (a history error only).
# h_hole is named as agreed, but its grid has a hole: the streaming reader cannot take it.
HISTORY_NAMES = {"h1": "historical_dataset_20261225_140000.parquet", "h2": "historical_dataset.parquet",
                 "h_hole": "historical_dataset_20261226_140000.parquet"}


def _store(runs: dict):
    """The store, listing as newest whichever run `state['newest']` names, and whichever
    recorded-deaths file `state['history']` names."""
    state = {"newest": next(iter(runs)), "history": "h1"}
    files = {}
    for label, run in runs.items():
        files[f"mani_{label}"] = json.dumps(run.manifest).encode()
        files[f"shard_{label}"] = run.shard_bytes
        files[f"side_{label}"] = run.sidecar_bytes
    store = store_stand_in()
    store.get_latest_manifest.side_effect = lambda: {
        "filename": f"{runs[state['newest']].run_id}__manifest.json", "type": "sampled_forecast_manifest",
        "category": "forecast", "name": "un_crafd", "$createdAt": _iso(5), "fileId": f"mani_{state['newest']}"}

    def resolve(names, artifact_type):
        run, label = runs[state["newest"]], state["newest"]
        if artifact_type == SHARD_ARTIFACT_TYPE:
            return {run.shard_name: f"shard_{label}"}
        if artifact_type == SIDECAR_ARTIFACT_TYPE:
            return {run.sidecar_name: f"side_{label}"}
        return {}
    store.resolve_artifact_file_ids.side_effect = resolve
    store.download_prediction.side_effect = lambda fid, *a, **k: MagicMock(success=True, data={"file_bytes": files[fid]})
    histories = {name: _history_file(name) for name in HISTORY_NAMES}
    files.update({name: data for name, (data, _) in histories.items()})
    store.get_latest_provenance.side_effect = lambda filters=None: (
        histories[state["history"]][1] if (filters or {}).get("category") == "historical" else None)
    store.get_latest_file_id.side_effect = lambda filters=None: state["history"]
    return store, state


def _start(cache_dir, store, settings, *, real_history=False):
    """A freshly started service over `cache_dir`: what systemd's restart produces. Unless
    `real_history`, the history is a stand-in written straight to the disk cache, and only the
    forecast goes through the download path."""
    mgr = CrafdApiManager.from_config({}, cache_dir=cache_dir)
    mgr.app = FastAPI()
    mgr._register_routes()
    if real_history:
        mgr._loader = ForecastLoader(mgr._dataset_service, mgr._disk_cache, mgr._bulk_files, "server-key",
                                     lambda _k: store, gate_settings=settings,
                                     measurements=MeasurementStore(cache_dir.parent / "gate"))
        mgr._loader.refresh()
        return mgr
    history = ForecastDataset(make_fao_df(targets=("pred_lr_ged_sb", "pred_lr_ged_ns", "pred_lr_ged_os")))
    history.source_file_id = "h1"
    service = mgr._dataset_service
    # As the real service does with every load, the history is written to the disk cache.
    mgr._disk_cache.write(service.api_key_hash("server-key"), "historical", history, "h1",
                          source_kind="legacy", provenance={"filename": "historical_dataset_20261225_140000.parquet"})
    load = service.get_latest_dataset
    service.get_latest_dataset = lambda m, key, category, *a, **kw: (
        history if category == "historical" else load(m, key, category, *a, **kw))
    mgr._loader = ForecastLoader(service, mgr._disk_cache, mgr._bulk_files, "server-key", lambda _k: store,
                                 gate_settings=settings, measurements=MeasurementStore(cache_dir.parent / "gate"))
    mgr._loader.refresh()
    return mgr


def _served_run(mgr):
    served = mgr._loader.served()
    return (served.provenance or {}).get("run_id") if served else None


def test_a_restart_after_a_refusal_serves_the_delivery_served_before(tmp_path):
    """Test 1 of #407. Run A is served; run B arrives and the gate refuses it; the service
    restarts. Partners must still get run A."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()

    first = _start(cache, store, settings)
    assert _served_run(first) == RUN_A

    state["newest"] = "B"
    assert first._loader.refresh() is False                  # the gate refuses B
    assert first._loader.gate_report().forecast_refused
    assert _served_run(first) == RUN_A                       # A stays, from memory

    restarted = _start(cache, store, settings)               # the store still lists B as newest
    assert _served_run(restarted) == RUN_A, (
        f"after the restart: {_served_run(restarted)!r} served; gate: {restarted._loader.gate_report()}")


def _only(*names) -> Settings:
    with open(DEFAULT_SETTINGS, "rb") as f:
        shipped = tomllib.load(f)
    tables = {c.__name__: {"disabled": "not under test here"} for c in ALL_CHECKS}
    for name in names:
        tables[name] = shipped[name]
    return Settings(tables)


def test_a_restart_after_refused_recorded_deaths_keeps_the_good_ones(tmp_path):
    """Test 2 of #407. Run A and recorded deaths h1 are served; new recorded deaths h2 arrive
    beside the same forecast and the gate refuses them; the service restarts. Partners must still
    get run A with h1."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    cache, settings = tmp_path / "cache" / "datasets", _only("history_file_is_named_and_dated")

    first = _start(cache, store, settings, real_history=True)
    assert _served_run(first) == RUN_A and first._loader.served().history is not None

    state["history"] = "h2"
    assert first._loader.refresh() is False                  # h2 refused; A and h1 stay
    assert first._loader.gate_report().history_refused
    assert first._loader.served().history.source_file_id == "h1"

    restarted = _start(cache, store, settings, real_history=True)   # the store still lists h2
    served = restarted._loader.served()
    assert served is not None and _served_run(restarted) == RUN_A
    assert served.history is not None and served.history.source_file_id == "h1", (
        f"after the restart the recorded deaths are {getattr(served.history, 'source_file_id', None)!r}")


RUN_C = "chrome_box_forecasting_20261227_040000"   # a later run from the agreed ensemble: passes


def _slots(cache, category):
    """{slot folder name ending: the delivery's store id} for every slot of a kind on disk."""
    found = {}
    for meta in cache.glob(f"*_{category}*_meta.json"):
        found["served" if "_served_" in meta.name else "newest"] = json.loads(meta.read_text())["file_id"]
    values = [p for p in cache.glob(f"*_{category}*_value") if p.is_dir()]
    return found, len(values)


def test_after_the_fallback_health_still_reports_the_refusal(tmp_path):
    """The kept delivery is served, but the newest is still refused: /health must stay degraded
    (the gate's report names the refused run), and the refused run is not judged again at once."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    _start(cache, store, settings)
    state["newest"] = "B"
    restarted = _start(cache, store, settings)
    assert _served_run(restarted) == RUN_A
    assert restarted._loader.gate_report().forecast_refused
    assert restarted._loader.served().gate_report.has_errors is False
    judged = _count_judgements(restarted)
    assert restarted._loader.refresh() is False and judged() == 0       # not judged again at once


def test_a_plain_restart_serves_the_same_delivery_without_downloading(tmp_path):
    """Test 3."""
    store, _ = _store({"A": make_wire_run(run_id=RUN_A)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    _start(cache, store, settings)
    downloads = store.download_prediction.call_count
    restarted = _start(cache, store, settings)
    assert _served_run(restarted) == RUN_A
    assert store.download_prediction.call_count == downloads


def test_a_good_new_delivery_replaces_the_served_one(tmp_path):
    """Test 4."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "C": make_wire_run(run_id=RUN_C)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    first = _start(cache, store, settings)
    state["newest"] = "C"
    assert first._loader.refresh() and _served_run(first) == RUN_C
    assert _served_run(_start(cache, store, settings)) == RUN_C
    assert _slots(cache, "forecast") == ({"newest": "mani_C", "served": "mani_C"}, 2)


def test_a_refusal_then_a_correct_delivery_keeps_nothing_older(tmp_path):
    """Tests 5 and 6: at most two deliveries of a kind on disk, and none older than the one served
    (the maintainer's scope: no versioned data)."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B),
                           "C": make_wire_run(run_id=RUN_C)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    first = _start(cache, store, settings)
    assert _slots(cache, "forecast") == ({"newest": "mani_A", "served": "mani_A"}, 2)
    state["newest"] = "B"
    first._loader.refresh()
    assert _slots(cache, "forecast") == ({"newest": "mani_B", "served": "mani_A"}, 2)
    state["newest"] = "C"
    assert first._loader.refresh() and _served_run(first) == RUN_C
    assert _slots(cache, "forecast") == ({"newest": "mani_C", "served": "mani_C"}, 2)
    assert not list(cache.glob("*.tmp"))


def test_a_refused_first_delivery_serves_nothing_after_a_restart(tmp_path):
    """Test 7: nothing good was ever served, so there is nothing to fall back on."""
    store, _ = _store({"B": make_wire_run(run_id=RUN_B)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    assert _served_run(_start(cache, store, settings)) is None
    assert _served_run(_start(cache, store, settings)) is None
    assert "served" not in _slots(cache, "forecast")[0]


def test_the_kept_delivery_is_judged_again_before_it_is_served(tmp_path):
    """A kept delivery that the current settings refuse is not served either."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache = tmp_path / "cache" / "datasets"
    _start(cache, store, _only_the_ensemble_check())
    state["newest"] = "B"
    assert _served_run(_start(cache, store, _only_the_ensemble_check(ensembles=["other_box"]))) is None



# --- from the code review of #407 ---------------------------------------------------------------

def _count_judgements(mgr):
    """How many times the gate runs from now on, in this service's loader."""
    calls = []
    judge = mgr._loader._judge
    mgr._loader._judge = lambda *a, **k: calls.append(1) or judge(*a, **k)
    return lambda: len(calls)

def test_a_new_forecast_with_refused_recorded_deaths_after_a_restart_is_kept_without_them(tmp_path):
    """Run A and h1 served and kept; while the service is down, a good run C and refused h2 arrive.
    After the restart C is served without recorded deaths, and C becomes the kept delivery: never C
    with A's recorded deaths, and never a later fallback to A."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "C": make_wire_run(run_id=RUN_C)})
    cache, settings = tmp_path / "cache" / "datasets", _only("history_file_is_named_and_dated")
    _start(cache, store, settings, real_history=True)
    state["newest"], state["history"] = "C", "h2"
    restarted = _start(cache, store, settings, real_history=True)
    assert _served_run(restarted) == RUN_C and restarted._loader.served().history is None
    assert _slots(cache, "forecast")[0]["served"] == "mani_C"
    assert "served" not in _slots(cache, "historical")[0]


def test_a_failing_fallback_still_waits_an_hour_before_judging_again(tmp_path, monkeypatch):
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    _start(cache, store, settings)
    state["newest"] = "B"

    def broken(*a, **k):
        raise RuntimeError("the kept slot cannot be read")
    monkeypatch.setattr(ForecastLoader, "_serve_the_kept_delivery", broken)
    restarted = _start(cache, store, settings)
    assert _served_run(restarted) is None and restarted._loader.failing_since() is None
    assert restarted._loader.gate_report().forecast_refused
    judged = _count_judgements(restarted)
    assert restarted._loader.refresh() is False and judged() == 0


def test_without_a_forecast_record_the_history_fallback_does_not_crash(tmp_path, monkeypatch):
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    cache, settings = tmp_path / "cache" / "datasets", _only("history_file_is_named_and_dated")
    _start(cache, store, settings, real_history=True)
    state["history"] = "h2"
    from views_crafdapi.managers.dataset_service import DatasetService
    monkeypatch.setattr(DatasetService, "served_forecast_provenance", lambda self: None)
    restarted = _start(cache, store, settings, real_history=True)
    assert restarted._loader.served() is not None and restarted._loader.failing_since() is None
    assert restarted._loader.served().history.source_file_id == "h1"


def test_after_the_fallback_health_names_the_build_that_wrote_the_kept_slot(tmp_path):
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    _start(cache, store, settings)
    meta_path = next(cache.glob("*_forecast_served_meta.json"))
    meta = json.loads(meta_path.read_text())
    meta["written_by"] = "an-older-build"                   # the kept slot from a build before
    meta_path.write_text(json.dumps(meta))
    state["newest"] = "B"
    restarted = _start(cache, store, settings)
    assert restarted._loader.served().entry["written_by"] == "an-older-build"


def test_when_the_forecast_cannot_be_kept_no_recorded_deaths_are_kept_either(tmp_path, monkeypatch):
    from views_crafdapi.managers.disk_cache import CrafdDiskCacheManager
    original = CrafdDiskCacheManager.keep_as_served
    monkeypatch.setattr(CrafdDiskCacheManager, "keep_as_served",
                        lambda self, k, category, file_id=None: False if category == "forecast"
                        else original(self, k, category, file_id))
    store, _ = _store({"A": make_wire_run(run_id=RUN_A)})
    cache = tmp_path / "cache" / "datasets"
    _start(cache, store, _only("history_file_is_named_and_dated"), real_history=True)
    assert "served" not in _slots(cache, "forecast")[0] and "served" not in _slots(cache, "historical")[0]



def test_kept_recorded_deaths_that_the_settings_now_refuse_are_not_served(tmp_path):
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache = tmp_path / "cache" / "datasets"
    _start(cache, store, _only_the_ensemble_check(), real_history=True)
    state["newest"] = "B"
    with open(DEFAULT_SETTINGS, "rb") as f:
        shipped = tomllib.load(f)
    tables = {c.__name__: {"disabled": "not under test here"} for c in ALL_CHECKS}
    tables["run_is_named_dated_and_expected"] = shipped["run_is_named_dated_and_expected"]
    tables["history_file_is_named_and_dated"] = {**shipped["history_file_is_named_and_dated"],
                                                 "pattern": r"history_(?P<date>\d{8})_(?P<time>\d{6})\.parquet"}
    restarted = _start(cache, store, Settings(tables), real_history=True)
    assert _served_run(restarted) == RUN_A and restarted._loader.served().history is None


def test_the_served_slot_shares_the_files_and_refuses_another_delivery(tmp_path):
    """Hard links: no second copy on disk. And the served slot takes only the named delivery."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "C": make_wire_run(run_id=RUN_C)})
    cache = tmp_path / "cache" / "datasets"
    mgr = _start(cache, store, _only_the_ensemble_check())
    newest = next(p for p in cache.glob("*_forecast_value") if "_served_" not in p.name)
    served = next(cache.glob("*_forecast_served_value"))
    pairs = [(f, served / f.relative_to(newest)) for f in newest.rglob("*") if f.is_file()]
    assert pairs and all(a.stat().st_ino == b.stat().st_ino for a, b in pairs)
    key = mgr._dataset_service.api_key_hash("server-key")
    assert mgr._disk_cache.keep_as_served(key, "forecast", "mani_C") is False   # newest holds A
    assert _slots(cache, "forecast")[0]["served"] == "mani_A"
    assert mgr._disk_cache.keep_as_served(key, "historical", "not-h1") is False


def test_each_kind_is_kept_only_as_the_delivery_handed_over(tmp_path):
    """The loader names the delivery it hands over, so the served slot never takes another one
    that the newest slot happens to hold."""
    from types import SimpleNamespace
    disk, service = MagicMock(), MagicMock()
    service.api_key_hash.return_value = "k"
    disk.keep_as_served.return_value = True
    loader = ForecastLoader(service, disk, None, "server-key", lambda k: None,
                            gate_settings=_only_the_ensemble_check(), measurements=MeasurementStore(tmp_path))
    loader._keep_as_served(SimpleNamespace(source_file_id="mani_A"), SimpleNamespace(source_file_id="h1"))
    assert [c.args for c in disk.keep_as_served.call_args_list] == [("k", "forecast", "mani_A"), ("k", "historical", "h1")]


# --- #435: recorded deaths the streaming reader cannot take --------------------------------------

def test_recorded_deaths_the_reader_cannot_take_are_refused_and_the_forecast_is_served(tmp_path, caplog):
    """There is no second way in (that the file is never read whole into pandas is tested in
    test_historical_stream_service.py). The forecast is served without recorded deaths, and the
    log says why."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    state["history"] = "h_hole"
    with caplog.at_level("ERROR"):
        service = _start(tmp_path / "cache" / "datasets", store, _only_the_ensemble_check(), real_history=True)
    served = service._loader.served()
    assert served is not None and _served_run(service) == RUN_A and served.history is None
    assert caplog.text.count("The recorded deaths are refused: the file is not in the form") == 1


def test_good_recorded_deaths_arriving_later_are_picked_up(tmp_path):
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    state["history"] = "h_hole"
    service = _start(tmp_path / "cache" / "datasets", store, _only_the_ensemble_check(), real_history=True)
    assert service._loader.served().history is None
    state["history"] = "h1"
    assert service._loader.refresh()
    assert service._loader.served().history.source_file_id == "h1"


def test_recorded_deaths_that_cannot_be_loaded_leave_the_good_ones_served(tmp_path, caplog):
    """A running service with h1 served gets a newest file it cannot read. Beside the same
    forecast the good recorded deaths stay served and stay kept on disk, and /health can say the
    newest delivery is not in what is served."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    cache = tmp_path / "cache" / "datasets"
    service = _start(cache, store, _only_the_ensemble_check(), real_history=True)
    served = service._loader.served()
    assert served.history.source_file_id == "h1"

    state["history"] = "h_hole"
    assert service._loader.refresh() is False
    assert service._loader.served() is served
    assert service._loader.failing_since() is not None
    assert _slots(cache, "historical")[0]["served"] == "h1"
    judged = _count_judgements(service)
    assert service._loader.refresh() is False and judged() == 0        # not tried again at once

    state["history"] = "h1"                                           # the bad file is withdrawn
    service._loader.refresh()
    assert service._loader.failing_since() is None


def test_after_a_restart_unreadable_recorded_deaths_fall_back_to_the_kept_ones(tmp_path):
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    cache = tmp_path / "cache" / "datasets"
    _start(cache, store, _only_the_ensemble_check(), real_history=True)
    state["history"] = "h_hole"
    restarted = _start(cache, store, _only_the_ensemble_check(), real_history=True)
    served = restarted._loader.served()
    assert _served_run(restarted) == RUN_A and served.history.source_file_id == "h1"
    assert restarted._loader.failing_since() is not None               # /health says so


def test_a_new_forecast_with_unreadable_recorded_deaths_is_served_without_them(tmp_path):
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "C": make_wire_run(run_id=RUN_C)})
    cache = tmp_path / "cache" / "datasets"
    service = _start(cache, store, _only_the_ensemble_check(), real_history=True)
    state["newest"], state["history"] = "C", "h_hole"
    assert service._loader.refresh()
    assert _served_run(service) == RUN_C and service._loader.served().history is None


# --- #461: a withdrawn delivery is not served again from the copy kept for restarts -----------

def test_after_a_restart_withdrawn_recorded_deaths_are_not_served_again(tmp_path, monkeypatch):
    """#461. Run A and recorded deaths h1 are served and kept. The operator withdraws h1 and
    restarts. The store then lists the file before it, h2, which the gate refuses. The kept copy
    is h1, the withdrawn file: it must not come back. Run A is served without recorded deaths."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    cache, settings = tmp_path / "cache" / "datasets", _only("history_file_is_named_and_dated")
    first = _start(cache, store, settings, real_history=True)
    assert first._loader.served().history.source_file_id == "h1"

    monkeypatch.setenv("APPWRITE_CRAFD_QUARANTINED_FILE_IDS", "h1")
    state["history"] = "h2"   # stands in for the listing, which leaves h1 out (not run here)
    restarted = _start(cache, store, settings, real_history=True)
    served = restarted._loader.served()
    assert served is not None and _served_run(restarted) == RUN_A
    assert served.history is None, (
        f"the withdrawn recorded deaths came back: {getattr(served.history, 'source_file_id', None)!r}")


def test_after_a_restart_a_withdrawn_forecast_is_not_served_again(tmp_path, monkeypatch):
    """#461. Run A is served and kept. The operator withdraws run A and restarts; the store lists
    run B, which the gate refuses. The kept copy is run A, the withdrawn run: nothing is served."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    assert _served_run(_start(cache, store, settings)) == RUN_A

    monkeypatch.setenv("APPWRITE_CRAFD_QUARANTINED_FILE_IDS", "mani_A")
    state["newest"] = "B"
    restarted = _start(cache, store, settings)
    assert _served_run(restarted) is None, f"the withdrawn run came back: {_served_run(restarted)!r}"


def test_after_a_restart_kept_recorded_deaths_off_the_approval_list_are_not_served(tmp_path, monkeypatch):
    """#461. Withdrawal also works by an approval list: a file not on an active list may not be
    served. The kept h1 is off the list, so it does not come back."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A)})
    cache, settings = tmp_path / "cache" / "datasets", _only("history_file_is_named_and_dated")
    _start(cache, store, settings, real_history=True)

    monkeypatch.setenv("APPWRITE_CRAFD_APPROVED_FILE_IDS", "mani_A,h2")
    state["history"] = "h2"
    restarted = _start(cache, store, settings, real_history=True)
    assert restarted._loader.served() is not None and restarted._loader.served().history is None


def test_after_a_restart_a_refused_forecast_brings_back_the_kept_run_without_withdrawn_recorded_deaths(
        tmp_path, monkeypatch):
    """#461, the other branch: the newest forecast is refused, so the kept run A comes back; the
    recorded deaths kept with it, h1, are withdrawn and must not come back with it."""
    store, state = _store({"A": make_wire_run(run_id=RUN_A), "B": make_wire_run(run_id=RUN_B)})
    cache, settings = tmp_path / "cache" / "datasets", _only_the_ensemble_check()
    first = _start(cache, store, settings, real_history=True)
    assert _served_run(first) == RUN_A and first._loader.served().history.source_file_id == "h1"

    monkeypatch.setenv("APPWRITE_CRAFD_QUARANTINED_FILE_IDS", "h1")
    state["newest"], state["history"] = "B", "h2"
    restarted = _start(cache, store, settings, real_history=True)
    assert _served_run(restarted) == RUN_A
    assert restarted._loader.served().history is None
