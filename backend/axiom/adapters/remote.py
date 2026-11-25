"""External adapters over HTTP or a child process (docs/ADAPTER_PROTOCOL.md sections 1, 6, 9)."""
from __future__ import annotations
import ipaddress, json, os, queue, socket, subprocess, threading, uuid
from pathlib import Path
from urllib.parse import urlparse
import httpx
from .. import config
from ..errors import ApiError
from .base import Adapter, AdapterResponse, error
from .protocol import MAX_RESPONSE_BYTES, build_evaluate_request, parse_evaluate_response, validate_manifest

# ---------------------------------------------------------------- address policy (SSRF defence)
def _blocked(ip: ipaddress._BaseAddress) -> bool:
    return (ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved
            or str(ip).startswith("169.254.") or str(ip) in ("100.100.100.200",))

def resolve_and_check(host: str, port: int) -> list[str]:
    """Allowlist by host name/IP, then resolve and reject blocked address ranges even for allowlisted names."""
    if host.lower() not in [h.lower() for h in config.allowed_adapter_hosts()]:
        raise ApiError("adapter_not_allowed", f"Host {host} is not allowed. Add it to AXIOM_ADAPTER_ALLOWED_HOSTS.")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise ApiError("adapter_unreachable", f"Cannot resolve {host}: {e}")
    ips = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if _blocked(ip): raise ApiError("adapter_not_allowed", f"{host} resolves to a blocked address range")
        ips.append(str(ip))
    return ips

def validate_http_config(cfg: dict) -> None:
    ep = cfg.get("endpoint")
    if not ep: raise ApiError("validation_error", "endpoint is required for http adapters", [{"path": "config.endpoint", "issue": "required"}])
    u = urlparse(ep)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ApiError("validation_error", "endpoint must be http(s)://host[:port] without credentials", [{"path": "config.endpoint", "issue": "invalid"}])
    resolve_and_check(u.hostname, u.port or (443 if u.scheme == "https" else 80))

def adapters_dir() -> Path:
    return Path(os.environ.get("AXIOM_ADAPTERS_DIR", str(config.ROOT / "adapters_example"))).resolve()

def validate_process_config(cfg: dict) -> None:
    cmd = cfg.get("command")
    if not isinstance(cmd, list) or not cmd or not all(isinstance(c, str) and c and "\x00" not in c for c in cmd):
        raise ApiError("validation_error", "command must be a non-empty argv array of strings", [{"path": "config.command", "issue": "invalid"}])
    wd = Path(cfg.get("working_dir") or adapters_dir()).resolve()
    base = adapters_dir()
    if wd != base and base not in wd.parents:
        raise ApiError("adapter_not_allowed", f"working_dir must be inside {base}")

# ---------------------------------------------------------------- http adapter
class HttpAdapter(Adapter):
    kind, category = "http", "external"

    def __init__(self, name, version, cfg: dict):
        self.name, self.version, self.cfg = name, version, cfg
        self.timeout = (cfg.get("timeout_ms") or config.LIMITS["adapter_timeout_ms_default"]) / 1000
        self._loaded: str | None = None
        self._manifest: dict | None = None
        self._client: httpx.Client | None = None
        self._client_lock = threading.Lock()

    def _http(self) -> httpx.Client:
        """One reusable client per adapter. Building an httpx.Client loads a TLS context, which costs seconds on some
        Windows machines; creating one per call made every evaluate take ~3 s. The address check still runs per request."""
        with self._client_lock:
            if self._client is None:
                self._client = httpx.Client(timeout=self.timeout, follow_redirects=False)
            return self._client

    def close(self):
        with self._client_lock:
            if self._client is not None:
                self._client.close(); self._client = None

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        var = self.cfg.get("auth_env_var")
        if var and os.environ.get(var): h["Authorization"] = f"Bearer {os.environ[var]}"
        return h

    def _request(self, method: str, path: str, body: dict | None, timeout: float | None = None) -> tuple[dict | None, AdapterResponse | None]:
        u = urlparse(self.cfg["endpoint"]); port = u.port or (443 if u.scheme == "https" else 80)
        try:
            ips = resolve_and_check(u.hostname, port)                          # re-check on every run (DNS rebinding)
        except ApiError as e:
            return None, error("TRANSPORT", e.message)
        host = f"[{ips[0]}]" if ":" in ips[0] else ips[0]
        target = f"{u.scheme}://{host}:{port}{u.path.rstrip('/')}{path}" if u.scheme == "http" else f"{u.scheme}://{u.hostname}:{port}{u.path.rstrip('/')}{path}"
        headers = self._headers(); headers["Host"] = u.netloc
        try:
            with self._http().stream(method, target, headers=headers, content=None if body is None else json.dumps(body), timeout=timeout or self.timeout) as r:
                if 300 <= r.status_code < 400: return None, error("PROTOCOL", "redirects are not followed")
                buf = b""
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > MAX_RESPONSE_BYTES: return None, error("PROTOCOL", "response exceeds 64 KiB")
                if r.status_code >= 400: return None, error("TRANSPORT", f"HTTP {r.status_code}")
        except httpx.TimeoutException:
            return None, error("TRANSPORT", "timeout")
        except (httpx.HTTPError, OSError, ValueError) as e:
            return None, error("TRANSPORT", f"{type(e).__name__}")
        try:
            return json.loads(buf), None
        except ValueError:
            return None, error("PROTOCOL", "response is not JSON")

    def manifest(self) -> dict:
        doc, err = self._request("GET", "/manifest", None)
        if err: raise ApiError("adapter_unreachable", f"manifest request failed: {err.error_message}")
        problem = validate_manifest(doc)
        if problem: raise ApiError("adapter_unreachable", problem)
        self._manifest = doc
        return doc

    def load(self, policy, checksum):
        if not (self._manifest and self._manifest.get("policy_binding") == "load_then_evaluate"): return None
        doc, err = self._request("POST", "/load", {"protocol_version": config.ADAPTER_PROTOCOL, "policy_checksum": checksum, "policy": policy})
        if err: return err
        if not isinstance(doc, dict) or not doc.get("loaded") or doc.get("policy_checksum") != checksum: return error("PROTOCOL", "load not acknowledged")
        self._loaded = checksum
        return None

    def _evaluate(self, policy, checksum, state, action):
        rid = uuid.uuid4().hex[:16]
        bound = self._manifest and self._manifest.get("policy_binding") == "load_then_evaluate"
        if bound and self._loaded != checksum:
            e = self.load(policy, checksum)
            if e: return e
        req = build_evaluate_request(rid, checksum, None if bound else policy, state, action)
        doc, err = self._request("POST", "/evaluate", req)
        return err if err else parse_evaluate_response(doc, rid)

# ---------------------------------------------------------------- process adapter
class ProcessAdapter(Adapter):
    kind, category = "process", "external"

    def __init__(self, name, version, cfg: dict):
        self.name, self.version, self.cfg = name, version, cfg
        self.timeout = (cfg.get("timeout_ms") or config.LIMITS["adapter_timeout_ms_default"]) / 1000
        self.proc: subprocess.Popen | None = None
        self.lines: "queue.Queue[bytes | None]" = queue.Queue()
        self._loaded: str | None = None
        self._manifest: dict | None = None
        self._lock = threading.Lock()

    def _start(self):
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "LANG") if k in os.environ}
        cwd = Path(self.cfg.get("working_dir") or adapters_dir()).resolve()
        self.proc = subprocess.Popen(self.cfg["command"], cwd=str(cwd), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, shell=False)
        self.lines = queue.Queue()
        def reader(p=self.proc, q=self.lines):
            try:
                for line in iter(lambda: p.stdout.readline(MAX_RESPONSE_BYTES + 1), b""):
                    q.put(line)
            finally:
                q.put(None)
        threading.Thread(target=reader, daemon=True).start()

    def _call(self, msg: dict) -> tuple[dict | None, AdapterResponse | None]:
        with self._lock:
            if self.proc is None or self.proc.poll() is not None: self._start(); self._loaded = None
            try:
                self.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8")); self.proc.stdin.flush()
            except OSError:
                self.close(); return None, error("TRANSPORT", "process not writable")
            try:
                line = self.lines.get(timeout=self.timeout)
            except queue.Empty:
                self.close(); return None, error("TRANSPORT", "timeout")
            if line is None: self.close(); return None, error("TRANSPORT", "process exited")
            if len(line) > MAX_RESPONSE_BYTES: self.close(); return None, error("PROTOCOL", "response exceeds 64 KiB")
            try: return json.loads(line), None
            except ValueError: return None, error("PROTOCOL", "response is not JSON")

    def manifest(self) -> dict:
        doc, err = self._call({"cmd": "manifest"})
        if err: raise ApiError("adapter_unreachable", f"manifest request failed: {err.error_message}")
        problem = validate_manifest(doc)
        if problem: raise ApiError("adapter_unreachable", problem)
        self._manifest = doc
        return doc

    def load(self, policy, checksum):
        if not (self._manifest and self._manifest.get("policy_binding") == "load_then_evaluate"): return None
        doc, err = self._call({"cmd": "load", "protocol_version": config.ADAPTER_PROTOCOL, "policy_checksum": checksum, "policy": policy})
        if err: return err
        if not isinstance(doc, dict) or not doc.get("loaded") or doc.get("policy_checksum") != checksum: return error("PROTOCOL", "load not acknowledged")
        self._loaded = checksum
        return None

    def _evaluate(self, policy, checksum, state, action):
        rid = uuid.uuid4().hex[:16]
        bound = self._manifest and self._manifest.get("policy_binding") == "load_then_evaluate"
        if bound and self._loaded != checksum:
            e = self.load(policy, checksum)
            if e: return e
        req = build_evaluate_request(rid, checksum, None if bound else policy, state, action); req["cmd"] = "evaluate"
        doc, err = self._call(req)
        return err if err else parse_evaluate_response(doc, rid)

    def close(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            try: p.kill()
            except OSError: pass
