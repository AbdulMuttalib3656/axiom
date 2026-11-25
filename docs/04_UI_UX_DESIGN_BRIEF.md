# AXIOM — UI / UX Design Brief (NORMATIVE)

AXIOM should look like an internal tool that a security or infrastructure team actually uses: dense, quiet, precise. The reference is a debugger or a log explorer, not a marketing site.

## It must not look like
A generic SaaS template, a chatbot, a landing page, a dashboard of oversized rounded cards, a purple/gradient "AI" interface, a glassmorphism demo, or a student project. No decorative gradients, no hero text, no illustration, no fake activity feeds, no fake percentages, no "score" widgets. If a number is shown, it came from a stored row.

## Principles
1. **Tables and structured views first.** Cases, findings, adapters, experiments and versions are tables. Cards are used only where an object has no tabular form.
2. **Show evidence, not summaries.** A divergence is shown as the exact state, action, oracle trace and adapter outcome.
3. **Truthful states.** Every metric has one of `Configured / Executed / Measured / Not measured`; an empty database shows empty states, not sample data.
4. **Keyboard-first.** Everything in the golden path is reachable without a pointer; visible focus rings; `/` focuses the table filter; `g` then a letter navigates between pages.
5. **Terminology matches the research docs** (oracle, adapter, divergence, witness, finding, seed, boundary, metamorphic relation) and `UI_COPY.md`.

## Layout
Fixed left rail (200 px, text labels, no icon-only items), top bar with page title and the current policy/experiment context, content area with a 12-column grid at ≥ 1280 px. Tables use full width; side panels (case detail, finding detail) open on the right at 40% width and are dismissible with `Esc`. Base unit 4 px; spacing 4/8/12/16/24. Radius 4 px; 1 px borders; no shadows except for popovers.

## Typography
Self-hosted `Inter` for UI (13 px body, 12 px table cells, 20 px page titles, no larger) and `JetBrains Mono` for IDs, checksums, JSON, rule ids and numbers in diffs. Tabular numerals in all numeric columns. Sentence case everywhere.

## Colour (tokens; dark default, light supported)
| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#0F1216` | `#F7F8FA` | page |
| `--surface` | `#161B21` | `#FFFFFF` | tables, panels |
| `--surface-2` | `#1D232B` | `#EEF0F3` | header rows, hover |
| `--border` | `#2B333D` | `#D4D9E0` | dividers |
| `--text` | `#E4E8EE` | `#171B21` | primary text |
| `--text-muted` | `#9AA4B2` | `#586270` | secondary text |
| `--accent` | `#6EA8FE` | `#1F5FBF` | links, focus, primary button |
| `--allow` | `#4CC38A` | `#17794D` | Allow |
| `--deny` | `#F0766C` | `#B2362D` | Deny |
| `--diverge` | `#E8B04A` | `#855700` | decision differs |
| `--neutral-state` | `#8FA3B8` | `#586270` | error, not measured |
One accent colour. Contrast ≥ 4.5:1 for text and 3:1 for UI components, checked by a script in CI. **State is never colour-only**: `✓ Allow`, `✕ Deny`, `≠ Differs`, `! Error`, each with text.

## Components (all required, none stubbed)
1. **Data table**: 32 px rows, sticky header, column sort, column visibility, virtualised, cursor pagination, filter bar bound to the endpoint's query parameters, empty and error rows.
2. **Policy editor**: rule list on the left (permit/forbid, action, conditions as readable expressions), canonical IR JSON on the right with line numbers, validation errors listed under the editor and anchored to the node path (`rules[0].conditions[2]`), checksum and version shown. Edits create a new version on Save; versions are immutable.
3. **Single-case evaluator**: state and action as structured forms with JSON toggle; results table with oracle row first, then each adapter, then the oracle trace (conditions with true/false).
4. **Run console**: determinate progress bar from `Progress.done/total`, counters (cases, differing, errors), phase label, elapsed time, Cancel. No animation other than the bar.
5. **Case panel**: state, action (JSON viewer with copy), oracle trace, per-adapter outcome table (outcome, error kind, duration), related findings.
6. **Witness Explorer**: three columns — original case, minimized case with removed items struck through and changed values shown as `4501 → 1`, and the oracle trace beside the adapter outcome; header shows size before/after, evaluations used, `1-minimal` / `Stopped at budget`, reproduction status; Reproduce and Copy as JSON.
7. **Agreement matrix**: adapters as rows and columns; each cell shows agree / differ / error counts; clicking opens `listCases` filtered to that pair; row 0 is the oracle.
8. **Metric row**: label, value, state chip, provenance on hover (experiment id, seed, manifest hash).
9. **Adapter table**: name, version, kind, category (Reference / Seeded fault / Equivalent variant / External), health, last check, enabled switch; details panel with manifest capabilities and last conformance result.

## Motion and responsiveness
No decorative motion; 120 ms opacity transitions on panels; respect `prefers-reduced-motion`. ≥ 1280 px full layout; 768–1279 px collapsible rail and full-screen panels; < 768 px tables become stacked rows with the same fields. Tested at 1440, 1024 and 390 px.

## Accessibility
WCAG 2.2 AA targets: semantic table markup, labelled form controls, error text associated with fields, focus management on panel open/close, no information by colour alone, text resizable to 200%.

## Interaction rules
Destructive actions use a confirm dialog naming the object and what else will be removed. Long operations show their phase and can be cancelled. Errors show the API `error.message` and, for validation errors, the `details[].path`. Optional Groq actions are hidden (not disabled-with-marketing-copy) when no key is configured.
