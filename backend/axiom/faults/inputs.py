"""Input-side fault behaviours: how a faulty implementation misreads the state or action before applying correct logic."""
from __future__ import annotations
import copy

def approval_until_plus1(state, action):          # end of validity treated as inclusive
    s = copy.deepcopy(state)
    for a in s["approvals"]: a["valid_until"] += 1
    return s, action

def approval_from_plus1(state, action):           # start of validity treated as exclusive
    s = copy.deepcopy(state)
    for a in s["approvals"]: a["valid_from"] += 1
    return s, action

def first_approval_per_kind(state, action):       # only the first approval of each kind is consulted
    s = copy.deepcopy(state); seen = set(); keep = []
    for a in s["approvals"]:
        if a["kind"] in seen: continue
        seen.add(a["kind"]); keep.append(a)
    s["approvals"] = keep
    return s, action

def history_dedupe_ts(state, action):             # events sharing a timestamp are collapsed to the first
    s = copy.deepcopy(state); seen = set(); keep = []
    for h in s["history"]:
        if h["ts"] in seen: continue
        seen.add(h["ts"]); keep.append(h)
    s["history"] = keep
    return s, action

def stale_now(state, action):                     # clock taken from the first recorded event
    s = copy.deepcopy(state)
    if s["history"]: s["now"] = s["history"][0]["ts"]
    return s, action

def amount_1000_to_1001(state, action):           # exact-value defect on the amount parameter
    a = copy.deepcopy(action)
    if a["params"].get("amount") == 1000: a["params"]["amount"] = 1001
    return state, a

def audit_admin_restricted_purpose(state, action):  # restricted audit reads by admins lose their purpose
    a = copy.deepcopy(action)
    f = state["facts"]
    if a["params"].get("purpose") == "audit" and f.get("principal_role") == "admin" and f.get("resource_classification") == "restricted":
        a["params"]["purpose"] = "analytics"
    return state, a

def session_edge_expired(state, action):          # session one second inside the window is treated as expired
    s = copy.deepcopy(state)
    if s["facts"].get("session_started_at") == s["now"] - 3599: s["facts"]["session_started_at"] = s["now"] - 3600
    return s, action

INPUTS = {f.__name__: f for f in (approval_until_plus1, approval_from_plus1, first_approval_per_kind, history_dedupe_ts, stale_now,
                                  amount_1000_to_1001, audit_admin_restricted_purpose, session_edge_expired)}
