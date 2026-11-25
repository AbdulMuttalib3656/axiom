# Related Work

Verification date for every "verified" entry: 2026-10-02. "Verified" means the title, authors (where stated), venue, year and the specific statement made below were checked against a primary source or an authoritative bibliographic record (publisher, author or institutional page, DBLP, arXiv). Statements are paraphrased from those sources. Where a detail could not be confirmed it is said so, and the entry is not presented as fully verified.

This is a selection of the work most relevant to AXIOM's design, not a systematic survey.

## A. Authorization languages and policy engines
| Reference | What it establishes | Relation to AXIOM | Verification |
|---|---|---|---|
| *Cedar: A New Language for Expressive, Fast, Safe, and Analyzable Authorization*. OOPSLA 2024. DOI 10.1145/3649835; extended version arXiv:2403.04651 | A policy language designed for analyzability, with a Rust implementation, a Lean model, and proofs of design properties; compared with OpenFGA and Rego | A real authorization language with a formal model; AXIOM's IR is far smaller and is not a competitor | Title, venue, year, DOI and abstract content verified. Full author list not transcribed here |
| Open Policy Agent documentation, "Policy Testing" (`opa test`, Rego test rules, coverage reporting). https://www.openpolicyagent.org/docs/policy-testing | The standard way to unit-test Rego policies is to write test rules and run `opa test` | Example-based policy testing inside one engine; AXIOM compares implementations rather than testing one policy file against hand-written cases | Page content verified |

## B. Policy verification and analysis
| Reference | What it establishes | Relation to AXIOM | Verification |
|---|---|---|---|
| J. Backes, P. Bolignano, B. Cook, C. Dodge, A. Gacek, K. Luckow, N. Rungta, O. Tkachuk, C. Varming. *Semantic-based Automated Reasoning for AWS Access Policies using SMT*. FMCAD 2018. DOI 10.23919/FMCAD.2018.8602994 | Formalizes the AWS policy language and encodes policies into SMT to compare behaviors and verify properties (the Zelkova tool) | Sound analysis of one policy language by solver; AXIOM tests heterogeneous implementations by execution and may use bounded SMT only to check fault detectability | Title, authors (as listed in the record), venue, year, DOI and abstract verified |
| K. Fisler, S. Krishnamurthi, L. A. Meyerovich, M. C. Tschantz. *Verification and Change-Impact Analysis of Access-Control Policies*. ICSE 2005 (pp. 196–205 per the Crossref record) | Margrave: analysis of XACML policies via decision diagrams, with semantic differencing between policy versions | Compares two *policies* symbolically; AXIOM compares the *behaviour of implementations* of one policy | Title, authors, venue, year and abstract verified on the authors' pages; page range from Crossref |

## C. Differential testing and verification-guided development
| Reference | What it establishes | Relation to AXIOM | Verification |
|---|---|---|---|
| W. M. McKeeman. *Differential Testing for Software*. Digital Technical Journal 10(1):100–107, 1998 | Differential testing as a technique: run the same generated inputs through several implementations and treat disagreement as a signal, in the setting of compiler testing | AXIOM's differential executor applies the same idea to authorization decisions | Bibliographic record (DBLP) verified; content characterization taken from the technique's description in related sources and a patent record for the compiler-testing method, not from the full text |
| C. Disselkoen, A. Eline, S. He, K. Headley, M. Hicks, K. Hietala, J. Kastner, A. Mamat, M. McCutchen, N. Rungta, B. Shah, E. Torlak, A. Wells. *How We Built Cedar: A Verification-Guided Approach*. 2024. arXiv:2407.01688 | Describes differential random testing of the Rust implementation against the Lean model, plus property-based testing, and reports bugs found by these methods | Closest published practice: differential testing of an authorization engine against a reference model. AXIOM's differential idea is **not** new; its scope differs (a language-neutral adapter protocol for arbitrary implementations, a small IR with pinned boundary semantics, a fault benchmark, witness minimization workflow) | Title, author list, year and abstract content verified; publication venue not confirmed |

## D. Property-based testing and test-case reduction
| Reference | What it establishes | Relation to AXIOM | Verification |
|---|---|---|---|
| K. Claessen, J. Hughes. *QuickCheck: A Lightweight Tool for Random Testing of Haskell Programs*. ICFP 2000, pp. 268–279. DOI 10.1145/357766.351266 | Properties stated as functions and checked on random inputs, with custom generators | Basis of property-based generation and shrinking ideas used by Hypothesis | Verified (publisher and Chalmers records) |
| D. R. MacIver, Z. Hatfield-Dodds, et al. *Hypothesis: A new approach to property-based testing*. Journal of Open Source Software 4(43):1891, 2019. DOI 10.21105/joss.01891 | The Python property-based testing library AXIOM uses for generation | A dependency, cited as software | Verified (JOSS record) |
| A. Zeller, R. Hildebrandt. *Simplifying and Isolating Failure-Inducing Input*. IEEE TSE 28(2):183–200, 2002 | Delta debugging; `ddmin` returns a 1-minimal failing test case | Basis of the history/approval passes of AXIOM's minimizer; AXIOM adds domain-specific passes and honest minimality labels | Verified (author's page, abstract and descriptions of the algorithm) |

## E. Metamorphic testing
| Reference | What it establishes | Relation to AXIOM | Verification |
|---|---|---|---|
| T. Y. Chen, F.-C. Kuo, H. Liu, P.-L. Poon, D. Towey, T. H. Tse, Z. Q. Zhou. *Metamorphic Testing: A Review of Challenges and Opportunities*. ACM Computing Surveys 51(1), 4:1–4:27, 2018. DOI 10.1145/3143561 | Metamorphic testing uses necessary relations between multiple inputs and outputs of a function for test generation and result verification | Basis of AXIOM's metamorphic relations; AXIOM restricts each relation to policies where a static check shows it is sound | Verified (several institutional records) |

## F. Mutation analysis and testing of access-control policies
| Reference | What it establishes | Relation to AXIOM | Verification |
|---|---|---|---|
| E. Martin, T. Xie. *A Fault Model and Mutation Testing of Access Control Policies*. WWW 2007, pp. 667–676. DOI 10.1145/1242572.1242663 | A fault model and mutation operators for XACML policies, with equivalent-mutant detection and mutant-killing determination, used to evaluate test-generation coverage criteria | Direct precedent for seeded faults and detectability checks; AXIOM seeds faults in *implementations* and pre-registers the fault set | Verified (conference and archive records) |

## G. Authorization for AI agents
| Reference | What it establishes | Relation to AXIOM | Verification |
|---|---|---|---|
| T. Shi et al. *Progent: Programmable Privilege Control for LLM Agents*. arXiv:2504.11703, 2025 | A framework and policy language for restricting an LLM agent's tool calls at runtime | An example of the kind of agent authorization layer an adapter could expose; AXIOM does not enforce policies | Title, first author, arXiv id, year and abstract content verified; venue not confirmed |

## What AXIOM adds, and what it does not
Differential testing against a reference model (C), property-based generation and test-case reduction (D), metamorphic relations (E), fault models for access-control policies (F) and solver-based policy analysis (B) are all established. AXIOM's claim is a combination and a packaging: a canonical IR with explicit, vector-pinned boundary semantics; an independent oracle and heterogeneous implementations behind one adapter protocol; boundary-directed generation; metamorphic relations with static applicability checks; witness minimization; and a pre-registered fault benchmark, in one reproducible local workflow. It does not claim to be first, does not prove implementations correct, and does not claim better coverage than the cited tools; any comparative statement requires measurements AXIOM has not made.

## Considered but not cited (not verified in this pass)
The oracle problem survey literature, N-version programming literature, general mutation-testing surveys, compiler-fuzzing papers (for example Csmith and C-Reduce) and XACML request-generation papers were not checked against primary sources and are therefore not cited. Add them only after the same verification.
