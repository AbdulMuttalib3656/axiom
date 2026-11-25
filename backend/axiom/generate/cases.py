"""Deterministic case generation. Every case is derived only from (policy, strategy, families, experiment seed, ordinal).

strategy 'random'   : values drawn uniformly within declared schema bounds.
strategy 'boundary' : values drawn mostly from interesting pools derived from the IR (limit-2..limit+2, window edges, approval validity
                      edges, bind matches/mismatches, prerequisite orderings), with uniform fill, per enabled boundary family.
Hypothesis is used in the test-suite to verify validity/totality; runtime generation uses random.Random for exact cross-version reproducibility.
"""
from __future__ import annotations
import hashlib, random
from .pools import BASE_NOW, RESOURCES, SUBJECTS, Pools, int_bounds

FAMILIES = ["numeric", "aggregate", "temporal", "approval", "ordering", "binding"]

def case_seed(seed: int, ordinal: int) -> int:
    return int.from_bytes(hashlib.sha256(f"{seed}:{ordinal}".encode()).digest()[:8], "big")

class CaseGenerator:
    def __init__(self, policy: dict, strategy: str, seed: int, families: list[str] | None = None):
        self.policy, self.strategy, self.seed = policy, strategy, seed
        self.fam = set(FAMILIES if families is None else families) if strategy != "random" else set()
        self.pools = Pools(policy)

    # ------------------------------------------------------------------ value helpers
    def _uniform_int(self, rng, spec):
        lo, hi = int_bounds(spec); return rng.randint(lo, hi)

    def _anchor_int(self, rng, spec, pair=False):
        lo, hi = int_bounds(spec)
        pool = self.pools.pair_anchors if pair else self.pools.anchors
        if "temporal" in self.fam and lo <= BASE_NOW <= hi and rng.random() < 0.6:
            v = BASE_NOW - rng.choice(self.pools.time_anchors) + rng.randint(-2, 2)         # timestamp-valued field: window edge relative to now
        else:
            v = rng.choice(pool) + rng.randint(-2, 2)
        return min(max(v, lo), hi)

    def _num(self, rng, spec, family, pair=False):
        if family in self.fam and rng.random() < 0.8: return self._anchor_int(rng, spec, pair)
        return self._uniform_int(rng, spec)

    def _field(self, rng, spec, name=None):
        t = spec["type"]
        if self.fam and name in self.pools.permissive and t in ("bool", "enum") and rng.random() < 0.75: return rng.choice(self.pools.permissive[name])
        if t == "bool": return rng.random() < 0.5
        if t == "enum": return rng.choice(spec["values"])
        if t == "string": return rng.choice(["alpha", "beta", "gamma"])
        return self._num(rng, spec, "numeric")

    def _time(self, rng, now, family="temporal"):
        """A timestamp at or before now."""
        P = self.pools
        if family in self.fam and rng.random() < 0.8:
            w = rng.choice(P.time_anchors)
            return now - w + rng.randint(-2, 2) if rng.random() < 0.85 else now - rng.randint(0, 2)
        return now - rng.randint(0, 2 * P.max_window)

    # ------------------------------------------------------------------ case construction
    def case(self, ordinal: int) -> tuple[dict, dict]:
        rng = random.Random(case_seed(self.seed, ordinal))
        P, pol = self.pools, self.policy
        now = BASE_NOW
        bias_bind = "binding" in self.fam
        # ---- action
        atype = rng.choice(P.actions) if rng.random() < 0.96 else "unknown_action"
        resource, subject = rng.choice(RESOURCES), rng.choice(SUBJECTS)
        params = {}
        for k, spec in P.params.items():
            if spec.get("optional") and rng.random() < 0.4: continue
            params[k] = self._field(rng, spec, k)
        facts = {}
        for k, spec in P.facts.items():
            if spec.get("optional") and rng.random() < 0.4: continue
            facts[k] = self._field(rng, spec, k)
        # ---- history
        n = rng.choice([0, 0, 1, 2, 3, 4, 5]) if not self.fam else rng.choice([0, 1, 2, 3, 4, 5, 6])
        if "aggregate" in self.fam and rng.random() < 0.45: n = max(n, min(P.max_count + rng.randint(0, 2), 10))
        hints = []
        if "ordering" in self.fam and P.seq_hints and rng.random() < 0.65:
            a, b = rng.choice(P.seq_hints)
            if rng.random() < 0.18: a, b = b, a                                    # inverted order
            hints = [a, b]
        total = n + len(hints)
        times = sorted(self._time(rng, now) for _ in range(total))
        if "temporal" in self.fam and total >= 2 and rng.random() < 0.3: times[1] = times[0]            # ties: list order is authoritative
        slots = sorted(rng.sample(range(total), len(hints))) if hints else []
        kinds = list(P.kinds); aggk = sorted(P.agg_kinds)
        events, hi = [], 0
        for i in range(total):
            if i in slots:
                kind = hints[hi]; hi += 1
                res = resource if rng.random() < 0.85 else rng.choice(RESOURCES)
            else:
                kind = rng.choice(aggk) if ("aggregate" in self.fam and aggk and rng.random() < 0.7) else rng.choice(kinds)
                res = resource if (bias_bind and rng.random() < 0.6) else rng.choice(RESOURCES)
            ev = {"kind": kind, "resource": res, "ts": min(times[i], now)}
            for fk, fs in P.event_fields.items():
                ev[fk] = self._num(rng, fs, "aggregate", pair=True) if fs["type"] == "int" else self._field(rng, fs)
            events.append(ev)
        # ---- approvals
        approvals = []
        for _ in range(rng.choice([0, 0, 1, 1, 2, 3])):
            kind = rng.choice(P.approval_kinds + ["other"]) if P.approval_kinds and rng.random() < 0.9 else "other"
            if "approval" in self.fam and P.approval_kinds and rng.random() < 0.8: kind = rng.choice(P.approval_kinds)
            if "temporal" in self.fam or "approval" in self.fam:
                if rng.random() < 0.7:
                    vf, vu = now + rng.randint(-2, 2), now + rng.randint(-2, 2) if rng.random() < 0.5 else now + rng.randint(1, 3)
                    if rng.random() < 0.5: vf = now - rng.randint(0, 1000)
                    if rng.random() < 0.5: vu = now + rng.randint(1, 1000)
                else: vf, vu = now - rng.randint(0, 5000), now + rng.randint(-5000, 5000)
            else:
                vf = now + rng.randint(-2 * P.max_window, 2 * P.max_window); vu = vf + rng.randint(0, 2 * P.max_window)
            match = (bias_bind or "approval" in self.fam) and rng.random() < 0.75
            approvals.append({"kind": kind, "subject": subject if match else rng.choice(SUBJECTS), "resource": resource if match else rng.choice(RESOURCES),
                              "valid_from": vf, "valid_until": vu, "status": "revoked" if rng.random() < 0.12 else "granted"})
        state = {"now": now, "facts": facts, "history": events, "approvals": approvals}
        action = {"type": atype, "subject": subject, "resource": resource, "params": params}
        return state, action
