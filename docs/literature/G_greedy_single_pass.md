> Research-agent report written 2026-12-02 for Andrew's question about the evidence report ([../reports/2026-12-02-heuristics-evidence/report.pdf](../reports/2026-12-02-heuristics-evidence/report.pdf)). It extends [../LITERATURE.md](../LITERATURE.md), slices [A](A_hardness_compute.md)–[F](F_heuristic_classes.md) and [../theory/T3_llm_precedent.md](../theory/T3_llm_precedent.md) on one question, and does not repeat them. A fresh agent fact-checked the draft against the sources; see the last section.

# G. One greedy pass, then stop? Prior work on a single mechanism behind first fit, greedy packing and giving up

**Andrew's hypothesis (2 December 2026):** "First fit in listed order, greedy packing, giving up when can't find — all of those seem like manifestations of the same underlying thing! Not surprising, but good to have evidence for. … look for papers that claim to find something like this."

**The reading tested here.** The model builds a solution in one greedy pass, piece by piece, in a fixed order (the input order or the output order). It commits to each piece and does not go back. It accepts the first adequate result. When the pass fails, it stops and reports failure or impossibility instead of searching on. This is one candidate for "the same underlying thing", not the only one.

**Marks and terms.**

- **[read]**: we read the paper's full text for the passages cited (not necessarily every appendix). **[abstract]**: we read only the abstract, or an abstract-level summary (a search result or a repo note). Treat details marked [abstract] as leads.
- Absences are written as "we found no paper that …". The search terms are in §8. None of the searches was systematic.
- **Evidence types:** *accuracy* (scores only); *error analysis* (wrong answers sorted into kinds); *procedure matching* (wrong answers compared with a named procedure's output); *traces* (reading the written reasoning); *mechanistic* (model internals); *theory*.
- **Terms.** *First fit*: take the vertices in some order and give each the smallest colour its coloured neighbours lack, never going back. *DSATUR*: at each step colour the vertex whose neighbours already use the most colours. *Backtracking*: undoing an earlier choice when a later one fails. *Satisficing*: stopping at the first option that is good enough. *Reasoning model*: a model trained to write a long chain of thought (CoT) before answering. *Chance level*: the matches expected if the model did something else plausible. Our findings are cited by section of the evidence report ("report §3").

## 0. Bottom line

- **We found no paper that claims the whole pattern**, in LLMs or in people. Several pair two or three parts. Chen et al. 2024: models apply rules in the listed order, and scrambling the order raises false "cannot be proved" answers. Hazra et al. 2025: GPT-4o searches greedily without backtracking; one example shows a model calling a formula unsatisfiable "due to its complexity"; R1 backtracks but stops early. Wang et al. 2026: step-by-step reasoning is a greedy policy with hard-to-undo early commitments. The closest statements of the full account are the project's own pre-data notes: the C vertical's FF-3-LIST-ABORT member ("no colour left", stop, answer IMPOSSIBLE) and T3's composite.
- **Each part has precedent, mostly in non-reasoning models and mostly from accuracy or trace reading.** We found two studies that compare reasoning models' outputs with a named greedy or myopic procedure: AlgoTrace (Phi-4-Reasoning often opens TSP with exactly the nearest-neighbour tour from city 0, then edits it) and Chen et al. 2026 (four-in-a-row moves are fitted best by a depth-one planner). Neither tests a listed-order procedure against a chance level.
- **Mechanisms with some support:** commitment once a token is written; the writing order becoming the solving order; training data that show finished solutions rather than corrections; lookahead that is written but not used.
- **Best human analogue: knapsack.** People start with the best value-per-weight items, improve, and rarely remove early items (Murawski & Bossaerts 2016). People colouring a drawn graph start from high-degree vertices instead.
- **Counter-evidence is strong for reasoning models at full effort.** R1 backtracks on 3-SAT, and is optimal on 98% of EHOP's small colouring instances that largest-first greedy colouring gets wrong. At fixed edge count, o1-mini and R1 err *less* on graphs where randomized greedy colouring succeeds less often. Many of R1's false "uncolourable" answers follow hallucinated edges: in one frame, 33 of 39 would be right if the hallucinated edges existed.
- **Our own C E5 controls already count against the strong form.** Give-ups do not wait for the greedy pass to fail: controls where it succeeds draw them too (report §6). What survives is a looser account: one constructive pass in the order of the answer, little revision of committed choices, and a cheap stopping rule that answers with a default.
- **Novelty:** the parts are known separately. New-looking: exact matching of wrong colourings to first fit *in a given order* against a chance level, in reasoning models of two families; the order being the answer order, taken up in the reasoning (clear in one model); and give-ups separated from greedy dead ends by controls. Treating the three as one account is a proposal, not yet a tested result. Say "we found no prior study that …", not "first".

## 1. The papers at a glance

Codes for our findings: **FF** first fit in the listed order (report §3); **ORD** the construction follows the answer order (exploratory, report §3.4); **KN** greedy packing (report §4); **GU** giving up on solvable problems (report §6); **all** the unified reading.

| Paper | Claim | Models / tasks | Evidence | Bears on | Mark |
|---|---|---|---|---|---|
| Saparov & He 2023 | With several valid next steps, models sometimes take a wrong one, and the longer they stray the less often they return | InstructGPT, GPT-3; PrOntoQA proofs | Error analysis of parsed CoT | FF (commitment) | read |
| Chen et al. 2024 | Best accuracy when premises follow proof order; rules used in listed order; scrambling raises false "cannot be proved" | GPT-4-turbo, GPT-3.5-turbo, PaLM 2-L, Gemini 1.0 Pro; deduction, R-GSM | Accuracy; error categories | ORD, GU, all | read |
| Hazra et al. 2025 | GPT-4o: greedy search without backtracking; R1: backtracking search that stops early; an example of a "lazy" UNSAT answer | GPT-4o, Claude 3.7, Gemini 2.0 Flash, DeepSeek-V3, R1 and others; random 3-SAT | Accuracy; trace annotation | FF, GU | read |
| EHOP (Duchnowski et al. 2025) | Non-reasoning LLMs "primarily follow a greedy strategy"; R1 is optimal on 98% of colouring instances that largest-first greedy gets wrong | GPT-4o, Llama 3.1 70B, R1, Qwen3-32B; colouring, knapsack, TSP | Accuracy vs greedy baselines | FF, KN | read |
| GraphArena (Tang et al. 2025) | On NP-complete tasks LLMs "typically default to greedy algorithms", sometimes better approximations | 10 LLMs; 6 NP-complete graph tasks | Accuracy; win/tie/lose vs baselines | FF | read |
| AlgoTrace (Lippl et al. 2025) | Phi-4-Reasoning often opens TSP with the nearest-neighbour tour from city 0, then edits it | Phi-4, Phi-4-Reasoning, Qwen3-8B and others; TSP, 3-SAT, AIME, graph navigation | Early tours matched to the NN tour (exact, edit distance); activations; steering | FF, ORD | read |
| Heyman & Zylberberg 2025b | Reasoning models' errors on 8-vertex 4-colouring are mostly false "uncolourable", many after hallucinated edges | o1-mini, o3-mini, R1, Claude 3.7, Gemini 2.5 Pro, Grok 3 Mini | Error types; trace reading | GU (counter) | read |
| Stechly et al. 2023 | GPT-4 rarely colours correctly; its self-critique makes it worse | GPT-4; planar graph colouring | Accuracy; feedback analysis | FF (no repair) | read |
| Valmeekam et al. 2024 | o1-preview sometimes calls solvable problems impossible; for earlier LLMs such rates were "generally 0%" | o1-preview; Blocksworld variants | Answer categories | GU | read |
| Shojaee et al. 2025 | Effort falls near collapse; fixation on early wrong answers when hard; overthinking when easy | o3-mini, R1, R1-Distill-Qwen-32B, Claude 3.7 (thinking); 4 puzzles | Accuracy; tokens; traces | GU; counter | read |
| Wang et al. 2025 (underthinking) | Wrong answers switch between thoughts too often | QwQ-32B-Preview, R1; AIME, MATH500, GPQA | Trace segmentation | GU (nuance) | read |
| Chen et al. 2026 (myopic planning) | LLMs write deep lookahead but choose moves by a depth-one evaluation | 14 model runs with full traces, mostly reasoning models, e.g. R1, Qwen3-235B, gpt-oss-120b; four-in-a-row | Traces → search trees; model fits; pruning | FF (myopic step) | read |
| Wang et al. 2026 (reasoning ≠ planning) | Step-wise reasoning is a greedy policy whose early commitments are amplified | LLaMA-8B, GPT-4o agents; KGQA, ALFWorld | Task success; trap rates; theory | all (no GU) | read |
| NPPC (Yang et al. 2025) | After failed tries R1 returns "a placeholder or an educated guess"; QwQ-32B abandons systematic reasoning | R1, Claude 3.7, QwQ-32B and others; 25 NP-complete problems | Accuracy; failure cases | GU | read |
| Lu et al. 2025 | Reasoning models "wander": invalid steps, revisits, explorations that stop early | Several reasoning models; counting, permutations, 24 game | Trace case studies | GU | read |
| Kang et al. 2025 | Reflections after a first answer rarely change it | 8 reasoning models; 5 maths sets | Trace analysis | FF (keeps first pass) | abstract |
| Zhang et al. 2023 | Models commit in the first token, then justify errors they can recognise alone | ChatGPT, GPT-4; primality, senators, flight connectivity | Error analysis | all (commitment) | abstract |
| Shah et al. 2024 | A transformer trained on Sudoku in fixed cell order fails; in solver order (easiest cell next) it succeeds | Small transformer from scratch; Sudoku, Zebra | Accuracy; probes | ORD (mechanism) | read |
| Lee et al. 2023 | Writing a sum's digits least-significant first makes addition much easier to learn | Small transformers; arithmetic | Accuracy | ORD (mechanism) | read |
| Ye et al. 2024 | Models trained on error-free solutions often "know" they erred but cannot retry; retry data help | GPT-2-style; synthetic maths | Probes; training | FF (mechanism) | read |
| Bachmann & Nagarajan 2024 | Next-token training can fail to learn tasks that need lookahead | Transformer, Mamba; path-star graphs | Theory; toy experiments | mechanism | abstract |
| Gandhi et al. 2025 | Backtracking and verification exist in some base models and are what RL amplifies | Qwen-2.5-3B, Llama-3.2-3B; Countdown | Trace coding; training | counter | abstract |
| Murawski & Bossaerts 2016 | People start knapsack greedily, improve, and rarely remove early items | 20 people; 8 knapsack instances | Behaviour | KN, all (human) | read |
| Dworkin & Kearns 2015 | People colouring a whole graph favour high-degree vertices | ~100 people; ~30 graphs | Behaviour | FF (contrast) | read |
| MacGregor & Ormerod 1996 (via van Rooij et al. 2003) | People's drawn TSP tours are near-optimal and rarely cross | People; drawn TSPs | Behaviour | contrast | read (van Rooij) |
| Caplin, Dean & Martin 2011 | People search options in sequence and stop at the first above a reservation level | People; choice-process experiments | Behaviour | satisficing (human) | abstract |

## 2. (a) Papers that claim the unified pattern

We found no paper that claims all four parts together: one pass in a fixed order, commitment, accepting the first adequate result, and reporting failure when the pass fails (searches in §8). The nearest claims, closest first:

- **Chen et al. 2024, "Premise Order Matters" [read].** In their error analysis, "LLMs are inclined to use the rules in the sequential order as they present in the problem, so when the next rule in the problem is not yet applicable, LLMs might still hallucinate facts to complete the proof step." False refutations ("the LLM wrongly claims that the conclusion can not be proved") rise when premises are shuffled. For GPT-3.5-turbo they go from 24.5% of problems in proof order to 54.5% at Kendall τ = 0.5 (12 relevant rules, no distractors; τ measures agreement with proof order, 1 = identical). The authors say the order effect "can be attributed to the auto-regressive model design or the reasoning bias learned from the training corpus". This joins order, little recovery and a false "it can't be done", in non-reasoning models on deduction. Two limits: fact hallucination, not refutation, is "typically the most common error pattern" (the pass more often carries on with invented facts than reports failure), and false refutations stay at 2% or below for PaLM 2-L. The authors do not call it one mechanism, and do not test whether a false refutation follows a failed pass.
- **Hazra et al. 2025 [read].** One paper holds three observations. GPT-4o "performs a greedy search without backtracking". When asked for an assignment, LLMs "might simplistically conclude that the problem is unsatisfiable due to its complexity"; their Box 4 shows an unnamed model calling the problem infeasible by hand and returning the empty dictionary that the prompt reserves for UNSAT. R1, which does backtrack, "often terminates prematurely without fully exploring the search tree". The greedy claim rests on annotated example traces, not counts, and the "lazy" answer on one example; in the decision version of the task, the non-R1 models err the other way, struggling "to correctly classify unsatisfiable instances" (their Fig. 13).
- **Wang et al. 2026, "Why Reasoning Fails to Plan" [read].** "Step-wise reasoning induces a form of step-wise greedy policy", and "locally optimal choices … lead to early myopic commitments that are systematically amplified over time and difficult to recover from". This joins greedy steps and commitment. It concerns agents (LLaMA-8B and GPT-4o on knowledge-graph question answering and ALFWorld), not NP-hard construction, and says nothing about giving up.
- **Claims without measurement.** Tree of Thoughts motivates its method by saying LMs "are still confined to token-level, left-to-right decision-making processes during inference", so they "can fall short in tasks that require exploration, strategic lookahead, or where initial decisions play a pivotal role" (Yao et al. 2023 [abstract]). Kambhampati et al. 2024 argue that "auto-regressive LLMs cannot, by themselves, do planning or self-verification" [abstract].
- **The project's own priors (frozen at the tag `priors-frozen-2026-11-17`).** The C vertical lists the strong form as a member, FF-3-LIST-ABORT: on graphs where list-order greedy gets stuck it "Reaches v\*, 'no colour left', stops with no revision" and answers IMPOSSIBLE, while controls get a valid colouring. Its modal prediction for reasoning models is "a greedy first pass in listing order, then verification, then local repair". T3 (§3.2–3.3) predicted "greedy proposal → check → backtrack or patch" below the budget line, and above it "search, stop at a self-chosen effort, then answer with the current candidate or a default", which "predicts false impossibility". These are the closest statements of the unified account that we found, and they are ours. C E5 tested FF-3-LIST-ABORT and did not support it as the main source of give-ups (report §6).

## 3. (b) Evidence for each part

### 3.1 Greedy or myopic step choice

- **Non-reasoning LLMs on NP-hard problems.** GraphArena [read] says that on its six NP-complete graph tasks "these models typically default to greedy algorithms, though they sometimes utilize more effective approximation techniques". The support shown is each model's win/tie/lose record against random, greedy and approximation baselines (GPT-4o in the main text, all ten models in an appendix table). EHOP [read] builds EHOP-HARD from instances its greedy baselines do not solve optimally. Accuracy falls there, "giving further evidence to the interpretation that they primarily follow a greedy strategy". Both are accuracy-level. EHOP's colouring baseline orders vertices by degree, and its "weak" baseline uses a random order; neither uses the listed order. EHOP's prompt table also labels the one-shot CoT demonstration "DEMO GREEDY CoT" (the text is not printed), so one-shot CoT answers may have been pushed towards greedy.
- **Deduction.** InstructGPT "almost always performs a walk in this graph" of valid proof steps. At a fork it "will select the incorrect direction with some frequency and is then not able to return to the correct path" (Saparov & He 2023 [read]). It does sometimes return, but "the more time the model spends outside the correct proof path, the less likely it becomes to return". Prompting with depth-first-search traces did not help: valid-proof accuracy 0.55 against 0.545 (100 five-hop examples). The title says "greedy"; the text describes a walk that seldom recovers.
- **Reasoning models.** Phi-4-Reasoning "tends to begin with the NN solution starting at city 0 and iteratively edit the path", far more often than base Phi-4, "especially when >8 cities are present" (AlgoTrace, App. D [read]). The measure is whether one of the first five tours a response generates is exactly a nearest-neighbour tour, plus edit distance; the comparison is with the base model, not with a chance level. In four-in-a-row, the 14 model runs whose full reasoning traces were available (mostly reasoning models, such as R1, Qwen3-235B and gpt-oss-120b at two effort levels) write search trees whose average maximum depth is 1.00–3.48 moves ahead, against 4–6 inferred for people. Yet a depth-one ("myopic") model predicts their moves best: on turns where it and the full-tree model disagree, it alone is right 1,236 times against 512. In the three models tested, deleting the paragraphs about the chosen move changes the move in 32–60% of turns; deleting the largest unchosen branch changes it in at most 1.2% (Chen et al. 2026 [read]).
- **Agents.** "LLMs are Greedy Agents" names greediness as a failure mode in bandits and tic-tac-toe (Schmied et al. 2025 [abstract]). GPT-3.5, GPT-4 and Llama 2 "do not robustly engage in exploration without substantial interventions" in bandits (Krishnamurthy et al. 2024 [abstract]).

### 3.2 Order dependence

- **Input order.** "Permuting the premise order can cause a performance drop of over 30%". On reordered maths problems (R-GSM), errors are "primarily due to the LLMs blindly using numbers in the sequential order of their appearances in the problem" (Chen et al. 2024 [read]; non-reasoning models only).
- **Reasoning models.** We found no study of premise or constraint order in large reasoning models. The nearest:
  - in multiple-choice questions, position bias grows with the length of the reasoning in 12 of 13 reasoning configurations (Wang 2026 [abstract]);
  - AlgoTrace's models "frequently used city 0 as the initial node" [read];
  - hallucinated edges concentrate on the highest-numbered vertices, e.g. (6, 7) in the Math frame and on the alphabetically last names in the Friends frame, although the graphs were "generated in a completely vertex-symmetric manner" (Heyman & Zylberberg 2025b [read]). The authors suggest "weaknesses in how they represent numbers or orderings, with higher-indexed entities becoming more easily conflated". Our alternative conjecture: these are the last vertices a sequential pass reaches.
- **Output order (ORD).** We found no paper showing that a pretrained LLM organises its reasoning in the order in which the answer must be written. Two training studies show why the writing order matters to a next-token learner:
  - Writing a sum's most significant digit first "requires the model to evaluate the most significant digit … first, which depends globally on all the digits"; writing it in reverse makes addition much easier to learn (Lee et al. 2023 [read]).
  - A transformer trained to fill Sudoku cells in a fixed top-left-to-bottom-right order solves 7.2% of test puzzles completely (random order: about 1%). Trained in a solver's order, easiest cell next, it solves 87.18%, or 94.21% with beam search of width 5 (Shah et al. 2024 [read]).

  In both, the model computes in the order it writes, and a fixed writing order on a constraint problem is a greedy trap. A related result on structured outputs (JSON, XML): answer-first field order causes "steep drops" in accuracy, "particularly in smaller models", while reasoning-first order matches free-form answers ("Structure Tax", Kumar et al. 2026 [abstract]).

### 3.3 Commitment and little backtracking

- **Commitment in the first token.** ChatGPT and GPT-4 "commit to an answer within the first token (Yes/No) over 95% of the time", then justify wrong answers with claims that, shown alone, they recognise as wrong 67% and 87% of the time (Zhang et al. 2023, "snowballing" [abstract]).
- **No repair without outside help.** Intrinsic self-correction does not help reasoning and can hurt (Huang et al. 2024 [abstract]). On 100 planar graphs, GPT-4 alone colours 16% correctly; with its own critiques fed back, 1 of 100; with a sound external verifier, "nearly 40%". In the 40 instances where the generator produced an optimal colouring during the loop, the GPT-4 verifier never noticed, and in 39 it invented a conflict (Stechly et al. 2023 [read]).
- **Reasoning models keep their first answer.** In eight reasoning models on five maths sets, reflections after a first answer "are predominantly confirmatory and rarely alter the model's initial answer" (Kang et al. 2025 [abstract]). In Qwen3-4B, forced intermediate answers change in only 32% of queries (Datta et al. 2026 [abstract]). Our gpt-oss traces at low effort fit this: the answer equals the first pass in 401 of 427 (120b) and 337 of 404 (20b) C E2 traces whose first pass is complete (report §3.4).
- **Fixation when hard.** Beyond a complexity threshold, reasoning models "fixate on early incorrect attempts" (Shojaee et al. 2025 [read]).
- **Not simply "no backtracking".** Reasoning models do backtrack (R1 in Hazra et al. [read]; DeepSeek-AI 2025 [abstract]). Underthinking is the opposite failure: wrong answers use 225% more tokens and switch thoughts 418% more often than right ones, on average (Wang et al. 2025 [read]). So in reasoning models "commitment" would have to mean keeping early *partial choices* across revisions. Our Qwen3 traces are consistent with that, though it has not been coded directly: they revise often, yet 87 of 99 (14B) and 75 of 80 (32B) answers equal to FF-LIST's come from traces that revise or restart (report §3.4).

### 3.4 Satisficing: taking the first adequate answer

- We found no paper that tests whether LLMs stop at the first *valid* solution of an optimisation problem instead of seeking a better one. Our C E2 errors fit that pattern: 174 of Qwen3-32B's 184 wrong answers in thinking mode are valid colourings with too many colours (report §3.3). But the traces have not been coded for whether the model tried fewer colours.
- Partial precedents: confirmatory reflection (Kang et al. 2025 [abstract]); Claude 3.7 Sonnet "derives a final answer with approximation calculation and claims that the answer is verified as correct" (NPPC [read]); GraphArena's "suboptimal" category, feasible but not optimal [read].
- Against: "overthinking" (§6).

### 3.5 Premature stopping and false impossibility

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
- **What none of these tests directly.** None asks whether the false "impossible" follows a *failed greedy pass*. Heyman & Zylberberg's Appendix A comes closest: errors were not more frequent where randomized greedy colouring fails (§6). Our C E5 controls answer it for our models: mostly not (report §6). Our traces show "impossible" after a stuck search or no attempt. Structural claims such as a K4 appear in 14 of 950 traces, counting arguments in 4. Heyman & Zylberberg instead find hallucinated edges behind many false answers. The two are not exclusive, and the item sets differ.

### 3.6 Heuristics instead of algorithms; LLM answers against classical heuristics

- Inside one forward pass, arithmetic is done by "a bag of heuristics" (Nikankin et al. 2025 [abstract]), and compositional tasks are reduced to "linearized subgraph matching" (Dziri et al. 2023 [abstract]). Slices C and D cover this.
- LLM answers have been compared with classical heuristics by accuracy (EHOP; GraphArena), by exact and edit-distance matches to one heuristic's output (AlgoTrace), and by a randomized-greedy difficulty score (Heyman & Zylberberg 2025a, b). When asked to write fast solvers, LLMs "may replace complete search with local approximations" (Wang et al. 2026, "heuristic trap" [abstract]).
- We found no paper that, like this project, stores the exact output of several named heuristics per item and counts exact matches of wrong answers against a chance level. LITERATURE.md (2026-11-13) reached the same conclusion; nothing found since changes it.

## 4. (c) Why: mechanistic and theoretical accounts

- **Writing commits.** A token cannot be revised once written. If the answer comes first, the reasoning can only justify it (snowballing, Zhang et al. 2023; answer-first schemas, Kumar et al. 2026). This explains commitment, not greed.
- **The writing order becomes the solving order.** A next-token model computes in the order it writes (Lee et al. 2023; Shah et al. 2024; reversed outputs and index hints in slice D). When the format fixes that order, building the answer in it is greedy in that order. This is the most direct account of ORD, and of FF-LIST on C E2, where the listed order is also the answer order. It predicts that an answer format giving a solver's order (most constrained vertex first) should move answers towards DSATUR.
- **Training data show finished solutions, not search.** "People are unlikely to write an erroneous sentence followed by immediate correction in internet articles." Models trained on error-free solutions often "already know" they have erred (a probe detects it) but cannot retry, and training on errors followed by corrections helps (Ye et al. 2024 [read]). Training on search traces teaches search (Stream of Search and Searchformer, per T3), and training on a solver's step order teaches Sudoku (Shah et al. 2024). The behaviours RL amplifies must already be present in the base model (Gandhi et al. 2025 [abstract]), and models that backtrack gain more from RL than models that do not (Qin et al. 2025 [abstract]). This predicts weaker commitment in models whose training contained search, with a domain-specific mix.
- **Next-token training can fail to learn lookahead.** On a path-finding task, teacher-forced training (always predicting the next token of a correct answer) lets later tokens be fitted by a "Clever Hans" shortcut and leaves the planning tokens unlearnt. Transformer and Mamba both fail (Bachmann & Nagarajan 2024 [abstract]). This is a training failure, distinct from errors snowballing at inference.
- **Bounded computation per token.** Each token gets a fixed amount of computation. A first-fit step looks only at the current vertex's coloured neighbours; a DSATUR step compares every uncoloured vertex (T1; report §9). The complexity results in slice A say which procedures are cheap, not which a model uses. Work on planning inside the forward pass points both ways. In natural-language models the evidence favours "breadcrumbs" (features useful for the current token happen to help later ones) over "pre-caching" (features computed only for later use), though pre-caching grows with scale (Wu, Morris & Levine 2024 [abstract]). Claude 3.5 Haiku plans rhymes ahead (Lindsey et al. 2025, via slice C [abstract]).
- **Lookahead written but not used.** Reasoning models write deep lookahead, but value from deep nodes does not reach the decision (Chen et al. 2026 [read]). "The trace looks like search" and "the decision uses search" are different claims, and our trace coding should keep them apart.
- **Stopping.** We found no mechanistic account of when reasoning models stop and answer "impossible". What exists is behavioural: effort falling near collapse (Shojaee et al.), and T3's argument that outcome-reward RL gives no signal about what to answer when search is out of budget. (Self-conditioning, where models err more once their own errors are in context, concerns errors, not stopping; Sinha et al. 2025 [abstract].)

## 5. (d) Human analogues

LLMs learn from human text, so human heuristics are a natural prior. The fit is uneven.

- **Knapsack: close.** Twenty people solved eight knapsack instances and found the best value in 37.4% of attempts (Murawski & Bossaerts 2016 [read]). "In the first few steps of their attempts, participants were more likely to add items with the highest value-to-weight ratio." They then searched further; the authors conjecture a branch-and-bound-like search that "starts with the greedy algorithm but then searches for improvements". They rarely removed items added early: "participants were reluctant to re-consider incorrect items that were added early on, introducing path dependence in search." Difficulty tracked Sahni-k (how much brute force must be added to greedy to reach the optimum), not the size of a dynamic-programming table (not significant, with 8 instances). Greedy start, local repair, commitment to early choices: much like our knapsack picture of near-optimal packings, one-item swaps and a small pull towards greedy (report §4). Two differences: people searched "way beyond the point where marginal economic gain decreased to zero", and there was no single "representative heuristic".
- **Graph colouring: a different order.** About 100 people were each shown whole graphs, with as many colours as the chromatic number. Many converged on "color-greedy" or "neighbor-greedy" styles. "Most players gave preference to high-degree vertices"; on 37% of attempts the first vertex coloured had the highest degree (Dworkin & Kearns 2015 [read]). That is nearer largest-first or DSATUR than a listed order, and a picture has no listed order. We found no study of people colouring a graph given as a list.
- **TSP: not the simplest greedy rule.** People's drawn tours are close to optimal and rarely cross: 11 of 455 solutions in MacGregor & Ormerod 1996 had crossings (as summarised by MacGregor et al. 2000 and quoted by van Rooij et al. 2003 [read]). The debate is between convex-hull and crossing-avoidance accounts of how they do it. Near-optimal tours are not what the simplest greedy rule (nearest neighbour) typically gives, so seeing the whole problem, people do something better.
- **Satisficing and stopping.**
  - People search options one at a time and stop at the first above a reservation level (Caplin, Dean & Martin 2011 [abstract]).
  - Chess experts who had found one solution said they were looking for a better one, but their eyes stayed on the first (Bilalić, McLeod & Gobet 2008 [abstract]).
  - The longer people work on a problem, the less confidence they require before stopping (Ackerman 2014, "diminishing criterion model" [abstract]).
  - People prune a branch of a decision tree once it shows a large loss, even when that is counterproductive (Huys et al. 2012 [abstract]).
- **Resource-rational analysis** treats such heuristics as good use of limited computation (Lieder & Griffiths 2020, read in slice E). Human planning was broadly consistent with the optimal strategy under computation costs, not with any single heuristic (Callaway et al. 2022 [abstract]). The LLM version of the question is whether first fit in the answer order is the cheapest adequate procedure for a next-token model, which T1 and T2 began to score.

## 6. (e) Counter-evidence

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
  - At fixed edge count (19 or 20 edges, 711 graphs), o1-mini's and R1's error rates were *lower* on graphs where randomized greedy colouring succeeds less often (lower "greedy score"). That is the opposite of a greedy-failure account, and the authors withdrew their earlier claim (Heyman & Zylberberg 2025b, App. A [read]).
  - Our SAT errors match no listed procedure (report §7).
- **Not satisficing on easy problems.** Reasoning models "often identify correct solutions early but inefficiently continue exploring incorrect alternatives" (Shojaee et al. 2025 [read]). "Overthinking" spends large compute on simple problems (Chen et al. 2024b [abstract]). Later alternative solutions can even hurt (Jiang et al. 2026 [abstract]).
- **Order effects and commitment can be reduced by training.** Training with premise orders shuffled in ways that respect the proof's dependencies improves reasoning performance (He et al. 2025 [abstract]). Search can be taught (Shah et al. 2024; Gandhi et al. 2025). So order and commitment may be learned habits, not fixed by the architecture.
- **Planning ahead exists inside the forward pass** in some settings (Lindsey et al. 2025 via slice C; pre-caching growing with scale, Wu et al. 2024 [abstract]).

## 7. Novelty assessment

**Already known; cite it, do not claim it.**

- Non-reasoning LLMs give greedy-looking answers on NP-hard problems, by accuracy (GraphArena; EHOP) and by traces (Hazra et al.; Saparov & He).
- LLMs use premises in the listed order and fail when it is scrambled (Chen et al. 2024).
- Models commit early and rarely revise (Zhang et al. 2023; Kang et al. 2025).
- Reasoning models falsely call solvable instances impossible (Heyman & Zylberberg 2025b; Valmeekam et al. 2024) and stop early (Hazra et al.; Shojaee et al.; NPPC).
- A reasoning model opens with a named greedy construction and then edits it (AlgoTrace).
- People start knapsack greedily and keep their early choices (Murawski & Bossaerts 2016).

**New-looking, as far as our searches reach (§8).**

1. Exact-match identification of first fit *in a specific vertex order*, against a random-order chance level and against rival greedy orders (degree, saturation, label), in reasoning models of two families (report §3). The nearest precedents are AlgoTrace (one model family, one procedure, nearest neighbour from city 0, compared with the base model) and Chen et al. 2026 (a fitted depth-one planner); neither has a chance level for other orders.
2. The order followed being the requested answer order, taken up in the reasoning before the answer is written (exploratory; report §3.4). In the answers this is clear only for gpt-oss-120b (14 against 0 of 80); the other models give 9 against 2, 4 against 3 and 4 against 4. The traces' first passes favour the answer order in all four. The training studies (Lee et al.; Shah et al.) give the mechanism a precedent, not the finding.
3. Give-ups separated from greedy dead ends by controls where the greedy pass succeeds, with traces showing a stuck search or no attempt rather than a claimed proof (report §6). This is partly anticipated: Heyman & Zylberberg's Appendix A found the dissociation with a randomized-greedy score, and their Appendix D.4 found gpt-oss-120b at low effort answering "no stable groupings" with little checking. Our design isolates list-order greedy and codes the routes to the answer.
4. Proposing greedy colouring, greedy packing and giving up as one account. This is a proposal, not a tested result, and the C E5 controls already count against its strong form.

**How to say it.**

- "We found no prior study that matches reasoning models' wrong colourings exactly to first fit in a given vertex order against a chance level (searches listed)", not "this is the first".
- Present the unified claim as a description that fits, not a mechanism: "the three findings are consistent with one constructive pass in the order of the answer, little revision of committed choices, and a cheap stopping rule that answers with a default". Then say plainly that the stopping rule is not "the greedy pass failed" (C E5 controls).
- Credit the pre-data priors. The C vertical's modal prediction (greedy first pass in listing order, then verification, then local repair) matches the C E2 answers; its FF-3-LIST-ABORT member failed on C E5. T3's expectation that reasoning would repair greedy drafts on problems this small failed; its stopping rule fits, though whether these graphs are above its budget line is unclear (report §9).
- Keep the scope explicit: gpt-oss at low effort and Qwen3 in thinking mode. Prior work finds high-effort reasoning models backtracking. Our high-effort gpt-oss data are consistent with that (errors mostly vanish where it finishes; report §8), but its traces have not been coded for backtracking.

## 8. Search log and limits

Web searches and page fetches on 2 December 2026, plus arXiv and ACL Anthology pages. Every "we found no paper that …" above rests on these queries, not on a systematic review.

| Topic | Queries (abridged) |
|---|---|
| Unified pattern | "LLM reasoning greedy commit without backtracking give up declare unsolvable single pass"; "myopic OR greedy planning failures LLM lookahead backtracking reasoning models premature commitment"; "LLM combinatorial problems constructive heuristic one-pass construction no backtracking errors match greedy algorithm output" |
| Satisficing | "large reasoning models satisficing first feasible solution stop search NP-hard"; "satisficing large language models reasoning behaviour accept first acceptable answer" |
| False impossibility, stopping | "reasoning models falsely claim no solution unsatisfiable impossible solvable puzzle analysis 2025"; "LLM premature termination gives up reasoning trace stopping rule early exit no solution exists puzzle benchmark 2025 2026" |
| Procedure matching | "LLM graph coloring first-fit greedy order of vertices errors analysis"; "LLM knapsack greedy value-to-weight ratio analysis of model answers"; "LLM traveling salesman zero-shot tours nearest neighbor heuristic comparison"; "reasoning models graph coloring traces strategy greedy backtracking 2026" |
| Order | "premise order effect reasoning models o1 DeepSeek-R1 order sensitivity 2025"; "LLM structured output field order answer before reasoning"; "Order Doesn't Matter, But Reasoning Does" |
| Humans | "Murawski Bossaerts knapsack greedy"; "human performance graph coloring strategies individuals"; "individual participants solving graph coloring puzzles strategies sequential order"; "MacGregor Ormerod convex hull nearest neighbour"; and title searches for Caplin et al., Bilalić et al., Ackerman, Callaway et al., Huys et al. |

**Not read, or blocked.** MacGregor & Ormerod 1996 (publisher page blocked; used through van Rooij et al. 2003). MacGregor & Chu 2011, a review (blocked; not used). Callaway et al. 2022, Caplin et al. 2011, Bilalić et al. 2008, Ackerman 2014 and Huys et al. 2012 (abstract-level summaries only). Lindsey et al. 2025 (through slice C).

**Corrections to earlier repo notes, found on the way.**

- T3 §5.8 says AlgoTrace's "especially when > 8 cities" was not found. It is in App. D, in the caption of Fig. 10.
- Gandhi et al. 2025 is "Published as a conference paper at COLM 2025" per the header of its arXiv v2 PDF; T3 lists it as arXiv only.
- EHOP's one-shot CoT demonstration is labelled "DEMO GREEDY CoT" in its prompt table; slice B does not mention this.
- Slice B's summary of EHOP-HARD covers the non-reasoning models. EHOP's reasoning-model table (Table 3) shows R1 optimal on 98.0% of hard colouring instances.

## References

Links are arXiv abstract pages unless stated. Marks as above.

- Ackerman, R. (2014). The diminishing criterion model for metacognitive regulation of time investment. *JEP: General* 143(3), 1349–1368. [abstract]
- Bachmann, G., & Nagarajan, V. (2024). The pitfalls of next-token prediction. ICML 2024. https://arxiv.org/abs/2403.06963 [abstract]
- Beyer, H., & Reed, C. (2025). Lexical recall or logical reasoning: Probing the limits of reasoning abilities in large language models. ACL 2025. https://aclanthology.org/2025.acl-long.664/ [read, relevant passage]
- Bilalić, M., McLeod, P., & Gobet, F. (2008). Why good thoughts block better ones: The mechanism of the pernicious Einstellung (set) effect. *Cognition* 108, 652–661. [abstract]
- Callaway, F., van Opheusden, B., Gul, S., Das, P., Krueger, P. M., Griffiths, T. L., & Lieder, F. (2022). Rational use of cognitive resources in human planning. *Nature Human Behaviour* 6, 1112–1125. [abstract]
- Caplin, A., Dean, M., & Martin, D. (2011). Search and satisficing. *American Economic Review* 101(7), 2899–2922. [abstract]
- Chen, S., Li, J.-A., Cakir, S., Akcali, S., Lee, K., & Mattar, M. G. (2026). Extracting search trees from LLM reasoning traces reveals myopic planning. NeurIPS 2026. https://arxiv.org/abs/2605.06840 [read]
- Chen, X., Chi, R. A., Wang, X., & Zhou, D. (2024). Premise order matters in reasoning with large language models. ICML 2024. https://arxiv.org/abs/2402.08939 [read]
- Chen, X., Xu, J., Liang, T., He, Z., et al. (2024b). Do NOT think that much for 2+3=? On the overthinking of o1-like LLMs. https://arxiv.org/abs/2412.21187 [abstract]
- Datta, A., Zhao, Z., Verma, B., Mamidi, R., Marreddy, M., & Mehler, A. (2026). Large language models decide early and explain later. https://arxiv.org/abs/2604.22266 [abstract]
- DeepSeek-AI (2025). DeepSeek-R1 incentivizes reasoning in LLMs through reinforcement learning. *Nature* 645, 633–638. https://arxiv.org/abs/2501.12948 [abstract]
- Duchnowski, A., Pavlick, E., & Koller, A. (2025). A knapsack by any other name: Presentation impacts LLM performance on NP-hard problems (EHOP). Findings of EMNLP 2025. https://arxiv.org/abs/2502.13776 [read]
- Dworkin, L., & Kearns, M. (2015). From "in" to "over": Behavioral experiments on whole-network computation. *Proc. AAAI Conference on Human Computation and Crowdsourcing (HCOMP)* 3, 52–61. https://www.cis.upenn.edu/~mkearns/papers/WholeNetwork.pdf [read]
- Dziri, N., et al. (2023). Faith and fate: Limits of transformers on compositionality. NeurIPS 2023. https://arxiv.org/abs/2305.18654 [abstract]
- Gandhi, K., Chakravarthy, A., Singh, A., Lile, N., & Goodman, N. D. (2025). Cognitive behaviors that enable self-improving reasoners, or, four habits of highly effective STaRs. COLM 2025. https://arxiv.org/abs/2503.01307 [abstract]
- Hazra, R., Venturato, G., Zuidberg Dos Martires, P., & De Raedt, L. (2025). Have large language models learned to reason? A characterization via 3-SAT phase transition. arXiv preprint (v1 marked "Preprint. Under review."); slice B lists COLM 2025, not re-verified. https://arxiv.org/abs/2504.03930 [read]
- He, Q., et al. (2025). Order doesn't matter, but reasoning does: Training LLMs with order-centric augmentation. EMNLP 2025. https://arxiv.org/abs/2502.19907 [abstract]
- Heyman, A., & Zylberberg, J. (2025a). Evaluating the systematic reasoning abilities of large language models through graph coloring. https://arxiv.org/abs/2502.07087 [abstract]
- Heyman, A., & Zylberberg, J. (2025b). Reasoning large language model errors arise from hallucinating critical problem features. https://arxiv.org/abs/2505.12151 (v3) [read]
- Huang, J., Chen, X., Mishra, S., et al. (2024). Large language models cannot self-correct reasoning yet. ICLR 2024. https://arxiv.org/abs/2310.01798 [abstract]
- Huys, Q. J. M., Eshel, N., O'Nions, E., Sheridan, L., Dayan, P., & Roiser, J. P. (2012). Bonsai trees in your head: How the Pavlovian system sculpts goal-directed choices by pruning decision trees. *PLoS Computational Biology* 8(3), e1002410. [abstract]
- Jiang, K., Dong, H., Kang, Z., Zhu, Z., & Song, G. (2026). FoE: Forest of errors makes the first solution the best in large reasoning models. https://arxiv.org/abs/2604.02967 [abstract]
- Kambhampati, S., et al. (2024). Position: LLMs can't plan, but can help planning in LLM-Modulo frameworks. ICML 2024. https://arxiv.org/abs/2402.01817 [abstract]
- Kang, L., Deng, Y., Xiao, Y., Mo, Z., Lee, W. S., & Bing, L. (2025). First try matters: Revisiting the role of reflection in reasoning models. https://arxiv.org/abs/2510.08308 [abstract]
- Krishnamurthy, A., Harris, K., Foster, D. J., Zhang, C., & Slivkins, A. (2024). Can large language models explore in-context? NeurIPS 2024. https://arxiv.org/abs/2403.15371 [abstract]
- Kumar, V., Kanishka, & Mandora, B. (2026). Structure tax: How structured output affects LLMs performance. AACL 2026. https://aclanthology.org/2026.aacl-long.209.pdf [abstract]
- Lawsen, A. (2025). Comment on The Illusion of Thinking. https://arxiv.org/abs/2506.09250 [abstract]
- Lee, N., Sreenivasan, K., Lee, J. D., Lee, K., & Papailiopoulos, D. (2023). Teaching arithmetic to small transformers. https://arxiv.org/abs/2307.03381 [read, relevant passages]
- Lieder, F., & Griffiths, T. L. (2020). Resource-rational analysis. *Behavioral and Brain Sciences* 43, e1. [read in slice E]
- Lindsey, J., et al. (2025). On the biology of a large language model. Transformer Circuits Thread. [abstract, via slice C]
- Lippl, S., McGee, T., Lopez, K., Pan, Z., Zhang, P., Ziadi, S., Eberle, O., & Momennejad, I. (2025). AlgoTrace: Algorithmic primitives and compositional geometry of reasoning in language models. https://arxiv.org/abs/2510.15987 [read, §4 and App. D]
- Lu, J., Xu, Z., & Kankanhalli, M. (2025). Reasoning LLMs are wandering solution explorers. https://arxiv.org/abs/2505.20296 [read, relevant sections]
- MacGregor, J. N., & Ormerod, T. C. (1996). Human performance on the traveling salesman problem. *Perception & Psychophysics* 58, 527–539. [not read; via van Rooij et al. 2003]
- Murawski, C., & Bossaerts, P. (2016). How humans solve complex problems: The case of the knapsack problem. *Scientific Reports* 6, 34851. https://pmc.ncbi.nlm.nih.gov/articles/PMC5054396/ [read]
- Nikankin, Y., Reusch, A., Mueller, A., & Belinkov, Y. (2025). Arithmetic without algorithms: Language models solve math with a bag of heuristics. ICLR 2025. https://arxiv.org/abs/2410.21272 [abstract]
- Qin, T., Alvarez-Melis, D., Jelassi, S., & Malach, E. (2025). To backtrack or not to backtrack: When sequential search limits model reasoning. COLM 2025. https://arxiv.org/abs/2504.07052 [abstract]
- Saparov, A., & He, H. (2023). Language models are greedy reasoners: A systematic formal analysis of chain-of-thought. ICLR 2023. https://arxiv.org/abs/2210.01240 [read]
- Schmied, T., Bornschein, J., Grau-Moya, J., Wulfmeier, M., & Pascanu, R. (2025). LLMs are greedy agents: Effects of RL fine-tuning on decision-making abilities. https://arxiv.org/abs/2504.16078 [abstract]
- Shah, K., Dikkala, N., Wang, X., & Panigrahy, R. (2024). Causal language modeling can elicit search and reasoning capabilities on logic puzzles. NeurIPS 2024. https://arxiv.org/abs/2409.10502 [read]
- Shojaee, P., Mirzadeh, I., Alizadeh, K., Horton, M., Bengio, S., & Farajtabar, M. (2025). The illusion of thinking: Understanding the strengths and limitations of reasoning models via the lens of problem complexity. NeurIPS 2025. https://arxiv.org/abs/2506.06941 [read]
- Sinha, A., Arun, A., Goel, S., Staab, S., & Geiping, J. (2025). The illusion of diminishing returns: Measuring long horizon execution in LLMs. ICLR 2026. https://arxiv.org/abs/2509.09677 [abstract]
- Stechly, K., Marquez, M., & Kambhampati, S. (2023). GPT-4 doesn't know it's wrong: An analysis of iterative prompting for reasoning problems. https://arxiv.org/abs/2310.12397 [read]
- Tang, J., Zhang, Q., Li, Y., Chen, N., & Li, J. (2025). GraphArena: Evaluating and exploring large language models on graph computation. ICLR 2025. https://arxiv.org/abs/2407.00379 [read, relevant parts]
- Valmeekam, K., Stechly, K., & Kambhampati, S. (2024). LLMs still can't plan; can LRMs? A preliminary evaluation of OpenAI's o1 on PlanBench. https://arxiv.org/abs/2409.13373 [read]
- van Rooij, I., Stege, U., & Schactman, A. (2003). Convex hull and tour crossings in the Euclidean traveling salesperson problem: Implications for human performance studies. *Memory & Cognition* 31(2), 215–220. [read]
- Wang, H., et al. (2026). Formalize, don't optimize: The heuristic trap in LLM-generated combinatorial solvers. https://arxiv.org/abs/2605.12421 [abstract]
- Wang, X. (2026). More thinking, more bias: Length-driven position bias in reasoning models. https://arxiv.org/abs/2605.06672 [abstract]
- Wang, Y., Liu, Q., Xu, J., Liang, T., Chen, X., He, Z., et al. (2025). Thoughts are all over the place: On the underthinking of o1-like LLMs. https://arxiv.org/abs/2501.18585 [read, relevant sections]
- Wang, Z., Wu, F., Wang, H., Tang, X., Li, B., Yin, Z., et al. (2026). Why reasoning fails to plan: A planning-centric analysis of long-horizon decision making in LLM agents. https://arxiv.org/abs/2601.22311 [read, abstract and introduction]
- Wu, W., Morris, J. X., & Levine, L. (2024). Do language models plan ahead for future tokens? COLM 2024. https://arxiv.org/abs/2404.00859 [abstract]
- Yang, C., Wang, R., Jiang, J., et al. (2025). Nondeterministic polynomial-time problem challenge: An ever-scaling reasoning benchmark for LLMs (NPPC). TMLR (02/2026). https://arxiv.org/abs/2504.11239 [read, failure analyses]
- Yao, S., Yu, D., Zhao, J., Shafran, I., Griffiths, T. L., Cao, Y., & Narasimhan, K. (2023). Tree of thoughts: Deliberate problem solving with large language models. NeurIPS 2023. https://arxiv.org/abs/2305.10601 [abstract]
- Ye, T., Xu, Z., Li, Y., & Allen-Zhu, Z. (2024). Physics of language models: Part 2.2, How to learn from mistakes on grade-school math problems. https://arxiv.org/abs/2408.16293 [read, relevant passages]
- Zhang, M., Press, O., Merrill, W., Liu, A., & Smith, N. A. (2023). How language model hallucinations can snowball. https://arxiv.org/abs/2305.13534 [abstract]

## Fact-check

A fresh agent, given the draft and the source texts but not the author's conclusions, checked every attributed claim, number and quote on 2 December 2026. It found **8 must-fix errors**, 18 should-fix points and 15 nits. All must-fix errors and should-fix points were corrected, and most nits. The must-fix errors were:

1. Our own results misstated: the first-fit fingerprint was said to be strongest in gpt-oss at low effort; it is at least as strong in Qwen3's thinking mode.
2. AlgoTrace's measure described as edit distance; its main measure is an exact match of early tours to the nearest-neighbour tour.
3. AlgoTrace called the only study matching a reasoning model's outputs to a named procedure; Chen et al. 2026 also fits a named (depth-one) planner.
4. NPPC listed as comparing LLMs with classical heuristics (it compares models only), and NPHardEval cited in the same breath without being checked. Both were dropped from that sentence.
5. Beyer & Reed's models listed as reasoning models, with the wrong denominator (it is 50 sampled wrong answers per model).
6. The bottom line implied edge-hallucination data for o1-mini, which the paper did not collect.
7. "GPT-4's colourings are mostly invalid, and greedy colourings are always valid" offered as counter-evidence; under Stechly et al.'s three-colour limit a stuck greedy pass is invalid too.
8. A spliced quotation from Lu et al. 2025.

Most of them overstated a claim.
