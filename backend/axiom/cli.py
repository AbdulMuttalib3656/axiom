"""Command line for CI pipelines:  python -m axiom check --policy policy.json --adapter ref_vm [--http-adapter name=URL] ...

Runs one differential experiment in-process, against a throw-away database unless --db is given, through the same
ASGI application and request validation as the UI. Prints a summary, optionally writes JSON / JUnit XML, exports
minimized witnesses as replayable scenarios, and exits with a status a CI job can gate on:

    0  no semantic divergence (and, with --fail-on any, no adapter error)
    1  divergence found (or adapter errors with --fail-on any)
    2  usage, validation or infrastructure error
"""
from __future__ import annotations
import argparse, json, shlex, sys, tempfile, time
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

EXIT_OK, EXIT_DIVERGENCE, EXIT_ERROR = 0, 1, 2

class CliError(Exception):
    pass

class LocalApi:
    """In-process client for the real application (same routes, validation and handlers as the HTTP server)."""
    def __init__(self, db_path: Path):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from fastapi.testclient import TestClient      # in-process ASGI transport; no socket is opened
        from .api.app import create_app
        self._tc = TestClient(create_app(db_path), base_url="http://127.0.0.1")
        self._tc.__enter__()

    def close(self) -> None:
        self._tc.__exit__(None, None, None)

    def call(self, method: str, path: str, body=None, params=None, expect=(200, 201, 202, 204)):
        r = self._tc.request(method, "/api/v1" + path, json=body, params=params)
        if r.status_code not in expect:
            try:
                err = r.json()["error"]
                det = "; ".join(f"{d.get('path')}: {d.get('issue')}" for d in err.get("details", [])[:5])
                msg = f"{err['message']}" + (f" ({det})" if det else "")
            except Exception:
                msg = r.text[:300]
            raise CliError(f"{method} {path} -> HTTP {r.status_code}: {msg}")
        return r.json() if r.content else None

    def all_pages(self, path: str, params: dict) -> list:
        out, cursor = [], None
        while True:
            q = dict(params, limit=500, **({"cursor": cursor} if cursor else {}))
            page = self.call("GET", path, params=q)
            out += page["items"]; cursor = page.get("next_cursor")
            if not cursor: return out

def _split_named(spec: str, flag: str) -> tuple[str, str]:
    if "=" not in spec: raise CliError(f"{flag} expects NAME=VALUE, got {spec!r}")
    name, value = spec.split("=", 1)
    return name.strip(), value.strip()

def _resolve_adapters(api: LocalApi, a) -> list[str]:
    builtin = {x["name"]: x for x in api.all_pages("/adapters", {})}
    ids = []
    for name in a.adapter:
        if name not in builtin:
            close = sorted(n for n in builtin if name.split(".")[0] in n)[:8]
            raise CliError(f"unknown built-in adapter {name!r}" + (f"; similar: {', '.join(close)}" if close else ""))
        ids.append(builtin[name]["id"])
    for spec in a.http_adapter:
        name, url = _split_named(spec, "--http-adapter")
        ids.append(api.call("POST", "/adapters", {"name": name, "kind": "http", "config": {"endpoint": url}, "acknowledge_external_side_effects": a.ack_side_effects})["id"])
    for spec in a.process_adapter:
        name, cmd = _split_named(spec, "--process-adapter")
        argv = shlex.split(cmd, posix=(sys.platform != "win32"))
        cfg = {"command": argv, **({"working_dir": a.adapter_dir} if a.adapter_dir else {})}
        ids.append(api.call("POST", "/adapters", {"name": name, "kind": "process", "config": cfg, "acknowledge_external_side_effects": a.ack_side_effects})["id"])
    if not ids: raise CliError("select at least one implementation with --adapter, --http-adapter or --process-adapter")
    return ids

def _load_json(path: str, what: str):
    try: return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError: raise CliError(f"{what} file not found: {path}")
    except ValueError as e: raise CliError(f"{what} file is not valid JSON: {e}")

def _load_scenarios(paths: list[str]) -> list[dict]:
    out = []
    for p in paths:
        doc = _load_json(p, "scenario")
        items = doc.get("scenarios", doc) if isinstance(doc, dict) else doc
        items = items if isinstance(items, list) else [items]
        for i, s in enumerate(items):
            if not isinstance(s, dict) or "state" not in s or "action" not in s: raise CliError(f"{p}: scenario {i} needs 'state' and 'action'")
            out.append({k: s[k] for k in ("label", "state", "action") if k in s})
    return out

def run_check(a) -> int:
    policy = _load_json(a.policy, "policy")
    scenarios = _load_scenarios(a.scenarios)
    tmp = None
    if a.db: db_path = Path(a.db)
    else:
        tmp = tempfile.TemporaryDirectory(prefix="axiom-check-"); db_path = Path(tmp.name) / "check.db"
    api = LocalApi(db_path)
    try:
        v = api.call("POST", "/policies/validate", {"ir": policy})
        if not v["valid"]:
            for e in v["errors"][:20]: print(f"  {e.get('path')}: {e.get('message')}", file=sys.stderr)
            raise CliError("policy is invalid")
        pname = f"{policy.get('policy_id', 'policy')}-{int(time.time() * 1000)}"[:128]
        p = api.call("POST", "/policies", {"name": pname, "description": f"axiom check {a.policy}"})
        pv = api.call("POST", f"/policies/{p['id']}/versions", {"ir": policy})
        adapter_ids = _resolve_adapters(api, a)
        body = {"name": a.name or f"check {Path(a.policy).name}", "policy_version_id": pv["id"], "adapter_ids": adapter_ids, "strategy": a.strategy,
                "seed": a.seed, "case_budget": max(a.cases, len(scenarios)), "minimization": {"enabled": a.minimize},
                "acknowledge_external_side_effects": a.ack_side_effects}
        if a.timeout_ms: body["per_call_timeout_ms"] = a.timeout_ms
        if scenarios: body["supplied_scenarios"] = scenarios
        exp = api.call("POST", "/experiments", body)
        api.call("POST", f"/experiments/{exp['id']}/run")
        t0 = time.time(); last = -1
        while True:
            pr = api.call("GET", f"/experiments/{exp['id']}/progress")
            if pr["status"] in ("completed", "failed", "cancelled"): break
            if not a.quiet and pr.get("done_cases", 0) != last and sys.stderr.isatty():
                last = pr.get("done_cases", 0); print(f"\r  {last}/{body['case_budget']} cases", end="", file=sys.stderr)
            if time.time() - t0 > a.max_wait: raise CliError(f"experiment did not finish within {a.max_wait}s")
            time.sleep(0.2)
        if sys.stderr.isatty() and not a.quiet: print("\r" + " " * 40 + "\r", end="", file=sys.stderr)
        e = api.call("GET", f"/experiments/{exp['id']}")
        if e["status"] != "completed": raise CliError(f"experiment {e['status']}: {e.get('error') or 'no detail'}")
        findings = api.all_pages("/findings", {"experiment_id": exp["id"]})
        witnesses = []
        if a.minimize:
            for f in findings:
                if f["class"] == "semantic_divergence" and f["has_witness"]:
                    for ws in api.call("GET", f"/findings/{f['id']}")["witnesses"][:1]:
                        witnesses.append((f, api.call("GET", f"/witnesses/{ws['id']}")))
        summary = summarize(e, findings, witnesses, policy.get("policy_id") or e["policy_name"])
        print_summary(summary, a.quiet)
        if a.json: Path(a.json).write_text(json.dumps(summary, indent=2), encoding="utf-8")
        if a.junit: Path(a.junit).write_text(junit_xml(summary), encoding="utf-8")
        if a.export_witnesses: export_witnesses(Path(a.export_witnesses), policy, witnesses)
        div = summary["totals"]["divergences"]; errs = summary["totals"]["adapter_errors"]
        if a.fail_on == "never": return EXIT_OK
        if div or (a.fail_on == "any" and errs): return EXIT_DIVERGENCE
        return EXIT_OK
    finally:
        api.close()
        if tmp: tmp.cleanup()

def summarize(e: dict, findings: list, witnesses: list, policy_label: str) -> dict:
    per = {x["id"]: {"adapter": x["name"], "divergences": 0, "over_permissive": 0, "over_restrictive": 0, "adapter_errors": 0, "metamorphic_violations": 0} for x in e["adapters"]}
    for f in findings:
        row = per.setdefault(f["adapter_id"], {"adapter": f["adapter_name"], "divergences": 0, "over_permissive": 0, "over_restrictive": 0, "adapter_errors": 0, "metamorphic_violations": 0})
        if f["class"] == "semantic_divergence":
            row["divergences"] += 1
            if f["direction"]: row[f["direction"]] += 1
        elif f["class"] == "adapter_error": row["adapter_errors"] += 1
        elif f["class"] == "metamorphic_violation": row["metamorphic_violations"] += 1
    wits = [{"adapter": f["adapter_name"], "finding_id": f["id"], "case_ordinal": f["ordinal"], "direction": f["direction"], "oracle": w["oracle_outcome"],
             "adapter_outcome": w["adapter_outcome"], "size_before": w["size_before"], "size_after": w["size_after"], "minimality": w["minimality"],
             "reproduction": w["reproduction_status"], "state": w["minimized"]["state"], "action": w["minimized"]["action"]} for f, w in witnesses]
    return {"experiment_id": e["id"], "policy": policy_label, "checksum": e["checksum"], "strategy": e["strategy"], "seed": e["seed"],
            "cases": e["counts"]["cases"], "code_revision": e["code_revision"],
            "totals": {k: e["counts"][k] for k in ("divergences", "adapter_errors", "metamorphic_violations", "witnesses")},
            "adapters": list(per.values()), "witnesses": wits}

def print_summary(s: dict, quiet: bool) -> None:
    t = s["totals"]
    verdict = "DIVERGENCE FOUND" if t["divergences"] else "no divergence in the sampled cases"
    print(f"AXIOM check: {verdict}  ({s['cases']} cases, strategy {s['strategy']}, seed {s['seed']}, policy checksum {s['checksum'][:12]})")
    w = max([len(r["adapter"]) for r in s["adapters"]] + [7])
    print(f"  {'adapter'.ljust(w)}  diverge  over-permissive  over-restrictive  errors")
    for r in s["adapters"]:
        print(f"  {r['adapter'].ljust(w)}  {r['divergences']:>7}  {r['over_permissive']:>15}  {r['over_restrictive']:>16}  {r['adapter_errors']:>6}")
    if not quiet:
        for x in s["witnesses"][:5]:
            print(f"  witness for {x['adapter']} (case #{x['case_ordinal']}, {x['direction']}): oracle {x['oracle']}, adapter {x['adapter_outcome']}, size {x['size_before']} -> {x['size_after']}, {x['reproduction']}")
            print(f"    action {json.dumps(x['action'], separators=(',', ':'))}")
            print(f"    state  {json.dumps(x['state'], separators=(',', ':'))[:400]}")
    if not t["divergences"]:
        print("  (absence of divergence is evidence about these cases only, not a proof of agreement)")

def junit_xml(s: dict) -> str:
    cases = []
    for r in s["adapters"]:
        name = quoteattr(r["adapter"]); body = ""
        if r["divergences"]:
            ws = [w for w in s["witnesses"] if w["adapter"] == r["adapter"]]
            detail = "\n".join(f"case #{w['case_ordinal']} {w['direction']}: oracle {w['oracle']} vs {w['adapter_outcome']}\naction {json.dumps(w['action'])}\nstate {json.dumps(w['state'])}" for w in ws[:5])
            body = f'<failure message={quoteattr(f"{r["divergences"]} divergent cases ({r["over_permissive"]} over-permissive, {r["over_restrictive"]} over-restrictive)")}>{escape(detail)}</failure>'
        elif r["adapter_errors"]:
            body = f'<error message={quoteattr(f"{r["adapter_errors"]} adapter errors")}/>'
        cases.append(f'  <testcase classname={quoteattr("axiom." + s["policy"])} name={name}>{body}</testcase>')
    fails = sum(1 for r in s["adapters"] if r["divergences"]); errs = sum(1 for r in s["adapters"] if not r["divergences"] and r["adapter_errors"])
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name={quoteattr("axiom check " + s["policy"])} tests="{len(s["adapters"])}" failures="{fails}" errors="{errs}">\n'
            + "\n".join(cases) + "\n</testsuite>\n")

def export_witnesses(out: Path, policy: dict, witnesses: list) -> None:
    """Each minimized witness becomes a replayable scenario file; feed them back with --scenarios to keep them as regression cases."""
    out.mkdir(parents=True, exist_ok=True)
    from .ir.canonical import checksum
    cs = checksum(policy)
    for f, w in witnesses:
        doc = {"axiom_witness": 1, "policy_id": policy.get("policy_id"), "policy_checksum": cs, "adapter": f["adapter_name"],
               "expected": w["oracle_outcome"], "observed": w["adapter_outcome"], "direction": f["direction"],
               "scenarios": [{"label": f"witness {f['adapter_name']} case {f['ordinal']}"[:128], "state": w["minimized"]["state"], "action": w["minimized"]["action"]}]}
        (out / f"witness-{f['adapter_name']}-{f['ordinal']}.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(f"  exported {len(witnesses)} witness scenario(s) to {out}")

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m axiom", description="AXIOM differential authorization testing")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("serve", help="run the local server and UI (default)")
    c = sub.add_parser("check", help="run one experiment and exit non-zero on divergence (for CI)")
    c.add_argument("--policy", required=True, help="policy IR JSON file")
    c.add_argument("--adapter", action="append", default=[], help="built-in adapter name, e.g. ref_vm, ref_sql, fault.transfer.T1.04 (repeatable)")
    c.add_argument("--http-adapter", action="append", default=[], metavar="NAME=URL", help="external HTTP adapter (repeatable)")
    c.add_argument("--process-adapter", action="append", default=[], metavar="NAME=COMMAND", help="external stdio adapter command line (repeatable)")
    c.add_argument("--adapter-dir", help="working directory for process adapters (must be inside AXIOM_ADAPTERS_DIR)")
    c.add_argument("--strategy", choices=["boundary", "random", "boundary_mr"], default="boundary")
    c.add_argument("--seed", type=int, default=1); c.add_argument("--cases", type=int, default=1000)
    c.add_argument("--scenarios", action="append", default=[], help="JSON file of supplied scenarios, e.g. exported witnesses (repeatable)")
    c.add_argument("--minimize", action="store_true", help="minimize each divergence into a witness")
    c.add_argument("--timeout-ms", type=int, help="per-call adapter timeout")
    c.add_argument("--ack-side-effects", action="store_true", help="acknowledge adapters that declare external side effects")
    c.add_argument("--fail-on", choices=["divergence", "any", "never"], default="divergence", help="'any' also fails on adapter errors")
    c.add_argument("--json", help="write a JSON summary here"); c.add_argument("--junit", help="write JUnit XML here")
    c.add_argument("--export-witnesses", metavar="DIR", help="write minimized witnesses as replayable scenario files (implies --minimize)")
    c.add_argument("--db", help="keep results in this database instead of a temporary one")
    c.add_argument("--name", help="experiment name"); c.add_argument("--max-wait", type=int, default=3600); c.add_argument("--quiet", action="store_true")
    return ap

def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if a.cmd != "check": raise SystemExit("internal: main() handles 'check' only")
    if a.export_witnesses: a.minimize = True
    import logging; logging.disable(logging.INFO)
    try:
        return run_check(a)
    except CliError as e:
        print(f"axiom check: error: {e}", file=sys.stderr); return EXIT_ERROR
