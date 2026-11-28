#!/usr/bin/env bash
# Run every exported scenario (all load levels, all algorithms) and summarise.
# usage: sudo ./run_all.sh [duration_seconds] [scale]
set -euo pipefail
cd "$(dirname "$0")"
DURATION=${1:-30}
SCALE=${2:-1000}
for f in inputs/*.json; do
  echo "=== $f"
  python3 run_mininet.py "$f" --algorithms all --duration "$DURATION" --scale "$SCALE"
done
python3 analyze_results.py
