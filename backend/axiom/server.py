"""Production entry point shared by `python -m axiom serve` and scripts/start.py, with startup safety checks."""
from __future__ import annotations
import os, sys
from . import config

LOOPBACK_NAMES = {"127.0.0.1", "localhost", "::1", "[::1]"}

def preflight() -> list[str]:
    """Raise SystemExit for unsafe or invalid configuration; return notes to print."""
    notes = []
    auth = config.basic_auth()                                           # validates AXIOM_AUTH (SystemExit if malformed)
    if not config.is_loopback_bind() and auth is None and os.environ.get("AXIOM_ALLOW_UNAUTHENTICATED") != "1":
        raise SystemExit(
            f"refusing to listen on {config.bind_host()} without authentication.\n"
            "  Set AXIOM_AUTH=user:password (recommended), or set AXIOM_ALLOW_UNAUTHENTICATED=1 if the port is reachable\n"
            "  only from this machine (for example Docker publishing on 127.0.0.1).")
    if not config.is_loopback_bind() and not (config.allowed_server_hosts() - LOOPBACK_NAMES):
        notes.append(f"AXIOM_BIND={config.bind_host()} without AXIOM_ALLOWED_HOSTS: only requests addressed to localhost/127.0.0.1 "
                     "are accepted. Add the public host name to AXIOM_ALLOWED_HOSTS.")
    if auth is None:
        notes.append("authentication is off (loopback only). Set AXIOM_AUTH=user:password before exposing AXIOM.")
    return notes

def serve() -> None:
    for n in preflight(): print(f"note: {n}", file=sys.stderr)
    print(f"starting axiom on {config.bind_host()}:{config.port()} allowed_hosts={sorted(config.allowed_server_hosts())}", file=sys.stderr, flush=True)
    import uvicorn
    uvicorn.run("axiom.api.app:create_app", factory=True, host=config.bind_host(), port=config.port(), log_level="warning",
                proxy_headers=True, forwarded_allow_ips=os.environ.get("AXIOM_FORWARDED_ALLOW_IPS", "127.0.0.1"),
                timeout_graceful_shutdown=15)
