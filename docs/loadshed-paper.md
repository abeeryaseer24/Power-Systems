# Will There Be Load Shedding Tonight? What a Learned Forecast Adds to Persistence and to the Operator's Plan in Bangladesh

**Talha Yaseer Abeer**

Department of Electrical and Electronic Engineering (EEE), Islamic University of Technology (IUT)

talha.iut.eee@gmail.com

*Working draft, not yet submitted. Every number is produced by the scripts in Section IX.*

---

## Abstract

In a supply-constrained power system the useful question each morning is whether load will be shed tonight, and how much. We forecast evening-peak load shedding in Bangladesh for the same day and the next, using only what is known at 11:00. An 11.5-year daily series (April 2015 to November 2026, 3,607 labelled days) is built from the grid operator's hourly record and daily reports. Model settings are chosen on 2018–2022 and scored on 2023–2026. The best simple baseline is hard to beat: that tonight will be like last night. Averaging gradient-boosted trees with it lowers the mean absolute error from 167 to 154 MW for tonight (−13 MW, 95 % CI −20 to −7) and from 210 to 192 MW for tomorrow (−18 MW, CI −27 to −10), about 8 % in both cases. Three limits matter as much as that gain. First, on the 494 days with a published operator plan, the learned forecast does not beat the plain average of the plan and last night's value (228 against 224 MW, not significant). Second, the gain comes from evenings with up to 1,000 MW of shedding; above that the forecast is worse than persistence, and it called only 1 of 38 severe evenings that followed a non-severe one. Third, 80 % prediction intervals cover 77 % of all evenings but 46 % of severe ones. We also measure a common flaw in such backtests, the use of observed instead of forecast weather: here it flattered the score by about 1 MW.

**Index terms:** load shedding, supply shortfall, short-term forecasting, persistence, conformal prediction, Bangladesh.

---

## I. Introduction

Load shedding, the deliberate disconnection of consumers when supply cannot meet demand, is a daily operating tool in many power systems. In Bangladesh it returned at scale with the 2022 fuel crisis and again in 2026. Households, hospitals and factories need to know whether it will happen tonight, and how much.

The operator already gives an answer. Every morning the National Load Dispatch Centre (NLDC) of Power Grid Bangladesh PLC (PGCB) publishes a report on the previous day and a plan for the current one, including planned load shedding by zone. Machine-learning studies of load shedding rarely compare against this plan, and rarely restrict themselves to what the operator knew when making it.

This paper does both. It contributes:

1. **A daily series** of evening-peak load shedding for Bangladesh covering 11.5 years and several shortage regimes.
2. **A test matched to the operator's information:** forecasts issued at about 11:00, monthly retraining on earlier days only, and model choices made on years that are not scored.
3. **Strong baselines:** persistence, exponential smoothing, a regularised linear model with the same inputs, and the operator's own plan.
4. **A plain account of where learning helps and where it does not,** including severe evenings, prediction intervals, zones, and the effect of using observed weather in a backtest.

## II. Related work

**Bangladesh.** Public datasets cover daily demand, generation and load shedding from the power board's reports for 2019–2024 [1], and about 92,000 hourly records from PGCB's portal for 2015–2026 [2]; we use the latter. GridUQ-Net forecasts load shedding one hour ahead with a multi-task BiLSTM and conformal intervals; for load shedding, persistence was the best point forecaster [3]. A conference paper classifies whether shedding will occur with random forests and XGBoost [4].

**Elsewhere.** In South Africa, work has targeted the driver of load shedding: Eskom's unplanned capability loss factor [5] and short-term unplanned outages [6]. Load forecasting is mature and well benchmarked [7], [8], but it assumes that demand is served. In a supply-constrained system the quantity of interest is the demand that is not.

**Gap.** Among the studies we could read in full, none scores a load-shedding forecast against the operator's published plan with the operator's information, over years that contain more than one shortage regime.

## III. Data

### A. Sources

| Period | Source | Content |
|---|---|---|
| 17 Apr 2015 – 30 Dec 2024 | PGCB hourly record [2] | Generation, demand and load shedding each hour; fuel mix; imports; PGCB's own marks for the evening and day peaks |
| 31 Dec 2024 – 20 Nov 2026 | NLDC daily reports [9] | Peaks, energy served and not served, fuel mix, gas supplied; evening-peak demand and shedding in nine zones; the plan for the next day, with capacity unavailable by plant and reason |
| whole period | ERA5 reanalysis [10] | Daily maximum temperature and humidity, mean of Dhaka, Chattogram, Khulna and Rajshahi |
| 21 Jan 2024 onward | Archived weather forecasts (Open-Meteo) | The same two quantities as forecast one and two days ahead |

### B. Target, splicing and cleaning

The target is load shedding at the evening-peak hour, in MW at the substation end. On the 432 days covered by both the hourly record and the reports, the two agree (mean absolute difference 0.1 MW). We use the hourly record up to 30 December 2024 and the reports afterwards.

The hourly record contains entry errors, such as 65,359 MW of shedding. We remove shedding above 40 % of demand, and demand or generation above 1.6 times its 15-day running median. Days without an evening-peak row stay unlabelled. Reports up to 22 January 2025 state energy in MWh instead of GWh and are rescaled.

### C. The series

Shedding occurred on 970 of the 3,607 labelled evenings, exceeded 1,000 MW on 137, and reached 4,395 MW in 2022. Fig. 1 shows distinct regimes: almost none from 2015 to 2021 (9 evenings in all), the crisis years 2022–2024, a quieter 2025, and a surge from April 2026 that averaged 1,704 MW in August.

![**Fig. 1.** Monthly mean evening-peak load shedding in Bangladesh, April 2015 to November 2026.](figures/ls_fig1_series.svg)

## IV. Forecasting problem

**Information.** The report for a day is issued at about 11:00 on the next day, together with the plan for that next day. A forecast issued on the morning of day D therefore knows actual values up to D−1, NLDC's plan for D, and the calendar.

**Horizons.** *Tonight* is the evening peak of day D. *Tomorrow* is the evening peak of D+1, for which no plan exists yet.

**Outputs.** Expected shedding in MW with an 80 % interval, the probability of any shedding, and an alarm for more than 1,000 MW ("severe").

**Protocol.** At the start of each month every model is retrained on all earlier labelled days and tested on that month.

- *Selection period,* 2018–2022: 1,274 evenings, 101 with shedding. All choices below are made here.
- *Test period,* 1 January 2023 to 20 November 2026: 1,368 evenings for tonight (843 with shedding, 105 severe) and 1,369 for tomorrow.

An earlier version of this study had already been run over the test years, so the test is out of sample for the models but not blind for the author. A true test needs the months after November 2026.

## V. Methods

**Baselines.**
- *Persistence:* the last known evening.
- *7-day mean,* and *exponential smoothing* with weights 0.3, 0.5, 0.7 and 0.9.
- *ARX:* ridge regression on the same inputs as the trees, predicting the change from persistence. It includes seven daily lags. A seasonal ARIMA model was not run.
- *NLDC's plan,* and the *average of the plan and persistence,* on days with a plan.

**Inputs.** The last seven evenings' shedding with 7- and 30-day summaries; the latest day's daytime shedding, energy not served, demand, generation and fuel mix; season, day of week, Ramadan and the Eid holidays. The main models receive **no weather for the target day**. Models with the plan also see NLDC's planned shedding, its forecast margin and the capacity it expects to be out, by reason.

**Trees.** LightGBM [11] in two forms: a Tweedie loss on the megawatts, and a Huber loss on the change from persistence. The Huber form can in principle follow shedding deeper than any in its training data; a tree model of the level cannot. Nine settings were compared on 2022. They differed by at most 6 MW, and both forms chose 15 leaves, a learning rate of 0.015 and 400 rounds.

**Averaging with persistence.** Every regression was also scored after a 50/50 average with persistence. On the selection period the Tweedie average was best among the learned forms for tonight, and the average of Tweedie, Huber and persistence for tomorrow. These are the forecasts reported below. We also tested weights re-estimated each month from past errors, overall and separately for calm and shedding regimes.

**Intervals.** Split conformal prediction [12] on the previous 365 days of forecast errors, scaled by the forecast's mean error over the last 30 known days so that intervals widen when the system becomes erratic.

**Severe alarms.** An alarm is raised when a score passes a threshold. We report the plain threshold (1,000 MW, or probability 0.5) and one set on earlier data to give about 3 % false alarms.

**Significance.** Moving-block bootstrap of paired daily absolute-error differences (7-day blocks, 2,000 resamples), repeated with 30-day blocks for the main comparison, and the Diebold–Mariano test [13].

## VI. Results

### A. How much is shed: 2023–2026

| Forecast | Tonight: MAE | RMSE | Tomorrow: MAE | RMSE |
|---|---|---|---|---|
| Persistence | 167.4 MW | 364.8 MW | 209.8 MW | 435.3 MW |
| 7-day mean | 207.2 | 387.7 | 228.5 | 416.6 |
| Exponential smoothing, weight 0.7 | 166.0 | 345.2 | 207.2 | 412.9 |
| ARX | 176.8 | 333.8 | 210.6 | 378.3 |
| ARX + persistence | 165.0 | 338.2 | 201.9 | 392.1 |
| Tweedie trees | 161.6 | 344.3 | 193.1 | 395.8 |
| Huber trees | 165.5 | 335.3 | 203.9 | 394.8 |
| Huber trees + persistence | 163.0 | 343.9 | 201.3 | 406.8 |
| Tweedie trees + persistence | **154.4** (chosen) | **323.5** | **188.8** | 376.6 |
| Tweedie + Huber + persistence | 156.7 | 325.4 | 192.0 (chosen) | 379.9 |

- **Tonight,** the chosen forecast beats persistence by 13.0 MW (95 % CI 6.6 to 20.0; Diebold–Mariano p = 0.002; 30-day blocks 4.4 to 23.5), ARX + persistence by 10.6 MW (6.0 to 14.9), and exponential smoothing by 11.6 MW (5.8 to 17.6).
- **Tomorrow,** it beats persistence by 17.8 MW (9.5 to 27.0) and ARX + persistence by 9.9 MW (4.9 to 14.9). The choice made on 2018–2022 was not the best one: Tweedie + persistence would have been 3.2 MW better.
- **Averaging is worth little on its own evidence.** Tweedie trees alone are only 7.2 MW worse for tonight (CI −0.3 to 15.1) and 1.1 MW for tomorrow; neither difference is significant.
- **A fixed 50/50 weight is enough.** Weights learned from past errors gave 155.3 MW for tonight and ended at 0.55 on persistence; separate weights by regime gave 155.6 MW.
- **Huber was the weaker form.** It avoids the ceiling of a level model, but it over-forecasts quiet and mild evenings, which are most of the sample.
- **On the calm selection years, no learned form won.** Exponential smoothing with weight 0.5 had the lowest error there (33.5 against 34.7 MW). Learning appears to pay only once shedding is frequent.

The forecast is better than persistence in each test year and at both horizons (Fig. 2).

![**Fig. 2.** Mean absolute error by test year, persistence against the chosen forecast.](figures/ls_fig2_years.svg)

### B. Where the gain comes from

Fig. 3 splits the test evenings by what actually happened. The forecast is better on evenings with 1–250 MW (90 against 106 MW) and 250–1,000 MW (276 against 338 MW). It is slightly worse on evenings without shedding and clearly worse above 1,000 MW (758 against 719 MW), where it under-forecasts by 654 MW on average.

The reason is structural. Trees average over past evenings that resemble the present one, and severe evenings are rare among them, so the forecast is pulled towards moderate values. Persistence simply repeats a severe value once it has occurred. **The forecast is therefore a tool for mild and moderate shedding.**

![**Fig. 3.** Mean absolute error by the depth of shedding that actually occurred.](figures/ls_fig3_depth.svg)

### C. Will there be any shedding?

| Tonight | AUC | Called | False alarms | Brier score |
|---|---|---|---|---|
| Persistence | 0.855 | 85 % | 24 % | 0.172 |
| Classifier, trees | 0.860 | 85 % | 29 % | 0.149 |
| Classifier, logistic regression | 0.864 | 87 % | 34 % | 0.148 |

The three rank evenings almost equally well, and a linear classifier does as well as trees. What the classifiers add is a usable probability. It is not fully calibrated: when the trees gave about 15 %, shedding occurred on 32 % of evenings. For tomorrow the AUC values are 0.80, 0.81 and 0.83. An earlier version reported a clear advantage (0.95 against 0.91); that figure included the calm years 2018–2021, in which almost every evening is easy.

### D. Severe evenings

| Tonight, 105 severe evenings | Called | False alarms |
|---|---|---|
| Persistence above 1,000 MW | 64 % | 3.1 % |
| Forecast above 1,000 MW | 55 % | 2.1 % |
| Severe classifier at probability 0.5 | 27 % | 1.1 % |
| Persistence, threshold set on earlier data | 74 % | 6.0 % |
| Forecast, threshold set on earlier data | 85 % | 7.6 % |

The poor recall of the classifier is mostly a matter of threshold: its ranking is close to that of persistence (AUC 0.940 against 0.942). With a threshold learned from earlier data the forecast calls 85 % of severe evenings, but about half its alarms are false.

These figures hide the real weakness. Of the 105 severe evenings, 38 followed a non-severe one. At the plain threshold the forecast called **one** of them; for tomorrow it called none of 51. No method here sees the onset of deep shedding.

### E. Prediction intervals

| Tonight, 80 % intervals | Coverage | Mean width |
|---|---|---|
| All test evenings | 77.2 % | 390 MW |
| 2023 / 2024 / 2025 / 2026 | 76 / 76 / 83 / 72 % | 317 / 278 / 145 / 858 MW |
| Evenings with shedding | 69.0 % | 522 MW |
| Severe evenings | 45.7 % | 1,177 MW |
| All, without scaling by recent error | 76.0 % (55 % in 2026) | 325 MW |

Scaling by recent error is what keeps coverage usable during the 2026 surge (Fig. 4). Coverage is still below target, because a change of regime breaks the assumption that past errors resemble future ones. The same recipe around persistence gives 78.7 % coverage at 382 MW, so **the learned forecast does not yield sharper intervals than persistence.** For tomorrow, coverage is 77.6 % at a mean width of 500 MW.

![**Fig. 4.** Tonight's forecast with its 80 % interval, March to November 2026.](figures/ls_fig4_interval.svg)

### F. Against the operator's plan

NLDC's plan is available from July 2025 onward within the test period, on 494 of 508 days (326 with shedding, 71 severe). The 14 days without a plan are left out; an earlier version counted them as plans of zero, which made the operator look 11 MW worse than it was.

| Forecast for tonight | MAE | Against the plan [95 % CI] |
|---|---|---|
| Persistence | 252.4 MW | |
| NLDC's plan | 245.6 | — |
| Trees + persistence, no plan | 228.2 | −17.4 [−45.2, +12.9] |
| Trees with the plan + persistence | 226.2 | −19.3 [−46.2, +9.8] |
| **Plan + persistence, no learning** | **224.5** | **−21.1 [−37.5, −4.5]** |
| Trees, plan and persistence | 218.8 | |

- **The simple average of the plan and last night is as good as anything learned.** The difference from the learned forecast is 3.7 MW in favour of the simple average (CI −13.0 to +23.6).
- Adding the trees to that average gains 5.7 MW, which is not significant (CI −1.0 to +12.2).
- The learned forecast beats persistence in this window (−24.1 MW, CI −41.8 to −8.0), but its advantage over the plan is not significant.
- **The plan is a schedule more than a forecast.** It names only 38 % of the evenings that had shedding, with 2 % false alarms. It is the best single guide to severe evenings: 73 % called at 4.5 % false alarms.

![**Fig. 5.** Error of tonight's forecasts on days with a published plan.](figures/ls_fig5_plan.svg)

### G. How much observed weather flatters a backtest

Reanalysis weather for the target day is not available at 11:00, but it is convenient and often used. We trained the same models with it and tested them twice: with ERA5, and with the forecasts archived at the time (999 days from January 2024).

| Weather for the target day | Tonight | Tomorrow |
|---|---|---|
| None (the models reported above) | 167.7 MW | 207.1 MW |
| ERA5, observed | 162.6 | 195.1 |
| Archived forecast | 164.0 | 195.7 |

Over the full test period, observed weather lowers the error by 4.5 MW for tonight and 9.7 MW for tomorrow. Most of that is real: with archived forecasts the gain over no weather is 3.8 MW (CI 1.1 to 6.2) and 11.4 MW (7.1 to 15.6). The leak itself is small, 1.3 MW and 0.6 MW, and neither is significant. The temperature forecasts were good, with a mean error of 0.7 °C one day ahead.

### H. Zones

Forecasts for the nine zones were scored on the 498 days with a plan. Mean shedding per zone was 45.5 MW.

| Zone forecast | MAE | Against zone persistence [95 % CI] |
|---|---|---|
| Zone persistence | 33.2 MW | — |
| NLDC's zone plan | 32.8 | −0.4 [−3.2, +2.6] |
| National forecast split by last week's shares | 31.9 | −1.3 [−2.8, +0.1] |
| Zone model + zone persistence | **30.6** | **−2.7 [−4.3, −1.1]** |

Splitting the national figure by recent shares, as our web page does, is not significantly better than repeating last night's zone value. A single model trained on all nine zones and averaged with persistence is significantly better, by 8 %.

### I. Sensitivity

Changing the cleaning thresholds (shedding above 30, 40 or 50 % of demand; 1.4, 1.6 or 2.0 times the running median) moves the gain over persistence between 12.6 and 13.0 MW. The result does not depend on them.

## VII. Deployment

A public page, https://power-systems-dusky.vercel.app/load-shedding, shows a forecast for the two evenings after the newest report. A scheduled cloud job is meant to collect each report, fetch the weather forecast and update the page. At the time of writing (28 December 2026) that job had retrieved no report since the one for 21 November, although later reports could be reached from another network. The page states the date of its newest report.

The deployed models are a first-round variant of those above: they are trained with ERA5 weather, run on forecast weather, and see the plan when there is one. The variant closest to it here is the "archived forecast" row of Section VI-G. The page still uses the zone split by shares.

## VIII. Discussion and limitations

**Why persistence is strong.** Shedding in Bangladesh comes in regimes. While fuel or capacity is short it continues for weeks, and last night is an excellent guide. What ends or starts a regime, such as a fuel delivery, a plant trip or a change in imports, is not in the previous day's report.

**What a user should take from this.** With the operator's plan in hand, averaging it with last night's value is enough. The learned forecast is useful where there is no plan, which includes tomorrow evening and every day before the plan is out.

**Limitations.**
- Two seasons, 2022 and 2026, hold most of the deep shedding, so results for severe evenings rest on few independent events.
- The plan comparison covers 17 months and one surge.
- Reported shedding is measured at the substation end and may understate what consumers experience.
- The hourly record has gaps, with 198–277 labelled days a year in 2015–2017.
- NLDC's planned figure may not be meant as a best estimate.
- No fuel-delivery or outage-notice data were available. These are the most likely route to forecasting onsets.

## IX. Reproducibility

Code: https://github.com/abeeryaseer24/Power-Systems

| Step | Script |
|---|---|
| Download and parse daily reports | `ml/fetch_pgcb.py`, `ml/parse_pgcb.py` |
| Build the 11.5-year series | `ml/loadshed_long.py` |
| Archived weather forecasts | `ml/fetch_weather_bd.py` |
| Selection, backtest, zones, sensitivity | `ml/loadshed_review.py` |
| Scores in this paper | `ml/loadshed_review_score.py`, written to `docs/results/loadshed_review.json` |
| Figures | `ml/figures_loadshed.py` |
| Deployed models and daily update | `ml/loadshed_final.py`, `ml/loadshed_live.py`, `.github/workflows/loadshed.yml` |

## X. Conclusion

Averaged with persistence, gradient-boosted trees forecast evening-peak load shedding in Bangladesh about 8 % more accurately than persistence alone, consistently across four test years. That gain is confined to mild and moderate evenings. It disappears against a two-line average of the operator's plan and last night's value, and no method tested sees the start of deep shedding. A load-shedding forecaster should be scored against persistence and the operator's plan, on years with more than one regime, and separately on onsets. Judged on overall accuracy alone, it can look more useful than it is.

---

## References

[1] M. I. Hossain, T. Nafs, S. Yeaser and A. Newaz, "Multi-year dataset on daily electricity demand, generation, load shedding, and external conditions in Bangladesh," *Data in Brief*, 2025, doi: 10.1016/j.dib.2025.112014.

[2] R. H. Rafi and M. I. Shekh, "Hourly electricity generation, demand, load shedding, and fuel mix dataset for Bangladesh (2015–2026)," Mendeley Data, v1, 2026, doi: 10.17632/vpk8spw2mm.1.

[3] R. Rahman, M. F. Toushif, S. H. Simu, H. Akter, A. Ruslan and H. O. R. Howlader, "GridUQ-Net: A conformalized multi-task learning pipeline for uncertainty-aware and explainable power-system forecasting in supply-constrained grids of Bangladesh," *Energies*, vol. 19, no. 23, art. 5644, 2026, doi: 10.3390/en19235644.

[4] M. Arifuzzaman, "An intelligent machine learning based load shedding prediction and smart energy management framework for power grid optimization in Bangladesh," in *Proc. IEEE Int. Conf. Signal Processing, Information, Communication and Systems (SPICSCON)*, 2026.

[5] S. Motepe, A. N. Hasan and T. Shongwe, "Forecasting the total South African unplanned capability loss factor using an ensemble of deep learning techniques," *Energies*, vol. 15, no. 7, art. 2546, 2022, doi: 10.3390/en15072546.

[6] K. S. Sivhugwana and E. Ranganai, "Short-term forecasting of unplanned power outages using machine learning algorithms: A robust feature engineering strategy against multicollinearity and nonlinearity," *Energies*, vol. 18, no. 18, art. 4994, 2025, doi: 10.3390/en18184994.

[7] T. Hong and S. Fan, "Probabilistic electric load forecasting: A tutorial review," *International Journal of Forecasting*, vol. 32, no. 3, pp. 914–938, 2016.

[8] T. Hong, P. Pinson, S. Fan, H. Zareipour, A. Troccoli and R. J. Hyndman, "Probabilistic energy forecasting: Global Energy Forecasting Competition 2014 and beyond," *International Journal of Forecasting*, vol. 32, no. 3, pp. 896–913, 2016.

[9] Power Grid Bangladesh PLC, National Load Dispatch Centre, "Daily operation report," https://erp.powergrid.gov.bd (reports for 31 December 2024 to 20 November 2026, accessed 22 November 2026).

[10] H. Hersbach et al., "The ERA5 global reanalysis," *Quarterly Journal of the Royal Meteorological Society*, vol. 146, pp. 1999–2049, 2020.

[11] G. Ke et al., "LightGBM: A highly efficient gradient boosting decision tree," in *Advances in Neural Information Processing Systems 30*, 2017.

[12] V. Vovk, A. Gammerman and G. Shafer, *Algorithmic Learning in a Random World*. Springer, 2005.

[13] F. X. Diebold and R. S. Mariano, "Comparing predictive accuracy," *Journal of Business & Economic Statistics*, vol. 13, no. 3, pp. 253–263, 1995.
