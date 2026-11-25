"""Metamorphic relations MR1-MR8 with static applicability checks (docs/METAMORPHIC_RELATIONS.md).

A relation is applied only if its analysis proves it sound for the policy; otherwise it is skipped (recorded by the caller).
"""
from __future__ import annotations
import copy, random
from ..ir.models import walk
from ..transforms.rewrites import reorder_rules, fold_consts
from .pools import RESOURCES, SUBJECTS

MR_IDS = ["MR1", "MR2", "MR3", "MR4", "MR5", "MR6", "MR7", "MR8"]
RELATION = {"MR1": "equal", "MR2": "deny_preserved", "MR3": "deny_preserved", "MR4": "deny_preserved", "MR5": "equal", "MR6": "equal", "MR7": "equal", "MR8": "equal"}

# ------------------------------------------------------------------ monotonicity analysis
UP, DOWN, CONST = "up", "down", "const"

def _mentions(node, pred) -> bool:
    hit = []
    walk(node, lambda n, p: hit.append(1) if pred(n) else None)
    return bool(hit)

def _combine(dirs):
    s = set(dirs) - {CONST}
    if not s: return CONST
    return s.pop() if len(s) == 1 else None

def _flip(d): return {UP: DOWN, DOWN: UP, CONST: CONST}.get(d)

def _vref(n, v) -> bool:
    return n["op"] == "ref" and n["path"] == v

def expr_dir(n, v):
    """Direction of a value expression as the variable path v increases."""
    op = n["op"]
    if op in ("lit", "const"): return CONST
    if op == "ref": return UP if n["path"] == v else CONST
    if op == "add": return _combine([expr_dir(a, v) for a in n["args"]])
    if op == "neg": return _flip(expr_dir(n["args"][0], v))
    if op == "sub":
        a, b = expr_dir(n["args"][0], v), expr_dir(n["args"][1], v)
        if a is None or b is None: return None
        return _combine([a, _flip(b)])
    if op in ("sum", "count"): return CONST if not _mentions(n["where"], lambda m: m["op"] == "ref" and m["path"] == v) else None
    return None

def truth_dir(n, v):
    """Direction of a predicate's truth value as v increases (bool true = 1). None = unknown (not applicable)."""
    op = n["op"]
    if op == "lit": return CONST
    if op in ("lt", "le", "gt", "ge"):
        a, b = n["args"]
        if op in ("gt", "ge"): a, b = b, a                       # now a < b form
        da, db = expr_dir(a, v), expr_dir(b, v)
        if da is None or db is None: return None
        if da == CONST and db == CONST: return CONST
        if da in (UP, CONST) and db in (DOWN, CONST): return DOWN
        if da in (DOWN, CONST) and db in (UP, CONST): return UP
        return None
    if op in ("eq", "ne"):
        a, b = n["args"]
        if _vref(a, v) or _vref(b, v):
            other = b if _vref(a, v) else a
            if other["op"] == "lit" and isinstance(other["value"], bool):
                d = UP if other["value"] else DOWN
                return d if op == "eq" else _flip(d)
            return None
        return CONST if expr_dir(a, v) == CONST and expr_dir(b, v) == CONST else None
    if op == "and" or op == "or": return _combine_dirs([truth_dir(a, v) for a in n["args"]])
    if op == "not":
        d = truth_dir(n["args"][0], v); return _flip(d) if d is not None else None
    if op == "present":
        return CONST if n["path"] != v else None
    if op in ("exists",): return CONST if not _mentions(n["where"], lambda m: m["op"] == "ref" and m["path"] == v) else None
    if op == "seq":
        return CONST if not _mentions(n, lambda m: m["op"] == "ref" and m["path"] == v) else None
    if op == "approval_valid":
        return DOWN if v == "state.now" else CONST
    return None

def _combine_dirs(ds):
    if any(d is None for d in ds): return None
    return _combine(ds)

def allow_direction_ok(policy: dict, v: str, allow_dir: str) -> bool:
    """True if ALLOW is provably monotone in v: non-increasing (allow_dir='down') or non-decreasing ('up') as v increases."""
    for r in policy["rules"]:
        ds = [truth_dir(c, v) for c in r["conditions"]]
        d = _combine_dirs(ds)
        if d is None: return False
        if d == CONST: continue
        need = allow_dir if r["effect"] == "permit" else _flip(allow_dir)
        if d != need: return False
    return True

def _mentions_path(policy, path) -> bool:
    return any(_mentions(c, lambda m: m["op"] in ("ref", "present") and m.get("path") == path) for r in policy["rules"] for c in r["conditions"])

# ------------------------------------------------------------------ applicability (static, per policy)
def applicable(policy: dict) -> dict[str, dict]:
    """-> {mr_id: {"applicable": bool, "reason": str, **params}}"""
    s = policy["schema"]; out = {}
    # MR1: no string literal compared with resource/subject
    bad = []
    def f(n, p):
        if n["op"] in ("eq", "ne"):
            a, b = n["args"]
            for x, y in ((a, b), (b, a)):
                if x["op"] == "ref" and x["path"] in ("action.resource", "action.subject", "event.resource") and y["op"] in ("lit", "const"): bad.append(1)
    for r in policy["rules"]:
        for c in r["conditions"]: walk(c, f)
    out["MR1"] = {"applicable": not bad, "reason": "string literal compared with a resource/subject" if bad else "ok"}
    # MR2: increasing an int param/fact never turns DENY into ALLOW
    cands = [f"action.params.{k}" for k, v in s["params"].items() if v["type"] == "int" and not v.get("optional")] + [f"state.facts.{k}" for k, v in s["facts"].items() if v["type"] == "int" and not v.get("optional")]
    ok2 = [c for c in cands if allow_direction_ok(policy, c, DOWN) and _mentions_path(policy, c)]
    out["MR2"] = {"applicable": bool(ok2), "vars": ok2, "reason": "ok" if ok2 else "no int field with provable monotone-restrictive use"}
    # MR3: flipping a required bool fact true->false never turns DENY into ALLOW
    candb = [f"state.facts.{k}" for k, v in s["facts"].items() if v["type"] == "bool" and not v.get("optional")]
    ok3 = [c for c in candb if allow_direction_ok(policy, c, UP) and _mentions_path(policy, c)]
    out["MR3"] = {"applicable": bool(ok3), "vars": ok3, "reason": "ok" if ok3 else "no bool prerequisite with provable monotone use"}
    # MR4: advancing now only expires approvals
    ok4 = allow_direction_ok(policy, "state.now", DOWN) and any(_mentions(c, lambda m: m["op"] == "approval_valid") for r in policy["rules"] for c in r["conditions"])
    out["MR4"] = {"applicable": ok4, "reason": "ok" if ok4 else "now is used in windows or not only in approval validity"}
    # MR5: a declared field never referenced
    unused = [f"state.facts.{k}" for k in s["facts"] if not _mentions_path(policy, f"state.facts.{k}")] + [f"action.params.{k}" for k in s["params"] if not _mentions_path(policy, f"action.params.{k}")]
    out["MR5"] = {"applicable": bool(unused), "vars": unused, "reason": "ok" if unused else "every declared field is referenced"}
    # MR6: every where/first/then has a top-level eq(event.kind, lit K) conjunct
    ks, ok6, preds = set(), True, []
    def g(n, p):
        for k in ("where", "first", "then"):
            if k in n and n["op"] in ("sum", "count", "exists", "seq"): preds.append(n[k])
    for r in policy["rules"]:
        for c in r["conditions"]: walk(c, g)
    for pr in preds:
        parts = pr["args"] if pr["op"] == "and" else [pr]
        found = [x for x in parts if x["op"] == "eq" and any(a["op"] == "ref" and a["path"] == "event.kind" for a in x["args"]) and any(a["op"] == "lit" for a in x["args"])]
        if not found: ok6 = False
        for x in found: ks |= {a["value"] for a in x["args"] if a["op"] == "lit"}
    out["MR6"] = {"applicable": ok6 and bool(preds), "kinds": sorted(ks), "reason": "ok" if (ok6 and preds) else "an event predicate lacks a kind conjunct"}
    out["MR7"] = {"applicable": len(policy["rules"]) > 1, "reason": "ok" if len(policy["rules"]) > 1 else "single rule"}
    out["MR8"] = {"applicable": bool(policy["constants"]), "reason": "ok" if policy["constants"] else "no constants"}
    return out

# ------------------------------------------------------------------ follow-up construction
def make_followup(mr: str, info: dict, policy: dict, state: dict, action: dict, rng: random.Random):
    """-> (policy', state', action') or None when the case does not meet the relation's data preconditions."""
    s2, a2, p2 = copy.deepcopy(state), copy.deepcopy(action), policy
    if mr == "MR1":
        rmap = {r: f"rn-{i}" for i, r in enumerate(sorted({a2["resource"]} | {h["resource"] for h in s2["history"]} | {x["resource"] for x in s2["approvals"]} | set(RESOURCES)))}
        smap = {u: f"sn-{i}" for i, u in enumerate(sorted({a2["subject"]} | {x["subject"] for x in s2["approvals"]} | set(SUBJECTS)))}
        a2["resource"], a2["subject"] = rmap[a2["resource"]], smap[a2["subject"]]
        for h in s2["history"]: h["resource"] = rmap[h["resource"]]
        for x in s2["approvals"]: x["resource"], x["subject"] = rmap[x["resource"]], smap[x["subject"]]
    elif mr == "MR2":
        v = rng.choice(info["vars"]); kind, name = v.split(".")[-2], v.split(".")[-1]
        spec = policy["schema"]["params" if v.startswith("action.params.") else "facts"][name]
        tgt = a2["params"] if v.startswith("action.params.") else s2["facts"]
        if name not in tgt: return None
        hi = spec.get("max", 10**12); new = tgt[name] + rng.choice([1, 2, 10, 1000])
        if new > hi: return None
        tgt[name] = new
    elif mr == "MR3":
        v = rng.choice(info["vars"]); name = v.split(".")[-1]
        if s2["facts"].get(name) is not True: return None
        s2["facts"][name] = False
    elif mr == "MR4":
        if any(x["valid_from"] > s2["now"] for x in s2["approvals"]): return None
        s2["now"] += rng.choice([1, 5, 60, 3600])
    elif mr == "MR5":
        v = rng.choice(info["vars"]); name = v.split(".")[-1]; tgt = a2["params"] if v.startswith("action.params.") else s2["facts"]
        spec = policy["schema"]["params" if v.startswith("action.params.") else "facts"][name]
        if spec["type"] == "bool": tgt[name] = not tgt.get(name, False)
        elif spec["type"] == "enum": tgt[name] = rng.choice(spec["values"])
        elif spec["type"] == "int": tgt[name] = rng.randint(spec.get("min", 0), min(spec.get("max", 1000), 1000))
        else: tgt[name] = "x"
    elif mr == "MR6":
        K = set(info["kinds"]); k = "pad-kind"
        if k in K: return None
        pos = rng.randint(0, len(s2["history"]))
        ts = s2["history"][pos - 1]["ts"] if pos > 0 else (s2["history"][0]["ts"] if s2["history"] else s2["now"])
        ev = {"kind": k, "resource": a2["resource"], "ts": ts}
        for fk, fs in policy["schema"]["event_fields"].items(): ev[fk] = fs.get("min", 0) if fs["type"] == "int" else (fs["values"][0] if fs["type"] == "enum" else False if fs["type"] == "bool" else "x")
        s2["history"].insert(pos, ev)
    elif mr == "MR7":
        p2 = reorder_rules(policy)
    elif mr == "MR8":
        p2 = fold_consts(policy)
    else:
        return None
    return p2, s2, a2

def violated(mr: str, d_base: str, d_follow: str) -> bool:
    if RELATION[mr] == "equal": return d_base != d_follow
    return d_base == "DENY" and d_follow == "ALLOW"          # deny_preserved
