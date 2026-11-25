#!/usr/bin/env python3
"""Download the Open Policy Agent binary for this platform into adapters_example/bin/ and verify its SHA-256.

    python adapters_example/get_opa.py [--version v1.4.2]      (default: latest release)

The checksum is taken from the .sha256 file that the OPA project publishes next to each binary. Needs network once.
"""
from __future__ import annotations
import argparse, hashlib, os, platform, stat, sys, urllib.request
from pathlib import Path

BIN = Path(__file__).resolve().parent / "bin"

def asset_name() -> str:
    system = platform.system().lower(); machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "amd64"
    if system == "windows": return f"opa_windows_{arch}.exe"
    if system == "darwin": return f"opa_darwin_{arch}"
    return f"opa_linux_{arch}_static" if arch == "amd64" else f"opa_linux_{arch}_static"

def target() -> Path:
    return BIN / ("opa.exe" if platform.system() == "Windows" else "opa")

def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "axiom-get-opa"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()

def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--version", default="latest"); a = ap.parse_args()
    base = "https://openpolicyagent.org/downloads/" + a.version + "/"
    name = asset_name()
    print(f"downloading {base}{name}")
    data = fetch(base + name)
    expected = fetch(base + name + ".sha256").decode().split()[0].strip().lower()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        print(f"checksum mismatch: expected {expected}, got {actual}", file=sys.stderr); return 1
    BIN.mkdir(parents=True, exist_ok=True)
    out = target(); out.write_bytes(data)
    if os.name != "nt": out.chmod(out.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"ok: {out} (sha256 {actual})")
    return 0

if __name__ == "__main__":
    sys.exit(main())
