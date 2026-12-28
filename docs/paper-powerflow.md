# Learned AC Power Flow for Outages Not Seen in Training: Loadings Transfer, Solvability Needs Different Inputs

**Talha Yaseer Abeer**

Department of Electrical and Electronic Engineering (EEE), Islamic University of Technology (IUT)

talha.iut.eee@gmail.com

*Working draft, not yet submitted. Every number is produced by the scripts in Section VIII.*

---

## Abstract

Neural networks can approximate AC power flow fast enough to screen thousands of line outages, but they are often tested on outages that also appear in training. We withhold whole outages instead, on four networks: Bangladesh, South Australia and the London area, built from open map data, and a modified IEEE 118-bus case. All are loaded until some cases have no solution. How the outage is described decides whether loadings transfer. A network given the DC loadings after the outage, and asked only for the AC correction, has a mean loading error of 0.08 to 0.45 % of rating on outages it never saw; a graph network with the same inputs reaches 0.08 to 0.29 %. A network given only the number of the lost line has 1.0 to 2.3 %, which on three of the four networks is worse than plain DC screening. The graph network finds 98 to 100 % of overloads, against 72 to 100 % for DC screening. Whether a solution exists at all is a different problem. An extra output on the same network is unreliable on unseen outages: to miss at most 1 % of unsolvable cases, up to 97 % of the solvable cases in Bangladesh, and up to all of them in South Australia, would have to be re-solved. Decision trees that see only system-wide measures of stress need 0 to 9 % on the three map-derived networks and 7 to 38 % on the IEEE case. We also find that failure of the fast decoupled method is a poor label for insolvability: on the IEEE case, Newton–Raphson solves 53 % of the cases it fails on.

**Index terms:** contingency analysis, power flow, surrogate models, graph neural networks, generalisation, voltage stability.

---

## I. Introduction

Contingency screening asks what happens to every line loading and voltage if one line is lost. An AC power flow answers it exactly but must be run for each outage. DC screening is fast and ignores voltage and reactive power. Neural networks promise AC accuracy at DC speed.

A learned model has to handle outages that were not in its training set, because new lines are built, and because planned outages create networks nobody has simulated. If the test set repeats the training outages, this ability is not measured. We ask:

1. How should an outage be described so that a network handles one it has never seen?
2. Does the answer hold on several networks, including a standard test case, and under heavy loading?
3. Can a model also tell when the power flow has **no** solution, which is the most serious outcome of all?

An earlier version of this study found that the third task failed on unseen outages, at chance level. It also took a failed iteration of one solver as proof that no solution existed. This version corrects the second point and finds a remedy for the first.

## II. Related work

Neural networks for contingency screening reach large speed-ups over AC power flow. Guided dropout encodes line outages in the architecture and was tested on double outages after training on single ones [1]. Convolutional networks reported a hundredfold acceleration for N-1 screening [2]. Graph networks have been applied to N-1 and N-2 analysis with changing topology [3], and a single network has been trained for all contingencies of a system [4]. The DC factors used here as inputs are textbook material [5].

Our contribution is a comparison rather than a new architecture: the same networks and outages, with inputs that name the lost line and inputs that describe its effect, on whole outages withheld from training, with a separate treatment of solvability.

## III. Data

### A. Networks

|  | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Buses / lines in the model | 101 / 117 | 119 / 140 | 118 / 186 | 339 / 410 |
| Outages that do not split the grid | 60 | 87 | 177 | 309 |
| Samples | 20,000 | 20,000 | 20,000 | 12,000 |
| Load range, share of base | 0.55–1.7 | 0.55–1.6 | 0.55–1.25 | 0.55–2.5 |
| Samples with an overload | 47 % | 76 % | 55 % | 10 % |
| Fast decoupled method fails | 10.7 % | 2.3 % | 36.6 % | 8.5 % |
| … of which Newton–Raphson solves | 7 % | 1 % | 53 % | 4 % |
| No solution found | 9.9 % | 2.3 % | 17.2 % | 8.2 % |

Bangladesh, South Australia and the London area are built from OpenStreetMap, with typical impedances and ratings for each voltage class. They have not been validated against utility data. For the IEEE 118-bus case we keep topology, impedance, line charging and active loads. Four things differ from the published case: its 11 transformer taps are set to nominal, reactive load follows a fixed power factor, line ratings are assumed, and the 35 generators with zero output are left out. **Those 35 units supply reactive power in the original, so our version is weaker and closer to voltage collapse.** Its results should not be compared with published ones.

### B. Operating points and outages

Each sample draws a system load within the range shown, independent noise on every bus load (lognormal, σ = 0.15), a new output for every plant, and inverter output between 0 and 100 %. In 75 % of samples one line is removed. Lines whose loss would split the network are never removed.

### C. Labels

1. The fast decoupled method [6] solves the case, with reactive limits on generators.
2. If it fails, Newton–Raphson is tried from two starting points, also with reactive limits.
3. Only if all fail is the case labelled "no solution found".

**Step 2 matters.** On the IEEE case Newton–Raphson solves more than half of the cases that the fast decoupled method gives up on. Labelling those as unsolvable, as the earlier version did, would teach a model the weakness of a solver.

**Where both methods converge they agree.** Of 1,230 solved cases re-solved by Newton–Raphson, all agreed to within 10⁻⁵ pu on three networks. On South Australia at least one of 391 differed, by up to 0.24 pu. The two methods had reached different valid solutions, with different generators at their reactive limits.

"No solution found" is not proof that none exists. A continuation power flow would give stronger evidence.

## IV. Methods

### A. Predicting voltages and loadings

| Model | How it is told about the outage | What it predicts |
|---|---|---|
| DC screening | Outage factors | Loadings only |
| Ridge regression | DC loading of every line after the outage | Voltages, and the AC correction to each DC loading |
| **Surrogate** (3 × 256 network) | Same as ridge | Same as ridge |
| **Graph network** (8 message-passing layers) | DC loadings after the outage; the lost line carries no message | Same as ridge |
| Network given the line number (3 × 256) | A 0/1 entry per line | Voltages and loadings directly |

All models also see the active and reactive injection at every bus. DC loadings come from power transfer and line outage distribution factors [5]. They describe an outage by its effect on every line, so a new outage looks like a new combination of familiar inputs. The line-number network has no such description. It also lacks the DC starting point, so its gap to the surrogate combines both effects.

### B. Predicting solvability

- **Output of the surrogate.** One extra output, trained together with the rest on bus-level inputs.
- **Trees on stress measures.** A LightGBM classifier [7] that never sees which bus or line is involved. Its inputs describe how close the case is to its limits: total load and generation, the largest DC loadings and angle differences, an estimate of reactive losses, and the flow, reactance and outage factors of the lost line.
- Two single-number references: total load, and the highest DC loading.

We report the area under the ROC curve (AUC). We also report a practical measure: **the share of solvable cases that must still be sent to the full solver if at most 1 % of the unsolvable ones may be missed.**

### C. Test

Twenty per cent of the outages are withheld from training **entirely**; every sample with one of them is an "unseen outage". A further 10 % of the other samples form the "seen outage" test. Everything is repeated for three seeds, each with a different set of withheld outages. Tables give the mean over seeds unless stated.

## V. Results

### A. Loadings on unseen outages

| Loading error, unseen outages | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Surrogate | 0.45 % | 0.17 % | 0.32 % | 0.08 % |
| **Graph network** | **0.29 %** | **0.14 %** | **0.25 %** | **0.08 %** |
| Ridge regression, same inputs | 1.28 % | 0.24 % | 0.89 % | 0.22 % |
| Network given the line number | 2.25 % | 1.21 % | 1.17 % | 1.03 % |
| DC screening | 1.83 % | 1.07 % | 2.04 % | 0.48 % |

![**Fig. 1.** Loading error on unseen outages, on a logarithmic scale.](figures/b_fig1_error.svg)

- **Describing the effect of the outage is what transfers.** Both networks with DC inputs beat ridge regression on the same inputs, and DC screening, on all four networks.
- **A network given the line number does not transfer.** It is worse than DC screening on three networks. The exception is the IEEE case, where DC screening itself is weakest.
- **The graph network is more accurate on three networks,** by 16 to 34 %. On London the plain surrogate is slightly better (0.078 against 0.083 %).

For comparison, on outages that did appear in training:

| Loading error, seen outages | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Surrogate | 0.25 % | 0.07 % | 0.23 % | 0.07 % |
| Graph network | 0.15 % | 0.06 % | 0.21 % | 0.08 % |
| Ridge regression, same inputs | 0.56 % | 0.15 % | 0.62 % | 0.10 % |
| Network given the line number | 1.22 % | 0.60 % | 0.95 % | 0.92 % |
| DC screening | 1.84 % | 1.04 % | 2.05 % | 0.49 % |

### B. Overloads and voltages

Each cell gives the share of overloads found, then the share of alarms that were false.

| Overloads found / false share of alarms | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Surrogate | 97.8 / 1.6 % | 99.3 / 1.7 % | 97.8 / 1.7 % | 98.0 / 1.7 % |
| Graph network | 98.1 / 1.4 % | 99.6 / 2.8 % | 98.6 / 1.6 % | 98.3 / 1.2 % |
| Ridge regression, same inputs | 93.1 / 9.4 % | 99.2 / 1.1 % | 92.1 / 7.3 % | 95.7 / 7.1 % |
| Network given the line number | 73.5 / 7.1 % | 88.1 / 2.7 % | 88.6 / 3.5 % | 53.2 / 32.5 % |
| DC screening | 78.7 / 2.1 % | 99.6 / 13.6 % | 71.9 / 11.5 % | 91.1 / 0.0 % |

| Voltage error, unseen outages | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Surrogate | 0.0028 pu | 0.0040 pu | 0.0034 pu | 0.0011 pu |
| Graph network | 0.0016 pu | 0.0035 pu | 0.0026 pu | 0.0017 pu |
| Ridge regression, same inputs | 0.0056 pu | 0.0044 pu | 0.0133 pu | 0.0049 pu |
| Network given the line number | 0.0019 pu | 0.0028 pu | 0.0030 pu | 0.0011 pu |

- The graph network finds at least 98 % of overloads on every network, with 1 to 3 % false alarms. DC screening misses 21 % in Bangladesh and 28 % on the IEEE case.
- **Voltages tell a different story.** Here the network given the line number is as good as the surrogate, or better, on all four networks. The DC description contains no voltage information, so it does not help. The graph network is best in Bangladesh and on the IEEE case only.

### C. Is there a solution at all?

| AUC, range over three seeds | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Output of the surrogate | 0.93–0.97 | 0.00–1.00 | 0.96–0.99 | 0.99–1.00 |
| Trees on stress measures | 0.99–1.00 | 1.00–1.00 | 0.99–0.99 | 1.00–1.00 |
| Total load alone | 0.94–0.96 | 0.51–0.52 | 0.95–0.96 | 1.00–1.00 |
| Highest DC loading alone | 0.89–0.92 | 0.85–1.00 | 0.97–0.98 | 0.95–0.97 |

| Solvable cases that must be re-solved | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Output of the surrogate | 73–97 % | 0–100 % | 17–96 % | 2–3 % |
| Trees on stress measures | 3–9 % | 0–1 % | 7–38 % | 0–0 % |
| Total load alone | 21–30 % | 97–98 % | 56–89 % | 3–5 % |
| Highest DC loading alone | 33–37 % | 0–55 % | 12–67 % | 12–16 % |

**The surrogate's own output cannot be relied on.** Its AUC looks good on three networks, but the practical measure does not: in Bangladesh, 73 to 97 % of solvable cases would have to be re-solved.

**South Australia shows why.** Four particular outages cause all 459 unsolvable samples, and two of the four have no solution at any load we drew. Depending on which of them are withheld, the same model scores anything from 0.00 to 1.00. It has learned which outages are fatal, not what makes an outage fatal.

**Measures of stress transfer.** The trees reach an AUC of at least 0.99 on every network and in every seed. They are least useful on the IEEE case, where in one seed 38 % of solvable cases would still need the full solver.

**Simple numbers are sometimes enough.** On London, total load alone nearly separates the two groups. In South Australia it is no better than chance.

### D. Time

| Time for all outages, one CPU core | Bangladesh | South Australia | IEEE 118-bus | London area |
|---|---|---|---|---|
| Outages | 60 | 87 | 177 | 309 |
| Surrogate | 0.4 ms | 0.6 ms | 1.3 ms | 4.3 ms |
| Graph network | 80 ms | 150 ms | 418 ms | 1720 ms |
| Fast decoupled method | 226 ms | 163 ms | 836 ms | 5009 ms |

One batch covers every single-line outage of one operating point. The surrogate is 267 to 1,165 times faster than the fast decoupled method and the graph network 1 to 3 times. So the graph network's better accuracy costs most of the speed. **These ratios also overstate the gain.** Our solver is written in TypeScript, uses no sparse-matrix library, and its average includes failed cases that ran to the iteration limit. A production solver would be much faster. Preparing the DC loadings is not included; it needs one matrix product per operating point.

## VI. Discussion

**For loadings, describe the outage and not the line.** On every network, a model told what the outage does to the DC flows is far better on new outages than one told which line was lost.

**Different questions need different inputs.** Loadings depend on where things happen, and bus-level inputs suit them. Whether a solution exists depends mostly on how stressed the system is as a whole. A model with one input per bus can learn that "outage of line 17" is fatal; it cannot carry that to line 18.

**A sensible screening tool would have three parts:** a stress model that sends doubtful cases to the full solver, a surrogate or graph network for the loadings of the rest, and the full solver for anything predicted near a limit.

## VII. Limitations

- **Every model is trained for one network.** Transfer to a different network was not tested.
- **Only single outages.** Double outages, bus splits and generator outages are not covered.
- **Synthetic operating points on unvalidated networks.** Real load patterns are more correlated than ours.
- **Settings were not tuned per network,** and the graph network was not optimised for speed or size.
- **No comparison with a warm-started approximate AC method,** such as a single fast decoupled iteration, which is the strongest non-learned competitor.
- **The IEEE case is modified** (Section III-A).

## VIII. Reproducibility

Code: https://github.com/abeeryaseer24/Power-Systems

| Step | Script |
|---|---|
| IEEE case conversion | `ml/matpower.py` |
| Samples and Newton–Raphson checks | `src/ai/powerflow-data.test.ts`, `src/grid/acflow.ts` |
| Models, scores, timing | `ml/powerflow.py`, written to `docs/results/powerflow_review.json` |
| Figure | `ml/figures_papers.py` |

## IX. Conclusion

On four networks, a learned AC correction to DC loadings carries over to line outages that were never in training, and a graph network does so more accurately on three of them, at a much higher computing cost. Naming the lost line does not carry over for loadings, although it does no harm for voltages. Predicting that no solution exists needs separate, system-wide inputs. The next steps are transfer between networks, double outages, a comparison with a warm-started approximate AC solver, and validation on utility data.

---

## References

[1] B. Donnot, I. Guyon, M. Schoenauer, A. Marot and P. Panciatici, "Fast power system security analysis with guided dropout," in *Proc. ESANN*, Bruges, 2018; arXiv:1801.09870.

[2] Y. Du, F. Li, J. Li and T. Zheng, "Achieving 100x acceleration for N-1 contingency screening with uncertain scenarios using deep convolutional neural network," *IEEE Trans. Power Systems*, vol. 34, no. 4, pp. 3303–3305, 2019, doi: 10.1109/TPWRS.2019.2914860.

[3] A. M. Nakiganda and S. Chatzivasileiadis, "Graph neural networks for fast contingency analysis of power systems," arXiv:2310.04213, 2023.

[4] M. O. Rahman, J. Qin and V. Kekatos, "AC power flow contingency analysis using a single deep neural network," arXiv:2609.30859, 2026.

[5] A. J. Wood, B. F. Wollenberg and G. B. Sheblé, *Power Generation, Operation, and Control*, 3rd ed. Wiley, 2013.

[6] B. Stott and O. Alsac, "Fast decoupled load flow," *IEEE Trans. Power Apparatus and Systems*, vol. PAS-93, no. 3, pp. 859–869, 1974.

[7] G. Ke et al., "LightGBM: A highly efficient gradient boosting decision tree," in *Advances in Neural Information Processing Systems 30*, 2017.
