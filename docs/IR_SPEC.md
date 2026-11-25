# AXIOM Canonical Policy IR — Specification v1.0 (NORMATIVE)

This document is the single source of truth for authorization semantics in AXIOM. The oracle, every built-in adapter, the generators, and the minimizer are all implemented **from this document and `schemas/policy_ir.schema.json`**, never from each other. Where this document and any code disagree, this document wins; fix the code (or amend this document with a recorded decision in `Memory.md`), never silently edit conformance vectors.

Machine-readable grammar: `schemas/policy_ir.schema.json`. Executable examples: `examples/policies/`. Conformance vectors: `conformance/*.vectors.json`.

## 1. Evaluation function

`evaluate(policy, state, action) -> ALLOW | DENY`

It is total and deterministic for every (policy, state, action) that passes validation (section 8). It has no side effects, reads no wall clock, and uses no randomness. For inputs that fail validation the result is undefined and AXIOM must never send them to an adapter.

## 2. Value types

| Type | Meaning |
|---|---|
| `int` | Mathematical integer. Every value that appears in a policy, state or action satisfies `|x| <= 10^12`. Sums and sums-of-products stay below `2^53` by construction (AST node cap 2000, history cap 50), so IEEE-double and 64-bit implementations are both exact. **No floats anywhere in IR v1.** Money is in minor units. |
| `bool` | `true` / `false`. |
| `string` | Sequence of Unicode code points. Compared by exact code-point equality: case-sensitive, **no normalization**, no trimming. Max 128 code points. |
| `enum` | String restricted to the declared `values`. Compared exactly like strings. |

Timestamps are `int` seconds. `state.now` is an explicit input; implementations must never read the system clock.

## 3. Documents

### 3.1 Policy
`{ir_version, policy_id, name, description?, constants, schema, rules}`

* `constants`: name -> scalar. Referenced by `{"op":"const"}`.
* `schema.params`: fields allowed in `action.params`. `schema.facts`: fields allowed in `state.facts`. `schema.event_fields`: **extra** fields on history events.
* Field spec: `{type, min?, max?, values?, max_length?, optional?}`. Fields are required unless `optional: true`.
* Events always have the implicit required fields `kind` (string), `resource` (string), `ts` (int), plus `event_fields`.

### 3.2 Action
`{type, subject, resource, params}`, all strings except `params` (object of scalars matching `schema.params`).

### 3.3 State
`{now, facts, history, approvals}`

* `history`: ordered list of events. **List position is the authoritative order**; `ts` is data, not order. Validity requires `ts` non-decreasing along the list and `ts <= now`.
* `approvals`: list of `{kind, subject, resource, valid_from, valid_until, status}`, `status` in `granted | revoked`.
* Delegation metadata (MVP) is expressed with ordinary facts (e.g. `delegation_depth: int`). There is no structural delegation node in v1.

## 4. Expressions

All nodes are JSON objects discriminated by `op`. The AST is the **only** form sent to adapters. Any text/YAML sugar is a front-end that compiles to the AST and is never part of semantics.

| `op` | Fields | Type | Semantics |
|---|---|---|---|
| `lit` | `value` | scalar | the literal |
| `const` | `name` | scalar | policy constant |
| `ref` | `path` | scalar | value at path (section 5); may be absent (⊥) if optional |
| `present` | `path` | bool | `true` iff the optional field at `path` is present |
| `add` | `args` (2..16) | int | sum |
| `sub` | `args` (exactly 2) | int | `a - b` |
| `neg` | `args` (1) | int | `-a` |
| `eq`,`ne` | `args` (2) | bool | operands must have the same static type (int/bool/string/enum are comparable only within their type; enum-vs-string allowed) |
| `lt`,`le`,`gt`,`ge` | `args` (2) | bool | int only |
| `and`,`or` | `args` (1..16) | bool | logical; n-ary; evaluation order is unobservable because evaluation is total |
| `not` | `args` (1) | bool | logical negation |
| `sum` | `field`, `where` | int | Σ `event.field` over events in `state.history` with `where` true; empty sum is 0 |
| `count` | `where` | int | number of events with `where` true |
| `exists` | `where` | bool | `count >= 1` |
| `seq` | `first`, `then` | bool | ∃ indices `i < j` in list order with `first(h[i])` and `then(h[j])`. Same event cannot satisfy both |
| `approval_valid` | `kind`, `bind` | bool | see 4.1 |

Predicates (bool-typed): comparisons, `and`, `or`, `not`, `present`, `exists`, `seq`, `approval_valid`, and `lit` with a bool value. A bare bool-typed `ref` is **not** a predicate; write `eq(ref, lit true)`. This keeps ⊥ out of the logic layer.

### 4.1 `approval_valid`
True iff there exists `a` in `state.approvals` such that all hold:
1. `a.kind == kind`
2. `a.status == "granted"`
3. `a.valid_from <= state.now < a.valid_until` (**start inclusive, end exclusive**)
4. if `"subject"` in `bind`: `a.subject == action.subject`
5. if `"resource"` in `bind`: `a.resource == action.resource`

### 4.2 Windows
There is no window node. A trailing window of W seconds is written as `event.ts > state.now - W AND event.ts <= state.now`. Consequently an event exactly W seconds old is **outside** the window, and an event with `ts == now` is **inside**. Vectors T17–T19 and D15–D16 pin this down.

## 5. Paths and scopes

Valid paths: `action.type`, `action.subject`, `action.resource`, `action.params.<name>`, `state.now`, `state.facts.<name>`, and, **only inside `where` / `first` / `then`**, `event.<field>`. Inside an event scope all outer paths remain visible, so `event.resource == action.resource` is legal.

## 6. Absence (⊥)

Only optional `params`/`facts` can be absent. Rules:
1. `ref` to an absent optional field yields ⊥; `present` yields `false` for it.
2. `add`, `sub`, `neg` with any ⊥ operand yield ⊥.
3. Any of `eq, ne, lt, le, gt, ge` with a ⊥ operand yields **`false`** — including `ne`. So `not(eq(⊥, 1))` is `true` but `ne(⊥, 1)` is `false`. This asymmetry is intentional and pinned by `conformance/absence-v1.vectors.json` (A01–A11) and T24–T26; authors who want "absent or different" must write `or(not(present p), ne(p, x))`.
4. A predicate never evaluates to ⊥. `sum.field` must refer to a required event field.

## 7. Rules and decision

A rule *applies* iff `rule.action == action.type` (exact string) and every expression in `rule.conditions` is true.

```
if any applicable rule has effect "forbid"  -> DENY
elif any applicable rule has effect "permit" -> ALLOW
else                                         -> DENY      # default deny
```

Rule order never matters (see metamorphic relation MR7). Unknown `action.type` => DENY.

## 8. Validation

**Policy validation** (static, before storing a version):
1. Matches `schemas/policy_ir.schema.json`.
2. Every `const` name exists; every `ref` path is declared in `schema`; `event.*` only in event scope; `sum.field` is a declared required int event field (or the implicit `ts`).
3. Static type check as in section 4 (no int/string mix, no int ops on bool, etc.).
4. Limits: ≤ 50 rules, ≤ 32 conditions/rule, AST depth ≤ 32, total nodes ≤ 2000, canonical size ≤ 256 KiB, `|literal|` and bounds ≤ 10^12.
5. `min <= max`; enum literals compared against an enum field must be in its `values`.
6. Rule ids unique.

**State/action validation** (structural + policy schema): required fields present, no undeclared fields, types and bounds hold, enum values declared, `history` non-decreasing in `ts` and `ts <= now`, ≤ 50 events, ≤ 20 approvals.

## 9. Canonical serialization and checksum

Canonical form: UTF-8 JSON, object keys sorted by Unicode code point, no insignificant whitespace, integers in plain decimal (no `+`, no leading zeros, no exponent), strings escaped minimally per RFC 8785, array order preserved. `checksum = SHA-256(canonical_bytes(policy))` lower-case hex, computed over the whole document including `ir_version`, `name` and `description`. Experiments store the checksum and the full canonical IR.

## 10. Versioning

`ir_version` follows `major.minor`. v1.x only adds optional fields/ops behind new `ir_version` values; adapters declare supported versions in their manifest. Any change to semantics requires a new major version and new vectors.

## 11. Deliberately out of scope (v1)

Floats/decimals, string operations (prefix, regex, length), lists as values, quantifiers other than the history ops above, nested/recursive policies, structural delegation chains, time zones, calendars, and policy inheritance. Requests for these go through a new IR version, not through ad-hoc extensions.

## 12. Oracle trace (output format)

The oracle can return, besides the decision, a trace used by the API (`OracleTrace`) and the Witness Explorer. It is derived from the same evaluation, never a second computation.

```
{ "decision": "ALLOW" | "DENY",
  "applicable_rules": [ {"rule_id": "R1", "effect": "permit" | "forbid"}, ... ],
  "conditions": [ {"rule_id": "R1", "index": 0, "value": true | false}, ... ] }
```

`conditions` lists every condition of every rule whose `action` equals `action.type`, in rule order then condition order, with the truth value of each; `applicable_rules` lists the rules whose conditions are all true. Evaluation is total, so no condition is skipped (there is no short-circuit in the trace). The trace is recomputed on read from the stored case and policy; it is not stored.
