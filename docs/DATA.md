# Where the data behind the portfolio and the papers lives

The tables below list every dataset behind `docs/portfolio.md` and the four paper drafts, where it is stored, whether it is in git, and how to rebuild it. Paths are relative to the repository root (`E:\Power Systems`).

**Rule of thumb:**
- **Committed (in git, on GitHub):** small, final outputs that the website and the documents read, under `public/data/` and `docs/results/`.
- **Local only (gitignored):** large raw downloads and generated training data, under `ml/data/` and `scripts/osm/.cache/`. They can all be rebuilt with the commands given, but downloading again takes hours, so back them up (an external drive or cloud folder).

## 1. Grids and cities (OpenStreetMap)

| What | Path | In git | Size | Rebuild |
|---|---|---|---|---|
| Raw OpenStreetMap downloads (Overpass API) | `scripts/osm/.cache/` | no | ~1.1 GB | `node scripts/osm/build.mjs <id>` (grids), `node scripts/osm/city-fetch.mjs` (cities) |
| 17 transmission grids | `public/data/regions/<id>.json` and `index.json` | yes | 7.3 MB | `node scripts/osm/build.mjs <id>` (uses the cache) |
| Real cities (Dhaka, Delhi) | `public/data/cities/<id>.json/.bin` and `index.json` | yes | 7.2 MB | `node scripts/osm/city-build.mjs <id>` |
| Grid and city settings, with sources for every number | `scripts/osm/regions.mjs`, `scripts/osm/cities.mjs` | yes | | |

## 2. Study A: demand forecaster (Great Britain)

| What | Path | In git | Size | Rebuild |
|---|---|---|---|---|
| NESO demand and forecasts, Open-Meteo weather (raw CSV) | `ml/data/raw/` | no | 38 MB | `ml/.venv/Scripts/python ml/fetch_neso.py`, then `ml/fetch_weather.py` |
| Backtest run (predictions, monthly errors, calibration) | `ml/runs/2026-11-21/` | no | | `ml/forecast.py`, then `ml/calibrate.py` |
| Error of the averaged forecast, interval coverage by season and hour | `docs/results/forecast_review.json` | yes | | `ml/forecast_review.py` |
| Exported model and backtest summary | `public/data/forecast/gb_model.json`, `gb_backtest.json` | yes | 6.3 MB | `ml/export.py` |

## 3. Study B: learned power flow (surrogate)

| What | Path | In git | Size | Rebuild |
|---|---|---|---|---|
| 30,000 load-flow samples per grid | `ml/data/surrogate/<grid>.bin/.json` | no | 269 MB | `DATA=1 REGIONS=dhaka,adelaide,london N=30000 npx vitest run src/ai/surrogate-data.test.ts` |
| Second round: stressed samples checked with Newton–Raphson, four grids | `ml/data/powerflow/` | no | 230 MB | `DATA=1 REGIONS=<grid> HI=<max load> N=<n> PART=<k> npx vitest run src/ai/powerflow-data.test.ts` |
| IEEE 118- and 300-bus cases (MATPOWER) | `ml/data/matpower/` | no | | `ml/matpower.py` |
| Results in the power-flow paper | `docs/results/powerflow_review.json` | yes | | `ml/powerflow.py` |
| Trained models and first-round results (website) | `public/data/surrogate/<grid>.json` (field `metrics`) | yes | 5.5 MB | `H=256 ml/.venv/Scripts/python ml/surrogate.py <grid>` |

## 4. Study C: RL dispatch (South Australia)

| What | Path | In git | Size | Rebuild |
|---|---|---|---|---|
| Trained policies and the storage-value model | `ml/data/dispatch_*.pt`, `dispatch_value.pkl` | no | ~4 MB | `ml/dispatch.py 400`, then `ml/dispatch_finetune.py 600`, then `ml/dispatch_finetune.py 800 resume` |
| AEMO records, November 2024 – October 2026 | `ml/data/aemo/` | no | ~300 MB (1.4 GB download) | `ml/fetch_aemo.py 2024-11 2026-10` |
| Results on recorded days | `docs/results/dispatch_real.json` | yes | | `ml/dispatch_real.py`, `ml/dispatch_real.py why`, `ml/dispatch_real_policy.py` |
| Results on synthetic days: error sweep, unit commitment | `docs/results/dispatch_review.json` | yes | | `ml/dispatch_review.py` |
| First-round results and 12 replay days (website) | `public/data/dispatch/sa.json` | yes | 152 KB | `ml/dispatch_eval.py` |

The synthetic days are generated from seeds. Test days use seeds 1–100 and 7,000,000–7,000,199, validation days 900,000–900,099.

## 5. Study D: cascade GNN

| What | Path | In git | Size | Rebuild |
|---|---|---|---|---|
| 9,929 simulated cascades | `ml/data/cascade/<grid>-<seed>.jsonl` | no | 224 MB | `DATA=1 REGIONS=<grids> N=400 SEED=<n> npx vitest run src/ai/cascade-data.test.ts` |
| Runs with no contingency, used to drop unusable samples | `ml/data/*control*.jsonl` | no | | `DATA=1 REGIONS=<grids> npx vitest run src/ai/cascade-control.test.ts` |
| Study, ablations and IEEE 118-bus test | `docs/results/cascade_review.json` | yes | | `ml/gnn_review.py`, `ml/gnn_review.py variant <name>`, `ml/gnn_review.py merge` |
| Generalisation experiments | `ml/runs/gnn/gen.jsonl` | no | | `ml/.venv/Scripts/python ml/gnn_gen.py` |
| Deployed model and results (copy of the above) | `public/data/cascade/gnn.json` (field `results`) | yes | 1.2 MB | `FINAL=1 ml/.venv/Scripts/python ml/gnn.py` |

## 6. Study E: Bangladesh load shedding

| What | Path | In git | Size | Rebuild |
|---|---|---|---|---|
| PGCB daily operation reports (one Excel file per day) | `ml/data/pgcb/raw/<id>.xlsx` | no | ~2.5 GB | `ml/fetch_pgcb.py` |
| Hourly record 2015–2026 and weather | `ml/data/pgcb_hourly/` | no | | Mendeley Data vpk8spw2mm; `ml/loadshed_long.py`, `ml/fetch_weather_bd.py` |
| Parsed reports and the spliced daily series | `ml/data/pgcb/*.csv` | no | | `ml/parse_pgcb.py`, `ml/loadshed_long.py` |
| Results in the paper | `docs/results/loadshed_review.json` | yes | | `ml/loadshed_review.py` (`tune`, `run 1`, `run 2`, `sens`, `zones`, `score`) |
| Website: two-year study, live model and forecast | `public/data/loadshed/` | yes | 3.8 MB | `ml/loadshed.py`, `ml/loadshed_final.py`, `ml/loadshed_live.py` |

## 7. The documents

| Document | Text | Figures |
|---|---|---|
| Project portfolio | `docs/portfolio.md` | `ml/figures.py`, `ml/figures_papers.py`, `scripts/paper/shot.mjs` |
| Load-shedding paper | `docs/loadshed-paper.md` | `ml/figures_loadshed.py` |
| Power-flow, dispatch and cascade papers | `docs/paper-powerflow.md`, `docs/paper-dispatch.md`, `docs/paper-cascades.md` | `ml/figures_papers.py` |
| Technical report | `docs/report.md` | |

Rebuild the PDF and Word versions with `python scripts/paper/build.py portfolio loadshed-paper paper-powerflow paper-dispatch paper-cascades` (needs Chrome and Word). `ml/tests/test_documents.py` checks the main numbers in the text against `docs/results/`.

## 8. What to back up

Everything in git is safe on GitHub. These local folders are not, and are slow to recreate:

1. `scripts/osm/.cache/`: days of OpenStreetMap downloads.
2. `ml/data/pgcb/`: hours of PGCB downloads.
3. `ml/data/cascade/` and `ml/data/surrogate/`: hours of simulation.
4. `ml/runs/`: full experiment logs.
5. `ml/data/raw/`: the forecaster's downloads.

Copying these five folders to an external drive or a cloud folder protects the whole study.
