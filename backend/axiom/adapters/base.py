"""Adapter interface. Every implementation (built-in, process, http) answers evaluate(policy | checksum, state, action)."""
from __future__ import annotations
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from .. import config

@dataclass
class AdapterResponse:
    outcome: str                              # ALLOW | DENY | ERROR
    error_kind: str | None = None             # UNSUPPORTED_FEATURE | INVALID_INPUT | INTERNAL | TRANSPORT | PROTOCOL
    error_message: str | None = None
    metadata: dict = field(default_factory=dict)
    duration_us: int = 0

def error(kind: str, msg: str) -> AdapterResponse:
    return AdapterResponse("ERROR", kind, msg[:500])

class Adapter(ABC):
    name: str = ""
    version: str = "1.0.0"
    kind: str = "builtin"
    category: str = "reference"
    description: str = ""

    @abstractmethod
    def manifest(self) -> dict: ...
    @abstractmethod
    def _evaluate(self, policy: dict, checksum: str, state: dict, action: dict) -> AdapterResponse: ...

    def load(self, policy: dict, checksum: str) -> AdapterResponse | None:
        return None

    def evaluate(self, policy: dict, checksum: str, state: dict, action: dict) -> AdapterResponse:
        t = time.perf_counter()
        try:
            r = self._evaluate(policy, checksum, state, action)
        except Exception as e:                                       # an adapter must never crash the run
            r = error("INTERNAL", f"{type(e).__name__}: {e}")
        r.duration_us = int((time.perf_counter() - t) * 1e6)
        return r

    def close(self) -> None:
        pass

def builtin_manifest(name: str, version: str, description: str) -> dict:
    return {"protocol_version": config.ADAPTER_PROTOCOL, "name": name, "version": version, "ir_versions": [config.IR_VERSION], "unsupported_ops": [],
            "deterministic": True, "side_effects": "none", "policy_binding": "per_request", "description": description}
