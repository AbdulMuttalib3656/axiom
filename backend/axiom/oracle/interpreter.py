"""Independent canonical oracle: a direct recursive tree interpreter of docs/IR_SPEC.md.

Path 1 of 3 (docs/INDEPENDENCE.md). It imports nothing from axiom.adapters and shares no evaluation helper with them.
"""
from __future__ import annotations
from typing import Any

class _Absent:
    __slots__ = ()
    def __repr__(self): return "ABSENT"
ABSENT = _Absent()

class Oracle:
    """evaluate(policy, state, action) -> 'ALLOW' | 'DENY'; evaluate_with_trace additionally returns the OracleTrace."""

    def evaluate(self, policy: dict, state: dict, action: dict) -> str:
        return self._decide(policy, state, action, None)

    def evaluate_with_trace(self, policy: dict, state: dict, action: dict) -> tuple[str, dict]:
        trace = {"decision": "DENY", "applicable_rules": [], "conditions": []}
        d = self._decide(policy, state, action, trace)
        trace["decision"] = d
        return d, trace

    # ------------------------------------------------------------------------------------------
    def _decide(self, policy, state, action, trace):
        ctx = (policy["constants"], state, action)
        any_forbid = any_permit = False
        for rule in policy["rules"]:
            if rule["action"] != action["type"]:
                continue
            if trace is None:
                applies = all(self._ev(c, ctx, None) for c in rule["conditions"])
            else:
                vals = [bool(self._ev(c, ctx, None)) for c in rule["conditions"]]
                for i, v in enumerate(vals):
                    trace["conditions"].append({"rule_id": rule["id"], "index": i, "value": v})
                applies = all(vals)
                if applies:
                    trace["applicable_rules"].append({"rule_id": rule["id"], "effect": rule["effect"]})
            if applies:
                if rule["effect"] == "forbid":
                    any_forbid = True
                    if trace is None:
                        return "DENY"
                else:
                    any_permit = True
        if any_forbid:
            return "DENY"
        return "ALLOW" if any_permit else "DENY"

    def _lookup(self, path: str, ctx, ev):
        consts, state, action = ctx
        head, _, rest = path.partition(".")
        if head == "event":
            return ev[rest]
        if head == "action":
            if rest.startswith("params."):
                return action["params"].get(rest[7:], ABSENT)
            return action[rest]
        if rest == "now":
            return state["now"]
        return state["facts"].get(rest[6:], ABSENT)       # state.facts.<name>

    def _ev(self, n: dict, ctx, ev) -> Any:
        op = n["op"]
        if op == "lit":
            return n["value"]
        if op == "const":
            return ctx[0][n["name"]]
        if op == "ref":
            return self._lookup(n["path"], ctx, ev)
        if op == "present":
            return self._lookup(n["path"], ctx, ev) is not ABSENT
        if op == "add":
            vals = [self._ev(a, ctx, ev) for a in n["args"]]
            return ABSENT if any(v is ABSENT for v in vals) else sum(vals)
        if op == "sub":
            a, b = (self._ev(x, ctx, ev) for x in n["args"])
            return ABSENT if a is ABSENT or b is ABSENT else a - b
        if op == "neg":
            a = self._ev(n["args"][0], ctx, ev)
            return ABSENT if a is ABSENT else -a
        if op in ("eq", "ne", "lt", "le", "gt", "ge"):
            a = self._ev(n["args"][0], ctx, ev); b = self._ev(n["args"][1], ctx, ev)
            if a is ABSENT or b is ABSENT:
                return False
            if op == "eq": return a == b
            if op == "ne": return a != b
            if op == "lt": return a < b
            if op == "le": return a <= b
            if op == "gt": return a > b
            return a >= b
        if op == "and":
            return all(self._ev(a, ctx, ev) for a in n["args"])
        if op == "or":
            return any(self._ev(a, ctx, ev) for a in n["args"])
        if op == "not":
            return not self._ev(n["args"][0], ctx, ev)
        history = ctx[1]["history"]
        if op == "sum":
            f, w = n["field"], n["where"]
            return sum(h[f] for h in history if self._ev(w, ctx, h))
        if op == "count":
            w = n["where"]
            return sum(1 for h in history if self._ev(w, ctx, h))
        if op == "exists":
            w = n["where"]
            return any(self._ev(w, ctx, h) for h in history)
        if op == "seq":
            first, then = n["first"], n["then"]
            for i, a in enumerate(history):
                if self._ev(first, ctx, a):
                    for b in history[i + 1:]:
                        if self._ev(then, ctx, b):
                            return True
            return False
        if op == "approval_valid":
            _, state, action = ctx
            now = state["now"]; bind = n["bind"]
            for a in state["approvals"]:
                if (a["kind"] == n["kind"] and a["status"] == "granted" and a["valid_from"] <= now < a["valid_until"]
                        and ("subject" not in bind or a["subject"] == action["subject"])
                        and ("resource" not in bind or a["resource"] == action["resource"])):
                    return True
            return False
        raise ValueError(f"unknown op {op}")
