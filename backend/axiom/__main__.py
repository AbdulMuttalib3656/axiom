"""python -m axiom [serve]          run the local server
python -m axiom check ...         run one experiment for CI (see axiom/cli.py)"""
import sys

def main():
    if len(sys.argv) > 1 and sys.argv[1] not in ("serve",):
        from .cli import main as cli_main
        sys.exit(cli_main(sys.argv[1:]))
    from .server import serve
    serve()

if __name__ == "__main__":
    main()
