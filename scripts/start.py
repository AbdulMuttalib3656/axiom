#!/usr/bin/env python3
"""Start AXIOM locally: python scripts/start.py [--port 8000] [--open]. Serves the API and the pre-built UI from one process (127.0.0.1)."""
import argparse, os, sys, threading, time, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=None); ap.add_argument("--open", action="store_true", help="open the browser"); a = ap.parse_args()
    if a.port: os.environ["AXIOM_PORT"] = str(a.port)
    from axiom import config
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        print("note: frontend/dist is missing; only the API is served. Build the UI with: cd frontend && npm install && npm run build")
    url = f"http://127.0.0.1:{config.port()}"
    print(f"AXIOM {config.VERSION} listening on {url}  (database: {config.db_path()})")
    if a.open: threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    import uvicorn
    uvicorn.run("axiom.api.app:create_app", factory=True, host=os.environ.get("AXIOM_BIND", "127.0.0.1"), port=config.port(), log_level="warning")

if __name__ == "__main__":
    main()
