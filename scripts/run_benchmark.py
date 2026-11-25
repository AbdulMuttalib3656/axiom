#!/usr/bin/env python3
"""Run the frozen benchmark from the command line and export results to benchmarks/results/.

Uses the same BenchmarkService as the API (POST /api/v1/benchmarks/run). Results are read back from the database rows, never typed in.
Usage:  python scripts/run_benchmark.py [--db PATH] [--post-hoc]
"""
import argparse, json, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from axiom.adapters.registry import AdapterPool, seed_builtins
from axiom.benchmark import manifest as M
from axiom.benchmark.service import BenchmarkService
from axiom.db.database import Database, new_id, now_iso

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--db", default=None); ap.add_argument("--post-hoc", action="store_true"); a = ap.parse_args()
    ok, h, m = M.verify_manifest()
    if not ok and not a.post_hoc: sys.exit("manifest hash mismatch; refusing to run (use --post-hoc to mark results post hoc)")
    db = Database(a.db or (Path(tempfile.mkdtemp()) / "bench.db")); seed_builtins(db)
    bs = BenchmarkService(db, AdapterPool(), None)
    prev = db.one("SELECT id FROM benchmark_suites WHERE status IN ('queued','running') AND manifest_checksum=? ORDER BY created_at DESC", (h,))
    if prev:                                   # resume a run interrupted by a restart: finished units are skipped
        sid = prev["id"]; print("resuming suite", sid)
    else:
        sid = new_id(); total = len(M.POLICY_IDS) * len(m["strategies"]) * len(m["seeds"]) + len(M.POLICY_IDS) * len(m["ablation_a5"]["families"]) * len(m["ablation_a5"]["seeds"]) + 1
        db.x("INSERT INTO benchmark_suites(id,status,manifest_checksum,post_hoc,done,total,created_at) VALUES (?,?,?,?,?,?,?)", (sid, "queued", h, 0 if ok else 1, 0, total, now_iso()))
    t0 = time.time(); import threading
    th = threading.Thread(target=bs.run, args=(sid,)); th.start()
    while th.is_alive():
        time.sleep(15); r = db.one("SELECT done,total,status FROM benchmark_suites WHERE id=?", (sid,)); print(f"[{int(time.time()-t0)}s] {r['status']} {r['done']}/{r['total']}", flush=True)
    th.join()
    r = db.one("SELECT * FROM benchmark_suites WHERE id=?", (sid,)); print("final status:", r["status"], r["error"] or "")
    d = bs.suite_detail(r); out = ROOT / "benchmarks" / "results"; out.mkdir(exist_ok=True)
    meta = {"suite_id": sid, "seconds": round(time.time() - t0, 1), "post_hoc": bool(r["post_hoc"]), "manifest_checksum": h}
    (out / "suite.json").write_text(json.dumps({"meta": meta, **d}, indent=1)); print("exported", out / "suite.json")

if __name__ == "__main__":
    main()
