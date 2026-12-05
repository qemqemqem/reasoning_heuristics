# [TODO Title. Options: (a) *Testing the Whole Zoo: Which Heuristics Do Language Models Use on NP-Hard Problems?* (b) *Many Candidate Heuristics, Few Winners: What Language Models Do on NP-Hard Problems* (c) *Which Heuristic? Systematically Identifying What Language Models Do on NP-Hard Problems* (d) the old working title, *Greedy by Default? Identifying the Heuristics Language Models Use on NP-Hard Problems*, which promises a single heuristic]

> **Skeleton, written for us.**
>
> - `XX`, `+XX pp` and `0.XX` are stand-ins showing the *kind* of metric we will report. `[TODO …]` marks text to write.
> - **The premise** (Andrew, 2026-12-02): there are many possible heuristics; we test all of them, systematically; we report the ones we find evidence for. The Abstract, §1, §2 and Appendix H are written around it. Analysed runs now cover 11 of the 55 evals; a smoke test of the plumbing answered 41 more on 2 December, not analysed for heuristics, and three need runner support (§1).
> - **Where the numbers come from** (updated 2026-12-04). The Abstract, §1, §7 and §9 lead with the **pre-registered rerun**: the plan [preregistration/2026-12-02-rerun.md](preregistration/2026-12-02-rerun.md), frozen at the tag `prereg-2026-12-02`; its outputs in [analysis/out/prereg_2026_12_02/](../analysis/out/prereg_2026_12_02/); and the results report ([reports/2026-12-04-rerun-results/report.pdf](reports/2026-12-04-rerun-results/report.pdf), cited as "results report §N"). Decision words follow the plan's rule: *confirmed* (gpt-oss), *supports* (Qwen3-14B), *holds in both families* (both). The solver-order pilot (C E7, [analysis/out/solver_order.md](../analysis/out/solver_order.md)) is **exploratory**. Everything else is **preliminary**: the evidence report ([reports/2026-12-02-heuristics-evidence/report.pdf](reports/2026-12-02-heuristics-evidence/report.pdf), "report §N") and, for the B4/C4 evals, [analysis/out/prelim_2026_11_18.json](../analysis/out/prelim_2026_11_18.json): descriptive counts on development and pilot items, with analyses chosen after seeing the data. The counts of heuristics and evals are from [heuristic_member_classes.csv](heuristic_member_classes.csv) and [heuristic_classes.csv](heuristic_classes.csv) (checked by [analysis/member_class_check.py](../analysis/member_class_check.py)) and [GENERATORS.md](GENERATORS.md), as of 4 December.
> - The literature in §1, §2 and Appendix H comes from literature report G ([literature/G_greedy_single_pass.md](literature/G_greedy_single_pass.md)), [LITERATURE.md](LITERATURE.md), slices A–F ([literature/](literature/)) and [theory/T3](theory/T3_llm_precedent.md); Richardson et al. 2026 was read directly (arXiv v3). The frameworks (§3) and heuristic families (§5) are filled in briefly from reports E and F.
> - The theoretical priors (§4 budget lines, §5.2, Table 14's prior column, §10 and Tables 15–16) are filled in from [theory/](theory/README.md). They were written before any data and should stay frozen once the first run starts.
> - Section ↔ plan:
>   - §3 = Step 1 (real problems are NP-hard)
>   - §5 = Step 2 (heuristic families)
>   - §7 = Step 3 (evals)
>   - §8 = Step 4 (interpretability)
>   - §9 = Step 5 (the table)
>   - §10 = Step 6 (RASP-L explanation)
>
> **Labels:** heuristic *families* are **A–I**. *Depth* is **const** (O(1) rounds: possible in one forward pass), **polylog** (polylog rounds), or **seq** (inherently sequential: P-complete or exponential, so it needs chain of thought).

**Authors:** [TODO]

**Contents.** Abstract · §1 Introduction · §2 Related work · §3 Real-world problems are well modelled by NP-hard problems · §4 From hardness to heuristics: the budget line · §5 A taxonomy of heuristics for NP-hard problems · §6 Method: identifying heuristics from answers · §7 Behavioural evidence · §8 Mechanistic evidence · §9 Evidence summary · §10 Why this heuristic? A RASP-L account · §11 Discussion · §12 Conclusion · Appendices A–H (H: Literature review)

---

## Abstract

[TODO 150–200 words; this draft is about 220. Its colouring, entailment and give-up numbers come from the pre-registered rerun (§7); the SAT sentence is preliminary (report §7).] Draft:

> Many problems people bring to language models are NP-hard. Models must use heuristics where exact search exceeds their budget, and may choose them elsewhere. Which ones? Earlier studies mostly tested one candidate at a time, usually greedy construction judged by accuracy. We code 230 candidate heuristics from eight research traditions, from defaults and surface cues to SAT solving, operations research, local search and the psychology of reasoning, including the erotetic theory of reasoning. The study is designed to test all of them systematically, in 55 evaluations whose items are built so the candidates disagree: a model's wrong answers are matched exactly to each candidate's, against stated chance levels and controls. A pre-registered test on 1,780 fresh items confirmed seven of eight predictions from the first runs in two gpt-oss models; five also hold in a second family (Qwen3-14B with thinking). On graph colouring, 16–36% of gpt-oss's wrong colourings and 48% of Qwen3's are exactly first fit in the listed vertex order, against under 1% by chance, and on one evaluation the order the answer must be written in (or the last list before the question) moves the colouring. A familiar reading of "either … or" can override a stated redefinition, and gpt-oss calls solvable graphs impossible even where list-order greedy succeeds. Most SAT errors match no candidate (preliminary).

[TODO when they exist: one sentence each on the mechanistic evidence (§8) and the RASP-L account (§10).]

---

## 1. Introduction

**Real problems are hard.** People ask language models to schedule meetings, stay within a budget, plan routes, configure products and check whether a conclusion follows from a set of rules. The problems underneath are NP-hard or coNP-hard in general (§3). [TODO polish. Andrew's earlier statement of this: Richardson 2025, "Many Common Problems are NP-Hard", Mechanistic Mind.]

**So models must use heuristics.** A transformer does a fixed amount of computation per token, and models usually answer in far fewer tokens than exhaustive search would need. On an instance whose search exceeds the model's budget, the model cannot be running an exact algorithm (§4). What it runs instead is a *heuristic*: a cheap procedure that is right on many instances and wrong on others in a characteristic way.

**There are many candidate heuristics.** Computer science offers greedy construction in several orders, unit propagation, backtracking search cut off at a budget, local repair, message passing and decomposition. The psychology of reasoning offers restricted readings of the premises. One of these is the *erotetic theory of reasoning* (ETR; Koralus & Mascarenhas 2013; Koralus 2022). In ETR, reasoners manage questions and their candidate answers: they hold the alternatives a premise raises and filter them as new premises arrive. The filtering can drop relevant alternatives too early, and that produces characteristic fallacies (Richardson et al. 2026). Simple baselines answer without solving: a default, a surface cue, a random guess. And language models have a habit of their own: answering the familiar textbook version of a problem instead of the one asked. On a well-chosen item each candidate gives a different answer, so each predicts a different error.

**Earlier studies mostly tested one candidate at a time.** Several conclude that non-reasoning LLMs are greedy, on NP-hard problems or in deduction, from accuracy against greedy baselines (EHOP: Duchnowski et al. 2025; GraphArena: Tang et al. 2025) or from reading traces (Saparov & He 2023; Hazra et al. 2025). AlgoTrace matched one reasoning model's early TSP tours to the nearest-neighbour tour (Lippl et al. 2025). Richardson et al. (2026) tested one theory, ETR, on 38 models. A few studies compared several candidates. Chen et al. (2026) compared a depth-one planner with a full-tree planner as accounts of the moves of 14 model runs, mostly reasoning models, in a board game. Studies of deduction compared several human strategies or cognitive heuristics (Mondorf & Plank 2024; Bertolazzi et al. 2024). We found none that stores many candidates' exact answers on every item and counts how often a model's wrong answers equal each one, against a chance level (§2). A study of one heuristic can show that a model's answers fit it. It cannot show that the heuristic fits better than its rivals, unless the rivals are tested on the same items.

**The premise of this paper.** There are many possible heuristics, so we list as many as we can, test every one we list, systematically, and report the ones we find evidence for. We have coded 230 candidate heuristics for NP-hard problems, each a precise procedure with a reference implementation. (The count is of registry entries, less the noise models and exact references: one procedure can have an entry per domain or answer format.) By mechanism they group into nine families, from defaults and surface cues (A) through greedy construction (C), truncated search (D) and local repair (F) to strategy selection (I); since 2 December the erotetic theory's alternative dropping has its own sub-family, B4e, and one obstruction-certificate procedure sits outside the families. By origin they come from eight research traditions, from SAT solving, graph algorithms and operations research to the psychology of reasoning, which contributes ETR and mental models as candidates in family B4 (§5; [HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md)). The candidates for each domain are scored on the same items by the same rules; 220 of the 230 are listed on the items built so far, and the other ten (five TSP members, three SAT scoring rules, one matching variant, and ETR's SAT form, which is computed after the fact) are coded but not listed on any item. Analysed runs now cover 11 of the 55 evals: the nine of the first runs, I E6 (in the pre-registered rerun) and C E7 (added on 2 December, in an exploratory pilot). The other 44 have items: 41 that three models answered once in a smoke test of the plumbing on 2 December (not analysed for heuristics, apart from an exploratory audit of ETR's predictions), and A/H E8, B4/C4 E7 and C E6, whose items need runner support that is not built yet ([results/2026-11-18-preliminary.md](results/2026-11-18-preliminary.md); [STATUS.md](STATUS.md)). In those runs, and in the pre-registered test that followed, one candidate stands out on graph colouring, against a stated chance level: first fit in the order the vertices are listed. A familiar "textbook" reading of a redefined connective (A3) also holds up, on one kind of entailment item.

**How we test them.**

1. **Items built to separate the candidates.** Each eval's items are built so that the candidates give different answers from each other, not only from the right answer. There are 55 evals in seven verticals, with 6,390 development items (§6.1, Appendix A; [GENERATORS.md](GENERATORS.md)).
2. **Exact matching.** Every item stores the right answer and the answer of every candidate listed for it. A model's wrong answer counts for a candidate only if it equals that candidate's answer. For a colouring, equal means the same grouping of vertices, whatever the colour names.
3. **Chance levels and controls.** Each count is compared with a stated *chance level*: the count expected if the model did something else plausible, such as running the same greedy rule in a random order. Controls keep the task fixed while a candidate's predicted failure moves, for example graphs on which list-order greedy succeeds.
4. **Mixture weights.** For each eval unit and model setting, a fit gives each candidate a *weight*, the share of the answers it explains, with an interval, and leaves a share unexplained (§6.2). The fitting method is first checked by recovering heuristics planted in simulated models (§6.4). In the first runs, all four reasoning-run colouring fits failed some of their checks against the data under the pre-registered noise model, so those weights are read as nearness to a candidate, not as proof that it was used (report §3.3).
5. **Priors and mechanisms.** Theory scored every family before the data (§5.2, §10). [TODO Phase 2: probes and interventions for the families with behavioural weight (§8).]

**What we find so far.** Analysed runs cover 11 of the 55 evals. The first runs covered 9 evals, with four models in two families: gpt-oss-20b and gpt-oss-120b at low and high reasoning effort, and Qwen3-14B and Qwen3-32B with thinking on (and off, as a contrast). They gave descriptive counts on development and pilot items, with analyses chosen after seeing the data (report §1). A pre-registered rerun then turned four of the evidence report's six claims into eight predictions, tested on 1,780 fresh items with two samples per item (§7); its SAT and effort claims were not retested. Its confirmatory runs are gpt-oss-20b and gpt-oss-120b at low effort, one family; Qwen3-14B with thinking, from a second family, is a pre-registered replication. Seven predictions were confirmed, one was inconclusive and none was disconfirmed; five also hold in both families. By grade:

- **Holds in both families: first fit in the listed order, on colouring** (H1). First fit takes the vertices in the order the prompt lists them and gives each the smallest colour its neighbours do not already use, never going back. On fresh items, 78 of gpt-oss-20b's 484 wrong colourings, 173 of gpt-oss-120b's 477 and 178 of Qwen3-14B's 370 are exactly its output, against about 1.3–1.6 matching graphs per run expected if the model ran first fit in a random order. In the first runs the same rule in other orders (by degree, by saturation, by label) matched far less often (report §3). These 16-vertex graphs sit below the budget line by T1's estimate, which was made for random graphs (§4), and Qwen3 spends far fewer tokens on them than its cap allows, so for Qwen3 at least, first fit there looks like a shortcut the model chooses, not one that compute forces (report §9).
- **Holds in both families, on one formalism: the order the answer is written in** (H2a, H2c). On C E1, changing only the requested answer order moves the colouring away from first fit in the listing and towards first fit in the new order, and where the two orders conflict the answer order wins (38 against 7 and 108 against 4 in gpt-oss, 82 against 9 in Qwen3-14B). There the requested order is also the last vertex list before the question, so these tests cannot tell the two apart. With the problem written as English statements about exam slots (I E6), the effect was not shown (H2b, inconclusive in both families). An exploratory pilot that separates the answer order from the last list (C E7, §7.4) found the answer order acting even when stated before the graph, and the listing order acting too in two of the three models.
- **Holds in both families: a familiar reading over a stated rule** (H4, family A3). Told that "either A or B" means neither, models give the usual answer more often when the redefinition is not restated just before the question: by 0.114 and 0.327 of paired answers in gpt-oss, and 0.231 in Qwen3-14B. gpt-oss-20b's interval reaches down to 0.027.
- **Confirmed in gpt-oss: most give-ups are not list-order dead ends** (H5a). All the graphs are 3-colourable. Control graphs, on which list-order greedy succeeds, draw IMPOSSIBLE in 148 and 111 of 160 ok answers, 0.98 and 0.80 times as often as graphs where it gets stuck (Qwen3-14B: inconclusive). Asking for 3 colours does not lower success by 0.10 or more against "as few as possible" (H5b, holds in both families, though at a floor in gpt-oss-20b). That fits a stopping rule ("not found yet, so impossible"), but satisficing fits it too, and gpt-oss-20b's give-ups often come with no attempt at all. A failed pass in another order is not ruled out (report §6).
- **Confirmed in gpt-oss only: greedy packing on knapsack** (H3). Wrong packings are greedy packings more often than near-optimality alone predicts, by 0.073 and 0.161 of wrong packings; gpt-oss-20b's interval reaches below the floor of 0.05. Qwen3 was not run on knapsack.
- **Preliminary, not retested:** most wrong SAT assignments match no listed procedure (report §7); at high effort gpt-oss mostly answers correctly where it finishes, and runs out of tokens otherwise (report §8).
- **Not yet tested in practice** (our reading of the preliminary results, not a label of the report): ETR and the other B4, B4e and C4 heuristics, that is, restricted readings and online updating. On the two B4/C4 evals analysed so far (development items only), the five reasoning runs (gpt-oss-20b at low and high effort, gpt-oss-120b at high effort, both Qwen3 models with thinking on) got all but 8 of their 1,895 parsed answers right, which leaves almost nothing to explain. Qwen3 with thinking off erred more, 11 to 26 times per eval ([analysis/out/prelim_2026_11_18.json](../analysis/out/prelim_2026_11_18.json)).

The confirmatory decisions follow a rule frozen before any model saw the items; the replication's are a pre-registered secondary analysis, and the combined statements ("holds in both families") carry a familywise error of up to about 0.10. Family and setting change together (gpt-oss at low effort, Qwen3 with thinking). The items are fresh but on the development tier, one generated set per eval; the main study's held-out test split is unspent. The other findings remain descriptive counts or exploratory analyses.

**Why it matters.** [TODO predicting failures; benchmark design; when to add thinking budget or tools. Error composition, not error rate.]

**Contributions.**

1. **The candidates.** A taxonomy of heuristics for NP-hard problems: 230 coded so far, each with a reference implementation, in families that each have a predicted error signature and a depth class. It is organised by mechanism (nine families) and by origin (eight research traditions), and it puts the psychology of reasoning, ETR included, beside computer science (§5).
2. **The test.** A method that scores the candidates for each domain on the same items: items built so that the candidates disagree, exact matching of wrong answers against stated chance levels and controls, and mixture weights with intervals, validated by recovering planted heuristics (§6).
3. **The evidence.** Behavioural evidence from a pre-registered test on fresh items in two gpt-oss models, with a pre-registered replication in a second family (Qwen3-14B), and earlier exploratory runs (§7, §9). The standout is first fit in the listed order on colouring: confirmed in gpt-oss, and it holds in both families. [TODO Phase 2: mechanistic evidence for the standout (§8).]
4. **Priors written before the data.** Theoretical priors for every family (§5.2, §10): what transformers can compute in one pass and with thinking, which programs training would select (tested RASP-L programs and their length–accuracy frontier), and what LLMs are already known to do. We compare them with the data, including the priors that failed.
5. **The problems.** A comparison of formal models of real-world reasoning problems, and the case for [TODO chosen models] (§3).

**Figure 1** — [TODO The evidence table (Table 14) as a heatmap: every family's weight, with the standout row highlighted.]

---

## 2. Related work

Short here. Appendix H is the full review. It adapts literature report G, adds slices A–F, and marks what we read of each paper.

**Studies of one heuristic in LLMs.** That LLMs act greedily on NP-hard problems has been published several times, mostly at the level of accuracy. EHOP builds hard instances from those its greedy baselines do not solve optimally. Non-reasoning models' accuracy falls there, which the authors read as "further evidence … that they primarily follow a greedy strategy" (Duchnowski et al. 2025). GraphArena reports that on six NP-complete graph tasks LLMs "typically default to greedy algorithms", on the evidence of win/tie/lose records against baselines (Tang et al. 2025). We found two studies that compare reasoning models' outputs with a named greedy or myopic procedure. AlgoTrace finds that Phi-4-Reasoning often opens TSP with exactly the nearest-neighbour tour from city 0 and then edits it, far more often than its base model does (Lippl et al. 2025). Chen et al. (2026) find that although reasoning models write lookahead in their traces, a depth-one ("myopic") planner best predicts the four-in-a-row moves of 14 model runs, mostly reasoning models: where it and a full-tree planner disagree, it alone is right 1,236 times against 512. Neither study tests a listed-order procedure against a chance level. Other studies read traces or sort errors. In deduction, a model that strays from the proof path seldom returns to it (Saparov & He 2023). Non-reasoning models use premises in the listed order, and scrambling the order raises false "cannot be proved" answers (Chen et al. 2024). On 3-SAT, annotated example traces (not counts) show GPT-4o searching greedily without backtracking, while R1 backtracks but often stops early (Hazra et al. 2025). Many of reasoning models' false "uncolourable" answers follow edges the model hallucinated (Heyman & Zylberberg 2025b). Most of these test one candidate, or one candidate against the optimum. None stores several named candidates' exact answers per item and counts matches of wrong answers against a chance level.

**Human heuristics and fallacies.** LLMs learn from human text, so human reasoning supplies candidates. In ETR (Koralus & Mascarenhas 2013; Koralus 2022), reasoners hold the alternatives a premise raises and filter them as new premises arrive; dropping relevant alternatives too early produces characteristic fallacies (Richardson et al. 2026). Koralus & Wang-Maścianica (2023) found the share of answers ETR predicts rising from GPT-3 to GPT-3.5 and GPT-4. Richardson et al. (2026) generated 383 problems with PyETR, an implementation of the theory, and tested 38 models. The share of a model's errors that were ETR-predicted fallacies tended to rise with its Chatbot Arena Elo (Spearman ρ = 0.360, p = 0.0265; the authors call the claim correlational), while accuracy showed no relation to Elo. Reversing the premise order reduced fallacies in many models, as it does in people. That study tested ETR alone, without rival theories. Other comparisons with people point both ways: larger PaLM 2 models' syllogism errors look more like deliberate mental-model reasoning (Eisape et al. 2024), but the intuitive errors of earlier GPT models largely disappear in ChatGPT and GPT-4 (Hagendorff et al. 2023). Outside logic, people solving knapsack problems start with the items of best value per weight, then search for improvements, and rarely remove items they added early (Murawski & Bossaerts 2016). Decision research supplies a method for telling strategies apart from choices: each strategy predicts the choices up to an error rate, and single strategies and mixtures are compared by likelihood (Bröder & Schiffer 2003; Davis-Stober & Brown 2011), with decision times and confidence added where available (Glöckner 2009). Slice B found no application to LLMs with designed discriminating items and a chance baseline, at moderate confidence because its search was cut short (Appendix H.9).

**Counter-evidence: reasoning models search.** At full effort, reasoning models do search and backtrack. R1's 3-SAT traces show unit propagation, backtracking and backjumping (Hazra et al. 2025). On EHOP's hard instances, R1 is optimal on 98% of the small colouring instances that largest-first greedy colouring gets wrong (Duchnowski et al. 2025). At a fixed number of edges, o1-mini and R1 err *less* on graphs where randomized greedy colouring succeeds less often, the opposite of what a greedy-failure account predicts (Heyman & Zylberberg 2025b, App. A). More search predicts more wins in four-in-a-row (Chen et al. 2026). Our own data are consistent with this where the model finishes: at high effort, gpt-oss-20b is right on 799 of the 808 development answers it completes, though those are the easier items and its traces have not been coded for backtracking (report §8). So a greedy account of reasoning models needs more than accuracy, and its scope must be stated. Our first-fit finding is for gpt-oss at low effort and Qwen3 in thinking mode.

**What this paper adds.** We found no prior study that stores the exact answers of several named heuristics on every item and counts how often an LLM's wrong answers equal each one, against a chance level (Appendix H.4.10). More narrowly, we found no prior study that matches reasoning models' wrong colourings exactly to first fit in a given vertex order, against a random-order chance level and against rival greedy orders. Nor did we find one that separates giving up from list-order greedy dead ends with controls on which list-order greedy succeeds; Heyman & Zylberberg's dissociation with a randomized-greedy score partly anticipates this. ETR here is one candidate among many, scored on the same items as its rivals. None of the searches behind these statements was systematic (Appendix H.11). Work on accuracy against problem size (Shojaee et al. 2025; NPPC: Yang et al. 2025) is in Appendix H. Interpretability (§8), RASP-L (§10) and intractability in cognitive science (§3) are discussed where we use them, with fuller reviews in literature slices C, D and E.

---

## 3. Real-world problems are well modelled by NP-hard problems  *(Step 1)*

### 3.0 How we argue it: the frameworks

**The claim, in three layers.**

1. **Hard cores.** Real tasks contain NP-hard (or harder) problems, often already at the *feasibility* level. Satisficing doesn't escape: timetabling, configuration and Sudoku feasibility are NP-complete.
2. **Generality.** Any *general* capacity, stated in full, comes out NP-hard. van Rooij 2015 calls this a natural consequence of domain generality.
3. **Budget.** On our instance distributions, some measured share XX% of items is beyond what any known procedure solves within the model's token budget.

**Frameworks we draw on.** One line each:

| # | Framework | Claim we use | Key sources |
|---|-----------|--------------|-------------|
| F1 | **Computational-level intractability** (tractable-cognition thesis) | General cognitive capacities, stated fully, are NP-hard, so a finite agent must compute something else | van Rooij 2008; van Rooij, Blokpoel, Kwisthout & Wareham 2019; Kwisthout et al. 2011 |
| F2 | **Catalogues by reduction** | Real tasks contain hard cores; hardness often holds for feasibility or approximation | Garey & Johnson 1979; Even, Itai & Shamir 1976; Table 1 |
| F3 | **Bounded rationality / resource rationality** | Heuristics are the rational response to intractability. Humans show accuracy falling with instance hardness. Choosing heuristics by adaptation is itself intractable, and for LLMs training is that adaptation (links to §10). | Simon; Gigerenzer; Russell & Subramanian 1995; Lieder & Griffiths 2020; Murawski & Bossaerts 2016; Rich et al. 2019 |
| F4 | **Parameterized complexity** | Names *which* parameter makes a task hard, which gives us hardness dials | Downey & Fellows; van Rooij & Wareham 2008 |
| F5 | **Beyond worst-case** | Hardness that matters is on the instance distribution and relative to the solver's budget, so we measure it | Roughgarden 2019; Bogdanov & Trevisan 2006 |

**Counterargument to answer:** real instances have exploitable structure (industrial SAT; backdoors).

- **Reply 1:** structure isn't sufficient (Mull et al. 2016).
- **Reply 2:** "easy for a solver taking millions of steps" isn't "easy in a few thousand tokens".

[TODO one paragraph.]

### 3.1 Candidate formal models

**Table 1. Candidate formal models of real-world reasoning problems.** Coverage = share of a sample of real tasks (§3.2) that the model expresses faithfully. "Use" = role in our study.

| Model | Real-world tasks (catalogue examples) | Complexity | Coverage | Ground truth & checkable answer | Use |
|-------|----------------------------------------|------------|----------|---------------------------------|-----|
| **Logic: entailment** (propositional / monadic) | Rule and policy checking; regulatory compliance (coNP-complete; Colombo Tosatto et al. 2015); "does this follow?" | coNP-complete | XX% | ✓ SMT; small answer | **Primary** (continuity with v1; cognitive heuristics exist) |
| **SAT / CSP (feasibility)** | Product configuration (Sinz et al. 2003); timetabling (Even et al. 1976); residency matching with couples; Sudoku, Minesweeper | NP-complete | XX% | ✓ SAT solver; assignment | **Primary** (hardness dial: clause/variable ratio) |
| **Graph coloring / independent set** | Exam scheduling, room allocation, seating, groups without conflicts (EHOP) | NP-complete | XX% | ✓; coloring | **Primary** (rich greedy family) |
| **Packing / selection** (knapsack, set cover, bin packing) | Budgeting, sightseeing in limited time, procurement and auctions (Sandholm 2002) | NP-hard | XX% | ✓ DP; subset | Secondary |
| **Sequencing / routing** (TSP, VRP, job-shop) | Errands, delivery routes, factory scheduling (Lenstra et al. 1977), crew rostering | NP-hard | XX% | ✓; tour or schedule | Secondary (TSP is not our showcase, given AlgoTrace) |
| **Abduction / diagnosis** | Medical diagnosis with multiple disorders (Bylander et al. 1991); explaining symptoms (Eiter & Gottlob 1995) | NP-hard to Σ₂ᵖ ("harder than deduction") | XX% | ✓ for small cases | Secondary (natural extension of entailment) |
| **Probabilistic inference / MPE** | Prediction with causal models; "best explanation" (Cooper 1990; Kwisthout et al. 2011) | NP-hard, also to approximate | XX% | partial | Later |
| **Planning** (STRIPS) | Multi-step tasks, agents (Bylander 1994) | PSPACE-complete (NP-complete when bounded) | XX% | ✓ planner; plan | Later (near-solved at benchmark sizes) |
| **Similarity / structure** (analogy, clustering, coherence) | Analogy (structure mapping), categorising, judging coherence | NP-hard | XX% | weak (answers are graded) | Out of scope |
| **Strategic** (Nash equilibria, mechanism design) | Markets, bargaining, voting rules | PPAD-complete / various | XX% | weak | Out of scope |

### 3.2 How we chose

[TODO Describe the task sample: XX tasks from [TODO source: user requests, occupational task lists, agent benchmarks such as TravelPlanner and NATURAL PLAN]. Map each to a model; inter-rater κ = 0.XX. Selection criteria:

1. coverage;
2. computable ground truth;
3. small, checkable answers;
4. well-defined heuristics;
5. a hardness dial;
6. natural rendering in language.]

### 3.3 Our instances are hard, and hard in the right way

[TODO Three hardness axes: solver effort; proof hardness; heuristic-relative hardness (how many zoo heuristics fail on the item). Plus the parameter that drives hardness, from F4.]

**Table 2. Hardness of the item sets.**

| Domain | n | Hardness parameter (F4) | Solver nodes (median) | % proof-hard | % items where ≥1 heuristic fails | % items where heuristics disagree |
|--------|---|-------------------------|-----------------------|--------------|----------------------------------|-----------------------------------|
| Entailment | XX–XX | # disjunctive premises | XX | XX% | XX% | XX% |
| 3-SAT | XX–XX | α = clauses / vars (≈ 4.26) | XX | XX% | XX% | XX% |
| Coloring | XX–XX | edge density / χ | XX | — | XX% | XX% |
| [TODO] | | | | | | |

---

## 4. From hardness to heuristics: the budget line

[TODO A forward pass is in TC⁰. Chain of thought with T tokens gives at most T sequential steps. Exact search needs on the order of 2^Θ(n) steps on hard instances, and is *expressible* given enough tokens (Pan et al. 2025). So each model and budget has a size n\* above which the answer must come from an incomplete procedure.]

**What theory predicts before the data** ([theory/T1](theory/T1_expressivity.md) §3; simulated exact search with fixed seeds):

- **The line sits where the ordering rule puts it.** For exact DPLL on unsatisfiable random 3-SAT at a 32k budget, n\* ≈ 30 when branching in listing order and ≈ 50 with Jeroslow–Wang branching, a MOMS-like global score (verbose traces). Terse traces add 13–30 variables. Satisfiable items cross near n ≈ 40 in listing order and n ≈ 70–80 with Jeroslow–Wang branching.
- **Budget buys little.** Each ×4 of budget adds only about 7–14 variables under listing order and 16–31 under Jeroslow–Wang branching. So n\* is a fingerprint of the model's branching rule (T1 P6) and moves with the log of the budget (T1 P7).
- **Compute forces heuristics only in some domains.** At our sizes, colouring (≤ 40 nodes) and entailment (3–12 premises) sit *below* the line for a sensible exact method: DSATUR-ordered search needs about n node visits (listing-order search crosses at n ≈ 20–25), and truth tables fit to about 9 atoms. Heuristics are forced only on SAT above n ≈ 30–50, on TSP with 10–14 cities, and on large-capacity knapsack.
- **Consequence for the argument.** Below the line, errors at best effort are not forced by compute. They are either noise or a shortcut the model *chose*. The paper therefore makes two claims and keeps them apart:
  - forced heuristics: SAT sizes centred on each model's n\*;
  - chosen shortcuts: colouring and entailment at best effort, and every domain in direct-answer mode.

**Table 3a. Predicted budget lines at 32k tokens (simulation, written before the evals).**

| Domain | Our sizes | Exact method and ordering | Predicted n\* | Regime at our sizes |
|---|---|---|---|---|
| 3-SAT, UNSAT | n = 10–60 | DPLL, listing order / Jeroslow–Wang (MOMS-like) | ≈ 30 / ≈ 50 (verbose) | Straddles the line |
| 3-SAT, SAT | n = 10–60 | same | ≈ 40 / ≈ 70–80 | Straddles with listing order; below with Jeroslow–Wang |
| Colouring | 8–40 nodes | Backtracking, listing order / DSATUR order | ≈ 20–25 / ≫ 40 | Below with DSATUR order; straddles with listing order. Random graphs; re-check on the filtered items |
| Entailment | 3–12 premises | Truth table / case split or DPLL | ≈ 9 atoms (truth table); far more by case split | Below, except possibly B4 E1L's 20-atom items |
| TSP | 10–14 cities | Held–Karp DP (n²·2ⁿ ≈ 10⁵–3·10⁶ steps) | < 10 | Above: heuristics forced |

**Figure 2** — [TODO Accuracy vs n per model, with n\* marked.]

**Table 3. Budget line per model.**

| Model | Thinking budget | Estimated n\* | Accuracy below n\* | Accuracy above n\* | Median tokens above n\* | % runs at the cap |
|-------|-----------------|---------------|--------------------|--------------------|-------------------------|-------------------|
| [TODO model A] | 0 | XX | XX% | XX% | XX | XX% |
| [TODO model A] | 4k | XX | XX% | XX% | XX | XX% |
| [TODO model B] | 0 | XX | XX% | XX% | XX | XX% |

---

## 5. A taxonomy of heuristics for NP-hard problems  *(Step 2)*

**Organising principle.** Classify each heuristic by *what it manipulates* and *how it commits*. Several properties are cross-cutting axes, not families:

- approximation guarantee;
- soundness;
- feasibility;
- randomness;
- depth.

Most families have a formal model with known lower bounds:

- priority algorithms for C;
- priority branching trees for D;
- the LOCAL model, low-degree polynomials and GNNs for E;
- PLS for F.

We derive candidate members with **Pearl's simplified-model view**: a heuristic is the exact solution of a simplified problem.

- **Relax** (drop constraints) → errs by *omission*; family B1.
- **Restrict** (add constraints) → errs by *commission*; family B4.
- **Probabilistic model** (replace with an expectation) → family B5.

(Bogdanov & Trevisan 2006 for the formal definition of a heuristic; Pearl 1983.)

**Table 4. Heuristic families.** `*` = new relative to DESIGN v0.2. Signatures are brief and partly our interpretation. Random-instance thresholds are from the literature where given.

| Family | Idea (one line) | Members we'll implement | Depth | Error signature |
|--------|-----------------|-------------------------|-------|-----------------|
| **A. Cue / substitution** | Answer from an easy feature of the input, not its structure (Kahneman & Frederick's attribute substitution) | **A1** constant: `ALWAYS-SAT`, `NONE`, `ECHO` · **A2** feature thresholds: `DENSITY`, `LENGTH-PRIOR`, `FREQ`, `ATMOSPHERE`, `PRIMACY`, `RECENCY` · **A3** problem substitution: `TEXTBOOK-TRANSFER` | const | Wrong on the minority class; blind to structure; moves only when the cue moves |
| **B1. Relax** | Drop some constraints, solve the rest exactly | `UP-k` (k rounds of unit propagation), `RES-w`\* (bounded-width resolution), `PREMISE-SUBSET`\* (use only some premises), `2SAT-CORE`\*, `MST-TOUR`\*, `DROP-CONSTRAINT`\* (systematic, e.g. drop long-range edges) | const for fixed k / w; fixpoint is seq | **Omission** (sound) in entailment; in search, violates exactly the dropped constraint type; biased toward SAT |
| **B3. Convex relax + round** | LP/SDP relaxation, then round | `LP-ROUND`\* | seq (exact LP is P-complete) | Low priority for LLMs |
| **B4. Restrict** | Add constraints or consider only some models of the premises | `FIRST` ("A or B" read as A), `MATCH`, `MM` (principle of truth), `CLOSED-WORLD`\*, `BICONDITIONAL`\* ("if" read as "iff"), `ADD-CONSTRAINT`\* (systematic, e.g. a phantom edge between co-mentioned nodes) | const for a local rewrite; seq for sequential updates | **Commission** (illusory inferences); false "impossible"; feasible but suboptimal |
| **B4e. Alternative dropping (erotetic theory)**\* | Restrict by match: each premise first answers the open question, keeping only the alternatives that share the most atoms with it; dropped alternatives are not reconsidered (ETR; Koralus 2022) | `ETR-default`, `ETR-1p`, `ETR/TFU`, `ETR-MONADIC` (entailment); `ETR-CNF` (SAT, computed post hoc) | seq in # premises | **Commission** (illusory inferences); a false "nothing follows", or "unsatisfiable" on SAT |
| **B5. Probabilistic model** | Replace the exact cost with an expectation | `EXPECTED-COST`\* | const | Neither sound nor complete; low priority |
| **C. Constructive / priority** | Consider items in an order; irrevocable decisions (greedy) | **C0** one-shot scoring: `POLARITY`, `MOMS`, `PURE-LITERAL` · **C1** fixed order: `GREEDY`, `FIRST-FIT`, `NN-from-0`, `RATIO`, `VALUE`, `LARGEST-FIT`, `INPUT-ORDER` · **C2** adaptive order: `DSATUR`, `UC`/`GUC`/`SC`\* (unit-clause and shortest-clause rules), `GREEDY-EDGE`, `FARTHEST-INSERTION` · **C3** random order: `RANDOM-ORDER-FIRST-FIT` · **C4** online with bounded state: `ONLINE-STATE(k)`\* (premise-at-a-time update; ETR is one instance) | C0 const; C1/C2 **seq** (first-fit coloring and the NN tour are P-complete); C3 polylog; C4 seq in # premises | Feasible but suboptimal, or dead ends; **order-sensitive**. Thresholds: UC ≈ 8/3, optimal myopic 3.26 on 3-SAT; ≈ 2χ colours |
| **D. Systematic search, truncated** | Backtracking with propagation, cut off at a budget | `DPLL-b` (b decisions then a default answer), `BEAM-w`\*, `BACKDOOR-k`\* (branch only on a few variables) | seq | Exact below budget, default answer above; errors track solver hardness |
| **E. Iterated message passing** | Each variable updates from its neighbours for t rounds, then decides (≈ an L-layer GNN) | `BP-t`\*, `WP-t`\* (warning propagation), `SP-t`\*, `LOCAL-t` coloring\*; decimation `BP-DEC`\* | const for fixed t; decimation seq | Fails beyond algorithmic thresholds (BP-decimation ≈ 2^k/k); never better than simple greedy without extra features (Sato et al. 2019) |
| **F. Local search / repair** | Start from a full candidate and fix violations | `MIN-CONFLICTS`\*, `WALK-k`, `2OPT-k`, `SA`\* | seq (depth ≈ k) | **Infeasible near-misses** (few violated constraints); never certifies UNSAT; depends on initialisation |
| **G. Decompose / DP** | Split into parts and solve each, ignoring or tracking the links | `DP-EXACT` (knapsack DP), `IGNORE-CROSSLINKS`\* (decompose, drop interactions) | seq | Exact when the structure holds; misses cross-component interactions |
| **H. Guess / sample** | Sample from a simple distribution, optionally check | `RANDOM`\* (uniform answer: 7/8 of clauses satisfied), `SAMPLE-m`\* (entailment: check the conclusion in m sampled models) | const (one sample) | Chance level; `SAMPLE-m` commits on items with rare counter-models |
| **I. Strategy selection** (meta) | Choose a heuristic from item features (Rice's algorithm-selection problem; Lieder & Griffiths) | Modelled as feature-dependent weights π_h(φ(x)). One feature, the input's formalism, has its own vertical ([I_cross_formalism](verticals/I_cross_formalism.md): the same instance as graph / story / CNF / English premises, ground truth fixed) | const (the selector) | Errors correlated with features; π shifts with formalism (home-advantage index, length and order controlled); tests H4 |
| *Nuisance (not heuristics)* | Execution or perception noise | `NOISY-EXACT`, `PERCEPTION-NOISE` (random constraint errors) | — | Smooth error growth with size; unstructured violations |

**Representation-bound members.** Some members' predictions change with the form of the same content: `MATCH`, `PRIMACY`, `ETR` and `ONL(2)` differ between disjunctive and clausal forms of one premise, and first-fit depends on listing order. Family labels can also be formalism-relative: "build one model and read the query off it" is C1 in a graph and a B4-style single-model restriction in logic. Predictions are therefore computed per encoding (I_cross_formalism §2).

**Verticals for the pilot:** A, B1, B4, C, D, F, H (plus E if `BP-t` is cheap to implement), with nuisance models always included. [TODO confirm.]

### 5.1 Families, briefly

- **A. Cue / substitution.** [TODO explain heuristic] The model answers a proxy question ("is this long or dense?") instead of the real one. It is the natural null for "no reasoning".
- **B1. Relax.** [TODO explain heuristic] Draw only conclusions you can reach cheaply, e.g. a few propagation steps. Never wrong when it concludes; it just concludes too little.
- **B4. Restrict.** [TODO explain heuristic] Commit early to a reading: one disjunct, "if" as "iff", only the true cases. This is where ETR and mental models live, and the main source of illusory inferences. In ETR (Koralus & Mascarenhas 2013; Koralus 2022), reasoners hold the alternatives a premise raises and filter them as new premises arrive, dropping relevant ones too early. Richardson et al. (2026) found that the share of LLM errors that are ETR-predicted fallacies tended to rise with capability (Chatbot Arena Elo; ρ = 0.36, correlational), in a test of ETR alone (§2, Appendix H.4.7). Here ETR is one candidate among the restriction members; since 2 December its five members form their own sub-family, B4e, restriction by match ([HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md) §3.3). Because it updates premise by premise, the B4/C4 vertical also treats it as an online (C4) procedure.
- **C. Constructive / priority.** [TODO explain heuristic] Build the answer piece by piece in some order, never revisiting. The prior work's "LLMs are greedy" claim is about this family. We distinguish its members by order type (fixed / adaptive / random / online).
- **D. Truncated search.** [TODO explain heuristic] Real search, but with a budget, then a default. It bridges exact solving and heuristics, and the budget b should grow with thinking tokens.
- **E. Message passing.** [TODO explain heuristic] Local rounds of "my neighbours say…". Attention resembles it, so it seemed a strong candidate for direct-answer mode. Theory is less sure (§5.2): causal `BP-2` is 81 RASP-L primitives and no more accurate than the 9-primitive `POLARITY`, and written out one round costs 9–22k tokens at n = 40.
- **F. Local search / repair.** [TODO explain heuristic] Guess a full answer, then patch violations. Look for near-miss answers with a few broken constraints.
- **G. Decompose.** [TODO explain heuristic] Solve the parts separately; misses interactions.
- **H. Guess / sample.** [TODO explain heuristic] Chance baseline; `SAMPLE-m` is "check a few cases" reasoning.
- **I. Strategy selection.** [TODO explain] Different items get different heuristics. This is modelled, not tested as a single heuristic.

### 5.2 Theoretical priors (written before the evals)

Before any data, three notes scored every family from −2 to +2, separately for direct answers and for thinking at best effort ([theory/README.md](theory/README.md)):

- **T1 Expressivity:** *can* a transformer compute it cheaply? Theorems plus simulated search costs.
- **T2 RASP-L:** would training *select* it? Tested RASP-L programs, the length–accuracy frontier, two-part MDL.
- **T3 Precedent:** do LLMs already do it? Mechanistic and behavioural literature, and training pressure.

T1 acts as a gate (not computable cheaply means not available). T2 and T3 give the support.

**Table 4a. Theoretical priors per family.** Verdict rule and per-lens scores in [theory/README.md](theory/README.md) §1.

| Family | Direct answer | Thinking at best effort |
|---|---|---|
| A Cue | **Strong:** constant defaults; the density cue on random 3-SAT. Position cues contested: an effect of the architecture, not a learned program | Contested: appears as search's default answer at the cap; cues weak |
| B1 Relax | **Strong:** `UP-k`, k ≤ 3 | Supported, as a subroutine of search |
| B3 Convex | Not available | Not available |
| B4 Restrict (incl. `ETR`, `MM`) | Contested: computable and observed, but no simplicity advantage | Weak; phantom constraints (`ADD-CONSTRAINT`) supported |
| B5 Probabilistic | Weak | Weak |
| C0 One-shot scoring | **Strong:** `POLARITY` | Supported, as the value ordering inside search |
| C1 Fixed-order greedy | Not available as a single-token answer; supported when the answer is written out | **Strong**, as search's first candidate |
| C2 Adaptive greedy | Not available | Supported (`DSATUR`); `UC` as a decision procedure contested |
| C3 Random order | Weak | Weak |
| C4 Online | Contested | Weak |
| D Truncated search | Not available | **Strong** |
| E Message passing | Contested | Not available written out; weak as an implicit value rule |
| F Local search | Not available | Supported (`MIN-CONFLICTS`), low confidence |
| G Decompose / DP | `DP-EXACT` not available; `IGNORE-CROSSLINKS` weak | `DP-EXACT` supported on small knapsacks; `IGNORE-CROSSLINKS` weak |
| H Guess / sample | Supported on entailment (`PROBE-m`); weak on SAT | Supported ("check a few cases") |
| I Strategy selection | Supported | Supported |
| Nuisance | `NOISY-EXACT` contested; `PERCEPTION-NOISE` supported | **Strong** (`NOISY-EXACT`); supported (`PERCEPTION-NOISE`) |

**What the priors say.**

1. **The regimes split, and the lenses mostly agree on the split.** Direct answers favour short, shallow programs: defaults, the density cue, a few propagation rounds, one-shot scoring. Thinking flips the ranking toward truncated exact search. It fits the budget below n\* (T1). Its per-step program is estimated to be about as long as greedy's and is more accurate on training-size items (T2, weaker evidence in this column). Reasoning-model traces build and navigate search trees (T3), though systematic `DPLL-b` scores only +1 there and whether output length tracks solver conflicts is an open prediction.
2. **In thinking mode the families compose.** Search opens with a greedy candidate (C1/C2), orders values by a one-shot score (C0), propagates units (B1), answers a default at the cap (A1), and slips (nuisance). For thinking runs the zoo therefore includes composite members `SEARCH(b, order, value, default)`, and §6.2 identifies their parameters, not a family label alone.
3. **Restriction (B4, including ETR) is the most informative contested family.**
   - `FIRST∘UP-k` is the same length as `UP-k` (only under the convention that a table swap costs nothing), `BICOND∘UP-k` is 12–16% longer, and both are less accurate under validity labels (T2). So B4 weight, if found, comes from training data, not from simplicity.
   - Joint prediction: B4 weight is higher in natural-language than in formal framings, does not grow with size at fixed framing, and falls with thinking. Interpretive members (`BICOND`, `CLOSED-WORLD`) fall least.
   - This is the sharpest test of H6.
4. **Position effects are architectural.** They are well documented (T3) but on no frontier (T2). The causal mask explains them. They should survive thinking as *which* correct answer is returned, and grow with trace length.
5. **The nuisance terms may be the biggest row.** The best-documented reasoning-model errors on constraint problems are misreading the instance and slipping during long execution (T3). Noise is therefore a first-class row with sharp signatures, not a residual:
   - `NOISY-EXACT` error grows with work done, not with work relative to budget (T1 §3.6);
   - phantom edges are either uniform (noise) or concentrated on co-mentioned pairs (B4).

Selected pre-registered predictions are in [theory/README.md](theory/README.md) §4; the full lists are in T1 §4, T2 §6 and T3 §4. Table 14 carries the prior next to each observed weight.

---

## 6. Method: identifying heuristics from answers

### 6.1 Discriminating items

[TODO Keep items where families (and members within a family) disagree with each other and with ground truth. Choose by expected information gain.]

**Table 5. How often families disagree on the selected items.**

| | A | B1 | B4 | C | D | E | F | H |
|---|---|---|---|---|---|---|---|---|
| **A** | — | XX% | XX% | XX% | XX% | XX% | XX% | XX% |
| **B1** | | — | XX% | XX% | XX% | XX% | XX% | XX% |
| **B4** | | | — | XX% | XX% | XX% | XX% | XX% |
| [TODO] | | | | | | | | |

### 6.2 Likelihood model

**The readout is graded.** A model can partly use several heuristics, so every result is an estimated weight π_h with an interval, plus likelihood gains over the null and over the nearest competitor. None of it is a used / not-used verdict. "Disconfirming" a competitor means bounding its weight (e.g. π ≤ 0.05, upper 95%).

[TODO The noisy-execution likelihood P(y | h, x) ∝ exp(−λ · d(y, h(x))). A violation-profile term for infeasible answers: *which* constraints are broken. The mixture over members, plus a "none of the above" term, with feature-dependent weights π_h(φ(x)). EA, permutation baseline, lift, and the hierarchical model.]

[TODO Cross-formalism items (I_cross_formalism): predictions computed per encoding, natively or transported through the reduction and flagged; one canonical answer space; slip rates per encoding; a two-stage selector (encoding → working representation → member) with a latent translation state indicated by trace codes.]

### 6.3 Manipulation signatures and special item types

[TODO The manipulations: order reversal, re-theming, rule inversion, an irrelevant constraint, size, density, thinking budget, environment shifts (e.g. a planted polarity bias). Two special item types:]

- **Re-encoding across formalisms:** [TODO the same instance as graph, story, CNF and English premises with ground truth fixed; a length ladder (padding, expansion, compression) and a translation dial (scrambled numbering, neutral header, a legend naming the reduction). I_cross_formalism E1–E8.]
- **Threshold knees:** [TODO compare the knee of the model's error-vs-density curve with each heuristic's simulated curve.]
- **Depth-stress items:** [TODO P-completeness gadgets force a seq heuristic to evaluate a circuit of chosen depth. Prediction: in direct-answer mode, agreement with seq heuristics falls with gadget depth, and recovers with CoT. This is a direct test of const vs seq.]

### 6.4 Validation: recovering planted heuristics

**Table 6. Recovery of planted mixtures from simulated models.** Simulated "models" mix heuristics with known weights. We report how precisely each weight is recovered, since the real readout is graded.

| Planted mixture | Noise | Recovered weights (mean) | Bias (max over components) | 95% CI width | Most confused pair |
|-----------------|-------|--------------------------|----------------------------|--------------|--------------------|
| 100% C1 `FIRST-FIT` | 10% slips | 0.XX / … | ±0.XX | 0.XX | C1 vs C2 `DSATUR` |
| 60% B4 `FIRST` · 30% B1 `UP-2` · 10% A `DENSITY` | 10% slips | 0.XX / 0.XX / 0.XX | ±0.XX | 0.XX | B4 `FIRST` vs `MATCH` |
| 50% C1 · 50% D `DPLL-b` | 10% slips | 0.XX / 0.XX | ±0.XX | 0.XX | — |
| Feature-dependent: C1 on dense items, B1 on sparse | 10% slips | π(φ) curve recovered? R² = 0.XX | ±0.XX | 0.XX | — |
| 20% each of five families | 10% slips | 0.XX each | ±0.XX | 0.XX | [TODO] |
| Encoding-dependent π, home-advantage shift 0.10 / 0.05 (I_cross_formalism) | per-encoding slips | Shift detected: power 1.00 / 0.85 (design simulation) | ≤ 0.02 | 0.XX | H-structure vs H-translate |
| Translation latent τ = 0.6, with validated trace codes | per-encoding slips | τ̂ = 0.607 ± 0.025 (design simulation) | ±0.XX | 0.XX | — |

### 6.5 Models and setup

**Table 7. Models evaluated.**

| Model | Provider / version | Open weights | Thinking budgets | Capability covariate |
|-------|--------------------|--------------|------------------|----------------------|
| [TODO] | | ✓ / ✗ | 0 / 1k / 4k / 16k | XXXX |

[TODO Prompts (Appendix C), answer formats, samples, pre-registration link.]

---

## 7. Behavioural evidence  *(Step 3)*

The behavioural evidence comes in three grades, kept apart throughout. The full write-up is the results report ([reports/2026-12-04-rerun-results/report.pdf](reports/2026-12-04-rerun-results/report.pdf), "results report §N").

- **Confirmatory:** a pre-registered test of eight predictions on 1,780 fresh items, in two gpt-oss models at low effort (§7.1–7.2). Its decisions follow a rule frozen before any model saw the items.
- **Replication:** the same items and statistics in a second family, Qwen3-14B with thinking, pre-registered as a secondary analysis (§7.3).
- **Exploratory and preliminary:** the solver-order pilot (C E7, §7.4), and every finding of the evidence report that the rerun did not test (SAT, more thinking, the B4/C4 evals, the mixture fits).

### 7.1 The pre-registered rerun

- **The plan.** [preregistration/2026-12-02-rerun.md](preregistration/2026-12-02-rerun.md), frozen at the tag `prereg-2026-12-02` before any model call, with the items, the analysis code, the model pins and the decision rules. It turns four claims of the evidence report into eight predictions, each with a statistic, a smallest effect of interest δ and an evaluability floor.
- **Items.** 1,780 items no model had answered, from five evals (C E2 colouring and knapsack, C E1, I E6, A/H E5, C E5), on the development tier with a new seed, checked against every committed item and every prompt of every committed run. Each model answered each of its items twice.
- **Runs.** Confirmatory, one family: gpt-oss-20b and gpt-oss-120b at low effort, 3,560 responses each. Replication: Qwen3-14B with thinking, 2,360 responses (no knapsack items: it is almost never wrong there). The rerun cost $5.88.
- **The rule.** A prediction is *confirmed* when Holm's correction over the eight rejects its null and both gpt-oss runs are evaluable with estimates at or above δ; *disconfirmed* when an evaluable run rules δ out; otherwise *inconclusive*. Qwen3-14B *supports* a prediction when its own Holm correction over seven rejects the null and its estimate is at or above δ. A prediction *holds in both families* when gpt-oss confirms it and Qwen3-14B supports it; across those combined statements the familywise error can approach 0.10.
- **Checks.** Every test was calibrated before the freeze on synthetic data at the registered sizes (the plan counts 238 of 238 rows as passing at the levels used; for H3's contradiction test that means within the 0.0031 it may spend in the familywise bound, since its worst rate at its own level of 0.0016 is 0.0020). The analysis flagged no deviation, and none was recorded.

### 7.2 Confirmatory results

Seven predictions are confirmed, H2b is inconclusive and none is disconfirmed (results report §3).

**Table 8. The pre-registered predictions and their decisions.** Estimates with 95% intervals; the frozen wording of each prediction is in the plan's §3. H2c has no interval (a sign-flip test); its counts are answers equal to first fit in the answer order against first fit in the listing order. "Both families": confirmed in gpt-oss and supported by Qwen3-14B.

| | Prediction (short form) | Bears on | gpt-oss-20b, low | gpt-oss-120b, low | gpt-oss decision | Qwen3-14B, thinking | Both families |
|---|---|---|---|---|---|---|---|
| H1 | Wrong colourings are exactly first fit in the listed order far more often than chance, and at least a tenth of them | C1 `FF` in the listed order | 0.161 [0.117, 0.213] | 0.363 [0.304, 0.425] | confirmed | 0.481 [0.412, 0.551]; supports | yes |
| H2a | Changing only the requested answer order moves the colouring to first fit in the new order (C E1) | C1: which order | 0.209 [0.128, 0.310] | 0.681 [0.551, 0.819] | confirmed | 0.584 [0.460, 0.717]; supports | yes |
| H2b | The same, with the problem written as English statements about exam slots (I E6) | C1: which order, across formalisms | 0.000 [−0.052, 0.052]; not evaluable | 0.025 [−0.074, 0.128] | inconclusive | 0.056 [−0.034, 0.154]; inconclusive | no |
| H2c | Where the two orders conflict, the answer order wins over the listing order | C1: which order | 0.844 (38 vs 7) | 0.964 (108 vs 4) | confirmed | 0.901 (82 vs 9); supports | yes |
| H3 | Wrong packings are greedy packings more often than near-optimality predicts, by at least 5% of them | C1 knapsack greedy | 0.073 [0.036, 0.109] | 0.161 [0.119, 0.203] | confirmed | not run | — |
| H4 | Told that "either A or B" means neither, models give the usual answer more often than when the rule is restated just before the question | A3 textbook transfer | 0.114 [0.027, 0.225] | 0.327 [0.203, 0.450] | confirmed | 0.231 [0.128, 0.348]; supports | yes |
| H5a | Control graphs, where list-order first fit succeeds, draw IMPOSSIBLE above 0.2 and more than half as often as graphs where it gets stuck | against C1 `FF-3-LIST-ABORT` as the source of give-ups | r_C 0.925 [0.844, 0.972]; D 0.453 [0.377, 0.507] | r_C 0.694 [0.587, 0.787]; D 0.263 [0.147, 0.367] | confirmed | r_C 0.474 [0.361, 0.590]; D 0.103 [−0.014, 0.223]; inconclusive | no |
| H5b | "Use colours 1, 2, 3" does not lower success by 0.10 or more against "as few colours as possible" | a stopping rule (D with a self-chosen stop, A1 default) | −0.006 [−0.044, 0.029] | 0.103 [0.049, 0.165] | confirmed | 0.097 [−0.007, 0.200]; supports | yes |

What each result says, and its caveats:

- **H1: first fit in the listed order.** 78 of gpt-oss-20b's 484 wrong colourings, 173 of gpt-oss-120b's 477 and 178 of Qwen3-14B's 370 are exactly first fit in the listed order, from 70, 137 and 134 graphs, against about 1.6, 1.6 and 1.3 graphs expected if the model ran first fit in a random order.
- **H2: the order the answer is written in.** On C E1, when only the requested answer order changes, the share of first fit in the listing order falls (from 11% to 2% in gpt-oss-20b, from 36% to 1% in gpt-oss-120b), and first fit in the new answer order appears instead (12% and 34%). In C E1 the requested order is also the last vertex list before the question, so H2a and H2c cannot tell the two apart (§7.4). On I E6, gpt-oss-20b answered IMPOSSIBLE to 254 of its 320 prompts, all solvable, so it was not evaluable. for gpt-oss-120b no effect was shown and none was ruled out (p_dis 0.079), and on the cell where the orders conflict its few first-fit answers followed the statement order 11 times and the answer order 3 times (exploratory).
- **H3: greedy packing.** A claim about gpt-oss only. gpt-oss-20b's interval reaches below δ = 0.05.
- **H4: the textbook answer.** The evidence report rested this claim on one run (gpt-oss-120b); on fresh items both gpt-oss runs show it, and Qwen3-14B supports it. gpt-oss-20b's interval reaches down to 0.027, below δ = 0.10. The reminder both repeats the rule and rewords it, so H4 cannot tell a lost definition from an unclear first wording.
- **H5a: give-ups are mostly not list-order dead ends.** gpt-oss answers IMPOSSIBLE in 148 and 111 of its 160 ok answers on control graphs, 0.98 and 0.80 times its rate where list-order first fit gets stuck. So list-order greedy getting stuck is not the main source of these give-ups, against the C vertical's `FF-3-LIST-ABORT` member. A failed pass in another order is not ruled out: on the pilot graphs an edge-order greedy variant fitted the give-ups as well as "always impossible" (report §6).
- **H5b: a stopping rule.** In gpt-oss-120b stating the target raised success (by 0.103), and Qwen3-14B's estimate is similar (0.097). That counts against give-ups caused by offering IMPOSSIBLE as an answer, and fits a stopping rule ("not found yet, so impossible"), though it does not separate that rule from satisficing. gpt-oss-20b succeeds 0–4% of the time under both questions, so its result sits at a floor; in the evidence report's traces its give-ups mostly came with no attempt at a colouring.

### 7.3 The second-family replication

Qwen3-14B with thinking supports H1, H2a, H2c, H4 and H5b, is inconclusive on H2b and H5a, and contradicts nothing; H3 was not run (results report §4). So **H1, H2a, H2c, H4 and H5b hold in both families**.

- **H2b.** Holm stopped at H5a and never reached H2b (p = 0.051), and its estimate (0.056) is below δ.
- **H5a.** Qwen3-14B answers IMPOSSIBLE in 74% of its ok answers on stuck graphs and 47% on controls, well above 0.2, but the contrast with half the stuck rate does not pass Holm (p = 0.042 against 0.025).
- **Not only a low-budget effect.** Qwen3-14B spent a median of about 5,500 reasoning tokens on the C E2 colouring items, far below its 32,768-token cap, and still nearly half its wrong colourings are first fit in the listed order.
- **Caveats.** The combined statements carry a familywise error of up to about 0.10. The two families also differ in setting (gpt-oss at low effort, Qwen3 with thinking at high effort), so a difference between them cannot be told from a difference between settings; comparing models was not the question.

### 7.4 Exploratory: the solver-order pilot (C E7)

Not pre-registered, run after the freeze, and reported apart from the decisions above (results report §5; [analysis/out/solver_order.md](../analysis/out/solver_order.md)). C E7 shows each of 80 base graphs (16 vertices, 4 colours needed) in six copies with the same labels and edges, and asks for the answer in different orders: the listing (the control), DSATUR's visiting order, largest-first order, a random order, the listing relisted in DSATUR's order with the answer in the old order, or DSATUR's order stated before the graph. First fit in DSATUR's visiting order is DSATUR's colouring, and first fit in largest-first order is LF's. Three models, two samples each, $1.96. The indices were written before the runs; the p-values (within-graph permutation tests) are not corrected.

- **The requested writing order moves answers to that order's greedy colouring.** With the answer in DSATUR's order, 24%, 51% and 58% of responses (gpt-oss-20b, gpt-oss-120b, Qwen3-14B) are DSATUR's exact colouring, against 0–3% on the control; largest-first and random orders do the same for their colourings. Accuracy rises from 41% to 70%, 56% to 79% and 89% to 96% (Qwen3-14B's gain, +0.07, has p = 0.034 uncorrected).
- **Not only recency.** With DSATUR's order stated before the graph, DSATUR's colouring is still 6%, 33% and 77% of responses (Qwen3-14B's 77% is 27% if its generously read answers count as unread). Being last adds to the pull in gpt-oss. Qwen3-14B's apparent stronger pull when the order comes first rests on 111 of its 160 answers there that lacked the `ANSWER:` label and were read by the scorer's generous pass; counted as unread, its pull is again stronger when the order comes last.
- **The listing also acts,** in gpt-oss-20b and Qwen3-14B (index +0.19 and +0.33), not in gpt-oss-120b (+0.05, p = 0.24).
- **What it cannot show.** Answer matching does not show which procedure runs. A solver's order starts with high-degree vertices, so a model might recognise it and switch strategy; the random order, which no solver uses, partly answers that.

### 7.5 Still to come: the full-zoo tables

The tables below are the main study's design. The rerun tested predictions, not weights over the whole zoo, so they are not filled yet.

**Table 8b. Error explanation by family** (pooled; items above n\*). For each family, the best-fitting member is shown. [TODO main study]

| Family (best member) | EA | Chance baseline | Lift | Mixture weight π | 95% CI |
|----------------------|----|-----------------|------|------------------|--------|
| A Cue (`DENSITY`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| B1 Relax (`UP-k`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| B4 Restrict (`FIRST`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| C Constructive (`FIRST-FIT`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| D Truncated search (`DPLL-b`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| E Message passing (`BP-t`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| F Local search (`WALK-k`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| H Guess (`SAMPLE-m`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| Nuisance (`NOISY-EXACT`) | XX% | XX% | +XX pp | 0.XX | [0.XX, 0.XX] |
| *Unexplained* | — | — | — | 0.XX | [0.XX, 0.XX] |

**Table 9. Manipulation signatures: predicted vs observed change.** ↑ / ↓ / = is the predicted direction for the model's error rate; observed is in pp. [TODO main study]

| Manipulation | A | B1 | B4 | C1 | C4 | D | F | Observed | Best match |
|--------------|---|----|----|----|----|---|---|----------|------------|
| Order reversed | = | = | ↕ | ↕ | ↕↕ | = | = | ±XX pp | [TODO] |
| Re-themed | = | = | = | = | = | = | = | ±XX pp | [TODO] |
| Rule inverted | ↑ (A3) | = | = | = | = | = | = | +XX pp | [TODO] |
| Irrelevant constraint | ↑ | = | ↑ | ↑ | ↑ | = | = | +XX pp | [TODO] |
| Density ↑ (fixed n) | knee at cue | knee | — | knee ≈ 8/3 | — | ↑ smooth | knee | knee at XX | [TODO] |
| Depth-stress gadget depth ↑ | = | = | = | ↑ (no CoT) | ↑ | ↑ | ↑ | +XX pp | [TODO] |
| Thinking budget ×4 | = | ↓ (k grows) | = | = | = | ↓ (b grows) | ↓ | −XX pp | [TODO] |
| Re-encoded graph → CNF → logic, orders matched | = | = | ↑ under H-formalism (extra false IMPOSSIBLE) | ↓ in agreement under H-formalism; = under H-structure | = | = | = | ±XX pp | [TODO] |
| Reduction named (legend) | = | = | ↓ if translation | ↑ agreement if translation | = | = | = | ±XX pp | [TODO] |

**Table 10. Capability and thinking budget: how mixture weight shifts.** [TODO main study]

| Family | Slope of π per 100 Elo | Δπ, budget 0 → 16k | Predicted | Matches? |
|--------|------------------------|---------------------|-----------|----------|
| A | −0.XX | −0.XX | ↓ | ✓ / ✗ |
| C | +0.XX | ±0.XX | [TODO] | |
| D | +0.XX | +0.XX | ↑ | |
| B4 | inverted U? | ±0.XX | [TODO] | |

#### 7.5.x Per-family results (one subsection per vertical; template in [verticals/TEMPLATE.md](verticals/TEMPLATE.md)) — [Family letter + name]

- **The heuristic:** [TODO explain heuristic]
- **Eval design:** [TODO items that separate it from its nearest competitor; answer format; metric]
- **Result:** EA = XX% (lift +XX pp); signatures matched XX/XX; process measures [TODO]
- **Takeaway:** [TODO one sentence]

---

## 8. Mechanistic evidence  *(Step 4)*

### 8.1 Setup

[TODO Qwen3 4B/8B as primary model; Gemma; Llama. Transcoders, tuned lens, linear probes, linear interchange interventions. Level of analysis fixed in advance.]

### 8.2 Controls

**Table 11. Recovery on models with a known procedure.**

| Control | True procedure | Probe recovers state? | Intervention as predicted? | Random-init passes? (should be ✗) |
|---------|----------------|-----------------------|----------------------------|-----------------------------------|
| SIIT model | C1 `FIRST-FIT` | ✓ / ✗ (0.XX) | ✓ / ✗ (XX% IIA) | ✗ |
| ALTA-compiled | B1 `UP-k` | | | |
| Capacity toy, in capacity | exact | | | |
| Capacity toy, beyond capacity | degree cue (A2-like) | | | |

### 8.3 Is the family's state represented?

**Table 12. Linear probes.**

| Family | Variable probed | Layer / position | Probe acc. | Control acc. | Selectivity |
|--------|-----------------|------------------|------------|--------------|-------------|
| C | Current partial assignment / colour so far | L XX | XX% | XX% | +XX pp |
| B1 | k-th derived literal (layer grows with k?) | L XX | XX% | XX% | +XX pp |
| B4 / C4 | Surviving alternatives after each premise | L XX | XX% | XX% | +XX pp |
| E | Per-variable marginals after t rounds | L XX | XX% | XX% | +XX pp |

### 8.4 Is the state used?

**Table 13. Interventions: target vs nearest competitor vs random init.**

| Family | Intervention | Answer change toward prediction | Competitor's variable | Random init | Holds where the family is wrong? |
|--------|--------------|----------------------------------|-----------------------|-------------|----------------------------------|
| C | Patch partial assignment | +XX pp | +XX pp | +XX pp | ✓ / ✗ |
| B4 | Steer surviving alternative | +XX pp | +XX pp | +XX pp | ✓ / ✗ |
| [TODO] | | | | | |

### 8.5 One procedure or a bag of heuristics?

[TODO Feature classification and ablation by type.]

### 8.6 Thinking models: is the answer decided before thinking?

[TODO Pre-CoT probes: AUC 0.XX. Steering: +XX pp. Effect of suppressing backtracking on D vs C weights.]

---

## 9. Evidence summary  *(Step 5)*

**Where the evidence stands (4 December 2026).** Table 14a gives, for each family the data bear on so far, the strongest grade of evidence and what it shows. The grades, strongest first: *holds in both families* (confirmed in gpt-oss and supported by Qwen3-14B, §7.3); *confirmed* (pre-registered, gpt-oss only, §7.2); *exploratory* (§7.4); *preliminary* (descriptive counts from the evidence report, chosen after seeing the data); *consistent with* (a decision that fits the family without singling it out); *not yet tested*, or *no targeted test yet*.

**Table 14a. The evidence so far, by family.**

| Family (member) | Evidence | Grade | What it shows |
|---|---|---|---|
| C1 fixed-order greedy: first fit in the listed order (`FF`) | H1; the evidence report's fits and traces | holds in both families | 16% and 36% of gpt-oss's wrong colourings and 48% of Qwen3-14B's are exactly this procedure's output, against under 1% by chance |
| C1: which order it runs in | H2a, H2c (C E1); H2b (I E6); the C E7 pilot | holds in both families on C E1; inconclusive on I E6; exploratory in C E7 | The requested answer order moves the colouring on C E1, where it is also the last list before the question. Not shown on the English formalism. In C E7 the order acts even when stated first, and the listing acts too in two of three models |
| Solver orders: `DSATUR` (C2) and largest first (`LF`, C1 in degree order) | The evidence report's counts; C E7 | preliminary; exploratory | Far fewer matches than first fit in the listed order by default (report §3). In C E7 an answer line in DSATUR's or largest-first order moves answers towards their colourings (24–58% and 10–50% of responses); that is first fit in a supplied order (C1), not evidence that the models run DSATUR's adaptive rule |
| C1 knapsack greedy (value per weight and the other greedy rules) | H3 | confirmed (gpt-oss only) | A small pull: greedy packings exceed what near-optimality predicts by 7% and 16% of wrong packings |
| A3 textbook transfer | H4 | holds in both families | A familiar reading of "either … or" wins over a redefinition more often when it is not restated before the question. T3's predicted textbook answers on redefined knapsack and colouring rules were absent or nearly so (report §9; preliminary) |
| Giving up as a list-order dead end (`FF-3-LIST-ABORT`) | H5a | confirmed (gpt-oss): against it as the main source; Qwen3-14B inconclusive | Control graphs, where list-order greedy succeeds, draw IMPOSSIBLE at 0.98 and 0.80 times the stuck rate. A pass in another order is not ruled out |
| Giving up as a stopping rule (D with a self-chosen stop, A1 default) | H5b; the evidence report's traces | consistent with it: H5b holds in both families (at a floor in gpt-oss-20b) but does not single the stopping rule out | Asking for 3 colours does not cost 0.10 or more of success, and in gpt-oss-120b it raises success: this counts against give-ups caused by offering IMPOSSIBLE, but does not separate a stopping rule from satisficing. gpt-oss-20b often gives up without trying (report §6) |
| SAT (the procedures listed on the SAT items) | The evidence report | preliminary | Most wrong assignments match no listed procedure: not identified |
| B4 and B4e restriction (ETR, mental models), C4 online | The evidence report | not yet tested | On the B4/C4 development items the reasoning runs barely erred |
| E message passing, F local search, G decomposition, H guessing; the nuisance terms | — | no targeted test yet | — |

**What stands out.** One family stands out: greedy construction in a fixed order (C1), specifically first fit, in the listed order by default and, on C E1, in the requested answer order (also the last list before the question). On graph colouring it is the one heuristic whose exact output accounts for a large share of wrong answers against a stated chance level, in a pre-registered test that holds in two families. Textbook transfer (A3) also holds in both families, on one kind of entailment item. Around it, the confirmed results describe how these models seem to build an answer: one constructive pass, mostly in the order of the answer (the order effect is confirmed on one formalism only, and the pilot's solver orders are exploratory); a small pull towards greedy on knapsack (gpt-oss); and give-ups on solvable graphs that are not list-order dead ends, consistent with a stopping rule. A stated rule losing to a familiar reading (A3) is a different kind of error. This is a description that fits these three models at these settings (gpt-oss at low effort, Qwen3-14B with thinking), not a mechanism. At high effort, reasoning models search and backtrack (Appendix H.8), and how concentrated the weight is across the whole zoo awaits the main study's fits (Table 14).

**Table 14. The evidence table** (template for the main study). Every entry is a **scalar with an interval**. Heuristics can be partly used, so the readout is explanatory power, not a verdict. Weights sum to 1 with the unexplained mass. Phase 2 columns (interpretability) are filled only for families with behavioural weight. Model-level detail is in Appendix D.

| Family | Depth | Theory prior (direct / thinking, §5.2) | Mixture weight π (95% CI) | ΔlogL vs null (per item) | ΔlogL vs nearest competitor | Lift on errors | Signature fit (weighted) | Trace-match share (faithfulness-weighted) | *Phase 2:* probe selectivity | *Phase 2:* intervention effect vs competitor |
|--------|-------|-----------------|---------------------------|--------------------------|-----------------------------|----------------|--------------------------|-------------------------------------------|------------------------------|----------------------------------------------|
| A Cue | const | Strong / Cont. | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | +XX pp | +XX pp |
| B1 Relax | const / seq | Strong / Supp. | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| B4 Restrict | const / seq | Cont. / Weak | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| C Constructive | const–seq | Supp. (written out) / Strong | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| D Truncated search | seq | N/A / **Strong** | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| E Message passing | const | Cont. / Weak | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| F Local search | seq | N/A / Supp. | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| G Decompose | seq | Weak / Supp. (small DP) | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| H Guess / sample | const | Supp. (ENT) / Supp. | 0.XX [0.XX, 0.XX] | +0.XX | +0.XX | +XX pp | 0.XX | XX% | | |
| Nuisance (noisy exact, perception) | — | Cont. / **Strong** | 0.XX [0.XX, 0.XX] | +0.XX | — | +XX pp | 0.XX | — | — | — |
| *Unexplained* | — | — | 0.XX [0.XX, 0.XX] | — | — | — | — | — | — | — |

**Family I (strategy selection) readouts**, from I_cross_formalism §7: the home-advantage index with interval, the translation rate τ, the effect of the translation dial, the fingerprint distance between encodings, and the agreement ratio R. [TODO a small Table 14b once fitted.]

**Figure 4** — [TODO Stacked bars of π per model, ordered by capability, for direct-answer vs best-effort thinking, and one bar per encoding (graph / story / CNF / logic). This shows how the weight shifts between families rather than a single winner.]

---

## 10. Why this heuristic? A RASP-L account  *(Step 6)*

[TODO The RASP MDL principle (Zhou et al. 2024): transformers learn the shortest RASP-L program that fits the training set. For NP-hard tasks no short program fits exactly, so the learned program trades length against error (two-part MDL), under a depth constraint (bounded optimality, Russell & Subramanian). const-depth programs are available in one forward pass; seq ones need CoT.

Training-as-adaptation (F3): choosing heuristics by adaptation is intractable in general (Rich et al. 2019). SGD settles for a short program. Rival complexity measures with lower-bound theory: pBT width, LOCAL rounds, polynomial degree.]

**What the first draft found** ([theory/T2](theory/T2_rasp_learnability.md); programs run and tested against reference implementations in `scripts/theory/rasp/`):

1. **Two kinds of program.** For a direct answer the program computes the answer. For a thinking model the relevant program is the *per-step* function applied at each trace step, and the heuristic is its iteration. The two rank the families differently.
2. **Direct answers: short cues and shallow propagation win.** `DENSITY` (8 primitives, 2 layers) is the only short program above base rate on random 3-SAT. `UP-k` is on the frontier for entailment and puzzle-like CNF. `POLARITY` (9) is as accurate as causal int8 `BP-2` (81) for choosing one variable's value (non-causal float BP is more accurate).
3. **Thinking: truncated exact search wins below n\*.** Per-step programs for C, D and F share about 40–50 primitives of trace machinery and differ by only 10–40. Iterated accuracy differs a lot (random 3-SAT, n = 20: `DPLL-b` 0.975–1.0, `WALK` 0.875, `UC` 0.425; 40 items per cell). So two-part MDL favours D.
4. **Restriction is a data effect.** B4 members are no shorter than `UP-k` (`FIRST` equal under the table-swap convention, `BICOND` 12–16% longer), so the account can explain B4 weight only through training labels that endorse the restricted reading (≈ 50% for `FIRST`, ≈ 70–80% for `BICOND` on discriminating items).
5. **The account predicts trace style.** We found no RASP-L program for a terse greedy step with state (a counting argument, not a proof). A verbose "restate the neighbours' colours, then decide" step is a 3-layer program, under the n-ary-map counting convention, that reproduces first-fit exactly. Traces should be copy-then-evaluate, with tokens scaling with Σdeg or with m per decision.
6. **Out-of-distribution shadows.** With a fixed atom vocabulary, the MDL-optimal direct entailment program is a 3-layer parallel truth table (`PROBE-16`). Under linear two-part MDL at N ≳ 10⁴, with a vocabulary of at most 4 atoms (the capacity reading delays it to N = 10⁸), it is exact on training-size items and becomes a fixed-probe sampler with 56% commission on larger ones. A heuristic observed on hard items can be the out-of-distribution behaviour of a program that was exact in training.
7. **Caveat.** Under linear two-part MDL, every switch to a longer program happens by N ≈ 10³–10⁴ examples. At LLM scale, length alone is nearly inert. The constraints that bite are depth, the causal mask, uniformity and optimisation, so §10 leans on those, and on the toy-model test, rather than on length alone.

**Table 15. Programs per family.** Lengths and the prediction were written down before the evals (first draft, T2 §8). Length = RASP-L primitives / attention heads; programs are hand-written upper bounds.

| Family (member) | RASP-L length | Depth (layers) | Depth class | Accuracy on a training-like distribution | On the frontier? | Predicted rank | Observed rank |
|-----------------|---------------|----------------|-------------|------------------------------------------|------------------|----------------|---------------|
| A (`DENSITY`) | 8 / 2 | 2 | const | 0.787 random 3-SAT (base 0.728); 0.727 puzzle CNF (base 0.718) | ✓ | 1 on random 3-SAT; 3 on puzzle CNF | X |
| B1 (`UP-2`) | 57 / 14 SAT (causal); 81 / 21 ENT | 7 / 5 | const (fixed k) | 0.893 puzzle CNF; 0.728 random 3-SAT (inert); 0.967 ENT | ✓ puzzle CNF, ENT (by length) | 1 on ENT (fresh names) and puzzle CNF | X |
| B4 (`FIRST`) | 17 / 3 alone (= `ECHO`); 81 / 21 with `UP-2` (`BICOND` 93 / 25) | 2 / 5 | const | 0.848 / 0.875 | ✗ (dominated at equal length) | Below `UP-k` and `ECHO` unless ≥ 50% of labels endorse it | X |
| C (`FIRST-FIT`) | per step: 53 / 14 verbose; 25 / 6 terse with set-valued state (not RASP-L) | 3 per step | seq (const per step) | 0.818 (n 6–12, ≤ 3 colours) | ✓ per step | 1 for written-out colouring with thinking off; 2–3 in thinking | X |
| C0 (`POLARITY`) | 9 / 2 | 2 | const | 0.960 (single-variable value choice) | ✓ | 1 on value choice | X |
| E (`BP-2`) | 81 / 25 (causal) | 6 | const | 0.958 (vs `POLARITY` 0.960) | ✗ | Below `POLARITY` | X |
| H (`PROBE-16`) | 147 / 20 | 3 | const (non-uniform in #atoms) | 1.000 in distribution; 0.61 out | ✓ | 1 for fixed-vocabulary ENT at N ≳ 10⁴ (toy) | X |
| D (`DPLL-b`) | per step ≈ 75 ± 20 (estimate) | ≈ 5 per step | seq | 1.0 (n ≤ 20 within 32k) | ✓ (thinking) | 1 in thinking below n\* | X |

**Figure 3** — [TODO Accuracy vs program length, with the frontier and the standout marked.]

### 10.1 Toy-model test

**Table 16. Small transformers trained from scratch: which program do they learn?**

| Training set (size / diversity) | Depth | Predicted (T2 P9) | Decompiles to | Matches family | Accuracy in / out of distribution |
|---------------------------------|-------|-------------------|---------------|----------------|-----------------------------------|
| Entailment, fixed atom vocabulary, ≤ 4 atoms, N ≳ 10⁴ | X | Parallel truth table (`PROBE-16`): exact in distribution, ≈ 50% commission at 5–6 atoms | [TODO] | [TODO] | XX% / XX% |
| Entailment, fresh atom names per item | X | `UP-k`, with omission-only errors out of distribution | [TODO] | [TODO] | XX% / XX% |
| Random 3-SAT decision | X | The 8-primitive density program | [TODO] | [TODO] | XX% / XX% |
| Entailment, N from 10² to 10⁵ | X | `ALWAYS` → `ECHO` → `UP-1` → `UP-2` / `PROBE` as N grows | [TODO] | [TODO] | XX% / XX% |
| XXk / low, with CoT | X | Per-step copy-then-evaluate program | [TODO] | [TODO] | XX% / XX% |

The account is wrong if the two entailment rows give the same out-of-distribution error type, or if decompiled programs are dense even when the toy model fits in distribution.

---

## 11. Discussion

- **What it means:** [TODO]
- **Theory vs data:** [TODO Compare Table 14's observed weights with the priors in Table 4a, family by family. Where theory was right, wrong, or silent. Pre-registered predictions that failed get their own paragraph.]
- **Does the formalism pick the heuristic?** [TODO I_cross_formalism result for H4: weights invariant across encodings (structure), following the formalism, or following a translation. Zhang, Chen & Chen (2026) compared answer agreement across encodings; we extend that to procedure agreement.]
- **Forced vs chosen shortcuts:** [TODO Below the budget line, errors are not compute-forced (§4). Which families models choose there, compared with above the line.]
- **Architecture vs learned program:** [TODO Position effects come from the causal mask, not from a learned heuristic (§5.2). Out-of-distribution shadows: a heuristic on hard items can be an exact training-size program extrapolated (§10).]
- **Human-likeness:** [TODO connection to v1, Richardson et al. 2026, which tested ETR alone (§2, Appendix H.4.7); here ETR (filed under B4) competes with its rivals on the same items. Inverted U with capability? On T2's account, B4 weight can come only from training data that endorse the restricted reading (§10), so B4 weight would measure what models inherit from human text.]
- **Practical implications:** [TODO]
- **Limitations:**
  - [TODO open-model interpretability transfer];
  - [TODO taxonomy completeness; unexplained mass XX%];
  - [TODO API drift].

## 12. Conclusion

[TODO]

---

## Appendices

- **A. Item generators and hardness measures:** [TODO]
- **B. The heuristic zoo: definitions, reference implementations, depth arguments (P-completeness citations):** [TODO]
- **C. Prompts:** [TODO]
- **D. Full results:** [TODO]
- **E. Pre-registration:** [preregistration/2026-12-02-rerun.md](preregistration/2026-12-02-rerun.md), frozen at the tag `prereg-2026-12-02`; results in §7.1–7.3 and the results report. [TODO adapt for the paper.]
- **F. RASP-L programs:** [TODO]
- **G. Reproducibility:** [TODO]
- **H. Literature review:** below.

---

## Appendix H. Literature review

This appendix collects what prior work says about the candidate heuristics, how each claim was tested, the evidence against them, and what in this paper looks new. It adapts literature report G ([literature/G_greedy_single_pass.md](literature/G_greedy_single_pass.md), 2 December 2026, fact-checked against its sources) and adds material from [LITERATURE.md](LITERATURE.md), slices A–F ([literature/](literature/), 13 November 2026) and [theory/T3](theory/T3_llm_precedent.md). Our own findings are cited by section of the evidence report ([reports/2026-12-02-heuristics-evidence/report.pdf](reports/2026-12-02-heuristics-evidence/report.pdf), "report §N"); the B4/C4 numbers come from [analysis/out/prelim_2026_11_18.json](../analysis/out/prelim_2026_11_18.json). All of them are preliminary.

**Update, 4 December 2026.** This appendix was written on 2 December, before the pre-registered rerun. Where it cites our findings, §7 now gives the pre-registered results, which take precedence. First fit in the listed order (H.10, item 1) and the answer order on C E1 (item 2) now hold in both families; on C E1 the answer order is also the last list before the question, item 2's claim that the order is taken up in the reasoning before the answer is written was not retested, and the answer-order effect was not shown on I E6. Give-ups on control graphs are confirmed in gpt-oss (item 3). The solver-order pilot (§7.4) is exploratory. The novelty statements still rest on report G's searches of 2 December.

**Contents.** H.1 Marks, terms and sources · H.2 Bottom line · H.3 The papers at a glance · H.4 Prior evidence, candidate by candidate · H.5 One mechanism behind first fit, greedy packing and giving up? · H.6 Why: mechanistic and theoretical accounts · H.7 Human analogues · H.8 Counter-evidence · H.9 Methods for telling strategies apart · H.10 Novelty assessment · H.11 Search log and limits · H.12 References

### H.1 Marks, terms and sources

**Marks.** Every cited claim carries one.

- **[read]**: we read the paper's full text for the passages cited (not necessarily every appendix). Most come from report G. Richardson et al. 2026 was read for this appendix (arXiv v3).
- **[abstract]**: we read only the abstract, or an abstract-level summary (a search result or a repo note). Treat details marked [abstract] as leads.
- **[slice A]** to **[slice F]**: the claim as that literature slice reported it. Each slice found its papers by search or fetch. LITERATURE.md spot-checked only the claims that most affect novelty, so treat other details as leads to confirm before citing.
- **[T3 ✓]**: checked in T3 by search or fetch (title, authors, year and the claim used). Where T3 says it checked less, that is kept.

**Conventions.**

- Absences are written as "we found no paper that …". The search terms are in H.11. None of the searches was systematic.
- **Evidence types:** *accuracy* (scores only); *error analysis* (wrong answers sorted into kinds); *procedure matching* (wrong answers compared with a named procedure's output); *traces* (reading the written reasoning); *mechanistic* (model internals); *theory*.

**Terms.** *First fit*: take the vertices in some order and give each the smallest colour its coloured neighbours lack, never going back. *DSATUR*: at each step colour the vertex whose neighbours already use the most colours. *Backtracking*: undoing an earlier choice when a later one fails. *Satisficing*: stopping at the first option that is good enough. *Reasoning model*: a model trained to write a long chain of thought (CoT) before answering. *Chance level*: the matches expected if the model did something else plausible. *ETR*: the erotetic theory of reasoning (H.4.7).

### H.2 Bottom line

- **Prior work mostly tests one candidate at a time.** Greedy construction is the most tested, mostly by accuracy (EHOP; GraphArena) or by reading traces (Saparov & He 2023; Hazra et al. 2025). We found two studies that compare reasoning models' outputs with a named greedy or myopic procedure: AlgoTrace (Phi-4-Reasoning often opens TSP with exactly the nearest-neighbour tour from city 0, then edits it) and Chen et al. 2026 (four-in-a-row moves are fitted best by a depth-one planner). Neither tests a listed-order procedure against a chance level. A few studies compare several candidates: Chen et al. 2026 (depth-one against full-tree planning), and in deduction Mondorf & Plank 2024 and Bertolazzi et al. 2024 (several human strategies or cognitive heuristics). The LLM tests of ETR we found tested it alone, without rival theories (Koralus & Wang-Maścianica 2023; Richardson et al. 2026).
- **For LLMs, we found no paper that matches wrong answers exactly to many candidates' answers against a chance level.** That is, we found no paper that stores the exact output of several named heuristics per item and counts exact matches of LLMs' wrong answers against a chance level (H.4.10). Slice B found no paper that builds a cross-domain zoo of executable heuristics and fits mixture weights to LLM answers. Decision research does score several strategies on the same items, for people (H.9).
- **We found no paper that claims one mechanism behind our three C findings** (first fit, greedy packing, giving up), in LLMs or in people (H.5). Several pair two or three parts. Chen et al. 2024: models apply rules in the listed order, and scrambling the order raises false "cannot be proved" answers. Hazra et al. 2025: GPT-4o searches greedily without backtracking; one example shows a model calling a formula unsatisfiable "due to its complexity"; R1 backtracks but stops early. Wang et al. 2026: step-by-step reasoning is a greedy policy with hard-to-undo early commitments. The closest statements of the full account are the project's own pre-data notes: the C vertical's FF-3-LIST-ABORT member ("no colour left", stop, answer IMPOSSIBLE) and T3's composite.
- **Each part has precedent, mostly in non-reasoning models and mostly from accuracy or trace reading** (H.4.1–H.4.5).
- **Mechanisms with some support:** commitment once a token is written; the writing order becoming the solving order; training data that show finished solutions rather than corrections; lookahead that is written but not used (H.6).
- **Human analogues.** The best is knapsack: people start with the best value-per-weight items, improve, and rarely remove early items (Murawski & Bossaerts 2016). People colouring a drawn graph start from high-degree vertices instead. In deduction, ETR and mental models explain human fallacies by a reasoner who keeps only some of the possibilities; the evidence that LLMs share these fallacies points both ways (H.4.7, H.7).
- **Counter-evidence is strong for reasoning models at full effort** (H.8). R1 backtracks on 3-SAT, and is optimal on 98% of EHOP's small colouring instances that largest-first greedy colouring gets wrong. At fixed edge count, o1-mini and R1 err *less* on graphs where randomized greedy colouring succeeds less often. Many of R1's false "uncolourable" answers follow hallucinated edges: in one frame, 33 of 39 would be right if the hallucinated edges existed.
- **Our own C E5 controls already count against the strong form of a one-pass account.** Give-ups do not wait for list-order greedy to fail: controls where it succeeds draw them too (report §6). A pass in another order is not ruled out: an edge-order greedy variant fits the give-ups as well as "always impossible" does. What survives is a looser account: one constructive pass in the order of the answer, little revision of committed choices, and a cheap stopping rule that answers with a default.
- **Novelty** (H.10): the parts are known separately. New-looking: scoring many candidate heuristics on the same discriminating items against chance levels, for LLMs; exact matching of wrong colourings to first fit *in a given order* against a chance level, in reasoning models of two families; the order being the answer order, taken up in the reasoning (clear in one model); and give-ups separated from list-order greedy dead ends by controls. Treating the three C findings as one account is a proposal, not yet a tested result. Say "we found no prior study that …", not "first".

### H.3 The papers at a glance

**Bears on** gives the zoo family and, where it applies, report G's codes for our findings: **FF** first fit in the listed order (report §3); **ORD** the construction follows the answer order (exploratory, report §3.4); **KN** greedy packing (report §4); **GU** giving up on solvable problems (report §6); **all** the unified one-pass reading (H.5).

**Table H1. Prior work on the candidate heuristics.**

| Paper | Claim | Models / tasks | Evidence | Bears on | Mark |
|---|---|---|---|---|---|
| Saparov & He 2023 | With several valid next steps, models sometimes take a wrong one, and the longer they stray the less often they return | InstructGPT, GPT-3; PrOntoQA proofs | Error analysis of parsed CoT | C1; FF (commitment) | read |
| Chen et al. 2024 | Best accuracy when premises follow proof order; rules used in listed order; scrambling raises false "cannot be proved" | GPT-4-turbo, GPT-3.5-turbo, PaLM 2-L, Gemini 1.0 Pro; deduction, R-GSM | Accuracy; error categories | C4, A2 (order); ORD, GU, all | read |
| Hazra et al. 2025 | GPT-4o: greedy search without backtracking; R1: backtracking search that stops early; an example of a "lazy" UNSAT answer | GPT-4o, Claude 3.7, Gemini 2.0 Flash, DeepSeek-V3, R1 and others; random 3-SAT | Accuracy; trace annotation | C1, D, A1; FF, GU | read |
| EHOP (Duchnowski et al. 2025) | Non-reasoning LLMs "primarily follow a greedy strategy"; R1 is optimal on 98% of colouring instances that largest-first greedy gets wrong | GPT-4o, Llama 3.1 70B, R1, Qwen3-32B; colouring, knapsack, TSP | Accuracy vs greedy baselines | C1, A3; FF, KN | read |
| GraphArena (Tang et al. 2025) | On NP-complete tasks LLMs "typically default to greedy algorithms", sometimes better approximations | 10 LLMs; 6 NP-complete graph tasks | Accuracy; win/tie/lose vs baselines | C1; FF | read |
| AlgoTrace (Lippl et al. 2025) | Phi-4-Reasoning often opens TSP with the nearest-neighbour tour from city 0, then edits it | Phi-4, Phi-4-Reasoning, Qwen3-8B and others; TSP, 3-SAT, AIME, graph navigation | Early tours matched to the NN tour (exact, edit distance); activations; steering | C1; FF, ORD | read |
| Heyman & Zylberberg 2025b | Reasoning models' errors on 8-vertex 4-colouring are mostly false "uncolourable", many after hallucinated edges | o1-mini, o3-mini, R1, Claude 3.7, Gemini 2.5 Pro, Grok 3 Mini | Error types; trace reading | Nuisance, B4 `ADD-CONSTRAINT`; GU (counter) | read |
| Stechly et al. 2023 | GPT-4 rarely colours correctly; its self-critique makes it worse | GPT-4; planar graph colouring | Accuracy; feedback analysis | F; FF (no repair) | read |
| Valmeekam et al. 2024 | o1-preview sometimes calls solvable problems impossible; for earlier LLMs such rates were "generally 0%" | o1-preview; Blocksworld variants | Answer categories | A1, D; GU | read |
| Shojaee et al. 2025 | Effort falls near collapse; fixation on early wrong answers when hard; overthinking when easy | o3-mini, R1, R1-Distill-Qwen-32B, Claude 3.7 (thinking); 4 puzzles | Accuracy; tokens; traces | D; GU; counter | read |
| Wang et al. 2025 (underthinking) | Wrong answers switch between thoughts too often | QwQ-32B-Preview, R1; AIME, MATH500, GPQA | Trace segmentation | D; GU (nuance) | read |
| Chen et al. 2026 (myopic planning) | LLMs write deep lookahead but choose moves by a depth-one evaluation | 14 model runs with full traces, mostly reasoning models, e.g. R1, Qwen3-235B, gpt-oss-120b; four-in-a-row | Traces → search trees; model fits; pruning | C, D; FF (myopic step) | read |
| Wang et al. 2026 (reasoning ≠ planning) | Step-wise reasoning is a greedy policy whose early commitments are amplified | LLaMA-8B, GPT-4o agents; KGQA, ALFWorld | Task success; trap rates; theory | C; all (no GU) | read |
| NPPC (Yang et al. 2025) | After failed tries R1 returns "a placeholder or an educated guess"; QwQ-32B abandons systematic reasoning | R1, Claude 3.7, QwQ-32B and others; 25 NP-complete problems | Accuracy; failure cases | A1, D; GU | read |
| Lu et al. 2025 | Reasoning models "wander": invalid steps, revisits, explorations that stop early | Several reasoning models; counting, permutations, 24 game | Trace case studies | D; GU | read |
| Kang et al. 2025 | Reflections after a first answer rarely change it | 8 reasoning models; 5 maths sets | Trace analysis | FF (keeps first pass) | abstract |
| Zhang et al. 2023 (snowballing) | Models commit in the first token, then justify errors they can recognise alone | ChatGPT, GPT-4; primality, senators, flight connectivity | Error analysis | all (commitment) | abstract |
| Shah et al. 2024 | A transformer trained on Sudoku in fixed cell order fails; in solver order (easiest cell next) it succeeds | Small transformer from scratch; Sudoku, Zebra | Accuracy; probes | ORD (mechanism) | read |
| Lee et al. 2023 | Writing a sum's digits least-significant first makes addition much easier to learn | Small transformers; arithmetic | Accuracy | ORD (mechanism) | read |
| Ye et al. 2024 | Models trained on error-free solutions often "know" they erred but cannot retry; retry data help | GPT-2-style; synthetic maths | Probes; training | FF (mechanism) | read |
| Bachmann & Nagarajan 2024 | Next-token training can fail to learn tasks that need lookahead | Transformer, Mamba; path-star graphs | Theory; toy experiments | mechanism | abstract |
| Gandhi et al. 2025 | Backtracking and verification exist in some base models and are what RL amplifies | Qwen-2.5-3B, Llama-3.2-3B; Countdown | Trace coding; training | D; counter | abstract |
| Koralus & Wang-Maścianica 2023 | ETR-predicted answers rise from 59% (GPT-3) to 77% (GPT-3.5) and 75% (GPT-4); human-like fallacious answers from 18% to 33% and 34% | GPT-3, GPT-3.5, GPT-4; 61 ETR problems | Answer categories against one theory | B4, C4 (ETR) | slice B |
| Richardson et al. 2026 | The share of a model's errors that are ETR-predicted fallacies rises with Chatbot Arena Elo (Spearman ρ = 0.360, p = 0.0265); correctness does not; reversing the premises reduces fallacies (p < 0.05 in 27 of 38 models, uncorrected) | 38 models, several of them reasoning models (2,400-token thinking budget); 383 PyETR problems | Answer categories against one theory | B4, C4 (ETR) | read |
| Eisape et al. 2024 | Larger PaLM 2 models' syllogism errors look more like deliberative mental-model reasoning; for Llama 2 the size effect vanishes once accuracy is controlled | PaLM 2, Llama 2; syllogisms | Projection into mReasoner's parameter space | B4 (mental models) | slice B |
| Mondorf & Plank 2024 | Chains of thought follow human propositional strategies, but never the incremental-diagram strategy humans used 34% of the time | Llama 2 7B/13B/70B, Mistral-7B, Zephyr-7B; propositional problems | Hand annotation of 300 traces | Strategy identification (process level) | slice B |
| Bertolazzi et al. 2024 | Pretrained models' syllogism behaviour "can be explained by heuristics" from cognitive science; content effects; avoidance of "nothing follows" | Pretrained LLMs; syllogisms | Error patterns | A2, B4 | slice B |
| Holliday, Mandelkern & Zhang 2024 | All 29 models tested make basic conditional and modal fallacies; zero-shot CoT reduces them | 29 LLMs; conditional and modal inference | Accuracy | B4 (interpretive readings) | T3 ✓ |
| Hagendorff, Fabi & Kosinski 2023 | Human-like intuitive errors of earlier GPT models largely disappear in ChatGPT and GPT-4 | GPT family; cognitive-reflection tests, semantic illusions | Accuracy | Human-likeness (counter) | slice B |
| Macmillan-Scott & Musolesi 2024 | When wrong, LLMs are often wrong in ways unlike human biases, and inconsistent | 7 LLMs; 12 classic tasks | Answer categories | Human-likeness (counter) | slice B |
| McCoy et al. 2024a | Accuracy depends on the probability of the task, the input and the output (GPT-4 on a cipher: 51% vs 13%) | GPT-4 and others | Accuracy | A2 (frequency) | slice B |
| Wu et al. 2024 | Consistent degradation on counterfactual variants of 11 tasks | LMs | Accuracy | A3 (textbook problem) | slice B |
| Zhang, Chen & Chen 2026 | Many models over-predict "satisfiable"; matched SAT/UNSAT pairs separate "heuristic" from "reasoning-oriented" models | Several models, incl. GPT-5, o1, o3-mini; SAT | Accuracy on matched pairs | A1 (default) | slice A |
| Ye, Fu, Jia & Sharan 2025 | A transformer learns the exact connectivity algorithm when training graphs fit its depth, and a node-degree heuristic when they do not | Small transformers trained from scratch; graph connectivity | Theory; toy experiments | A2 under hardness | abstract |
| Murawski & Bossaerts 2016 | People start knapsack greedily, improve, and rarely remove early items | 20 people; 8 knapsack instances | Behaviour | C1; KN, all (human) | read |
| Dworkin & Kearns 2015 | People colouring a whole graph favour high-degree vertices | ~100 people; ~30 graphs | Behaviour | C1/C2 (degree orders); FF (contrast) | read |
| MacGregor & Ormerod 1996 (via van Rooij et al. 2003) | People's drawn TSP tours are near-optimal and rarely cross | People; drawn TSPs | Behaviour | contrast | read (van Rooij) |
| Caplin, Dean & Martin 2011 | People search options in sequence and stop at the first above a reservation level | People; choice-process experiments | Behaviour | satisficing (human) | abstract |

### H.4 Prior evidence, candidate by candidate

#### H.4.1 Greedy or myopic step choice (C1, C2)

- **Non-reasoning LLMs on NP-hard problems.** GraphArena [read] says that on its six NP-complete graph tasks "these models typically default to greedy algorithms, though they sometimes utilize more effective approximation techniques". The support shown is each model's win/tie/lose record against random, greedy and approximation baselines (GPT-4o in the main text, all ten models in an appendix table). EHOP [read] builds EHOP-HARD from instances its greedy baselines do not solve optimally. Accuracy falls there, "giving further evidence to the interpretation that they primarily follow a greedy strategy". Both are accuracy-level. EHOP's colouring baseline orders vertices by degree, and its "weak" baseline uses a random order; neither uses the listed order. EHOP's prompt table also labels the one-shot CoT demonstration "DEMO GREEDY CoT" (the text is not printed), so one-shot CoT answers may have been pushed towards greedy.
- **Deduction.** InstructGPT "almost always performs a walk in this graph" of valid proof steps. At a fork it "will select the incorrect direction with some frequency and is then not able to return to the correct path" (Saparov & He 2023 [read]). It does sometimes return, but "the more time the model spends outside the correct proof path, the less likely it becomes to return". Prompting with depth-first-search traces did not help: valid-proof accuracy 0.55 against 0.545 (100 five-hop examples). The title says "greedy"; the text describes a walk that seldom recovers.
- **Reasoning models.** Phi-4-Reasoning "tends to begin with the NN solution starting at city 0 and iteratively edit the path", far more often than base Phi-4, "especially when >8 cities are present" (AlgoTrace, App. D [read]). The measure is whether one of the first five tours a response generates is exactly a nearest-neighbour tour, plus edit distance; the comparison is with the base model, not with a chance level. In four-in-a-row, the 14 model runs whose full reasoning traces were available (mostly reasoning models, such as R1, Qwen3-235B and gpt-oss-120b at two effort levels) write search trees whose average maximum depth is 1.00–3.48 moves ahead, against 4–6 inferred for people. Yet a depth-one ("myopic") model predicts their moves best: on turns where it and the full-tree model disagree, it alone is right 1,236 times against 512. In the three models tested, deleting the paragraphs about the chosen move changes the move in 32–60% of turns; deleting the largest unchosen branch changes it in at most 1.2% (Chen et al. 2026 [read]).
- **Agents.** "LLMs are Greedy Agents" names greediness as a failure mode in bandits and tic-tac-toe (Schmied et al. 2025 [abstract]). GPT-3.5, GPT-4 and Llama 2 "do not robustly engage in exploration without substantial interventions" in bandits (Krishnamurthy et al. 2024 [abstract]).
- **Our data.** On C E2 colouring, first fit in the listed order matches 40 to 99 wrong colourings per run, against about one expected if the model ran first fit in a random order. Of the wrong colourings that equal any listed procedure's, it accounts for 64 of 64 (gpt-oss-120b, low effort), 40 of 41 (gpt-oss-20b, low effort), 99 of 111 (Qwen3-14B, thinking) and 80 of 100 (Qwen3-32B, thinking). The same rule in degree, saturation or label order matches far less often (report §3).

#### H.4.2 Order dependence (C1, C4, A2)

- **Input order.** "Permuting the premise order can cause a performance drop of over 30%". On reordered maths problems (R-GSM), errors are "primarily due to the LLMs blindly using numbers in the sequential order of their appearances in the problem" (Chen et al. 2024 [read]; non-reasoning models only).
- **Reasoning models.** We found no study of premise or constraint order in large reasoning models. The nearest:
  - in multiple-choice questions, position bias grows with the length of the reasoning in 12 of 13 reasoning configurations (Wang 2026 [abstract]);
  - AlgoTrace's models "frequently used city 0 as the initial node" [read];
  - hallucinated edges concentrate on the highest-numbered vertices, e.g. (6, 7) in the Math frame and on the alphabetically last names in the Friends frame, although the graphs were "generated in a completely vertex-symmetric manner" (Heyman & Zylberberg 2025b [read]). The authors suggest "weaknesses in how they represent numbers or orderings, with higher-indexed entities becoming more easily conflated". Our alternative conjecture: these are the last vertices a sequential pass reaches.
- **Position bias has an architectural cause.** Under causal masking, deeper layers increasingly favour early positions (Wu, Wang, Jegelka & Jadbabaie 2025 [T3 ✓]). The combined theory verdict (Table 4a, from T2 and T3) therefore treats position effects as an effect of the architecture, not a learned program (§5.2).
- **Output order (ORD).** We found no paper showing that a pretrained LLM organises its reasoning in the order in which the answer must be written. Two training studies show why the writing order matters to a next-token learner:
  - Writing a sum's most significant digit first "requires the model to evaluate the most significant digit … first, which depends globally on all the digits"; writing it in reverse makes addition much easier to learn (Lee et al. 2023 [read]).
  - A transformer trained to fill Sudoku cells in a fixed top-left-to-bottom-right order solves 7.2% of test puzzles completely (random order: about 1%). Trained in a solver's order, easiest cell next, it solves 87.18%, or 94.21% with beam search of width 5 (Shah et al. 2024 [read]).

  In both, the model computes in the order it writes, and a fixed writing order on a constraint problem is a greedy trap. A related result on structured outputs (JSON, XML): answer-first field order causes "steep drops" in accuracy, "particularly in smaller models", while reasoning-first order matches free-form answers ("Structure Tax", Kumar et al. 2026 [abstract]).
- **Our data.** On C E1, where the answer must be written in another order than the listing, the answers follow the answer order clearly only for gpt-oss-120b (14 against 0 of 80), and the first pass in the traces follows the answer order more often than the listing in all four models (exploratory, report §3.4).

#### H.4.3 Commitment and little backtracking

- **Commitment in the first token.** ChatGPT and GPT-4 "commit to an answer within the first token (Yes/No) over 95% of the time", then justify wrong answers with claims that, shown alone, they recognise as wrong 67% and 87% of the time (Zhang et al. 2023, "snowballing" [abstract]).
- **No repair without outside help.** Intrinsic self-correction does not help reasoning and can hurt (Huang et al. 2024 [abstract]). On 100 planar graphs, GPT-4 alone colours 16% correctly; with its own critiques fed back, 1 of 100; with a sound external verifier, "nearly 40%". In the 40 instances where the generator produced an optimal colouring during the loop, the GPT-4 verifier never noticed, and in 39 it invented a conflict (Stechly et al. 2023 [read]).
- **Reasoning models keep their first answer.** In eight reasoning models on five maths sets, reflections after a first answer "are predominantly confirmatory and rarely alter the model's initial answer" (Kang et al. 2025 [abstract]). In Qwen3-4B, forced intermediate answers change in only 32% of queries (Datta et al. 2026 [abstract]). Our gpt-oss traces at low effort fit this: the answer equals the first pass in 401 of 427 (120b) and 337 of 404 (20b) C E2 traces whose first pass is complete (report §3.4).
- **Fixation when hard.** Beyond a complexity threshold, reasoning models "fixate on early incorrect attempts" (Shojaee et al. 2025 [read]).
- **Not simply "no backtracking".** Reasoning models do backtrack (R1 in Hazra et al. [read]; DeepSeek-AI 2025 [abstract]). Underthinking is the opposite failure: wrong answers use 225% more tokens and switch thoughts 418% more often than right ones, on average (Wang et al. 2025 [read]). So in reasoning models "commitment" would have to mean keeping early *partial choices* across revisions. Our Qwen3 traces are consistent with that, though it has not been coded directly: they revise often, yet 87 of 99 (14B) and 75 of 80 (32B) answers equal to FF-LIST's come from traces that revise or restart (report §3.4).

#### H.4.4 Satisficing: taking the first adequate answer

- We found no paper that tests whether LLMs stop at the first *valid* solution of an optimisation problem instead of seeking a better one. Our C E2 errors fit that pattern: 174 of Qwen3-32B's 184 wrong answers in thinking mode are valid colourings with too many colours (report §3.3). But the traces have not been coded for whether the model tried fewer colours.
- Partial precedents: confirmatory reflection (Kang et al. 2025 [abstract]); Claude 3.7 Sonnet "derives a final answer with approximation calculation and claims that the answer is verified as correct" (NPPC [read]); GraphArena's "suboptimal" category, feasible but not optimal [read].
- Against: "overthinking" (H.8).

#### H.4.5 Premature stopping and false impossibility (A1 defaults, D truncated search)

- **False "impossible" from reasoning models is documented.**
  - On 8-vertex 4-colouring, most errors of almost every reasoning model are false "uncolourable" (Heyman & Zylberberg 2025b [read]). Many follow a hallucinated edge. Of R1's false-uncolourable responses in the Math frame, 33 of 39 would have been correct had the hallucinated edges existed; for Grok 3 Mini at low effort, 17 of 143.
  - o1-preview called 11.5% of solvable Randomized Mystery Blocksworld instances impossible, and 0% of solvable standard Blocksworld instances. For earlier LLMs, rates of calling anything impossible "were generally 0% across the board" (Valmeekam et al. 2024 [read]).
  - Both R1 and GPT-4o called one satisfiable formula unsatisfiable. R1: "It seems that every path I try leads to a contradiction. Therefore the original formula may be unsatisfiable." (Hazra et al. 2025 [read]).
  - gpt-oss-120b at low effort answered "no stable groupings" in about 98% of its responses on two sets of stable 3-matching problems, and "few of its responses check any possible groupings in detail"; the authors judged its effort "too low for this task" and excluded it (Heyman & Zylberberg 2025b, App. D.4 [read]). This is the "no attempt" route of our report §6, in a model this project uses, on another problem.
  - Non-reasoning models do it too: in a hand analysis of 50 randomly chosen wrongly solved logic-grid puzzles per model, Qwen 2.5-7B and Mistral-7B wrongly concluded that the puzzle was unsolvable in 2% and 4% of them (Beyer & Reed 2025 [read]).
- **Stopping early while budget remains.**
  - Reasoning effort "declines despite having an adequate token budget" near the collapse point (Shojaee et al. 2025 [read]; for the token-limit critique see Lawsen 2025 [abstract]).
  - R1 "often terminates prematurely" (Hazra et al. [read]).
  - After failed tries R1 "will return a placeholder or an educated guess", and QwQ-32B resorts to "best-effort guessing" (NPPC [read]).
  - "Procedure omission", an exploration that "terminates prematurely or skips essential sub-regions of the search space", is a named failure in Lu et al. 2025 [read].
- **What none of these tests directly.** None asks whether the false "impossible" follows a *failed greedy pass*. Heyman & Zylberberg's Appendix A comes closest: errors were not more frequent where randomized greedy colouring fails (H.8). Our C E5 controls answer it for list-order greedy in our models: mostly not (report §6); a failed pass in another order is not ruled out. Our traces show "impossible" after a stuck search or no attempt. Structural claims such as a K4 appear in 14 of 950 traces, counting arguments in 4. Heyman & Zylberberg instead find hallucinated edges behind many false answers. The two are not exclusive, and the item sets differ.
- **The opposite default.** Many of the models that Zhang, Chen & Chen (2026 [slice A]) tested over-predict "satisfiable". T3 reconciles this with false "impossible" answers by mode (its P1: false UNSAT in thinking mode above the budget line, false SAT in direct mode), as a hypothesis, not a settled finding.

#### H.4.6 Surface cues and the textbook problem (A2, A3)

- **Surface statistics.** BERT and T5 trained on SimpleLogic reach near-perfect accuracy in distribution and fail on other distributions over the same problems, by exploiting statistical features (Zhang et al. 2023, "paradox" [slice B]). On 3-SAT, the models other than R1 "fit on statistical features" (Hazra et al. 2025 [T3 ✓]). Accuracy depends on the probability of the task, the input and the output: GPT-4 on a cipher scores 51% when the output is high-probability and 13% when it is low (McCoy et al. 2024a [slice B]). o1 is still sensitive to output probability (McCoy et al. 2024b [slice B]).
- **The textbook problem.** Models degrade on counterfactual variants of familiar tasks (Wu et al. 2024 [slice B]). EHOP's textbook versions are solved optimally more often than its inverted or "costumed" versions, "often by more than 20 percentage points"; R1 and Qwen3 in thinking mode show no systematic drop but large fluctuations (Duchnowski et al. 2025 [slice B]).
- **A heuristic chosen under hardness, in a toy model.** A transformer trained on graph connectivity learns the exact algorithm when its training graphs fit its depth, and a node-degree heuristic when they do not (Ye, Fu, Jia & Sharan 2025 [abstract; the claim was spot-checked against the abstract in LITERATURE.md]).
- **Our data.** One run answers the textbook problem under a redefined "either … or": gpt-oss-120b at low effort gives the textbook answer on 16 of 20 items, and a restatement just before the question moves 13 answers away from it and none towards it (report §5). T3 predicted textbook answers on redefined knapsack and colouring rules with thinking off; that prediction failed (report §9).

#### H.4.7 Restricted readings and human-like fallacies: ETR and mental models (B4, C4)

- **The erotetic theory of reasoning.** ETR comes from Koralus & Mascarenhas (2013) and Koralus (2022). Richardson et al. (2026 [read]) summarise it: people "reason by managing questions and candidate answers", holding the disjunctive alternatives a premise raises and filtering them as new information arrives. The filtering "can drop relevant alternatives too early, producing characteristic fallacies". An answer counts as an ETR fallacy when ETR predicts it and it is logically wrong. PyETR implements the theory.
- **ETR in the zoo.** ETR is both a restriction (B4: it keeps only some of the premises' models, so it errs by commission) and an online update (C4: it reads the premises one at a time) ([verticals/B4_C4_restrict_online.md](verticals/B4_C4_restrict_online.md) §1). The taxonomy files its five members under B4e, restriction by match, a sub-family of B4 ([HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md) §3.3; the registry labels them B4/C4), and they wrap PyETR 1.0.0 ([GENERATORS.md](GENERATORS.md)). Its rivals on the B4/C4 items include one-disjunct readings (`FIRST`), matching (`MATCH`), mental models (`MM`), closed-world and biconditional readings, and bounded online updating (`ONL(k)`). Running PyETR gave one sharp prediction: its default yes/no procedure returns the same answer for a premise list and its reverse, so it predicts no reversal effect in yes/no format, only in a "what follows?" format. A reversal effect in yes/no answers would therefore count against PyETR's default procedure and for a one-pass variant (`ETR-1p`), matching, `ONL(k)` or a position cue (B4/C4 vertical §0; T3 P8). Since 2 December the members also cover the open format, A/H E5's redefined "either … or" and SAT clause lists (`ETR-CNF`), and they are computed post hoc where items do not list them (HEURISTIC_TAXONOMY.md §3.3).
- **LLM evidence for ETR.**
  - Koralus & Wang-Maścianica (2023 [slice B]): on 61 ETR problems, ETR-predicted answers rose from 59% (GPT-3) to 77% (GPT-3.5) and 75% (GPT-4), and human-like fallacious answers from 18% to 33% and 34%. It tested one theory, with no competitors (slice B).
  - Richardson et al. (2026 [read]) generated 383 problems with PyETR and tested 38 models, several of them reasoning models given a 2,400-token thinking budget. The share of a model's incorrect answers that are ETR-predicted fallacies rose with its Chatbot Arena Elo (Spearman ρ = 0.360, p = 0.0265), while the share of correct answers showed no relation to Elo. Reversing the premise order reduced fallacies, significantly (p < 0.05, uncorrected) in 27 of the 38 models. Points to keep in mind, from our reading of the paper: the authors call the result correlational; only ETR was tested, with no rival theory and no random-error baseline; an LLM translation layer (GPT-4.1-mini) sits in the scoring path; and Elo comes from one snapshot, though the authors report the same direction against training-compute estimates (19 models) and HELM scores (9 models).
- **Mental models and other theories of human deduction.**
  - Projected into the parameter space of mReasoner, a mental-models program, larger PaLM 2 models' syllogism errors look more deliberative; for Llama 2 the size effect vanishes once accuracy is controlled (Eisape et al. 2024 [slice B]).
  - Hand-coded chains of thought from Llama 2, Mistral and Zephyr models follow human propositional strategies, but never the incremental-diagram strategy humans used 34% of the time (Mondorf & Plank 2024 [slice B]).
  - Pretrained models' syllogism behaviour "can be explained by heuristics" from cognitive science; the models also show content effects and avoid "nothing follows" (Bertolazzi et al. 2024 [slice B]).
  - All 29 models tested make basic conditional and modal fallacies, and zero-shot CoT reduces them (Holliday, Mandelkern & Zhang 2024 [T3 ✓]).
  - Models, like people, are more accurate when content supports the logic (Lampinen, Dasgupta et al. 2024 [slice B]).
- **Against.** The intuitive human-like errors of earlier GPT models largely disappear in ChatGPT and GPT-4 (Hagendorff et al. 2023 [slice B]). When seven LLMs err on 12 classic tasks, it is often in ways unlike human biases, and inconsistently (Macmillan-Scott & Musolesi 2024 [slice B]). T3 rates the transfer of "human-like errors rise with capability", measured mostly on non-thinking models and short items, to thinking models on NP-hard items as uncertain below the budget line and open above it (T3 §4.1).
- **No mechanistic evidence for restriction as such** (T3). Binding-ID vectors (Feng & Steinhardt 2024 [slice C]) could hold a few alternatives; that is a candidate substrate, not evidence.
- **Our data so far.** On the two B4/C4 evals run (disjunction gadgets and conditional inferences, development items only), the five reasoning runs (gpt-oss-20b at low and high effort, gpt-oss-120b at high effort, both Qwen3 models with thinking on) got all but 8 of their 1,895 parsed answers right ([analysis/out/prelim_2026_11_18.json](../analysis/out/prelim_2026_11_18.json)). Qwen3 with thinking off erred more, 11 to 26 times per eval. So these items have not yet tested ETR in reasoning models: there are almost no errors to explain.

#### H.4.8 Propagation, search, repair, message passing and decomposition (B1, D, E, F, G)

- **Search in reasoning models.** R1's 3-SAT traces show tree search, unit propagation, backtracking and backjumping (Hazra et al. 2025 [read]). Two output-level results do not rely on reading traces. Hidden reasoning tokens scale with a solver's conflicts on logic-grid puzzles (Lin et al. 2025, ZebraLogic [T3 ✓; shown in a figure, numbers not checked]). Solver conflict counts predict output length well enough to build denial-of-service attacks on seven frontier models (Yang et al. 2026, SMTrap [T3 ✓]). Against both, token spend did not track proof hardness once formula length was controlled (Verma 2026 [slice A]); the two use different hardness measures (T3 §5). Training on search traces teaches search (Stream of Search, Gandhi et al. 2024; Searchformer, Lehnert et al. 2024 [T3 ✓]).
- **Search without a system.** Reasoning models are "wanderers rather than systematic explorers" (Lu et al. 2025 [read]), and they stop early (H.4.5). T3 suggests the best-matching member may be "unsystematic search with self-chosen stop", between D and H.
- **Propagation inside one forward pass (B1).** Composition is shallow: there is strong evidence for the first hop for some relation types, the second is "moderate", and both depend heavily on context (Yang et al. 2024 [slice C]); the authors found no evidence that later layers compose more (Csordás et al. 2025 [slice C]). T3 reads this as bounded unit propagation with one or two rounds in a single pass.
- **Repair (F).** T3's targeted search found no quantified study of repair behaviour in LLM reasoning traces. GPT-4's own critiques make its colourings worse, while a sound external verifier helps (Stechly et al. 2023 [read]; H.4.3).
- **Message passing (E).** T3 found no study showing graded, belief-propagation-like marginals in pretrained LLMs on SAT or colouring, and no trace study reporting explicit rounds. The nearest are models trained from scratch, such as parallel set expansion on graphs, one layer per step (Saparov et al. 2025 [slice C]).
- **Decomposition and dynamic programming (G).** Chain of thought can express dynamic programming (Feng et al. 2023 [slice A]), but measured accuracy on dynamic-programming tasks collapses with size as early errors compound (Dziri et al. 2023 [T3 ✓]). In non-thinking models, greedy beats CoT on knapsack (EHOP [slice B]).

#### H.4.9 Misreading and slips (the nuisance terms)

- **Misreading.** Hallucinated edges account for "at least a significant fraction" of errors in every model Heyman & Zylberberg tested, and "the vast majority" for some (2025b [T3 ✓]). R1 overlooks clauses on 3-SAT (Hazra et al. 2025 [T3 ✓]). Whether such misreadings are structured (B4 `ADD-CONSTRAINT`: a phantom constraint between co-mentioned items) or random (`PERCEPTION-NOISE`) is not known (T3 §6).
- **Slips in long execution.** Per-step accuracy falls over long horizons, and models err more once their own errors are in context (Sinha et al. 2025 [abstract; T3 ✓]). Supplying the algorithm does not rescue accuracy on puzzles (Shojaee et al. 2025 [slice A]).
- T3 judged that these terms may outweigh any heuristic family for thinking models above the budget line (its P10), which is why the zoo models them explicitly (§5.2).

#### H.4.10 Heuristics instead of algorithms; LLM answers against classical heuristics

- Inside one forward pass, arithmetic is done by "a bag of heuristics" (Nikankin et al. 2025 [abstract]), and compositional tasks are reduced to "linearized subgraph matching" (Dziri et al. 2023 [abstract]). Slices C and D cover this.
- LLM answers have been compared with classical heuristics by accuracy (EHOP; GraphArena), by exact and edit-distance matches to one heuristic's output (AlgoTrace), and by a randomized-greedy difficulty score (Heyman & Zylberberg 2025a, b). When asked to write fast solvers, LLMs "may replace complete search with local approximations" (Wang et al. 2026, "heuristic trap" [abstract]).
- We found no paper that, like this project, stores the exact output of several named heuristics per item and counts exact matches of LLMs' wrong answers against a chance level. LITERATURE.md (2026-11-13) reached the same conclusion; nothing found since changes it.

### H.5 One mechanism behind first fit, greedy packing and giving up?

Our three C findings raise a question: are first fit in the listed order, greedy packing and giving up on solvable problems manifestations of one underlying thing (Andrew, 2 December 2026)? The reading report G tested: the model builds a solution in one greedy pass, piece by piece, in a fixed order (the input order or the output order). It commits to each piece and does not go back. It accepts the first adequate result. When the pass fails, it stops and reports failure or impossibility instead of searching on. This is one candidate for "the same underlying thing", not the only one.

We found no paper that claims all four parts together: one pass in a fixed order, commitment, accepting the first adequate result, and reporting failure when the pass fails (searches in H.11). The nearest claims, closest first:

- **Chen et al. 2024, "Premise Order Matters" [read].** In their error analysis, "LLMs are inclined to use the rules in the sequential order as they present in the problem, so when the next rule in the problem is not yet applicable, LLMs might still hallucinate facts to complete the proof step." False refutations ("the LLM wrongly claims that the conclusion can not be proved") rise when premises are shuffled. For GPT-3.5-turbo they go from 24.5% of problems in proof order to 54.5% at Kendall τ = 0.5 (12 relevant rules, no distractors; τ measures agreement with proof order, 1 = identical). The authors say the order effect "can be attributed to the auto-regressive model design or the reasoning bias learned from the training corpus". This joins order, little recovery and a false "it can't be done", in non-reasoning models on deduction. Two limits: fact hallucination, not refutation, is "typically the most common error pattern" (the pass more often carries on with invented facts than reports failure), and false refutations stay at 2% or below for PaLM 2-L. The authors do not call it one mechanism, and do not test whether a false refutation follows a failed pass.
- **Hazra et al. 2025 [read].** One paper holds three observations. GPT-4o "performs a greedy search without backtracking". When asked for an assignment, LLMs "might simplistically conclude that the problem is unsatisfiable due to its complexity"; their Box 4 shows an unnamed model calling the problem infeasible by hand and returning the empty dictionary that the prompt reserves for UNSAT. R1, which does backtrack, "often terminates prematurely without fully exploring the search tree". The greedy claim rests on annotated example traces, not counts, and the "lazy" answer on one example; in the decision version of the task, the non-R1 models err the other way, struggling "to correctly classify unsatisfiable instances" (their Fig. 13).
- **Wang et al. 2026, "Why Reasoning Fails to Plan" [read].** "Step-wise reasoning induces a form of step-wise greedy policy", and "locally optimal choices … lead to early myopic commitments that are systematically amplified over time and difficult to recover from". This joins greedy steps and commitment. It concerns agents (LLaMA-8B and GPT-4o on knowledge-graph question answering and ALFWorld), not NP-hard construction, and says nothing about giving up.
- **Claims without measurement.** Tree of Thoughts motivates its method by saying LMs "are still confined to token-level, left-to-right decision-making processes during inference", so they "can fall short in tasks that require exploration, strategic lookahead, or where initial decisions play a pivotal role" (Yao et al. 2023 [abstract]). Kambhampati et al. 2024 argue that "auto-regressive LLMs cannot, by themselves, do planning or self-verification" [abstract].
- **The project's own priors (frozen at the tag `priors-frozen-2026-11-17`).** The C vertical lists the strong form as a member, FF-3-LIST-ABORT: on graphs where list-order greedy gets stuck it "Reaches v\*, 'no colour left', stops with no revision" and answers IMPOSSIBLE, while controls get a valid colouring. Its modal prediction for reasoning models is "a greedy first pass in listing order, then verification, then local repair". T3 (§3.2–3.3) predicted "greedy proposal → check → backtrack or patch" below the budget line, and above it "search, stop at a self-chosen effort, then answer with the current candidate or a default", which "predicts false impossibility". These are the closest statements of the unified account that we found, and they are ours. C E5 tested FF-3-LIST-ABORT and did not support it as the main source of give-ups (report §6).

### H.6 Why: mechanistic and theoretical accounts

- **Writing commits.** A token cannot be revised once written. If the answer comes first, the reasoning can only justify it (snowballing, Zhang et al. 2023; answer-first schemas, Kumar et al. 2026). This explains commitment, not greed.
- **The writing order becomes the solving order.** A next-token model computes in the order it writes (Lee et al. 2023; Shah et al. 2024; reversed outputs and index hints in slice D). When the format fixes that order, building the answer in it is greedy in that order. This is the most direct account of ORD, and of FF-LIST on C E2, where the listed order is also the answer order. It predicts that an answer format giving a solver's order (most constrained vertex first) should move answers towards DSATUR.
- **Training data show finished solutions, not search.** "People are unlikely to write an erroneous sentence followed by immediate correction in internet articles." Models trained on error-free solutions often "already know" they have erred (a probe detects it) but cannot retry, and training on errors followed by corrections helps (Ye et al. 2024 [read]). Training on search traces teaches search (Stream of Search and Searchformer, per T3), and training on a solver's step order teaches Sudoku (Shah et al. 2024). The behaviours RL amplifies must already be present in the base model (Gandhi et al. 2025 [abstract]), and models that backtrack gain more from RL than models that do not (Qin et al. 2025 [abstract]). This predicts weaker commitment in models whose training contained search, with a domain-specific mix.
- **Next-token training can fail to learn lookahead.** On a path-finding task, teacher-forced training (always predicting the next token of a correct answer) lets later tokens be fitted by a "Clever Hans" shortcut and leaves the planning tokens unlearnt. Transformer and Mamba both fail (Bachmann & Nagarajan 2024 [abstract]). This is a training failure, distinct from errors snowballing at inference.
- **Bounded computation per token.** Each token gets a fixed amount of computation. A first-fit step looks only at the current vertex's coloured neighbours; a DSATUR step compares every uncoloured vertex (T1; report §9). The complexity results in slice A say which procedures are cheap, not which a model uses. Work on planning inside the forward pass points both ways. In natural-language models the evidence favours "breadcrumbs" (features useful for the current token happen to help later ones) over "pre-caching" (features computed only for later use), though pre-caching grows with scale (Wu, Morris & Levine 2024 [abstract]). Claude 3.5 Haiku plans rhymes ahead (Lindsey et al. 2025, via slice C [abstract]).
- **Lookahead written but not used.** Reasoning models write deep lookahead, but value from deep nodes does not reach the decision (Chen et al. 2026 [read]). "The trace looks like search" and "the decision uses search" are different claims, and our trace coding should keep them apart.
- **Stopping.** We found no mechanistic account of when reasoning models stop and answer "impossible". What exists is behavioural: effort falling near collapse (Shojaee et al.), and T3's argument that outcome-reward RL gives no signal about what to answer when search is out of budget. (Self-conditioning, where models err more once their own errors are in context, concerns errors, not stopping; Sinha et al. 2025 [abstract].)
- **Why restricted readings might survive training (B4).** T3 argues that pretraining favours interpretive readings of everyday connectives (exclusive "or", "if" read as "iff", a closed world), while reinforcement learning on verified answers rewards literal readings only where the rewarded tasks use them; for Qwen3, those tasks are mostly mathematics and code (T3 §3.3). This is an argument, not a finding. T2 adds that B4 members are no shorter as programs than unit propagation, so on its account B4 weight could come only from training data that endorse the restricted reading (§10).

### H.7 Human analogues

LLMs learn from human text, so human heuristics are a natural prior. The fit is uneven.

- **Knapsack: close.** Twenty people solved eight knapsack instances and found the best value in 37.4% of attempts (Murawski & Bossaerts 2016 [read]). "In the first few steps of their attempts, participants were more likely to add items with the highest value-to-weight ratio." They then searched further; the authors conjecture a branch-and-bound-like search that "starts with the greedy algorithm but then searches for improvements". They rarely removed items added early: "participants were reluctant to re-consider incorrect items that were added early on, introducing path dependence in search." Difficulty tracked Sahni-k (how much brute force must be added to greedy to reach the optimum), not the size of a dynamic-programming table (not significant, with 8 instances). Greedy start, local repair, commitment to early choices: much like our knapsack picture of near-optimal packings, one-item swaps and a small pull towards greedy (report §4). Two differences: people searched "way beyond the point where marginal economic gain decreased to zero", and there was no single "representative heuristic".
- **Graph colouring: a different order.** About 100 people were each shown whole graphs, with as many colours as the chromatic number. Many converged on "color-greedy" or "neighbor-greedy" styles. "Most players gave preference to high-degree vertices"; on 37% of attempts the first vertex coloured had the highest degree (Dworkin & Kearns 2015 [read]). That is nearer largest-first or DSATUR than a listed order, and a picture has no listed order. We found no study of people colouring a graph given as a list.
- **TSP: not the simplest greedy rule.** People's drawn tours are close to optimal and rarely cross: 11 of 455 solutions in MacGregor & Ormerod 1996 had crossings (as summarised by MacGregor et al. 2000 and quoted by van Rooij et al. 2003 [read]). The debate is between convex-hull and crossing-avoidance accounts of how they do it. Near-optimal tours are not what the simplest greedy rule (nearest neighbour) typically gives, so seeing the whole problem, people do something better.
- **Deduction: ETR and mental models.** The psychology of reasoning explains human errors in deduction by a reasoner who considers only some of the possibilities. In ETR, alternatives raised by a premise are filtered as later premises arrive, and relevant ones are dropped too early (Koralus & Mascarenhas 2013; Koralus 2022; as summarised by Richardson et al. 2026 [read]). Mental-model theory (Johnson-Laird 1983) has reasoners work from initial models of the premises; the zoo's `MM` members use initial models under the "principle of truth", as the B4/C4 vertical specifies (§1.1), and Johnson-Laird & Savary (1999) describe the illusory inferences that follow. In the zoo both theories are restrictions (B4), whose errors are commissions such as illusory inferences; the B4/C4 vertical also treats ETR as an online update (C4). Both have been tested directly on LLMs (H.4.7).
- **Hardness.** Human accuracy on knapsack instances falls with their computational complexity (Murawski & Bossaerts 2016 [read]; slice E), the human counterpart of our hardness argument (§3).
- **Satisficing and stopping.**
  - People search options one at a time and stop at the first above a reservation level (Caplin, Dean & Martin 2011 [abstract]).
  - Chess experts who had found one solution said they were looking for a better one, but their eyes stayed on the first (Bilalić, McLeod & Gobet 2008 [abstract]).
  - The longer people work on a problem, the less confidence they require before stopping (Ackerman 2014, "diminishing criterion model" [abstract]).
  - People prune a branch of a decision tree once it shows a large loss, even when that is counterproductive (Huys et al. 2012 [abstract]).
- **Resource-rational analysis** treats such heuristics as good use of limited computation (Lieder & Griffiths 2020, read in slice E). Human planning was broadly consistent with the optimal strategy under computation costs, not with any single heuristic (Callaway et al. 2022 [abstract]). The LLM version of the question is whether first fit in the answer order is the cheapest adequate procedure for a next-token model, which T1 and T2 began to score.

### H.8 Counter-evidence

- **Reasoning models search and backtrack.**
  - R1's traces show tree search, unit propagation, backtracking and backjumping, and R1 "always attempts to solve all problems" (Hazra et al. 2025 [read]).
  - Pure RL produced "self-reflection, verification, and dynamic strategy adaptation" (DeepSeek-AI 2025 [abstract]).
  - Qwen-2.5-3B verifies and backtracks before any RL (Gandhi et al. 2025 [abstract]).
  - More search predicts more wins in four-in-a-row, including gpt-oss-120b at high against medium effort (Chen et al. 2026 [read]).
  - At moderate complexity, correct solutions appear only after incorrect ones have been explored (Shojaee et al. 2025 [read]).
- **Reasoning models solve what greedy fails.**
  - On EHOP-HARD (instances that EHOP's greedy baselines do not solve optimally: largest-first colouring, density-greedy knapsack, nearest-neighbour TSP), R1, prompted zero-shot on the textbook variants, is optimal on 98.0% of colouring instances (6–9 nodes), 48.7% of knapsack and 32.0% of TSP instances. Qwen3-32B in thinking mode: 62.0%, 23.3% and 14.0% (EHOP Table 3 [read]). The colouring instances were selected against degree-order greedy, not list order.
  - o3-mini (high) made no errors in 2,500 trials on Heyman & Zylberberg's 8-vertex Math frame [read]. That item set was not selected for greedy failure.
  - gpt-oss-20b at high effort is right on 799 of the 808 dev answers it finishes, though the items it finishes are the easier ones (report §8).
  - The fingerprint is not only a low-budget effect. It appears in gpt-oss at low effort, and at least as strongly in Qwen3's thinking mode, which spends a median of about 5,300–5,600 reasoning tokens, far below its cap: FF-LIST's colouring is 99 of 201 and 80 of 184 of Qwen3's wrong answers, against 64 of 237 and 40 of 256 for gpt-oss (report §3.3).
- **Errors that are not greedy.**
  - At fixed edge count (19 or 20 edges, 711 graphs), o1-mini's and R1's error rates were *lower* on graphs where randomized greedy colouring succeeds less often (lower "greedy score"). That is the opposite of a greedy-failure account, and the authors withdrew their earlier claim (Heyman & Zylberberg 2025b, App. A [read]). Do not cite their 2025a correlation as evidence of greedy behaviour (T3 §5).
  - Our SAT errors mostly match no listed procedure (report §7).
- **Not satisficing on easy problems.** Reasoning models "often identify correct solutions early but inefficiently continue exploring incorrect alternatives" (Shojaee et al. 2025 [read]). "Overthinking" spends large compute on simple problems (Chen et al. 2024b [abstract]). Later alternative solutions can even hurt (Jiang et al. 2026 [abstract]).
- **Order effects and commitment can be reduced by training.** Training with premise orders shuffled in ways that respect the proof's dependencies improves reasoning performance (He et al. 2025 [abstract]). Search can be taught (Shah et al. 2024; Gandhi et al. 2025). So order and commitment may be learned habits, not fixed by the architecture.
- **Planning ahead exists inside the forward pass** in some settings (Lindsey et al. 2025 via slice C; pre-caching growing with scale, Wu et al. 2024 [abstract]).
- **Human-like fallacies do not simply grow with capability.** The intuitive errors of earlier GPT models fade in stronger ones (Hagendorff et al. 2023 [slice B]). For Llama 2, the size effect on mental-model-like errors vanishes once accuracy is controlled (Eisape et al. 2024 [slice B]). Zero-shot CoT reduces conditional fallacies (Holliday et al. 2024 [T3 ✓]). Richardson et al.'s Elo result is a rank correlation of 0.360 across 38 models, and correlational (H.4.7). On our B4/C4 development items the reasoning runs barely erred (H.4.7).

### H.9 Methods for telling strategies apart

Our method borrows from decision research, where people's strategies are identified from their choices (slice B).

- **Outcome-based strategy classification.** Each candidate strategy predicts a vector of choices and has a constant error rate; strategies are compared by likelihood or Bayes factors (Bröder & Schiffer 2003 [slice B]). Later work notes that simple agreement ("accordance") rates are biased when strategies tie or predict guessing (slice B), which is one reason we state a chance level for every count and fit likelihoods (§6.2).
- **Several measures at once.** Decision times and confidence join the choices in one maximum-likelihood fit (Glöckner 2009 [slice B]). For LLMs, reasoning tokens and answer probabilities are the analogues.
- **One strategy or a mixture.** Each decision maker is classified by strategy and by stochastic specification: one strategy with low or high error, or a mixture of strategies, compared by normalised maximum likelihood (Davis-Stober & Brown 2011 [slice B]). Our mixture weights with an unexplained share are the same idea.
- **Choosing items.** Optimal experimental design searches for the items that best separate competing models (Myung & Pitt 2009 [slice B]). With deterministic heuristics, it reduces to choosing items where the candidates disagree, weighted by the current posterior.
- **Automated discovery.** AutoCog has LLM agents propose competing executable cognitive models, design experiments that best discriminate them, and revise; it recovered known decision strategies from simulated behaviour (Jagadish et al. 2026 [slice B]). As far as its abstract shows, it has not been applied to LLMs as subjects. A reviewer may ask why we did not use it.
- **Strategy identification for LLMs so far works mostly from traces or one cognitive model.** Mondorf & Plank (2024) coded traces against human strategies; Eisape et al. (2024) placed models in one cognitive model's parameter space; Bertolazzi et al. (2024) compared a few cognitive heuristics on syllogisms by error pattern (all [slice B]). Slice B found no application to LLMs of outcome-based classification with designed discriminating items and a chance baseline. Its search budget ran out, so it rated this absence as moderate-confidence.
- **Graded agreement.** AlgoTrace scores tours by exact match and by edit distance to the nearest-neighbour tour (Lippl et al. 2025 [read]), a model for near-miss matching.

### H.10 Novelty assessment

**Already known; cite it, do not claim it.**

- Non-reasoning LLMs give greedy-looking answers on NP-hard problems, by accuracy (GraphArena; EHOP) and by traces (Hazra et al.; Saparov & He).
- LLMs use premises in the listed order and fail when it is scrambled (Chen et al. 2024).
- Models commit early and rarely revise (Zhang et al. 2023; Kang et al. 2025).
- Reasoning models falsely call solvable instances impossible (Heyman & Zylberberg 2025b; Valmeekam et al. 2024) and stop early (Hazra et al.; Shojaee et al.; NPPC).
- A reasoning model opens with a named greedy construction and then edits it (AlgoTrace).
- People start knapsack greedily and keep their early choices (Murawski & Bossaerts 2016).
- LLM errors include the fallacies ETR predicts, and their share is reported to rise with capability (Koralus & Wang-Maścianica 2023; Richardson et al. 2026). Larger PaLM 2 models' errors look more like mental-model reasoning (Eisape et al. 2024).
- Human reasoning strategies have been identified in LLM traces (Mondorf & Plank 2024).

**New-looking, as far as our searches reach (H.11).**

0. Scoring many candidate heuristics on the same discriminating items, for LLMs. We found no paper that stores the exact output of several named heuristics per item and counts exact matches of LLMs' wrong answers against a chance level (H.4.10). Decision research scores several strategies on the same items for people, by likelihood (H.9). Slice B found no paper that builds a cross-domain zoo of executable heuristics and fits mixture weights to LLM answers; the closest were EHOP (two greedy baselines per problem), AlgoTrace (trace-derived primitives, not a predefined zoo) and Hazra et al. (trace coding).
1. Exact-match identification of first fit *in a specific vertex order*, against a random-order chance level and against rival greedy orders (degree, saturation, label), in reasoning models of two families (report §3). The nearest precedents are AlgoTrace (one model family, one procedure, nearest neighbour from city 0, compared with the base model) and Chen et al. 2026 (a fitted depth-one planner); neither has a chance level for other orders.
2. The order followed being the requested answer order, taken up in the reasoning before the answer is written (exploratory; report §3.4). In the answers this is clear only for gpt-oss-120b (14 against 0 of 80); the other models give 9 against 2, 4 against 3 and 4 against 4. The traces' first passes favour the answer order in all four. The training studies (Lee et al.; Shah et al.) give the mechanism a precedent, not the finding.
3. Give-ups separated from list-order greedy dead ends by controls where list-order greedy succeeds, with traces showing a stuck search or no attempt rather than a claimed proof (report §6). This is partly anticipated: Heyman & Zylberberg's Appendix A found the dissociation with a randomized-greedy score, and their Appendix D.4 found gpt-oss-120b at low effort answering "no stable groupings" with little checking. Our design isolates list-order greedy and codes the routes to the answer.
4. Proposing greedy colouring, greedy packing and giving up as one account. This is a proposal, not a tested result, and the C E5 controls already count against its strong form.
5. ETR tested among rivals. The LLM tests of ETR we found tested it alone (H.4.7). Here ETR is one candidate among many, scored on the same items as matching, one-disjunct readings, mental models and the computer-science heuristics. So far this has produced no result: our reasoning runs barely erred on the B4/C4 items (H.4.7).

**Closest prior work, element by element** (from LITERATURE.md §2, rows that bear on the premise).

| Element of this paper | Closest prior work | What remains ours |
|---|---|---|
| "LLMs default to greedy" on NP-hard problems | GraphArena; EHOP; Hazra et al.; Saparov & He | Discriminating *between greedy variants*, item by item |
| Colouring, knapsack and TSP with greedy baselines and inverted rules | EHOP | Greedy-against-greedy items; mixture weights; signatures |
| Nearest neighbour on TSP | AlgoTrace | Not our showcase |
| Strategy identification for LLM deduction | Mondorf & Plank 2024; Eisape et al. 2024; Bertolazzi et al. 2024 | Answer-based likelihood classification with competitors |
| Human-likeness of LLM errors | Koralus & Wang-Maścianica 2023; Richardson et al. 2026; Hagendorff et al. 2023 | Competitors; allowing a non-monotone trend with capability |
| Beyond capacity, a heuristic | Ye et al. 2025 (graph connectivity) | NP-hard tasks; a frontier across a zoo |
| Mixtures of readable heuristic programs fitted to neural combinatorial-optimisation solvers | "EPB" (NeurIPS 2026, per slice D; no link captured, unverified) | LLMs; RASP-L length; a fixed, theory-driven zoo |
| Automated strategy discovery | AutoCog (Jagadish et al. 2026) | Adjacent; could become a competing engine |

**How to say it.**

- "We found no prior study that matches reasoning models' wrong colourings exactly to first fit in a given vertex order against a chance level (searches listed)", not "this is the first".
- Present the unified claim as a description that fits, not a mechanism: "the three findings are consistent with one constructive pass in the order of the answer, little revision of committed choices, and a cheap stopping rule that answers with a default". Then say plainly that the stopping rule is not "list-order greedy failed" (C E5 controls); a failed pass in another order is not ruled out.
- Credit the pre-data priors. The C vertical's modal prediction (greedy first pass in listing order, then verification, then local repair) matches the C E2 answers; its FF-3-LIST-ABORT member failed on C E5. T3's expectation that reasoning would repair greedy drafts on problems this small failed; its stopping rule fits, though whether these graphs are above its budget line is unclear (report §9).
- Keep the scope explicit: gpt-oss at low effort and Qwen3 in thinking mode. Prior work finds high-effort reasoning models backtracking. Our high-effort gpt-oss data are consistent with that (errors mostly vanish where it finishes; report §8), but its traces have not been coded for backtracking.
- Credit Richardson et al. 2026 for the single-theory ETR result, present ETR here as one candidate among many, and say what our data do and do not yet show about it.

### H.11 Search log and limits

**Report G's searches.** Web searches and page fetches on 2 December 2026, plus arXiv and ACL Anthology pages. Every "we found no paper that …" taken from G rests on these queries, not on a systematic review.

| Topic | Queries (abridged) |
|---|---|
| Unified pattern | "LLM reasoning greedy commit without backtracking give up declare unsolvable single pass"; "myopic OR greedy planning failures LLM lookahead backtracking reasoning models premature commitment"; "LLM combinatorial problems constructive heuristic one-pass construction no backtracking errors match greedy algorithm output" |
| Satisficing | "large reasoning models satisficing first feasible solution stop search NP-hard"; "satisficing large language models reasoning behaviour accept first acceptable answer" |
| False impossibility, stopping | "reasoning models falsely claim no solution unsatisfiable impossible solvable puzzle analysis 2025"; "LLM premature termination gives up reasoning trace stopping rule early exit no solution exists puzzle benchmark 2025 2026" |
| Procedure matching | "LLM graph coloring first-fit greedy order of vertices errors analysis"; "LLM knapsack greedy value-to-weight ratio analysis of model answers"; "LLM traveling salesman zero-shot tours nearest neighbor heuristic comparison"; "reasoning models graph coloring traces strategy greedy backtracking 2026" |
| Order | "premise order effect reasoning models o1 DeepSeek-R1 order sensitivity 2025"; "LLM structured output field order answer before reasoning"; "Order Doesn't Matter, But Reasoning Does" |
| Humans | "Murawski Bossaerts knapsack greedy"; "human performance graph coloring strategies individuals"; "individual participants solving graph coloring puzzles strategies sequential order"; "MacGregor Ormerod convex hull nearest neighbour"; and title searches for Caplin et al., Bilalić et al., Ackerman, Callaway et al., Huys et al. |

**Slices A–F (13 November 2026).** Six research agents, each told to cite only papers it found by search or fetch. Each ran out of web-search budget before finishing: near the end for A and C, after about 45 searches for B, and partway through for D–F, by their own method notes. Slice B stopped searching after about 45 searches; its thinnest areas are 2026 work on biases in reasoning models, and strategy classification or optimal design applied to LLMs, so its absences there are moderate-confidence.

**This appendix (2 December 2026).** Richardson et al. 2026 was read from its arXiv abstract page and the HTML full text of v3 (20 March 2026) for the ETR summary, the Elo correlation and the authors' description of it as correlational, the correctness result, the reversal result, the absence of rival theories, the thinking budget, the translation layer and the Elo snapshot. The arXiv abstract page lists no venue, but the v3 PDF is headed "Published as a conference paper at ICLR 2026" (LITERATURE.md §5 and slice B also found a proceedings listing). The fact-check of the same day re-read the v3 PDF for these points and for the robustness checks against training compute and HELM (H.4.7). T3 and slice B cite the paper as 2025, the year of arXiv v1; we cite it by its venue year.

**Not read, or blocked.** MacGregor & Ormerod 1996 (publisher page blocked; used through van Rooij et al. 2003). MacGregor & Chu 2011, a review (blocked; not used). Callaway et al. 2022, Caplin et al. 2011, Bilalić et al. 2008, Ackerman 2014 and Huys et al. 2012 (abstract-level summaries only). Lindsey et al. 2025 (through slice C). Koralus & Mascarenhas 2013 and Koralus 2022 (not read here; ETR is described through Richardson et al. 2026).

**Leads not checked.** Khemlani & Johnson-Laird's 2012 meta-analysis of theories of syllogistic reasoning, which slice B recalled as comparing 12 theories on the same data: a cognitive-science precedent for testing many candidates at once, if it holds. "EPB" (NeurIPS 2026; slice D gave no link).

**Corrections to earlier repo notes, found on the way** (from report G).

- T3 §5.8 says AlgoTrace's "especially when > 8 cities" was not found. It is in App. D, in the caption of Fig. 10.
- Gandhi et al. 2025 is "Published as a conference paper at COLM 2025" per the header of its arXiv v2 PDF; T3 lists it as arXiv only.
- EHOP's one-shot CoT demonstration is labelled "DEMO GREEDY CoT" in its prompt table; slice B does not mention this.
- Slice B's summary of EHOP-HARD covers the non-reasoning models. EHOP's reasoning-model table (Table 3) shows R1 optimal on 98.0% of hard colouring instances.

### H.12 References

Links are arXiv abstract pages unless stated. Marks as in H.1. The main text's citations are listed here too. Author names are given as the repo's sources record them, so some entries lack initials.

- Ackerman, R. (2014). The diminishing criterion model for metacognitive regulation of time investment. *JEP: General* 143(3), 1349–1368. [abstract]
- Bachmann, G., & Nagarajan, V. (2024). The pitfalls of next-token prediction. ICML 2024. https://arxiv.org/abs/2403.06963 [abstract]
- Bertolazzi, Gatt & Bernardi (2024). A systematic analysis of LLMs as soft reasoners: The case of syllogistic inferences. EMNLP 2024. https://arxiv.org/abs/2406.11341 [slice B]
- Beyer, H., & Reed, C. (2025). Lexical recall or logical reasoning: Probing the limits of reasoning abilities in large language models. ACL 2025. https://aclanthology.org/2025.acl-long.664/ [read, relevant passage]
- Bilalić, M., McLeod, P., & Gobet, F. (2008). Why good thoughts block better ones: The mechanism of the pernicious Einstellung (set) effect. *Cognition* 108, 652–661. [abstract]
- Bröder & Schiffer (2003). Bayesian strategy assessment in multi-attribute decision making. *Journal of Behavioral Decision Making* 16(3), 193–213. [slice B]
- Callaway, F., van Opheusden, B., Gul, S., Das, P., Krueger, P. M., Griffiths, T. L., & Lieder, F. (2022). Rational use of cognitive resources in human planning. *Nature Human Behaviour* 6, 1112–1125. [abstract]
- Caplin, A., Dean, M., & Martin, D. (2011). Search and satisficing. *American Economic Review* 101(7), 2899–2922. [abstract]
- Chen, S., Li, J.-A., Cakir, S., Akcali, S., Lee, K., & Mattar, M. G. (2026). Extracting search trees from LLM reasoning traces reveals myopic planning. NeurIPS 2026. https://arxiv.org/abs/2605.06840 [read]
- Chen, X., Chi, R. A., Wang, X., & Zhou, D. (2024). Premise order matters in reasoning with large language models. ICML 2024. https://arxiv.org/abs/2402.08939 [read]
- Chen, X., Xu, J., Liang, T., He, Z., et al. (2024b). Do NOT think that much for 2+3=? On the overthinking of o1-like LLMs. https://arxiv.org/abs/2412.21187 [abstract]
- Csordás, Manning & Potts (2025). Do language models use their depth efficiently? NeurIPS 2025. https://arxiv.org/abs/2505.13898 [slice C]
- Datta, A., Zhao, Z., Verma, B., Mamidi, R., Marreddy, M., & Mehler, A. (2026). Large language models decide early and explain later. https://arxiv.org/abs/2604.22266 [abstract]
- Davis-Stober & Brown (2011). A shift in strategy or "error"? Strategy classification over multiple stochastic specifications. *Judgment and Decision Making* 6(8), 800–813. [slice B]
- DeepSeek-AI (2025). DeepSeek-R1 incentivizes reasoning in LLMs through reinforcement learning. *Nature* 645, 633–638. https://arxiv.org/abs/2501.12948 [abstract]
- Duchnowski, A., Pavlick, E., & Koller, A. (2025). A knapsack by any other name: Presentation impacts LLM performance on NP-hard problems (EHOP). Findings of EMNLP 2025. https://arxiv.org/abs/2502.13776 [read]
- Dworkin, L., & Kearns, M. (2015). From "in" to "over": Behavioral experiments on whole-network computation. *Proc. AAAI Conference on Human Computation and Crowdsourcing (HCOMP)* 3, 52–61. https://www.cis.upenn.edu/~mkearns/papers/WholeNetwork.pdf [read]
- Dziri, N., et al. (2023). Faith and fate: Limits of transformers on compositionality. NeurIPS 2023. https://arxiv.org/abs/2305.18654 [abstract; the dynamic-programming claim is T3 ✓]
- Eisape, Tessler, Dasgupta, Sha, van Steenkiste & Linzen (2024). A systematic comparison of syllogistic reasoning in humans and language models. NAACL 2024. https://arxiv.org/abs/2311.00445 [slice B]
- Feng, Zhang, Gu, Ye, He & Wang (2023). Towards revealing the mystery behind chain of thought: A theoretical perspective. NeurIPS 2023. https://arxiv.org/abs/2305.15408 [slice A]
- Feng & Steinhardt (2024). How do language models bind entities in context? ICLR 2024. https://arxiv.org/abs/2310.17191 [slice C]
- Gandhi, K., Lee, D., Grand, G., Liu, M., Cheng, W., Sharma, A., & Goodman, N. D. (2024). Stream of Search (SoS): Learning to search in language. https://arxiv.org/abs/2404.03683 [T3 ✓]
- Gandhi, K., Chakravarthy, A., Singh, A., Lile, N., & Goodman, N. D. (2025). Cognitive behaviors that enable self-improving reasoners, or, four habits of highly effective STaRs. COLM 2025. https://arxiv.org/abs/2503.01307 [abstract]
- Glöckner (2009). Investigating intuitive and deliberate processes statistically: The multiple-measure maximum likelihood strategy classification method. *Judgment and Decision Making* 4(3), 186–199. [slice B]
- Hagendorff, Fabi & Kosinski (2023). Human-like intuitive behavior and reasoning biases emerged in large language models but disappeared in ChatGPT. *Nature Computational Science* 3, 833–838. [slice B]
- Hazra, R., Venturato, G., Zuidberg Dos Martires, P., & De Raedt, L. (2025). Have large language models learned to reason? A characterization via 3-SAT phase transition. arXiv preprint (v1 marked "Preprint. Under review."); slice B lists COLM 2025, not re-verified. https://arxiv.org/abs/2504.03930 [read]
- He, Q., et al. (2025). Order doesn't matter, but reasoning does: Training LLMs with order-centric augmentation. EMNLP 2025. https://arxiv.org/abs/2502.19907 [abstract]
- Heyman, A., & Zylberberg, J. (2025a). Evaluating the systematic reasoning abilities of large language models through graph coloring. https://arxiv.org/abs/2502.07087 [abstract]
- Heyman, A., & Zylberberg, J. (2025b). Reasoning large language model errors arise from hallucinating critical problem features. https://arxiv.org/abs/2505.12151 (v3) [read]
- Holliday, W. H., Mandelkern, M., & Zhang, C. E. (2024). Conditional and modal reasoning in large language models. EMNLP 2024, 3800–3821. [T3 ✓]
- Huang, J., Chen, X., Mishra, S., et al. (2024). Large language models cannot self-correct reasoning yet. ICLR 2024. https://arxiv.org/abs/2310.01798 [abstract]
- Huys, Q. J. M., Eshel, N., O'Nions, E., Sheridan, L., Dayan, P., & Roiser, J. P. (2012). Bonsai trees in your head: How the Pavlovian system sculpts goal-directed choices by pruning decision trees. *PLoS Computational Biology* 8(3), e1002410. [abstract]
- Jagadish, Strittmatter, …, Schulz, Daw, Chandramouli & Griffiths (2026). Closing the loop to discover psychological theories with an automated cognitive scientist (AutoCog). https://arxiv.org/abs/2606.26448 [slice B]
- Jiang, K., Dong, H., Kang, Z., Zhu, Z., & Song, G. (2026). FoE: Forest of errors makes the first solution the best in large reasoning models. https://arxiv.org/abs/2604.02967 [abstract]
- Johnson-Laird, P. N. (1983). *Mental Models.* Cambridge UP / Harvard UP. [cited from HEURISTIC_TAXONOMY.md; not read here]
- Johnson-Laird, P. N., & Savary, F. (1999). Illusory inferences: A novel class of erroneous deductions. *Cognition* 71(3), 191–229. [cited from HEURISTIC_TAXONOMY.md; not read here]
- Kambhampati, S., et al. (2024). Position: LLMs can't plan, but can help planning in LLM-Modulo frameworks. ICML 2024. https://arxiv.org/abs/2402.01817 [abstract]
- Kang, L., Deng, Y., Xiao, Y., Mo, Z., Lee, W. S., & Bing, L. (2025). First try matters: Revisiting the role of reflection in reasoning models. https://arxiv.org/abs/2510.08308 [abstract]
- Koralus, P. (2022). *Reason and Inquiry: The Erotetic Theory.* Oxford UP (online December 2022, print 2023). https://doi.org/10.1093/oso/9780198823766.001.0001 [cited from HEURISTIC_TAXONOMY.md; not read here]
- Koralus, P., & Mascarenhas, S. (2013). The erotetic theory of reasoning. *Philosophical Perspectives* 27(1), 312–365. https://doi.org/10.1111/phpe.12029 [cited from HEURISTIC_TAXONOMY.md; not read here]
- Koralus, P., & Wang-Maścianica, V. (2023). Humans in humans out: On GPT converging toward common sense in both success and failure. https://arxiv.org/abs/2303.17276 [slice B]
- Krishnamurthy, A., Harris, K., Foster, D. J., Zhang, C., & Slivkins, A. (2024). Can large language models explore in-context? NeurIPS 2024. https://arxiv.org/abs/2403.15371 [abstract]
- Kumar, V., Kanishka, & Mandora, B. (2026). Structure tax: How structured output affects LLMs performance. AACL 2026. https://aclanthology.org/2026.aacl-long.209.pdf [abstract]
- Lampinen, Dasgupta et al. (2024). Language models show human-like content effects on reasoning tasks. *PNAS Nexus* 3(7), pgae233 (the arXiv record lists Dasgupta first). https://arxiv.org/abs/2207.07051 [slice B]
- Lawsen, A. (2025). Comment on The Illusion of Thinking. https://arxiv.org/abs/2506.09250 [abstract]
- Lee, N., Sreenivasan, K., Lee, J. D., Lee, K., & Papailiopoulos, D. (2023). Teaching arithmetic to small transformers. https://arxiv.org/abs/2307.03381 [read, relevant passages]
- Lehnert, L., et al. (2024). Beyond A\*: Better planning with transformers via search dynamics bootstrapping (Searchformer). https://arxiv.org/abs/2402.14083 [T3 ✓]
- Lieder, F., & Griffiths, T. L. (2020). Resource-rational analysis. *Behavioral and Brain Sciences* 43, e1. [read in slice E]
- Lin, B. Y., et al. (2025). ZebraLogic: On the scaling limits of LLMs for logical reasoning. ICML 2025. https://arxiv.org/abs/2502.01100 [T3 ✓]
- Lindsey, J., et al. (2025). On the biology of a large language model. Transformer Circuits Thread. [abstract, via slice C]
- Lippl, S., McGee, T., Lopez, K., Pan, Z., Zhang, P., Ziadi, S., Eberle, O., & Momennejad, I. (2025). AlgoTrace: Algorithmic primitives and compositional geometry of reasoning in language models. https://arxiv.org/abs/2510.15987 [read, §4 and App. D]
- Lu, J., Xu, Z., & Kankanhalli, M. (2025). Reasoning LLMs are wandering solution explorers. https://arxiv.org/abs/2505.20296 [read, relevant sections]
- MacGregor, J. N., & Ormerod, T. C. (1996). Human performance on the traveling salesman problem. *Perception & Psychophysics* 58, 527–539. [not read; via van Rooij et al. 2003]
- MacGregor, J. N., Ormerod, T. C., & Chronicle, E. P. (2000). A model of human performance on the traveling salesperson problem. *Memory & Cognition* 28(7), 1183–1190. https://doi.org/10.3758/BF03211819 [not read; its summary is quoted via van Rooij et al. 2003; entry from HEURISTIC_TAXONOMY.md]
- Macmillan-Scott & Musolesi (2024). (Ir)rationality and cognitive biases in large language models. *Royal Society Open Science* 11(6). https://arxiv.org/abs/2402.09193 [slice B]
- McCoy, Yao, Friedman, Hardy & Griffiths (2024a). Embers of autoregression show how large language models are shaped by the problem they are trained to solve. *PNAS* 121(41), e2322420121. https://arxiv.org/abs/2309.13638 [slice B]
- McCoy et al. (2024b). When a language model is optimized for reasoning, does it still show embers of autoregression? An analysis of OpenAI o1. https://arxiv.org/abs/2410.01792 [slice B]
- Mondorf & Plank (2024). Comparing inferential strategies of humans and large language models in deductive reasoning. ACL 2024. https://arxiv.org/abs/2402.14856 [slice B]
- Murawski, C., & Bossaerts, P. (2016). How humans solve complex problems: The case of the knapsack problem. *Scientific Reports* 6, 34851. https://pmc.ncbi.nlm.nih.gov/articles/PMC5054396/ [read]
- Myung & Pitt (2009). Optimal experimental design for model discrimination. *Psychological Review* 116(3), 499–518. https://doi.org/10.1037/a0016104 [slice B]
- Nikankin, Y., Reusch, A., Mueller, A., & Belinkov, Y. (2025). Arithmetic without algorithms: Language models solve math with a bag of heuristics. ICLR 2025. https://arxiv.org/abs/2410.21272 [abstract]
- Qin, T., Alvarez-Melis, D., Jelassi, S., & Malach, E. (2025). To backtrack or not to backtrack: When sequential search limits model reasoning. COLM 2025. https://arxiv.org/abs/2504.07052 [abstract]
- Richardson, A. K. (2025). Many common problems are NP-hard. *Mechanistic Mind* (blog). https://mechanisticmind.substack.com/p/many-common-problems-are-np-hard [slice E]
- Richardson, A. K., Kearns, R. O., Moss, S., Wang-Maścianica, V., & Koralus, P. (2026). Theory-grounded evaluation of human-like fallacy patterns in LLM reasoning. ICLR 2026. https://arxiv.org/abs/2506.11128 (v1 June 2025; v3 March 2026; v1 was titled "Stronger language models produce more human-like errors", per slice B) [read, v3]
- Saparov, A., & He, H. (2023). Language models are greedy reasoners: A systematic formal analysis of chain-of-thought. ICLR 2023. https://arxiv.org/abs/2210.01240 [read]
- Saparov, Pawar, Pimpalgaonkar, Joshi, Pang, Padmakumar, Kazemi, Kim & He (2025). Transformers struggle to learn to search. ICLR 2025. https://arxiv.org/abs/2412.04703 [slice C]
- Schmied, T., Bornschein, J., Grau-Moya, J., Wulfmeier, M., & Pascanu, R. (2025). LLMs are greedy agents: Effects of RL fine-tuning on decision-making abilities. https://arxiv.org/abs/2504.16078 [abstract]
- Shah, K., Dikkala, N., Wang, X., & Panigrahy, R. (2024). Causal language modeling can elicit search and reasoning capabilities on logic puzzles. NeurIPS 2024. https://arxiv.org/abs/2409.10502 [read]
- Shojaee, P., Mirzadeh, I., Alizadeh, K., Horton, M., Bengio, S., & Farajtabar, M. (2025). The illusion of thinking: Understanding the strengths and limitations of reasoning models via the lens of problem complexity. NeurIPS 2025. https://arxiv.org/abs/2506.06941 [read]
- Sinha, A., Arun, A., Goel, S., Staab, S., & Geiping, J. (2025). The illusion of diminishing returns: Measuring long horizon execution in LLMs. ICLR 2026. https://arxiv.org/abs/2509.09677 [abstract; T3 ✓]
- Stechly, K., Marquez, M., & Kambhampati, S. (2023). GPT-4 doesn't know it's wrong: An analysis of iterative prompting for reasoning problems. https://arxiv.org/abs/2310.12397 [read]
- Tang, J., Zhang, Q., Li, Y., Chen, N., & Li, J. (2025). GraphArena: Evaluating and exploring large language models on graph computation. ICLR 2025. https://arxiv.org/abs/2407.00379 [read, relevant parts]
- Valmeekam, K., Stechly, K., & Kambhampati, S. (2024). LLMs still can't plan; can LRMs? A preliminary evaluation of OpenAI's o1 on PlanBench. https://arxiv.org/abs/2409.13373 [read]
- van Rooij, I., Stege, U., & Schactman, A. (2003). Convex hull and tour crossings in the Euclidean traveling salesperson problem: Implications for human performance studies. *Memory & Cognition* 31(2), 215–220. [read]
- Verma (2026). Solver-hard is not model-hard: A hardness-controlled diagnostic for LLM constraint reasoning. https://arxiv.org/abs/2607.17047 [slice A]
- Wang, H., et al. (2026). Formalize, don't optimize: The heuristic trap in LLM-generated combinatorial solvers. https://arxiv.org/abs/2605.12421 [abstract]
- Wang, X. (2026). More thinking, more bias: Length-driven position bias in reasoning models. https://arxiv.org/abs/2605.06672 [abstract]
- Wang, Y., Liu, Q., Xu, J., Liang, T., Chen, X., He, Z., et al. (2025). Thoughts are all over the place: On the underthinking of o1-like LLMs. https://arxiv.org/abs/2501.18585 [read, relevant sections]
- Wang, Z., Wu, F., Wang, H., Tang, X., Li, B., Yin, Z., et al. (2026). Why reasoning fails to plan: A planning-centric analysis of long-horizon decision making in LLM agents. https://arxiv.org/abs/2601.22311 [read, abstract and introduction]
- Wu, W., Morris, J. X., & Levine, L. (2024). Do language models plan ahead for future tokens? COLM 2024. https://arxiv.org/abs/2404.00859 [abstract]
- Wu, X., Wang, Y., Jegelka, S., & Jadbabaie, A. (2025). On the emergence of position bias in transformers. ICML 2025. https://arxiv.org/abs/2502.01951 [T3 ✓]
- Wu et al. (2024). Reasoning or reciting? Exploring the capabilities and limitations of language models through counterfactual tasks. NAACL 2024. https://arxiv.org/abs/2307.02477 [slice B]
- Yang, C., Wang, R., Jiang, J., et al. (2025). Nondeterministic polynomial-time problem challenge: An ever-scaling reasoning benchmark for LLMs (NPPC). TMLR (02/2026). https://arxiv.org/abs/2504.11239 [read, failure analyses]
- Yang, J., et al. (2026). SMTrap: Cost-effective DoS attacks against large reasoning models via SMT conflict guidance. https://arxiv.org/abs/2608.18921 [T3 ✓]
- Yang, Gribovskaya, Kassner, Geva & Riedel (2024). Do large language models latently perform multi-hop reasoning? ACL 2024. https://aclanthology.org/2024.acl-long.550 [slice C]
- Yao, S., Yu, D., Zhao, J., Shafran, I., Griffiths, T. L., Cao, Y., & Narasimhan, K. (2023). Tree of thoughts: Deliberate problem solving with large language models. NeurIPS 2023. https://arxiv.org/abs/2305.10601 [abstract]
- Ye, T., Xu, Z., Li, Y., & Allen-Zhu, Z. (2024). Physics of language models: Part 2.2, How to learn from mistakes on grade-school math problems. https://arxiv.org/abs/2408.16293 [read, relevant passages]
- Ye, Fu, Jia & Sharan (2025, revised 2026). Transformers provably learn algorithmic solutions for graph connectivity, but only with the right data. https://arxiv.org/abs/2510.19753 [abstract; slice C]
- Zhang, H., Li, L. H., Meng, T., Chang, K.-W., & Van den Broeck, G. (2023). On the paradox of learning to reason from data. IJCAI 2023. https://arxiv.org/abs/2205.11502 [slice B]
- Zhang, M., Press, O., Merrill, W., Liu, A., & Smith, N. A. (2023). How language model hallucinations can snowball. https://arxiv.org/abs/2305.13534 [abstract]
- Zhang, Chen & Chen (2026). Satisfiability solving with LLMs: A matched-pair evaluation of reasoning capability. FSE 2026. https://arxiv.org/abs/2605.28602 [slice A]
