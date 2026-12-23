# CRAF'd forecast API: changelog

Changes that affect partners: new or removed columns, outcomes or levels, and changes to the
ensemble or the models it combines. Newest first.

## Not yet released: tiny fractions of a death no longer count as a death

- **The chance of any deaths (`s_p_gt0`) and the deaths if there are any (`s_mean_if_any`,
  `s_median_if_any`) now count a draw as a death only from 0.5 upwards,** where it rounds to one.
  The same rule applies at every threshold: more than 25 deaths means 25.5 or more.
- **Why:** the CRAF'd forecast spreads each country's deaths over its cells, so most cells' draws
  include fractions such as 0.001. Each such fraction counted as a death. In the first month of
  the December forecast every one of the 64,742 cells had a chance of state-based deaths above 0,
  and the deaths "if there are any" were 0.1 in a typical cell.
- **What changes, first month of the December forecast:**
  - for grid cells, the chance of any deaths falls in almost every cell. The typical chance of
    state-based deaths falls from 4% to 0.2%, and the typical deaths if there are any rise from
    0.1 to about 2;
  - for regions, the typical chance of any deaths falls from about 10% to about 4%;
  - for countries, the chance of any deaths and the deaths if there are any do not change, because
    a country's draws are whole numbers. The chances of more than 25 deaths and above move by at
    most 0.03;
  - the expected deaths (`s_mean`) and the severe case (`s_severe_scenario`) do not change
    anywhere.
- Method version `crafdapi-methodology/5`. Details: `reports/2026-12-23_fractional_draws_rebaseline.md`.

## 2026-12-14 (release 0.13.0): the forecast's first month has an accurate name

- **Renamed:** the bulk-file header `X-Forecast-Made-In` is now `X-Forecast-First-Month`, and the
  slice field `forecast_made_in` is now `forecast_first_month`. The value is unchanged: the first
  month the forecast covers. The old name was wrong for a run made before the 20th of a month,
  which starts in the month before. The Python client and the notebooks read the new name.
- **Recorded deaths that arrive in a form the service cannot read are not served.** The
  forecast is then served without them, as when they are missing: only the recorded-deaths files
  and slices of past months answer `503`. Beside an unchanged forecast, the recorded deaths
  served before stay served.

## 2026-12-14 (release 0.12.0): the last good forecast survives a restart

- **A forecast that fails the checks no longer interrupts service at a restart.** The forecast
  served before stays served, also after the service restarts.
- **A forecast that starts a month late is recognised from the recorded deaths themselves,** not
  only from dates, so a late update of the source data cannot let it through.
- Nothing changes in the files, columns or addresses.

## 2026-12-13 (release 0.11.0): each delivery is checked before it is served

- **A delivery is served only after it passes the input gate** (ADR-047): its name and months, that
  every cell and draw is present, that the values are possible, that the forecast starts in the
  right month, and that the forecast and the recorded deaths agree.
- **A delivery that fails is not served.** The one served before stays. Before any delivery has
  passed, data requests answer `503`.
- **Recorded deaths that fail are held back** while the forecast is served, as when they are
  missing: only the recorded-deaths files answer `503`.
- Nothing changes in the files, columns or addresses.

## 2026-12-11 (release 0.10.0): forecast and recorded deaths in separate files

- **Two bulk files per outcome and level instead of one.**
  - `GET /bulk/forecast/{level}/{outcome}`: the forecast months and the summary columns.
  - `GET /bulk/history/{level}/{outcome}`: the months since January 1990 up to the month before
    the forecast, with the recorded deaths (`{outcome}_actual`).

  With three outcomes and three levels that is 18 files. A forecast file no longer carries an empty
  `{outcome}_actual` column, and a recorded-deaths file carries no summary columns.
- **Each file says where it came from,** in headers:
  - forecast files: `X-Forecast-Made-In`, and `X-Forecast-Run`, the forecast's own name, when it is
    known;
  - recorded-deaths files: `X-History-Last-Month`.
- **The forecast is served even when the recorded deaths are not available.** Only the
  recorded-deaths files then answer `503`.
- **The old address `GET /bulk/{level}/{outcome}` is retired.** Until 31 March 2027 it answers `410`
  with the two new addresses; after that, `404`. A slice too large to send (`413`) now names the two
  new files.
- **The Python client takes the kind of file first:** `client.download_bulk("forecast", level,
  outcome)` and `client.download_bulk_to("history", level, outcome, path)`. They return the file's
  headers instead of the month alone. Update the package before running a new notebook.
- The slice is unchanged: it still answers recorded and forecast months in one table.

## 2026-11-29 (release 0.9.0)

- **The Python client downloads bulk files.** `client.download_bulk(level, outcome)` returns one
  bulk file as a table; `client.download_bulk_to(level, outcome, path)` saves it. The notebooks use
  them, so update the package before running a new notebook.
- Nothing else changes for partners: the same routes, columns and keys.

## 2026-11-25 (release 0.8.0)

- **Only keys for CRAF'd's own project work.** The service now checks every key against CRAF'd's
  own Appwrite project; keys issued earlier stop working, and VIEWS issues new ones.
- **`/health` names the forecast run it serves** (`served_run`), and reports `degraded` also when
  the forecast's age cannot be measured or the store cannot be reached.

## 2026-11-22

- **Countries are added up by their GAUL country code,** the code partners use to name them,
  not by ISO3. Where one ISO3 code covers more than one GAUL country (`AUS`, `PYF`, `xFR`), each
  GAUL country is now its own row. A country without an ISO3 code is served with an empty
  `country_iso3`.

## 2026-11-21

- **No request waits for the forecast to load.** The service loads each new forecast by itself,
  when it starts and within a few minutes of a delivery, and builds the bulk files before it
  serves them. Until the first forecast is loaded after a restart, data requests answer `503`
  ("No forecast is available right now. Try again later.").
- **Every answer says which month the forecast was made in:** `forecast_made_in` in a slice
  (for example `"2026-07"`), and the header `X-Forecast-Made-In` with a bulk file.
- **A deleted key stops working within a minute.**
- **Nine bulk files replace the one admin-1 bulk file.** `GET /bulk/{level}/{outcome}` returns
  one Parquet file per level (`grid`, `admin1`, `country`) and outcome (`sb`, `ns`, `os`). Each
  file holds the same table as a slice with no options: every place, the recorded months and the
  forecast months. `/data/forecast/bulk` now answers `404`. A slice too large to send (`413`) now
  names the bulk file to download instead. Without the recorded deaths a bulk file is refused
  (`503`), as a slice is; it used to be sent with an empty recorded-deaths column.
- **New summary columns.** Each outcome `s` now has `s_p_gt0`, `s_p_gt25`, `s_p_gt100`,
  `s_p_gt500`, `s_p_gt1000` (the chance of more than that many deaths), `s_mean` (the expected
  number), `s_mean_if_any` and `s_median_if_any` (the deaths if there are any),
  `s_severe_scenario` (the average of the worst 5% of draws, empty below 20 draws) and
  `s_actual`; every row also has `n_draws`. Removed: `s_map`, the six `s_hdi50/90/95` bounds and
  `s_bimodality_flag`, which were 0 or empty in almost every row. Every summary is computed from
  the usable draws only, and a row without usable draws is empty, never 0. This applies to the
  slices and to the admin-1 bulk file (`/data/forecast/bulk`, now 39 columns).

## 2026-11-20

- **One slice route replaces the subset and HDI-MAP routes.** A slice is now
  `GET /slice/{level}/{outcome}?places=...&months=...&columns=...`, as the partner guide
  describes: levels `grid`, `admin1` and `country`; months written `2027-01`; countries named by
  their GAUL code. It returns the summary columns and the recorded deaths, never samples. The
  routes `/{pg|country|gaul1}/data/{forecast|historical}/subset` and
  `/{pg|country|gaul1}/analysis/{forecast|historical}/hdi-map` now answer `404`, and their
  options (`time_ids`, `entity_ids`, `features`, `sample_idx`, `with_metadata`, `aggregate`,
  `force_refresh`, `alpha`, `enforce_non_negative`) no longer exist.
- Every slice row carries `month` (`2027-01`) and `month_id`; grid rows also carry `latitude`
  and `longitude`. A place or month named twice comes back once; an option given twice
  (`?places=1&places=2`) answers `422`. Negative GAUL codes (the Azores, -3727 to -3730) can be
  asked for.
- Recorded deaths are served for months before the forecast only; the first forecast month,
  barely reported when the forecast is made, shows none. A slice reaching past months answers
  `503` if the recorded deaths cannot be loaded.
- A slice too large to compute or to send answers `413` before any work, saying to ask for fewer
  places or months. The summary columns are still the earlier set; the set decided on
  2026-11-17 follows (#204).
- **Levels removed: admin 0 (`gaul0`) and admin 2 (`gaul2`).** The service now has three levels:
  grid cell (`pg`), country (`country`) and admin 1 (`gaul1`). Admin 0 was the same geography as
  country. Requests to `/gaul0/...` and `/gaul2/...` now answer `404`.
