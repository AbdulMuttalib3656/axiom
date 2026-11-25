// Starts the REAL AXIOM backend (python -m axiom) on a free port with a temporary database for the whole test run. No mocks.
import { spawn, ChildProcess } from 'node:child_process';
import { existsSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

let child: ChildProcess | undefined;

export default async function setup() {
  const port = 18000 + Math.floor(Math.random() * 1500);
  const dir = mkdtempSync(join(tmpdir(), 'axiom-e2e-'));
  const backend = resolve(__dirname, '../../backend');
  // Prefer the project virtualenv created by scripts/setup.py; fall back to the system interpreter.
  const venvPy = resolve(__dirname, '../../.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  const py = process.env.AXIOM_PYTHON ?? (existsSync(venvPy) ? venvPy : process.platform === 'win32' ? 'python' : 'python3');
  child = spawn(py, ['-m', 'axiom'], {
    cwd: backend, stdio: ['ignore', 'ignore', 'inherit'],
    env: { ...process.env, PYTHONPATH: backend, AXIOM_DB_PATH: join(dir, 'e2e.db'), AXIOM_REPORTS_DIR: join(dir, 'reports'), AXIOM_PORT: String(port), GROQ_API_KEY: '' },
  });
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`${base}/api/v1/health`); if (r.ok) break; } catch { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 200));
    if (i === 99) throw new Error('AXIOM backend did not start for the frontend tests');
  }
  process.env.AXIOM_TEST_BASE = base;
  return async () => { child?.kill(); };
}
