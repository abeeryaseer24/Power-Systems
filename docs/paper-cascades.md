# Predicting Cascading Failures on Grids Never Seen in Training: What Transfers and What Does Not

**Talha Yaseer Abeer**

Department of Electrical and Electronic Engineering (EEE), Islamic University of Technology (IUT)

talha.iut.eee@gmail.com

*Working draft, not yet submitted. Every number is produced by the scripts in Section VIII.*

---

## Abstract

Graph neural networks (GNNs) are proposed as fast substitutes for cascading-failure simulation, but are usually tested on the grids they were trained on. We simulate cascades on 17 transmission grids built from open map data and withhold whole grids from training. A control run without any contingency showed that 1,460 of 9,929 samples came from grids that were dark or failing anyway; they were removed. On grids seen in training, a GNN predicts the share of load lost with a mean error of 8.1 %, against 12.0 % for boosted trees. On unseen grids the errors rise to 22.0 % and 23.6 %. Counted per grid, the GNN's lead of 2.3 points is not statistically established (95 % CI −0.1 to 4.9). The trees are better at finding which buses lose supply (AUC 0.90 against 0.84). On a modified IEEE 118-bus case, the GNN has an error of 20.0 %, against 24.9 % for the trees and 10.1 % for a GNN trained on 320 samples of that case. The contamination check changed the main conclusion of an earlier version, which had reported a clear advantage for the GNN. All labels come from one simulator; no recorded cascades were available.

**Index terms:** cascading failures, graph neural networks, generalisation, power system security, benchmark data.

---

## I. Introduction

A cascade starts with one or a few outages and ends, sometimes, with a blackout. Simulating it takes seconds to minutes per case, too slow for screening thousands of cases. Graph neural networks (GNNs) are a natural candidate for a fast substitute, because the grid is a graph and one network can in principle be applied to any grid.

Most studies train and test on the same grid, or on two or three benchmark systems. That does not show whether a model can be used on a grid it was not trained on, which is the main promise of a graph model. We ask:

1. How much accuracy is lost when whole grids are withheld from training?
2. Does a GNN still beat simple baselines there, for the grid as a whole and for each bus?
3. Which design choices help transfer?
4. Does a model trained on map-derived grids work on a standard test case?

## II. Related work

GNNs have predicted cascade outcomes on benchmark systems [1], and predicted and mitigated nonlocal cascades [2]. Dynamic edge weights have been used to predict cascade size [3]. The closest work is an inductive graph attention model evaluated on grids outside its training set [4]. Compared with that literature we use more networks (17), hold each out in turn, report variation between training seeds, and compare with a tree model that has the same information per bus.

## III. Data

### A. Grids

Seventeen transmission networks were built from OpenStreetMap, with 33 to 476 buses, on five continents. Impedances and ratings are typical values per voltage class, and demand is spread from population. **They have not been validated against utility data.** The IEEE 118-bus case is used only for testing. It keeps the published topology, impedances and active loads, but has assumed line ratings and nominal transformer taps. It also lacks the 35 generators with zero active output, which support voltage in the original.

### B. Simulator

Each electrical island has its own frequency, governor response and automatic generation control. AC power flow is solved every 0.25 s. Overloaded lines trip by a thermal model. Distance, out-of-step and generator voltage protection act, and under-frequency and under-voltage relays shed load. Operators take no action.

### C. Samples

Each sample draws a system load of 75 to 120 % of the base case, the share of under-frequency relays that work (30 to 100 %), and the share of plant that provides governor response (10 to 45 %). It then trips one to four lines, chosen with a bias towards the most loaded. In 35 % of samples it also trips a large plant, and in 12 % the external tie. After 90 s the simulator records the share of load lost, overall and at every bus. A loss above 10 % is called a **major event**.

### D. Samples that had to be removed

We re-ran the simulator on the same grids **with no contingency**. Some grids collapsed anyway, and some samples had started from a grid that was already dark. In 72 % of the Istanbul samples and 12 % of the São Paulo samples the grid had blacked out before the fault was applied. A model can score well on those by noticing that the grid is dead.

We removed every sample that was dark before the contingency or whose operating point fails without one: 1,460 of 9,929 (Istanbul 978, Karachi 291, New York 96, São Paulo 56, Dhaka 39). The remaining 8,469 samples contain 36 % major events. An earlier version of this study, still based on all samples, reported a clear advantage for the GNN. Section V shows what is left of it.

**We recommend this control for any simulated cascade data set:** run every case once without the contingency. For the IEEE case it was built into the generation: a sample was kept only if its twin without a contingency stayed up. That rejected 1,373 of 1,773 draws. The IEEE 300-bus case never held steady in our simulator and is not used.

## IV. Methods

**Inputs.** Each bus has its voltage class, load, generation, spare capacity, voltage and angle. Each line has its reactance, rating and loading. The contingency is marked on the tripped lines and buses. Each bus also has the value 1/(1 + hops to the nearest fault).

| Model | Grid-level output (share of load lost) | Bus-level output (loses supply?) |
|---|---|---|
| Training average | yes | |
| Distance to the fault | | yes |
| **Boosted trees** (LightGBM [5]) | 15 screening features: loading of the tripped lines, lost generation, spare capacity, highest loading, size | Bus state, distance, and the same 15 features |
| **GNN** [6]: 6 message-passing layers, width 96 | The same 15 features plus a pooled graph summary | Bus state after message passing, plus the summary |
| Average of trees and GNN | | yes |

The GNN was trained for 15 epochs. That number was chosen in the first round of this study, on one of the held-out folds, so its unseen-grid scores may be slightly optimistic.

**Tests.**

- **Same grids:** 20 % of samples chosen at random.
- **Unseen grids:** the 17 grids form six groups, and each group is withheld in turn. The Bangladesh grid and its Dhaka sub-network share a group.
- **IEEE 118-bus:** training on all 17 grids, testing on 400 cases.

The GNN is trained three times with different seeds, and we report the mean score. Samples from one grid resemble each other, so confidence intervals for unseen grids resample **grids**, not samples.

## V. Results

### A. Same grids

| Model | Load-loss error | Major event, AUC | Ranking, Spearman | Which buses, AUC |
|---|---|---|---|---|
| Training average | 30.2 % |  |  |  |
| Distance to the fault |  |  |  | 0.70 |
| Boosted trees | 12.0 % | 0.94 | 0.80 | 0.97 |
| **GNN** | 8.1 ± 0.2 % | 0.96 | 0.89 | 0.98 |
| Average of trees and GNN |  |  |  | 0.98 |

On grids it was trained on, the GNN is the best model on every measure. Its error is a third lower than that of the trees. Averaging it with the trees does not help.

### B. Unseen grids

| Model | Load-loss error | Major event, AUC | Ranking, Spearman | Which buses, AUC |
|---|---|---|---|---|
| Training average | 31.1 % |  |  |  |
| Distance to the fault |  |  |  | 0.71 |
| Boosted trees | 23.6 % | 0.83 | 0.58 | 0.90 |
| **GNN** | 22.0 ± 0.8 % | 0.80 | 0.58 | 0.84 |
| Average of trees and GNN |  |  |  | 0.90 |

**Every model loses accuracy.** The GNN's error rises from 8.1 % to 22.0 %, and that of the trees from 12.0 % to 23.6 %.

**The GNN's lead is no longer established.** Counting each grid once, its error is 2.3 points lower than that of the trees (95 % CI from 4.9 lower to 0.1 higher), and it is better on 10 of 17 grids. It is still clearly better than the training average, by 8.7 points (CI 5.4 to 11.8).

**The trees are better at the other tasks.** They separate major events slightly better (AUC 0.83 against 0.80) and find the affected buses better (0.90 against 0.84). Averaging both models gives 0.90, so the GNN adds nothing there.

**The spread between grids is larger than the difference between models.** The GNN's error ranges from 4 % (Moscow) to 50 % (Hokkaido). On Sri Lanka and the Dhaka metropolitan grid it is worse than the training average.

![**Fig. 1.** Error on each grid when it is withheld from training.](figures/d_fig1_grids.svg)

### C. Which design choices matter

| GNN variant, unseen grids | Load-loss error | Major event, AUC | Which buses, AUC | Better than the base on |
|---|---|---|---|---|
| Base | 22.0 ± 0.8 % | 0.799 | 0.842 | |
| Without distance to the fault | 23.5 ± 0.6 % | 0.781 | 0.829 | 1 of 6 groups |
| Without the pooled summary at bus level | 22.4 ± 1.4 % | 0.800 | 0.705 | 2 of 6 groups |
| 3 layers instead of 6 | 22.3 ± 0.2 % | 0.781 | 0.827 | 3 of 6 groups |
| Inputs relative to the grid average | 23.9 ± 0.7 % | 0.771 | 0.805 | 1 of 6 groups |

**No variant improves on the base model.** All differences in load-loss error are 2 points or less, against a standard deviation between seeds of up to 1.4 points.

- **The pooled summary matters for finding buses.** Without it, the bus-level AUC falls from 0.84 to 0.71. Whether a bus loses supply often depends on whether the whole grid collapses, which a bus cannot see from its neighbourhood.
- **Distance to the fault helps a little,** on five of the six groups.
- **Depth hardly matters.** Three layers give nearly the same load-loss error as six.
- **Relative inputs do not help transfer.** Scaling each input by its grid average should make grids look alike, but it made the result worse on four of the six groups and unchanged on one.

An ablation on one group would have been misleading. On the London, Delhi and São Paulo group, removing the pooled summary looks like an improvement on both measures; over all six groups it is clearly harmful for the bus-level task.

### D. IEEE 118-bus case

| Model | Load-loss error | Major event, AUC | Ranking, Spearman | Which buses, AUC |
|---|---|---|---|---|
| Training average | 29.5 % |  |  |  |
| Distance to the fault |  |  |  | 0.56 |
| Boosted trees | 24.9 % | 0.64 | 0.37 | 0.73 |
| **GNN** | 20.0 ± 0.5 % | 0.74 | 0.50 | 0.68 |
| GNN trained on this case (5-fold) | 10.1 ± 0.3 % | 0.88 | 0.75 | 0.96 |

The GNN trained on the map-derived grids has a lower load-loss error than the trees here and separates major events better, but finds the affected buses less well. It has two thirds of the training average's error. A GNN trained on only 320 samples of this case has half its error. **Local samples are worth more than 17 other grids.**

## VI. Discussion

**Testing on the training grids is misleading.** The random split would have led us to recommend the GNN for every task. Held-out grids show that its advantage is mostly knowledge of particular grids.

**Simple bus-level features travel well.** The trees see only the state of one bus, its distance to the fault and a few system totals. Those have the same meaning on any grid. What the GNN learns from message passing appears to depend more on the grid it was trained on.

**Data checks matter as much as models.** Removing the samples that failed without a contingency changed the main conclusion. The error of the trees on unseen grids fell from 31.7 % in the earlier version to 23.6 %, while that of the GNN fell from 23.7 % to 22.0 %.

**Practical advice.** If a new grid can be simulated, start with a few hundred of its own cases; in the one case tested here they halved the error. If not, use the simple trees to find vulnerable buses, and treat any estimate of cascade size as rough.

## VII. Limitations

- **The labels come from one simulator.** A good score means the model learned that simulator. No recorded cascade was available to test against.
- **The grids are approximate** and unvalidated, and protection settings are generic.
- **Operators do nothing** for 90 s.
- **The trees and the GNN were not tuned equally.** The number of training epochs of the GNN was chosen with one test fold in view.
- **Seventeen grids are few** when the grid is the unit of evidence. Confidence intervals are wide.
- **The IEEE case is modified** and heavily filtered (Section III).

## VIII. Reproducibility

Code: https://github.com/abeeryaseer24/Power-Systems

| Step | Script |
|---|---|
| Grids from OpenStreetMap; IEEE case | `scripts/osm/build.mjs`, `ml/matpower.py` |
| Cascade samples | `src/ai/cascade-data.test.ts` |
| Runs without a contingency | `src/ai/cascade-control.test.ts` |
| Models and filter | `ml/gnn.py` |
| Study, ablations, IEEE test | `ml/gnn_review.py`, written to `docs/results/cascade_review.json` |
| Figure | `ml/figures_papers.py` |

## IX. Conclusion

On grids present in training, a GNN predicts the size and location of simulated cascades better than boosted trees. On grids withheld from training, its lead in cascade size is no longer statistically established, and the trees locate the affected buses better. On the IEEE 118-bus case a few hundred local samples halve the GNN's error. Studies of learned cascade models should withhold whole grids, compare with simple baselines, and check that every case survives without its contingency.

---

## References

[1] S. Chadaga, X. Wu and E. Modiano, "Power failure cascade prediction using graph neural networks," in *Proc. IEEE SmartGridComm*, Glasgow, 2023; arXiv:2404.16134.

[2] B. Jhun, H. Choi, Y. Lee, J. Lee, C. H. Kim and B. Kahng, "Prediction and mitigation of nonlocal cascading failures using graph neural networks," *Chaos*, vol. 33, art. 013115, 2023, doi: 10.1063/5.0107420.

[3] T. Chen, Z. Guo, P. Wang, K. Sun, J. Dong and B. Liu, "Prediction of cascading failure size using a graph neural network with dynamic weights," *IEEE PES General Meeting*, 2026.

[4] T. Zhou, X. Li and H. Lu, "Inductive power grid cascading failure analysis with GRU-gated graph attention," arXiv:2605.07010, 2026.

[5] G. Ke et al., "LightGBM: A highly efficient gradient boosting decision tree," in *Advances in Neural Information Processing Systems 30*, 2017.

[6] J. Gilmer, S. S. Schoenholz, P. F. Riley, O. Vinyals and G. E. Dahl, "Neural message passing for quantum chemistry," in *Proc. ICML*, 2017.
