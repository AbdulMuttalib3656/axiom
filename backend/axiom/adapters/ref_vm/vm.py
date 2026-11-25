from __future__ import annotations
from .compiler import *      # opcodes

class _Bot:
    """Absence marker (the VM's own; not shared with any other path)."""
    __slots__ = ()
BOT = _Bot()

def run(code, state, action, ev) -> object:
    st: list = []
    push, pop = st.append, st.pop
    for op, arg in code:
        if op == PUSH: push(arg)
        elif op == LOAD_NOW: push(state["now"])
        elif op == LOAD_A_TYPE: push(action["type"])
        elif op == LOAD_A_SUBJ: push(action["subject"])
        elif op == LOAD_A_RES: push(action["resource"])
        elif op == LOAD_PARAM: push(action["params"].get(arg, BOT))
        elif op == LOAD_FACT: push(state["facts"].get(arg, BOT))
        elif op == LOAD_EV: push(ev[arg])
        elif op == PRESENT_PARAM: push(arg in action["params"])
        elif op == PRESENT_FACT: push(arg in state["facts"])
        elif op == ADD:
            vals = st[-arg:]; del st[-arg:]
            push(BOT if any(v is BOT for v in vals) else sum(vals))
        elif op == SUB:
            b = pop(); a = pop(); push(BOT if (a is BOT or b is BOT) else a - b)
        elif op == NEG:
            a = pop(); push(BOT if a is BOT else -a)
        elif op in (EQ, NE, LT, LE, GT, GE):
            b = pop(); a = pop()
            if a is BOT or b is BOT: push(False)
            elif op == EQ: push(a == b)
            elif op == NE: push(a != b)
            elif op == LT: push(a < b)
            elif op == LE: push(a <= b)
            elif op == GT: push(a > b)
            else: push(a >= b)
        elif op == AND:
            vals = st[-arg:]; del st[-arg:]; push(all(vals))
        elif op == OR:
            vals = st[-arg:]; del st[-arg:]; push(any(vals))
        elif op == NOT: push(not pop())
        elif op in (AGG_SUM, AGG_COUNT, AGG_EXISTS):
            field, sub = arg
            total = 0; cnt = 0
            for h in state["history"]:
                if run(sub, state, action, h):
                    cnt += 1
                    if op == AGG_SUM: total += h[field]
            push(total if op == AGG_SUM else cnt if op == AGG_COUNT else cnt > 0)
        elif op == SEQ:
            fa, tb = arg; hist = state["history"]; found = False
            for i in range(len(hist)):
                if run(fa, state, action, hist[i]):
                    for j in range(i + 1, len(hist)):
                        if run(tb, state, action, hist[j]): found = True; break
                if found: break
            push(found)
        elif op == APPROVAL:
            kind, bind = arg; now = state["now"]; ok = False
            for a in state["approvals"]:
                if a["kind"] != kind or a["status"] != "granted": continue
                if not (a["valid_from"] <= now and now < a["valid_until"]): continue
                if "subject" in bind and a["subject"] != action["subject"]: continue
                if "resource" in bind and a["resource"] != action["resource"]: continue
                ok = True; break
            push(ok)
        else:
            raise ValueError(f"bad opcode {op}")
    return pop()

def decide(prog, state, action) -> str:
    permit = False
    atype = action["type"]
    for rtype, effect, conds in prog:
        if rtype != atype: continue
        if all(run(c, state, action, None) for c in conds):
            if effect == "forbid": return "DENY"
            permit = True
    return "ALLOW" if permit else "DENY"
