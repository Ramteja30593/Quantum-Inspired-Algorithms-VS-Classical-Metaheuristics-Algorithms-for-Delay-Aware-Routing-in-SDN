# Packet-level validation in Mininet

**Status: pending.** These scripts have not been run yet. Mininet needs Linux and root, and the notebook was run on macOS. No packet-level result is reported in the notebook until these scripts have actually been run.

## What it does
1. The notebook (Section 10.3) exports one scenario per topology and load level to `inputs/`:
   - topologies: NSFNet and GEANT2
   - load levels: low = λ 8-10, medium = 12-14, high = 14-16, congested = 16-18
   - each file holds the topology, the link capacities, the traffic demands, and the path every algorithm chose for every flow.
2. `run_mininet.py` builds the network and runs the traffic once per algorithm:
   - one Open vSwitch switch and one host per node
   - link bandwidth = capacity × `--scale`
   - one static OpenFlow 1.3 rule per flow and per hop (no controller logic, so every algorithm is replayed exactly)
   - UDP traffic with iperf2 at demand × `--scale`
   - ping on a sample of flows to estimate delay
3. `analyze_results.py` turns the per-flow files into the metrics: delay (ms), throughput (Mbps), PDR (%), loss (%), rule-installation time and controller time.

Every algorithm uses identical traffic settings: the same demands, duration, packet size, scale and link parameters.

## Install (Ubuntu 22.04, native or in a VM; on an Apple-silicon Mac use UTM with Ubuntu ARM64)

```bash
sudo apt update
```

```bash
sudo apt install -y mininet openvswitch-switch iperf python3-pandas
```

```bash
sudo systemctl enable --now openvswitch-switch
```

Check that Mininet works:

```bash
sudo mn --test pingall
```

## Run

Copy the `sdn_sim/` folder (including `inputs/`) to the Linux machine, then run one scenario:

```bash
sudo python3 run_mininet.py inputs/nsfnetbw_high.json --algorithms all --duration 30 --scale 1000
```

Or run every scenario and summarise:

```bash
sudo ./run_all.sh 30 1000
```

To summarise existing results only:

```bash
python3 analyze_results.py
```

Results: `results/flows_<scenario>_<algorithm>.csv` (per flow) and `results/summary_packet_level.csv`. Copy the `results/` folder back into `sdn_sim/` next to the notebook. Section 10.3 reads `sdn_sim/results/summary_*.csv` and shows the numbers.

## Settings and caveats
- `--scale 1000` turns the dataset's kbps capacities into Mbps, so packet rates are realistic. Link utilisation is unchanged by the scaling.
- The dataset has no propagation delay, so `--delay-ms` (default 1 ms per link) is an assumption.
- Delay is ping RTT / 2, an approximation of one-way delay, because the reverse path can differ. For true one-way delay, use D-ITG with synchronised clocks.
- GEANT2 has 552 flows, i.e. 552 concurrent iperf clients. Use a machine with several cores, or lower `--duration`.
- Controller time in the summary = QUBO build + solve (both measured in the notebook) + rule installation (measured here).
