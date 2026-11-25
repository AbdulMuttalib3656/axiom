"""Implementation A: compile the policy AST to postfix bytecode (list of (opcode, arg) tuples).

Path 2 of 3. Imports nothing from axiom.oracle or axiom.adapters.ref_sql.
Absence (bottom) is a dedicated stack value handled explicitly by each instruction.
"""
from __future__ import annotations

# opcodes
PUSH, LOAD_NOW, LOAD_A_TYPE, LOAD_A_SUBJ, LOAD_A_RES, LOAD_PARAM, LOAD_FACT, LOAD_EV, PRESENT_PARAM, PRESENT_FACT = range(10)
ADD, SUB, NEG, EQ, NE, LT, LE, GT, GE, AND, OR, NOT = range(10, 22)
AGG_SUM, AGG_COUNT, AGG_EXISTS, SEQ, APPROVAL = range(22, 27)

_CMP = {"eq": EQ, "ne": NE, "lt": LT, "le": LE, "gt": GT, "ge": GE}

def _path_instr(path: str):
    if path == "action.type": return (LOAD_A_TYPE, None)
    if path == "action.subject": return (LOAD_A_SUBJ, None)
    if path == "action.resource": return (LOAD_A_RES, None)
    if path == "state.now": return (LOAD_NOW, None)
    if path.startswith("action.params."): return (LOAD_PARAM, path[14:])
    if path.startswith("state.facts."): return (LOAD_FACT, path[12:])
    return (LOAD_EV, path[6:])                         # event.<field>

def compile_expr(n: dict, consts: dict, out: list) -> None:
    op = n["op"]
    if op == "lit": out.append((PUSH, n["value"]))
    elif op == "const": out.append((PUSH, consts[n["name"]]))
    elif op == "ref": out.append(_path_instr(n["path"]))
    elif op == "present":
        kind, name = _path_instr(n["path"])
        out.append((PRESENT_PARAM if kind == LOAD_PARAM else PRESENT_FACT, name))
    elif op in ("add",):
        for a in n["args"]: compile_expr(a, consts, out)
        out.append((ADD, len(n["args"])))
    elif op == "sub":
        for a in n["args"]: compile_expr(a, consts, out)
        out.append((SUB, None))
    elif op == "neg":
        compile_expr(n["args"][0], consts, out); out.append((NEG, None))
    elif op in _CMP:
        for a in n["args"]: compile_expr(a, consts, out)
        out.append((_CMP[op], None))
    elif op in ("and", "or"):
        for a in n["args"]: compile_expr(a, consts, out)
        out.append((AND if op == "and" else OR, len(n["args"])))
    elif op == "not":
        compile_expr(n["args"][0], consts, out); out.append((NOT, None))
    elif op in ("sum", "count", "exists"):
        sub: list = []; compile_expr(n["where"], consts, sub)
        out.append((AGG_SUM if op == "sum" else AGG_COUNT if op == "count" else AGG_EXISTS, (n.get("field"), tuple(sub))))
    elif op == "seq":
        a: list = []; b: list = []
        compile_expr(n["first"], consts, a); compile_expr(n["then"], consts, b)
        out.append((SEQ, (tuple(a), tuple(b))))
    elif op == "approval_valid":
        out.append((APPROVAL, (n["kind"], tuple(n["bind"]))))
    else:
        raise ValueError(f"unknown op {op}")

def compile_policy(policy: dict) -> list:
    """-> list of (action_type, effect, [code, ...]) ; one code list per condition."""
    consts = policy["constants"]
    prog = []
    for r in policy["rules"]:
        conds = []
        for c in r["conditions"]:
            code: list = []; compile_expr(c, consts, code); conds.append(tuple(code))
        prog.append((r["action"], r["effect"], tuple(conds)))
    return prog
