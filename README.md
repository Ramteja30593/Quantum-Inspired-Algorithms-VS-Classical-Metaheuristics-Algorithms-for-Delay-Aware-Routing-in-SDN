# Quantum-Inspired Algorithms vs Classical Metaheuristics for Delay-Aware Routing in SDN

Can quantum-inspired optimizers solve SDN routing problems faster than conventional metaheuristics?
This project tests that question with the same budget, the same tuning effort and the same quality target for every solver.

**Short answer:** not in general. Well-tuned simulated annealing (SA) matches or beats the quantum-inspired methods tested here once speed is measured at equal solution quality.

## Problem

An SDN controller must choose one path for every source-destination flow so that queueing delay stays low.
This is the unsplittable multicommodity flow problem, which is NP-hard. Each flow gets K = 4 candidate paths (Yen's algorithm), and the choice is written as a QUBO:

```
J(x) = sum over links l of ( L_l / c_l  +  2 * L_l^2 / c_l^2 )        cost (L_l = load, c_l = capacity)
H(x) = J(x) + sum over flows f of P_f * (1 - sum_p x_fp)^2            one path per flow, as a penalty
```

A Frank-Wolfe bound on the convex relaxation gives a lower bound `LB`, so every routing is reported with its gap `(J - LB) / LB`.

## Solvers

| Family | Methods |
|---|---|
| Baseline | Shortest path (SP) |
| Classical | Simulated annealing (SA), tabu search (TS), genetic algorithm (GA), particle swarm (PSO) |
| Quantum-inspired | Simulated quantum annealing (SQA), simulated bifurcation (SB), quantum-inspired evolutionary algorithm (QEA), quantum-behaved PSO (QPSO) |

All of them run on an ordinary CPU. No quantum hardware is used.

## Dataset

- 375,000 packet-level simulation samples on NSFNet (14 nodes, 42 directed links), GEANT2 (24, 74) and Germany50 (50, 176)
- Source: [BNN-UPC Network Modeling Datasets](https://github.com/BNN-UPC/NetworkModelingDatasets), merged into one file, `sdn_routing_master.csv`
- **The CSV (about 4 GB) is not in this repository** because it is over GitHub's file size limit. Place it in the repository root before running the notebook.
- Synthetic networks of 75 to 200 nodes are Watts-Strogatz graphs generated in the notebook

![Reconstructed topologies](figures/fig0_topologies.png)

The samples contain routing tables but no link list, so links and capacities (10 / 40 / 100 kbps) are reconstructed. The rebuilt networks reproduce the reported link utilisation to within 1e-4.

## Method

1. Explore the data and check its quality
2. Rebuild links and link capacities
3. Train an XGBoost model that predicts delay, jitter and loss (held-out R² = 0.997 / 0.988 / 0.999)
4. Build the QUBO and the lower bound
5. Tune every solver with 12 configurations on training traffic
6. Run the experiments on held-out traffic and compare time to reach 1 % of the best known cost (Wilcoxon test with Holm correction)

## Results

### Experiment A: mean gap to the lower bound (%), 30 runs per cell

| Method | NSFNet | GEANT2 | Germany50 | Germany50 delay (ms) | Germany50 runs with no overloaded link |
|---|---:|---:|---:|---:|---:|
| SP | 8.00 | 16.75 | 41.13 | 576.6 | 20 % |
| GA | 0.38 | 0.50 | 5.99 | 196.4 | 100 % |
| PSO | 3.87 | 10.21 | 33.90 | 448.1 | 47 % |
| SA | 0.060 | 0.009 | 0.003 | 190.4 | 100 % |
| TS | 0.063 | 0.014 | 0.006 | 190.4 | 100 % |
| SQA | 0.058 | 0.009 | 0.009 | 190.4 | 100 % |
| SB | 0.54 | 1.52 | 1.94 | 191.5 | 100 % |
| QEA | 0.19 | 2.25 | 25.62 | 312.0 | 67 % |
| QPSO | 2.25 | 4.38 | 25.12 | 290.9 | 73 % |

30 runs = 10 test traffic matrices × 3 seeds. Delay is predicted by the XGBoost model, not simulated.

### Main findings

- **SA, TS and SQA are near optimal** on all three real networks (mean gap at most 0.07 %).
- **Predicted mean delay drops by 67 %** on Germany50 compared with shortest path (577 to 190 ms), 45 % on GEANT2 and 30 % on NSFNet.
- **SB finishes its budget about 2.4× sooner than SA** on Germany50 but never reaches the 1 % target there.
- **SQA reaches the 1 % target 6.5× sooner than quality-tuned SA on Germany50**, is slower on NSFNet and shows no clear difference on GEANT2. In the ablation, a speed-tuned SA is faster than SQA on Germany50 (0.043 s vs 0.116 s).
- **QPSO beats PSO** in every paired run. **QEA beats GA** only on NSFNet. Neither QI method reaches the target on GEANT2 or Germany50.
- **At 200 nodes (159,200 binary variables)**: SA 0.0005 % gap in 27.7 s, SQA 0.006 % in 32.0 s, SB 4.9 % in 12.7 s, TS 20 % in 12.8 s.

![Convergence](figures/fig2b_convergence_vs_iterations.png)

![Scalability](figures/fig6_scalability.png)

## Repository structure

```
SDN_Quantum_Inspired_Routing.ipynb   full pipeline: EDA, QUBO, solvers, experiments
figures/                             plots produced by the notebook
results/                             CSV / JSON results of each experiment
report/                              LaTeX sources and the presentation
sdn_sim/                             Mininet + Open vSwitch replay scripts (not run yet)
fdm_paper.pdf                        paper
```

Not tracked (see `.gitignore`): `sdn_routing_master.csv`, `data/` (caches rebuilt by the notebook), `_backup_v1/`, `results/*.pkl`.

## How to run

Tested with Python 3.10.

```bash
git clone https://github.com/Ramteja30593/Quantum-Inspired-Algorithms-VS-Classical-Metaheuristics-Algorithms-for-Delay-Aware-Routing-in-SDN.git
cd Quantum-Inspired-Algorithms-VS-Classical-Metaheuristics-Algorithms-for-Delay-Aware-Routing-in-SDN
pip install numpy==1.26.4 scipy==1.10.0 pandas==2.1.4 numba==0.67.0 scikit-learn==1.2.1 xgboost==3.0.5 networkx==2.8.4 matplotlib==3.7.0 pyarrow jupyter
```

Put `sdn_routing_master.csv` in the repository root, then:

```bash
jupyter notebook SDN_Quantum_Inspired_Routing.ipynb
```

| Environment variable | Effect |
|---|---|
| `SDNQ_QUICK=1` | small smoke test of the whole notebook |
| `SDNQ_FORCE_EXP=1` | recompute the experiments instead of reusing the files in `results/` |

A full run takes several hours on a laptop.

## Limitations

- Delay, jitter and loss of optimized routings are **predicted**, not simulated. Many optimized routings lie outside the range the model was trained on, so the percentages are estimates.
- `sdn_sim/` has **not been run**. There are no Mininet or other packet-level results.
- The committed results come from more than one notebook version: Experiment A from the current one, Experiments B, C and the multi-core test from an earlier one. The newer sections (exact MILP check, 30-seed benchmark, 500 and 1,000 nodes, memory use) have no results yet. Use `SDNQ_FORCE_EXP=1` for a consistent run.
- Timings come from one Apple M1 laptop (8 GB), and other programs were running during part of the experiments.
- Capacity is checked after solving, not enforced. On one NSFNet traffic matrix most solvers still overload a link.
- Link capacities are reconstructed, and each flow has only four candidate paths.

## Authors

- Gurupriya M
- Ram Teja Reddy Medapati
- Haishwarya Somanathan

Department of Computer Science and Engineering, Amrita School of Computing, Bengaluru, Amrita Vishwa Vidyapeetham, India

## References

- Barcelona Neural Networking Center (BNN-UPC), "Network modeling datasets." https://github.com/BNN-UPC/NetworkModelingDatasets
- K. Rusek et al., "RouteNet: Leveraging graph neural networks for network modeling and optimization in SDN," *IEEE J. Sel. Areas Commun.*, vol. 38, no. 10, pp. 2260-2270, 2020.
- T. F. Rønnow et al., "Defining and detecting quantum speedup," *Science*, vol. 345, no. 6195, pp. 420-424, 2014.
- H. Goto et al., "High-performance combinatorial optimization based on classical mechanics," *Sci. Adv.*, vol. 7, no. 6, eabe7953, 2021.
