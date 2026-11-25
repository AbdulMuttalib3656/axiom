# AXIOM — Research Methodology

Every report and document keeps five things apart. Nothing moves from one group to another without evidence.

## A. Established prior work
Differential testing, property-based testing, metamorphic testing, delta debugging, mutation analysis of access-control policies, formal and SMT-based policy analysis, and verification-guided development of an authorization engine are established. Sources, each checked against a primary or authoritative page, are listed in `RELATED_WORK.md` with their verification status. AXIOM does not claim any of these as its own.

## B. AXIOM's engineering implementation
A small canonical authorization IR with explicit boundary semantics; an independent deterministic oracle; two independent built-in implementations plus seeded-fault and equivalent variants; a language-neutral adapter protocol; boundary-directed generation derived from the IR; metamorphic relations with static applicability checks; witness minimization; a frozen fault manifest; persistence and a UI. This is engineering, described in the other documents.

## C. Hypotheses (not results)
* **H1** — For T2 and T3 faults (state-dependent and rare-condition), boundary-directed generation detects faults in fewer cases than uniform random generation at equal budget.
* **H2** — Minimization reduces the size of divergent cases. (Whether this improves human auditability is **not** tested; only size is measured.)
* **H3** — Heterogeneous implementations written against the same prose requirement can disagree at boundaries; shown only by existence examples.

## D. Experimental results
Produced only by the frozen benchmark runner from persisted rows (`EXPERIMENT_PROTOCOL.md`). Until a suite has run, the results section of every report reads "Not measured". No number is ever typed in by hand.

## E. Limitations
Listed in `12_LIMITATIONS.md` and repeated in every report.

## Contribution statement (narrow)
AXIOM combines a canonical authorization representation, an independent deterministic oracle, heterogeneous policy adapters, boundary-directed differential testing and witness minimization into a reproducible workflow for finding semantic divergence. This is a system and engineering contribution. It is not a claim of first, of novelty beyond that combination, of security proof or of correctness guarantees.

## Metrics, ablations, claims
`EXPERIMENT_PROTOCOL.md` defines the primary metrics (detection rate on seeded faults; false-divergence count on equivalent variants), secondary metrics, ablations A1–A5, seeds, intervals, and which claims each result may support.
