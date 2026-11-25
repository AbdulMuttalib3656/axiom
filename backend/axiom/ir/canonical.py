"""Canonical serialization and checksum (docs/IR_SPEC.md section 9). Shared by all paths; contains no evaluation logic."""
from __future__ import annotations
import hashlib, json

def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def checksum(policy: dict) -> str:
    return hashlib.sha256(canonical_json(policy).encode("utf-8")).hexdigest()
