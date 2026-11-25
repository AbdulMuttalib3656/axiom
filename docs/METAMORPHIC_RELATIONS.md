# Metamorphic Relations (NORMATIVE catalogue)

A relation is **applied to a policy only if its static applicability check passes**. Checks are conservative: if the analysis cannot prove applicability the relation is skipped for that policy and the skip is recorded. Notation: `d(P,S,A)` = decision.

A violation is recorded against the implementation that produced the violating pair. The **oracle is subjected to every applicable relation too**; an oracle violation is a build-blocking spec/oracle bug (the relations are derived from `IR_SPEC.md`, so they should hold of any correct evaluator).

Polarity analysis (used below): label each occurrence of a path in a condition as *positive* or *negative* by counting enclosing `not`s plus, for rules with `effect: forbid`, one extra inversion (a forbid condition holding causes DENY). Comparisons `le/lt` with the path on the left (or `ge/gt` on the right) are "upper-bounding".

| ID | Statement | Applicability (all must hold) | Transform |
|---|---|---|---|
| MR1 resource renaming | `d(P,S,A) = d(P',S',A')` | none beyond injectivity: IR only supports equality on strings, so a consistent bijective renaming of resource/subject strings in state, action **and** policy literals preserves decisions | rename via bijection σ applied to every string occurrence of the chosen domain (resources or subjects) in P, S, A; enum-typed fields are never renamed |
| MR2 amount monotonicity | if `d=DENY` at `v` then `d=DENY` at any `v' ≥ v` | param/fact/event field `v` is int; every occurrence in permit-rule conditions is positive and upper-bounding (or inside `add` with positive sign into an upper-bounding comparison); no occurrence in any forbid rule, in `eq`/`ne`, under `neg`/`sub` right-hand side, or inside a `sum.where`; the `sum.field` over `v` counts as upper-bounding | increase `v` by δ ≥ 0 |
| MR3 prerequisite flip | flipping a required bool fact from `true` to `false` cannot turn DENY into ALLOW | **Skipped by default**: bool prerequisites interact with forbid rules, `not`, and `or` in ways that make the naive "removing a prerequisite" relation unsound. Enabled only for a bool fact `f` whose every occurrence is `eq(f, lit true)` in a positive position of permit conditions and absent from forbid rules: then flipping `true→false` can only turn ALLOW into DENY | set `f` to false; assert no `DENY→ALLOW` |
| MR4 evidence expiry | advancing `now` cannot turn DENY into ALLOW | `state.now` occurs **only** inside `approval_valid`-implied validity (i.e. the policy has no `ref state.now`, so no windows) and no forbid depends on approvals; and no approval has `valid_from > now` at the start (else advancing could make it valid) | add δ ≥ 0 to `now` and **also** keep history timestamps ≤ now |
| MR5 irrelevant field invariance | decision unchanged | the changed field is never referenced by any condition (static reference analysis over paths, `sum.field`, and `event.*`); includes extra history events whose `kind` matches no `where` literal | change/insert/delete the unreferenced field or event |
| MR6 history padding | decision unchanged | every `where`/`first`/`then` predicate in the policy contains a top-level conjunct `eq(event.kind, lit K)`; the inserted event has a `kind` outside the policy's literal K set; the insertion keeps `ts` ordering valid | insert event |
| MR7 rule permutation | decision unchanged | always (combination is order-independent by §7) | permute rules, and permute `conditions` within a rule |
| MR8 constant aliasing | decision unchanged | always | replace `const` nodes by their literal values (or vice versa) |

MR3 is intentionally written with its caveat: the master prompt's example "removing a required prerequisite must not create unexplained ALLOW" is only valid under the stated narrow conditions. The builder must implement MR3 as the narrowed form in the last column and must not apply it elsewhere.

Each relation ships with: formal statement (above), applicability analyzer, transformer, a unit test with a policy where it applies and one where it is **correctly skipped**, and an intentionally violating faulty adapter proving the relation can fail.

Bookkeeping: metamorphic cases consume the experiment's case budget, are tagged `origin=metamorphic` with `mr_id` and `parent_case_id`, and a `metamorphic_violation` finding stores both cases.
