"""Witness minimizer (docs/MINIMIZER_SPEC.md): domain-aware delta debugging that preserves validity and the divergence predicate."""
from __future__ import annotations
import copy, math, time
from ..ir.validate import validate_case, validate_policy
from ..ir.canonical import checksum

class _Budget(Exception): ...

def ddmin(items: list, test) -> list:
    """Zeller & Hildebrandt ddmin over a list, followed by single-element removal (1-minimal w.r.t. removal)."""
    if items and test([]): return []
    n = 2
    while len(items) >= 2:
        size = math.ceil(len(items) / n)
        chunks = [items[i:i + size] for i in range(0, len(items), size)]
        reduced = False
        for i in range(len(chunks)):
            comp = [x for j, c in enumerate(chunks) if j != i for x in c]
            if test(comp): items, n, reduced = comp, max(n - 1, 2), True; break
        if not reduced:
            if n >= len(items): break
            n = min(len(items), n * 2)
    changed = True
    while changed:
        changed = False
        for i in range(len(items)):
            cand = items[:i] + items[i + 1:]
            if test(cand): items, changed = cand, True; break
    return items

def case_size(state: dict, action: dict) -> dict:
    c = {"facts": len(state["facts"]), "params": len(action["params"]), "events": len(state["history"]), "approvals": len(state["approvals"])}
    c["size"] = c["facts"] + c["params"] + 2 * c["events"] + 2 * c["approvals"]
    return c

def _flat(prefix, v, out):
    if isinstance(v, dict):
        for k in v: _flat(f"{prefix}.{k}" if prefix else k, v[k], out)
    elif isinstance(v, list):
        for i, x in enumerate(v): _flat(f"{prefix}[{i}]", x, out)
    else: out[prefix] = v

class Minimizer:
    def __init__(self, policy: dict, oracle_eval, adapter_eval, orig_dir: tuple[str, str], strict: bool = True, max_evals: int = 2000, max_seconds: float = 10.0):
        self.policy, self.oracle_eval, self.adapter_eval = policy, oracle_eval, adapter_eval
        self.orig_dir, self.strict, self.max_evals, self.max_seconds = orig_dir, strict, max_evals, max_seconds
        self.evals, self.t0 = 0, time.monotonic()

    # ------------------------------------------------------------------ predicate
    def P(self, state, action, policy=None) -> bool:
        if self.evals >= self.max_evals or time.monotonic() - self.t0 > self.max_seconds: raise _Budget()
        policy = policy or self.policy
        self.evals += 1
        o = self.oracle_eval(policy, state, action)
        a = self.adapter_eval(policy, state, action)
        if o not in ("ALLOW", "DENY") or a not in ("ALLOW", "DENY") or o == a: return False
        return (not self.strict) or (o, a) == self.orig_dir

    def _valid(self, state, action, policy=None) -> bool:
        return not validate_case(policy or self.policy, state, action)

    # ------------------------------------------------------------------ passes
    def run(self, state: dict, action: dict, policy_shrink: bool = False) -> dict:
        state, action = copy.deepcopy(state), copy.deepcopy(action)
        size_before = case_size(state, action)
        orig_state, orig_action = copy.deepcopy(state), copy.deepcopy(action)
        hist = list(enumerate(state["history"])); appr = list(enumerate(state["approvals"]))
        exhausted, min_policy = False, None
        try:
            if not self.P(state, action): raise ValueError("input case does not satisfy the divergence predicate")
            while True:
                before = (len(hist), len(appr), repr(state["facts"]), repr(action["params"]))
                hist = self._pass_list(hist, lambda h: self._with(state, action, hist=h), state, action)
                state["history"] = [x for _, x in hist]
                appr = self._pass_list(appr, lambda a: self._with(state, action, appr=a), state, action)
                state["approvals"] = [x for _, x in appr]
                self._pass_optionals(state, action)
                self._pass_canonical(state, action)
                self._pass_numeric(state, action)
                after = (len(hist), len(appr), repr(state["facts"]), repr(action["params"]))
                if after == before: break
            self._pass_identifiers(state, action)
            if policy_shrink: min_policy = self._pass_policy(state, action)
        except _Budget:
            exhausted = True
        except ValueError:
            raise
        size_after = case_size(state, action)
        changes = self._diff(orig_state, orig_action, state, action, [i for i, _ in hist], [i for i, _ in appr])
        return {"state": state, "action": action, "policy": min_policy, "changes": changes, "size_before": size_before, "size_after": size_after,
                "evals_used": self.evals, "wall_ms": int((time.monotonic() - self.t0) * 1000), "minimality": "budget_exhausted" if exhausted else "one_minimal"}

    def _with(self, state, action, hist=None, appr=None):
        s = copy.deepcopy(state)
        if hist is not None: s["history"] = [x for _, x in hist]
        if appr is not None: s["approvals"] = [x for _, x in appr]
        return s

    def _pass_list(self, items, mk, state, action):
        return ddmin(items, lambda cand: self.P(mk(cand), action))

    def _pass_optionals(self, state, action):
        for section, spec_name, target in (("facts", "facts", state["facts"]), ("params", "params", action["params"])):
            for k in list(target):
                if self.policy["schema"][spec_name][k].get("optional"):
                    v = target.pop(k)
                    try:
                        ok = self.P(state, action)
                    except BaseException:
                        target[k] = v
                        raise
                    if not ok: target[k] = v

    def _try_set(self, container, key, new, state, action) -> bool:
        old = container[key]
        if old == new:
            return False
        container[key] = new
        try:
            ok = self._valid(state, action) and self.P(state, action)
        except BaseException:                       # includes the budget signal: never leave an unverified candidate in place
            container[key] = old
            raise
        if not ok:
            container[key] = old
        return ok

    def _pass_canonical(self, state, action):
        s = self.policy["schema"]
        for target, spec in ((state["facts"], s["facts"]), (action["params"], s["params"])):
            for k in list(target):
                f = spec[k]; t = f["type"]
                if t == "bool": cands = [False]
                elif t == "enum": cands = [f["values"][0]]
                elif t == "string": cands = [""]
                else: cands = [min(max(0, f.get("min", 0)), f.get("max", 0))]
                for c in cands: self._try_set(target, k, c, state, action)

    def _int_locations(self, state, action):
        locs = []
        for k, v in state["facts"].items():
            if isinstance(v, int) and not isinstance(v, bool): locs.append((state["facts"], k))
        for k, v in action["params"].items():
            if isinstance(v, int) and not isinstance(v, bool): locs.append((action["params"], k))
        for h in state["history"]:
            for k, v in h.items():
                if isinstance(v, int) and not isinstance(v, bool) and k != "ts": locs.append((h, k))
        return locs

    def _pass_numeric(self, state, action):
        """Shrink each integer toward 0 or a policy constant: try anchors directly, then bisect toward 0 (every accepted value satisfies the predicate)."""
        anchors = {0}
        for v in self.policy["constants"].values():
            if isinstance(v, int) and not isinstance(v, bool): anchors |= {v - 1, v, v + 1}
        for c, k in self._int_locations(state, action):
            x = c[k]
            for t in sorted((a for a in anchors if abs(a) < abs(x)), key=abs):
                if self._try_set(c, k, t, state, action): break
            else:
                good, bad = c[k], 0
                while abs(good - bad) > 1:
                    mid = (good + bad) // 2 if (good + bad) >= 0 else -((-(good + bad)) // 2)
                    if mid in (good, bad): break
                    if self._try_set(c, k, mid, state, action): good = mid
                    else: bad = mid

    def _pass_identifiers(self, state, action):
        from ..generate.metamorphic import applicable
        if not applicable(self.policy)["MR1"]["applicable"]: return
        rn = {}; sn = {}
        for r in [action["resource"]] + [h["resource"] for h in state["history"]] + [a["resource"] for a in state["approvals"]]: rn.setdefault(r, f"r{len(rn) + 1}")
        for u in [action["subject"]] + [a["subject"] for a in state["approvals"]]: sn.setdefault(u, f"s{len(sn) + 1}")
        s2, a2 = copy.deepcopy(state), copy.deepcopy(action)
        a2["resource"], a2["subject"] = rn[a2["resource"]], sn[a2["subject"]]
        for h in s2["history"]: h["resource"] = rn[h["resource"]]
        for a in s2["approvals"]: a["resource"], a["subject"] = rn[a["resource"]], sn[a["subject"]]
        if (s2, a2) != (state, action) and self._valid(s2, a2) and self.P(s2, a2):
            state.clear(); state.update(s2); action.clear(); action.update(a2)

    def _pass_policy(self, state, action):
        pol = copy.deepcopy(self.policy)
        def ok(p): return validate_policy(p)["valid"] and self.P(state, action, p)
        for rid in [r["id"] for r in pol["rules"]]:
            if len(pol["rules"]) == 1: break
            cand = copy.deepcopy(pol); cand["rules"] = [r for r in cand["rules"] if r["id"] != rid]
            if ok(cand): pol = cand
        for rid in [r["id"] for r in pol["rules"]]:
            i = 0
            while True:
                cur = next((x for x in pol["rules"] if x["id"] == rid), None)
                if cur is None or i >= len(cur["conditions"]) or len(cur["conditions"]) <= 1: break
                cand = copy.deepcopy(pol); next(x for x in cand["rules"] if x["id"] == rid)["conditions"].pop(i)
                if ok(cand): pol = cand
                else: i += 1
        return pol if pol != self.policy else None

    def _diff(self, s0, a0, s1, a1, kept_hist, kept_appr) -> list[dict]:
        out = []
        def add(path, kind, b, a): out.append({"path": path, "kind": kind, "before": b, "after": a})
        for sect, d0, d1 in (("state.facts", s0["facts"], s1["facts"]), ("action.params", a0["params"], a1["params"])):
            for k, v in d0.items():
                if k not in d1: add(f"{sect}.{k}", "removed", v, None)
                elif d1[k] != v: add(f"{sect}.{k}", "changed", v, d1[k])
        for p in ("subject", "resource"):
            if a0[p] != a1[p]: add(f"action.{p}", "renamed", a0[p], a1[p])
        for i, e in enumerate(s0["history"]):
            if i not in kept_hist: add(f"state.history[{i}]", "removed", e, None); continue
            e1 = s1["history"][kept_hist.index(i)]
            for k, v in e.items():
                if e1.get(k) != v: add(f"state.history[{i}].{k}", "renamed" if k == "resource" else "changed", v, e1.get(k))
        for i, e in enumerate(s0["approvals"]):
            if i not in kept_appr: add(f"state.approvals[{i}]", "removed", e, None); continue
            e1 = s1["approvals"][kept_appr.index(i)]
            for k, v in e.items():
                if e1.get(k) != v: add(f"state.approvals[{i}].{k}", "renamed" if k in ("resource", "subject") else "changed", v, e1.get(k))
        if s0["now"] != s1["now"]: add("state.now", "changed", s0["now"], s1["now"])
        return out

def reproduce(P_once, runs: int = 3) -> str:
    ok = sum(1 for _ in range(runs) if P_once())
    return "reproduced" if ok == runs else "not_reproduced" if ok == 0 else "flaky"
