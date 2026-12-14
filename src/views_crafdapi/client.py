"""
Lightweight client for the VIEWS CRAF'd Prediction API.

Convenience wrappers for downloading bulk files and fetching slices as pandas
DataFrames. Intended for notebooks, scripts, and external consumers.
"""

import tempfile
import time
from pathlib import Path

import pandas as pd
import requests

from views_crafdapi.forecast.serialize.schema import (   # the names, spelled once
    FIRST_MONTH_FIELD,
    FIRST_MONTH_HEADER,
    LAST_RECORDED_MONTH_HEADER,
    RUN_HEADER,
)

__all__ = ["CrafdApiClient", "FIRST_MONTH_FIELD", "FIRST_MONTH_HEADER", "LAST_RECORDED_MONTH_HEADER", "RUN_HEADER"]

_BUSY = (502, 503, 504)   # a busy server; 503 also while the service loads a new forecast
_DROPPED = (requests.exceptions.Timeout, requests.exceptions.ConnectionError,
            requests.exceptions.ChunkedEncodingError)


# Where a bulk file came from (ADR-046 §1). Each kind of file must carry its own.
_SOURCE_HEADERS = (RUN_HEADER, FIRST_MONTH_HEADER, LAST_RECORDED_MONTH_HEADER)
_REQUIRED_HEADER = {"forecast": FIRST_MONTH_HEADER, "history": LAST_RECORDED_MONTH_HEADER}


class CrafdApiClient:
    """Stateless client for the VIEWS CRAF'd Prediction API."""

    def __init__(self, base_url: str, api_key: str, *, timeout: float = 30.0):
        self._base_url = base_url.rstrip("/")
        self._headers = {"X-API-Key": api_key}
        self._timeout = timeout

    @staticmethod
    def _extract_detail(response: requests.Response) -> str:
        try:
            return response.json().get("detail", response.text[:300])
        except (ValueError, AttributeError):
            return response.text[:300]

    def _get_json(self, endpoint: str, params: dict | None = None) -> dict:
        """GET ``/{endpoint}`` and return parsed JSON, raising ``RuntimeError`` on non-200."""
        response = requests.get(
            f"{self._base_url}/{endpoint}",
            headers=self._headers,
            params=params,
            timeout=self._timeout,
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"API error {response.status_code} on /{endpoint}: {self._extract_detail(response)}"
            )
        return response.json()

    def health(self) -> dict:
        response = requests.get(
            f"{self._base_url}/health", headers=self._headers, timeout=self._timeout
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"API error {response.status_code} on /health: {self._extract_detail(response)}"
            )
        return response.json()

    def slice(
        self,
        level: str,
        outcome: str,
        *,
        places: list[int] | None = None,
        months: list[str] | None = None,
        columns: list[str] | None = None,
    ) -> pd.DataFrame:
        """Fetch a slice of one outcome at one level as a DataFrame.

        Wraps ``GET /slice/{level}/{outcome}``. Each row is one place in one month: the place's
        id and names, ``month`` (written ``2027-01``), then the outcome's summary columns.
        Forecast months carry the summaries; past months carry the recorded deaths in
        ``{outcome}_actual``.

        **Not every column is a count of deaths.** The ``_p_gt{c}`` columns are chances, 0 to 1,
        and ``n_draws`` counts the draws. See ``docs/api/data_dictionary.md``.

        Parameters
        ----------
        level : str
            ``"grid"``, ``"admin1"`` or ``"country"``.
        outcome : str
            ``"sb"``, ``"ns"`` or ``"os"`` today.
        places : list[int], optional
            Place ids at that level: PRIO-GRID cell ids, GAUL admin-1 codes, or GAUL country
            codes. Default: all places.
        months : list[str], optional
            Months written year-month, such as ``"2027-01"``. Default: all months.
        columns : list[str], optional
            Summary column names. Default: all. The place names and ``month`` always come back.
        """
        if isinstance(places, str) or isinstance(months, str) or isinstance(columns, str):
            raise TypeError("places, months and columns are lists, such as places=[161, 160]")
        params: dict = {}
        if places is not None:
            # int(): ids read from a file often arrive as floats (1301.0); the API takes 1301.
            params["places"] = ",".join(str(int(p)) for p in places)
        if months is not None:
            params["months"] = ",".join(months)
        if columns is not None:
            params["columns"] = ",".join(columns)
        payload = self._get_json(f"slice/{level}/{outcome}", params=params)
        return pd.DataFrame.from_records(payload["rows"], columns=payload["columns"])

    def download_bulk_to(self, kind: str, level: str, outcome: str, path, *,
                         wait_seconds: float = 60) -> dict:
        """Save one bulk file (``GET /bulk/{kind}/{level}/{outcome}``) at ``path`` and return
        where it came from, as the file's headers:

        - ``kind="forecast"``: the forecast months. ``{"X-Forecast-First-Month": "2026-11",
          "X-Forecast-Run": "..."}`` (the run only when the service knows it).
        - ``kind="history"``: the recorded months. ``{"X-History-Last-Month": "2026-10"}``.

        The file is written beside ``path`` and renamed only when complete, so an interrupted
        download never leaves a file that looks whole. A busy server (502, 503, 504) or a
        dropped connection is tried again twice, ``wait_seconds`` apart. Any other answer
        raises ``RuntimeError`` with the service's own explanation.
        """
        path = Path(path)
        partial = path.with_name(path.name + ".part")
        route = f"/bulk/{kind}/{level}/{outcome}"
        required = _REQUIRED_HEADER.get(kind)
        if required is None:
            raise ValueError(f"kind must be one of {sorted(_REQUIRED_HEADER)}, not {kind!r}")
        try:
            for attempt in (1, 2, 3):
                try:
                    with requests.get(f"{self._base_url}{route}", headers=self._headers,
                                      timeout=600, stream=True) as response:
                        if response.status_code in _BUSY and attempt < 3:
                            print(f"The server answered {response.status_code}; "
                                  f"trying again in {wait_seconds:.0f} seconds...")
                        elif not response.ok:
                            raise RuntimeError(f"API error {response.status_code} on {route}: "
                                               f"{self._extract_detail(response)}")
                        else:
                            if not response.headers.get(required):
                                raise RuntimeError(f"{route} did not say where it came from "
                                                   f"(no {required} header).")
                            source = {name: response.headers[name] for name in _SOURCE_HEADERS
                                      if response.headers.get(name)}
                            with open(partial, "wb") as out:
                                for chunk in response.iter_content(chunk_size=1 << 20):
                                    out.write(chunk)
                            partial.replace(path)
                            return source
                except _DROPPED:
                    if attempt == 3:
                        raise
                    print(f"The download timed out or dropped; trying again in {wait_seconds:.0f} seconds...")
                time.sleep(wait_seconds)
        finally:
            partial.unlink(missing_ok=True)   # never leave a partial file behind

    def download_bulk(self, kind: str, level: str, outcome: str, months: list[str] | None = None,
                      columns: list[str] | None = None) -> tuple[pd.DataFrame, dict]:
        """One bulk file as a DataFrame, and where it came from (as ``download_bulk_to``).

        The file is saved to a temporary file first (a grid history file is about 120 MB); with
        ``months`` and ``columns``, only those are read from it. Retries as ``download_bulk_to``.
        """
        with tempfile.TemporaryDirectory() as folder:   # private to this user, removed after
            name = Path(folder) / "bulk.parquet"
            source = self.download_bulk_to(kind, level, outcome, name)
            filters = [("month", "in", list(months))] if months else None
            return pd.read_parquet(name, columns=columns, filters=filters), source
