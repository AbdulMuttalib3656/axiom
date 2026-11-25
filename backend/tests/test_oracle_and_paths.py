"""Conformance of the oracle and both independent implementations, plus independence gates (docs/INDEPENDENCE.md)."""
import ast, copy, json, pathlib
import pytest
from hypothesis import HealthCheck, given, settings, strategies as st
from axiom.adapters.builtin import all_builtins
from axiom.adapters.ref_sql import SqlEngine
from axiom.adapters.ref_vm import VmEngine
from axiom.generate import CaseGenerator
from axiom.ir.canonical import checksum
from axiom.ir.validate import validate_case
from axiom.oracle import Oracle
from conftest import load_policy

ORACLE, VM, SQL = Oracle(), VmEngine(), SqlEngine()

def test_vector_count(vectors): assert len(vectors) == 88

def test_oracle_conformance(vectors):
    for _, pol, v in vectors: assert ORACLE.evaluate(pol, v["state"], v["action"]) == v["expected"], v["id"]

def test_vm_conformance(vectors):
    for name, pol, v in vectors: assert VM.evaluate(name, pol, v["state"], v["action"]) == v["expected"], v["id"]

def test_sql_conformance(vectors):
    for name, pol, v in vectors: assert SQL.evaluate(name, pol, v["state"], v["action"]) == v["expected"], v["id"]

def test_trace_matches_decision(vectors):
    for _, pol, v in vectors:
        d, tr = ORACLE.evaluate_with_trace(pol, v["state"], v["action"])
        assert d == v["expected"] == tr["decision"]
        applicable = {a["rule_id"] for a in tr["applicable_rules"]}
        by_rule = {}
        for c in tr["conditions"]: by_rule.setdefault(c["rule_id"], []).append(c["value"])
        assert applicable == {r for r, vals in by_rule.items() if all(vals)}

def test_oracle_totality_on_generated_cases():
    for pid in ("transfer-v1", "data-access-v1", "deploy-v1", "absence-v1", "read-small-v1"):
        pol = load_policy(pid)
        for strat in ("random", "boundary"):
            g = CaseGenerator(pol, strat, 11)
            for i in range(1, 150):
                s, a = g.case(i); assert ORACLE.evaluate(pol, s, a) in ("ALLOW", "DENY")

def test_generated_cases_are_valid_and_reproducible():
    for pid in ("transfer-v1", "data-access-v1", "deploy-v1", "absence-v1"):
        pol = load_policy(pid)
        for strat in ("random", "boundary"):
            g1, g2 = CaseGenerator(pol, strat, 5), CaseGenerator(pol, strat, 5)
            for i in range(1, 120):
                s, a = g1.case(i)
                assert validate_case(pol, s, a) == [], (pid, strat, i)
                assert (s, a) == g2.case(i)
            assert g1.case(7) != CaseGenerator(pol, strat, 6).case(7)

def test_tri_agreement_random_cases():
    """Oracle, bytecode VM and SQL agree on generated cases (reduced counts here; the benchmark exercises the full 10,000-case form)."""
    for pid in ("transfer-v1", "data-access-v1", "deploy-v1", "absence-v1", "read-small-v1"):
        pol = load_policy(pid)
        for strat in ("random", "boundary"):
            g = CaseGenerator(pol, strat, 3)
            for i in range(1, 400):
                s, a = g.case(i); o = ORACLE.evaluate(pol, s, a)
                assert VM.evaluate(pid, pol, s, a) == o, (pid, i)
                assert SQL.evaluate(pid, pol, s, a) == o, (pid, i)

def test_exhaustive_small_domain_tri_agreement():
    from axiom.benchmark.domains import DOMAINS
    for pid, dom in DOMAINS.items():
        pol = load_policy(pid); n = 0
        for s, a in dom():
            n += 1
            if pid == "transfer-v1" and n % 8: continue          # subsample the largest domain to keep the suite fast
            o = ORACLE.evaluate(pol, s, a)
            assert VM.evaluate(pid, pol, s, a) == o and SQL.evaluate(pid, pol, s, a) == o

@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(seed=st.integers(0, 10**6), idx=st.integers(1, 5000), pid=st.sampled_from(["transfer-v1", "data-access-v1", "deploy-v1", "absence-v1"]), strat=st.sampled_from(["random", "boundary"]))
def test_property_generated_case_tri_agreement(seed, idx, pid, strat):
    pol = load_policy(pid); s, a = CaseGenerator(pol, strat, seed).case(idx)
    assert validate_case(pol, s, a) == []
    o = ORACLE.evaluate(pol, s, a); assert VM.evaluate(pid, pol, s, a) == o == SQL.evaluate(pid, pol, s, a)

# ---------------------------------------------------------------- independence gates
SRC = pathlib.Path(__file__).resolve().parents[1] / "axiom"
ALLOWED = {"axiom.ir.models", "axiom.ir.canonical"}

def imports(path: pathlib.Path, pkg: str) -> set[str]:
    out = set()
    for f in path.rglob("*.py"):
        mod_parts = ("axiom",) + f.relative_to(SRC).with_suffix("").parts
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.Import): out |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom):
                if n.level:
                    base = list(mod_parts[:-1]) if f.name != "__init__.py" else list(mod_parts[:-1])
                    base = base[: len(base) - (n.level - 1)]
                    out.add(".".join(base + ([n.module] if n.module else [])))
                    out |= {".".join(base + ([n.module] if n.module else []) + [a.name]) for a in n.names}
                else:
                    out.add(n.module or "")
    return out

@pytest.mark.parametrize("pkg,forbidden", [
    ("oracle", ("axiom.adapters", "axiom.faults", "axiom.transforms", "axiom.generate", "axiom.engine")),
    ("adapters/ref_vm", ("axiom.oracle", "axiom.adapters.ref_sql", "axiom.faults", "axiom.generate")),
    ("adapters/ref_sql", ("axiom.oracle", "axiom.adapters.ref_vm", "axiom.faults", "axiom.generate")),
])
def test_import_graph_independence(pkg, forbidden):
    imps = imports(SRC / pkg, pkg)
    bad = [i for i in imps if any(i == f or i.startswith(f + ".") for f in forbidden)]
    assert not bad, f"{pkg} imports {bad}"

def test_mutation_visibility():
    """Breaking one path changes only that path: a deliberately faulty VM diverges from the oracle and from SQL, which still agree."""
    import axiom.adapters.ref_vm.vm as vm
    pol = load_policy("transfer-v1"); g = CaseGenerator(pol, "boundary", 2)
    cases = [g.case(i) for i in range(1, 600)]
    base = [ORACLE.evaluate(pol, s, a) for s, a in cases]
    orig = vm.LE
    try:
        vm_le_branch = vm.run
        def faulty_run(code, state, action, ev, _orig=vm.run):
            code = tuple(((vm.LT if op == vm.LE else op), arg) if op == vm.LE else (op, arg) for op, arg in code)
            return _orig(code, state, action, ev)
        vm.run = faulty_run
        eng = VmEngine(); broken = [eng.evaluate("mut", pol, s, a) for s, a in cases]
    finally:
        vm.run = vm_le_branch
    sql = SqlEngine(); assert [sql.evaluate("mut", pol, s, a) for s, a in cases] == base
    assert broken != base

def test_no_dynamic_execution_in_source():
    banned = {"eval", "exec", "compile", "__import__"}
    for f in SRC.rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in banned and f.name != "compiler.py":
                raise AssertionError(f"{f}: {n.func.id}()")
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id in ("pickle", "marshal"):
                raise AssertionError(f"{f}: pickle/marshal")
        text = f.read_text()
        assert "yaml.load(" not in text and "shell=True" not in text, f
