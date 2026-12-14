import tempfile
import os
import io

import numpy as np
import pandas as pd
import pytest
from pathlib import Path
from unittest.mock import Mock

from views_crafdapi.data.handlers import ForecastDataset


_METADATA_COLS = ForecastDataset._METADATA_COLS

# Root of the views-platform monorepo checkout (…/views_platform), the parent
# of this repo. Cross-repo falsification probes read sibling-repo source under it.
PLATFORM_ROOT = Path(__file__).resolve().parent.parent.parent


def make_fao_df(n_cells=4, n_months=2, n_samples=10, seed=42, targets=("pred_test", "pred_other")):
    """Synthetic forecast frame. ``targets`` names the per-cell sample columns; the default
    ``pred_test``/``pred_other`` are deliberately series-less (they exercise the reduction, which
    is naming-agnostic). Endpoint / consumer-naming tests pass real stems, e.g.
    ``targets=("pred_lr_ged_sb", "pred_lr_ged_ns", "pred_lr_ged_os")``, so the boundary rename
    (schema.series_of) resolves sb/ns/os."""
    rng = np.random.default_rng(seed)
    rows = n_cells * n_months
    data = {
        "pg_xcoord": [10.0, 11.0, 12.0, 13.0][:n_cells] * n_months,
        "pg_ycoord": [20.0, 21.0, 22.0, 23.0][:n_cells] * n_months,
        "country_iso_a3": ["AAA", "AAA", "BBB", "BBB"][:n_cells] * n_months,
        "admin1_gaul1_code": [1, 1, 2, 2][:n_cells] * n_months,
        "admin1_gaul1_name": ["Region1", "Region1", "Region2", "Region2"][:n_cells] * n_months,
        "admin1_gaul0_code": [10, 10, 20, 20][:n_cells] * n_months,
        "admin1_gaul0_name": ["Province1", "Province1", "Province2", "Province2"][:n_cells] * n_months,
        "admin2_gaul2_code": [100, 101, 200, 201][:n_cells] * n_months,
        "admin2_gaul2_name": ["District1", "District2", "District3", "District4"][:n_cells] * n_months,
        **{t: [rng.random(n_samples) for _ in range(rows)] for t in targets},
    }
    df = pd.DataFrame(data)
    month_ids = []
    cell_ids = list(range(100, 100 + n_cells))
    for m in range(600, 600 + n_months):
        month_ids.extend([m] * n_cells)
    df.index = pd.MultiIndex.from_arrays(
        [month_ids, cell_ids * n_months],
        names=["month_id", "priogrid_id"],
    )
    return df


@pytest.fixture
def rng():
    """Deterministic random number generator for reproducible tests."""
    return np.random.default_rng(42)


@pytest.fixture
def mock_path_manager():
    """Mock APIPathManager for tests that need path management."""
    manager = Mock()
    manager.cache = Path("/tmp/test_cache")
    manager.model_name = "test_model"
    return manager


@pytest.fixture
def fao_dataset():
    """Minimal ForecastDataset for aggregation and subset testing."""
    df = make_fao_df()
    return ForecastDataset(df)


@pytest.fixture
def parquet_bytes():
    """Valid parquet bytes from a FAO-compatible DataFrame."""
    df = make_fao_df()
    buf = io.BytesIO()
    df.to_parquet(buf)
    return buf.getvalue()


HISTORY_TARGETS = ["lr_ged_sb", "lr_ged_ns", "lr_ged_os"]


def make_history_bytes(n_months=4, n_cells=6, drop_row=None, first_month=600) -> bytes:
    """A recorded-deaths file in the form views-datafactory delivers it, as parquet bytes: one row
    per cell and month, every month holding every cell, sorted by month then cell, one number per
    type of violence, and the cell's place columns. The service reads such a file a row group at
    a time and takes no other form (#435). `drop_row` leaves one row out, so the grid has a hole."""
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(7)
    rows = n_months * n_cells
    data = {
        "month_id": np.repeat(np.arange(first_month, first_month + n_months), n_cells),
        "priogrid_id": np.tile(np.arange(100, 100 + n_cells), n_months),
        "pg_xcoord": np.tile(np.linspace(-10, 10, n_cells), n_months),
        "pg_ycoord": np.tile(np.linspace(-5, 5, n_cells), n_months),
        "country_iso_a3": np.array(["AAA", "BBB"] * (rows // 2 + 1))[:rows],
        "admin1_gaul1_code": np.tile(np.arange(n_cells, dtype=float), n_months),
        "admin1_gaul1_name": np.array([f"R{i}" for i in range(n_cells)] * n_months),
        "admin1_gaul0_code": np.tile(np.arange(n_cells, dtype=float) * 10, n_months),
        "admin1_gaul0_name": np.array([f"P{i}" for i in range(n_cells)] * n_months),
        "admin2_gaul2_code": np.tile(np.arange(n_cells, dtype=float) * 100, n_months),
        "admin2_gaul2_name": np.array([f"D{i}" for i in range(n_cells)] * n_months),
    }
    for target in HISTORY_TARGETS:
        data[target] = rng.gamma(2.0, 30.0, rows)
    df = pd.DataFrame(data)
    if drop_row is not None:
        df = df.drop(index=drop_row).reset_index(drop=True)
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    return buf.getvalue()


@pytest.fixture
def history_bytes():
    """A recorded-deaths file the service can read (4 months of 6 cells)."""
    return make_history_bytes()


def new_tmp_file(suffix: str) -> str:
    """A new, empty temporary file, created safely; the caller deletes it.

    Not ``tempfile.mktemp``, which returns a name without creating the file, so another process
    could create it first (#218, CodeQL py/insecure-temporary-file).
    """
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return path


def start_loader(mgr, key, store):
    """Load the forecast as the service does at start (ADR-044): with `key` as the server's key
    and `store` as the store it reads. Fails the test if nothing could be loaded."""
    from views_crafdapi.managers.forecast_loader import ForecastLoader

    from views_crafdapi.gate.measurements import MeasurementStore

    mgr._loader = ForecastLoader(mgr._dataset_service, mgr._disk_cache, mgr._bulk_files,
                                 key, lambda _key: store, gate_settings=gate_off(),
                                 measurements=MeasurementStore(mgr._disk_cache_root.parent / "gate"))
    assert mgr._loader.refresh(), "the loader could not load the stand-in forecast"
    return mgr._loader


def gate_off():
    """Gate settings with every check switched off, for tests whose stand-in deliveries are not
    real ones (a few cells, made-up months). The gate still runs and reports each check as off."""
    from views_crafdapi.gate import Settings
    from views_crafdapi.gate.checks import ALL_CHECKS
    return Settings({check.__name__: {"disabled": "a test's stand-in delivery, not a real one"}
                     for check in ALL_CHECKS})


def store_stand_in():
    """A stand-in for the Appwrite store that accepts only what the real class has: a call to a
    method `PredictionStoreManager` does not have, or with arguments it would not take, fails the
    test. A bare `MagicMock` accepts anything, so a renamed store method left every test green
    while production would have failed on every load (#434)."""
    from unittest.mock import create_autospec

    from views_crafdapi.managers.prediction import PredictionStoreManager

    return create_autospec(PredictionStoreManager, instance=True)
