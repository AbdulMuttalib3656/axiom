# Runtime, Packaging and Numeric Limits (NORMATIVE)

## Stack (pinned choices; builder pins exact versions in lock files)
Backend: Python ≥ 3.11 (developed and tested on 3.12), FastAPI, `sqlite3` from the standard library with numbered SQL migrations (`backend/axiom/db/migrations/`; SQLAlchemy was not used), `jsonschema`, PyYAML `safe_load` only, `httpx`. Hypothesis is used in the test-suite for property tests; runtime case generation uses a seeded `random.Random` so the same seed gives the same cases across library versions. `z3-solver` is not used. Frontend: React 18, TypeScript 5, Vite, React Router, TanStack Query, plain CSS with design tokens (`frontend/src/styles.css`), Vitest + Testing Library. No UI kit that imposes a generic look. The frontend API client is generated from `contracts/openapi.yaml`.

## Packaging and "offline"
* "Core works offline" means **at runtime**. Installing the Python dependencies needs network access once (`pip install -r requirements.txt`). A pre-populated `wheelhouse/` is not shipped because wheels are platform-specific; `pip download -r requirements.txt -d wheelhouse` on the target platform creates one for later offline installs.
* The frontend is **pre-built** into `frontend/dist` inside the ZIP and served by FastAPI `StaticFiles`; Node is needed only to rebuild. Fonts are self-hosted (OFL-licensed `woff2`), no CDN/Google Fonts.
* Windows-first: provide `scripts/*.ps1` and `scripts/*.sh`; use `pathlib` everywhere; no symlinks; keep every path < 200 chars; zip entries use `/`; verify by extracting to a path containing a space.
* Default bind `127.0.0.1:8000`; CORS allows only same-origin and the Vite dev origin `http://localhost:5173`.

## Execution model
Single in-process worker thread + job queue; **one running experiment at a time**; SQLite `PRAGMA foreign_keys=ON; journal_mode=WAL; busy_timeout=5000`. Progress persisted every 50 cases. Cancellation is a flag checked between cases. On startup, experiments left in `running` become `failed` with `error='interrupted'`. `POST /experiments/{id}/run` returns `202` immediately.

## Limits (hard caps; API returns `422 limit_exceeded`)
| Item | Default | Max |
|---|---|---|
| cases per experiment | 1,000 | 100,000 |
| experiment wall-time | 15 min | 60 min |
| adapters per experiment | 2 | 5 |
| policy canonical size / rules / nodes / depth | — | 256 KiB / 50 / 2000 / 32 |
| history events / approvals per state | — | 50 / 20 |
| request body | — | 1 MiB |
| adapter call timeout | 2 s | 10 s |
| minimizer budget | 2000 evals / 10 s | 20,000 evals / 60 s |
| stored `metadata` per result | — | 2 KiB |
| list endpoints page size | 50 | 500 |

## Environment variables (all optional)
| Variable | Meaning |
|---|---|
| `GROQ_API_KEY` | optional provider key (see `API_KEYS.md`); unset by default |
| `AXIOM_ADAPTER_ALLOWED_HOSTS` | comma-separated extra hosts HTTP adapters may use (default: loopback only) |
| `AXIOM_DB_PATH`, `AXIOM_PORT` | database file and port overrides |
| `AXIOM_BIND` | listen address (default `127.0.0.1`); `0.0.0.0` inside a container |
| `AXIOM_ALLOWED_HOSTS` | comma-separated extra Host-header values the API accepts (default: loopback only). Required whenever the UI is reached by a non-loopback name |
| `AXIOM_AUTH` | `user:password` for HTTP Basic authentication of the UI and API (password ≥ 8 characters). Required for any non-loopback bind |
| `AXIOM_ALLOW_UNAUTHENTICATED` | `1` allows a non-loopback bind without `AXIOM_AUTH`; only for ports published on loopback (docker-compose default) |
| `AXIOM_FORWARDED_ALLOW_IPS` | proxy addresses whose `X-Forwarded-*` headers are trusted (default `127.0.0.1`) |
| `OPA_PATH` | path to the `opa` binary used by `adapters_example/opa_adapter.py` (default: `adapters_example/bin/opa[.exe]`, then `PATH`) |

`.env.example` lists the deployment variables; a `.env` file in the repository root is read at startup (real environment variables win).
