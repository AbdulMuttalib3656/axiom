"""FastAPI application. Routes are registered from contracts/openapi.yaml, so the served API equals the contract (docs/09_API_CONTRACT.md)."""
from __future__ import annotations
import base64, hmac, json, logging, os, re, time, uuid
from contextlib import asynccontextmanager
from pathlib import Path
import jsonschema, yaml
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from .. import config, logging_setup
from ..adapters.registry import AdapterPool, seed_builtins
from ..benchmark.service import BenchmarkService
from ..db.database import Database
from ..engine.worker import Worker
from ..errors import ApiError
from .handlers import HANDLERS, Ctx

log = logging.getLogger("axiom.api")
BASE = "/api/v1"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
DEV_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}

def load_spec() -> dict:
    return yaml.safe_load((config.ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))

def _host_only(h: str) -> str:
    h = h.strip().lower()
    if h.startswith("["): return h[: h.index("]") + 1]
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h

class State:
    def __init__(self, db_path, testing: bool):
        self.db = Database(db_path)
        seed_builtins(self.db)
        self.pool = AdapterPool()
        self.worker = Worker(self.db, self.pool)
        self.bench = BenchmarkService(self.db, self.pool, self.worker)
        self.worker.benchmark_runner = self.bench
        self.worker.start()
        self.testing = testing

def create_app(db_path: str | Path | None = None, testing: bool = False) -> FastAPI:
    logging_setup.setup()
    spec = load_spec()
    validate_responses = testing or os.environ.get("AXIOM_VALIDATE_RESPONSES") == "1"
    st = State(db_path or config.db_path(), testing)
    allowed_hosts = set(LOCAL_HOSTS) | config.allowed_server_hosts() | ({"testserver"} if testing else set())
    auth = config.basic_auth()
    expected_auth = ("Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()) if auth else None

    def authorized(request: Request) -> bool:
        if expected_auth is None or request.url.path == BASE + "/health": return True       # health stays open for probes
        return hmac.compare_digest(request.headers.get("authorization", "").encode(), expected_auth.encode())

    @asynccontextmanager
    async def lifespan(app):
        yield
        st.worker.stop()
        if st.worker.thread.is_alive(): st.worker.thread.join(timeout=10)
        st.pool.close_all()
        if not st.worker.thread.is_alive(): st.db.close()     # release the file (Windows cannot delete an open database)

    app = FastAPI(title="AXIOM API", version=config.VERSION, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.axiom = st

    validators: dict[str, jsonschema.Draft202012Validator] = {}
    def validator(name: str):
        v = validators.get(name)
        if v is None:
            v = validators[name] = jsonschema.Draft202012Validator({"$ref": f"#/components/schemas/{name}", "components": spec["components"]})
        return v

    def err_response(e: ApiError) -> JSONResponse:
        return JSONResponse(e.body(), status_code=e.status)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        t0 = time.perf_counter()
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        try:
            host_hdr = request.headers.get("host", "")
            if _host_only(host_hdr) not in allowed_hosts:
                log.warning("host_not_allowed host=%r path=%s", host_hdr[:120], request.url.path[:120])
                return err_response(ApiError("host_not_allowed", "Host header is not allowed"))
            if not authorized(request):
                return JSONResponse({"error": {"code": "unauthorized", "message": "Authentication required.", "details": []}}, status_code=401,
                                    headers={"www-authenticate": 'Basic realm="AXIOM", charset="UTF-8"', "x-request-id": rid})
            origin = request.headers.get("origin")
            if origin and request.method in ("POST", "PATCH", "PUT", "DELETE"):
                same = origin.split("://", 1)[-1] == request.headers.get("host", "")
                if not same and origin not in DEV_ORIGINS: return err_response(ApiError("host_not_allowed", "Origin is not allowed"))
            if request.method in ("POST", "PATCH", "PUT"):
                cl = int(request.headers.get("content-length") or 0)
                if cl > config.LIMITS["max_request_bytes"]:
                    return err_response(ApiError("limit_exceeded", f"request body exceeds {config.LIMITS['max_request_bytes']} bytes"))
            resp = await call_next(request)
        except ApiError as e:
            resp = err_response(e)
        except Exception:
            log.exception("unhandled error")
            resp = err_response(ApiError("internal_error", "Internal error."))
        resp.headers["x-request-id"] = rid
        resp.headers["x-content-type-options"] = "nosniff"
        resp.headers["x-frame-options"] = "DENY"
        resp.headers["referrer-policy"] = "no-referrer"
        resp.headers["content-security-policy"] = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                                                   "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if request.url.path.startswith(BASE):
            log.info("request", extra={"request_id": rid, "method": request.method, "path": request.url.path, "status": resp.status_code, "duration_ms": int((time.perf_counter() - t0) * 1000)})
        return resp

    @app.get(BASE + "/openapi.json", include_in_schema=False)
    async def openapi_json():
        return JSONResponse(spec)

    def parse_query(op: dict, request: Request) -> dict:
        declared = {p["name"]: p for p in op.get("parameters", []) if p["in"] == "query"}
        out = {}
        for k, v in request.query_params.items():
            p = declared.get(k)
            if p is None: raise ApiError("bad_request", f"unknown query parameter {k}", [{"path": k, "issue": "unknown"}])
            t = p["schema"]["type"]
            try:
                if t == "integer":
                    out[k] = int(v)
                    sc = p["schema"]
                    if out[k] < sc.get("minimum", -10**9) or out[k] > sc.get("maximum", 10**9): raise ValueError
                elif t == "boolean":
                    if v not in ("true", "false"): raise ValueError
                    out[k] = v == "true"
                else: out[k] = v
            except ValueError:
                raise ApiError("bad_request", f"invalid value for {k}", [{"path": k, "issue": "invalid"}])
        return out

    def make_endpoint(op_id: str, op: dict):
        handler = HANDLERS[op_id]
        req_schema = None
        rb = op.get("requestBody")
        if rb: req_schema = rb["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
        succ = sorted(int(c) for c in op["responses"] if c.startswith("2"))
        resp_schema = None
        for c in op["responses"]:
            if c.startswith("2") and "content" in op["responses"][c]:
                js = op["responses"][c]["content"].get("application/json")
                if js: resp_schema = js["schema"]["$ref"].split("/")[-1]; break

        async def endpoint(request: Request):
            q = parse_query(op, request)
            body = None
            if req_schema:
                ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype != "application/json": raise ApiError("unsupported_media_type", "Content-Type must be application/json")
                raw = await request.body()
                if len(raw) > config.LIMITS["max_request_bytes"]: raise ApiError("limit_exceeded", "request body too large")
                try: body = json.loads(raw or b"{}")
                except (ValueError, RecursionError): raise ApiError("bad_request", "request body is not valid JSON or is nested too deeply")
                errs = sorted(validator(req_schema).iter_errors(body), key=lambda e: list(map(str, e.absolute_path)))
                if errs:
                    det = [{"path": ".".join(str(p) for p in e.absolute_path) or "$", "issue": e.message[:300]} for e in errs[:20]]
                    raise ApiError("validation_error", "Request body failed validation.", det)
            ctx = Ctx(st.db, st.pool, st.worker, st.bench, dict(request.path_params), q, body)
            result = await run_in_threadpool(handler, ctx)
            if isinstance(result, tuple): status, payload = result
            else: status, payload = succ[0], result
            if status == 204: return Response(status_code=204)
            if status == "file":
                path, mt, fn = payload
                return FileResponse(path, media_type=mt, filename=fn)
            if validate_responses and resp_schema:
                bad = list(validator(resp_schema).iter_errors(payload))
                if bad: raise RuntimeError(f"response for {op_id} violates {resp_schema}: {bad[0].message[:200]} at {list(bad[0].absolute_path)}")
            return JSONResponse(payload, status_code=status)
        endpoint.__name__ = op_id
        return endpoint

    missing = []
    for path, item in spec["paths"].items():
        for method, op in item.items():
            oid = op["operationId"]
            if oid not in HANDLERS: missing.append(oid); continue
            app.add_api_route(BASE + path, make_endpoint(oid, op), methods=[method.upper()], name=oid, include_in_schema=False)
    if missing: raise RuntimeError(f"no handler for operations: {missing}")

    @app.exception_handler(ApiError)
    async def api_error(request, exc: ApiError): return err_response(exc)

    from starlette.exceptions import HTTPException as StarletteHTTPException
    @app.exception_handler(StarletteHTTPException)
    async def http_exc(request, exc):
        code = {404: "not_found", 405: "bad_request"}.get(exc.status_code, "bad_request")
        return JSONResponse({"error": {"code": code, "message": "Not found." if exc.status_code == 404 else "Method not allowed.", "details": []}}, status_code=exc.status_code)

    dist = config.ROOT / "frontend" / "dist"
    if dist.is_dir():
        @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
        async def spa(full_path: str):
            if full_path.startswith("api/"): raise ApiError("not_found", "Not found.")
            f = (dist / full_path).resolve()
            if full_path and dist.resolve() in f.parents and f.is_file(): return FileResponse(f)
            return FileResponse(dist / "index.html")
    return app
