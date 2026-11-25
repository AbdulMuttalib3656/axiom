# Adapters

Small programs that connect an implementation to AXIOM through the adapter protocol (`docs/ADAPTER_PROTOCOL.md`), over HTTP or stdio.

| File | What it is |
|---|---|
| `opa_adapter.py` | Translates the policy into Rego and lets a real **Open Policy Agent** server make every decision. `--translation naive` reproduces three common hand-written Rego mistakes. `--emit-rego <policy.json>` prints the Rego. |
| `get_opa.py` | Downloads the `opa` binary into `bin/` and verifies its SHA-256 (not needed in Docker, which bundles OPA). |
| `example_adapter.py` | A minimal template for your own adapter; replace `decide()` with a call into your authorization code. |

```
python adapters_example/get_opa.py
python adapters_example/opa_adapter.py --port 9200                         # register http://127.0.0.1:9200 under Adapters
python adapters_example/example_adapter.py --transport http --port 9100     # template adapter
```

Register an adapter in the UI (Adapters → Register adapter) or with `POST /api/v1/adapters`, then run *Test connection* to check it against the 88 conformance vectors. For stdio, register a `process` adapter such as `["python", "opa_adapter.py", "--transport", "stdio"]`; its working directory must be inside `adapters_example/`. Walkthrough: `docs/ADAPTER_AUTHORING_GUIDE.md`.
