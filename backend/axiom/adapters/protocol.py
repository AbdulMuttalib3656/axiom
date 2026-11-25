"""Wire-protocol helpers and response validation (docs/ADAPTER_PROTOCOL.md; schemas/adapter_wire.schema.json)."""
from __future__ import annotations
import json
from functools import lru_cache
import jsonschema
from .. import config
from .base import AdapterResponse, error

MAX_RESPONSE_BYTES = 64 * 1024
MAX_METADATA_BYTES = 2048

@lru_cache(maxsize=1)
def _wire():
    return json.loads((config.ROOT / "schemas" / "adapter_wire.schema.json").read_text(encoding="utf-8"))

@lru_cache(maxsize=4)
def _validator(name: str):
    return jsonschema.Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": _wire()["$defs"]})

def validate_manifest(doc) -> str | None:
    errs = list(_validator("manifest").iter_errors(doc))
    return None if not errs else f"manifest invalid: {errs[0].message[:200]}"

def build_evaluate_request(request_id: str, checksum: str, policy: dict | None, state: dict, action: dict) -> dict:
    req = {"protocol_version": config.ADAPTER_PROTOCOL, "request_id": request_id, "policy_checksum": checksum, "state": state, "action": action}
    if policy is not None: req["policy"] = policy
    return req

def parse_evaluate_response(doc, request_id: str) -> AdapterResponse:
    errs = list(_validator("evaluate_response").iter_errors(doc))
    if errs: return error("PROTOCOL", f"response invalid: {errs[0].message[:200]}")
    if doc["request_id"] != request_id: return error("PROTOCOL", "request_id mismatch")
    meta = doc.get("metadata") or {}
    if len(json.dumps(meta)) > MAX_METADATA_BYTES: meta = {"truncated": True}
    if doc["outcome"] == "ERROR":
        e = doc["error"]; return AdapterResponse("ERROR", e["kind"], e["message"], meta)
    return AdapterResponse(doc["outcome"], metadata=meta)
