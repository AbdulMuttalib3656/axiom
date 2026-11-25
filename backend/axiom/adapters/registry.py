"""Adapter registry: seeds built-ins into the database and builds live adapter instances from stored rows."""
from __future__ import annotations
import json, threading
from ..db.database import Database, jdumps, new_id, now_iso
from .base import Adapter
from .builtin import all_builtins, builtin
from .remote import HttpAdapter, ProcessAdapter

def seed_builtins(db: Database) -> None:
    with db.tx():
        for name, a in all_builtins().items():
            if db.one("SELECT 1 FROM adapters WHERE name=? AND version=?", (name, a.version)): continue
            db.x("INSERT INTO adapters(id,name,version,kind,category,enabled,description,config_json,manifest_json,health,last_check_at,last_check_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (new_id(), name, a.version, "builtin", a.category, 1, a.description, "{}", jdumps(a.manifest()), "healthy", None, None, now_iso()))

class AdapterPool:
    """Caches live adapter instances by adapter id (one process per external process-adapter)."""
    def __init__(self):
        self._by_id: dict[str, Adapter] = {}
        self._lock = threading.Lock()

    def get(self, row) -> Adapter:
        with self._lock:
            a = self._by_id.get(row["id"])
            if a is not None: return a
            cfg = json.loads(row["config_json"])
            if row["kind"] == "builtin":
                a = builtin(row["name"])
                if a is None: raise KeyError(f"unknown built-in adapter {row['name']}")
            elif row["kind"] == "http": a = HttpAdapter(row["name"], row["version"], cfg)
            else: a = ProcessAdapter(row["name"], row["version"], cfg)
            if row["kind"] != "builtin" and row["manifest_json"]: a._manifest = json.loads(row["manifest_json"])
            self._by_id[row["id"]] = a
            return a

    def drop(self, adapter_id: str) -> None:
        with self._lock:
            a = self._by_id.pop(adapter_id, None)
        if a: a.close()

    def close_all(self) -> None:
        with self._lock:
            items, self._by_id = list(self._by_id.values()), {}
        for a in items: a.close()
