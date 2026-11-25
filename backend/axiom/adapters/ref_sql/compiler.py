"""Implementation B: compile the policy to a single SQL statement over an in-memory SQLite database.

Path 3 of 3. History, approvals and the action/state context are loaded as tables per evaluation; windows, aggregates, ordering and approval
validity are expressed relationally. Absence (bottom) is SQL NULL; comparisons are wrapped in COALESCE(..., 0) so a comparison with an
absent operand is false, including <>. Imports nothing from axiom.oracle or axiom.adapters.ref_vm.
"""
from __future__ import annotations

def lit_str(s: str) -> str:
    return "CAST(X'" + s.encode("utf-8").hex() + "' AS TEXT)"

def lit(v) -> str:
    if isinstance(v, bool): return "1" if v else "0"
    if isinstance(v, int): return str(v)
    return lit_str(v)

_CMP = {"eq": "=", "ne": "<>", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}

class SqlCompiler:
    def __init__(self, policy: dict):
        self.p = policy
        self.consts = policy["constants"]
        s = policy["schema"]
        self.params, self.facts = list(s["params"]), list(s["facts"])
        self.event_extra = list(s["event_fields"])
        self.n = 0

    def alias(self, prefix: str) -> str:
        self.n += 1
        return f"{prefix}{self.n}"

    # -------- DDL
    def ddl(self) -> list[str]:
        cols = ["now INTEGER", "atype TEXT", "subject TEXT", "resource TEXT"] + [f'"p_{x}"' for x in self.params] + [f'"f_{x}"' for x in self.facts]
        ev = ["pos INTEGER", "kind TEXT", "resource TEXT", "ts INTEGER"] + [f'"e_{x}"' for x in self.event_extra]
        return [f"CREATE TABLE ctx({', '.join(cols)})", f"CREATE TABLE hist({', '.join(ev)})",
                "CREATE TABLE appr(kind TEXT, subject TEXT, resource TEXT, valid_from INTEGER, valid_until INTEGER, status TEXT)"]

    # -------- expressions
    def ref(self, path: str, ev: str | None) -> str:
        if path == "action.type": return "ctx.atype"
        if path == "action.subject": return "ctx.subject"
        if path == "action.resource": return "ctx.resource"
        if path == "state.now": return "ctx.now"
        if path.startswith("action.params."): return f'ctx."p_{path[14:]}"'
        if path.startswith("state.facts."): return f'ctx."f_{path[12:]}"'
        f = path[6:]                                    # event.<field>
        if f in ("kind", "resource", "ts"): return f"{ev}.{f}"
        return f'{ev}."e_{f}"'

    def x(self, n: dict, ev: str | None) -> str:
        op = n["op"]
        if op == "lit": return lit(n["value"])
        if op == "const": return lit(self.consts[n["name"]])
        if op == "ref": return self.ref(n["path"], ev)
        if op == "present": return f"({self.ref(n['path'], ev)} IS NOT NULL)"
        if op == "add": return "(" + " + ".join(self.x(a, ev) for a in n["args"]) + ")"
        if op == "sub": return f"({self.x(n['args'][0], ev)} - {self.x(n['args'][1], ev)})"
        if op == "neg": return f"(-{self.x(n['args'][0], ev)})"
        if op in _CMP: return f"COALESCE(({self.x(n['args'][0], ev)} {_CMP[op]} {self.x(n['args'][1], ev)}), 0)"
        if op == "and": return "(" + " AND ".join(self.x(a, ev) for a in n["args"]) + ")"
        if op == "or": return "(" + " OR ".join(self.x(a, ev) for a in n["args"]) + ")"
        if op == "not": return f"(NOT {self.x(n['args'][0], ev)})"
        if op in ("sum", "count", "exists"):
            h = self.alias("h")
            where = self.x(n["where"], h)
            if op == "sum":
                col = self.ref("event." + n["field"], h)
                return f"(SELECT COALESCE(SUM({col}), 0) FROM hist {h} WHERE {where})"
            if op == "count": return f"(SELECT COUNT(*) FROM hist {h} WHERE {where})"
            return f"EXISTS(SELECT 1 FROM hist {h} WHERE {where})"
        if op == "seq":
            a, b = self.alias("sa"), self.alias("sb")
            return f"EXISTS(SELECT 1 FROM hist {a}, hist {b} WHERE {a}.pos < {b}.pos AND {self.x(n['first'], a)} AND {self.x(n['then'], b)})"
        if op == "approval_valid":
            a = self.alias("ap")
            conds = [f"{a}.kind = {lit_str(n['kind'])}", f"{a}.status = 'granted'", f"{a}.valid_from <= ctx.now", f"ctx.now < {a}.valid_until"]
            if "subject" in n["bind"]: conds.append(f"{a}.subject = ctx.subject")
            if "resource" in n["bind"]: conds.append(f"{a}.resource = ctx.resource")
            return f"EXISTS(SELECT 1 FROM appr {a} WHERE " + " AND ".join(conds) + ")"
        raise ValueError(f"unknown op {op}")

    def decision_sql(self) -> str:
        parts = {"permit": [], "forbid": []}
        for r in self.p["rules"]:
            body = " AND ".join([f"ctx.atype = {lit_str(r['action'])}"] + [self.x(c, None) for c in r["conditions"]])
            parts[r["effect"]].append(f"({body})")
        forbid = " OR ".join(parts["forbid"]) or "0"
        permit = " OR ".join(parts["permit"]) or "0"
        return f"SELECT CASE WHEN ({forbid}) THEN 2 WHEN ({permit}) THEN 1 ELSE 0 END FROM ctx"
