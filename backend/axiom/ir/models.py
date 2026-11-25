"""Shared IR constants and tiny helpers (data only; no evaluation semantics)."""
from __future__ import annotations

ALLOW, DENY, ERROR = "ALLOW", "DENY", "ERROR"
INT_BOUND = 10**12
COMPARE_OPS = {"eq", "ne", "lt", "le", "gt", "ge"}
IMPLICIT_EVENT_FIELDS = {"kind": "string", "resource": "string", "ts": "int"}

def walk(node, fn, path=()):
    """Depth-first walk over an expression tree calling fn(node, path)."""
    if not isinstance(node, dict):
        return
    fn(node, path)
    for k in ("args",):
        for i, a in enumerate(node.get(k, [])):
            walk(a, fn, path + (k, i))
    for k in ("where", "first", "then"):
        if k in node:
            walk(node[k], fn, path + (k,))

def ops_used(policy: dict) -> list[str]:
    used: set[str] = set()
    for r in policy.get("rules", []):
        for c in r.get("conditions", []):
            walk(c, lambda n, p: used.add(n["op"]))
    return sorted(used)
