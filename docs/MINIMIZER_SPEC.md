# Witness Minimizer Specification (NORMATIVE)

## 1. Interesting-ness predicate
Given `(policy, state, action, adapter)`:
`P(state, action) = both outcomes ∈ {ALLOW, DENY} ∧ oracle ≠ adapter`.
Optional strict mode keeps the **direction** (`over_permissive` = adapter ALLOW / oracle DENY, or `over_restrictive`). Default: strict.

## 2. Validity
Every candidate is validated (IR_SPEC §8: bounds, enum values, `history` non-decreasing with `ts ≤ now`, caps) **before** evaluation. Invalid candidates are discarded without evaluating, so the minimizer never reports a witness the oracle or adapter could treat as undefined input.

## 3. Passes (fixed order, deterministic; loop until a full round makes no progress or a budget is hit)
1. **History ddmin**: classic delta debugging over `history` (remove chunks, then single events), keeping order.
2. **Approvals ddmin**: same over `approvals`.
3. **Drop optionals**: remove each optional fact/param if `P` holds.
4. **Canonicalize values**: replace each fact/param by the schema default (`0` or the nearest bound to 0 for int, `false`, first enum value, `""`→ shortest allowed) if `P` holds.
5. **Numeric shrink**: for each int, binary-search toward the target set `{0, nearest policy-constant ± {0,1}, bound edges}` while `P` holds; also try shifting `now` and every `ts/valid_*` jointly by a constant to the smallest valid magnitude (preserves relative structure).
6. **Identifier canonicalization**: rename subjects/resources to `s1,s2,…` / `r1,r2,…` via bijection if `P` holds (applies MR1, so it is decision-preserving by construction for the oracle).
7. **Policy shrink (optional, separate artifact)**: delete rules/conditions while `P` holds. Stored as `minimized_policy`, because it changes the policy; the UI labels it "policy-reduced witness".

## 4. Budgets and honesty
Defaults: ≤ 2000 predicate evaluations and ≤ 10 s per witness. Result field `minimality`:
* `one_minimal` — a full round of passes 1–4 made no progress (no single history event, approval or optional field can be removed, no value canonicalized);
* `budget_exhausted` — stopped by budget;
* never "globally minimal". Optional bounded Z3 search may upgrade a result to `minimal_in_searched_space` and must report the searched space.

## 5. Output
`original_case_id`, minimized state/action (and policy if pass 7 ran), `size_before`, `size_after`, `evals_used`, `wall_ms`, `minimality`, and `reproduction_status`. **Size** = `n_facts_present + n_params + 2·n_events + 2·n_approvals`; also store the vector of components. Minimization ratio = `size_after / size_before`.

## 6. Reproduction
After minimization, re-run the full differential on the minimized case 3 times: `reproduced` (3/3 diverge), `flaky` (1–2/3), `not_reproduced` (0/3, treated as a minimizer or adapter bug and shown prominently).

## 7. Tests
Property tests: output always satisfies `P` and validity; output size ≤ input size; deterministic for fixed input; idempotent (minimizing a minimized witness changes nothing, within `one_minimal`); seeded-fault examples shrink to the known small cases.
