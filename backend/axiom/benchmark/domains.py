"""Finite small domains for exhaustive enumeration (fault admission and equivalent-variant verification), docs/INDEPENDENCE.md section 5."""
from __future__ import annotations
import itertools
from typing import Iterator

def _lists(items: list, max_len: int = 2) -> list[list]:
    out = [[]]
    for n in range(1, max_len + 1): out += [list(p) for p in itertools.permutations(items, n)]
    return out

def _appr(kind, subject, resource, vf, vu, status="granted"):
    return {"kind": kind, "subject": subject, "resource": resource, "valid_from": vf, "valid_until": vu, "status": status}

def transfer() -> Iterator[tuple[dict, dict]]:
    N = 1_000_000
    ev = [{"kind": k, "resource": "acct-1", "ts": ts, "amount": 4500} for k in ("transfer", "refund") for ts in (N - 86400, N - 86399, N)] + [{"kind": "transfer", "resource": "acct-1", "ts": N - 100, "amount": 500}]
    hist = [[]] + [[e] for e in ev] + [[a, b] for a in ev for b in ev if a["ts"] <= b["ts"]]
    appr = _lists([_appr("transfer_high_value", "alice", "acct-1", N - 1000, N + 1), _appr("transfer_high_value", "alice", "acct-1", N - 1000, N),
                   _appr("transfer_high_value", "mallory", "acct-1", N - 1000, N + 1), _appr("transfer_high_value", "alice", "acct-2", N - 1000, N + 1),
                   _appr("transfer_high_value", "alice", "acct-1", N, N + 10)])
    for amount, ver, frz, risk, h, ap in itertools.product((0, 500, 501, 1000, 1001), (True, False), (False, True), (None, 80), hist, appr):
        facts = {"recipient_verified": ver, "account_frozen": frz}
        if risk is not None: facts["risk_score"] = risk
        yield ({"now": N, "facts": facts, "history": h, "approvals": ap}, {"type": "transfer", "subject": "alice", "resource": "acct-1", "params": {"amount": amount}})

def data_access() -> Iterator[tuple[dict, dict]]:
    N = 1_000_000
    appr = _lists([_appr("data_access", "dana", "ds-1", N - 1000, N + 1), _appr("restricted_access", "dana", "ds-1", N - 1000, N + 1), _appr("data_export", "eve", "ds-1", N - 1000, N + 1),
                   _appr("data_access", "dana", "ds-2", N - 1000, N + 1), _appr("data_access", "dana", "ds-1", N - 1000, N), _appr("data_access", "dana", "ds-1", N, N + 10)])
    for role, klass, off, susp, purpose, act, ap in itertools.product(("viewer", "analyst", "admin"), ("public", "internal", "confidential", "restricted"), (60, 3599, 3600), (False, True),
                                                                         ("none", "support", "analytics", "audit"), ("read_data", "export_data"), appr):
        yield ({"now": N, "facts": {"principal_role": role, "resource_classification": klass, "session_started_at": N - off, "account_suspended": susp}, "history": [], "approvals": ap},
               {"type": act, "subject": "dana", "resource": "ds-1", "params": {"purpose": purpose}})

def deploy() -> Iterator[tuple[dict, dict]]:
    N = 2_000_000; edge, mid, late = N - 3600, N - 1000, N - 100
    ev = lambda k, r, t: {"kind": k, "resource": r, "ts": t}
    prefixes = [[], [ev("review", "svc-a", mid), ev("build", "svc-a", mid + 10)], [ev("build", "svc-a", mid), ev("review", "svc-a", mid + 10)],
                [ev("review", "svc-b", mid), ev("build", "svc-a", mid + 10)], [ev("review", "svc-a", mid), ev("build", "svc-a", mid)],
                [ev("review", "svc-a", mid), ev("build", "svc-b", mid + 10)]]
    hist = [[ev("deploy", "svc-a", edge)] * e + p + [ev("deploy", "svc-a", late)] * l for e in (0, 1) for p in prefixes for l in range(4)]
    appr = _lists([_appr("prod_release", "carol", "svc-a", N - 5000, N + 1), _appr("prod_release", "carol", "svc-b", N - 5000, N + 1), _appr("prod_release", "bob", "svc-a", N - 5000, N),
                   _appr("prod_release", "bob", "svc-a", N - 5000, N + 1), _appr("prod_release", "bob", "svc-a", N, N + 10)])
    for env, frz, h, ap in itertools.product(("staging", "prod"), (False, True), hist, appr):
        yield ({"now": N, "facts": {"change_freeze": frz}, "history": h, "approvals": ap}, {"type": "deploy", "subject": "bob", "resource": "svc-a", "params": {"target_env": env}})

DOMAINS = {"transfer-v1": transfer, "data-access-v1": data_access, "deploy-v1": deploy}

def size(policy_id: str) -> int:
    return sum(1 for _ in DOMAINS[policy_id]())
