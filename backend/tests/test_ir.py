import copy, json
import pytest
from axiom.ir.canonical import canonical_json, checksum
from axiom.ir.validate import validate_policy, validate_case
from conftest import load_policy

POLICIES = ["transfer-v1", "data-access-v1", "deploy-v1", "absence-v1", "read-small-v1"]
GOLDEN = {  # frozen checksums of the shipped example policies (canonical form, docs/IR_SPEC.md section 9)
}

@pytest.mark.parametrize("pid", POLICIES)
def test_examples_validate(pid):
    r = validate_policy(load_policy(pid))
    assert r["valid"], r["errors"]
    assert len(r["checksum"]) == 64

@pytest.mark.parametrize("pid", POLICIES)
def test_canonical_roundtrip_and_stability(pid):
    p = load_policy(pid)
    c1 = canonical_json(p)
    assert canonical_json(json.loads(c1)) == c1
    shuffled = json.loads(json.dumps(p, sort_keys=False)); assert checksum(shuffled) == checksum(p)
    assert checksum(p) == checksum(json.loads(c1))

def test_checksum_changes_with_content():
    p = load_policy("transfer-v1"); q = copy.deepcopy(p); q["constants"]["daily_limit"] += 1
    assert checksum(p) != checksum(q)

def mut(fn):
    p = load_policy("transfer-v1"); fn(p); return p

BAD = {
 "not an object": lambda p: None,
 "missing rules": lambda p: p.pop("rules"),
 "wrong ir_version": lambda p: p.update(ir_version="2.0"),
 "bad policy_id": lambda p: p.update(policy_id="Bad Id!"),
 "unknown op": lambda p: p["rules"][0]["conditions"][0].update(op="xor"),
 "undefined constant": lambda p: p["rules"][0]["conditions"][1]["args"].__setitem__(1, {"op": "const", "name": "nope"}),
 "undeclared fact": lambda p: p["rules"][0]["conditions"][0]["args"][0].update(path="state.facts.nope"),
 "event ref outside scope": lambda p: p["rules"][0]["conditions"][0]["args"].__setitem__(0, {"op": "ref", "path": "event.ts"}),
 "int compared with string": lambda p: p["rules"][0]["conditions"][1]["args"].__setitem__(1, {"op": "lit", "value": "x"}),
 "bool used as int": lambda p: p["rules"][0]["conditions"][1]["args"].__setitem__(0, {"op": "ref", "path": "state.facts.account_frozen"}),
 "non-predicate condition": lambda p: p["rules"][0]["conditions"].append({"op": "lit", "value": 5}),
 "bare bool ref as predicate": lambda p: p["rules"][0]["conditions"].append({"op": "ref", "path": "state.facts.account_frozen"}),
 "duplicate rule id": lambda p: p["rules"][1].update(id="R1"),
 "sum over non-int field": lambda p: p["rules"][0]["conditions"][2]["args"][0]["args"][0].update(field="kind"),
 "empty conditions": lambda p: p["rules"][0].update(conditions=[]),
 "min greater than max": lambda p: p["schema"]["params"]["amount"].update(min=10, max=1),
 "optional event field": lambda p: p["schema"]["event_fields"]["amount"].update(optional=True),
 "reserved event field": lambda p: p["schema"]["event_fields"].update(kind={"type": "string"}),
 "int literal out of range": lambda p: p["constants"].update(big=10**13),
 "extra top-level field": lambda p: p.update(extra=1),
 "present on event field": lambda p: p["rules"][0]["conditions"].append({"op": "present", "path": "state.now"}),
 "bad bind value": lambda p: p["rules"][0]["conditions"][3]["args"][1].update(bind=["owner"]),
}

@pytest.mark.parametrize("name", list(BAD))
def test_invalid_policies_rejected(name):
    if name == "not an object":
        assert not validate_policy([1, 2])["valid"]; return
    p = mut(BAD[name]); r = validate_policy(p)
    assert not r["valid"] and r["errors"], name
    assert all("path" in e and "message" in e for e in r["errors"])

def test_node_and_depth_limits():
    p = load_policy("read-small-v1"); node = {"op": "lit", "value": True}
    for _ in range(40): node = {"op": "not", "args": [node]}
    p["rules"][0]["conditions"] = [node]
    r = validate_policy(p); assert not r["valid"] and any(e["code"] == "limit" for e in r["errors"])

def test_oversized_policy_rejected():
    p = load_policy("read-small-v1"); p["description"] = "x" * 2000
    p["constants"].update({f"c{i}": "y" * 120 for i in range(60)})
    assert validate_policy(p)["valid"]   # within limits
    p["rules"] = [dict(p["rules"][0], id=f"R{i}") for i in range(51)]
    assert not validate_policy(p)["valid"]

def test_warnings_unused_field():
    p = load_policy("read-small-v1"); p["schema"]["facts"]["extra"] = {"type": "bool"}
    r = validate_policy(p); assert r["valid"] and any(w["code"] == "unused" for w in r["warnings"])

def test_enum_literal_must_be_declared():
    p = load_policy("deploy-v1"); p["rules"][0]["conditions"][2]["args"][0]["args"][1]["value"] = "qa"
    r = validate_policy(p); assert not r["valid"] and any(e["code"] == "enum_value" for e in r["errors"])

def case(pid="transfer-v1"):
    from conftest import ROOT
    d = json.loads((ROOT / "conformance" / f"{pid}.vectors.json").read_text()); return load_policy(pid), d["vectors"][0]

def test_case_validation_accepts_vectors(vectors):
    for _, pol, v in vectors: assert validate_case(pol, v["state"], v["action"]) == [], v["id"]

@pytest.mark.parametrize("edit,code", [
    (lambda s, a: s["facts"].pop("recipient_verified"), "missing"),
    (lambda s, a: s["facts"].update(bogus=1), "undeclared"),
    (lambda s, a: a["params"].update(amount=-1), "bounds"),
    (lambda s, a: a["params"].update(amount="1"), "type"),
    (lambda s, a: s["history"].append({"kind": "transfer", "resource": "r", "ts": s["now"] + 5, "amount": 1}), "future"),
    (lambda s, a: s["history"].extend([{"kind": "t", "resource": "r", "ts": 5, "amount": 1}, {"kind": "t", "resource": "r", "ts": 4, "amount": 1}]), "order"),
    (lambda s, a: s["history"].append({"kind": "t", "resource": "r", "ts": 1}), "missing"),
])
def test_case_validation_rejects(edit, code):
    pol, v = case(); s, a = copy.deepcopy(v["state"]), copy.deepcopy(v["action"]); edit(s, a)
    issues = validate_case(pol, s, a); assert issues and any(code in i["code"] for i in issues), issues
