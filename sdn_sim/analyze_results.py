#!/usr/bin/env python3
"""Turn the per-flow Mininet results into the evaluation metrics (one row per topology, load level and algorithm).

usage: python3 analyze_results.py            (reads results/flows_*.csv, writes results/summary_packet_level.csv)

Units: delay in ms, throughput in Mbps (of the scaled traffic), PDR and loss in %.
Delay is ping RTT / 2 on a sample of flows: an APPROXIMATE one-way delay (the reverse path can differ).
"""
import glob
import os

import pandas as pd

here = os.path.dirname(os.path.abspath(__file__))
files = sorted(glob.glob(os.path.join(here, "results", "flows_*.csv")))
if not files:
    raise SystemExit("no results/flows_*.csv found: run run_mininet.py first")

df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
df["received_pkts"] = df.sent_pkts - df.lost_pkts
rows = []
for (topo, level, algo), g in df.groupby(["topology", "load_level", "algorithm"]):
    sent, lost = g.sent_pkts.sum(), g.lost_pkts.sum()
    rows.append(dict(
        topology=topo, load_level=level, algorithm=algo, flows=len(g),
        flows_without_report=int(g.sent_pkts.isna().sum()),
        delay_mean_ms=(g.rtt_ms / 2).mean(), delay_p95_ms=(g.rtt_ms / 2).quantile(0.95),
        jitter_mean_ms=g.jitter_ms.mean(),
        throughput_Mbps=g.rx_kbps_scaled.sum() / 1000,
        offered_Mbps=(g.demand_kbps * g.scale).sum() / 1000,
        pdr_pct=100 * (sent - lost) / sent if sent else float("nan"),
        loss_pct=100 * lost / sent if sent else float("nan"),
        rules=g.rules.iloc[0], rule_install_ms=1000 * g.rule_install_s.iloc[0],
        controller_ms=1000 * (g.build_s.iloc[0] + g.solve_s.iloc[0] + g.rule_install_s.iloc[0])))
out = pd.DataFrame(rows)
path = os.path.join(here, "results", "summary_packet_level.csv")
out.to_csv(path, index=False)
print(out.round(3).to_string(index=False))
print("written:", path)
