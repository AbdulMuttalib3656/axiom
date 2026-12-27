"""Runtime configuration. Everything is optional; the core needs no API key."""
from __future__ import annotations
import os, platform, sys
from pathlib import Path

VERSION = "1.1.0"
IR_VERSION = "1.0"
ADAPTER_PROTOCOL = "axiom-adapter/1"
ROOT = Path(__file__).resolve().parents[2]          # repository root (contains schemas/, contracts/, ...)

def _load_dotenv(path: Path) -> None:
    """Minimal .env reader (no dependency). Real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

_load_dotenv(ROOT / ".env")

LIMITS = {
    "max_cases": 100_000, "default_cases": 1_000, "max_wall_seconds": 3_600, "max_adapters": 5,
    "max_history_events": 50, "max_approvals": 20, "max_request_bytes": 1_048_576,
    "adapter_timeout_ms_default": 2_000, "adapter_timeout_ms_max": 10_000,
    "minimizer_max_evals": 20_000, "minimizer_max_seconds": 60, "page_size_max": 500,
}
POLICY_LIMITS = {"max_nodes": 2000, "max_depth": 32, "max_canonical_bytes": 256 * 1024}

def db_path() -> Path:
    p = os.environ.get("AXIOM_DB_PATH")
    return Path(p) if p else ROOT / "data" / "axiom.db"

def reports_dir() -> Path:
    p = os.environ.get("AXIOM_REPORTS_DIR")
    return Path(p) if p else ROOT / "data" / "reports"

def port() -> int:
    return int(os.environ.get("AXIOM_PORT") or os.environ.get("PORT") or "8000")

def allowed_adapter_hosts() -> list[str]:
    extra = [h.strip() for h in os.environ.get("AXIOM_ADAPTER_ALLOWED_HOSTS", "").split(",") if h.strip()]
    return ["127.0.0.1", "::1", "localhost"] + extra

def allowed_server_hosts() -> set[str]:
    """Host-header values the API accepts (DNS-rebinding defence). Loopback always; add more with AXIOM_ALLOWED_HOSTS
    (comma-separated hostnames or IPs, without port), e.g. when binding to 0.0.0.0 inside a container.
    On Render, RENDER_EXTERNAL_HOSTNAME is also included automatically when set."""
    extra = {h.strip().lower() for h in os.environ.get("AXIOM_ALLOWED_HOSTS", "").split(",") if h.strip()}
    render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()
    if render_host:
        extra.add(render_host)
    return {"127.0.0.1", "localhost", "::1", "[::1]"} | extra

def bind_host() -> str:
    return os.environ.get("AXIOM_BIND", "127.0.0.1")

def basic_auth() -> tuple[str, str] | None:
    """AXIOM_AUTH="user:password" turns on HTTP Basic authentication for the UI and API (required for any deployment
    reachable by others). Unset: no authentication, which is only appropriate on loopback."""
    v = os.environ.get("AXIOM_AUTH", "").strip()
    if not v: return None
    user, sep, pw = v.partition(":")
    if not sep or not user or len(pw) < 8:
        raise SystemExit("AXIOM_AUTH must be 'user:password' with a password of at least 8 characters")
    return user, pw

def is_loopback_bind() -> bool:
    return bind_host() in ("127.0.0.1", "localhost", "::1")

def groq_key() -> str | None:
    k = os.environ.get("GROQ_API_KEY", "").strip()
    if not k or k == "YOUR_GROQ_API_KEY_HERE":
        return None
    return k

GROQ_MODEL = "llama-3.3-70b-versatile"   # constant; shown in Settings. Verify against Groq's current list before use.

def runtime_info() -> dict:
    return {"python_version": platform.python_version(), "platform": f"{platform.system()} {platform.release()}"}
