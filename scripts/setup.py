#!/usr/bin/env python3
"""Create .venv and install the runtime requirements: python scripts/setup.py [--dev]. Needs network access once, for pip."""
import subprocess, sys, venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main() -> None:
    if sys.version_info < (3, 11): sys.exit("AXIOM needs Python 3.11 or newer.")
    vdir = ROOT / ".venv"
    if not vdir.exists(): print("creating .venv"); venv.create(vdir, with_pip=True)
    py = vdir / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    req = "requirements-dev.txt" if "--dev" in sys.argv else "requirements.txt"
    subprocess.check_call([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(ROOT / req)])
    print(f"\nDone. Start AXIOM with:  {py} scripts/start.py --open")

if __name__ == "__main__":
    main()
