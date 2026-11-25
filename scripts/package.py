#!/usr/bin/env python3
"""Create AXIOM_READY.zip from this repository with the packaging rules of docs/06_IMPLEMENTATION_PLAN.md (Phase 14).

python scripts/package.py [--out PATH]
Excludes: .env, virtualenvs, node_modules, caches, databases, reports, .git, build junk. Includes frontend/dist. Fails if a secret-like string is found.
"""
import argparse, hashlib, re, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".hypothesis", ".mypy_cache", "data", ".idea", ".vscode", "coverage"}
EXCLUDE_FILES = {".env", ".DS_Store", "AXIOM_READY.zip"}
EXCLUDE_SUFFIX = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".log.tmp"}
SECRET = re.compile(r"(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")

def files():
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT)
        if rel.as_posix().startswith("adapters_example/bin/"): continue          # downloaded OPA binary (get_opa.py)
        if not p.is_file() or set(rel.parts) & EXCLUDE_DIRS or p.name in EXCLUDE_FILES or p.suffix in EXCLUDE_SUFFIX or p.is_symlink(): continue
        yield p, rel

def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(ROOT.parent / "AXIOM_READY.zip")); a = ap.parse_args()
    if not (ROOT / "frontend" / "dist" / "index.html").is_file(): sys.exit("frontend/dist is missing: run `cd frontend && npm run build` first")
    out = Path(a.out); manifest = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p, rel in files():
            data = p.read_bytes()
            if p.suffix in {".py", ".md", ".json", ".yaml", ".yml", ".ts", ".tsx", ".css", ".html", ".js", ".txt", ".ps1", ".sh", ".example"} or p.name == ".env.example":
                if SECRET.search(data.decode("utf-8", "ignore")): sys.exit(f"secret-like string in {rel}")
            z.writestr(zipfile.ZipInfo.from_file(p, f"AXIOM_READY/{rel.as_posix()}", strict_timestamps=False), data, zipfile.ZIP_DEFLATED, 9)
            manifest.append(f"{hashlib.sha256(data).hexdigest()}  {rel.as_posix()}")
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {len(manifest)} files)")
    (ROOT.parent / "AXIOM_READY.sha256.txt").write_text("\n".join(manifest) + "\n")

if __name__ == "__main__":
    main()
