from __future__ import annotations
import sqlite3
from .compiler import SqlCompiler

class _Prepared:
    def __init__(self, policy: dict):
        c = SqlCompiler(policy)
        self.conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        for stmt in c.ddl(): self.conn.execute(stmt)
        self.sql = c.decision_sql()
        self.params, self.facts, self.extra = c.params, c.facts, c.event_extra
        self.ctx_sql = f"INSERT INTO ctx VALUES ({','.join('?' * (4 + len(self.params) + len(self.facts)))})"
        self.hist_sql = f"INSERT INTO hist VALUES ({','.join('?' * (4 + len(self.extra)))})"

class SqlEngine:
    """Compile-once, run-many engine using SQLite."""
    def __init__(self):
        self._cache: dict[str, _Prepared] = {}
    def evaluate(self, key: str, policy: dict, state: dict, action: dict) -> str:
        p = self._cache.get(key)
        if p is None:
            if len(self._cache) > 16: self._cache.clear()
            p = self._cache[key] = _Prepared(policy)
        c = p.conn
        c.execute("DELETE FROM ctx"); c.execute("DELETE FROM hist"); c.execute("DELETE FROM appr")
        facts, params = state["facts"], action["params"]
        c.execute(p.ctx_sql, [state["now"], action["type"], action["subject"], action["resource"]] + [params.get(k) for k in p.params] + [facts.get(k) for k in p.facts])
        if state["history"]:
            c.executemany(p.hist_sql, [[i, h["kind"], h["resource"], h["ts"]] + [h[k] for k in p.extra] for i, h in enumerate(state["history"])])
        if state["approvals"]:
            c.executemany("INSERT INTO appr VALUES (?,?,?,?,?,?)", [[a["kind"], a["subject"], a["resource"], a["valid_from"], a["valid_until"], a["status"]] for a in state["approvals"]])
        r = c.execute(p.sql).fetchone()[0]
        return "ALLOW" if r == 1 else "DENY"
