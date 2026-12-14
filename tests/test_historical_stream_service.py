"""`DatasetService` reads the recorded deaths through the streamed ingest, and only through it
(#98, #435).

The unit tests in `tests/forecast/test_historical_stream.py` prove the streamed value-dir is
right. These prove the service reaches it, and that a file it cannot read that way is refused
loudly instead of being read whole into memory.
"""
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from fastapi import HTTPException

from tests.conftest import HISTORY_TARGETS, make_history_bytes
from views_crafdapi.data.handlers import ForecastDataset
from views_crafdapi.managers.api import CrafdApiManager
from views_crafdapi.managers.prediction.metadata import PredictionProvenance

pytestmark = pytest.mark.layer2_data

TARGETS = HISTORY_TARGETS


def _dense_bytes(tmp_path, n_months=4, n_cells=6, drop_row=None):
    return make_history_bytes(n_months=n_months, n_cells=n_cells, drop_row=drop_row)


def _service(tmp_path):
    mgr = CrafdApiManager.from_config({}, cache_dir=Path(tmp_path) / "datasets")
    return mgr._dataset_service


def _provenance():
    return PredictionProvenance(
        file_id="fid-1", source="test-source", created_at="2026-08-18T00:00:00+00:00",
        filename="hist.parquet", name="un_crafd", category="historical",
        targets=TARGETS, description=None, file_hash=None,
    )


def _cache_slot():
    return {"data": None, "file_id": None, "timestamp": None, "dataset": None, "source_kind": None}


class TestStreamingEngages:
    def test_dense_artifact_is_served_from_the_streamed_value_dir(self, tmp_path):
        svc = _service(tmp_path)
        cache = _cache_slot()
        out = svc._stream_historical(
            "keyhash", "historical", _dense_bytes(tmp_path), "fid-1",
            _provenance(), cache, 1_000_000.0,
        )
        assert out is not None, "the streamed path did not engage on a dense artifact"
        assert cache["dataset"] is not None
        ds = cache["dataset"]
        assert set(ds.targets) == set(TARGETS)
        assert not ds.is_prediction
        for t in TARGETS:
            assert np.asarray(ds._feature_store[t]).dtype == np.float64, "C-258: float64"
        # geography survived the round trip with the 9-column contract intact
        assert list(ds.geo_metadata.columns) == list(ForecastDataset._METADATA_COLS)

    def test_the_raw_bytes_are_dropped_from_the_file_cache(self, tmp_path):
        """The bytes are on disk by then; keeping them resident is what `del` failed to fix."""
        svc = _service(tmp_path)
        svc._file_cache["fid-1"] = {"data": b"x" * 1024, "timestamp": 0.0}
        svc._stream_historical(
            "keyhash", "historical", _dense_bytes(tmp_path), "fid-1",
            _provenance(), _cache_slot(), 1_000_000.0,
        )
        assert "fid-1" not in svc._file_cache

    def test_what_is_kept_after_a_load(self, tmp_path):
        """The cache slot says which file it holds and since when; the slot on disk holds the
        value folder only, not the downloaded file; and the caller gets a copy."""
        svc, cache = _service(tmp_path), _cache_slot()
        out = svc._stream_historical(
            "keyhash", "historical", _dense_bytes(tmp_path), "fid-1",
            _provenance(), cache, 1_000_000.0,
        )
        on_disk = svc._disk_cache.read("keyhash", "historical")
        assert cache["file_id"] == "fid-1" and cache["source_kind"] == "legacy"
        assert cache["timestamp"] == on_disk["timestamp"]
        assert out is not cache["dataset"]
        slot = svc._disk_cache._value_dir("keyhash", "historical")
        assert not (slot / "_artifact.parquet").exists()

    def test_a_slot_that_cannot_be_adopted_refuses_the_file(self, tmp_path, monkeypatch):
        svc = _service(tmp_path)
        monkeypatch.setattr(svc._disk_cache, "write_value_dir", lambda *a, **k: False)
        with pytest.raises(HTTPException):
            svc._stream_historical("keyhash", "historical", _dense_bytes(tmp_path), "fid-1",
                                   _provenance(), _cache_slot(), 1_000_000.0)
        assert list((Path(tmp_path) / "datasets").glob("*.tmp")) == [], "the staging folder was left behind"

    def test_the_dataset_served_is_the_one_read_back_through_the_disk_cache(self, tmp_path, monkeypatch):
        """The read through the disk cache re-runs the plausibility checks; a slot it will not
        hand out must not be served from another reader."""
        svc = _service(tmp_path)
        monkeypatch.setattr(svc._disk_cache, "read", lambda *a, **k: None)
        with pytest.raises(HTTPException):
            svc._stream_historical("keyhash", "historical", _dense_bytes(tmp_path), "fid-1",
                                   _provenance(), _cache_slot(), 1_000_000.0)


class TestRefusesWhatItCannotRead:
    """#435: there is no second way in. Reading the file whole into pandas needed about 12 GB in a
    process with a 24 GB limit, so a file the streaming reader cannot take is refused, with an
    ERROR naming why; the loader then serves the forecast without its recorded deaths."""

    def _refused(self, svc, tmp_path, caplog, **bytes_kwargs):
        with caplog.at_level("ERROR"), pytest.raises(HTTPException) as refused:
            svc._stream_historical(
                "keyhash", "historical", _dense_bytes(tmp_path, **bytes_kwargs), "fid-1",
                _provenance(), _cache_slot(), 1_000_000.0,
            )
        assert refused.value.status_code == 500
        return caplog.text

    def test_a_file_with_a_hole_in_its_grid_is_refused(self, tmp_path, caplog):
        log = self._refused(_service(tmp_path), tmp_path, caplog, drop_row=5)
        assert "The recorded deaths are refused: the file is not in the form" in log
        assert "grid is not dense: 4 months x 6 cells != 23 rows" in log    # the log names why

    def test_an_unexpected_error_refuses_the_file(self, tmp_path, monkeypatch, caplog):
        monkeypatch.setattr(
            "views_crafdapi.managers.dataset_service.historical_stream.stream_to_value",
            MagicMock(side_effect=RuntimeError("boom")),
        )
        log = self._refused(_service(tmp_path), tmp_path, caplog)
        assert "The recorded deaths could not be loaded: reading the file failed (boom)" in log
        assert "refused" not in log        # a fault here is not a verdict on the delivered file

    def test_a_refused_file_is_never_read_whole(self, tmp_path, monkeypatch, caplog):
        trap = MagicMock(side_effect=AssertionError("the whole file was read at once"))
        monkeypatch.setattr(pd, "read_parquet", trap)
        monkeypatch.setattr(pq, "read_table", trap)
        self._refused(_service(tmp_path), tmp_path, caplog, drop_row=5)
        trap.assert_not_called()

    @pytest.mark.parametrize("cause", ["hole", "error"])
    def test_a_refused_file_leaves_no_staging_dir_behind(self, tmp_path, monkeypatch, caplog, cause):
        """A leaked staging dir holds a full-N preallocated block — the §4.6 discard rule."""
        if cause == "error":
            monkeypatch.setattr(
                "views_crafdapi.managers.dataset_service.historical_stream.stream_to_value",
                MagicMock(side_effect=RuntimeError("boom")),
            )
        self._refused(_service(tmp_path), tmp_path, caplog, **({"drop_row": 5} if cause == "hole" else {}))
        leftovers = list((Path(tmp_path) / "datasets").glob("*.tmp"))
        assert leftovers == [], f"staging dir leaked: {leftovers}"

    @pytest.mark.parametrize("fails_at", ["the density check", "writing the file to disk"])
    def test_a_refused_file_does_not_stay_in_memory(self, tmp_path, caplog, monkeypatch, fails_at):
        svc = _service(tmp_path)
        svc._file_cache["fid-1"] = {"data": b"x" * 1024, "timestamp": 0.0}
        if fails_at == "writing the file to disk":
            def full(*a, **k):
                raise OSError(28, "No space left on device")
            monkeypatch.setattr(svc._disk_cache, "staging_dir", full)
            self._refused(svc, tmp_path, caplog)
        else:
            self._refused(svc, tmp_path, caplog, drop_row=5)
        assert "fid-1" not in svc._file_cache

    def test_a_refused_file_leaves_the_slot_and_the_cache_as_they_were(self, tmp_path, caplog):
        svc, slot = _service(tmp_path), _cache_slot()
        with pytest.raises(HTTPException):
            svc._stream_historical("keyhash", "historical", _dense_bytes(tmp_path, drop_row=5), "fid-1",
                                   _provenance(), slot, 1_000_000.0)
        assert slot == _cache_slot()
        assert svc._disk_cache.read("keyhash", "historical", enforce_ttl=False) is None

    def test_good_recorded_deaths_on_disk_survive_a_refused_file(self, tmp_path, caplog):
        """The file before stays the one on disk: a refusal must never delete what could still
        be served."""
        svc = _service(tmp_path)
        svc._stream_historical("keyhash", "historical", _dense_bytes(tmp_path), "fid-good",
                               _provenance(), _cache_slot(), 1_000_000.0)
        self._refused(svc, tmp_path, caplog, drop_row=5)
        after = svc._disk_cache.read("keyhash", "historical")
        assert after is not None and after["file_id"] == "fid-good"


class TestPlausibilityFailsLoudRatherThanFallingBack:
    """CR-1, service half. A C-72 violation is a data fault, not a streaming fault.

    Before the fix it was caught by the broad fallback catch, so: the bad value-dir had already
    been adopted into the cache slot (deleting the last good one), the request 500'd from the
    in-memory path after paying the full peak, and the NEXT request took the disk-cache branch —
    which did not re-validate then (it does since #168, C-277) — and served the implausible
    geography to CRAF'd.
    """

    def _bad_bytes(self, tmp_path):
        df = pd.DataFrame({
            "month_id": np.repeat([600, 601], 4), "priogrid_id": np.tile([100, 101, 102, 103], 2),
            "pg_xcoord": np.zeros(8), "pg_ycoord": [0, 0, 0, 999.0, 0, 0, 0, 0],  # 999 > 90
            "country_iso_a3": ["AAA"] * 8, "admin1_gaul1_code": np.zeros(8),
            "admin1_gaul1_name": ["R"] * 8, "admin1_gaul0_code": np.zeros(8),
            "admin1_gaul0_name": ["P"] * 8, "admin2_gaul2_code": np.zeros(8),
            "admin2_gaul2_name": ["D"] * 8,
            **{t: np.random.default_rng(0).random(8) for t in TARGETS},
        })
        path = Path(tmp_path) / "bad.parquet"
        pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path)
        return path.read_bytes()

    def test_implausible_geography_raises_500_instead_of_falling_back(self, tmp_path, caplog):
        svc = _service(tmp_path)
        with caplog.at_level("ERROR"), pytest.raises(HTTPException) as exc:
            svc._stream_historical(
                "keyhash", "historical", self._bad_bytes(tmp_path), "fid-bad",
                _provenance(), _cache_slot(), 1_000_000.0,
            )
        assert exc.value.status_code == 500
        assert "Historical artifact failed plausibility while streaming" in caplog.text
        assert list((Path(tmp_path) / "datasets").glob("*.tmp")) == []

    def test_a_good_cached_entry_survives_a_later_bad_artifact(self, tmp_path):
        """The eviction half: the previous good value-dir must still be there afterwards."""
        from fastapi import HTTPException
        svc = _service(tmp_path)
        svc._stream_historical(
            "keyhash", "historical", _dense_bytes(tmp_path), "fid-good",
            _provenance(), _cache_slot(), 1_000_000.0,
        )
        good = svc._disk_cache.read("keyhash", "historical")
        assert good is not None and good["file_id"] == "fid-good"

        with pytest.raises(HTTPException):
            svc._stream_historical(
                "keyhash", "historical", self._bad_bytes(tmp_path), "fid-bad",
                _provenance(), _cache_slot(), 1_000_000.0,
            )

        after = svc._disk_cache.read("keyhash", "historical")
        assert after is not None, "the good entry was evicted by a refused artifact"
        assert after["file_id"] == "fid-good", f"cache slot poisoned: {after['file_id']}"
        assert after["dataset"].geo_metadata["pg_ycoord"].max() <= 90
