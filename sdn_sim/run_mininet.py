#!/usr/bin/env python3
"""Replay exported routing decisions in Mininet + Open vSwitch and measure packet-level KPIs.

The notebook (Section 10.3) writes one JSON file per scenario to inputs/: topology, link capacities,
traffic demands and, for every algorithm, the path chosen for every flow.

For each algorithm this script:
  1. builds the topology (one OVS switch + one host per node, TCLink with bandwidth = capacity x scale),
  2. installs one static OpenFlow rule per flow and per hop (match on source and destination IP),
  3. sends UDP traffic with iperf at demand x scale for every flow, all at the same time,
  4. pings a sample of flows during the test to estimate delay,
  5. writes per-flow results to results/flows_<scenario>_<algorithm>.csv.

Requires Linux, root, Mininet, Open vSwitch and iperf (version 2). See README.md.

usage:
  sudo python3 run_mininet.py inputs/nsfnetbw_high.json --algorithms all --duration 30 --scale 1000
"""
import argparse
import csv
import json
import os
import re
import subprocess
import tempfile
import time

from mininet.link import TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSSwitch


def host_ip(i):
    return f"10.0.{i // 200}.{i % 200 + 1}"


def build_network(spec, scale, delay_ms, queue):
    net = Mininet(switch=OVSSwitch, link=TCLink, controller=None, autoSetMacs=True, build=False)
    n = spec["nodes"]
    switches = [net.addSwitch(f"s{i + 1}", failMode="secure", protocols="OpenFlow13") for i in range(n)]
    hosts = [net.addHost(f"h{i + 1}", ip=host_ip(i) + "/16") for i in range(n)]
    for i in range(n):
        net.addLink(hosts[i], switches[i])                      # access link, not shaped

    cap = {(l["src"], l["dst"]): l["capacity_kbps"] for l in spec["links"]}
    done = set()
    for (a, b), c_ab in cap.items():
        if (b, a) in done or (a, b) in done:
            continue
        c_ba = cap.get((b, a), c_ab)
        p1 = dict(bw=c_ab * scale / 1000.0, delay=f"{delay_ms}ms", max_queue_size=queue)   # egress a -> b
        p2 = dict(bw=c_ba * scale / 1000.0, delay=f"{delay_ms}ms", max_queue_size=queue)   # egress b -> a
        net.addLink(switches[a], switches[b], params1=p1, params2=p2)
        done.add((a, b))
    net.build()
    return net, switches, hosts


def port_towards(node, neighbour, net):
    link = net.linksBetween(node, neighbour)[0]
    intf = link.intf1 if link.intf1.node == node else link.intf2
    return node.ports[intf]


def install_rules(net, switches, hosts, flows, paths):
    rules = {s.name: [] for s in switches}
    for f, path in zip(flows, paths):
        src, dst = host_ip(f["src"]), host_ip(f["dst"])
        for i, u in enumerate(path):
            nxt = switches[path[i + 1]] if i + 1 < len(path) else hosts[u]
            out = port_towards(switches[u], nxt, net)
            rules[switches[u].name].append(f"priority=100,ip,nw_src={src},nw_dst={dst},actions=output:{out}")
    t = time.perf_counter()
    for name, lines in rules.items():
        if not lines:
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".flows", delete=False) as fh:
            fh.write("\n".join(lines) + "\n")
        subprocess.run(["ovs-ofctl", "-O", "OpenFlow13", "add-flows", name, fh.name], check=True)
        os.unlink(fh.name)
    return time.perf_counter() - t, sum(len(v) for v in rules.values())


def parse_iperf_client(text):
    # iperf2 UDP client prints the server report at the end: "... 0.123 ms   12/ 3456 (0.35%)"
    m = re.findall(r"([\d.]+)\s+([KMG]?)bits/sec\s+([\d.]+)\s+ms\s+(\d+)/\s*(\d+)", text)
    if not m:
        return None
    rate, unit, jitter, lost, total = m[-1]
    mult = {"": 1e-3, "K": 1.0, "M": 1e3, "G": 1e6}[unit]
    return dict(rx_kbps=float(rate) * mult, jitter_ms=float(jitter), lost=int(lost), sent=int(total))


def parse_ping(text):
    m = re.search(r"= [\d.]+/([\d.]+)/[\d.]+/[\d.]+ ms", text)
    return float(m.group(1)) if m else None


def run_algorithm(spec, algorithm, args, outdir):
    net, switches, hosts = build_network(spec, args.scale, args.delay_ms, args.queue)
    net.start()
    net.staticArp()
    paths = spec["routes"][algorithm]["paths"]
    install_s, n_rules = install_rules(net, switches, hosts, spec["flows"], paths)

    for h in hosts:
        h.cmd("iperf -s -u -p 5001 > /dev/null 2>&1 &")
    time.sleep(1)

    tmp = tempfile.mkdtemp(prefix="sdnq_")
    flows = spec["flows"]
    for k, f in enumerate(flows):
        rate = f["demand_kbps"] * args.scale
        hosts[f["src"]].cmd(f"iperf -c {host_ip(f['dst'])} -u -p 5001 -b {rate:.3f}K -l {args.packet} "
                            f"-t {args.duration} > {tmp}/c{k}.txt 2>&1 &")
    sample = list(range(0, len(flows), max(1, len(flows) // args.ping_flows)))[:args.ping_flows]
    for k in sample:
        f = flows[k]
        hosts[f["src"]].cmd(f"ping -c {int(args.duration / 0.5)} -i 0.5 {host_ip(f['dst'])} > {tmp}/p{k}.txt 2>&1 &")
    time.sleep(args.duration + 8)

    rows = []
    for k, f in enumerate(flows):
        with open(f"{tmp}/c{k}.txt") as fh:
            r = parse_iperf_client(fh.read()) or {}
        rtt = None
        if k in sample and os.path.exists(f"{tmp}/p{k}.txt"):
            with open(f"{tmp}/p{k}.txt") as fh:
                rtt = parse_ping(fh.read())
        rows.append(dict(topology=spec["topology"], instance=spec["instance"], load_level=spec["load_level"],
                         algorithm=algorithm, src=f["src"], dst=f["dst"], demand_kbps=f["demand_kbps"], scale=args.scale,
                         duration_s=args.duration, sent_pkts=r.get("sent"), lost_pkts=r.get("lost"),
                         rx_kbps_scaled=r.get("rx_kbps"), jitter_ms=r.get("jitter_ms"), rtt_ms=rtt,
                         rules=n_rules, rule_install_s=install_s,
                         build_s=spec["routes"][algorithm]["build_s"], solve_s=spec["routes"][algorithm]["solve_s"]))
    net.stop()
    name = os.path.splitext(os.path.basename(args.scenario))[0]
    out = os.path.join(outdir, f"flows_{name}_{algorithm}.csv")
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{algorithm}: {len(rows)} flows, {n_rules} rules installed in {install_s:.2f}s -> {out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", help="inputs/<topology>_<load>.json")
    ap.add_argument("--algorithms", default="all", help="comma-separated, or 'all'")
    ap.add_argument("--duration", type=float, default=30, help="traffic duration per algorithm (s)")
    ap.add_argument("--scale", type=float, default=1000, help="multiply capacities and demands (kbps -> Mbps at 1000)")
    ap.add_argument("--delay-ms", type=float, default=1.0, help="per-link propagation delay; the dataset has none")
    ap.add_argument("--queue", type=int, default=100, help="per-interface queue size (packets)")
    ap.add_argument("--packet", type=int, default=1000, help="UDP payload (bytes)")
    ap.add_argument("--ping-flows", type=int, default=50, help="number of flows sampled for delay")
    ap.add_argument("--outdir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"))
    args = ap.parse_args()

    with open(args.scenario) as fh:
        spec = json.load(fh)
    os.makedirs(args.outdir, exist_ok=True)
    algos = list(spec["routes"]) if args.algorithms == "all" else args.algorithms.split(",")
    setLogLevel("warning")
    for a in algos:
        subprocess.run(["mn", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # clean leftovers
        run_algorithm(spec, a, args, args.outdir)


if __name__ == "__main__":
    main()
