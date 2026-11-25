from .compiler import compile_policy
from .vm import decide

class VmEngine:
    """Compile-once, run-many engine for the bytecode VM."""
    def __init__(self):
        self._cache: dict[str, list] = {}
    def evaluate(self, key: str, policy: dict, state: dict, action: dict) -> str:
        prog = self._cache.get(key)
        if prog is None:
            if len(self._cache) > 64: self._cache.clear()
            prog = self._cache[key] = compile_policy(policy)
        return decide(prog, state, action)
