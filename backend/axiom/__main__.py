"""python -m axiom [serve]          run the local server
python -m axiom check ...         run one experiment for CI (see axiom/cli.py)"""
import sys

def main():
    if len(sys.argv) > 1 and sys.argv[1] not in ("serve",):
        from .cli import main as cli_main
        sys.exit(cli_main(sys.argv[1:]))
    import uvicorn
    from . import config
    if config.bind_host() not in ("127.0.0.1", "localhost", "::1") and not config.allowed_server_hosts() - {"127.0.0.1", "localhost", "::1", "[::1]"}:
        print(f"note: AXIOM_BIND={config.bind_host()} without AXIOM_ALLOWED_HOSTS: only requests addressed to localhost/127.0.0.1 are accepted "
              "(fine for Docker port mapping on this machine).", file=sys.stderr)
    uvicorn.run("axiom.api.app:create_app", factory=True, host=config.bind_host(), port=config.port(), log_level="warning")

if __name__ == "__main__":
    main()
