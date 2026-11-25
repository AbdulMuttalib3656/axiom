from __future__ import annotations
import hashlib, json
from pathlib import Path
from .. import config

_REV: str | None = None
def code_revision() -> str:
    """Content hash of the backend sources (no VCS dependency in the packaged project)."""
    global _REV
    if _REV is None:
        h = hashlib.sha256()
        for f in sorted(Path(__file__).resolve().parents[1].rglob("*.py")):
            h.update(f.relative_to(config.ROOT).as_posix().encode()); h.update(f.read_bytes())
        _REV = h.hexdigest()[:12]
    return _REV

def jl(s):
    return json.loads(s) if isinstance(s, str) else s
