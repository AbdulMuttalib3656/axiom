# AXIOM Independence Plan (NORMATIVE)

"Independent" is only meaningful if it is defined and checkable. This document defines what AXIOM claims and what it explicitly does **not** claim.

## 1. What is shared, what is not

Shared by design: `schemas/policy_ir.schema.json`, the IR **data classes** (`axiom.ir.models`: pure data, no evaluation logic), the canonical serializer/checksum, and the conformance vectors.

Not shared: any evaluation, comparison, aggregation, window, absence, approval, or decision-combination logic.

## 2. Three execution paths

| Path | Package | Technique |
|---|---|---|
| Oracle | `axiom/oracle/` | direct recursive tree interpreter over the AST using Python ints |
| Adapter A | `axiom/adapters/ref_vm/` | compile to postfix bytecode; stack VM; **explicit ⊥ flag handling** on the VM stack |
| Adapter B | `axiom/adapters/ref_sql/` | compile to SQL over in-memory SQLite (history/approvals as tables); window/aggregate/seq expressed relationally; `ne`/⊥ per `IR_SPEC` §6 |
| (optional) Z3 | `axiom/verify/` | bounded SMT encoding, used only to verify fault detectability / equivalence and for witness search, never as a runtime oracle |

Built-in adapters A and B must not import from `axiom.oracle`, from each other, or from any shared helper that implements comparison/aggregate/window/⊥ semantics.

## 3. Enforced by tests, not by prose

1. **Import-graph test** (AST-walk, not grep): fails if `axiom.oracle`, `axiom.adapters.ref_vm`, `axiom.adapters.ref_sql` import each other or any module outside an allowlist (`axiom.ir.models`, `axiom.ir.canonical`, stdlib).
2. **Mutation-visibility test**: deliberately breaking the oracle's `<=` must fail oracle conformance and make A/B diverge from it; breaking A must not change B or the oracle (shows separate exercise).
3. **Conformance gate**: every path passes **all** vectors in `conformance/` (88 vectors across four files at handoff: transfer-v1 29, data-access-v1 30, deploy-v1 18, absence-v1 11) before any experiment may run.
4. **Tri-agreement gate**: exhaustive enumeration of the declared small domain (see §5) for the policies in `examples/policies/`; any disagreement among Oracle/A/B is a *build bug* resolved by `IR_SPEC.md`, recorded in `Memory.md`, and never "fixed" by editing a vector.
5. **Randomized tri-agreement**: ≥ 10,000 generated cases per example policy with zero Oracle/A/B disagreement before faults are introduced.

## 4. Build-process independence (the honest part)

A single builder produces all paths, so author-level independence is impossible. Mitigations the builder must follow and log in `Memory.md`:

* Implement the oracle first, **from `IR_SPEC.md` only**. Freeze it. Then implement A and B from `IR_SPEC.md` only, without opening the oracle source.
* Commit each path in separate commits; record the order.
* Report in `docs/12_LIMITATIONS.md`: "paths share an author, so correlated misreadings of the spec are possible; the conformance vectors, exhaustive enumeration and the SQL substrate reduce but do not eliminate that risk."
* Never describe the oracle as "formally verified" or "proven correct".

## 5. Verifying "equivalent" implementations

"Independently verified equivalent" is defined as **both** of:

1. **Equivalence by construction**: the variant is produced from the policy IR by an independent *semantics-preserving transformation* in `axiom/transforms/` (rule reordering, De Morgan rewrites, constant folding, `a<=b` ↔ `a<b+1`, conjunct reordering, `ne`↔`not eq` where ⊥-safe, alias constants, splitting a permit rule into two with disjoint conditions). Each transform has a written justification and its own unit tests.
2. **Bounded exhaustive agreement**: Oracle and variant agree on **every** point of the policy's declared small domain (`benchmarks/small_domains/<policy>.json`: finite value sets per field, history length ≤ 3, ≤ 2 approvals). This is evidence on a finite domain, not a proof.

If a transformed variant diverges from the oracle on any generated case, that is a **false divergence candidate**: triage it (transform bug, oracle bug, adapter bug) before counting; the metric reports raw counts and the triage outcome. Do not drop it from the denominator.

## 6. Detectability of faults

A fault is admitted to the benchmark only if an exhaustive enumeration of the small domain finds ≥ 1 distinguishing point (rules out equivalent mutants). Record the distinguishing point's *existence* only in a private file excluded from the generator inputs; do not feed it to the generator.
