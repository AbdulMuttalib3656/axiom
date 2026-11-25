"""Static validation of policies and cases (docs/IR_SPEC.md section 8). No evaluation semantics live here."""
from __future__ import annotations
import json, re
from functools import lru_cache
import jsonschema
from .. import config
from .canonical import canonical_json, checksum
from .models import COMPARE_OPS, IMPLICIT_EVENT_FIELDS, INT_BOUND, ops_used

@lru_cache(maxsize=1)
def _schemas():
    d = config.ROOT / "schemas"
    pol = json.loads((d / "policy_ir.schema.json").read_text(encoding="utf-8"))
    case = json.loads((d / "case.schema.json").read_text(encoding="utf-8"))
    return pol, case

@lru_cache(maxsize=1)
def _policy_validator():
    pol, _ = _schemas()
    return jsonschema.Draft202012Validator(pol)

@lru_cache(maxsize=2)
def _case_validator(which: str):
    _, case = _schemas()
    return jsonschema.Draft202012Validator({"$ref": f"#/$defs/{which}", "$defs": case["$defs"]})

def _fmt_path(parts) -> str:
    out = ""
    for p in parts:
        out += f"[{p}]" if isinstance(p, int) else (("." if out else "") + str(p))
    return out or "$"

def _issue(path, code, message, severity="error") -> dict:
    return {"path": path, "code": code, "message": message[:400], "severity": severity}

def _schema_issues(validator, doc) -> list[dict]:
    out = []
    for e in sorted(validator.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))[:25]:
        msg = e.message
        if e.validator == "oneOf" and e.context:
            msg = "does not match any allowed form"
        out.append(_issue(_fmt_path(e.absolute_path), "schema", msg))
    return out

class _Checker:
    """Static type checker. Types: int, str, bool (value), pred (predicate), litbool (bool literal: both)."""
    def __init__(self, ir: dict):
        self.ir, self.errors, self.nodes = ir, [], 0
        self.consts = ir["constants"]
        s = ir["schema"]
        self.params, self.facts = s["params"], s["facts"]
        self.event_fields = {**IMPLICIT_EVENT_FIELDS, **{k: v["type"] for k, v in s["event_fields"].items()}}
        self.event_enums = {k: v.get("values") for k, v in s["event_fields"].items() if v["type"] == "enum"}
        self.max_depth = 0

    def err(self, path, code, msg): self.errors.append(_issue(path, code, msg))

    @staticmethod
    def _base(t): return "str" if t in ("string", "enum") else t

    def ref_type(self, path_s: str, in_event: bool, where: str):
        """-> (type, optional, enumvalues) or None."""
        if path_s in ("action.type", "action.subject", "action.resource"): return ("str", False, None)
        if path_s == "state.now": return ("int", False, None)
        if path_s.startswith("action.params."):
            f = self.params.get(path_s[len("action.params."):])
            return (self._base(f["type"]), bool(f.get("optional")), f.get("values")) if f else None
        if path_s.startswith("state.facts."):
            f = self.facts.get(path_s[len("state.facts."):])
            return (self._base(f["type"]), bool(f.get("optional")), f.get("values")) if f else None
        if path_s.startswith("event."):
            if not in_event:
                self.err(where, "scope", f"'{path_s}' is only valid inside where/first/then"); return ("int", False, None)
            n = path_s[len("event."):]
            t = self.event_fields.get(n)
            return (self._base(t), False, self.event_enums.get(n)) if t else None
        return None

    def expr(self, n: dict, path: str, in_event: bool, depth: int = 1):
        """-> (type, enumvalues|None, may_be_absent)"""
        self.nodes += 1
        self.max_depth = max(self.max_depth, depth)
        op = n["op"]
        if op == "lit":
            v = n["value"]
            return ("litbool" if isinstance(v, bool) else "int" if isinstance(v, int) else "str", None, False)
        if op == "const":
            if n["name"] not in self.consts: self.err(path, "undefined_const", f"constant '{n['name']}' is not defined"); return ("int", None, False)
            v = self.consts[n["name"]]
            return ("bool" if isinstance(v, bool) else "int" if isinstance(v, int) else "str", None, False)
        if op in ("ref", "present"):
            rt = self.ref_type(n["path"], in_event, path)
            if rt is None:
                self.err(path, "undeclared_ref", f"'{n['path']}' is not declared in the policy schema"); return ("pred" if op == "present" else "int", None, False)
            if op == "present":
                if not (n["path"].startswith("action.params.") or n["path"].startswith("state.facts.")):
                    self.err(path, "bad_present", "present() applies only to params and facts")
                return ("pred", None, False)
            return (rt[0], rt[2], rt[1])
        if op in ("add", "sub", "neg"):
            absent = False
            for i, a in enumerate(n["args"]):
                t, _, ab = self.expr(a, f"{path}.args[{i}]", in_event, depth + 1); absent |= ab
                if t != "int": self.err(f"{path}.args[{i}]", "type", f"'{op}' needs int operands, got {t}")
            return ("int", None, absent)
        if op in COMPARE_OPS:
            ts = [self.expr(a, f"{path}.args[{i}]", in_event, depth + 1) for i, a in enumerate(n["args"])]
            (t1, e1, _), (t2, e2, _) = ts
            norm = lambda t: "bool" if t == "litbool" else t
            if t1 in ("pred",) or t2 in ("pred",): self.err(path, "type", "predicates cannot be compared")
            elif op in ("eq", "ne"):
                if norm(t1) != norm(t2): self.err(path, "type", f"cannot compare {norm(t1)} with {norm(t2)}")
                else:
                    for (te, ev), other in (((t1, e1), n["args"][1]), ((t2, e2), n["args"][0])):
                        pass
                    for ev, other in ((e1, n["args"][1]), (e2, n["args"][0])):
                        if ev and other["op"] == "lit" and isinstance(other["value"], str) and other["value"] not in ev:
                            self.err(path, "enum_value", f"'{other['value']}' is not one of {ev}")
            else:
                if norm(t1) != "int" or norm(t2) != "int": self.err(path, "type", f"'{op}' needs int operands")
            return ("pred", None, False)
        if op in ("and", "or", "not"):
            for i, a in enumerate(n["args"]):
                t, _, _ = self.expr(a, f"{path}.args[{i}]", in_event, depth + 1)
                if t not in ("pred", "litbool"): self.err(f"{path}.args[{i}]", "type", f"'{op}' needs predicates, got {t}")
            return ("pred", None, False)
        if op in ("sum", "count", "exists"):
            t, _, _ = self.expr(n["where"], f"{path}.where", True, depth + 1)
            if t not in ("pred", "litbool"): self.err(f"{path}.where", "type", "where must be a predicate")
            if op == "sum":
                f = n["field"]
                if self.event_fields.get(f) != "int": self.err(path, "bad_field", f"sum field '{f}' must be a declared required int event field")
            return ("int" if op != "exists" else "pred", None, False)
        if op == "seq":
            for k in ("first", "then"):
                t, _, _ = self.expr(n[k], f"{path}.{k}", True, depth + 1)
                if t not in ("pred", "litbool"): self.err(f"{path}.{k}", "type", f"{k} must be a predicate")
            return ("pred", None, False)
        if op == "approval_valid":
            return ("pred", None, False)
        self.err(path, "unknown_op", f"unknown op '{op}'"); return ("int", None, False)

def _shape_precheck(doc, max_nodes: int = 20_000, max_depth: int = 80):
    """Iterative size/depth check on arbitrary JSON before any recursive validator runs (policy-bomb defence)."""
    stack = [(doc, 1)]; n = 0
    while stack:
        x, d = stack.pop(); n += 1
        if n > max_nodes: return "document has too many nodes"
        if d > max_depth: return "document is nested too deeply"
        if isinstance(x, dict): stack.extend((v, d + 1) for v in x.values())
        elif isinstance(x, list): stack.extend((v, d + 1) for v in x)
    return None

def validate_policy(ir) -> dict:
    """-> {valid, errors, warnings, checksum, ops_used, node_count}"""
    res = {"valid": False, "errors": [], "warnings": [], "checksum": None, "ops_used": [], "node_count": None}
    if not isinstance(ir, dict):
        res["errors"] = [_issue("$", "schema", "policy must be a JSON object")]; return res
    bomb = _shape_precheck(ir)
    if bomb:
        res["errors"] = [_issue("$", "limit", bomb)]; return res
    errs = _schema_issues(_policy_validator(), ir)
    if errs:
        res["errors"] = errs; return res
    try:
        size = len(canonical_json(ir).encode("utf-8"))
    except ValueError as e:
        res["errors"] = [_issue("$", "schema", str(e))]; return res
    if size > config.POLICY_LIMITS["max_canonical_bytes"]:
        res["errors"] = [_issue("$", "limit", f"canonical size {size} exceeds {config.POLICY_LIMITS['max_canonical_bytes']} bytes")]; return res
    c = _Checker(ir)
    ids = set()
    for i, r in enumerate(ir["rules"]):
        if r["id"] in ids: c.err(f"rules[{i}].id", "duplicate_rule_id", f"duplicate rule id '{r['id']}'")
        ids.add(r["id"])
        for j, cond in enumerate(r["conditions"]):
            t, _, _ = c.expr(cond, f"rules[{i}].conditions[{j}]", False)
            if t not in ("pred", "litbool"): c.err(f"rules[{i}].conditions[{j}]", "type", f"a condition must be a predicate, got {t}")
    for section in ("params", "facts", "event_fields"):
        for name, f in ir["schema"][section].items():
            if f["type"] == "int" and "min" in f and "max" in f and f["min"] > f["max"]:
                c.err(f"schema.{section}.{name}", "bounds", "min must be <= max")
            if section == "event_fields" and f.get("optional"): c.err(f"schema.event_fields.{name}", "optional_event_field", "event fields are always required")
            if section == "event_fields" and name in IMPLICIT_EVENT_FIELDS: c.err(f"schema.event_fields.{name}", "reserved", "name collides with an implicit event field")
    if c.nodes > config.POLICY_LIMITS["max_nodes"]: c.err("$", "limit", f"{c.nodes} nodes exceeds {config.POLICY_LIMITS['max_nodes']}")
    if c.max_depth > config.POLICY_LIMITS["max_depth"]: c.err("$", "limit", f"depth {c.max_depth} exceeds {config.POLICY_LIMITS['max_depth']}")
    if c.errors:
        res["errors"] = c.errors[:50]; return res
    # warnings: unused schema fields
    refs = set()
    def collect(n, p):
        if n["op"] in ("ref", "present"): refs.add(n["path"])
    from .models import walk
    for r in ir["rules"]:
        for cond in r["conditions"]: walk(cond, collect)
    for name in ir["schema"]["facts"]:
        if f"state.facts.{name}" not in refs: res["warnings"].append(_issue(f"schema.facts.{name}", "unused", "fact is declared but never referenced", "warning"))
    for name in ir["schema"]["params"]:
        if f"action.params.{name}" not in refs: res["warnings"].append(_issue(f"schema.params.{name}", "unused", "param is declared but never referenced", "warning"))
    res.update(valid=True, checksum=checksum(ir), ops_used=ops_used(ir), node_count=c.nodes)
    return res

# ----------------------------------------------------------------------------------- cases
def validate_case(policy: dict, state, action) -> list[dict]:
    """Structural + schema-typed validation of a state/action pair for a policy. Returns a list of issues (empty = valid)."""
    issues: list[dict] = []
    issues += [dict(i, path="state" + ("" if i["path"] == "$" else "." + i["path"])) for i in _schema_issues(_case_validator("state"), state)]
    issues += [dict(i, path="action" + ("" if i["path"] == "$" else "." + i["path"])) for i in _schema_issues(_case_validator("action"), action)]
    if issues:
        return issues
    s = policy["schema"]
    def check_fields(values: dict, spec: dict, prefix: str, require=True):
        for name, f in spec.items():
            if name not in values:
                if require and not f.get("optional"): issues.append(_issue(f"{prefix}.{name}", "missing", "required field is missing"))
                continue
            _check_value(values[name], f, f"{prefix}.{name}", issues)
        for name in values:
            if name not in spec: issues.append(_issue(f"{prefix}.{name}", "undeclared", "field is not declared in the policy schema"))
    check_fields(state["facts"], s["facts"], "state.facts")
    check_fields(action["params"], s["params"], "action.params")
    evspec = {**{k: {"type": v} for k, v in IMPLICIT_EVENT_FIELDS.items()}, **s["event_fields"]}
    last = None
    for i, ev in enumerate(state["history"]):
        check_fields(ev, evspec, f"state.history[{i}]")
        ts = ev.get("ts")
        if isinstance(ts, int) and not isinstance(ts, bool):
            if last is not None and ts < last: issues.append(_issue(f"state.history[{i}].ts", "order", "history timestamps must be non-decreasing"))
            if ts > state["now"]: issues.append(_issue(f"state.history[{i}].ts", "future", "event timestamp is after state.now"))
            last = ts
    return issues

def _check_value(v, f: dict, path: str, issues: list):
    t = f["type"]
    if t == "int":
        if isinstance(v, bool) or not isinstance(v, int): issues.append(_issue(path, "type", "expected integer")); return
        if abs(v) > INT_BOUND: issues.append(_issue(path, "bounds", "outside +/-10^12"))
        if "min" in f and v < f["min"]: issues.append(_issue(path, "bounds", f"below minimum {f['min']}"))
        if "max" in f and v > f["max"]: issues.append(_issue(path, "bounds", f"above maximum {f['max']}"))
    elif t == "bool":
        if not isinstance(v, bool): issues.append(_issue(path, "type", "expected boolean"))
    elif t in ("string", "enum"):
        if not isinstance(v, str): issues.append(_issue(path, "type", "expected string")); return
        if t == "enum" and v not in f["values"]: issues.append(_issue(path, "enum", f"must be one of {f['values']}"))
        if t == "string" and len(v) > f.get("max_length", 128): issues.append(_issue(path, "length", "too long"))
