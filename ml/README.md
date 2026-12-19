# ml

Python side of Blackstart. Two forecasting studies live here, plus the surrogate, grid GNN and dispatch experiments. Each script writes a JSON file into `public/data`, and the web app reads those files directly, so nothing here runs in production.

## Setup

```
python -m venv ml/.venv
ml/.venv/bin/pip install -r ml/requirements.txt      # Windows: ml\.venv\Scripts\pip
```

PyTorch is only needed for the surrogate, GNN and dispatch scripts. For the two forecasting studies you can install everything except `torch`.

## Tests

```
cd ml && python -m pytest
```

The tests need no raw data. They cover the report parser, the load-shedding helpers (window flags and the block bootstrap), the day-ahead feature builder (including checks that no lag reaches into the target day), the tree export used by the browser, and a set of consistency checks on the committed backtest files.

## Reproducing the two studies

The raw data is not in the repository. The fetch scripts pull it on demand into `ml/data`, which is gitignored.

**GB day-ahead demand** (NESO half-hourly demand plus weather)

```
python ml/fetch_neso.py
python ml/fetch_weather.py
python ml/forecast.py        # trains, prints the backtest
python ml/export.py          # writes public/data/forecast/gb_model.json and gb_backtest.json
```

**Bangladesh load shedding** (PGCB daily reports, about 2.5 GB of spreadsheets)

```
python ml/fetch_pgcb.py      # optional arguments: newest and oldest report id
python ml/parse_pgcb.py      # daily.csv, curve.csv, forecast.csv
python ml/loadshed.py        # test-day backtest, writes bd_backtest.json
python ml/loadshed_final.py train
```

The daily job in `.github/workflows/loadshed.yml` runs `ml/loadshed_live.py`, which only needs the small saved state in `public/data/loadshed/live_state.json`. It does not need the report archive. `python ml/loadshed_live.py --seed` rebuilds that state from a local parsed archive.

## Backtest rules

Load shedding is scored on days from 2025-07-01 onward, and the GB model on days from 2024-01-01 onward. Neither period is used for fitting. Each study reports the model next to its own baselines (the grid operator's forecast, persistence, simple lags), so the numbers can be read as a gain or a loss.
