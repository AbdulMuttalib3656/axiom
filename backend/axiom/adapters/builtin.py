"""Built-in adapters: reference implementations A (VM) and B (SQL), seeded-fault variants and equivalent variants."""
from __future__ import annotations
from .base import Adapter, AdapterResponse, error, builtin_manifest
from .ref_vm import VmEngine
from .ref_sql import SqlEngine
from ..faults.catalog import FAULTS, BY_ID, Fault, mutate
from ..faults.inputs import INPUTS
from ..transforms.rewrites import VARIANTS, apply as apply_transforms

_ENGINES = {"vm": VmEngine, "sql": SqlEngine}

class BuiltinAdapter(Adapter):
    kind = "builtin"

    def __init__(self, name: str, engine: str, category: str, description: str, fault: Fault | None = None, transforms: list[str] | None = None):
        self.name, self.category, self.description = name, category, description
        self.engine_kind, self.fault, self.transforms = engine, fault, transforms or []
        self.engine = _ENGINES[engine]()
        self._policy_cache: dict[str, dict] = {}

    def manifest(self) -> dict:
        return builtin_manifest(self.name, self.version, self.description)

    def _effective_policy(self, policy: dict, checksum: str) -> dict:
        p = self._policy_cache.get(checksum)
        if p is None:
            if len(self._policy_cache) > 32: self._policy_cache.clear()
            p = policy
            if self.transforms: p = apply_transforms(p, self.transforms)
            if self.fault and self.fault.mutations: p = mutate(p, self.fault)
            self._policy_cache[checksum] = p
        return p

    def _evaluate(self, policy, checksum, state, action):
        if self.fault and policy.get("policy_id") != self.fault.policy_id:
            return error("UNSUPPORTED_FEATURE", f"fault {self.fault.id} is defined for policy {self.fault.policy_id}")
        if self.fault and self.fault.input_transform:
            state, action = INPUTS[self.fault.input_transform](state, action)
        p = self._effective_policy(policy, checksum)
        return AdapterResponse(self.engine.evaluate(f"{checksum}:{self.name}", p, state, action))

def reference_vm() -> BuiltinAdapter:
    return BuiltinAdapter("ref_vm", "vm", "reference", "Reference implementation A: bytecode compiler and stack VM")

def reference_sql() -> BuiltinAdapter:
    return BuiltinAdapter("ref_sql", "sql", "reference", "Reference implementation B: SQL compiled to SQLite")

def all_builtins() -> dict[str, BuiltinAdapter]:
    out = {"ref_vm": reference_vm(), "ref_sql": reference_sql()}
    for f in FAULTS:
        n = f"fault.{f.id}"
        out[n] = BuiltinAdapter(n, f.base, "seeded_fault", f"[{f.tier}] {f.description}", fault=f)
    for vid, eng, tr in VARIANTS:
        n = f"equiv.{vid}"
        out[n] = BuiltinAdapter(n, eng, "equivalent_variant", f"Semantics-preserving rewrite ({', '.join(tr)}) on {eng}", transforms=tr)
    return out

_REGISTRY: dict[str, BuiltinAdapter] | None = None
def builtin(name: str) -> BuiltinAdapter | None:
    global _REGISTRY
    if _REGISTRY is None: _REGISTRY = all_builtins()
    return _REGISTRY.get(name)
