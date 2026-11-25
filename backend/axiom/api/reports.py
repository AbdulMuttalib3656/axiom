"""Report generation from persisted data only (json, md, html). All dynamic text is escaped in HTML."""
from __future__ import annotations
import html, json
from .. import config
from . import builders as B

def collect(db, e) -> dict:
    eid = e["id"]
    ads = db.q("SELECT a.name, a.version, a.category, a.kind FROM adapters a JOIN experiment_adapters ea ON ea.adapter_id=a.id WHERE ea.experiment_id=? ORDER BY a.name", (eid,))
    fins = db.q("""SELECT f.class, f.direction, f.mr_id, a.name adapter, c.ordinal, c.oracle_outcome, ar.outcome adapter_outcome, f.reproducibility FROM findings f JOIN adapters a ON a.id=f.adapter_id
                   JOIN experiment_cases c ON c.id=f.case_id LEFT JOIN adapter_results ar ON ar.case_id=f.case_id AND ar.adapter_id=f.adapter_id WHERE f.experiment_id=? ORDER BY c.ordinal LIMIT 500""", (eid,))
    wits = db.q("""SELECT w.size_before, w.size_after, w.minimality, w.reproduction_status, w.minimized_state_json, w.minimized_action_json, a.name adapter, c.ordinal FROM witnesses w JOIN findings f ON f.id=w.finding_id
                   JOIN adapters a ON a.id=f.adapter_id JOIN experiment_cases c ON c.id=f.case_id WHERE f.experiment_id=? ORDER BY c.ordinal""", (eid,))
    mets = db.q("SELECT * FROM experiment_metrics WHERE experiment_id=? ORDER BY rowid", (eid,))
    return {"experiment": {"id": eid, "name": e["name"], "status": e["status"], "policy": e["policy_name"], "policy_version": e["policy_version"], "checksum": e["checksum"], "strategy": e["strategy"], "seed": e["seed"],
                           "case_budget": e["case_budget"], "config": json.loads(e["config_json"]), "axiom_version": e["axiom_version"], "code_revision": e["code_revision"], "partial": bool(e["partial"]), "error": e["error"],
                           "started_at": e["started_at"], "completed_at": e["completed_at"], "counts": B.exp_counts(db, e)},
            "adapters": [dict(a) for a in ads], "metrics": [B.metric_obj(m) for m in mets],
            "findings": [dict(f) for f in fins], "witnesses": [{**{k: w[k] for k in ("adapter", "ordinal", "size_before", "size_after", "minimality", "reproduction_status")}, "state": json.loads(w["minimized_state_json"]), "action": json.loads(w["minimized_action_json"])} for w in wits]}

SECTIONS_NOTE = ("Sections: prior work, engineering, hypotheses, measured results, limitations. Only the measured results below come from this experiment; "
                 "see docs/07_RESEARCH_METHODOLOGY.md and docs/12_LIMITATIONS.md.")

def make_report(db, e, fmt: str) -> str:
    d = collect(db, e)
    if fmt == "json": return json.dumps(d, indent=2)
    ex = d["experiment"]
    L = [f"# AXIOM experiment report: {ex['name']}", "", f"Policy {ex['policy']} version {ex['policy_version']} (checksum `{ex['checksum']}`).", f"Strategy `{ex['strategy']}`, seed {ex['seed']}, {ex['counts']['cases']} of {ex['case_budget']} cases evaluated. Status: {ex['status']}{' (partial)' if ex['partial'] else ''}.",
         f"AXIOM {ex['axiom_version']}, code revision `{ex['code_revision']}`.", "", "## Adapters", ""]
    L += [f"- {a['name']} {a['version']} ({a['category']}, {a['kind']})" for a in d["adapters"]]
    L += ["", "## Measured results", "", "| Metric | State | Value |", "|---|---|---|"]
    L += [f"| {m['label']} | {m['status']} | {json.dumps(m['value']) if m['value'] is not None else '—'} |" for m in d["metrics"]]
    L += ["", f"## Findings ({len(d['findings'])} shown, max 500)", "", "| Case | Adapter | Class | Direction | Oracle | Adapter outcome | Reproducibility |", "|---|---|---|---|---|---|---|"]
    L += [f"| {f['ordinal']} | {f['adapter']} | {f['class']} | {f['direction'] or ''} | {f['oracle_outcome']} | {f['adapter_outcome'] or 'ERROR'} | {f['reproducibility']} |" for f in d["findings"]]
    L += ["", "## Witnesses", ""]
    for w in d["witnesses"]:
        L += [f"- case {w['ordinal']} / {w['adapter']}: size {w['size_before']} → {w['size_after']}, {w['minimality']}, {w['reproduction_status']}", "", "```json", json.dumps({"state": w["state"], "action": w["action"]}), "```"]
    if not d["witnesses"]: L.append("No witnesses.")
    L += ["", "## Notes", "", SECTIONS_NOTE, "A run with no differing cases is evidence about the sampled cases only."]
    md = "\n".join(L) + "\n"
    if fmt == "md": return md
    return ("<!doctype html><meta charset=utf-8><title>AXIOM report</title><style>body{font:14px/1.5 system-ui;max-width:960px;margin:2rem auto;padding:0 1rem}pre{background:#f4f5f7;padding:.75rem;overflow:auto}</style><pre>"
            + html.escape(md) + "</pre>")
