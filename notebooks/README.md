# `views-crafdapi` notebooks

Worked examples for the CRAF'd Forecast API — how to **call the service**, **visualize** what it
returns, and **reproduce its analytics offline** on synthetic data.

The notebooks have two uses. They are **examples**: copy a cell and adapt it to your own work. And
they are a **first look at each new forecast**: several of them check the data as they go (that
every month is there, that the totals add up from grid cells to regions to countries, that the
forecast is the current one) and plot it, so that a person can judge whether it looks sound and
see what has changed since last time. They are a starting point for that look, not a complete
review. Add to them.

The API serves a **global** forecast (every land PRIO-GRID cell worldwide) and global
recorded deaths. `02` (section 2) maps the whole world for one month.

## What the forecasts are (and how to read them)

- These are **conflict-fatality** forecasts — an *input/driver* to food-security analysis, **not**
  a food-security, IPC, or hunger output.
- **Every number of deaths is a count** (ADR-024). The `{outcome}_p_gt{c}` columns are chances
  between 0 and 1, and `n_draws` counts draws.
- Three violence series, reported separately: `sb` state-based, `ns` non-state, `os` one-sided.
- Every served column is defined in the **[data dictionary](../docs/api/data_dictionary.md)**: start
  there if a column name is unclear.
- Method & skill: these forecasts come from **VIEWS** (<https://viewsforecasting.org>); consult VIEWS
  for methodology, validation, and appropriate-use guidance. Treat forecasts as probabilistic
  estimates with genuine uncertainty: read the chances and the severe case, not only the expected
  number.

## The three notebooks

> **`01` and `02` were rewritten for the bulk files and slices (#223)** and are stored without
> outputs until they are run against the live service after the next release. They were run end to
> end, all checks passing, against a local copy of the new service on 2026-11-25 (on the cached
> forecast, with its own expected run and number of draws).

| Notebook | Shows | Needs an API key? |
|---|---|---|
| [`01_quickstart.ipynb`](01_quickstart.ipynb) | The API end to end: the bulk download (a forecast file and a recorded-deaths file per outcome and level, `/bulk/forecast/…` and `/bulk/history/…`), recorded versus forecast months, the summary columns, slices with `CrafdApiClient.slice` (places by GAUL code, months written `2027-01`), and the three levels (grid, admin 1, country). | **Yes** (live API) |
| [`02_visualization.ipynb`](02_visualization.ipynb) | PRIO-GRID pixel maps via `views_crafdapi.plotting`: the whole world for one month, one country (expected deaths and the chance of more than 25), several months on one scale, the three outcomes side by side, recorded deaths next to the forecast. | **Yes** (live API) |
| [`03_offline_demo.ipynb`](03_offline_demo.ipynb) | The analytics the service performs (subsetting, the summaries of the draws, aggregation across levels, a map) run **in-process on synthetic data** (`_synthetic.py`). | **No** |
| [`04_monthly_download.ipynb`](04_monthly_download.ipynb) | The monthly job: downloads all eighteen bulk files (three levels × three outcomes, each a forecast file and a recorded-deaths file) into a `data/` folder where it runs (`notebooks/data/` when Jupyter is started in `notebooks/`), checks that each carries values in every month (every row names its place, the same places every month, draws in every forecast month, recorded deaths in every recorded month, complete and ordered summaries, the recorded deaths ending the month before the forecast) and that all files agree, and ends with one verdict. Part B explains what the files hold. About 500 MB of disk and 5 GB of memory. | **Yes** (live API) |
| [`05_totals.ipynb`](05_totals.ipynb) | Totals for a country or admin-1 region, and why to take them from the country and admin-1 files: expected deaths add up from grid cells, but the chance of deaths neither averages nor adds, and the severe case does not add. Each point measured on the data served; then which column to map at which level. | **Yes** (live API) |
| [`06_which_number_to_report.ipynb`](06_which_number_to_report.ipynb) | Which summary column answers which question, and how they relate, each measured on the data served: expected deaths are the chance times the size if any; likely-but-small against unlikely-but-large; the average against the median of the deaths if any; what the severe case averages; the thresholds; three maps with the right scale each; and the common misreadings. | **Yes** (live API) |
| [`07_is_the_data_current.ipynb`](07_is_the_data_current.ipynb) | Is the data I got the right data for today? Five checks from `/health` and the small country files: the newest delivery is the one served, the forecast's age is within the service's limit, its first month fits the forecast's date, it starts the month after the recorded deaths stop, and how many forecast months it has. Then the months on one line and the world's deaths across the join. | **Yes** (live API) |

## Conventions

- **Public surface only**: the API client (`CrafdApiClient`), the plotting helpers
  (`views_crafdapi.plotting`) and the dataset class for the offline demo. Bulk files come through
  the client too: `client.download_bulk(kind, level, outcome)` or `client.download_bulk_to(kind, level, outcome, path)`, where `kind` is `"forecast"` or `"history"`.
- **No secrets committed**: the live-API notebooks read the key from `.env` and print only whether
  it is set; stored outputs are checked for keys before a commit; `03` uses synthetic data with **fictional geography** (a toy
  lattice, fixed seed) so anyone can *Run All* with zero credentials.
- **`01`/`02` need a key to run;** once their outputs are stored (after the next release) they can
  be read without one. `03` always runs.

## Prerequisites & running

From any machine with `git` and [`uv`](https://docs.astral.sh/uv/) installed (the repository is
public, so no GitHub login is needed):

```bash
git clone https://github.com/views-platform/views-crafdapi.git
cd views-crafdapi
uv sync
cp .env.example .env        # then set CRAFD_KEY to your key
uv run --with jupyterlab jupyter lab notebooks/
```

`jupyterlab` is deliberately **not** a dev dependency — `--with` pulls it in for this command
only, so the default dev install stays lean. `uv sync` installs `ipykernel`, so the kernel also
works from VS Code or any Jupyter you already have.

The live-API notebooks (`01`, `02`, `04` to `07`) read your key from `CRAFD_KEY` in `.env` (request one from
the VIEWS team).

### The checks in `01`

Section 4 of `01_quickstart.ipynb`, "Is the data right?", stops the notebook with a plain message if
the served data is wrong: forecast months with gaps, empty or out-of-order summaries, totals that
do not add up from grid cells to countries, or, when you name one, a forecast run other than the
expected one. To check a release, set the run and its number of draws in `.env`, for example
`CRAFD_EXPECTED_RUN=chrome_box_forecasting_20261112_210150` and `CRAFD_EXPECTED_DRAWS=1024`;
unset, they are only shown. The checks read the grid files (the recorded-deaths file is about 120 MB), so section 4 takes
a minute or two. The same checks run in the post-deploy
smoke test (`views_crafdapi.data_checks`). Whether the numbers are plausible is judged by eye in
`02`, section 6: recorded deaths beside the forecast for the world, Nigeria and Ukraine.

### The checks in `07`

`07_is_the_data_current.ipynb` stops with a plain message when the data served is not current for
today: an older forecast served after a newer delivery failed to load, a forecast past the
service's age limit (taken from `/health`), a forecast whose first month is more than a month
before its date (a run made on old months),
months missing between the records and the forecast, or (if you set `CRAFD_EXPECTED_MONTHS`) a
forecast cut short. `CRAFD_EXPECTED_RUN` works as in `01`. It downloads only the country file, so
it runs in seconds. The checks are in `views_crafdapi.data_checks`;
`tests/test_is_the_data_current_notebook.py` runs its check cell against deliberately broken
answers.

`02` additionally needs `geopandas` for the border overlay (installed by `uv sync`).
`03_offline_demo.ipynb` needs no `.env` and no network.

### Outputs are committed on purpose (from the next release)

`01`, `02` and `04` to `07` are stored **with their executed outputs** once they have been run against the live
service (at the moment they are stored without: see above), matching views-faoapi. Someone
browsing this repo on GitHub sees the real numbers and the maps without needing a key —
which is the point, since these notebooks are the worked example an external analyst is pointed
at. `03_offline_demo.ipynb` stays stripped (also matching faoapi): it is deterministic and runs
in seconds, so stored output adds nothing.

The cost is honest: `02` stores its maps as embedded PNGs (about 1 MB before the rewrite), and re-executing it produces a large diff
even when nothing meaningful changed. Two consequences:

* **Do not strip the outputs** to make a diff smaller. That silently removes the only thing a
  browsing reader can see.
* **Re-execute both when the served run changes**: the outputs show a specific forecast and its
  months, so after a new delivery they describe something that is no longer live:

  ```bash
  .venv/bin/python -m pytest --nbmake notebooks/01_quickstart.ipynb notebooks/02_visualization.ipynb notebooks/04_monthly_download.ipynb notebooks/05_totals.ipynb notebooks/06_which_number_to_report.ipynb notebooks/07_is_the_data_current.ipynb
  # then, to refresh the stored outputs:
  uv run --with nbconvert jupyter nbconvert --to notebook --execute --inplace \
      notebooks/01_quickstart.ipynb notebooks/02_visualization.ipynb notebooks/04_monthly_download.ipynb notebooks/05_totals.ipynb notebooks/06_which_number_to_report.ipynb notebooks/07_is_the_data_current.ipynb
  ```

`--with nbconvert`, for the same reason as `--with jupyterlab` above: neither is in the dev group, and `.venv/bin/jupyter nbconvert` *looks* available — `--version` prints `7.16.6` — while actually running it raises `ModuleNotFoundError: No module named 'nbconvert'`. The command above was executed end to end before being written here.

Outputs are checked for secrets before commit: the auth cell prints `API key : set`, never the
value, and no long token appears in any stored output.

### The forecast months move

A forecast covers a window of months that advances with every delivery. `01` and `02` hard-code no
month: they read the forecast and recorded months from the data (forecast months
from the month in the `X-Forecast-Made-In` header on, recorded months before it),
so they keep working after a new delivery.

## Access, updates & citation

- **Getting a key:** request a key (`CRAFD_KEY`) from the VIEWS team
  (<https://viewsforecasting.org> / your CRAF'd–VIEWS point of contact). Base URL:
  `https://crafdapi.viewsforecasting.org`.
- **Which forecast am I looking at?** The API serves one forecast, the latest good one. A new one
  replaces it each month, so **record the date you fetched alongside any number or figure you
  cite** (forecasts are not reproducible across runs).
- **Methodology, skill & responsible use:** VIEWS (<https://viewsforecasting.org>).

## See also

- **[Data dictionary](../docs/api/data_dictionary.md)** — every served column, defined.
- API reference: [`docs/api/README.md`](../docs/api/README.md)
- Authentication & data source: ADR-027, ADR-028
