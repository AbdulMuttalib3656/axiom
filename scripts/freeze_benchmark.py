#!/usr/bin/env python3
"""Run fault-admission and equivalence verification, then write benchmarks/MANIFEST.json and MANIFEST.sha256. Run once, before any benchmark run."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from axiom.benchmark.manifest import freeze
r = freeze()
print(f"frozen: {len(r['manifest']['faults'])} faults, {len(r['manifest']['variants'])} variants, excluded: {len(r['excluded'])}, {r['seconds']}s")
