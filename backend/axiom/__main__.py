"""python -m axiom  — run the local server."""
import os
import uvicorn
from . import config

def main():
    host = os.environ.get("AXIOM_BIND", "127.0.0.1")
    uvicorn.run("axiom.api.app:create_app", factory=True, host=host, port=config.port(), log_level="warning")

if __name__ == "__main__":
    main()
