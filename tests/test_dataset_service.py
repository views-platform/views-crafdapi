"""Unit tests for DatasetService (epic #144 / S2) — the data-fetch pipeline in isolation.

Exercises the three cache tiers (memory → disk → remote download), force_refresh,
the plausibility/provenance path, and the no-forecast 404 — without the HTTP stack,
by injecting fake caches + a mock PredictionStoreManager.
"""
import tempfile
import time
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from tests.conftest import make_fao_df, store_stand_in
from views_crafdapi.managers.disk_cache import CrafdDiskCacheManager
from views_crafdapi.data.handlers import ForecastDataset
from views_crafdapi.managers.dataset_service import DatasetService

pytestmark = pytest.mark.layer4_infra

HASH = "deadbeef00000000"


@pytest.fixture(autouse=True)
def _temp_folders_are_cleaned_up(tmp_path, monkeypatch):
    """`_service` makes a disk cache in a new temporary folder; put those under pytest's own."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


def _service(*, dataframe_cache=None, file_cache=None, disk_cache=None, historical_targets=None):
    # A real disk cache in a folder of its own: the recorded deaths are assembled on disk and
    # read back from it (#435), so a stand-in disk cannot take their place.
    disk = disk_cache or CrafdDiskCacheManager(Path(tempfile.mkdtemp()))
    return DatasetService(
        dataframe_cache=dataframe_cache if dataframe_cache is not None else {},
        file_cache=file_cache if file_cache is not None else {},
        disk_cache=disk,
        prediction_bucket_id="test-bucket",
        configs_getter=lambda: ({"historical_targets": historical_targets} if historical_targets else {}),
        api_key_hash_fn=lambda _k: HASH,
        check_staleness_fn=lambda _ts: types.SimpleNamespace(
            is_stale=False, age_hours=0.0, threshold_hours=24.0
        ),
    )


def _mock_manager(file_bytes, *, has_forecast=True):
    mgr = store_stand_in()
    if not has_forecast:
        mgr.get_latest_provenance.return_value = None
        return mgr
    prov = MagicMock(
        file_id="file_xyz", source="datafactory", methodology_version="v1",
        file_hash="abc", created_at="2026", filename="f.parquet",
    )
    prov.to_dict.return_value = {"file_id": "file_xyz", "source": "datafactory"}
    mgr.get_latest_provenance.return_value = prov
    dl = MagicMock(success=True, data={"file_bytes": file_bytes})
    mgr.download_prediction.return_value = dl
    return mgr


class TestCacheTiers:
    def test_memory_cache_hit_skips_download(self):
        # A warm entry always carries its dataset — every writer sets `data` and `dataset` together.
        ds = ForecastDataset(make_fao_df())
        cache = {HASH: {"historical": {"data": ds.dataframe, "file_id": "f", "timestamp": time.time(), "dataset": ds}}}
        svc = _service(dataframe_cache=cache)
        mgr = store_stand_in()
        mgr.get_latest_file_id.return_value = "f"  # C-172: cached entry IS still the newest historical
        out = svc.get_latest_dataframe(mgr, "key", "historical")
        mgr.get_latest_provenance.assert_not_called()
        mgr.download_prediction.assert_not_called()
        assert out.equals(ds.dataframe) and out is not ds.dataframe  # returns a copy

    def test_disk_cache_fallback_skips_download(self):
        ds = ForecastDataset(make_fao_df())
        disk = MagicMock(ttl_seconds=10**9)
        disk.read.return_value = {"dataset": ds, "file_id": "f", "timestamp": time.time()}
        disk.check_file_id.return_value = True  # C-172: cached entry IS still the newest historical
        svc = _service(disk_cache=disk)
        mgr = store_stand_in()
        mgr.get_latest_file_id.return_value = "f"
        out = svc.get_latest_dataframe(mgr, "key", "historical")
        mgr.download_prediction.assert_not_called()
        assert len(out) == len(ds.dataframe)

    def test_stale_warm_historical_reselects_on_newer_file(self, history_bytes):
        """C-172: a warm historical entry that is no longer the newest artifact is NOT served — the
        service re-selects and downloads the newer file (mirrors the forecast manifest re-key)."""
        df = make_fao_df()
        cache = {HASH: {"historical": {"data": df, "file_id": "old", "timestamp": time.time(), "dataset": None}}}
        svc = _service(dataframe_cache=cache)
        mgr = _mock_manager(history_bytes)
        mgr.get_latest_file_id.return_value = "new"  # a newer historical was uploaded
        svc.get_latest_dataframe(mgr, "key", "historical")
        mgr.download_prediction.assert_called_once()  # did NOT serve the stale warm entry

    def test_stale_disk_historical_reselects_on_newer_file(self, history_bytes):
        """C-172: a disk historical entry superseded by a newer file is skipped BEFORE the value-dir
        is loaded (via the cheap check_file_id meta probe), and the newer file is downloaded."""
        disk = CrafdDiskCacheManager(Path(tempfile.mkdtemp()))
        disk.write(HASH, "historical", ForecastDataset(make_fao_df()), "old")
        events = []
        read = disk.read
        disk.read = lambda *a, **k: events.append("read") or read(*a, **k)
        svc = _service(disk_cache=disk)
        mgr = _mock_manager(history_bytes)
        mgr.get_latest_file_id.return_value = "new"
        mgr.download_prediction.side_effect = lambda *a, **k: events.append("download") or MagicMock(
            success=True, data={"file_bytes": history_bytes})
        svc.get_latest_dataframe(mgr, "key", "historical")
        assert events[0] == "download"   # the old slot was skipped before its value-dir was loaded
        assert events.count("download") == 1

    def test_remote_download_parses_caches_and_records_provenance(self, history_bytes):
        cache, disk = {}, CrafdDiskCacheManager(Path(tempfile.mkdtemp()))
        svc = _service(dataframe_cache=cache, disk_cache=disk)
        mgr = _mock_manager(history_bytes)
        out = svc.get_latest_dataframe(mgr, "key", "historical")
        assert len(out) == 24                                # 4 months of 6 cells
        mgr.download_prediction.assert_called_once_with("file_xyz")
        assert disk.read(HASH, "historical")["file_id"] == "file_xyz"   # kept on disk for a restart
        assert cache[HASH]["historical"]["dataset"] is not None  # memory populated
        assert cache[HASH]["historical"]["provenance"]["source"] == "datafactory"  # C-86

    def test_force_refresh_bypasses_memory(self, history_bytes):
        df = make_fao_df()
        cache = {HASH: {"historical": {"data": df, "file_id": "old", "timestamp": time.time(), "dataset": None}}}
        svc = _service(dataframe_cache=cache)
        mgr = _mock_manager(history_bytes)
        svc.get_latest_dataframe(mgr, "key", "historical", force_refresh=True)
        mgr.download_prediction.assert_called_once()  # ignored the warm memory cache


class TestErrors:
    def test_no_forecast_raises_404(self):
        svc = _service()
        mgr = _mock_manager(None, has_forecast=False)
        with pytest.raises(HTTPException) as exc:
            svc.get_latest_dataframe(mgr, "key", "historical")
        assert exc.value.status_code == 404

    def test_empty_download_raises_500(self):
        svc = _service()
        mgr = store_stand_in()
        mgr.get_latest_provenance.return_value = MagicMock(
            file_id="f", source="s", methodology_version="v", file_hash="h",
            created_at="c", filename="n",
        )
        mgr.download_prediction.return_value = MagicMock(success=True, data={"file_bytes": None})
        with pytest.raises(HTTPException) as exc:
            svc.get_latest_dataframe(mgr, "key", "historical")
        assert exc.value.status_code == 500


class TestGetLatestDataset:
    def test_returns_dataset_copy(self, history_bytes):
        cache = {}
        svc = _service(dataframe_cache=cache)
        mgr = _mock_manager(history_bytes)
        ds = svc.get_latest_dataset(mgr, "key", "historical")
        assert isinstance(ds, ForecastDataset)
        assert ds is not cache[HASH]["historical"]["dataset"]

    def test_a_second_request_is_answered_without_downloading_again(self, history_bytes):
        svc = _service()
        mgr = _mock_manager(history_bytes)
        mgr.get_latest_file_id.return_value = "file_xyz"
        svc.get_latest_dataset(mgr, "key", "historical")
        svc.get_latest_dataset(mgr, "key", "historical")
        mgr.download_prediction.assert_called_once()

    def test_recorded_deaths_the_reader_cannot_take_raise(self):
        from tests.conftest import make_history_bytes

        svc = _service()
        with pytest.raises(HTTPException) as refused:
            svc.get_latest_dataset(_mock_manager(make_history_bytes(drop_row=5)), "key", "historical")
        assert refused.value.status_code == 500


def test_historical_lookup_outage_cold_is_503_not_404():
    """C-233 (#158): on a cold worker, a failed historical metadata lookup is "the store is
    unavailable" (503) — not "no historical files exist" (404), which is what the empty result an
    outage used to produce made it look like."""
    from views_crafdapi.managers.prediction import MetadataLookupError

    svc = _service(dataframe_cache={})
    mgr = store_stand_in()
    mgr.get_latest_file_id.side_effect = MetadataLookupError("search failed", status=503)
    mgr.get_latest_provenance.side_effect = MetadataLookupError("search failed", status=503)

    with pytest.raises(HTTPException) as e:
        svc.get_latest_dataframe(mgr, "key", "historical")
    assert e.value.status_code == 503
    assert e.value.detail == "Metadata store unavailable"   # the store's own text stays in the log


@pytest.mark.parametrize("status,expected", [(401, 401), (403, 401), (503, 500), (None, 500)])
def test_a_failed_historical_download_says_why_without_the_stores_words(status, expected):
    """#159 review: a refused download is 401; any other failed download stays a 500 — but the
    response no longer carries the store's own error text (C-264)."""
    from views_crafdapi.managers.appwrite import OperationResult

    svc = _service(dataframe_cache={})
    mgr = store_stand_in()
    mgr.get_latest_file_id.return_value = "hist_1"
    mgr.get_latest_provenance.return_value = MagicMock(file_id="hist_1", source="x")
    mgr.download_prediction.return_value = OperationResult(
        success=False, error="Download failed: storage_secret_detail", code="x", status=status,
    )
    with pytest.raises(HTTPException) as e:
        svc.get_latest_dataframe(mgr, "key", "historical")
    assert e.value.status_code == expected
    assert "storage_secret_detail" not in str(e.value.detail)


def test_the_historical_provenance_lookup_refuses_on_its_own():
    """The latest-file lookup answered; only the provenance lookup is refused (#159 guard audit)."""
    from views_crafdapi.managers.prediction import MetadataLookupError

    svc = _service(dataframe_cache={})
    mgr = store_stand_in()
    mgr.get_latest_file_id.return_value = "hist_1"
    mgr.get_latest_provenance.side_effect = MetadataLookupError("no", status=401)
    with pytest.raises(HTTPException) as e:
        svc.get_latest_dataframe(mgr, "key", "historical")
    assert e.value.status_code == 401


def test_a_non_store_error_in_the_historical_lookup_is_not_served_around():
    """#160 guard audit: with the historical cache warm, a config error or a bug in the latest-file
    lookup surfaces; only a store failure (MetadataLookupError) is answered from the cache."""
    ds = ForecastDataset(make_fao_df())
    cache = {HASH: {"historical": {"data": ds.dataframe, "file_id": "f", "timestamp": time.time(),
                                   "dataset": ds}}}
    svc = _service(dataframe_cache=cache)
    mgr = store_stand_in()
    mgr.get_latest_file_id.side_effect = RuntimeError("metadata collection is not configured")
    with pytest.raises(RuntimeError):
        svc.get_latest_dataframe(mgr, "key", "historical")


def test_a_non_store_error_in_the_historical_provenance_lookup_is_not_a_503():
    """Same rule at the provenance lookup: a config error is not "metadata store unavailable"."""
    svc = _service(dataframe_cache={})
    mgr = store_stand_in()
    mgr.get_latest_file_id.return_value = "hist_1"
    mgr.get_latest_provenance.side_effect = RuntimeError("metadata collection is not configured")
    with pytest.raises(RuntimeError):
        svc.get_latest_dataframe(mgr, "key", "historical")
