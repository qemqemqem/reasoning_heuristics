# Heuristic classes by origin, and the families the zoo lacks

*2026-12-01. For appendix C of the overview report ([report.tex](reports/2026-11-30-overview/report.tex), "Heuristic families"). The data files are [heuristic_classes.csv](heuristic_classes.csv) (one row per family and class) and [heuristic_member_classes.csv](heuristic_member_classes.csv) (one row per member). The exploratory checks in §5 come from [analysis/taxonomy_checks.py](../analysis/taxonomy_checks.py); its output is [analysis/out/taxonomy_checks.txt](../analysis/out/taxonomy_checks.txt). No API calls were made.*

*Counts updated on 2026-12-02, after the generators for every eval (D/F E10 and E11 in #83) and the second-pass fixes (#86–#88): the summary's class counts, §2 and §3 count the zoo on main: 268 coded members (230 heuristics), since `ETR-CNF` was added with the erotetic family B4e on 2026-12-02 (#98, §3.3), and 267 before. C E7 (#96) added no member. The review itself (§4–§7) was made on 2026-12-01, when 91 members were coded, and its comparisons with "coded members" are with those 91. [analysis/member_class_check.py](../analysis/member_class_check.py) checks the two CSVs against the registry and the committed items (`tests/test_member_classes.py` runs it).*

**Andrew's request (2026-12-01):** "My understanding is that heuristics from NP-hard problems come from different families of NP-hard problems. So for example, cut and branch algorithms come from graph theory. Many of the heuristics there are what I would call stupid heuristics, like default answer or random answer. I want you to update appendix C with a column for what class of heuristic it is, where random and default are in like the Simple family, and Graph Theory might be another family. Have a subagent do research and make sure we aren't missing sophisticated heuristic families. If we find more heuristics, add more evals to cover them."

One correction to the example: branch and cut comes from integer programming, i.e. operations research (Padberg & Rinaldi 1987, 1991), not graph theory. Its best-known use is the TSP, which is a graph problem. Greedy colouring, DSATUR and the clique bound do come from graph theory.

## Summary

- **Eight classes of heuristic, plus two rows that are not heuristics.** A class is the research tradition a procedure comes from, with its home problems:
  - Simple baselines;
  - LLM-specific: recall and context;
  - Logic, SAT and constraint solving;
  - Graph theory and graph algorithms;
  - Operations research and combinatorial optimisation;
  - Local search and metaheuristics;
  - Message passing (statistical physics and probabilistic inference);
  - Psychology of reasoning;
  - not heuristics: noise models and the exact reference.
- **Classes cut across the zoo's families.** The families (A1 … I) group procedures by mechanism, so one family can span several classes. C1 greedy is operations research on knapsack and TSP, graph theory on colouring, and SAT solving on clauses. The CSV therefore has one row per family and class.
- **Alternative dropping (the erotetic theory) is a family of its own, B4e (added 2026-12-02; §3.3, §3.4).** Andrew's ICLR 2026 paper found that stronger LLMs make more of the fallacies the erotetic theory (ETR) predicts, which he reads as reasoners dropping alternatives as a heuristic. B4e holds the five ETR members. Since 2026-12-02 they also cover the open format, A/H E5's redefined "either … or" and SAT clause lists, and they are computed post hoc where items do not list them. Across domains, ETR's match-driven dropping maps onto the order-driven dropping the zoo already has: first fit, one-pass clause greedy and greedy packing. Only clause lists give the match-driven kind a distinct form, and on the committed random 3-SAT items that form says "unsatisfiable" almost always. §3.4 relates the family to the evidence report, as a hypothesis.
- **Of the 230 coded heuristics** (268 members less 28 noise models and 10 exact references; on 2026-12-01, before the generators for every eval, 79 of 91). A member is one registry entry, and one procedure can have several: one per domain, per answer format with its own form (`UP-k`, `UP-k-OPEN`, `UP-k/value`), or per generator branch that coded its own version (`DFA-DPLL`, `dfb:DPLL-b`).
  - 61 are Simple: defaults, cues, random answers, guess-and-check;
  - 54 come from logic and SAT solving;
  - 31 from the psychology of reasoning;
  - 21 from local search;
  - 18 from operations research;
  - 16 from message passing;
  - 16 from graph theory;
  - 13 are LLM-specific.
- **Missing sophisticated families worth adding**, in priority order (§6 has the eval sketches). Built since (2026-12-02): 1 as D/F E9, 2 as D/F E11, 3 as D/F E10 and 5 as A/H E10; 4 and 6 are not done.
  1. **Branch and bound and exchange local search on knapsack** (operations research; local search). The committed data already hint at them, and they expose a confound: on the C E2 knapsack items, swapping one item at a time from the ratio-greedy packing reaches the optimum on 153 of the 228 items where ratio greedy is suboptimal. So an answer that matches EXACT there does not show exact search. Proposed D/F E9.
  2. **Obstruction certificates for "impossible"** (graph theory; counting arguments from proof complexity): answer "impossible" only on finding a clique too big for the palette, an odd cycle, or more pigeons than holes. On the committed dev items, false "possible" answers in thinking mode occur only on uncolourable graphs without a 4-clique. Proposed D/F E5 extension.
  3. **Non-chronological backtracking and nogood learning** (SAT and constraint solving: conflict-directed backjumping, clause learning). This is the main idea of modern SAT solvers. Today it is only a secondary variant and a trace hypothesis. Proposed D/F E10, "thrashing ladders".
  4. **Self-seeded generate-and-test** (LLM-specific): the thinking model starts from the answer its fast mode would give and repairs it. This needs no new items, only an analysis of the existing paired direct and thinking runs.
  5. **Instance recall** (LLM-specific): recognising a famous instance and answering from memory. Proposed A/H E10.
  6. **Member additions without new evals:** smallest-last (degeneracy) ordering, RLF and least-constraining-value colouring, convex-hull and cheapest insertion for the TSP, and Kempe-chain repair. Low priority: smallest-last and RLF already separate from the coded members on 176–208 of 300 C E2 items, yet match at most 3 unmatched answers in any run.
- **Considered and rejected** (§7, one line each): VSIDS, restarts as a member, LP rounding, Lagrangian relaxation, cutting planes and branch and cut, treewidth DP, Christofides, spectral and Kernighan–Lin partitioning, tabu, genetic and ant-colony methods, MCTS, symmetry breaking, self-consistency. Most need machinery a chain of thought cannot run at our sizes, or leave no answer that differs from a member we already have.

---

## 1. How the classes were chosen

**The rule.** A procedure's class is the research tradition whose standard references present it as a method for its home problem:

- the SAT and constraint-programming handbooks (Biere et al. 2021; Rossi, van Beek & Walsh 2006; Dechter 2003);
- the graph-colouring literature (Lewis 2021);
- integer programming and knapsack texts (Nemhauser & Wolsey 1988; Kellerer, Pferschy & Pisinger 2004; Williamson & Shmoys 2011);
- local search (Aarts & Lenstra 1997; Hoos & Stützle 2004; Blum & Roli 2003);
- statistical physics of random constraint problems (Mézard & Montanari 2009);
- the psychology of reasoning (Johnson-Laird 1983; Evans 1998; Stenning & van Lambalgen 2008; Koralus 2022).

The list of traditions came from these references, not from our families.

**Two overrides.**

1. **Simple comes first.** A procedure that uses no problem-solving method, beyond at most checking a candidate with the problem's own verifier, is Simple wherever it was first described. So the atmosphere effect is Simple, though it comes from the psychology of syllogisms (Woodworth & Sells 1935). Position cues are Simple too, though they are well documented in LLMs (Liu et al. 2024).
2. **LLM-specific.** A procedure documented mainly as a language-model behaviour, with no solver tradition behind it, is LLM-specific. Examples: solving the textbook problem instead of the stated one, and adding or dropping constraints by their position in the prompt.

**Why the classes are not the families.** The zoo's families (PAPER_SKELETON Table 4) classify *by mechanism*: what the procedure manipulates and how it commits (report F, [literature/F_heuristic_classes.md](literature/F_heuristic_classes.md)). The classes here classify *by origin*. The two axes are orthogonal. Report F's formal models of paradigms (priority algorithms, pBT, LOCAL, PLS) sit on the mechanism axis and are unchanged.

**What "sophisticated" means here.** It means a procedure that uses structure beyond a surface statistic: propagation, an ordering rule, a bound, a search, a repair move. Every class but Simple qualifies. Sophisticated is not the same as plausible for an LLM, which is judged separately in §4.

## 2. The classes

| Code | Class | One-line definition | Home problems | Anchor references | Coded members |
|---|---|---|---|---|---|
| S | **Simple baselines** | Answer without solving: a constant, a random answer, a surface statistic, or a few guesses checked with the verifier | Any decision problem (SAT/UNSAT, possible/impossible, follows/does not) | Kahneman & Frederick 2002 (attribute substitution); Geirhos et al. 2020 (shortcut learning) | 61 |
| R | **LLM-specific: recall and context** | Answer from what the model has seen, or from where text sits in the prompt, instead of from the stated constraints | Problems with famous textbook forms (colouring as timetabling, knapsack, TSP); long prompts | Wu et al. 2024; McCoy et al. 2024; Duchnowski, Pavlick & Koller 2025; Heyman & Zylberberg 2025; Liu et al. 2024. Human analogue: Einstellung (Luchins 1942) | 13 |
| L | **Logic, SAT and constraint solving** | Reason over clauses or constraints by propagation, branching scores, backtracking search and resolution | SAT, theorem proving and entailment, constraint satisfaction | Davis & Putnam 1960; Davis, Logemann & Loveland 1962; Biere et al. 2021; Rossi, van Beek & Walsh 2006; Dechter 2003 | 54 |
| G | **Graph theory and graph algorithms** | Use graph structure: vertex orderings, colour classes, cliques and cycles, distributed and online graph algorithms | Graph colouring, independent set, clique; timetabling as colouring | Welsh & Powell 1967; Brélaz 1979; Leighton 1979; Matula & Beck 1983; Lewis 2021 | 16 |
| O | **Operations research and combinatorial optimisation** | Optimise an objective: ratio greedy, LP bounds, branch and bound, dynamic programming, construction heuristics with guarantees | Knapsack, TSP, scheduling, integer programming | Dantzig 1957; Land & Doig 1960; Bellman 1957; Nemhauser & Wolsey 1988; Kellerer, Pferschy & Pisinger 2004; Williamson & Shmoys 2011 | 18 |
| M | **Local search and metaheuristics** | Hold a complete candidate and improve it by small moves, with noise, memory or a population | MAX-SAT and SAT, colouring, TSP, scheduling | Croes 1958; Kirkpatrick, Gelatt & Vecchi 1983; Glover 1986; Minton et al. 1992; Selman, Kautz & Cohen 1994; Hoos & Stützle 2004; Blum & Roli 2003 | 21 |
| P | **Message passing** (statistical physics and probabilistic inference) | Each variable repeatedly updates a belief from its neighbours' messages, then decides, optionally fixing variables one at a time | Random SAT and CSPs near thresholds; inference in graphical models | Pearl 1988; Mézard, Parisi & Zecchina 2002; Braunstein, Mézard & Zecchina 2005; Mézard & Montanari 2009 | 16 (0 on 2026-12-01) |
| Y | **Psychology of reasoning** | Procedures proposed to explain human deduction: partial model sets, matching, interpretive readings, bounded working memory | Propositional and syllogistic entailment, conditional inference | Johnson-Laird 1983; Johnson-Laird & Savary 1999; Evans 1998; Stenning & van Lambalgen 2008; Koralus & Mascarenhas 2013; Koralus 2022 | 31 |
| N | *Noise models (not heuristics)* | An exact procedure corrupted by slips or misreading | — | Zoo design (DESIGN O3) | 28 |
| X | *Reference (exact)* | The correct answer | — | — | 10 |

Boundary notes:

- **L versus G.** A colouring procedure is G when graph theory introduced it, and L when it is a general CSP method applied to colouring. DSATUR (Brélaz 1979) is G, though it is the colouring form of the CSP "fail-first" ordering (Haralick & Elliott 1980). Backtracking with forward checking is L.
- **O versus M.** Croes' 2-opt (1958) appeared in an operations-research journal. The local-search literature treats it as its canonical move (Johnson & McGeoch 1997), so it is M. Any improvement-by-moves procedure is M.
- **P versus L.** Warning propagation is the hard-message limit of BP, and on our items it equals unit propagation (E vertical §1.3). The zoo keeps one entry: `UP-k` in L, `WP-t` in P.

## 3. Mapping the zoo to the classes

### 3.1 Families

This is [heuristic_classes.csv](heuristic_classes.csv). "Coded" counts registry members, and the counts sum to 268. Members added with the generators of 2026-12-01/02 are marked "added 2026-12-02". The overview report's appendix C gives one row per family, with these counts. `graph` is the registry family of `dfe:CERT` (D/F E11), which is not one of the zoo's families (PAPER_SKELETON Table 4); its rows keep the registry's code.

| Family | Class | Coded | Members |
|---|---|---|---|
| A1 default answer | Simple | 13 | ALWAYS-SAT, ALWAYS-UNSAT, ALWAYS-POSSIBLE, ALWAYS-IMPOSSIBLE, ALWAYS-YES, NONE; added 2026-12-02: ECHO, ECHO-SEED (3 domains), CYCLIC, NONE/TFU, ALWAYS-TRUE/value |
| A2 surface cue | Simple | 24 | DENSITY (3 domains), LENGTH (2), PRIMACY, RECENCY, AFFIRM, FREQ, ATMOSPHERE; added 2026-12-02: ATMOSPHERE-OPTION, FREQ-OPTION, LENGTH-OPTION, POSITION, LABEL-A, FREQ-OPEN, PRIMACY-OPEN, RECENCY-OPEN, FREQ/TFU, A2-ADDED-SENTENCE, DFA-DENSITY, dfb:A-CORE, PRIMACY/value, RECENCY/value |
| A3 textbook transfer | LLM-specific | 6 | TT (4 domains); added 2026-12-02: RECALL (colouring, knapsack) |
| B1 propagation | Logic/SAT | 13 | UP-k (SAT and entailment); added 2026-12-02: UP-k-OPEN, UP-k/R, UP-PASS-p, UP-REFUTE-k, UP-k/value, UP+DEFAULT, dfb:UP-DEFAULT (with failed-literal probing), RES-w,k, PREMISE-SUBSET, PREMISE-SUBSET/TFU, EQ-CONTRACT+POL/value |
| B1 propagation | LLM-specific | 5 | DROP-LAST (colouring); added 2026-12-02: DROP (colouring, SAT), DROP-LAST-LIST, IN-ORDER:DROP-LAST-LIST |
| B4 restriction | Psychology | 21 | FIRST, MATCH-L, MATCH-A, MATCH-atom, BICOND, BICOND-PRAG, CW-COMP, CW-MIN, MM-S1, MM-G; added 2026-12-02: BICOND/TFU, FIRST/TFU, CLOSED-WORLD, DROP-CONJUNCT, CW-DCA, MM-S1-ALT, BICOND-SAT, LOGIC-BICOND, LOGIC-FIRST, XF-BICOND, XF-FIRST |
| **B4e alternative dropping (erotetic theory)** | Psychology | 5 | ETR-default, ETR-1p; added 2026-12-02: ETR/TFU, ETR-MONADIC, ETR-CNF (SAT; not on committed items, computed post hoc). The family is mapped across domains in §3.3 |
| B4 restriction | LLM-specific | 2 | PHANTOM (colouring); added 2026-12-02: ADD-CONSTRAINT (colouring) |
| C0 one-shot scoring | Logic/SAT | 6 | POLARITY, JW, MOMS, PURE+DEFAULT; added 2026-12-02: CNF-POLARITY, XF-POLARITY |
| C1 greedy | Operations research | 10 | INPUT-FIT, RATIO-SKIP, RATIO-PREFIX, VALUE, LARGEST-FIT, DIFF, RATIO+BEST-SINGLE (knapsack); NN-FIRST, NN-LABEL0, NN-BEST (TSP) |
| C1 greedy | Logic/SAT | 5 | GREEDY (SAT), GREEDY-MODEL, GREEDY-CM (entailment); added 2026-12-02: C1-GREEDY-SAT, CNF-GREEDY |
| C1 greedy | Graph theory | 8 | FF, LF (colouring); added 2026-12-02: XF-FF-READ, XF-FF-CM, IN-ORDER:FF, IN-ORDER:LF, PICK-FIRST, PICK-MINDEG |
| C1 greedy | Local search | 1 | GREEDY+REPAIR (colouring) |
| C1 greedy | Simple | 1 | INPUT-ORDER (TSP) |
| C2 adaptive greedy | Logic/SAT | 10 | UC, GUC, SC (SAT); added 2026-12-02: UC-DET-INFEAS, dfb:C-UC, C-UC/CONT(init), CNF-UC, CNF-GUC, XF-UC-READ, XF-UC-CM |
| C2 adaptive greedy | Operations research | 2 | GREEDY-EDGE, FARTHEST-INSERTION (TSP) |
| C2 adaptive greedy | Graph theory | 4 | DSATUR (colouring); added 2026-12-02: XF-DSATUR-READ, IN-ORDER:DSATUR, MCG |
| C3 random-order greedy | Graph theory | 1 | RO-FF (colouring) |
| C3 random-order greedy | Logic/SAT | 1 | RO-GREEDY (SAT) |
| C4 online, bounded state | Psychology | 5 | ONL (entailment); added 2026-12-02: SATISFICE, ONLINE-CLAUSE, LOGIC-ONL, XF-ONL |
| C4 online, bounded state | Graph theory | 1 | ONLINE-FF (colouring) |
| D truncated search | Logic/SAT | 18 | SEARCH (SAT: DPLL), SEARCH (colouring: backtracking with forward checking), CASE-SPLIT (entailment); added 2026-12-02: DFA-DPLL, dfb:DPLL-b, dfe:DPLL-b (with backjumping and learning), DPLL-b (entailment), DPLL-b(phase), DPLL-FROM-TRAIL, TRACE-STATE+FILL, BC-b, FC-budget-b, DFA-BEAM, dfb:BEAM-w, DFA-BACKDOOR, dfb:BACKDOOR-k, CNF-DPLL, IN-ORDER:SEARCH |
| D truncated search | Operations research | 1 | added 2026-12-02: BB (knapsack branch and bound) |
| E message passing | Message passing | 16 | added 2026-12-02: BP-t/value, BP-t/decision (SAT, colouring), BP-t-CAUSAL/value, WP-t/value, WP-t/decision (SAT, colouring), LOCAL-EXACT-r/value, LOCAL-EXACT-r/decision (SAT, colouring), E-in-D/value, DPLL-VALUE, BP+ROUND, BP-DEC, SP-DEC, XF-WP; SP-t is not a member (its surveys run inside SP-DEC) |
| E message passing | Graph theory | 1 | LOCAL-t (colouring) |
| F local search | Local search | 20 | WALK (SAT); added 2026-12-02: WALK-WITNESS, DFA-WALK, dfb:WALK-k, WALK-k(init) (colouring, SAT), WALK-k/value, WALK-k/decision, WALK-ASSIGN, WALK-TRAJECTORY, DFA-MINCONF, dfb:MIN-CONFLICTS (colouring, SAT), MIN-CONFLICTS(init) (colouring, SAT), MIN-CONFLICTS-VP (colouring, SAT), TRACE-LATEST-FULL, 2OPT-k(init) (TSP), SWAP-LS (knapsack) |
| G decompose and DP | Operations research | 5 | added 2026-12-02: IC (colouring, SAT), IC-TEXT (entailment), DP-LIST, DP-ROUND (knapsack; DP-ROUND is registered under B1) |
| H guess or sample | Simple | 22 | RANDOM (3 domains), RANDOM-DEC, SAMPLE-m (3 domains); added 2026-12-02: RANDOM-OPTION, RANDOM/TFU, RANDOM-VP (colouring, SAT), RANDOM/value, RANDOM-ASSIGNMENT, RANDOM-ASSIGN, RANDOM-TOUR, dfb:UNIFORM, dfb:VERIFY-GUESS, SAMPLE-m-MC, SAMPLE-m-DPLL, SAMPLE-m/TFU, SAMPLER/value, XF-SAMPLE |
| I strategy selection (meta) | Simple | 1 | added 2026-12-02: DENSITY-ADAPTIVE (SAT: the density cue read off in-context examples) |
| graph obstruction certificate (not a zoo family) | Graph theory | 1 | added 2026-12-02: dfe:CERT (colouring: a (k+1)-clique, or an odd cycle for k = 2) |
| graph obstruction certificate (not a zoo family) | Logic/SAT | 1 | added 2026-12-02: dfe:CERT (SAT: a pigeonhole count) |
| Nuisance execution and reading errors | Noise model | 28 | NOISY-EXACT (3 domains), NOISY-EXACT-DEC, PERCEPTION-NOISE (3 domains); added 2026-12-02: their channel forms NOISY-EXACT-OPEN, NOISY-EXACT/omit, NOISY-EXACT-W, NOISY-EXACT-WITNESS, NOISY-EXACT/value, NOISY-EXACT/decision, dfb:NOISY-EXACT, dfe:NOISY-EXACT, PERCEPTION-NOISE-OPEN, PERCEPTION-NOISE/drop, PERCEPTION-NOISE-W (colouring, SAT), PERCEPTION-NOISE/value, PERCEPTION-NOISE/decision, PERCEPTION-VP (colouring, SAT), XF-PERCEPTION-NOISE (colouring); and HALLUC-CONSTRAINT, DFA-NOISY-DPLL, dfb:VERIFY-MISREAD, SECOND-BEST |
| Null reference answers | Reference | 10 | EXACT (5 domains); added 2026-12-02: EXACT/TFU, EXACT/value, XF-EXACT, dfb:EXACT-CORE, dfb:VERIFY |

**If the appendix needs one class per family,** use the class with the most members: A1, A2, H and I Simple; A3 LLM-specific; B1, C0, C2 and D Logic/SAT; B4, B4e and C4 Psychology; C1 and G Operations research; C3 Graph theory (a 1–1 tie; random-order greedy is mainly studied on graph problems); the obstruction certificate (registry family `graph`) Graph theory (a 1–1 tie; its counting form on SAT comes from proof complexity); E Message passing; F Local search. Splitting C1–C4 is more accurate.

### 3.2 Members, with their origins

[heuristic_member_classes.csv](heuristic_member_classes.csv) lists every member: the 268 coded ones, the 7 exploratory templates ([TEMPLATES.md](TEMPLATES.md)) and the 10 members designed in the verticals but not coded. Each row has its class and a short origin note. The origins that most need care:

- **SAT branching scores.**
  - Jeroslow–Wang is from Jeroslow & Wang (1990).
  - The pure-literal rule is Davis & Putnam's (1960) "affirmative–negative rule".
  - MOMS has no single originator. It is credited to a cluster of early-1990s DPLL solvers (Dubois et al. 1993/1996; Pretolani 1993; Freeman 1995), with Jeroslow–Wang as a weighted precursor.
- **SAT construction heuristics.**
  - The unit-clause rule (UC) was analysed by Chao & Franco (1986): on random 3-SAT it succeeds with positive probability below clause density 8/3.
  - The generalised unit clause (GUC) is from Chao & Franco (1990).
  - Frieze & Suen (1996) analysed GUC and the short-clause rule (SC).
  - Pure-literal elimination on random 3-SAT was analysed separately, not by Chao & Franco (1986).
- **Colouring.**
  - Largest-first is from Welsh & Powell (1967). DSATUR is from Brélaz (1979).
  - First-fit colourings are Grundy colourings (Christen & Selkow 1979). The term is named after Grundy (1939), who defined the function for games, not colourings.
  - Truncated `LOCAL-t` follows the Jones & Plassmann (1993) parallel scheme. That scheme builds on Luby's (1986) independent-set algorithm. Linial (1992) set out the locality model in which such round-bounded algorithms are studied.
  - Online first fit is analysed by Gyárfás & Lehel (1988).
- **Knapsack.**
  - Ratio greedy and the LP bound are from Dantzig (1957). `RATIO-PREFIX` is the LP relaxation rounded down.
  - The extended greedy (`RATIO+BEST-SINGLE`) is the textbook 1/2-approximation (Kellerer, Pferschy & Pisinger 2004).
- **TSP.**
  - Rosenkrantz, Stearns & Lewis (1977) analyse nearest neighbour and a general class of insertion methods.
  - The MST-doubling 2-approximation (`MST-TOUR`, designed) is usually called folklore (Williamson & Shmoys 2011).
- **Closed-world readings.**
  - `CW-COMP` is Clark's (1978) completion from logic programming. `CW-MIN` is McCarthy's (1980) circumscription. The closed-world assumption itself is Reiter's (1978).
  - They are classed under Psychology because the zoo uses them as models of human reasoning, as Stenning & van Lambalgen (2008) do.

### 3.3 The erotetic family B4e: alternative dropping across domains

*Added 2026-12-02. The code is `heuristics/etr.py` (and `ETR/TFU` in `b1_a.py`, `ETR-MONADIC` in `b4_a.py`), the post-hoc overlay `identify/etr_overlay.py`, and the audit `analysis/etr_audit.py`. Its outputs are `analysis/out/etr_audit_items.txt`, `etr_audit_smoke.txt` and `etr_audit_pilot.txt`. No API calls.*

**Andrew's request (2026-12-02):** "We should also add the erotetic theory to the list of heuristics. That's what my ICLR paper found. It suggests that reasoners incorrectly drop alternatives as a heuristic. We should put this in the mix."

**The paper.** Richardson, Kearns, Moss, Wang-Maścianica & Koralus, "Theory-Grounded Evaluation of Human-Like Fallacy Patterns in LLM Reasoning" (ICLR 2026, arXiv 2506.11128; the project follows on from it, DESIGN.md).
- It generated items with PyETR, the implementation of the erotetic theory of reasoning (ETR: Koralus & Mascarenhas 2013; Koralus 2022), and tested 38 models on 383 of them.
- The share of wrong answers that are ETR's predicted fallacies rose with capability (Chatbot Arena Elo, ρ = 0.36), while accuracy did not.
- Reversing the premise order cut those fallacies for many models (T3 §B4).

**The mechanism.** ETR holds what the premises leave open as a question with alternatives. Each new premise is first used to *answer* that question, then merged in. PyETR's Update (Koralus 2022, Def. 4.34) does this in two steps:
- its answer step keeps only the alternatives that share the most atoms with the premise (atomic answer, Def. 5.12);
- Merge then adds the premise to each kept alternative.

Contradictions are filtered only at the end (the falsum factor), and the default procedures retry once with the premises reversed. So a disjunction's question counts as settled as soon as a premise matches one alternative, and the dropped alternatives are not reconsidered. The errors this produces:
- *commission*: illusory inferences, e.g. "Either A and B, or C and D. B. So A?" Yes;
- *a false "nothing follows"*: when the kept alternatives collapse into contradiction, nothing follows, and on a SAT question the answer is "unsatisfiable".

**Family, not class.** Classes record where a procedure comes from (§1). ETR comes from the psychology of reasoning (class Y), like mental models, so its class does not change. Families record mechanism. The zoo had ETR inside B4, restriction of the model set (report F), with registry family `B4/C4` (premise-at-a-time update). B4e makes it a visible sub-family: restriction *by match*. B4's other members restrict by position (`FIRST`), by the principle of truth (`MM`) or by reinterpretation (`BICOND`, `CW`). The registry family stays `B4/C4`; only the CSVs' family code changes.

**Members.**

| Member | Domain | What it computes | Where it predicts |
|---|---|---|---|
| `ETR-default` | entailment | PyETR's default procedures: "does it follow" (yes/no; asked of each literal in the open format) and "what follows" (MC); conditionals as R1 or R2. Added 2026-12-02: the open format, and A/H E5's redefined "either … or", read as the prompt defines it or (`reading: textbook`) as the usual inclusive "or" | listed: A/H E1, E2, E4, E6; C E5; B4/C4 E1, E2, E3, E5, E7; I E8. Post hoc: A/H E5, A/H E7, and A/H E1's two items over 8 atoms |
| `ETR-1p` | entailment | one pass, no reversed retry | listed: A/H E4; C E5; B4/C4 E1, E2, E3, E5, E7; I E8. Post hoc: A/H E5, E7 |
| `ETR/TFU` | entailment, three-way | "does it follow" asked of q, then of not-q; a one-pass option added 2026-12-02 | listed: B1/G E2 except the T2-b3/b4 cells. Post hoc: B1/G E1, E3, E5 and those cells (PyETR takes about 0.2 s an item on T2-b3 and 1–2 s on T2-b4: slow for generation, fine post hoc) |
| `ETR-MONADIC` | entailment, monadic | PyETR on quantified views, with or without the issue map | listed: B4/C4 E4 (its labels `ETR-default`, `ETR-1p` and `ETR-noissue` all run this member) |
| `ETR-CNF` | SAT | the basic step (Def. 4.47) over the clauses read as "either … or" views; a reimplementation of PyETR's algebra for these views, checked state for state against PyETR (PyETR itself does not finish on the zoo's formulas); `mode` "filter" and "absorb" are sensitivity variants | post hoc: every SAT item scored on the decision or answer channel |

`MATCH-L`, `MATCH-A` and `MATCH-atom` stay in B4. Their origin is Evans's matching (1998), but they compute the same selection as ETR's answer step, restricted to one categorical premise against one disjunction, and they tie with ETR on most B4/C4 E1 items (below).

**Where it is still not computed.** B4/C4 E3's exclusive chains with m ≥ 12 (PyETR runs past 90 s an item), I E5's colouring logic (I §0.2 fact 5), and ETR-CNF on formulas where it would hold more than 50,000 alternatives at once (n/c by that rule: 417 of the 2,205 dev and pilot SAT items, mostly in C E4, D/F E1, D/F E11, E E3 and E E4).

**Mapping across domains.** There are two ways to drop alternatives. ETR's way is the first:

| Domain | Match-driven (erotetic): keep the alternatives the next information matches | Order-driven: keep the first alternative in some order |
|---|---|---|
| Entailment | `ETR-default`, `ETR-1p`, `ETR/TFU`, `ETR-MONADIC` (B4e); `MATCH-L`, `MATCH-A`, `MATCH-atom` (B4) | `FIRST`, `FIRST/TFU`, `XF-FIRST`, `LOGIC-FIRST` (B4); `ONL(k)` (C4: at most k alternatives kept) |
| SAT | `ETR-CNF` (B4e) | `ONLINE-CLAUSE` (C4: each unsatisfied clause settled by its first open literal, never revisited); `C1-GREEDY-SAT`, `GREEDY` (C1; with mode ABORT, C E5's `GREEDY-MENTION-ABORT`: stop at the first dead end); `UC` (C2: DPLL without backtracking) |
| Colouring | none: the constraints only forbid shared colours, so no later statement matches a colour alternative | `FF` in the listed or the answer order (C1: "which colour?" settled by the first that fits); `FF` with mode ABORT (C E5's `FF-3-LIST-ABORT`: stop at the first vertex with no colour left); `ONLINE-FF` (C4) |
| Knapsack | none: no later statement bears on an item's take-or-leave alternative | `INPUT-FIT`, `RATIO-SKIP`, `RATIO-PREFIX`, `VALUE`, `LARGEST-FIT` (C1) |

**The search-domain verdict: mostly a re-description.** "At a choice point, take one alternative and treat it as settled, with no reconsideration" describes members the zoo already has:
- "colour A or B" settled by the first answer is first fit;
- dropping a clause's other literals once one is chosen is `ONLINE-CLAUSE` (by clauses), `C1-GREEDY-SAT` (by variables) or `UC` (with propagation: DPLL without backtracking);
- stopping at the first dead end is `FF` with mode ABORT.

They are mapped above, not duplicated.

What is specific to ETR is the selection rule: keep the alternative that later information matches. That has a form of its own only where later information can match an alternative, which means clause lists, and `ETR-CNF` implements it. On the committed random 3-SAT items it answers UNSAT on nearly every formula, satisfiable or not (table below). Two things drive this. Each clause keeps only the alternatives that already contain one of its literals, and on dense random formulas that soon leaves none that can be completed. And in the theory's own bookkeeping the contradictory alternatives hold the most literals, so they match later clauses best and win the answer step. The variants that drop contradictions at each step, or also leave a satisfied alternative unchanged, do almost as badly, so the first reason is enough. A three-clause example: "x1 or x2; x1 or x3; not x1" is satisfiable (x2, x3), but the second clause drops the x2 alternative and the third refutes what is left. So on these items it predicts the same answers as the constant give-up `ALWAYS-UNSAT` wherever that member is listed. It parts from it only on a few structured formulas (B4/C4 E6's switch panels, E E5 and E6) and on units that list no give-up member (A/H E5's SAT arm). It is a distinct procedure that the committed SAT items cannot identify; §3.4 says what items would.

**The audit.**

`analysis/out/etr_audit_items.txt` has every item file. Below are the dev tier and the pilot sets; the smoke tier agrees. "Unique" means no listed member outside ETR gives an answer the item's scoring channel files with ETR's (the scorer's own matching). "Nearest" is the member that gives ETR's answer on the most items.

*ETR predictions listed on the items:*

| Eval | Member (item label) | Items | Unique | Nearest member: ties |
|---|---|---|---|---|
| A/H E1 | ETR-default | 18 (2 n/c) | 0 | NONE: 12 |
| A/H E2 | ETR-default | 40 | 0 | PRIMACY: 37 |
| A/H E4 | ETR-default; ETR-1p (yes/no items) | 110; 30 | 0; 0 | LENGTH-LONG: 72; ALWAYS-YES: all 30 |
| A/H E6 | ETR-default | 50 | 0 | exact: 43 |
| C E5 | ETR-default, ETR-1p (R1) | 20; pc40 160 | 0 | FIRST: 18; NONE: 134 and 137 |
| B4/C4 E1 | ETR-default; ETR-1p | 140 | 4; 4 | MATCH-A: 70; MATCH-L: 90 |
| B4/C4 E2 | ETR-default; ETR-1p; the R2 forms | 240 | 0 | EXACT: all 240; EXACT: 215; MM-G: 215, EXACT: 190 |
| B4/C4 E3 | ETR-default; ETR-1p | 240 (60 n/c) | 0 | FIRST: 150; FIRST: 210 |
| B4/C4 E4 | ETR-MONADIC as `ETR-default`, `ETR-1p`, `ETR-noissue` | 60 | 0 | MATCH-A: 40; EXACT: 50; EXACT: all 60 |
| B4/C4 E5 | ETR-default, ETR-1p; the R2 forms | 180 | 0 | EXACT: all 180; PRIMACY: 140, 155 |
| B4/C4 E7 | ETR-default, ETR-1p; the R2 forms | 55; 25 | 0 | MATCH-A: 43; MM-G: all 25 |
| B1/G E2 | ETR/TFU | 120 (20 n/c) | 2 | UP-inf: 98 |
| I E8 | ETR-default, ETR-1p | 60 | 0 | ONL(2): 55 |

- **Few unique answers:** only 10 listed predictions differ from every other member's: 4 for each procedure on B4/C4 E1's disjunction gadget, and 2 on B1/G E2.
- **Ties, but rarely the same member everywhere:** on every other item some member gives ETR's answer, yet usually no single member does so on every item. MATCH-A gives ETR-default's answer on 70 of the 140 B4/C4 E1 items and differs on the other 70, so a fit across items can still separate the two. The disjunction gadget is built to separate them (B4/C4 §2.5 E1).
- **Not identifiable at all where one member matches everywhere:** B4/C4 E2's and E5's default procedure and E4's no-issue form equal EXACT, E7's R2 forms equal MM-G, and A/H E4's one-pass form equals ALWAYS-YES. On those items ETR is a name, not a separate prediction.

*ETR computed post hoc on items that do not list it (the overlay):*

| Eval | Member | Items | Unique (all wrong) | Nearest member: ties |
|---|---|---|---|---|
| A/H E5 | ETR-default | 100 (pc20 80, dev 20) | 40 | exact: 52 |
| A/H E5 | ETR, textbook reading | 100 | 56 | A3 TT[exact]: 36 |
| A/H E5 | ETR-1p | 100 | 24 | exact: 60 |
| A/H E7 | ETR-default; ETR-1p | 25 | 13; 9 | NONE: 11; 13 |
| A/H E1 (items over 8 atoms) | ETR-default | 2 | 0 | NONE: both |
| B1/G E1 | ETR/TFU, default and one pass | 230 | 0 | NONE: all 230 |
| B1/G E2, cells T2-b3/b4 | ETR/TFU | 20 | 0 | BC-10: all 20 |
| B1/G E2 | ETR/TFU one pass | 140 | 2 | UP-inf: 116 |
| B1/G E3 | ETR/TFU; one pass | 90 | 0 | EXACT: all 90; UP-PASS-1: all 90 |
| B1/G E5 | ETR/TFU, both | 25 | 0 | BC-10: all 25 |

- **The open-format evals are where ETR is most distinct.** On A/H E5 ETR-default gives an answer no listed member gives on 40 of 100 items, the textbook reading on 56, and every such answer is wrong.
  - These are illusory literals. For example, two premises "either A, or B" and "either A, or C" make ETR keep only the A alternative of the first.
  - With the textbook reading, ETR's answer differs from A3 TT[exact] on 64 of 100 items.
  - On the frozen pre-registration set (160 I and I+R items; `analysis/out/etr_audit_items.txt`, tier prereg-2026-12-02) the textbook reading differs from TT[exact] on 114 items. Under the stated reading, ETR gives an answer no listed member gives on 52, because the redefined connective still leaves disjunctions, "not both A and B", for the answer step to drop from.
- **On the three-way B1/G evals ETR adds nothing new.** The rule lists are long and in no proof order, and PyETR fires a conditional only if its antecedent is already held when the conditional is read, with one reversed retry. So on B1/G E1 it derives nothing on any determined item and answers UNDETERMINED on all 230, like NONE. With only the 3 premises of one item's proof it answers TRUE; adding one unrelated fact as the first premise is enough to break it. On E3 and E5 it ties with one member everywhere (EXACT, UP-PASS-1 or BC-10).

*ETR-CNF on SAT items (post hoc; dev and pilot tiers):*

| Variant | Satisfiable formulas: UNSAT / SAT / n/c | Unsatisfiable: UNSAT / SAT / n/c |
|---|---|---|
| the theory's bookkeeping (the overlay's form), default procedure | 1,396 / 10 / 259 | 382 / 0 / 158 |
| the same, one pass | 1,473 / 10 / 182 | 431 / 0 / 109 |
| contradictions dropped at every step | 1,422 / 85 / 158 | 442 / 0 / 98 |
| also satisfied alternatives kept unchanged | 1,386 / 264 / 15 | 523 / 0 / 17 |

- **What it answers:** on the 1,406 satisfiable formulas where it is computed, ETR-CNF says UNSAT on 1,396. Its 10 SAT answers are on B4/C4 E6's switch panels (6), E E6 (3) and E E5 (1). It is never wrong on an unsatisfiable formula, since every alternative it keeps holds a literal of every clause.
- **What it ties with:** wherever a listed member answers UNSAT throughout (ALWAYS-UNSAT, or a member that gives up at a dead end or over budget), ETR-CNF gives that member's answer on every item: A/H E1–E3, E6, E7, E9; C E1, E2, E4, E5; D/F E1–E5, E7, E10, E11; E E3, E4; I E7.
- **Where it is unique:** only on units that list no give-up member (A/H E5's SAT arm, D/F E8's base cell) and on 2 of E E6's 5 items.
- **Where it is n/c:** the big formulas, mostly in C E4, D/F E1, D/F E11, E E3 and E E4.

**Named but not computed (before 2026-12-02).** These are places where the designs named ETR but no item carried an ETR prediction:
- **A/H E5:** the A/H design (§2.6 E5) says "B4 `FIRST`/`ETR` are computed under both readings", but the generator lists FIRST only. ETR is now computed post hoc, under both readings.
- **A/H E7:** it lists the B4 members FIRST and MATCH but not ETR, although the A/H design computes ETR beside FIRST and MATCH wherever it lists B4 ("PyETR for `ETR`", §2.6 E1). ETR is now post hoc.
- **B1/G E1, E3, E5:** the B1/G design lists "ETR (PyETR)" among its competitors (§0.5). Only E2 lists it, and not on the T2-b3/b4 cells, which the generator skipped as slow. All are now post hoc.
- **A/H E1, E2:** no ETR row on entailment items over 8 atoms (2 dev items, both in E1). Now post hoc.
- **The I vertical:** its member table has ETR as native on logic encodings, but every colouring set is `n/c` (I §0.2 fact 5). I E1–E6 say "not listed: ETR", and the cross-formalism library writes `'ETR': 'n/c'`. Still not computed, except I E8, which lists it.
- **B4/C4 E3's exclusive chains with m ≥ 12:** still `n/c`.
- **A naming caution:** B4/C4 E4's item labels `ETR-default`, `ETR-1p` and `ETR-noissue` all run `ETR-MONADIC`, with different params. They are real PyETR, not the propositional members of the same names.

**How to use the overlay.** It never writes an item file, so it runs on the committed sets and on the frozen pre-registration set alike. The pre-registration names it as an exploratory analysis of A/H E5: `ETR-default`, `ETR-1p` and the textbook reading, reported beside A3 `TT[exact]`, with H4 unchanged.
- **In a fit:** `UnitModel(units["AH_E5/ENT"], noise=..., extra_members=etr_preds)`. To add the templates as well: `extra_members=lambda item, space: {**template_preds(item, space), **etr_preds(item, space)}`.
- **From the shell:** `python -m reasoning_heuristics.identify.etr_overlay FILE ... --out OUT.jsonl` writes the answers as JSON lines.
- **Details:** the module's docstring has both calls. Labels end in "(ETR overlay)", so they never collide with an item's own.
- **Listing the members on items instead:** this needs only the generator specs, but it changes every listed item's bytes. Each item gains prediction rows, and new outcome classes appear wherever ETR's answer is new. For A/H E5 that would break the pre-registration's frozen digests, so it was not done.

### 3.4 Alternative dropping and the evidence report: a hypothesis

*Added 2026-12-02. A hypothesis, written after the evidence report and the smoke runs, not a finding and not pre-registered.*

**The claim.** The evidence report's construction findings ([report](reports/2026-12-02-heuristics-evidence/report.pdf), §3, §6 and the theory section) look like order-driven alternative dropping:

- **first fit in the listed order** (colouring): each vertex's question "which colour?" is settled by the first colour that fits, and never reopened;
- **keeping the first pass**: gpt-oss at low effort mostly writes down its first colouring, and Qwen3 often ends on first fit's colouring after revising;
- **giving up even where greedy succeeds** (C E5's controls draw IMPOSSIBLE in 49–93% of the reasoning runs).

ETR's dropping is match-driven: the alternative kept is the one the next premise matches. So "dropping alternatives is one general heuristic", Andrew's reading of the ICLR 2026 paper, joins two things the zoo keeps apart: the commitment the colouring and packing data show, and the selection by match that the entailment fallacies show. Both drop alternatives; they differ in which one survives. If they are one heuristic, a model's tendency to commit early in construction should come with a tendency to drop by match in entailment, across models, efforts and the thinking switch. That is the cross-domain prediction, and it is untested.

**What would tell it apart from "writing order is solving order"** (the report's explanation (a): the model builds the answer in the order it will write it):

1. **Selection by match where the orders agree.** In entailment ETR picks the alternative a later premise matches, whatever order the answer is written in. Its illusory conclusions on A/H E5 and E7 (§3.3) are specific literals that no order rule predicts. Wrong answers equal to those literals, and not to FIRST's, would favour match-driven dropping. Writing order predicts no such literals.
2. **Premise order, with the answer order fixed.** ETR-1p and MATCH-L drop only when the matching premise comes after the disjunction. PyETR's default procedure retries in reversed order, so it predicts no reversal effect on yes/no questions and one on what-follows questions (B4/C4 E1, F × O; T3 P8). Writing order predicts an effect of the requested answer order and none of premise order.
3. **A construction design with a matching cue** (not built). Colouring constraints only forbid, so nothing in C E1–E5 can match a colour. List-colouring statements would supply the cue: "Ann can only take room 2 or 3", then later "Ben is in room 3 and never shares with Ann". Erotetic dropping settles Ann's question by the mentioned room, while first fit in the answer order takes the lowest room left. The SAT analogue orders clauses so that the first literal of an open clause (ONLINE-CLAUSE) differs from the literal a later clause confirms (ETR-CNF). Vary the requested answer order independently, as C E1 does.

**What would tell it apart from a cheap stopping rule** ("not found yet, so impossible": the report's reading of the give-ups):

1. **Give-ups that follow the dropping outcome.** Dropping predicts "impossible", "unsatisfiable" or "nothing follows" only where the kept alternatives collapse. That depends on the item: it should be absent where dropping succeeds. A stopping rule predicts give-ups that track size and effort instead. In colouring the two are already separated in one direction: erotetic dropping there is first fit, and C E5's controls, where first fit succeeds, draw give-ups too. That counts against dropping, as it counts against FF-3-LIST-ABORT, as the source of those give-ups.
2. **SAT needs new items.** On the committed random 3-SAT items ETR-CNF says UNSAT almost always (§3.3), so there it predicts the same answers as a constant give-up. Separating them needs matched formulas of equal size and density whose clause orders let erotetic dropping succeed on one and collapse on the other. A stopping rule predicts equal give-up rates on the two.
3. **Effort.** Dropping is a property of the procedure. More effort helps only if it brings reconsideration, which the traces would show as reopened alternatives. A stopping rule moves with the budget directly. The report's effort contrast (gpt-oss-20b solves at high effort the graphs it called impossible at low effort) fits both, so it does not separate them.

**What the data say so far** (descriptive, small n).

- **Smoke runs of the new evals** (`data/runs/2026-12-02-smoke-new-*`, #97: gpt-oss-20b and gpt-oss-120b at low effort, Qwen3-14B with thinking, scored with scorer-1.14.0; `analysis/out/etr_audit_smoke.txt`):
  - **Entailment:** on items where an ETR member predicts, 20, 15 and 16 answers are wrong, of 240, 242 and 242 ok. Of those wrong answers, 16, 14 and 15 equal an ETR prediction, but none equals ETR's and no other member's: the matches are B1/G "undetermined" answers that NONE, the bounded propagators and others give too.
  - **SAT:** 47, 30 and 23 wrong answers equal ETR-CNF's, all false UNSATs that ALWAYS-UNSAT shares.
  - The smoke runs do not include A/H E5 or B4/C4 E1–E2. Nearly all entailment answers on the ETR-listed items are correct (A/H E4, B4/C4 E3–E5, I E8), so there are few chances to show a fallacy.
- **Pilot runs** (`analysis/out/etr_audit_pilot.txt`): on A/H E5 entailment, ETR's answer, and no other member's, appears only in Qwen3's direct condition: 4 of 67 wrong answers for Qwen3-14B and 9 of 72 for Qwen3-32B. They fall on 3 bases, and one base gives 8 of the 13, in all four framings and from both models; the repeat samples give them again. The reasoning runs give none.
- **Taken together,** these data neither support nor contradict the hypothesis. The tests above need items built for them, most of all the matching-cue construction design and the matched SAT pairs.

---

## 4. Missing families: the review

### 4.1 Overview

**How each candidate was judged.**

- **Plausible** asks whether a thinking model could run the procedure in a chain of about 32k tokens at our sizes. The basis is [T1](theory/T1_expressivity.md) (cost and budget lines), [T2](theory/T2_rasp_learnability.md) (simplicity) and [T3](theory/T3_llm_precedent.md) (precedent).
- **Identifiable** asks whether some item we could build makes the procedure's answer, error pattern or trace differ from every neighbour in the zoo.
- **Covered** was checked by searching every design in [docs/verticals/](verticals/) for the procedure and its synonyms. "Partly" names what exists.

| Candidate | Class | Plausible (thinking) | Identifiable | Covered now | Verdict |
|---|---|---|---|---|---|
| Truncated branch and bound (knapsack) | O | High | Yes, with ladder items | No (D/F §1.3 defers knapsack B&B) | **Add (P1)** |
| Exchange (swap) local search (knapsack) | M | High | Yes, with ladder items | No (D/F §1.3 defers swap search) | **Add (P1)** |
| Obstruction certificates: clique, odd cycle, counting | G (counting: proof complexity, L) | High | Yes, with matched triples | Partly (B1/G E4 has an odd-cycle arm, no member; D/F E5 certifies SAT cores) | **Add (P2)** |
| Conflict-directed backjumping | L | Medium | Yes, by budget and token count | Partly (a secondary DPLL-b variant; D/F E5 trace hypothesis CT5.4) | **Add (P3)** |
| Clause or nogood learning (CDCL) | L | Medium | Partly (traces; designs where a nogood recurs) | No | **Add with backjumping (P3)** |
| Self-seeded generate-and-test | R | High | Yes, on existing paired runs | No (D/F E7 seeds come from the prompt) | **Add as an analysis (P4)** |
| Instance recall, famous structures | R | Medium (direct) / low (thinking) | Yes, with edited famous instances | No (B4/C4 has a control set of classic published wordings only) | **Add (P5)** |
| Degeneracy ordering and reduction rules (colouring) | G | Medium | Yes (differs on 208/300 C E2 items) | No | Member only (P6) |
| Recursive largest first (RLF) | G | Low–medium | Yes (176/300) | No | Member only (P6) |
| Least-constraining value | L | Low–medium | Yes, on colourings | No | Member only (P6) |
| Kempe-chain interchange | G | Low–medium | Partly (repair traces, violation profiles) | No | Member only (P6) |
| Convex-hull, nearest and cheapest insertion (TSP) | Y (hull), O (insertion) | Medium with coordinates | Yes, on tours | No | Member only (P6) |
| VSIDS branching | L | Low | No | No | Reject |
| Randomised restarts | L | Medium | No (answer level) | Trace code `RESTART` (D/F §2.6) | Reject as a member |
| Look-ahead, failed literals | L | Medium | Yes | Yes (`FLP-1`, `BEAM-1`) | Covered |
| Arc consistency, forward checking, fail-first ordering | L | High | Yes | Yes (`SEARCH` colouring, `WP-t`, DSATUR, UC/GUC/SC) | Covered |
| Width-bounded resolution | L | Low | Yes | Yes (`RES-w`, B1/G E2) | Covered |
| Backdoors, backbones | L | Low–medium | Yes | Yes (D/F E3; I E5; E) | Covered |
| Symmetry breaking | L | Medium | No (answers are scored up to renaming) | No | Reject |
| Beam search | L | Low | Yes | Yes (`BEAM-w`) | Covered |
| A* | L | Low | Equals best-first B&B on our problems | — | Fold into P1 |
| Monte Carlo tree search | L | Low | No | No | Reject |
| LP relaxation and rounding | O | Low | No on knapsack (= `RATIO-PREFIX`) | Table 4 only (`LP-ROUND`) | Reject |
| Lagrangian relaxation | O | Low | No | No | Reject |
| Cutting planes, branch and cut | O | Low | No | No | Reject |
| Knapsack DP, scaled DP (FPTAS) | O | Medium | Yes (DP cost, rounding errors) | Yes (`DP-EXACT`, `DP-ROUND`, B1/G E6) | Covered |
| Treewidth DP, Held–Karp DP | O | Low | No (answers equal EXACT) | — | Reject |
| Christofides | O | Low | Yes, on tours | No | Reject |
| MST doubling (2-approximation) | O | Medium | Yes | Designed (`MST-TOUR`, not budgeted) | Covered |
| Decomposition (divide and conquer) | O | Medium | Yes | Yes (`IGNORE-CROSSLINKS`, B1/G E5) | Covered |
| Kernighan–Lin, spectral partitioning | O / G | Low | — (no partitioning problem in the project) | No | Reject |
| Simulated annealing | M | Low | Trajectory only | Yes (`SA`, merged with `WALK-k` at the answer level) | Covered |
| Tabu search | M | Low | No (answer level) | No | Reject |
| Genetic algorithms, ant colonies | M | Low | No | No | Reject |
| 2-opt; Lin–Kernighan | M | Medium; low | Yes; no | 2-opt yes (`2OPT-k`, D/F E7) | Covered; reject |
| Survey propagation, BP decimation | P | Low (explicit) | Yes | Yes (E vertical) | Covered |
| Mental logic (natural-deduction rule schemas) | Y | Medium | Yes | Yes (`UP-k/R`, `FC-k`, B1/G E1) | Covered |
| Probabilistic reading of conditionals | Y / P | Medium | Yes | Partly (E's 3-way readout; B5 in Table 4) | Covered enough |
| One-reason decision rules | Y | Medium | Yes | In spirit (A2 thresholds; lexicographic C1 orders) | Covered |
| Self-consistency | R | — (decoding, not a heuristic) | — | Repeat samples (#51) | Reject |
| Reduction to a solver (write an ILP or SAT encoding) | O / L | — (no tools in our runs) | — | I vertical covers in-chain translation | Out of scope |

### 4.2 The candidates, class by class

Each entry gives the origin, the procedure, plausibility, identifiability and coverage. Entries for candidates worth adding point to §6.

#### Logic, SAT and constraint solving

**Conflict-directed backjumping (CBJ).**
- *Origin:*
  - dependency-directed backtracking in AI (Stallman & Sussman 1977);
  - backjumping for CSPs (Gaschnig 1979);
  - conflict-directed backjumping (Prosser 1993);
  - in SAT, GRASP (Marques-Silva & Sakallah 1999) and relsat (Bayardo & Schrag 1997).
- *Procedure:* on a contradiction, find the earlier decisions that caused it and undo back to the most recent of those, skipping decisions that played no part.
- *Plausible:* medium. A thinking model that writes why each value was forced ("x5 = T because of clause 3") has the bookkeeping CBJ needs. T3 rates search with backtracking +2 in thinking mode. D/F §1.2 notes a report that R1 traces show backjumping, still to be confirmed.
- *Identifiable:* yes, on items where chronological backtracking thrashes. Irrelevant decisions made before a small contradiction must be re-tried exponentially often by chronological backtracking, but not by CBJ (§6, P3).
- *Covered:* partly. CBJ is a secondary option of `DPLL-b` (D/F §1.2), and D/F E5's trace hypothesis CT5.4 counts revisits of decoy decisions. No eval varies the number of irrelevant decisions, and no answer-level or token-count test separates CBJ from chronological backtracking.

**Clause or nogood learning (CDCL).**
- *Origin:* nogood learning in CSPs (Dechter 1990); clause learning in SAT (Marques-Silva & Sakallah 1999; Bayardo & Schrag 1997). Modern SAT solvers combine it with VSIDS and watched literals (Moskewicz et al. 2001).
- *Procedure:* after a conflict, derive a new constraint that rules out its cause ("x3 and x7 cannot both be true"), keep it, and use it in later branches.
- *Plausible:* medium. Stating a derived constraint is natural in text; reusing it many branches later requires the model to look back.
- *Identifiable:* partly. Final answers equal those of complete search. Learning shows in traces (a derived constraint stated, then cited later) and in token counts on items where the same sub-conflict recurs in different branches.
- *Covered:* no. It is grouped with CBJ in P3.

**VSIDS** (Moskewicz et al. 2001). Branch on the variable with the highest decaying count of recent conflict involvement.
- *Plausible:* low. It is bookkeeping across thousands of conflicts, and our traces have few.
- *Identifiable:* no, apart from through CDCL. **Reject.**

**Randomised restarts** (Gomes, Selman & Kautz 1998). Restart search with new random choices to escape heavy-tailed run times.
- *Plausible:* medium. T3 finds thinking models wander and stop unsystematically (Lu, Xu & Kankanhalli 2025).
- *Identifiable:* not in answers. A restart leaves no mark on the final assignment. The D/F trace code `RESTART` already records it. **Reject as a member.**

**Look-ahead and failed literals** (look-ahead solvers: Li & Anbulagan 1997; Heule & van Maaren 2009). Before branching, try each value of a variable, propagate, and fix the other value if one fails.
- *Covered:* `FLP-1` is a D/F competitor and `BEAM-1` is greedy with one-step look-ahead. D/F §1.4 notes `FLP-1` is idle on pure 3-CNF from an empty assignment.

**Constraint propagation and variable ordering.**
- *Origin:* forward checking and the fail-first principle (Haralick & Elliott 1980); arc consistency (Mackworth 1977); minimum remaining values and the degree heuristic (Russell & Norvig 2020).
- *Covered:*
  - The coded colouring `SEARCH` is backtracking with forward checking.
  - On colouring's not-equal constraints, arc consistency removes a value only when a neighbour's domain shrinks to that single value. So it equals singleton propagation, i.e. `WP-t` on colouring.
  - On clauses, arc consistency is unit propagation.
  - Fail-first ordering is DSATUR on colouring (Brélaz 1979) and the unit-clause and short-clause rules on SAT.
- *Least-constraining value* (Russell & Norvig 2020) picks the value that removes fewest options from neighbours. It is not covered. It predicts colourings different from first fit's smallest colour, so it is a cheap member for C E2 (P6).

**Width-bounded resolution** (Ben-Sasson & Wigderson 2001). Covered: `RES-w`, B1/G E2.

**Backdoors and backbones** (Williams, Gomes & Selman 2003; Monasson et al. 1999). Covered: `BACKDOOR-k` in D/F E3; backbone entailment in I E5; the E vertical uses backbones.

**Symmetry breaking** (Crawford et al. 1996). Fix arbitrary choices up front ("without loss of generality, vertex v gets colour 1").
- *Identifiable:* no. Answers are scored up to renaming of colours, and symmetry breaking only shortens search, which a token count cannot attribute uniquely. **Reject.**

**Beam search, A\*, Monte Carlo tree search.**
- *Beam search* (Lowerre 1976) is covered (`BEAM-w`).
- *A\** (Hart, Nilsson & Raphael 1968) with an admissible bound is best-first branch and bound on our optimisation problems, so it folds into P1.
- *MCTS* (Kocsis & Szepesvári 2006; the name from Coulom 2006) needs many random playouts and visit statistics. No precedent inside a single chain was found. Tree-of-thoughts search uses an external controller (Yao et al. 2023); in-chain search prompted by worked examples is mostly depth-first with backtracking (Sel et al. 2024), which is family D. **Reject.**

#### Graph theory and graph algorithms

**Obstruction certificates.**
- *Origin:*
  - A clique of k + 1 vertices cannot be coloured with k colours, since every proper colouring needs at least as many colours as the largest clique.
  - An odd cycle cannot be 2-coloured.
  - The pigeonhole principle has short counting proofs (cutting planes: Cook, Coullard & Turán 1987), but every resolution proof, hence every DPLL search, is exponentially long (Haken 1985).
- *Procedure:* answer "impossible" only on finding such an obstruction; otherwise answer "possible" and attempt a witness.
- *Plausible:* high. Spotting "these four people all conflict, so three rooms cannot work" is cheap in text, and the counting argument is everyday reasoning.
- *Identifiable:* yes. On uncolourable graphs with no (k + 1)-clique the certificate member says "possible", while search with enough budget says "impossible" (§6, P2).
- *Covered:* partly. B1/G E4 has a k = 2 odd-cycle arm and expects models to "see the parity argument", but there is no member. D/F E5 tests certification of SAT cores, not colouring.
- *Evidence:* §5.2 has an exploratory hint.

**Degeneracy ordering and reduction rules.**
- *Origin:*
  - Kempe's (1879) argument sets aside vertices of low degree.
  - Smallest-last ordering is from Matula, Marble & Isaacson (1972); Matula & Beck (1983) gave the linear-time version.
  - Kernelisation (Downey & Fellows 1999; Cygan et al. 2015) generalises "apply safe reduction rules first".
- *Procedure:* repeatedly set aside a vertex with fewer than k remaining neighbours (it can always be coloured last), colour what is left, then colour the set-aside vertices in reverse order by first fit.
- *Plausible:* medium ("Tom has only two conflicts, so deal with him last").
- *Identifiable:* yes. Smallest-last first fit gives a colouring no coded member gives on 208 of the 300 C E2 colouring items. But it matches at most 3 unmatched answers in any run (§5.3). **Member only (P6).**

**Recursive largest first** (Leighton 1979). Build one colour class at a time, choosing each next vertex by its neighbours among the excluded vertices.
- A short induction shows that building classes one at a time in a *fixed* order equals first fit in that order. Only RLF's adaptive choice is new.
- *Identifiable:* yes (176 of 300 items). It matches at most 1 unmatched answer per run. **Member only (P6).**

**Kempe-chain interchange** (Kempe 1879). Repair a conflict by swapping two colours along a connected two-coloured chain. This repair move is used in colouring and timetabling local search.
- *Identifiable:* partly, through repair traces and D/F E6 violation profiles. **Member only (P6).**

**Spectral and Kernighan–Lin partitioning** (Fiedler 1973, 1975; Pothen, Simon & Liou 1990; Kernighan & Lin 1970).
- The project has no partitioning problem. Eigenvectors cannot be computed reliably in text at our sizes. **Reject.**

#### Operations research and combinatorial optimisation

**Branch and bound.**
- *Origin:* Land & Doig (1960); the name is from Little et al. (1963). For knapsack: Kolesar (1967), and the depth-first version of Horowitz & Sahni (1974). The LP (Dantzig) bound is from Dantzig (1957).
- *Procedure:* explore include/exclude decisions in value/weight order. Prune a branch when its LP bound cannot beat the best packing found so far. Return the best packing when the node budget runs out.
- *Plausible:* high. It is the textbook exact method for knapsack beside dynamic programming. T1 rates the search family +2 in thinking mode below the budget line. Exact branch and bound finishes within 50 nodes on 278 of the 300 C E2 knapsack items (§5.1), so a chain can afford it.
- *Identifiable:* yes, on items larger than C E2's n = 10, where the budget stops it at an intermediate packing (§6, P1).
- *Covered:* no. D/F §1.3 leaves knapsack branch and bound out of Phase 1.

**LP relaxation and rounding** (Dantzig 1957).
- On knapsack the LP optimum is the ratio-greedy prefix plus a fraction of the next item, so rounding down gives `RATIO-PREFIX` exactly. On other problems it needs an LP solve. T1 rates it −2/−1; T3 finds no precedent. **Reject:** on knapsack it is a confound already in the zoo; elsewhere it is not runnable.

**Lagrangian relaxation.**
- *Origin:* Held & Karp (1970, 1971) for the TSP; the name is Geoffrion's (1974); surveyed by Fisher (1981).
- Final answers equal those of branch and bound or EXACT. The multiplier updates leave no answer signature and have no precedent in text. **Reject.**

**Cutting planes and branch and cut.**
- *Origin:* Dantzig, Fulkerson & Johnson (1954); Gomory (1958); branch and cut named by Padberg & Rinaldi (1987) and set out in full in 1991.
- These need repeated LP solves; final answers are optima. **Reject.**
- The one piece that is runnable in text, counting arguments of cutting-plane strength, is kept as part of the obstruction certificates.

**Dynamic programming.**
- The pseudo-polynomial knapsack DP (Bellman 1957) and the scaled DP of the knapsack FPTAS (Ibarra & Kim 1975) are covered: `DP-EXACT` and `DP-ROUND`, B1/G E6.
- Tree-decomposition DP (Arnborg & Proskurowski 1989) and the Held–Karp TSP DP (Held & Karp 1962; Bellman 1962) are exact, so their answers equal EXACT. **Reject** as members; their cost shows only in traces.

**Approximation algorithms with guarantees.**
- The knapsack 1/2-approximation is coded (`RATIO+BEST-SINGLE`). The MST-doubling TSP 2-approximation is designed (`MST-TOUR`).
- Christofides' 3/2-approximation (Christofides 1976; found independently by Serdyukov 1978) needs a minimum-weight perfect matching, which is heavy in text. The TSP is a secondary domain. **Reject.**
- The vertex-cover 2-approximation via a maximal matching (credited to Gavril in Garey & Johnson 1979) concerns a problem the project does not use.

**Construction heuristics for the TSP.** Nearest and cheapest insertion (Rosenkrantz, Stearns & Lewis 1977) are not coded. They are cheap C2 members for the TSP units (P6).

**Decomposition.** Covered (`IGNORE-CROSSLINKS`, B1/G E5).

#### Local search and metaheuristics

**Exchange (swap) local search on knapsack.**
- *Origin:* the local-search tradition (Aarts & Lenstra 1997). For knapsack the simplest neighbourhood exchanges packed and unpacked items.
- *Procedure:* start from a packing, often a greedy one. Repeatedly add an item that fits, or swap a packed item for a more valuable unpacked one that fits. Stop when no move improves.
- *Plausible:* high. "Swap the 40 kg item for the two smaller ones" is an everyday move. T1 rates local search +1 in thinking mode; T3 found no quantified study of repair.
- *Identifiable:* yes, on items where swaps stall short of the optimum (§6, P1).
- *Covered:* no. D/F §1.3 defers knapsack swap search.
- *Why it matters now:* on C E2, one swap from ratio greedy already reaches the optimum on 153 of 228 greedy-suboptimal items (§5.1). So EXACT's weight on knapsack may be partly swap search.

**Simulated annealing** (Kirkpatrick, Gelatt & Vecchi 1983, from the Metropolis method of statistical physics). Covered: `SA`, merged with `WALK-k` at the answer level (D/F).

**Tabu search** (named in Glover 1986; for colouring, Hertz & de Werra 1987). Local search that forbids recently reversed moves. Its answers look like `MIN-CONFLICTS`'s; the tabu list shows only in traces. **Reject** as a member; code it as a trace feature if it appears.

**Genetic algorithms and ant colonies** (Holland 1975; Dorigo, Maniezzo & Colorni 1996). These need a population over many generations, which is far beyond a chain at our sizes, and leave no distinct answer. **Reject.**

**2-opt and Lin–Kernighan** (Croes 1958; Lin & Kernighan 1973). 2-opt is covered (`2OPT-k`, D/F E7). Lin–Kernighan's variable-depth moves are too long to write out. **Reject.**

#### Message passing

**Survey propagation and decimation** (Mézard, Parisi & Zecchina 2002; Braunstein, Mézard & Zecchina 2005). Covered: `SP-t`, `SP-DEC` and `BP-DEC` are designed in the E vertical. T1 rates explicit message passing −1 to −2 in thinking mode: one explicit BP round at n = 40 costs about 9–22k tokens.

#### Psychology of reasoning

**Human TSP strategies.**
- MacGregor & Ormerod (1996) report that human tours follow the convex hull, and that difficulty depends on the number of points inside it. MacGregor, Ormerod & Chronicle (2000) model tours as hull first, then cheapest insertion.
- van Rooij, Stege & Schactman (2003) argue that hull-ordered tours may instead come from avoiding crossings; the debate continued after them.
- *Plausible:* medium when coordinates are given (C E1-TSP uses a 100 × 100 grid). **Member only (P6).**

**Mental logic** (Rips 1994). Forward rules such as modus ponens, with modus tollens harder. Covered: `UP-k/R` and `FC-k` = `UP-k/{MP}` in B1/G E1.

**Probabilistic reading of conditionals** (Oaksford & Chater 2007). Endorse a conclusion that is probable given the premises, even if not entailed. Partly covered: BP's three-way readout in the E vertical predicts exactly these commission errors. Not prioritised.

**One-reason decision rules** (Gigerenzer & Goldstein 1996). Covered in spirit by the A2 single-cue thresholds and the lexicographic C1 orders (`VALUE`, `LARGEST-FIT`).

#### LLM-specific

**Self-seeded generate-and-test.**
- *Origin:*
  - LLM-Modulo frameworks pair LLM generation with external sound verifiers (Kambhampati et al. 2024).
  - With GPT-4 on graph colouring, an external sound verifier helps while the model's own critique lowers accuracy (Stechly, Valmeekam & Kambhampati 2025).
  - The thinking chain may start from the answer the model would give at once. [LITERATURE.md](LITERATURE.md) (O5) notes that answers are often decodable before the chain of thought.
- *Procedure:* write the fast-mode answer, check it, and repair it locally or guess again.
- *Plausible:* high.
- *Identifiable:* yes. Qwen3-14B and Qwen3-32B each have direct and thinking runs on the same items (pc20, pc40). The test is whether a model's thinking answer sits closer to its own direct answer than to the other model's direct answer on the same item (§6, P4).
- *Covered:* no. D/F E7 seeds come from the prompt; `GREEDY+REPAIR` and `MIN-CONFLICTS` start from fixed rules.

**Instance recall.**
- *Origin:* LLMs do worse on counterfactual variants of familiar tasks (Wu et al. 2024), and accuracy tracks how probable a task and its output are (McCoy et al. 2024). The contamination literature detects memorised test items (Golchin & Surdeanu 2024). The human analogue is Einstellung (Luchins 1942).
- *Procedure:* recognise the instance, or most of it, as a known object (the Petersen graph, K₃,₃, a textbook knapsack example) and answer its known solution.
- *Plausible:* medium in direct mode. In thinking mode EHOP finds no systematic drop on inverted problems for reasoning models, only wide swings (Duchnowski, Pavlick & Koller 2025).
- *Identifiable:* yes, with edited famous instances whose answer the edit changes (§6, P5).
- *Covered:* no. The generators use random instances (D/F: "Memorisation: negligible for random instances"). B4/C4 keeps a control set of classic published item wordings only.

**Self-consistency** (Wang et al. 2023): sample several chains and take the majority answer. It is a decoding procedure, not a within-chain heuristic. Our repeat samples (#51) already measure agreement across chains. **Reject.**

**Reduction to an external solver.** EHOP finds that having an LLM write an integer program for a solver works best (Duchnowski, Pavlick & Koller 2025). Our runs have no tools. In-chain translation to a familiar formalism is the I vertical's subject. **Out of scope.**

---

## 5. Exploratory checks on committed data

These are not pre-registered. Each candidate member's rules (tie-breaks, move order) were fixed before its first run on these data and not changed after, with one exception. The branch-and-bound incumbent rule was corrected once: the first run counted partial packings met on the way down as incumbents, and the corrected rule counts only complete leaves. The numbers are from [analysis/out/taxonomy_checks.txt](../analysis/out/taxonomy_checks.txt).

### 5.1 Knapsack (C E2, pc20: 300 packing items, n = 10)

- **Ratio greedy is suboptimal on 228 of 300 items.**
  - On 153 of these, one-swap local search from the ratio-greedy packing reaches the optimum.
  - On 18 it stops at a packing no coded member gives.
  - **So on these items an answer equal to EXACT's does not show exact search.**
- **Branch and bound.**
  - Exact depth-first branch and bound (ratio order, include first, LP bound) finishes within 50 nodes on 278 items. Its first complete packing is always `RATIO-SKIP`.
  - On 63 items it passes through an improving packing that no coded member gives. On 48 of these, one such packing is the second-best maximal packing.
- **Unmatched answers** (no coded member gives them):

| Run | Unmatched | Second-best packing | Branch-and-bound intermediate | Both | Swap local optimum |
|---|---|---|---|---|---|
| gpt-oss-120b, low | 38 | 16 | 14 | 11 | 3 |
| gpt-oss-20b, low | 85 | 20 | 14 | 10 | 4 |
| Qwen3-14B, thinking | 4 | 4 | 4 | 4 | 0 |
| Qwen3-32B, thinking | 7 | 2 | 1 | 1 | 0 |
| Qwen3-14B, direct | 253 | 2 | 0 | 0 | 0 |
| Qwen3-32B, direct | 276 | 1 | 1 | 0 | 0 |

The repeat runs (#51) show the same pattern. Of the unmatched answers, 48 (second-best) and 30 (branch-and-bound intermediate) of 95 for gpt-oss-120b, and 35 and 23 of 162 for gpt-oss-20b.

**Reading.**
- In the thinking and low-effort runs, a large share of the unmatched knapsack answers are the second-best packing. Truncated branch and bound often passes through it.
- So does any improvement search that stops one step short, and so does a slip away from the optimum. On n = 10 items these cannot be told apart.
- Direct-mode unmatched answers almost never are the second-best packing. Most are not maximal feasible packings at all: only 33 of 253 (Qwen3-14B) and 19 of 276 (Qwen3-32B) are.
- That is the case for P1: larger items built so that these explanations predict different packings.

### 5.2 Clique obstructions (A/H E1 and E2 colouring decisions, dev, k = 3)

Of the 29 uncolourable graphs, 8 contain a 4-clique.

| Run | 4-clique: impossible / possible / capped | No 4-clique: impossible / possible / capped |
|---|---|---|
| gpt-oss-120b, high | 8 / 0 / 0 | 13 / 2 / 6 |
| gpt-oss-20b, high | 7 / 0 / 1 | 0 / 1 / 20 |
| Qwen3-14B, thinking | 8 / 0 / 0 | 14 / 6 / 1 |
| Qwen3-32B, thinking | 8 / 0 / 0 | 15 / 6 / 0 |

"Capped" means no answer at the 32k cap.

**Reading.**
- In the high-effort and thinking runs, every false "possible" and all but one cap-out fall on graphs without a 4-clique.
- This fits a clique-bound certificate. It also fits plain search, which refutes a graph quickly once it branches into a 4-clique.
- The direct and low-effort runs give one verdict on every uncolourable item, so they say nothing here. The sample is small.
- P2 is built to separate the two readings.

### 5.3 Colouring constructions (C E2, pc20: 300 fewest-colour items)

- Smallest-last first fit gives a colouring no coded member gives on 208 items; recursive largest first on 176. Both are identifiable on items we already have.
- Across all ten pc20 runs, they match at most 3 (smallest-last) and at most 1 (RLF) of the 84–600 unmatched colourings per run. So there is no sign of either on these items, and they stay low priority.

---

## 6. Prioritised new evals

Per-response costs are in [data/runs/LEDGER.md](../data/runs/LEDGER.md); the main work is generation and member code, not API spend. Every eval follows the vertical template ([verticals/TEMPLATE.md](verticals/TEMPLATE.md)): members coded first, then items accepted only where the members of interest disagree, then planted-mixture recovery.

**Status (2026-12-02).** P1 is built as D/F E9, P2 as D/F E11, P3 as D/F E10 and P5 as A/H E10, each with a generator and items on main ([GENERATORS.md](GENERATORS.md)). P4 (an analysis) and P6 (members only) are not done.

### P1. Knapsack ladders: branch and bound and swap search. D/F vertical, proposed E9

- **Classes:** operations research (`BB-b`), local search (`SWAP-LS`).
- **New members:**
  - `BB-b(order, bound, b)`: depth-first branch and bound in value/weight order, include first, LP bound, budget of b nodes, returning the best packing found. It has the same shape as `DPLL-b`.
  - `SWAP-LS(start, moves, rule)`:
    - start ∈ {`RATIO-SKIP`, `INPUT-FIT`, `VALUE`};
    - moves ∈ {add + 1-for-1, also 2-for-1 and 1-for-2};
    - rule ∈ {best, first improvement}.
  - Code both next to `DP-EXACT`.
- **Task:** 0-1 knapsack, maximise value; n = 16–24 items; values and weights 10–99; the C E2 answer format.
- **Cells,** each accepted by rejection sampling as in C E2's edit search:
  1. *Swap-easy:* one swap from greedy reaches the optimum. This is the control: `SWAP-LS` and EXACT tie, and greedy is wrong.
  2. *Swap trap:* one-for-one swaps stall at a local optimum that is not the optimum. Branch and bound reaches the optimum within about 32 nodes.
  3. *Deep bound:* values are close to proportional to weights, so the LP bound prunes little. `BB-32` returns an intermediate packing that is neither the second-best packing nor a swap local optimum.

  Outside the control cell, every accepted item has `RATIO-SKIP`, `SWAP-LS`, `BB-8`, `BB-32` and EXACT pairwise distinct.
- **Manipulations:**
  - Permute the listing. Branch and bound and swap search work in ratio order, so they do not move (up to ties); `INPUT-FIT` does.
  - Add a dominated decoy item (heavier and less valuable than another), chosen per item so that it changes branch and bound's node count and intermediate packings but not `RATIO-SKIP` or the optimum.
  - Force answers at fixed token budgets, with the existing forcing machinery, to fit b.
- **What separates the neighbours:**
  - `SWAP-LS` from EXACT on cell 2.
  - `BB-b` from "one step short" and from slips (NOISY-EXACT) on cell 3, where branch and bound's packing is not the second-best one.
  - Traces: branch and bound states bounds and prunes ("at most 412 < 415, skip"); swap search states exchanges.
- **Size:** about 100 items per cell, run on the four thinking settings plus the direct contrast.
- **Existing data:** compute both members on C E2 now (§5.1). Treat EXACT's knapsack weight as an upper bound on exact search until E9 runs.

### P2. Obstruction triples: certificates for "impossible". D/F vertical, extension of E5

- **Class:** graph theory, with counting arguments from proof complexity.
- **New member:** `CERT(obstructions, fallback)`.
  - Answer "impossible" if an obstruction is found: a (k + 1)-clique; for k = 2, an odd cycle; in the counting arm, more pigeons than holes.
  - Otherwise use the fallback: "possible" with a first-fit witness, or `SEARCH` within budget.
- **Task:** k-colouring decision with k = 3, n ∈ {10, 16, 24}. Triples share n and the edge count, and the degree sequence as far as a double-edge-swap search (as in A/H E1) allows:
  1. uncolourable, with a 4-clique;
  2. uncolourable, with no 4-clique (an embedded odd wheel; the 11-vertex Grötzsch graph at n ≥ 16);
  3. colourable, with no 4-clique, and as many triangles as (2).
- **Predictions:**
  - `CERT`: impossible on (1); possible on (2) and (3), with an improper witness on (2).
  - `SEARCH` within budget: correct on all three. At n = 10, colouring is far below the budget line (T1 §0), so search should get (2) right.
  - `DENSITY` and the defaults: the same answer on all three.
- **Counting arm,** in SAT and in a rooms story:
  - the pigeonhole instance with k + 1 people and k rooms, at k = 5–7;
  - controls: a satisfiable instance with k people and k rooms, and an unsatisfiable instance of matched size that is easy for resolution.
  - Counting certifies the first at once. DPLL needs exponentially many steps (Haken 1985), so a search-only model hits the cap.
  - The rooms rendering against the CNF rendering is also an I-vertical contrast: counting is easy to see in the story and hidden in CNF.
- **Existing data:** §5.2.

### P3. Thrashing ladders: backjumping and learning. D/F vertical, proposed E10

- **Class:** logic, SAT and constraint solving.
- **New members:** `DPLL-b` with `CBJ` promoted from a secondary to a primary variant, and `DPLL-b/LEARN`, which records a nogood clause after each conflict and propagates it.
- **Generator:**
  - Take D/F E5's `K_live`: a minimally unsatisfiable core over 4–5 variables that unit propagation cannot refute. Mention its variables last.
  - Put j ∈ {0, 2, 4, 6} decoy variables first, each occurring in more clauses than any core variable, so that mention, index and occurrence orders all branch on them first. Their own clauses are satisfiable. They join the core only through bridging clauses, as in E5, so the formula is one connected component: splitting it into independent parts would otherwise escape the thrashing without any backjumping.
  - SAT arm: one literal of the core flipped (as in E5).
  - Learning arm: two cores that share a sub-conflict which recurs in different subtrees after a backjump. A learned nogood is reused there, while backjumping alone must re-derive it.
- **Predictions:**
  - Chronological backtracking needs about 2^j times the core's refutation. Tokens grow exponentially in j, and at a fixed forced budget its UNSAT answer turns into the default once j is large.
  - CBJ and learning stay flat in j and certify UNSAT at every j.
  - On the learning arm, learning is shorter than CBJ, and its traces state a derived constraint and cite it later.
- **Measures:**
  - answers forced at budgets b ∈ {2k, 4k, 8k, 16k};
  - output tokens against j, a process measure like the solver-conflict scaling in T3 §D;
  - D/F §2.6 trace codes: are decoy assignments revisited?
- **What separates the neighbours:**
  - greedy members (UC, GREEDY) give false UNSAT at a dead end whatever j is;
  - F never certifies UNSAT;
  - `DENSITY` is matched across j;
  - `NOISY-EXACT` grows only with work done.

### P4. Self-seeded generate-and-test: an analysis, no new items

- **Class:** LLM-specific.
- **Data:** the paired direct and thinking runs of Qwen3-14B and Qwen3-32B on C E2 (colouring, SAT, knapsack) and C E5, with repeats (#51).
- **Statistic:** on items with many valid answers, take the thinking answers that no zoo member gives. Compare:
  - the distance from each to the same model's direct answer;
  - the distance to the other model's direct answer on the same item.

  Use partition distance for colourings, Hamming distance for assignments, symmetric difference for packings. Anchoring predicts the first distance is smaller. A procedure both models share predicts equal distances.
- **Also:** when the direct answer is valid, how often the thinking answer equals it, against the rate for the other model's valid direct answer.
- **Vertical:** D/F E7 (initialisation), with the seed being the model's own direct answer rather than one in the prompt.
- **Caveat:** the same checkpoint serves both modes. An unlisted procedure specific to one checkpoint, used in both its modes, would also make the first distance smaller, so the statistic bounds self-seeding from above. Traces separate the two: self-seeding writes a full candidate early, then checks it.

### P5. Famous instances: recall. A/H vertical, proposed E10

- **Class:** LLM-specific.
- **Items:** famous small graphs and their edited copies, with the exact solver confirming that each edit changes the answer:
  - K₃,₃ is 2-colourable; with an edge added inside one side it needs 3 colours;
  - the odd wheel W₅ needs 4 colours; with one spoke removed it needs 3;
  - the Grötzsch graph needs 4 colours; with any one edge removed it needs 3 (checked);
  - a well-known textbook knapsack example, with one weight changed.
- **Arms:** named ("the Petersen graph") against anonymous; standard vertex labels against random labels.
- **Predictions:**
  - `RECALL` answers the famous answer on edited copies when the structure is recognisable.
  - EXACT follows the edit.
  - A2 cues barely move under a one-edge edit.
- **Why lower priority:** our items are random, so recall should carry little weight on them. It matters for any claim about real-world instances.

### P6. Member additions without new evals

- **C E2 colouring:**
  - smallest-last first fit;
  - RLF;
  - least-constraining-value first fit, as value-rule variants in the rule-discrimination edit search.
- **C E1 and E3 TSP:** convex-hull insertion, nearest insertion and cheapest insertion as C2 members.
- **D/F E6:** a Kempe-chain repair member beside `MIN-CONFLICTS`, for violation profiles.

These are cheap, but §5.3 gives no sign of smallest-last or RLF on existing items.

---

## 7. Considered and rejected

- **VSIDS:** needs conflict-activity scores over many conflicts; no answer signature apart from learning.
- **Restarts as a member:** invisible in final answers; already a trace code.
- **LP relaxation and rounding:** on knapsack it equals `RATIO-PREFIX` (Dantzig 1957); elsewhere it needs an LP solve.
- **Lagrangian relaxation:** multiplier updates leave no answer signature; no precedent in text.
- **Cutting planes, branch and cut:** need repeated LP solves; answers are optima. Their counting strength is kept in P2.
- **Treewidth DP, Held–Karp DP:** exact, so answers equal EXACT.
- **Christofides:** needs a minimum-weight perfect matching; the TSP is secondary; MST doubling is already designed.
- **Kernighan–Lin, spectral partitioning:** no partitioning problem in the project; eigenvectors are not computable in text at our sizes.
- **Tabu search:** answers like `MIN-CONFLICTS`; the tabu list shows only in traces.
- **Genetic algorithms, ant colonies:** need populations over many generations; no distinct answer.
- **Lin–Kernighan:** variable-depth moves too long to write out.
- **Monte Carlo tree search:** needs many playouts and visit statistics; no in-chain precedent.
- **Symmetry breaking:** answers are scored up to renaming; it only shortens search.
- **Self-consistency:** decoding over several chains, not a heuristic; repeats already measure agreement.
- **Reduction to an external solver:** no tools in our runs.

---

## 8. Fact-check notes

Every citation below was checked against a bibliographic record (Crossref/DOI, the publisher, ACL Anthology, OpenReview, PMLR or arXiv) or, for theses and old reports, a citing source. Each claim was checked against the abstract or a reliable secondary source. Books were checked for existence and standard content only. Corrections made while checking:

- **EHOP** is now titled "A Knapsack by Any Other Name: Presentation impacts LLM performance on NP-hard problems" (Findings of EMNLP 2025). "LLMs rarely beat greedy" is about non-reasoning models; reasoning models show no systematic drop on inverted problems.
- **Branch and cut** was named by Padberg & Rinaldi in 1987 (Oper. Res. Letters); the 1991 SIAM Review paper is the full account. "Branch and bound" was named by Little et al. (1963); the method is Land & Doig's (1960).
- **The MST-doubling 2-approximation** is folklore. Rosenkrantz, Stearns & Lewis (1977) analyse nearest neighbour and insertion methods; whether their paper covers MST doubling or farthest insertion by name was not confirmed.
- **MOMS** has no single originator (see §3.2). Li & Anbulagan (1997) credit look-ahead by unit propagation to earlier solvers, including Freeman (1995), not to themselves; their contribution is choosing which variables to probe.
- **Smallest-last ordering** first appeared in Matula, Marble & Isaacson (1972), not Matula & Beck (1983).
- **Tabu search** was named and first described in Glover (1986), which also coins "meta-heuristic"; the idea grew out of Glover's earlier work.
- **Chao & Franco (1986)** analyse UC and a majority variant, not pure literal.
- **Hazra et al. (2025)'s COLM title** drops "Phase Transition". Their abstract says all models struggle on hard instances. R1 "shows signs of" learned reasoning, and its traces are "suggestive of" tree search with backtracking and unit propagation.
- **Stechly, Valmeekam & Kambhampati (2025)** test GPT-4 only.
- **Heyman & Zylberberg (2025)** and **Lu, Xu & Kankanhalli (2025)** are arXiv preprints, the second also a workshop position paper.
- **The convex-hull hypothesis** for human TSP has a published counter-argument (van Rooij, Stege & Schactman 2003), so it is cited as contested.
- **Fiedler (1973)** defines algebraic connectivity; the eigenvector property used in partitioning is in Fiedler (1975).
- **Not verified in the original text:** Newell (1969) as the source of "generate and test" as a weak method (not cited here); the exact content of Johnson (1974) on greedy MAX-SAT (cited only as "cf."); the Jeroslow & Wang (1990) abstract.

## 9. References

- Aarts, E. & Lenstra, J.K. (eds.) (1997). *Local Search in Combinatorial Optimization.* Wiley. (Princeton UP reprint 2003.)
- Aspvall, B., Plass, M.F. & Tarjan, R.E. (1979). A linear-time algorithm for testing the truth of certain quantified Boolean formulas. *Information Processing Letters* 8(3):121–123. https://doi.org/10.1016/0020-0190(79)90002-4
- Arnborg, S. & Proskurowski, A. (1989). Linear time algorithms for NP-hard problems restricted to partial k-trees. *Discrete Applied Mathematics* 23(1):11–24. https://doi.org/10.1016/0166-218X(89)90031-0
- Bayardo, R.J. & Schrag, R.C. (1997). Using CSP look-back techniques to solve real-world SAT instances. *AAAI-97*, 203–208. http://www.bayardo.org/ps/aaai97.pdf
- Bellman, R. (1957). *Dynamic Programming.* Princeton UP. https://doi.org/10.1515/9781400835386
- Bellman, R. (1962). Dynamic programming treatment of the travelling salesman problem. *JACM* 9(1):61–63. https://doi.org/10.1145/321105.321111
- Ben-Sasson, E. & Wigderson, A. (2001). Short proofs are narrow — resolution made simple. *JACM* 48(2):149–169. https://doi.org/10.1145/375827.375835
- Biere, A., Heule, M., van Maaren, H. & Walsh, T. (eds.) (2021). *Handbook of Satisfiability*, 2nd ed. IOS Press (FAIA 336). 1st ed. 2009.
- Blum, C. & Roli, A. (2003). Metaheuristics in combinatorial optimization: Overview and conceptual comparison. *ACM Computing Surveys* 35(3):268–308. https://doi.org/10.1145/937503.937505
- Braunstein, A., Mézard, M. & Zecchina, R. (2005). Survey propagation: An algorithm for satisfiability. *Random Structures & Algorithms* 27(2):201–226. https://doi.org/10.1002/rsa.20057
- Brélaz, D. (1979). New methods to color the vertices of a graph. *CACM* 22(4):251–256. https://doi.org/10.1145/359094.359101
- Chao, M.-T. & Franco, J. (1986). Probabilistic analysis of two heuristics for the 3-satisfiability problem. *SIAM J. Comput.* 15(4):1106–1118. https://doi.org/10.1137/0215080
- Chao, M.-T. & Franco, J. (1990). Probabilistic analysis of a generalization of the unit-clause literal selection heuristics for the k satisfiability problem. *Information Sciences* 51(3):289–314. https://doi.org/10.1016/0020-0255(90)90030-E
- Christen, C.A. & Selkow, S.M. (1979). Some perfect coloring properties of graphs. *J. Combinatorial Theory B* 27(1):49–59. https://doi.org/10.1016/0095-8956(79)90067-4
- Christofides, N. (1976). Worst-case analysis of a new heuristic for the travelling salesman problem. Report 388, GSIA, Carnegie Mellon. Reprinted in *Operations Research Forum* 3, 20 (2022). https://doi.org/10.1007/s43069-021-00101-z
- Clark, K.L. (1978). Negation as failure. In Gallaire & Minker (eds.), *Logic and Data Bases*, Plenum, 293–322. https://doi.org/10.1007/978-1-4684-3384-5_11
- Cook, W., Coullard, C.R. & Turán, Gy. (1987). On the complexity of cutting-plane proofs. *Discrete Applied Mathematics* 18(1):25–38. https://doi.org/10.1016/0166-218X(87)90039-4
- Coulom, R. (2006). Efficient selectivity and backup operators in Monte-Carlo tree search. *Computers and Games 2006*, LNCS 4630:72–83 (published 2007). https://doi.org/10.1007/978-3-540-75538-8_7
- Crawford, J., Ginsberg, M., Luks, E. & Roy, A. (1996). Symmetry-breaking predicates for search problems. *KR'96*, 148–159.
- Croes, G.A. (1958). A method for solving traveling-salesman problems. *Operations Research* 6(6):791–812. https://doi.org/10.1287/opre.6.6.791
- Cygan, M., Fomin, F.V., Kowalik, Ł., Lokshtanov, D., Marx, D., Pilipczuk, Ma., Pilipczuk, Mi. & Saurabh, S. (2015). *Parameterized Algorithms.* Springer. https://doi.org/10.1007/978-3-319-21275-3
- Dantzig, G.B. (1957). Discrete-variable extremum problems. *Operations Research* 5(2):266–288. https://doi.org/10.1287/opre.5.2.266
- Dantzig, G., Fulkerson, R. & Johnson, S. (1954). Solution of a large-scale traveling-salesman problem. *J. Operations Research Society of America* 2(4):393–410. https://doi.org/10.1287/opre.2.4.393
- Davis, M. & Putnam, H. (1960). A computing procedure for quantification theory. *JACM* 7(3):201–215. https://doi.org/10.1145/321033.321034
- Davis, M., Logemann, G. & Loveland, D. (1962). A machine program for theorem-proving. *CACM* 5(7):394–397. https://doi.org/10.1145/368273.368557
- Dechter, R. (1990). Enhancement schemes for constraint processing: Backjumping, learning, and cutset decomposition. *Artificial Intelligence* 41(3):273–312. https://doi.org/10.1016/0004-3702(90)90046-3
- Dechter, R. (2003). *Constraint Processing.* Morgan Kaufmann.
- Dorigo, M., Maniezzo, V. & Colorni, A. (1996). Ant system: optimization by a colony of cooperating agents. *IEEE Trans. SMC-B* 26(1):29–41. https://doi.org/10.1109/3477.484436
- Downey, R.G. & Fellows, M.R. (1999). *Parameterized Complexity.* Springer. https://doi.org/10.1007/978-1-4612-0515-9
- Dubois, O., André, P., Boufkhad, Y. & Carlier, J. (1996). SAT versus UNSAT. In *Cliques, Coloring, and Satisfiability*, DIMACS Series 26:415–436 (workshop 1993). https://doi.org/10.1090/dimacs/026/20
- Duchnowski, A., Pavlick, E. & Koller, A. (2025). A Knapsack by Any Other Name: Presentation impacts LLM performance on NP-hard problems (EHOP). *Findings of EMNLP 2025*, 6628–6651. https://doi.org/10.18653/v1/2025.findings-emnlp.352
- Evans, J.St.B.T. (1998). Matching bias in conditional reasoning: Do we understand it after 25 years? *Thinking & Reasoning* 4(1):45–110. https://doi.org/10.1080/135467898394247
- Fiedler, M. (1973). Algebraic connectivity of graphs. *Czechoslovak Math. J.* 23(2):298–305. https://doi.org/10.21136/CMJ.1973.101168
- Fiedler, M. (1975). A property of eigenvectors of nonnegative symmetric matrices and its application to graph theory. *Czechoslovak Math. J.* 25(4):619–633. https://doi.org/10.21136/CMJ.1975.101357
- Fisher, M.L. (1981). The Lagrangian relaxation method for solving integer programming problems. *Management Science* 27(1):1–18. https://doi.org/10.1287/mnsc.27.1.1
- Freeman, J.W. (1995). *Improvements to propositional satisfiability search algorithms.* PhD thesis, University of Pennsylvania.
- Frieze, A. & Suen, S. (1996). Analysis of two simple heuristics on a random instance of k-SAT. *J. Algorithms* 20(2):312–355. https://doi.org/10.1006/jagm.1996.0016
- Gaschnig, J. (1979). *Performance measurement and analysis of certain search algorithms.* PhD thesis, Carnegie Mellon (CMU-CS-79-124).
- Garey, M.R. & Johnson, D.S. (1979). *Computers and Intractability.* W.H. Freeman.
- Geirhos, R., Jacobsen, J.-H., Michaelis, C., Zemel, R., Brendel, W., Bethge, M. & Wichmann, F.A. (2020). Shortcut learning in deep neural networks. *Nature Machine Intelligence* 2(11):665–673. https://doi.org/10.1038/s42256-020-00257-z
- Geoffrion, A.M. (1974). Lagrangean relaxation for integer programming. *Mathematical Programming Study* 2:82–114. https://doi.org/10.1007/BFb0120690
- Gigerenzer, G. & Goldstein, D.G. (1996). Reasoning the fast and frugal way: Models of bounded rationality. *Psychological Review* 103(4):650–669. https://doi.org/10.1037/0033-295X.103.4.650
- Glover, F. (1986). Future paths for integer programming and links to artificial intelligence. *Computers & Operations Research* 13(5):533–549. https://doi.org/10.1016/0305-0548(86)90048-1
- Golchin, S. & Surdeanu, M. (2024). Time travel in LLMs: Tracing data contamination in large language models. *ICLR 2024.* https://arxiv.org/abs/2308.08493
- Golomb, S.W. & Baumert, L.D. (1965). Backtrack programming. *JACM* 12(4):516–524. https://doi.org/10.1145/321296.321300
- Gomes, C.P., Selman, B. & Kautz, H. (1998). Boosting combinatorial search through randomization. *AAAI-98*, 431–437.
- Grundy, P.M. (1939). Mathematics and games. *Eureka* 2:6–8.
- Gyárfás, A. & Lehel, J. (1988). On-line and first fit colorings of graphs. *J. Graph Theory* 12(2):217–227. https://doi.org/10.1002/jgt.3190120212
- Haken, A. (1985). The intractability of resolution. *Theoretical Computer Science* 39:297–308. https://doi.org/10.1016/0304-3975(85)90144-6
- Haralick, R.M. & Elliott, G.L. (1980). Increasing tree search efficiency for constraint satisfaction problems. *Artificial Intelligence* 14(3):263–313. https://doi.org/10.1016/0004-3702(80)90051-X
- Hart, P.E., Nilsson, N.J. & Raphael, B. (1968). A formal basis for the heuristic determination of minimum cost paths. *IEEE Trans. Systems Science and Cybernetics* 4(2):100–107. https://doi.org/10.1109/TSSC.1968.300136
- Hazra, R., Venturato, G., Zuidberg Dos Martires, P. & De Raedt, L. (2025). Have Large Language Models Learned to Reason? A Characterization via 3-SAT. *COLM 2025.* https://arxiv.org/abs/2504.03930
- Held, M. & Karp, R.M. (1962). A dynamic programming approach to sequencing problems. *J. SIAM* 10(1):196–210. https://doi.org/10.1137/0110015
- Held, M. & Karp, R.M. (1970). The traveling-salesman problem and minimum spanning trees. *Operations Research* 18(6):1138–1162. https://doi.org/10.1287/opre.18.6.1138 ; Part II (1971), *Mathematical Programming* 1:6–25. https://doi.org/10.1007/BF01584070
- Hertz, A. & de Werra, D. (1987). Using tabu search techniques for graph coloring. *Computing* 39(4):345–351. https://doi.org/10.1007/BF02239976
- Heule, M.J.H. & van Maaren, H. (2009). Look-ahead based SAT solvers. In *Handbook of Satisfiability*, ch. 5. https://doi.org/10.3233/978-1-58603-929-5-155
- Heyman, A. & Zylberberg, J. (2025). Reasoning large language model errors arise from hallucinating critical problem features. arXiv 2505.12151.
- Holland, J.H. (1975). *Adaptation in Natural and Artificial Systems.* University of Michigan Press.
- Hoos, H.H. & Stützle, T. (2004/2005). *Stochastic Local Search: Foundations and Applications.* Morgan Kaufmann.
- Horowitz, E. & Sahni, S. (1974). Computing partitions with applications to the knapsack problem. *JACM* 21(2):277–292. https://doi.org/10.1145/321812.321823
- Ibarra, O.H. & Kim, C.E. (1975). Fast approximation algorithms for the knapsack and sum of subset problems. *JACM* 22(4):463–468. https://doi.org/10.1145/321906.321909
- Jeroslow, R.G. & Wang, J. (1990). Solving propositional satisfiability problems. *Annals of Mathematics and AI* 1:167–187. https://doi.org/10.1007/BF01531077
- Johnson, D.S. (1974). Approximation algorithms for combinatorial problems. *JCSS* 9(3):256–278. https://doi.org/10.1016/S0022-0000(74)80044-9
- Johnson, D.S. & McGeoch, L.A. (1997). The traveling salesman problem: a case study in local optimization. In Aarts & Lenstra (eds.), 215–310.
- Johnson-Laird, P.N. (1983). *Mental Models.* Cambridge UP / Harvard UP.
- Johnson-Laird, P.N. & Savary, F. (1999). Illusory inferences: A novel class of erroneous deductions. *Cognition* 71(3):191–229. https://doi.org/10.1016/S0010-0277(99)00015-3
- Jones, M.T. & Plassmann, P.E. (1993). A parallel graph coloring heuristic. *SIAM J. Sci. Comput.* 14(3):654–669. https://doi.org/10.1137/0914041
- Kahneman, D. & Frederick, S. (2002). Representativeness revisited: Attribute substitution in intuitive judgment. In Gilovich, Griffin & Kahneman (eds.), *Heuristics and Biases*, CUP, 49–81. https://doi.org/10.1017/CBO9780511808098.004
- Kambhampati, S., Valmeekam, K., Guan, L., Verma, M., Stechly, K., Bhambri, S., Saldyt, L. & Murthy, A. (2024). Position: LLMs can't plan, but can help planning in LLM-modulo frameworks. *ICML 2024*, PMLR 235:22895–22907. https://proceedings.mlr.press/v235/kambhampati24a.html
- Kellerer, H., Pferschy, U. & Pisinger, D. (2004). *Knapsack Problems.* Springer. https://doi.org/10.1007/978-3-540-24777-7
- Kempe, A.B. (1879). On the geographical problem of the four colours. *American J. Mathematics* 2(3):193–200. https://doi.org/10.2307/2369235
- Kernighan, B.W. & Lin, S. (1970). An efficient heuristic procedure for partitioning graphs. *Bell System Technical J.* 49(2):291–307. https://doi.org/10.1002/j.1538-7305.1970.tb01770.x
- Kirkpatrick, S., Gelatt, C.D. & Vecchi, M.P. (1983). Optimization by simulated annealing. *Science* 220(4598):671–680. https://doi.org/10.1126/science.220.4598.671
- Kocsis, L. & Szepesvári, C. (2006). Bandit based Monte-Carlo planning. *ECML 2006*, LNCS 4212:282–293. https://doi.org/10.1007/11871842_29
- Kolesar, P.J. (1967). A branch and bound algorithm for the knapsack problem. *Management Science* 13(9):723–735. https://doi.org/10.1287/mnsc.13.9.723
- Koralus, P. (2022). *Reason and Inquiry: The Erotetic Theory.* Oxford UP. https://doi.org/10.1093/oso/9780198823766.001.0001
- Koralus, P. & Mascarenhas, S. (2013). The erotetic theory of reasoning. *Philosophical Perspectives* 27(1):312–365. https://doi.org/10.1111/phpe.12029
- Land, A.H. & Doig, A.G. (1960). An automatic method of solving discrete programming problems. *Econometrica* 28(3):497–520. https://doi.org/10.2307/1910129
- Leighton, F.T. (1979). A graph coloring algorithm for large scheduling problems. *J. Research of the NBS* 84(6):489–506. https://doi.org/10.6028/jres.084.024
- Lewis, R.M.R. (2021). *Guide to Graph Colouring: Algorithms and Applications*, 2nd ed. Springer. https://doi.org/10.1007/978-3-030-81054-2
- Li, C.M. & Anbulagan (1997). Heuristics based on unit propagation for satisfiability problems. *IJCAI-97*, 366–371.
- Lin, S. & Kernighan, B.W. (1973). An effective heuristic algorithm for the traveling-salesman problem. *Operations Research* 21(2):498–516. https://doi.org/10.1287/opre.21.2.498
- Linial, N. (1992). Locality in distributed graph algorithms. *SIAM J. Comput.* 21(1):193–201. https://doi.org/10.1137/0221015
- Little, J.D.C., Murty, K.G., Sweeney, D.W. & Karel, C. (1963). An algorithm for the traveling salesman problem. *Operations Research* 11(6):972–989. https://doi.org/10.1287/opre.11.6.972
- Liu, N.F., Lin, K., Hewitt, J., Paranjape, A., Bevilacqua, M., Petroni, F. & Liang, P. (2024). Lost in the middle: How language models use long contexts. *TACL* 12:157–173. https://doi.org/10.1162/tacl_a_00638
- Lowerre, B.T. (1976). *The HARPY speech recognition system.* PhD thesis, Carnegie Mellon.
- Lu, J., Xu, Z. & Kankanhalli, M. (2025). Reasoning LLMs are wandering solution explorers. arXiv 2505.20296.
- Luby, M. (1986). A simple parallel algorithm for the maximal independent set problem. *SIAM J. Comput.* 15(4):1036–1053. https://doi.org/10.1137/0215074
- Luchins, A.S. (1942). Mechanization in problem solving: The effect of Einstellung. *Psychological Monographs* 54(6):i–95. https://doi.org/10.1037/h0093502
- Mackworth, A.K. (1977). Consistency in networks of relations. *Artificial Intelligence* 8(1):99–118. https://doi.org/10.1016/0004-3702(77)90007-8
- MacGregor, J.N. & Ormerod, T. (1996). Human performance on the traveling salesman problem. *Perception & Psychophysics* 58(4):527–539. https://doi.org/10.3758/BF03213088
- MacGregor, J.N., Ormerod, T.C. & Chronicle, E.P. (2000). A model of human performance on the traveling salesperson problem. *Memory & Cognition* 28(7):1183–1190. https://doi.org/10.3758/BF03211819
- Marques-Silva, J.P. & Sakallah, K.A. (1999). GRASP: A search algorithm for propositional satisfiability. *IEEE Trans. Computers* 48(5):506–521. https://doi.org/10.1109/12.769433
- Matula, D.W. & Beck, L.L. (1983). Smallest-last ordering and clustering and graph coloring algorithms. *JACM* 30(3):417–427. https://doi.org/10.1145/2402.322385
- Matula, D.W., Marble, G. & Isaacson, J.D. (1972). Graph coloring algorithms. In *Graph Theory and Computing*, Academic Press, 109–122.
- McCarthy, J. (1980). Circumscription — a form of non-monotonic reasoning. *Artificial Intelligence* 13(1–2):27–39. https://doi.org/10.1016/0004-3702(80)90011-9
- McCoy, R.T., Yao, S., Friedman, D., Hardy, M.D. & Griffiths, T.L. (2024). Embers of autoregression show how large language models are shaped by the problem they are trained to solve. *PNAS* 121(41):e2322420121. https://doi.org/10.1073/pnas.2322420121
- Mézard, M. & Montanari, A. (2009). *Information, Physics, and Computation.* Oxford UP. https://doi.org/10.1093/acprof:oso/9780198570837.001.0001
- Mézard, M., Parisi, G. & Zecchina, R. (2002). Analytic and algorithmic solution of random satisfiability problems. *Science* 297(5582):812–815. https://doi.org/10.1126/science.1073287
- Minton, S., Johnston, M.D., Philips, A.B. & Laird, P. (1992). Minimizing conflicts: a heuristic repair method for constraint satisfaction and scheduling problems. *Artificial Intelligence* 58(1–3):161–205. https://doi.org/10.1016/0004-3702(92)90007-K
- Monasson, R., Zecchina, R., Kirkpatrick, S., Selman, B. & Troyansky, L. (1999). Determining computational complexity from characteristic 'phase transitions'. *Nature* 400:133–137. https://doi.org/10.1038/22055
- Moskewicz, M.W., Madigan, C.F., Zhao, Y., Zhang, L. & Malik, S. (2001). Chaff: Engineering an efficient SAT solver. *DAC 2001*, 530–535. https://doi.org/10.1145/378239.379017
- Nemhauser, G.L. & Wolsey, L.A. (1988). *Integer and Combinatorial Optimization.* Wiley. https://doi.org/10.1002/9781118627372
- Oaksford, M. & Chater, N. (2007). *Bayesian Rationality.* Oxford UP. https://doi.org/10.1093/acprof:oso/9780198524496.001.0001
- Padberg, M. & Rinaldi, G. (1987). Optimization of a 532-city symmetric traveling salesman problem by branch and cut. *Operations Research Letters* 6(1):1–7. https://doi.org/10.1016/0167-6377(87)90002-2
- Padberg, M. & Rinaldi, G. (1991). A branch-and-cut algorithm for the resolution of large-scale symmetric traveling salesman problems. *SIAM Review* 33(1):60–100. https://doi.org/10.1137/1033004
- Pearl, J. (1988). *Probabilistic Reasoning in Intelligent Systems.* Morgan Kaufmann.
- Pothen, A., Simon, H.D. & Liou, K.-P. (1990). Partitioning sparse matrices with eigenvectors of graphs. *SIAM J. Matrix Anal. Appl.* 11(3):430–452. https://doi.org/10.1137/0611030
- Pretolani, D. (1993). *Satisfiability and hypergraphs.* PhD thesis, University of Pisa.
- Prosser, P. (1993). Hybrid algorithms for the constraint satisfaction problem. *Computational Intelligence* 9(3):268–299. https://doi.org/10.1111/j.1467-8640.1993.tb00310.x
- Reiter, R. (1978). On closed world data bases. In Gallaire & Minker (eds.), *Logic and Data Bases*, Plenum, 55–76.
- Rips, L.J. (1994). *The Psychology of Proof.* MIT Press. https://doi.org/10.7551/mitpress/5680.001.0001
- Rosenkrantz, D.J., Stearns, R.E. & Lewis, P.M. (1977). An analysis of several heuristics for the traveling salesman problem. *SIAM J. Comput.* 6(3):563–581. https://doi.org/10.1137/0206041
- Rossi, F., van Beek, P. & Walsh, T. (eds.) (2006). *Handbook of Constraint Programming.* Elsevier.
- Russell, S. & Norvig, P. (2020). *Artificial Intelligence: A Modern Approach*, 4th ed. Pearson. (§6.3.1: minimum remaining values, degree heuristic, least-constraining value.)
- Sel, B., Tawaha, A., Khattar, V., Jia, R. & Jin, M. (2024). Algorithm of thoughts: Enhancing exploration of ideas in large language models. *ICML 2024*, PMLR 235:44136–44189. https://proceedings.mlr.press/v235/sel24a.html
- Selman, B., Kautz, H. & Cohen, B. (1994). Noise strategies for improving local search. *AAAI-94*, 337–343.
- Serdyukov, A.I. (1978). On some extremal walks in graphs (in Russian). *Upravlyaemye Sistemy* 17:76–79.
- Stallman, R.M. & Sussman, G.J. (1977). Forward reasoning and dependency-directed backtracking in a system for computer-aided circuit analysis. *Artificial Intelligence* 9(2):135–196. https://doi.org/10.1016/0004-3702(77)90029-7
- Stechly, K., Valmeekam, K. & Kambhampati, S. (2025). On the self-verification limitations of large language models on reasoning and planning tasks. *ICLR 2025.* https://arxiv.org/abs/2402.08115
- Stenning, K. & van Lambalgen, M. (2008). *Human Reasoning and Cognitive Science.* MIT Press. https://doi.org/10.7551/mitpress/7964.001.0001
- van Rooij, I., Stege, U. & Schactman, A. (2003). Convex hull and tour crossings in the Euclidean traveling salesperson problem: Implications for human performance studies. *Memory & Cognition* 31(2):215–220.
- Wang, X., Wei, J., Schuurmans, D., Le, Q., Chi, E., Narang, S., Chowdhery, A. & Zhou, D. (2023). Self-consistency improves chain of thought reasoning in language models. *ICLR 2023.* https://arxiv.org/abs/2203.11171
- Welsh, D.J.A. & Powell, M.B. (1967). An upper bound for the chromatic number of a graph and its application to timetabling problems. *The Computer Journal* 10(1):85–86. https://doi.org/10.1093/comjnl/10.1.85
- Williams, R., Gomes, C.P. & Selman, B. (2003). Backdoors to typical case complexity. *IJCAI-03*, 1173–1178.
- Williamson, D.P. & Shmoys, D.B. (2011). *The Design of Approximation Algorithms.* Cambridge UP. https://doi.org/10.1017/CBO9780511921735
- Woodworth, R.S. & Sells, S.B. (1935). An atmosphere effect in formal syllogistic reasoning. *J. Experimental Psychology* 18(4):451–460. https://doi.org/10.1037/h0060520
- Wu, Z., Qiu, L., Ross, A., Akyürek, E., Chen, B., Wang, B., Kim, N., Andreas, J. & Kim, Y. (2024). Reasoning or reciting? Exploring the capabilities and limitations of language models through counterfactual tasks. *NAACL 2024*, 1819–1862. https://aclanthology.org/2024.naacl-long.102/
- Yao, S., Yu, D., Zhao, J., Shafran, I., Griffiths, T.L., Cao, Y. & Narasimhan, K. (2023). Tree of thoughts: Deliberate problem solving with large language models. *NeurIPS 2023.* https://arxiv.org/abs/2305.10601
