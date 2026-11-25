# Adapter Contract (summary)

An adapter exposes one controlled function: `evaluate(policy | checksum, state, action) -> ALLOW | DENY | ERROR(kind)` plus a manifest describing its protocol version, supported IR versions, unsupported operations, determinism, side effects and policy binding mode. A developer does not provide their application, only this interface.

The complete, normative contract — wire format, error taxonomy, timeouts, versioning, registration, invocation, persistence, test isolation and security — is in `docs/ADAPTER_PROTOCOL.md` with schemas in `schemas/adapter_wire.schema.json`. A worked example is in `docs/ADAPTER_AUTHORING_GUIDE.md`.
