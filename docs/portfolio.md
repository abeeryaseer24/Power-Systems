# Blackstart: A Power-Grid Simulator and Five Machine-Learning Studies

**Talha Yaseer Abeer** · Department of Electrical and Electronic Engineering (EEE), Islamic University of Technology (IUT)

talha.iut.eee@gmail.com

*Project portfolio*

[Live simulator](https://power-systems-dusky.vercel.app) · [Load-shedding forecast](https://power-systems-dusky.vercel.app/load-shedding) · [Code on GitHub](https://github.com/abeeryaseer24/Power-Systems)

**In three lines**

- I built a power-grid simulator that runs in a web browser, on 17 real transmission networks rebuilt from OpenStreetMap, and used it to replay 24 historical blackouts.
- On that simulator, and on public data from three grid operators, I ran five machine-learning studies, each tested on data the model had not seen.
- I then checked my own results with stronger tests. Some held, one failed on real data, and two turned out to rest on data errors, which I corrected.

![**The simulator** replaying the Bangladesh blackout of 4 October 2022. Every light is demand on a bus of the network model; the panel on the right follows the recorded sequence of events.](figures/shot_replay.jpg)

| Study | What I tested | Main result |
|---|---|---|
| A. Demand forecast, Great Britain | Later months, 46,478 half-hours | 3.52 % error against 2.79 % for the operator; averaging the two gives 2.64 % |
| B. Fast power flow | Line outages never seen in training | Loading error of 0.1 to 0.3 % of rating on four networks, against 0.5 to 2.0 % for linear screening |
| C. Dispatch under forecast error | A year of recorded South Australian days | A learned policy that tied with the optimiser on synthetic days fails on recorded ones; a learned storage value still saves $2.5 k a day |
| D. Cascading failures | Whole grids never seen in training | Average error of 22 % of load, against 31 % for guessing the average; a graph network is not clearly better than simple trees |
| E. Load shedding, Bangladesh | 2023–2026, 1,368 evenings | 8 % better than "same as last night"; no better than averaging that with the operator's plan |

---

## 1. Why I built it

Grid operators already have fast approximations: a linear screening of outages, a rule for dispatch, a forecaster's best estimate. A learned model is only useful if it still works when something new arrives, such as an outage it has not seen, an unusual day, or a different network. Many published results do not test that. I wanted to test it on every problem I tried, and to be able to look at the results on a map.

That needed realistic networks, which utilities rarely publish. So the first task was to build them.

## 2. How it is put together

| Layer | What I used |
|---|---|
| Grid data | OpenStreetMap through the Overpass API; Node.js pipeline that turns lines, substations and plants into a network model |
| Simulator | TypeScript: AC power flow, frequency dynamics, protection, load shedding; runs entirely in the browser |
| Interface | React and three.js |
| Machine learning | Python: LightGBM, PyTorch (graph network, PPO), HiGHS for linear and mixed-integer programmes |
| Models in the browser | Trained weights exported to JSON and evaluated in TypeScript; tests check them against Python |
| Automation | GitHub Actions for tests and the scheduled forecast; Vercel for hosting |

**The networks.** The 17 models range from 33 buses (Rome) to 476 (Moscow). Line impedances and ratings are typical values for each voltage class, because the map does not contain them. Demand is spread from population. The models are realistic in shape, not copies of the real systems, and they have not been validated against utility data.

![**The 17 networks,** drawn from their bus coordinates. Orange: 300 kV and above.](figures/fig1_grids.svg)

**The simulator.** Each electrical island has its own frequency, governor response and automatic generation control. AC power flow is solved every quarter second. Overloaded lines trip, distance and out-of-step protection act, under-frequency relays shed load, and an island collapses below 47.5 Hz on a 50 Hz system.

## 3. Problems that were hard to solve

**The power flow that would not start.** The simulator uses the fast decoupled method, starting each solution from the last one. On the Türkiye model the very first solution failed, so there was nothing to start from. I added a full Newton–Raphson solver for that first point and full line reactors for the lightly loaded long lines. Later, when I used the same solver to label training data, I found the wider lesson: "the solver failed" is not the same as "there is no solution". On the IEEE 118-bus case, Newton–Raphson solves 53 % of the cases the fast method gives up on. My first version had labelled all of them unsolvable.

**The unit that changed.** Bangladesh's daily reports give energy in MWh until 22 January 2025 and in GWh afterwards, with no notice in the file. A model trained across the change sees demand fall by a factor of a thousand. The parser now recognises the unit from the size of the number, and a test covers it.

**The plan that was not zero.** On 14 of 508 days the Bangladesh operator published no load-shedding plan. My code filled the gaps with zero, which scored the operator as if it had promised no shedding. That made the operator's error look 11 MW larger than it was. I now leave those days out.

**The blackouts that had already happened.** For the cascade study I simulated 9,929 faults on 17 grids. While checking the results I ran the same grids with **no fault at all**, and some of them collapsed anyway. In 72 % of the Istanbul samples the grid was already dark before the fault. A model can score well on such samples by noticing that the grid is dead. I removed 1,460 samples and ran the whole study again.

## 4. The studies

### A. Day-ahead demand forecast for Great Britain

I trained a LightGBM model on eight years of demand and weather, retrained it every month, and gave it only the weather forecast that was available at the time. The benchmark is the forecast published by the system operator, NESO.

| Forecast | Mean error | MAPE |
|---|---|---|
| Same half-hour last week | 2,063 MW | 8.20 % |
| My model | 870 MW | 3.52 % |
| NESO | 690 MW | 2.79 % |
| **Average of my model and NESO** | **650 MW** | **2.64 %** |

- My model does not beat the operator. It makes different mistakes, so the average is 41 MW better than NESO alone (95 % CI 24 to 57).
- The 80 % interval covered 79 % of half-hours after conformal calibration, up from 59 %. That average hides weak spots: 74.5 % in winter, 70 % between 12:00 and 16:00, and 69 % in the highest 1 % of demand.
- **What I would fix next:** calibrate the interval separately by season and time of day, and add embedded solar output as an input.

![**A winter week:** actual demand, my forecast with its calibrated interval, and NESO's forecast.](figures/fig3_forecast_week.svg)

### B. Fast power flow for outages never seen in training

If a line is lost, what happens to every other line? I trained networks to answer that without a full AC solution, then tested them on outages that were withheld completely.

| Loading error on unseen outages | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Network given only the number of the lost line | 2.25 % | 1.21 % | 1.17 % | 1.03 % |
| Linear (DC) screening | 1.83 % | 1.07 % | 2.04 % | 0.48 % |
| My surrogate: DC result plus a learned correction | 0.45 % | 0.17 % | 0.32 % | 0.08 % |
| **Graph network with the same inputs** | **0.29 %** | **0.14 %** | **0.25 %** | **0.08 %** |

- What matters is how the outage is described. Telling the network which line was lost teaches it to memorise lines. Telling it what the loss does to the flows lets it handle a new one.
- The graph network finds at least 98 % of overloads on every network. Linear screening finds 72 % on the IEEE case.
- Predicting that **no solution exists** needed a different model. The network's own warning failed on new outages; a small model that sees only measures of overall stress worked, though on the IEEE case it is less selective.
- **What I would fix next:** double outages, transfer between networks, and a comparison with a faster approximate AC solver.

![**Loading error on unseen outages,** on a logarithmic scale. Mean of three training runs.](figures/b_fig1_error.svg)

### C. Dispatch under forecast error

I modelled a South-Australia-like system as one node with wind, solar, gas, batteries and an interconnector, and compared a learned policy with the standard method, rolling optimisation. I first tested on synthetic days, then on a full year of recorded ones, using the forecasts the market operator really issued.

| Cost above perfect foresight | 300 synthetic days | 365 recorded days |
|---|---|---|
| Learned policy, trained on synthetic days | +14.5 % | **+40.5 %** |
| The same policy after a year of recorded training | | +24.5 % |
| Rolling optimisation | +14.3 % | +18.7 % |
| **Rolling optimisation with a learned value for stored energy** | **+13.9 %** | **+18.5 %** |

- **On synthetic days the policy looked as good as the optimiser. On recorded days it cost $204 k a day more.** About half of that came from negative electricity prices: 25 % of recorded half hours, 2 % of my synthetic ones.
- Learning worked where it was a small part of the optimiser. The learned storage value saves $2.5 k a day on recorded days (95 % CI 1.7 to 3.4), and $3.0 k when gas plant is modelled as units with start-up costs.
- Imperfect forecasts cost $176 k a day, so better forecasts matter far more than either method.
- **What I would fix next:** an optimiser that plans for forecast error, and more recorded years for training.

![**Cost above perfect foresight** on synthetic and on recorded days.](figures/c_fig1_error.svg)

### D. Cascading failures on grids never seen in training

A cascade starts with a few outages and can end in a blackout. I simulated thousands of them on 17 city and country grids and trained models to predict how much load is lost. The hard test is a grid the model has never seen.

| | Error, same grids | Error, unseen grids | Finds the buses that lose supply, unseen grids (AUC) |
|---|---|---|---|
| Guessing the average | 30.2 % | 31.1 % | |
| Boosted trees on simple features | 12.0 % | 23.6 % | **0.90** |
| Graph network | **8.1 %** | **22.0 %** | 0.84 |

*Error is the average miss in the share of load lost, in percentage points. AUC is 0.5 for chance and 1 for perfect.*

- **The graph network's lead mostly disappears on new grids.** It is clearly better on grids it knows. On new ones it is better on 10 of 17, and the average difference is not statistically clear (2.3 points, 95 % CI −0.1 to 4.9).
- For finding which buses lose supply on a new grid, the simple trees are better.
- On the IEEE 118-bus test case the graph network misses by 20.0 points and the trees by 24.9. A graph network trained on that grid misses by 10.1.
- **What I would fix next:** more grids, and a check against recorded blackouts. All labels come from my own simulator.

![**Error on each grid** when it is withheld from training.](figures/d_fig1_grids.svg)

### E. Load shedding in Bangladesh

I joined the operator's hourly record to its daily reports to get 11.5 years of evening-peak load shedding, and forecast tonight and tomorrow from what is known at 11:00.

| Forecast for tonight, 2023–2026 | Mean error |
|---|---|
| Same as last night | 167 MW |
| Gradient-boosted trees | 162 MW |
| **Trees averaged with last night** | **154 MW** |

- The forecast is better than "same as last night" in all four test years, by 8 % overall (13 MW, 95 % CI 7 to 20).
- On the 494 days with an operator's plan, averaging the plan with last night's value needs no learning and is just as good (224 against 228 MW).
- It does not see severe evenings coming. Of 38 evenings above 1,000 MW that followed a milder one, it called one.
- **What I would fix next:** fuel deliveries and plant outages start and end these episodes, and neither is in the daily report. I would look for that data first.

![**The study page:** two years of evenings, one square a day. Rings mark shedding that was in the operator's plan.](figures/shot_loadshed.jpg)

**About the public forecast page.** The scheduled job has not been able to fetch a new report since the one for 21 November 2026, although I can reach the reports from another network. The page says which report it is using. Fixing the job is the next step.

## 5. What these studies do not show

- **Studies B and D learn my simulator, not real events.** A good score means the model learned the simulator's physics. No utility data or real disturbance records were available to check them.
- **Protection is simplified,** and operators take no action in the 90 seconds of a simulated cascade.
- **Study C uses recorded inputs but a model fleet.** It compares methods and does not estimate savings in the real market.
- **The test years in Studies A and E are not blind to me.** The models never saw them, but I did while improving the work. New months will be the fair test.

## 6. Reproducing the numbers

Each study has a result file in the repository, and a script checks the main numbers in this document against those files (`ml/tests/test_documents.py`).

| Study | Data and training scripts | Checks | Results |
|---|---|---|---|
| A | `ml/fetch_neso.py`, `ml/fetch_weather.py`, `ml/forecast.py`, `ml/calibrate.py` | `ml/forecast_review.py` | `docs/results/forecast_review.json` |
| B | `src/ai/powerflow-data.test.ts` (data generator), `ml/powerflow.py` | Newton–Raphson comparison inside the generator | `docs/results/powerflow_review.json` |
| C | `ml/fetch_aemo.py`, `ml/dispatch.py`, `ml/dispatch_finetune.py` | `ml/dispatch_review.py`, `ml/dispatch_real.py`, `ml/dispatch_real_policy.py` | `docs/results/dispatch_real.json`, `dispatch_review.json` |
| D | `src/ai/cascade-data.test.ts` (data generator), `ml/gnn.py` | `src/ai/cascade-control.test.ts`, `ml/gnn_review.py` | `docs/results/cascade_review.json` |
| E | `ml/fetch_pgcb.py`, `ml/parse_pgcb.py`, `ml/loadshed_long.py` | `ml/loadshed_review.py` | `docs/results/loadshed_review.json` |

Everything was trained on one laptop with an 8 GB RTX 5060.

## 7. Further reading

Studies B to E each have their own paper draft, with the full method, related work and limitations:

- [Load-shedding forecasting in Bangladesh](https://github.com/abeeryaseer24/Power-Systems/blob/main/docs/loadshed-paper.pdf)
- [Learned AC power flow for unseen outages](https://github.com/abeeryaseer24/Power-Systems/blob/main/docs/paper-powerflow.pdf)
- [Dispatch under forecast error](https://github.com/abeeryaseer24/Power-Systems/blob/main/docs/paper-dispatch.pdf)
- [Cascade prediction on unseen grids](https://github.com/abeeryaseer24/Power-Systems/blob/main/docs/paper-cascades.pdf)

The [technical report](https://github.com/abeeryaseer24/Power-Systems/blob/main/docs/report.pdf) describes the simulator's equations and assumptions.

Grid data © OpenStreetMap contributors, Open Database Licence. British demand data: NESO. South Australian market data: AEMO. Bangladesh data: Power Grid Bangladesh PLC, and the hourly record of Rafi and Shekh (Mendeley Data, 2026). Weather: ERA5 and archived forecasts through Open-Meteo.
