"""Policy analysis used by generators: interesting-value pools derived from the IR (docs/EXPERIMENT_PROTOCOL.md section 1)."""
from __future__ import annotations
from ..ir.models import walk, IMPLICIT_EVENT_FIELDS

BASE_NOW = 1_700_000_000
RESOURCES = ["res-1", "res-2", "res-3"]
SUBJECTS = ["sub-1", "sub-2", "sub-3"]

class Pools:
    def __init__(self, policy: dict):
        self.policy = policy
        s = policy["schema"]
        self.params, self.facts, self.event_fields = s["params"], s["facts"], s["event_fields"]
        ints: set[int] = set()
        kinds: set[str] = set(); approval_kinds: set[str] = set(); actions = [r["action"] for r in policy["rules"]]
        self.actions = list(dict.fromkeys(actions))
        # permissive values: literals a fact/param is compared with (eq) in permit rules, minus those in forbid rules
        permit_vals: dict[str, set] = {}; forbid_vals: dict[str, set] = {}
        def collect(rule_effect):
            target = permit_vals if rule_effect == "permit" else forbid_vals
            def f(n, p):
                if n["op"] == "eq":
                    a, b = n["args"]
                    for x, y in ((a, b), (b, a)):
                        if x["op"] == "ref" and y["op"] == "lit" and (x["path"].startswith("state.facts.") or x["path"].startswith("action.params.")):
                            target.setdefault(x["path"].split(".")[-1], set()).add(y["value"])
                if n["op"] == "ne":
                    a, b = n["args"]
                    for x, y in ((a, b), (b, a)):
                        if x["op"] == "ref" and y["op"] == "lit" and (x["path"].startswith("state.facts.") or x["path"].startswith("action.params.")):
                            forbid_vals.setdefault(x["path"].split(".")[-1], set()).add(y["value"]) if rule_effect == "permit" else None
            return f
        for r in policy["rules"]:
            for c in r["conditions"]: walk(c, collect(r["effect"]))
        self.permissive: dict[str, list] = {}
        for name, spec in {**s["facts"], **s["params"]}.items():
            vals = set(permit_vals.get(name, set()))
            bad = set(forbid_vals.get(name, set()))
            if spec["type"] == "bool" and not vals and bad: vals = {not b for b in bad if isinstance(b, bool)}
            vals -= bad if spec["type"] != "bool" else set()
            if spec["type"] == "bool" and name in forbid_vals and True in forbid_vals[name]: vals.discard(True)
            if vals: self.permissive[name] = sorted(vals, key=str)
        self.has_seq = False
        self.seq_hints: list[tuple[str, str]] = []
        self.agg_kinds: set[str] = set()
        self.window_consts: set[int] = set()
        def visit(n, p):
            if n["op"] == "lit" and isinstance(n["value"], int) and not isinstance(n["value"], bool): ints.add(n["value"])
            if n["op"] == "approval_valid": approval_kinds.add(n["kind"])
            if n["op"] == "seq": self.has_seq = True
            if n["op"] in ("eq", "ne"):
                a, b = n["args"]
                for x, y in ((a, b), (b, a)):
                    if x["op"] == "ref" and x["path"] == "event.kind" and y["op"] == "lit" and isinstance(y["value"], str): kinds.add(y["value"])
            if n["op"] == "sub":
                a, b = n["args"]
                if a["op"] == "ref" and a["path"] == "state.now" and b["op"] in ("const", "lit"):
                    self.window_consts.add(policy["constants"][b["name"]] if b["op"] == "const" else b["value"])
        def kind_of(pred):
            parts = pred["args"] if pred["op"] == "and" else [pred]
            for x in parts:
                if x["op"] == "eq":
                    a, b = x["args"]
                    for u, w in ((a, b), (b, a)):
                        if u["op"] == "ref" and u["path"] == "event.kind" and w["op"] == "lit" and isinstance(w["value"], str): return w["value"]
            return None
        def visit2(n, p):
            if n["op"] == "seq":
                a, b = kind_of(n["first"]), kind_of(n["then"])
                if a and b: self.seq_hints.append((a, b))
            if n["op"] in ("sum", "count", "exists"):
                k = kind_of(n["where"])
                if k: self.agg_kinds.add(k)
        for r in policy["rules"]:
            for c in r["conditions"]: walk(c, visit); walk(c, visit2)
        for v in policy["constants"].values():
            if isinstance(v, int) and not isinstance(v, bool): ints.add(v)
        ints |= {0, 1}
        self.anchors = sorted(ints)
        self.time_anchors = sorted(self.window_consts) or [3600]
        self.kinds = sorted(kinds) + ["other"]
        self.approval_kinds = sorted(approval_kinds)
        self.max_window = max(self.time_anchors)
        # pair-sum anchors: a-b (for aggregate boundaries: limit minus other terms)
        small = [a for a in self.anchors if abs(a) <= 10**7]
        self.pair_anchors = sorted({a - b for a in small for b in small if abs(a - b) <= 10**7} | set(small))
        self.max_count = max([a for a in self.anchors if 0 < a <= 20] or [3])

def int_bounds(spec: dict) -> tuple[int, int]:
    return spec.get("min", -10_000), spec.get("max", 10_000)
