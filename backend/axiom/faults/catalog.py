"""Seeded-fault catalogue (docs/08_BENCHMARK_SPECIFICATION.md section 2).

A fault is a defective implementation: it applies (a) mutations of the policy logic, and/or (b) a misreading of the input, then evaluates
with a correct engine. Faults are authored from the fault tiers and the policy semantics; they do not use generator code.
"""
from __future__ import annotations
import copy
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Fault:
    id: str
    tier: str                     # T1 | T2 | T3
    policy_id: str
    base: str                     # vm | sql
    description: str
    feature_tags: tuple
    mutations: tuple = ()         # tuples, see apply_mutation
    input_transform: str | None = None

def _nav(policy, rule_id, cond_idx, sub):
    rule = next(r for r in policy["rules"] if r["id"] == rule_id)
    node = rule["conditions"][cond_idx]
    for k in sub: node = node[k]
    return node

def apply_mutation(policy: dict, m: tuple) -> None:
    kind = m[0]
    if kind == "set_op":
        _, rid, ci, sub, op = m; _nav(policy, rid, ci, sub)["op"] = op
    elif kind == "drop_cond":
        _, rid, ci = m; next(r for r in policy["rules"] if r["id"] == rid)["conditions"].pop(ci)
    elif kind == "set_bind":
        _, rid, ci, sub, bind = m; _nav(policy, rid, ci, sub)["bind"] = list(bind)
    elif kind == "add_cond":
        _, rid, node = m; next(r for r in policy["rules"] if r["id"] == rid)["conditions"].append(copy.deepcopy(node))
    elif kind == "swap_seq":
        _, rid, ci = m; n = _nav(policy, rid, ci, []); n["first"], n["then"] = n["then"], n["first"]
    elif kind == "hoist":
        _, rid, ci, sub, idx = m
        parent = _nav(policy, rid, ci, sub[:-1]) if sub else None
        node = _nav(policy, rid, ci, sub); child = node["args"][idx]
        if sub: parent[sub[-1]] = child
        else: next(r for r in policy["rules"] if r["id"] == rid)["conditions"][ci] = child
    elif kind == "set_lit":
        _, rid, ci, sub, value = m; _nav(policy, rid, ci, sub)["value"] = value
    else:
        raise ValueError(kind)

def mutate(policy: dict, fault: Fault) -> dict:
    q = copy.deepcopy(policy)
    for m in fault.mutations: apply_mutation(q, m)
    return q

W = ["args", 0, "where", "args", 1, "args", 0]         # path to the lower window comparison inside count(...)/sum(...) wrappers (see below)
def F(id, tier, pid, desc, tags, mutations=(), inp=None, base="vm"):
    return Fault(id, tier, pid, base, desc, tuple(tags), tuple(mutations), inp)

FAULTS: list[Fault] = [
 # ---------------- transfer-v1
 F("transfer.T1.01", "T1", "transfer-v1", "per-transfer limit exclusive (<= becomes <)", ["numeric"], [("set_op", "R1", 1, [], "lt")]),
 F("transfer.T1.02", "T1", "transfer-v1", "approval always required (or becomes and)", ["boolean", "approval"], [("set_op", "R1", 3, [], "and")], base="sql"),
 F("transfer.T1.03", "T1", "transfer-v1", "recipient verification dropped", ["boolean"], [("drop_cond", "R1", 0)]),
 F("transfer.T1.04", "T1", "transfer-v1", "daily limit exclusive (<= becomes <)", ["numeric", "aggregate"], [("set_op", "R1", 2, [], "lt")], base="sql"),
 F("transfer.T2.01", "T2", "transfer-v1", "24h window includes the edge event (> becomes >=)", ["aggregate", "temporal"], [("set_op", "R1", 2, ["args", 0, "args", 0, "where", "args", 1, "args", 0], "ge")]),
 F("transfer.T2.02", "T2", "transfer-v1", "daily sum counts every event kind", ["aggregate"], [("hoist", "R1", 2, ["args", 0, "args", 0, "where"], 1)], base="sql"),
 F("transfer.T2.03", "T2", "transfer-v1", "approval not bound to subject", ["approval", "binding"], [("set_bind", "R1", 3, ["args", 1], ["resource"])]),
 F("transfer.T2.04", "T2", "transfer-v1", "approval end treated as inclusive", ["approval", "temporal"], [], "approval_until_plus1", base="sql"),
 F("transfer.T3.01", "T3", "transfer-v1", "amount exactly at the limit is rejected", ["numeric"], [], "amount_1000_to_1001"),
 F("transfer.T3.02", "T3", "transfer-v1", "approval start treated as exclusive", ["approval", "temporal"], [], "approval_from_plus1", base="sql"),
 F("transfer.T3.03", "T3", "transfer-v1", "events with equal timestamps collapse to one", ["aggregate", "temporal"], [], "history_dedupe_ts"),
 F("transfer.T3.04", "T3", "transfer-v1", "only the first approval of a kind is consulted", ["approval", "binding"], [], "first_approval_per_kind", base="sql"),
 # ---------------- data-access-v1
 F("data-access.T1.01", "T1", "data-access-v1", "analyst/admin check becomes and", ["boolean"], [("set_op", "R2", 0, [], "and")]),
 F("data-access.T1.02", "T1", "data-access-v1", "session expiry exclusive (<= becomes <)", ["numeric", "temporal"], [("set_op", "F1", 1, [], "lt")], base="sql"),
 F("data-access.T1.03", "T1", "data-access-v1", "purpose requirement dropped for confidential reads", ["boolean"], [("drop_cond", "R3", 2)]),
 F("data-access.T1.04", "T1", "data-access-v1", "restricted purpose check inverted (== audit becomes != audit)", ["boolean"], [("set_op", "R4", 2, [], "ne")], base="sql"),
 F("data-access.T2.01", "T2", "data-access-v1", "confidential approval not bound to resource", ["approval", "binding"], [("set_bind", "R3", 3, [], ["subject"])]),
 F("data-access.T2.02", "T2", "data-access-v1", "export approval also bound to subject", ["approval", "binding"], [("set_bind", "R5", 2, [], ["subject", "resource"])], base="sql"),
 F("data-access.T2.03", "T2", "data-access-v1", "approval end treated as inclusive", ["approval", "temporal"], [], "approval_until_plus1"),
 F("data-access.T2.04", "T2", "data-access-v1", "suspension forbid skipped for public data", ["boolean"],
   [("add_cond", "F3", {"op": "ne", "args": [{"op": "ref", "path": "state.facts.resource_classification"}, {"op": "lit", "value": "public"}]})], base="sql"),
 F("data-access.T3.01", "T3", "data-access-v1", "approval start treated as exclusive", ["approval", "temporal"], [], "approval_from_plus1"),
 F("data-access.T3.02", "T3", "data-access-v1", "only the first approval of a kind is consulted", ["approval", "binding"], [], "first_approval_per_kind", base="sql"),
 F("data-access.T3.03", "T3", "data-access-v1", "audit purpose lost for admin reads of restricted data", ["boolean"], [], "audit_admin_restricted_purpose"),
 F("data-access.T3.04", "T3", "data-access-v1", "session one second inside the window treated as expired", ["numeric", "temporal"], [], "session_edge_expired", base="sql"),
 # ---------------- deploy-v1
 F("deploy.T1.01", "T1", "deploy-v1", "hourly deploy cap off by one (< becomes <=)", ["numeric", "aggregate"], [("set_op", "R1", 1, [], "le")]),
 F("deploy.T1.02", "T1", "deploy-v1", "staging also needs approval (or becomes and)", ["boolean", "approval"], [("set_op", "R1", 2, [], "and")], base="sql"),
 F("deploy.T1.03", "T1", "deploy-v1", "review/build prerequisite dropped", ["ordering"], [("drop_cond", "R1", 0)]),
 F("deploy.T1.04", "T1", "deploy-v1", "change freeze inverted", ["boolean"], [("set_lit", "F1", 0, ["args", 1], False)], base="sql"),
 F("deploy.T2.01", "T2", "deploy-v1", "ordering inverted (build before review accepted)", ["ordering"], [("swap_seq", "R1", 0)]),
 F("deploy.T2.02", "T2", "deploy-v1", "build not required to match the resource", ["ordering", "binding"], [("hoist", "R1", 0, ["then"], 0)], base="sql"),
 F("deploy.T2.03", "T2", "deploy-v1", "production approval not bound to resource", ["approval", "binding"], [("set_bind", "R1", 2, ["args", 1], [])]),
 F("deploy.T2.04", "T2", "deploy-v1", "clock taken from the first recorded event", ["temporal", "aggregate"], [], "stale_now", base="sql"),
 F("deploy.T3.01", "T3", "deploy-v1", "approval end treated as inclusive", ["approval", "temporal"], [], "approval_until_plus1"),
 F("deploy.T3.02", "T3", "deploy-v1", "events with equal timestamps collapse to one", ["ordering", "temporal"], [], "history_dedupe_ts", base="sql"),
 F("deploy.T3.03", "T3", "deploy-v1", "hour window includes the edge event (> becomes >=)", ["aggregate", "temporal"], [("set_op", "R1", 1, ["args", 0, "where", "args", 1, "args", 0], "ge")]),
 F("deploy.T3.04", "T3", "deploy-v1", "only the first approval of a kind is consulted", ["approval", "binding"], [], "first_approval_per_kind", base="sql"),
]
BY_ID = {f.id: f for f in FAULTS}
