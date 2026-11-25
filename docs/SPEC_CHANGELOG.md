# Specification Changelog

## Final specification (current)
* The product is fully standalone. An earlier draft contained an unnecessary integration with another project; it was removed, with no dependency, input, fixture, phase or document left behind.
* External systems connect only through the generic Adapter Protocol (`ADAPTER_PROTOCOL.md`, `ADAPTER_AUTHORING_GUIDE.md`, `schemas/adapter_wire.schema.json`), including registration, invocation, persistence, versioning, isolation and security.
* Core needs no API key. Groq is optional and limited to drafting, candidate scenarios and explanations (`API_KEYS.md`).
* Benchmark policies fixed to three domains: financial transfer, sensitive data/tool access, production action; 88 conformance vectors across four vector files.
* New normative documents: `IR_SPEC.md`, `INDEPENDENCE.md`, `ADAPTER_PROTOCOL.md`, `EXPERIMENT_PROTOCOL.md`, `METAMORPHIC_RELATIONS.md`, `MINIMIZER_SPEC.md`, `RUNTIME_AND_LIMITS.md`, `FRONTEND_BACKEND_ALIGNMENT.md`, `UI_COPY.md`.
* The OpenAPI file, the API contract and the alignment table are generated from one operation list and checked by `backend/tests/test_alignment.py` and `frontend/tests/static.test.ts`.
* Database schema reduced to tables that an API operation or screen needs; per-entity purpose and lifecycle added.
* UI brief and copy rewritten around dense, evidence-first screens with plain language; banned-phrase list added.
* Related work rebuilt from sources checked on 2026-10-02; unverified items removed.
* Phase list normalized (Phase 10 is the generic adapter SDK/integration).
* Edits made in place rather than appended as amendments; documents are standalone.
