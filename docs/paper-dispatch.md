# Imitated Dispatch, Learned Storage Values and Rolling Optimisation Under Forecast Error

**Talha Yaseer Abeer**

Department of Electrical and Electronic Engineering (EEE), Islamic University of Technology (IUT)

*Working draft, not yet submitted. Every number is produced by the scripts in Section VII.*

---

## Abstract

Rolling optimisation is the standard way to dispatch storage and flexible plant under forecast error, and reinforcement learning is often proposed as its replacement. We compare the two, and a combination of both, on a single-node half-hourly model with the approximate plant mix of South Australia: wind, solar, gas, a battery fleet and one interconnector. All results are on 300 synthetic days that no method was trained on. A policy that first imitates perfect-foresight decisions and is then refined by reinforcement learning costs the same as a 4-hour rolling linear programme (difference $1.5 k per day in favour of the optimiser, 95 % CI −2.2 to +5.0). Which is better depends on forecast quality. With errors halved, the optimiser is $40 k per day cheaper; with errors 50 % larger, the learned policy is $31 k per day cheaper. Replacing the optimiser's fixed end-of-window storage value with a learned one saves $3.5 k per day (CI 3.0 to 4.0) and keeps saving at every error level. The saving survives when the gas plant is split into four units with start-up costs and minimum up and down times ($2.8 k per day, CI 0.4 to 5.1). It is small: forecast error accounts for a gap of $122 k per day, about 35 times as much. The days are synthetic and calibrated only to published ranges, so the results rank methods in one controlled setting and are not estimates of savings in the real market.

**Index terms:** economic dispatch, energy storage, model predictive control, reinforcement learning, imitation learning, unit commitment.

---

## I. Introduction

A system with much wind and solar power and limited storage must decide every half hour how to use its battery and slow plant, before it knows what demand and renewables will be. Rolling optimisation, also called model predictive control (MPC), solves a short look-ahead problem on current forecasts, applies the first step and repeats. It has two known weaknesses: it treats the forecast as exact, and it needs a value for the energy left in storage when its window ends.

Reinforcement learning (RL) avoids both in principle, because it learns from outcomes. This paper asks three questions:

1. Can a learned policy match rolling optimisation, and does the answer depend on forecast quality?
2. Does a learned storage value improve the optimiser?
3. Does that improvement remain when plant must be started and stopped as whole units?

## II. Related work

Comparisons of RL and MPC for storage are mixed. They trade data efficiency, online computation and robustness [1]. RL has matched MPC in multi-energy systems when constraints were handled carefully and the agent was pre-trained [2]. Demonstrations from simple rules can improve RL battery dispatch [3]. We demonstrate from hindsight-optimal decisions instead, keep the optimiser and the perfect-foresight cost as references, and vary the forecast error.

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

### C. Days and forecast errors

Days are synthetic. Demand, rooftop solar, wind and the neighbour's price are drawn from simple stochastic models with ranges set from published South Australian figures. Forecast errors are Gaussian and grow with the square root of the lead time, from about 35 MW for demand and 90 MW for renewables half an hour ahead. They are drawn independently at each issue time. The neighbour's price is known exactly.

### D. Variant with unit commitment

In the variant, the combined-cycle block becomes four 325 MW units. Each has a 130 MW minimum load, an $18,000 start-up cost, a minimum up time of 4 hours and a minimum down time of 3 hours. The unit parameters are round assumed values, not those of particular plants. The dispatch problem becomes a mixed-integer programme.

## IV. Methods

- **Rule.** A hand-written heuristic: combined-cycle plant follows the forecast residual demand, and the battery charges when power is cheap or in surplus.
- **MPC.** A 4-hour linear programme solved with HiGHS [4] every half hour. Leftover battery energy has a fixed value of $120/MWh.
- **MPC with learned storage value.** A LightGBM model predicts the marginal value of stored energy at the end of the window. It is trained on the dual variables of 4,000 perfect-foresight solutions and uses only inputs available at decision time.
- **Learned policy.** A neural network trained to imitate perfect-foresight decisions, then refined with proximal policy optimisation (PPO) [5] for 1,400 rounds. The version used was chosen on 100 separate validation days. It was trained at the nominal error level only.
- **Perfect foresight.** One programme over the whole day with actual values. It is a lower bound on cost, not a usable method.

In the unit-commitment variant, MPC and perfect foresight become mixed-integer programmes, solved to gaps of 0.1 % and 0.2 %. The learned policy has no commitment decisions and was not adapted. The storage-value model was carried over **without retraining**.

**Test.** 300 days: 100 used in the first round of this study and 200 new ones. The variant is tested on 100 of the new days. Confidence intervals come from a paired bootstrap over days.

## V. Results

### A. Nominal forecast error

| Method | Cost per day | Above perfect foresight | Saving against MPC [95 % CI] | Days better than MPC |
|---|---|---|---|---|
| Rule | $1.517 M | +77.3 % | | 0 of 300 |
| Learned policy | $0.979 M | +14.5 % | −$1.5 k [−5.0, +2.2] | 135 |
| MPC | $0.978 M | +14.3 % | — | — |
| **MPC with learned storage value** | **$0.974 M** | **+13.9 %** | **+$3.5 k [3.0, 4.0]** | **246** |
| Perfect foresight | $0.856 M | — | +$122.2 k [118.1, 126.4] | 300 |

In the first round, PPO trained from scratch without imitation reached only 29.6 % above perfect foresight on 100 days. Imitation is what made the learned policy competitive. A further attempt, an RL agent that corrects the MPC decision, had not improved on MPC after 130 rounds.

### B. Forecast quality decides between optimiser and learned policy

![**Fig. 1.** Cost above perfect foresight as forecast errors are scaled. The learned policy was trained at 1.0 only.](figures/c_fig1_error.svg)

| Forecast error | MPC | MPC + storage value | Learned policy | Learned policy against MPC |
|---|---|---|---|---|
| Halved | +6.9 % | +6.5 % | +11.7 % | −$40.5 k [−43.3, −37.6] |
| Nominal | +14.3 % | +13.9 % | +14.5 % | −$1.5 k [−5.0, +2.2] |
| 50 % larger | +21.8 % | +21.5 % | +18.1 % | **+$31.3 k [26.4, 36.6]** |

The optimiser uses good forecasts fully and also trusts poor ones fully. Its cost rises by 15 percentage points between the smallest and the largest errors, against 6 for the learned policy. A tie at one error level, which is how such comparisons are often reported, hides this.

### C. The learned storage value

The learned value saves $4.1 k, $3.5 k and $3.0 k per day at the three error levels. All three confidence intervals exclude zero. The effect is consistent but small, about 0.4 % of cost and 3 % of the gap to perfect foresight.

### D. With unit commitment

| Method, 100 days | Cost per day | Above perfect foresight | Starts per day | Open-cycle gas | Solve time per decision (six running in parallel) |
|---|---|---|---|---|---|
| Rule | $1.581 M | +86.7 % | 4.4 | 816 MWh | 0.3 ms |
| MPC, mixed-integer | $0.980 M | +15.8 % | 1.9 | 678 MWh | 104 ms |
| **With learned storage value** | **$0.977 M** | **+15.4 %** | 1.9 | 684 MWh | 130 ms |
| Perfect foresight | $0.847 M | — | 1.4 | 7 MWh | |

The learned storage value still saves $2.8 k per day (CI 0.4 to 5.1) and is better on 66 of 100 days, although it was trained on the version without units. The interval nearly reaches zero, so this result is weaker than the one in Section V-A. No solve failed, and no energy went unserved.

### E. Where the money is

Perfect foresight needs 7 MWh of open-cycle gas a day; the forecast-driven optimisers need about 680. Halving the forecast error cuts MPC cost by $63 k per day. That is 18 times the saving from the learned storage value. In this system, better forecasts are worth far more than a better dispatcher.

## VI. Limitations

- **The days are synthetic.** Real prices are more volatile and are not known in advance, and real days are correlated with each other. A test on recorded South Australian demand, generation and prices is the most important missing step.
- **Forecast errors are independent between issue times.** Real errors persist for hours. Persistent errors may change the comparison in Section V-B, because a policy cannot average them away.
- **The error sweep uses one trained policy.** Its variation between training seeds was not measured.
- **The optimiser is deterministic.** Stochastic or robust MPC would address its weakness under large errors and is the natural next competitor for the learned policy.
- **One node.** There are no network limits, reserve requirements or intertemporal limits on open-cycle plant.
- **The learned policy was not tested with unit commitment.**

## VII. Reproducibility

Code: https://github.com/abeeryaseer24/Power-Systems

| Step | Script |
|---|---|
| Dispatch model, rule, MPC, PPO, perfect foresight | `ml/dispatch.py` |
| Imitation and refinement; storage-value model | `ml/dispatch_finetune.py`, `ml/dispatch_eval.py` |
| Error sweep and unit commitment | `ml/dispatch_review.py`, written to `docs/results/dispatch_review.json` |
| Figure | `ml/figures_papers.py` |

## VIII. Conclusion

In this model, a policy trained by imitating hindsight ties rolling optimisation at one level of forecast error, loses when forecasts are better and wins when they are worse. Learning is most dependable inside the optimiser, where a learned storage value gives a small saving at every error level and with unit commitment. Neither comes close to the value of better forecasts. Recorded market data and a stochastic optimiser are needed before any of this can be claimed for a real system.

---

## References

[1] M. F. El Hajj Chehade, Y.-h. Cho, S. Chinchali and H. Zhu, "Should we use model-free or model-based control? A case study of battery management systems," arXiv:2407.15313, 2024.

[2] G. Ceusters et al., "Model-predictive control and reinforcement learning in multi-energy system case studies," *Applied Energy*, vol. 303, art. 117634, 2021.

[3] M. Sage, M. Staniszewski and Y. F. Zhao, "Economic battery storage dispatch with deep reinforcement learning from rule-based demonstrations," in *Proc. IEEE ICCAD*, 2023, doi: 10.1109/ICCAD57653.2023.10152299.

[4] Q. Huangfu and J. A. J. Hall, "Parallelizing the dual revised simplex method," *Mathematical Programming Computation*, vol. 10, pp. 119–142, 2018.

[5] J. Schulman, F. Wolski, P. Dhariwal, A. Radford and O. Klimov, "Proximal policy optimization algorithms," arXiv:1707.06347, 2017.
