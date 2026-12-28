# A Learned Dispatch Policy That Ties on Synthetic Days Fails on Recorded Ones, While a Learned Storage Value Transfers

**Talha Yaseer Abeer**

Department of Electrical and Electronic Engineering (EEE), Islamic University of Technology (IUT)

talha.iut.eee@gmail.com

*Working draft, not yet submitted. Every number is produced by the scripts in Section VII.*

---

## Abstract

Learned dispatch policies are often tested on days from the same generator that produced their training days. We test one on recorded days instead. The model is a single half-hourly node with the approximate plant mix of South Australia: wind, solar, gas, batteries and one interconnector. On 300 synthetic days, a policy that imitates perfect-foresight decisions and is refined by reinforcement learning costs the same as a 4-hour rolling optimisation (difference $1.5 k per day, 95 % CI −2.2 to +5.0). We then run the same methods on 365 recorded days, November 2025 to October 2026, with the demand, renewable and price forecasts the market operator issued every half hour. The tie disappears: the policy costs $204 k per day more than the optimiser (CI 163 to 249). The size and persistence of forecast errors do not explain the loss. About half of it comes from prices below zero, which are ten times as common in the records as in the synthetic days, and it is largest on days of low net demand, which are five times as common. Refining the policy on a year of recorded days closes three quarters of the gap, but it still loses by $54 k per day (CI 41 to 68). A learned value for stored energy inside the optimiser does transfer. It saves $2.5 k per day (CI 1.7 to 3.4) on recorded days, and $3.0 k (CI 0.9 to 5.4) when gas plant is modelled as units with start-up costs. That saving is small: imperfect forecasts cost $176 k per day. Demand, renewables, prices and forecasts are recorded, but the plant fleet is a model, so the results compare methods and do not estimate savings in the real market.

**Index terms:** economic dispatch, energy storage, model predictive control, reinforcement learning, imitation learning, distribution shift, South Australia.

---

## I. Introduction

A system with much wind and solar power and limited storage must decide every half hour how to use its battery and slow plant, before it knows what demand and renewables will be. Rolling optimisation, also called model predictive control (MPC), solves a short look-ahead problem on current forecasts, applies the first step and repeats. It has two known weaknesses: it treats the forecast as exact, and it needs a value for the energy left in storage when its window ends.

Reinforcement learning (RL) avoids both in principle, because it learns from outcomes. This paper asks three questions:

1. Can a learned policy match rolling optimisation?
2. Does a learned storage value improve the optimiser?
3. Do both answers survive the move from synthetic days to recorded ones, with the forecasts the operator really issued?

An earlier version of this paper used synthetic days only and could not answer the third question. The answer changes its main conclusion.

## II. Related work

Comparisons of RL and MPC for storage are mixed. They trade data efficiency, online computation and robustness [1]. RL has matched MPC in multi-energy systems when constraints were handled carefully and the agent was pre-trained [2]. Demonstrations from simple rules can improve RL battery dispatch [3]. We demonstrate from hindsight-optimal decisions instead, keep the optimiser and the perfect-foresight cost as references, and test the policy on recorded days as well as on the synthetic days it was trained for.

## III. Dispatch model

### A. System

| Component | Size | Cost |
|---|---|---|
| Wind / solar farms | 2,730 / 450 MW | 0, curtailable |
| Rooftop solar | 2,400 MW installed | curtailed only as a last resort, $600/MWh |
| Combined-cycle gas | 1,300 MW, ramp 250 MW per half hour | $85/MWh |
| Open-cycle gas | 2,100 MW | $170/MWh |
| Oil | 181 MW | $320/MWh |
| Batteries | 600 MW, 750 MWh, 90 % round trip | $8/MWh discharged |
| Interconnector | 650 MW import, 500 MW export | neighbour's price |
| Unserved energy | | $15,000/MWh |

At least 300 MW of synchronous plant must run at all times. Battery energy below the starting level at the end of the day is charged at $120/MWh.

### B. Sequence of events

Every half hour the dispatcher sets the combined-cycle target, the battery and the interconnector from forecasts reaching 4 hours ahead. The actual demand and renewables then arrive. The same balancing rule applies to every method: open-cycle gas and oil cover a shortfall, and renewables are curtailed on a surplus.

### C. Synthetic days

Demand, rooftop solar, wind and the neighbour's price are drawn from simple stochastic models with ranges set from published South Australian figures. Forecast errors are Gaussian and grow with the square root of the lead time, from about 35 MW for demand and 90 MW for renewables half an hour ahead. They are independent between issue times. The neighbour's price is known exactly.

### D. Recorded days

All data come from the public archive of the Australian Energy Market Operator (AEMO) [6]:

- **What happened:** South Australian demand, the available output of its wind and solar farms, and the Victorian spot price, averaged to half hours. Rooftop solar is already subtracted from demand.
- **What was forecast:** AEMO's pre-dispatch run for every half hour, with its forecasts of the same quantities up to 4 hours ahead, including the price.

The **training year** is November 2024 to October 2025 (363 days; two lack complete data). The **test year** is November 2025 to October 2026 (365 days). A run is published about two minutes after the half hour it is used for has begun, so we also test with the run before it.

The plant fleet, its costs and the balancing rules stay those of the model. **Only the inputs are recorded.** The costs below are therefore not those of the real system.

| | Synthetic days | Recorded test year |
|---|---|---|
| Mean demand / available renewables | 1,102 / 883 MW | 1,298 / 1,055 MW |
| Demand forecast error, 0.5 h / 4 h ahead (standard deviation) | 34 / 98 MW | 54 / 116 MW |
| Renewables forecast error, 0.5 h / 4 h ahead | 91 / 251 MW | 78 / 181 MW |
| Correlation of a renewables error with the next one | 0.02 | **0.87** |
| Half hours with a price below zero | 2 % | **25 %** |
| Highest price | $178/MWh | **$5,757/MWh** |
| Days whose net demand never exceeds 700 MW | 5 % | **26 %** |

### E. Variant with unit commitment

In the variant, the combined-cycle block becomes four 325 MW units. Each has a 130 MW minimum load, an $18,000 start-up cost, a minimum up time of 4 hours and a minimum down time of 3 hours. The unit parameters are round assumed values, not those of particular plants. The dispatch problem becomes a mixed-integer programme.

## IV. Methods

- **Rule.** A hand-written heuristic: combined-cycle plant follows the forecast residual demand, and the battery charges when power is cheap or in surplus.
- **MPC.** Rolling optimisation: a 4-hour linear programme solved with HiGHS [4] every half hour. Leftover battery energy has a fixed value of $120/MWh.
- **MPC with learned storage value.** A LightGBM model predicts the marginal value of stored energy at the end of the window. It is trained on the dual variables of perfect-foresight solutions and uses only inputs available at decision time. One version learns from 4,000 synthetic days, the other from the 363 recorded training days.
- **Learned policy.** A neural network trained to imitate perfect-foresight decisions, then refined with proximal policy optimisation (PPO) [5] for 1,400 rounds. The version used was chosen on 100 separate validation days. It was trained on synthetic days at the nominal error level only.
- **The same policy, refined on recorded days.** PPO continues for 1,000 rounds on four fifths of the training year. The version used was chosen on the remaining fifth.
- **Imitation of the training year.** The same network, trained only to copy perfect-foresight decisions of the recorded training year.
- **Perfect foresight.** One programme over the whole day with actual values. It is a lower bound on cost, not a usable method.

In the unit-commitment variant, MPC and perfect foresight become mixed-integer programmes, solved to gaps of 0.1 % and 0.2 %. The learned policy has no commitment decisions and was not adapted. The storage-value model was carried over **without retraining**.

**Test.** The synthetic test has 300 days, with a paired bootstrap over days. The recorded test uses every day of the test year. Its confidence intervals resample whole weeks, because neighbouring days are alike. The unit-commitment variant uses 100 synthetic days and every fourth recorded day. Nothing was fitted or chosen on the test year.

## V. Results

### A. Synthetic days: a tie

| Method | Cost per day | Above perfect foresight | Saving against MPC [95 % CI] | Days better than MPC |
|---|---|---|---|---|
| Rule | $1.517 M | +77.3 % | | 0 of 300 |
| Learned policy | $0.979 M | +14.5 % | −$1.5 k [−5.0, +2.2] | 135 |
| MPC | $0.978 M | +14.3 % | — | — |
| **MPC with learned storage value** | **$0.974 M** | **+13.9 %** | **+$3.5 k [3.0, 4.0]** | **246** |
| Perfect foresight | $0.856 M | — | +$122.2 k [118.1, 126.4] | 300 |

In the first round, PPO trained from scratch without imitation reached only 29.6 % above perfect foresight on 100 days. Imitation is what made the learned policy competitive. A further attempt, an RL agent that corrects the MPC decision, had not improved on MPC after 130 rounds.

With scaled forecast errors, still on synthetic days:

| Forecast error | MPC | MPC + storage value | Learned policy | Learned policy against MPC |
|---|---|---|---|---|
| Halved | +6.9 % | +6.5 % | +11.7 % | −$40.5 k [−43.3, −37.6] |
| Nominal | +14.3 % | +13.9 % | +14.5 % | −$1.5 k [−5.0, +2.2] |
| 50 % larger | +21.8 % | +21.5 % | +18.1 % | **+$31.3 k [26.4, 36.6]** |

On these days alone, one would conclude that the policy matches the optimiser and is the better choice when forecasts are poor. The learned storage value saves $4.1 k, $3.5 k and $3.0 k per day at the three error levels.

### B. Recorded days: the tie disappears

| Method, 365 recorded days | Cost per day | Above perfect foresight | Saving against MPC [95 % CI] | Days better than MPC |
|---|---|---|---|---|
| Rule | $1.541 M | +64.0 % | −$425.5 k [−471.2, −381.0] | 18 |
| Imitation of the training year | $1.359 M | +44.6 % | −$243.2 k [−268.4, −221.3] | 6 |
| Policy trained on synthetic days | $1.320 M | +40.5 % | −$204.2 k [−249.3, −163.5] | 27 |
| The same policy, refined on the training year | $1.170 M | +24.5 % | −$54.3 k [−68.0, −41.3] | 98 |
| MPC | $1.115 M | +18.7 % | — | — |
| MPC, storage value from synthetic days | $1.113 M | +18.5 % | +$2.0 k [+1.2, +2.9] | 147 |
| **MPC, storage value from recorded days** | **$1.113 M** | **+18.5 %** | **+$2.5 k [+1.7, +3.4]** | **168** |
| Perfect foresight | $0.940 M | — | +$175.9 k [+164.0, +187.3] | 365 |

![**Fig. 1.** Cost above perfect foresight for the same methods on synthetic and on recorded days.](figures/c_fig1_error.svg)

**The learned policy fails.** It is $204 k per day dearer than the optimiser it tied with on synthetic days, and better on only 27 of 365. Refining it on the recorded training year removes 73 % of that loss, but it still costs $54 k per day more. It was still improving slowly when training stopped, so more data or longer training might narrow the gap further. Imitation of the training year alone is no better than the original policy.

**The learned storage value transfers.** Learned on synthetic days it saves $2.0 k per day on recorded ones; learned on the training year, $2.5 k. The effect is small, about 0.2 % of cost, and appears on fewer than half of the days. On most of the others the two optimisers make the same decisions.

### C. Why the policy fails

We changed one property of the recorded days at a time.

| Change to the recorded days | Learned policy against MPC | Storage value against MPC |
|---|---|---|
| None | −$204.2 k [−249.3, −163.5] | +$2.5 k [+1.7, +3.4] |
| Forecast errors halved | −$257.4 k [−306.4, −214.8] | +$2.8 k [+1.9, +3.7] |
| Forecast errors 50 % larger | −$155.3 k [−197.0, −118.1] | +$2.7 k [+1.7, +3.7] |
| Forecast half an hour older | −$138.5 k [−171.4, −109.1] | +$1.9 k [+1.1, +2.6] |
| Errors independent in time, same size | −$207.1 k [−258.3, −161.5] | +$2.4 k [+1.6, +3.2] |
| Prices known exactly | −$200.7 k [−245.5, −163.2] | +$2.7 k [+2.0, +3.4] |
| Prices cut to −$40 to $300 | −$200.5 k [−249.8, −158.6] | +$2.5 k [+1.7, +3.4] |
| **No prices below zero** | **−$100.3 k [−108.9, −91.7]** |   |

**Forecast errors are not the cause.** Neither their size nor their persistence explains the loss. The policy's advantage under large errors, seen on synthetic days, does not appear at all.

**Prices below zero are about half of it.** Without them the loss falls from $204 k to $100 k per day. Victoria's price is negative in a quarter of all recorded half hours. The optimiser is then paid to import and does so. The policy had hardly met that situation.

**Unfamiliar days are the common factor.** The loss is $338 k per day on the quarter of days with the lowest peak net demand, and $130 k on the quarter with the highest. Such low-demand days are five times as common in the records as in the synthetic set. The policy met too few of them in training. The optimiser needs no training, so it has nothing to be unfamiliar with.

### D. With unit commitment

| Method, 92 recorded days | Cost per day | Above perfect foresight | Starts per day | Saving against MPC [95 % CI] |
|---|---|---|---|---|
| MPC, mixed-integer | $1.128 M | +20.0 % | 1.4 | — |
| **With learned storage value** | $1.125 M | +19.7 % | 1.4 | **+$3.0 k [+0.9, +5.4]** |
| Perfect foresight | $0.939 M | — | 0.9 | +$188.3 k [+169.4, +207.7] |

The storage value saves $3.0 k per day on recorded days (CI 0.9 to 5.4), close to the $2.8 k (CI 0.4 to 5.1) found on 100 synthetic days. No solve failed and no energy went unserved.

### E. Where the money is

On recorded days, imperfect forecasts cost the optimiser $176 k per day against perfect foresight, about 70 times what the learned storage value saves. Halving all forecast errors would cut its cost by $93 k per day. **Better forecasts are worth far more than a better dispatcher.**

## VI. Limitations

- **Only the inputs are recorded.** The fleet, its costs and the interconnector limits are simplified, and other regions do not react to the dispatch. The results do not estimate savings in the real market.
- **One test year,** with few price spikes: 0.2 % of half hours were above $300/MWh, against 1.0 % in the training year.
- **One policy design.** Other network sizes, safety layers or more recorded years might do better. Variation between training seeds was not measured.
- **The day is the horizon.** Each day starts with a half-full battery, and perfect foresight sees one day at a time.
- **The optimiser is deterministic.** Stochastic or robust MPC would use the persistence of forecast errors and is the natural next step.
- **One node.** There are no network limits, reserve requirements or intertemporal limits on open-cycle plant.
- **The learned policy was not tested with unit commitment.**

## VII. Reproducibility

Code: https://github.com/abeeryaseer24/Power-Systems

| Step | Script |
|---|---|
| Dispatch model, rule, MPC, PPO, perfect foresight | `ml/dispatch.py` |
| Imitation and refinement; storage-value model | `ml/dispatch_finetune.py`, `ml/dispatch_eval.py` |
| Synthetic error sweep and unit commitment | `ml/dispatch_review.py`, written to `docs/results/dispatch_review.json` |
| AEMO data | `ml/fetch_aemo.py` |
| Recorded days, causes, unit commitment | `ml/dispatch_real.py`, written to `docs/results/dispatch_real.json` |
| Policy refined on recorded days | `ml/dispatch_real_policy.py` |
| Figure | `ml/figures_papers.py` |

## VIII. Conclusion

On synthetic days, a learned policy and a rolling optimiser cost the same. On a year of recorded days, the policy loses by $204 k per day, and by $54 k after a year of recorded training. The main cause is conditions that the synthetic days contained too rarely: negative prices and very windy, low-demand days. A learned storage value inside the optimiser keeps a small, significant saving in every test, because the optimiser still handles whatever is unfamiliar. A dispatch policy should be judged on recorded days with real forecasts before any claim is made for it.

---

## References

[1] M. F. El Hajj Chehade, Y.-h. Cho, S. Chinchali and H. Zhu, "Should we use model-free or model-based control? A case study of battery management systems," arXiv:2407.15313, 2024.

[2] G. Ceusters et al., "Model-predictive control and reinforcement learning in multi-energy system case studies," *Applied Energy*, vol. 303, art. 117634, 2021.

[3] M. Sage, M. Staniszewski and Y. F. Zhao, "Economic battery storage dispatch with deep reinforcement learning from rule-based demonstrations," in *Proc. IEEE ICCAD*, 2023, doi: 10.1109/ICCAD57653.2023.10152299.

[4] Q. Huangfu and J. A. J. Hall, "Parallelizing the dual revised simplex method," *Mathematical Programming Computation*, vol. 10, pp. 119–142, 2018.

[5] J. Schulman, F. Wolski, P. Dhariwal, A. Radford and O. Klimov, "Proximal policy optimization algorithms," arXiv:1707.06347, 2017.

[6] Australian Energy Market Operator, "Market Management System Data Model (MMSDM) monthly archive," https://nemweb.com.au (tables DISPATCHREGIONSUM, TRADINGPRICE, PREDISPATCHREGIONSUM and PREDISPATCHPRICE, November 2024 to October 2026, accessed 28 December 2026).
