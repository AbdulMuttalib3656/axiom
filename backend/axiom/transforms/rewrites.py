"""Semantics-preserving rewrites of the policy IR (equivalent variants, docs/INDEPENDENCE.md section 5).

Each transform has a justification; all are exercised by exhaustive small-domain agreement tests.
This package imports nothing from the oracle, the adapters or the fault library.
"""
from __future__ import annotations
import copy

def _map(node: dict, fn):
    """Bottom-up rewrite of an expression tree."""
    n = dict(node)
    if "args" in n: n["args"] = [_map(a, fn) for a in n["args"]]
    for k in ("where", "first", "then"):
        if k in n: n[k] = _map(n[k], fn)
    return fn(n)

def reorder_rules(p):            # permit/forbid combination is order independent (IR_SPEC section 7)
    q = copy.deepcopy(p); q["rules"].reverse(); return q

def reorder_conditions(p):       # conditions form a conjunction
    q = copy.deepcopy(p)
    for r in q["rules"]: r["conditions"].reverse()
    return q

def reorder_args(p):             # and/or are commutative; evaluation is total (no side effects)
    def f(n):
        if n["op"] in ("and", "or", "add"): n["args"] = list(reversed(n["args"]))
        return n
    return _rewrite(p, f)

def fold_consts(p):              # const -> literal of the same value
    def f(n):
        return {"op": "lit", "value": p["constants"][n["name"]]} if n["op"] == "const" else n
    return _rewrite(p, f)

def le_to_lt_plus1(p):           # a <= b  <=>  a < b + 1 over integers; absence propagates identically (add yields absent, comparison false)
    def f(n):
        if n["op"] == "le": return {"op": "lt", "args": [n["args"][0], {"op": "add", "args": [n["args"][1], {"op": "lit", "value": 1}]}]}
        return n
    return _rewrite(p, f)

def swap_ge_gt(p):               # a >= b <=> b <= a ; a > b <=> b < a
    def f(n):
        if n["op"] == "ge": return {"op": "le", "args": [n["args"][1], n["args"][0]]}
        if n["op"] == "gt": return {"op": "lt", "args": [n["args"][1], n["args"][0]]}
        return n
    return _rewrite(p, f)

def or_to_demorgan(p):           # or(a,b) <=> not(and(not a, not b)); predicates are two-valued
    def f(n):
        if n["op"] == "or": return {"op": "not", "args": [{"op": "and", "args": [{"op": "not", "args": [a]} for a in n["args"]]}]}
        return n
    return _rewrite(p, f)

def double_negate_conditions(p): # not(not(c)) <=> c
    q = copy.deepcopy(p)
    for r in q["rules"]: r["conditions"] = [{"op": "not", "args": [{"op": "not", "args": [c]}]} for c in r["conditions"]]
    return q

def _rewrite(p, fn):
    q = copy.deepcopy(p)
    for r in q["rules"]: r["conditions"] = [_map(c, fn) for c in r["conditions"]]
    return q

TRANSFORMS = {t.__name__: t for t in (reorder_rules, reorder_conditions, reorder_args, fold_consts, le_to_lt_plus1, swap_ge_gt, or_to_demorgan, double_negate_conditions)}

def apply(policy: dict, names: list[str]) -> dict:
    for n in names: policy = TRANSFORMS[n](policy)
    return policy

# generic equivalent variants: (id, engine, transforms)
VARIANTS = [
    ("v1_reorder", "vm", ["reorder_rules", "reorder_conditions"]),
    ("v2_fold_args", "sql", ["fold_consts", "reorder_args"]),
    ("v3_lt_plus1", "vm", ["le_to_lt_plus1", "swap_ge_gt"]),
    ("v4_demorgan", "sql", ["or_to_demorgan", "double_negate_conditions"]),
    ("v5_combined", "vm", ["fold_consts", "le_to_lt_plus1", "or_to_demorgan", "reorder_conditions", "reorder_rules"]),
    ("v6_swap_reorder", "sql", ["swap_ge_gt", "reorder_rules", "reorder_args"]),
]
