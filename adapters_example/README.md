# Example adapter

`example_adapter.py` implements the AXIOM Adapter Protocol over HTTP or stdio. See `docs/ADAPTER_AUTHORING_GUIDE.md`.

```
# from the repository root, with the backend on PYTHONPATH (the script adds ../backend itself)
python adapters_example/example_adapter.py --transport http --port 9100
python adapters_example/example_adapter.py --transport http --port 9101 --fault transfer.T1.04 --name example-defective
```

Register it in the UI (Adapters → Register adapter → HTTP → `http://127.0.0.1:9100`) or `POST /api/v1/adapters`. For the stdio transport register a `process` adapter with command `["python", "example_adapter.py", "--transport", "stdio"]`; the working directory must be inside `adapters_example/`.
