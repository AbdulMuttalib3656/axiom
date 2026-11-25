"""Single background worker: one experiment or benchmark suite at a time (docs/RUNTIME_AND_LIMITS.md)."""
from __future__ import annotations
import logging, queue, threading
from ..db.database import Database, now_iso
from ..adapters.registry import AdapterPool
from .executor import Executor
from . import service

log = logging.getLogger("axiom.worker")

class Worker:
    def __init__(self, db: Database, pool: AdapterPool):
        self.db, self.pool = db, pool
        self.q: "queue.Queue[tuple[str, str] | None]" = queue.Queue()
        self.active: tuple[str, str] | None = None
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._loop, name="axiom-worker", daemon=True)
        self.executor = Executor(db, pool)
        self.benchmark_runner = None
        self.recover()

    def recover(self) -> None:
        self.db.x("UPDATE experiments SET status='failed', partial=1, phase=NULL, error='interrupted', completed_at=? WHERE status IN ('running')", (now_iso(),))
        self.db.x("UPDATE benchmark_suites SET status='failed', error='interrupted', completed_at=? WHERE status='running'", (now_iso(),))

    def start(self) -> None:
        if not self.thread.is_alive(): self.thread.start()

    def busy(self) -> bool:
        with self.lock: return self.active is not None or not self.q.empty()

    def submit(self, kind: str, id_: str) -> None:
        self.q.put((kind, id_))

    def stop(self) -> None:
        self.q.put(None)

    def _loop(self) -> None:
        while True:
            job = self.q.get()
            if job is None: return
            with self.lock: self.active = job
            kind, id_ = job
            try:
                if kind == "experiment":
                    self.executor.run(id_, lambda fid, opts: service.minimize_finding(self.db, self.pool, fid, opts))
                elif kind == "benchmark" and self.benchmark_runner:
                    self.benchmark_runner.run(id_)
            except Exception:
                log.exception("job %s failed", job)
            finally:
                with self.lock: self.active = None
