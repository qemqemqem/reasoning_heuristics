# Status

*Current state of the work as of 2026-12-04. Update this file when a stage finishes or a decision is made.*

## Summary

The design work, generators for every designed eval (2026-12-02), the identification engine, the first model runs and a pre-registered rerun on fresh items (2026-12-03) are done. **Preliminary results are in: [results page](results/2026-11-18-results.html)** **Overview of how the project fits together (2026-11-30): [report PDF](reports/2026-11-30-overview/report.pdf).** **What the first evidence says about how language models reason (2026-12-01, preliminary): [report PDF](reports/2026-12-02-heuristics-evidence/report.pdf).** (dev split, one sample per item, not pre-registered). **The pre-registered rerun (2026-12-03): [results report PDF](reports/2026-12-04-rerun-results/report.pdf).** On 1,780 fresh items, two samples each, gpt-oss confirms 7 of the 8 predictions and leaves H2b inconclusive; with the Qwen3-14B replication, H1, H2a, H2c, H4 and H5b hold in both families ([below](#what-the-pre-registered-rerun-says-2026-12-03)). By the ledger $39.50 of the API budget is spent, so $20.50 is left (the account's usage counter ran about $0.10 higher on 2026-12-02). The budget was $40 and is $60 since 2026-12-01 (Andrew raised it by $20).

- We have:
  - a literature review;
  - a design document;
  - eval designs for seven verticals with 649 hand-built example questions;
  - theoretical priors for every heuristic family;
  - a paper outline: its premise, abstract, introduction, related work and literature appendix drafted (#94), with stand-in values elsewhere;
  - a pre-registration of the confirmatory rerun, frozen at the tag `prereg-2026-12-02` before any model call, and its results;
  - a scope and budget plan for real results at about $95.
- **Generators for all 55 designed evals are built (2026-12-02):** the original 50, plus A/H E10 and D/F E9, E10 and E11 from the taxonomy review (D/F E10 and E11 in #83), and C E7, solver-order answer lines (#96), which tests literature report G's account that the writing order becomes the solving order. They give 1,278 smoke and 6,390 dev items. Beside them are the pilot sets (pc20, 1,380 items; pc40, 680), C E7's pilot set (480, `data/items/c-e7-pilot/`) and the pre-registration's frozen set (1,780, `data/items/prereg-2026-12-02/`). [GENERATORS.md](GENERATORS.md) lists every eval with its cells, deviations and runner needs.
  - *Verified:* unit tests; every ground truth recomputed independently by the validators, and every item passes validation, with no dev-to-test leakage and no hash collisions; CI regenerates every set and checks it byte for byte; an AI review of every generator diff before merge. Since #93, `validate.solution_sets` also recomputes every stored solution set from scratch; on the 9,656 items committed then it found no disagreement, and it agrees on C E7's sets too (#96).
  - *Second pass (2026-12-02, #86–#88), before any model run:* the scorer reads the I vertical's "Botany: slot 2" answers and B1/G's "cannot be determined" (scorer-1.11.0), and I E7's IMPOSSIBLE (scorer-1.12.0); B1/G E3 and E5's entailment arm are balanced across TRUE, FALSE and UNDETERMINED; B4/C4 E6c's panels fall outside Schaefer's tractable classes; B4/C4 E5 gains MM-S1-ALT, the mental-models suppression account; the I vertical uses one encoding convention, with I E6 on I E1's bases and a new answer-order cell, L-XORD-OUT. Regenerated: B1/G E3 and E5, B4/C4 E5 and E6, I E4–E7. [heuristic_member_classes.csv](heuristic_member_classes.csv) follows the zoo: `tests/test_member_classes.py` fails when a member has no row.
  - *Open before the main runs:* a human review of the items (the review page is stale and covers only the ten Stage 1 evals; the new evals have review packets only); runner support for the spec evals (A/H E8, B4/C4 E7, C E6, D/F E8's cells other than BASE, and E E6's ASW and FLIP items: 600 items, 100 smoke and 500 dev); calibrating item sizes so the hardest cell scores 40–80%, then freezing them; the pilot and power analysis. The [follow-ups](#open-follow-ups-2026-12-04) list the rest.
  - *Run so far on the 45 new evals:* the smoke run (#97) answered the plain-prompt smoke items of 41 of them, once each, on three models (909 items per model). I E6 was held back so that the pre-registered rerun would be the first to run it, C E7 has run only as its pilot (#102, #104), and B4/C4 E7 and C E6 are specs only and have not run.
- **A project review on 2026-11-17 found real defects** ([reviews/2026-11-17-project-review.md](reviews/2026-11-17-project-review.md)). Ground truth was right on every item. But several zoo members collapsed into trivial ones, the per-item likelihood tables credited the exact solver with invalid answers, item identity had gaps, and B4/C4 E1 didn't reproduce. The fixes have merged (#7, #12, #13, #14), and every item set was regenerated with them (#16). What is still open is listed in the review, under [Open after the fixes](reviews/2026-11-17-project-review.md#open-after-the-fixes).
- **Don't mark the review page yet.** It still shows the pre-fix items, so it is stale until it is rebuilt from the regenerated sets. It also needs a home other than claude.ai.
- The runner and scorer are built (#8). The scorer is at 1.14.0 since 2026-12-02 (#95): it reads generously, and with a flag, the unambiguous answers the strict parse leaves unread (1.6.0 to 1.10.0 came with the new evals' answer formats, and 1.11.0 to 1.13.0 with the pre-run fixes, #86, #88 and #89). Of the November run directories, the 23 whose records change under 1.14.0 are re-scored with it, and the rest keep their scorer-1.5.x files, which re-scoring changes in nothing but the version; every December run with responses is scored with 1.14.0. **The mixture fits are not rerun under 1.14.0 yet**, so the fits, the results page, the findings and the two reports keep 1.13.0's counts (for example, first fit in the listed order on Qwen3-32B's wrong colourings: 80 of 184 under 1.13.0, 83 of 190 under 1.14.0). The identification engine and the recovery harness are built (#17, #24, #27): mixture weights are reported only where fake-model recovery passes, which on the regenerated items means a few units at 20 or 40 items per cell ([RECOVERY.md](RECOVERY.md)).
- Runs (#18–#31, #34): dev items (5 per cell) for every model and condition, and pilot items (20 and 40 per cell, `data/items/pc20`, `pc40`) on the gated units, for Qwen3-14B and Qwen3-32B (thinking off, and thinking at high effort) and gpt-oss-20b and gpt-oss-120b (low effort; dev also at high effort). gpt-oss-20b at high effort on dev came in last (#34): 462 of its 1,270 responses hit the token cap.
- Runs since 2026-12-02, on gpt-oss-20b and gpt-oss-120b at low effort and Qwen3-14B with thinking: the smoke run of the new evals (#97, $2.42), the pre-registered rerun (#101, #103, $5.88 with its plumbing pass) and C E7's exploratory pilot (#102, #104, $1.96). gpt-oss now runs on DeepInfra bf16, because DekaLLM bf16, its pin, left OpenRouter on 2026-12-02. Qwen3-32B is not in these runs: Andrew dropped it from the rerun, and on 2026-12-02 its flex endpoint capped completions at 16,384 tokens, below the thinking condition's 32,768 ([RUNNER.md](RUNNER.md#provider-probes-and-pins-2026-11-17)).

## Where each part stands

| Part | State | Where |
|---|---|---|
| Literature review | Done: six reports and a synthesis. A seventh, report G (one greedy pass, then stop?), on 2026-12-02 (#92); C E7 tests its account, and the paper's Appendix H adapts it (#94) | [LITERATURE.md](LITERATURE.md), [literature/](literature/) |
| Design document | Draft v0.2 (2026-11-13). Partly superseded by the scope, theory and skeleton documents, which win where they disagree | [DESIGN.md](DESIGN.md) |
| Heuristic zoo | The families of PAPER_SKELETON Table 4, plus two nuisance models (slips and misreading). 268 members are coded (91 before the 2026-12-02 generators), each with a family and a class by origin: 230 heuristics, 28 noise models and 10 exact references. The erotetic theory (alternative dropping, Andrew's ICLR 2026 paper) is family B4e since 2026-12-02 (#98): five members, among them the new `ETR-CNF` on SAT clause lists, mapped across domains, audited, and computed post hoc where items do not list them (`identify/etr_overlay.py`; [HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md) §3.3–3.4) | [PAPER_SKELETON.md](PAPER_SKELETON.md) §5, [verticals/](verticals/), [HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md), [heuristic_member_classes.csv](heuristic_member_classes.csv) |
| Eval designs | 7 verticals, 55 evals (8 of them in the cross-formalism vertical): the original 50, plus A/H E10 and D/F E9, E10 and E11 from the taxonomy review (2026-12-01), and C E7 from literature report G (2026-12-02). Each eval names the heuristic it supports, the competitors it disconfirms, and hypotheses about the answer, the aggregate result and the chain of thought | [verticals/](verticals/) |
| Example questions | 649 hand-checked items, every prediction computed by code | [data/examples/](../data/examples/) |
| Theoretical priors | Done. Three lenses (what transformers can compute, what RASP-L simplicity predicts they learn, what LLMs already do), with a verdict per family in direct and thinking mode. Corrected on 2026-11-17 after a reproducibility audit, before any model output was analysed (no verdict changed; see the corrections log). **Frozen at git tag `priors-frozen-2026-11-17`** | [theory/README.md](theory/README.md) |
| Paper outline | The premise (many candidate heuristics, tested systematically; report those with evidence), the abstract, §1, a short related work and a long literature appendix (H) written on 2026-12-02 (#94), with preliminary numbers. Elsewhere stand-in values, with theory priors filled in. Priors frozen (tag `priors-frozen-2026-11-17`) | [PAPER_SKELETON.md](PAPER_SKELETON.md) |
| Scope and budget | About $15–20 for preliminary results and about $95 for real results (gpt-oss-20b and 120b) | [SCOPE.md](SCOPE.md) |
| Shared engineering: item schema, domain library, heuristic zoo code, counterfactual tooling, validators | Built and tested. The 2026-11-17 review found defects in the zoo, the validators and the likelihood tables, fixed in #12 (validators), #13 (generators and tables) and #14 (zoo). CI runs the tests on every PR (#3) | `src/reasoning_heuristics/`, [GENERATORS.md](GENERATORS.md), [review](reviews/2026-11-17-project-review.md) |
| Generators (Stage 1 and 2, SCOPE §5) | **Built for all 55 evals (2026-12-02):** the ten Stage 1 evals of #16, 42 more built by parallel agents in 17 PRs between #57 and #77 (most merged through the integration batches #79, #81, #82 and #84), D/F E10 and E11 (#83), and C E7 (#96). 1,278 smoke and 6,390 dev items, all passing validation, every listed cell filled, no dev-to-test leakage, no hash collisions. CI regenerates each vertical's sets on every PR and checks them byte for byte. The second pass (#86–#88) fixed design flaws found in review and regenerated B1/G E3 and E5, B4/C4 E5 and E6, and I E4–E7. #93 fixed how two-set outcome classes are named (25 items renamed one class each, B4/C4 E6 and pc20 A/H E5) and added the solution-set check. Some designed cells or arms aren't built, and each eval's known deviations are listed in GENERATORS.md. Five evals are wholly or partly specs that need runner support. No human review yet; the runs on the new evals so far are listed in the summary | `src/reasoning_heuristics/generators/`, `data/items/`, [GENERATORS.md](GENERATORS.md), [review/summary.md](../review/summary.md) |
| Manual review of items | No marks yet. The page covers the ten Stage 1 evals only, and is **stale**: it shows the pre-fix items. Rebuild it from the regenerated sets, extend it to the new evals, and give it a home other than claude.ai, before marking. The new evals have review packets (`review/<V>_<E>.md`) but no human review | [Review page](https://claude.ai/artifact/AEidKBQZisLzHB8BudFtb1), `scripts/review_page/`, `review/` |
| Runner (OpenRouter client, cache, cost guard, manifests) and scorer | Built and tested with the HTTP layer mocked: thin custom runner, thinking and direct conditions, one versioned scorer (scorer-1.14.0 reads every new answer format, and since 1.14.0 reads generously, and with a flag, the unambiguous answers the strict parse leaves unread; [RUNNER.md](RUNNER.md#the-scorer)). Forced final answers for responses cut at the cap (`force.py`) are built and run (force-2: the acceptance tests and the budget sweep, 33 passes). No batch endpoint yet. The spec items (A/H E8, B4/C4 E7, C E6, D/F E8, E E6's ASW and FLIP) need continuations or prefill, not built; the runner skips them. Pins: gpt-oss on DeepInfra bf16 since 2026-12-02 (DekaLLM left OpenRouter); Qwen3-32B's flex endpoint capped completions at 16,384 on 2026-12-02 (36,864 at the 2026-11-17 probe), so its 32k thinking condition could not run there. A resumed two-sample run's ledger row books a wrong item count, though its cost is right ([RUNNER.md](RUNNER.md#what-a-run-writes)) | [RUNNER.md](RUNNER.md), [GENERATORS.md](GENERATORS.md#spec-items-what-the-runner-still-needs), `src/reasoning_heuristics/evals/` |
| Identification engine (mixture fit with a slip model) | Built: cluster bootstrap with percentile and BCa intervals, permutation baselines, error agreement (#17, #24) | `src/reasoning_heuristics/identify/` |
| Recovery harness (fake models with planted mixtures) | Built and run on every unit at 5, 10, 20 and 40 items per cell (#24, #27). The gates pass, with both nulls, only on C E2 colouring and A/H E5 SAT at 20 and 40, and on A/H E5 colouring and C E5 SAT with a given state at 40; knapsack's mixture passes at 20 and 40 | [RECOVERY.md](RECOVERY.md) |
| Trace pipeline (codebook, parsers, LLM coder, faithfulness probes) | Started: a rule-based parser for colouring traces and an LLM coder for the reasons given before IMPOSSIBLE (#72). The faithfulness probes exist as specs (A/H E8, B4/C4 E7, C E6, D/F E8) and wait for runner support | SCOPE §4 item 6, [TRACES.md](TRACES.md) |
| Model runs | Smoke, dev and pilot runs done for gpt-oss-20b, gpt-oss-120b, Qwen3-14B and Qwen3-32B (#15, #18–#31, #34), on the ten Stage 1 evals, scored with scorer-1.5.x and, where it changes a record, 1.14.0 (#95). Since 2026-12-02, on gpt-oss-20b and gpt-oss-120b at low effort and Qwen3-14B with thinking: the smoke run of 41 of the new evals (#97; 909 items per model, one sample), the pre-registered rerun (#101, #103; 3,560 responses per gpt-oss run and 2,360 for Qwen3-14B) and the C E7 pilot (#102, #104; 960 responses per model), all scored with 1.14.0. $39.50 spent in all by the ledger. The account's own usage counter ran about $0.10 higher by 2026-12-02 (#97, #99), most of it from the Qwen3-14B smoke run: its first invocation was killed, and the 36 responses it got (about $0.07) have no ledger row | `data/runs/`, `data/runs/LEDGER.md` |
| Pre-registered rerun | Pre-registered (#91, with the calibration table in #99) and frozen at the tag `prereg-2026-12-02` (4db57fc) before any model call; run and analysed on 2026-12-03 (#101, #103). Results [below](#what-the-pre-registered-rerun-says-2026-12-03) | [preregistration/2026-12-02-rerun.md](preregistration/2026-12-02-rerun.md), [results report](reports/2026-12-04-rerun-results/report.pdf), `analysis/out/prereg_2026_12_02/` |
| Analysis and results page | Fits, predictive checks (including a distance-profile check), error agreement against permutation chance, descriptive counts, and a self-contained HTML page with hand-written claims. Since 2026-12-02: the pre-registered analysis (`analysis/prereg_confirmatory.py`), C E7's (`analysis/solver_order.py`) and the ETR audit (`analysis/etr_audit.py`). The fits and the pages keep scorer-1.13.0's counts until the fits are rerun | `analysis/prelim_2026_11_18.py`, `analysis/results_page.py`, [results page](results/2026-11-18-results.html), [findings](results/findings.html) |
| Phase 2 (mechanistic interpretability) | Gated on behavioural evidence | SCOPE §8 |

## What the first data say (2026-11-18, preliminary)

The [results page](results/2026-11-18-results.html) has the numbers, intervals, chance levels and strength labels. Its counts are scorer-1.13.0's; 1.14.0 moves a few slightly (in the effort bullet below, 542, 190 and 4 become 545, 193 and 5). The pre-registered rerun has since tested three of these claims on fresh items: the greedy signatures, false impossibility on colouring and textbook transfer ([next section](#what-the-pre-registered-rerun-says-2026-12-03)). The thinking contrast, the fits and effort were not part of it. In brief:

- **Some errors carry greedy signatures.** On colouring, a wrong colouring that equals any member's is usually first fit in the listed vertex order (40–99 per run, against about 1 from a random-order first fit). On knapsack, gpt-oss's wrong packings often equal a greedy rule's, but mostly because they are near-optimal; the part specific to greedy is modest.
- **The thinking condition matters most.** Qwen3 is correct far more often in the thinking condition than in the direct one, which also differs in token cap, system prompt and sampling, and its wrong colourings are often listing-order first fit's. That fits the priors' "truncated exact search, seeded by greedy", though answers alone cannot show the search.
- **The mixture model rarely fits.** Of 24 fits, 14 have the slip rate at its cap, and only 4, all near ceiling, pass every predictive check (6 without a check added after seeing the data). The near-miss noise model is the weak link (see Open decisions).
- **Effort removes the errors in gpt-oss.** At high effort gpt-oss gets nearly everything it finishes right. Paired by item on dev, of the 542 items gpt-oss-20b got wrong at low effort, 190 become correct, 347 run out of tokens and 4 stay wrong. That includes the 3-colourable graphs it called impossible. The two runs differ only in the effort setting.
- **False impossibility.** gpt-oss and Qwen3 in the thinking condition often call 3-colourable graphs impossible (C E5), and gpt-oss-20b at low effort often calls satisfiable formulas UNSAT. The give-ups are as common on control items, where list-order greedy succeeds, as on the items where it gets stuck.
- **Textbook transfer.** Under a redefined connective (A/H E5 entailment), gpt-oss-120b at low effort mostly answers the textbook problem; a reworded restatement just before the question fixes most of it (retention or clearer wording; not yet separated).

## What the pre-registered rerun says (2026-12-03)

Eight predictions drawn from the evidence report, tested on 1,780 fresh items from C E2, C E1, I E6, A/H E5 and C E5 (tier dev, seed 20261202), two samples per item. Everything was frozen at the tag `prereg-2026-12-02` (4db57fc) before any model call ([pre-registration](preregistration/2026-12-02-rerun.md); [results report](reports/2026-12-04-rerun-results/report.pdf); `analysis/out/prereg_2026_12_02/confirmatory.md` and `replication.md`).

- **Confirmatory (#101):** gpt-oss-20b and gpt-oss-120b at low effort, Holm over the eight; a prediction is confirmed only if both runs pass. 3,560 responses per run.
- **Replication (#103):** Qwen3-14B with thinking on the same items but knapsack, with its own Holm over seven. 2,360 responses. It never changes a gpt-oss decision; a prediction holds in both families where gpt-oss confirms it and Qwen3-14B supports it.

| | Prediction | gpt-oss (20b, 120b) | Qwen3-14B | Both families |
|---|---|---|---|---|
| H1 | Wrong colourings are exactly first fit in the listed order, far above chance (about 1 in 250), and a tenth of them or more | confirmed (0.16, 0.36) | supports (0.48) | yes |
| H2a | Changing only the order the answer must be written in moves the colouring (C E1) | confirmed (index 0.21, 0.68) | supports (0.58) | yes |
| H2b | The same on I E6, the problem written as exam slots | inconclusive (20b not evaluable, 21% ok colourings; 120b 0.025) | inconclusive (0.056; p 0.051 against 0.050) | no |
| H2c | Where the two orders conflict, colourings follow the answer order | confirmed (0.84, 0.96) | supports (0.90) | yes |
| H3 | Wrong knapsack packings are greedy beyond what near-optimality predicts | confirmed (0.07, 0.16) | not run | – |
| H4 | Under a redefined "either … or", the textbook answer beats a restatement of the rule | confirmed (0.11, 0.33) | supports (0.23) | yes |
| H5a | Graphs where list-order greedy succeeds still draw IMPOSSIBLE, at least a fifth of the time and at least half as often as stuck graphs | confirmed (r_C 0.93, 0.69) | inconclusive (r_C 0.47; contrast p 0.042 against 0.025) | no |
| H5b | "Use 3 colours" lowers success by less than 0.10 against "as few as possible" (Δ = success with "use 3" less success with "as few as possible") | confirmed (Δ −0.01, +0.10) | supports (Δ +0.10) | yes |

- **None was contradicted.** The contradiction tests are deliberately conservative: with the effect absent they disconfirm H2a, H2b and H4 in only 11–27% of simulated data sets (pre-registration §5.3).
- **Scope.** A confirmed prediction is a claim about one family, gpt-oss at low effort. The familywise error over the "both families" statements can approach 0.10 (§3.10). Qwen3-32B, the direct condition and high effort were not run.
- **What the rerun cannot tell apart.** In C E1 and I E6 the answer order is also the last vertex list before the question, so H2a and H2c cannot separate the order of the answer from recency (§1). C E7 can (below).
- **Runs.** The plumbing pass read 15 of 15 ($0.014). gpt-oss-120b hit 24 HTTP 429s, resumed into the same directory as §2.2 allows. The confirmatory analysis flagged no deviation. The rerun spent $5.88 of its $10 budget tag.

## The C E7 pilot (2026-12-03, exploratory)

C E7 (#96) shows one labelled graph in six copies: the answer line in the listing's order, in DSATUR's, in largest-first's or in a random order; the graph relisted in DSATUR's order; or the DSATUR-order answer line moved before the graph. First fit in DSATUR's visiting order is DSATUR's colouring, and first fit in decreasing-degree order is largest-first's. On every base the five first-fit colourings (in the listing's, DSATUR's, largest-first's, a random and the label order) differ, so an answer equal to one of them shows which order was followed. The pilot ran after the pre-registration's freeze: 80 bases (480 items), two samples each, on gpt-oss-20b and gpt-oss-120b at low effort and Qwen3-14B with thinking, $1.96 (#102, #104; `analysis/out/solver_order.md`).

- **The answer order moves the colouring, in all three models.** With the answer line in DSATUR's order, 0.24, 0.51 and 0.58 of the responses of gpt-oss-20b, gpt-oss-120b and Qwen3-14B are exactly DSATUR's colouring, against 0.00–0.03 with the answer line in the listing's order and about 0.004 by chance (index S-DSATUR +0.39, +0.81 and +0.84), and accuracy rises (0.41 → 0.70, 0.56 → 0.79, 0.89 → 0.96).
- **Not recency alone.** Stated before the graph, the DSATUR order still acts (S-FIRST +0.17, +0.48, +1.05).
- **The listing order acts too, in two of the models.** With the graph relisted in DSATUR's order and the answer line in the old listing order, gpt-oss-20b and Qwen3-14B give first fit in the listing about as often as first fit in the answer order (0.14 against 0.11, 0.24 against 0.21; S-LISTING +0.19, +0.33). gpt-oss-120b follows the answer order (0.06 against 0.32; S-LISTING +0.05, not detectable).
- Exploratory: dev items; the analysis was written with the eval, before the pilot ran, but is not pre-registered; p-values come from permuting copies within a base.

## What we learned before any data

- **Thinking and direct answering should use different heuristics.**
  - Direct answers favour short, shallow programs: defaults, the density cue, a few rounds of unit propagation, one-shot scoring.
  - Thinking favours truncated exact search, seeded by greedy.
  - [theory/README.md](theory/README.md) §2.
- **In thinking mode the families combine into one procedure.** The zoo needs composite members such as `SEARCH(b, order, value, default)`; one is already in the code.
- **Compute only forces heuristics on large SAT.**
  - Exact search fits a 32k-token budget for our colouring and entailment sizes.
  - So errors there are shortcuts the model chose, or noise, rather than heuristics forced by the budget.
  - Misreading and slips may outweigh every heuristic family, which is why they are first-class rows.
- **Restriction (ETR and mental models) is the most informative contested family.**
  - Simplicity doesn't favour it.
  - So any weight it carries comes from training data.
  - The joint predictions for that are in theory/README.md §2, point 3.
- **The formalism only shows up where heuristics fail.**
  - Listing-order heuristics return the same answer in every formalism whenever they succeed.
  - So the cross-formalism evals depend on dead-end items and traces.
  - [verticals/I_cross_formalism.md](verticals/I_cross_formalism.md).
- **Compute everything.** Hand reasoning was wrong several times during design, so every ground truth and prediction comes from code and is checked by an independent solver.

## Next steps

1. ~~Land the review fixes, then regenerate every item set and add a CI check that the committed sets reproduce.~~ Done: the fixes in #7, #12, #13 and #14; the regeneration and the CI check in #16.
2. **Review the items.** Rebuild the review page from the regenerated items, then mark the 50 items keep, fix or drop. The marks become generator changes, not edits to single items. The 45 evals added on 2026-12-02 need the same review.
3. ~~Build the runner.~~ Done (#8): a thin custom OpenRouter runner, as SCOPE §4 specifies, with thinking and direct conditions and one versioned scorer.
4. ~~Build the identification engine and recovery harness.~~ Done (#17, #24, #27); see RECOVERY.md for where the gates pass.
5. ~~First runs.~~ Done: smoke, dev and pilot runs (#15, #18–#31, #34), with preliminary results (#28, #29 and the results page). Still to do: calibrate sizes so the hardest cell scores 40–80%, and freeze. The noise model is decided: KEQ-r (2026-11-19, #50; Open decisions).
6. **Pilot and power analysis** for the main runs. The Stage 2 generators (SCOPE §5) are built (2026-12-02), and the smoke run (#97) has answered their plain-prompt smoke items once. The pre-registered rerun had its own power analysis (its §5.3) and is done (2026-12-03).
7. **The follow-ups below.**

## Open follow-ups (2026-12-04)

Found while the 2026-12-02/03 work merged (1–5), or still open from before it (6, 7).

1. **Mixture fits under scorer-1.14.0.** Rerun the prelim fits and the KEQ-r and template fits, then the results page, the findings and the reports' counts. #95 lists the inputs that change (pc20 C E2 colouring and knapsack, pc40 C E5) and every hand-written number that moves; the per-item fits should not move, since the repeat runs change only in units that are not fitted. A C E2 colouring fit with recovery takes about an hour of CPU: run it on compy.
2. **Three scorer bugs found in #95**, two of them latent. A fix to the strict parse needs its own check that no committed reading changes:
   - the strict no-marker test, `_pure_answer`, backtracks exponentially on a long `x1=F,x2=F,…` line that ends in other text (20 pairs already time out); it runs only on replies with no ANSWER marker, no committed reply triggered it as of #95, and the generous pass has its own linear pattern;
   - truncated records keep `parsed` and `answer_key` when the cut-off reply happens to parse, though [RUNNER.md](RUNNER.md) says `parsed` stays null. The category is still `truncated`, but 11 committed truncated records in 8 runs carry a parsed answer, so an analysis must not read `parsed` without the category;
   - two strict misreads on knapsack: `ANSWER: A, C,` with `E` on the next line reads [A, C], because only the first line is read, and `ANSWER: <b>C</b>, E` reads B as an item, from the HTML tag. Neither occurred in the 4,918 ok knapsack answers committed when #95 checked them, before the December runs.
3. **The ledger's item count on a resumed run.** A resumed run's row books the distinct items answered less the (item, sample) pairs done before the resume. With one sample per item that is the number of new items; with two it is wrong, and negative once more than half the pairs were done before the resume: the gpt-oss-120b rerun's resume row shows −1756 (1,780 items less 3,536 pairs). Its cost is right, and so are the totals by tag ([RUNNER.md](RUNNER.md#what-a-run-writes)).
4. **Runner support for the 600 spec items** (100 smoke, 500 dev): prefill or continuations for A/H E8, B4/C4 E7, C E6, D/F E8's cells other than BASE and E E6's ASW and FLIP ([GENERATORS.md](GENERATORS.md#spec-items-what-the-runner-still-needs)).
5. **Count-based solution sets in the fits (C E4, D/F E4).** `identify/members.py` enumerates a set-valued member's solutions, so where a set is too large (D/F E4's d = 4, t = 2 trap pairs, 2¹⁴ × 16 solutions or more; C E4's n = 50, c = 3.0 items, 10⁸ to 10¹⁰ colourings) EXACT, and every member that puts mass on EXACT's set, is unavailable. Those units need a set held as a count with a membership test.
6. **A human review of the items** (Next steps, item 2): the review page is stale and covers the ten Stage 1 evals only.
7. **Size calibration:** instance sizes calibrated on the dev split so that gpt-oss-20b scores 40–80% on the hardest cell, then frozen, and re-centred per model only by a pre-registered rule (SCOPE §6 rule 1). The smoke run gives one item per cell, enough to flag only cells far off.

## Open decisions

- **Open for Andrew:**
  - which evals to run next, and whether to spend on more samples per item or on more items, with $20.50 left;
  - the pre-registration's optional high-effort arm (about $2.1, not funded) and an LLM coder for the rerun's traces (it costs money; the rule-based parser is free);
  - whether Qwen3-32B comes back: on 2026-12-02 its 32k thinking condition needed SiliconFlow fp8, at about 2.5 times the price.
- **Decided 2026-12-02, before the rerun's freeze (Andrew, except where noted):**
  - **"The parser should be fairly generous"** ([RUNNER.md](RUNNER.md#the-scorer)): scorer-1.14.0 (#95) reads unambiguous answers the strict parse leaves unread, each with a flag, and labels are wrappers, not anchors. To rerun an analysis strictly, treat flagged records as their 1.13.0 category.
  - **The erotetic theory joins the heuristics** ("reasoners incorrectly drop alternatives as a heuristic"): family B4e, with `ETR-CNF` and a post-hoc overlay (#98; [HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md) §3.3–3.4).
  - **The paper's premise:** there are many possible heuristics, we test all of them systematically, and we report the ones we find evidence for; the literature review goes into the paper, briefly in the text and at length in Appendix H, with ETR as one candidate (#94).
  - **C E7:** build it and run its pilot (#96; run in #102 and #104, $1.96).
  - **A smoke run of the new evals** (about $5 approved; $2.42 spent, #97).
  - **The pre-registered rerun** (#91): gpt-oss-20b and gpt-oss-120b at low effort are the confirmatory runs; Qwen3-14B with thinking is a secondary replication, because its endpoint took about 13 minutes a call ("okay working on just gpt-oss for our initial explorations"); Qwen3-32B is dropped ("investigating different models is not our primary question"). About $7.60 approved, with the budget tag `prereg-2026-12-02` at $10; the optional high-effort arm is not funded.
  - **gpt-oss's endpoint:** DekaLLM bf16 left OpenRouter, and DeepInfra bf16 (flex for gpt-oss-20b) replaces it by the pre-registration's rule, the cheapest endpoint with the same weights and precision (§2.3).
  - **H3's contradiction is tested at 0.05/32** (the coordinator, after the calibration table and before any data, #99): at 0.05/16 its test rejected 0.0037 of null data sets against a limit of 0.0036. All 238 calibration rows then pass.
- **Decided 2026-12-01 (Andrew):**
  - **Generators for all 50 evals**, built by parallel agents, with evals added for any heuristic family the taxonomy review finds missing. Done 2026-12-02: 54 evals ([GENERATORS.md](GENERATORS.md)), and 55 with C E7 (#96). Four evals came from the review's proposals: A/H E10 and D/F E9, E10 and E11, all merged.
  - **Heuristic classes:** the families get a coarser class by origin (simple answers such as default and random; graph theory; logic and SAT; and so on), shown in the overview report's appendix. A research review checks for missing sophisticated families.
  - **A results document** for Andrew: the heuristics, the evidence for each, and the theory of why models might use them. It also goes into the overview report as a preliminary results section.
  - **Budget +$20 (to $60; about $30 left then, $20.50 by the ledger on 2026-12-03)** for four steps:
    1. code the stored reasoning traces: started (#72), for the order the colouring is built in and the reasons given before IMPOSSIBLE;
    2. the per-item (N-sample) likelihood: built, off by default (#70);
    3. targeted items where the heuristics disagree: the rerun's fewest-colours twins of C E5's 3-colouring items (H5b) and C E7's order copies (#96);
    4. a pre-registered rerun on fresh items, two samples per item: done (#91, #99, #101, #103).
- **Raised by the 2026-12-02 generators** (some fixes are in progress; each eval's deviations are in [GENERATORS.md](GENERATORS.md)):
  - decided in #88: the I vertical has one encoding convention, xf-a's (one colouring task per base; I E4–E6 moved onto it, and I E6 is built on I E1's bases); I E6 L-XORD keeps the library's matched answer order, and a new cell, L-XORD-OUT, crosses the answer order too;
  - fixed in #86 (scorer-1.11.0): the three-way format's "cannot be determined" / "unknown" now score as UNDETERMINED; "Botany: slot 2" parses on the I vertical's exam / slot encodings; B1/G E3 and E5's entailment arm are balanced (TRUE / FALSE skeletons alternate, with catches), and E5's arm is three-way at the doc's size;
  - fixed in #87: B4/C4 E6c's switch panels were dual-Horn; with "not both" rules they fall in none of Schaefer's tractable classes (the rule types are NP-complete; the small panels are still easy after pure-literal elimination). B4/C4 E5 gains MM-S1-ALT, the suppression account the doc's MM-S1 row describes.
- **Decided 2026-11-17:**
  - Phase 1 stays mostly on thinking models, with a cheap direct-answer (thinking off) arm on every eval ([decision](decisions/2026-11-17-direct-answer-arm.md)).
  - The runner is a thin custom one (DESIGN §9 question 5).
  - Agents open and merge PRs regularly ([RULES.md](../RULES.md)).
- **From the 2026-11-18 results:**
  - **The noise model.** Most fits put the slip rate at its cap: answers miss the members in ways the near-miss model with a uniform q cannot produce (on knapsack, more two-item swaps than one-item slips; with thinking, more exact matches and fewer far answers than predicted). The options are a validity-aware q, a richer error model, or per-member ε. Each departs from SCOPE §6 rule 3. Andrew (2026-11-19) delegated the choice to an expert review: candidates implemented behind options and judged on recovery, predictive checks and how much mass goes to noise (done): **Decided 2026-11-19 (delegated by Andrew): adopt KEQ-r** ([NOISE_MODEL.md](NOISE_MODEL.md), #50), frozen as committed, for analyses from now on; M0 stays the pre-registered analysis of the 2026-11-18 runs and is reported alongside. The code's default stays M0, so committed results reproduce. KEQ-r: a free distance kernel, ε up to 1 with the kernel's reach cut on small spaces, and q's size strata and special-token mass estimated. It passes every predictive check on 11 of 24 fits (M0: 5) and puts ε at its cap on 5 (M0: 14), keeps the weights the findings rest on, and removes M0's EXACT weight in direct-condition colouring as an artefact of the uniform q; pure noise leaks ≤ 0.05 onto members on knapsack and A/H E5 SAT. Repeat samples show the direct condition's unexplained answers are reproducible procedures, which no noise model fixes: they need template members.
  - **Boundary-aware intervals.** Percentile and BCa intervals under-cover at the edge of the simplex (π₀ = 1 on knapsack); about a day's work. The per-item likelihood's α has a sharper form of it: its bootstrap replicates start at the estimate's α, so at a bound they can stay there (A/H E5 SAT, Qwen3-14B direct: λ [1.00, 1.00] reported, [0.00, 1.00] with four starts per replicate; [PER_ITEM_LIKELIHOOD.md](PER_ITEM_LIKELIHOOD.md) §2.2).
  - **gpt-oss's 32k-token cap** truncates 22% of gpt-oss-120b's and 36% of gpt-oss-20b's high-effort dev responses, and over 90% on some units: A/H E2 SAT for both, and C E2 knapsack for gpt-oss-20b. On C E3's uninstructed colouring gadgets (COL-U), where the design expected about 10%, they truncate 143 and 174 of 180. Raise it, or calibrate item sizes to it. This decides whether high effort has any heuristics to find: the answers it finishes are nearly all right, so its hard items show up only as truncations. **Decided 2026-11-19 (Andrew): keep 32k, and force an answer at the cap** (force-2, [RUNNER.md](RUNNER.md)). Telling the model its budget does not help: gpt-oss-20b truncates 198 of 320 dev items with the notice and 197 without.
  - **Repeat samples.** Every count is one sample per item; DESIGN §5 rule 8 asks for repeats. **Decided 2026-11-19 (Andrew): in the cheap conditions only** (direct and low effort, pc20 and pc40).
    - **Done 2026-11-19** ($1.28): one more sample of every item in those 8 runs (`data/runs/2026-11-19-repeat-*`; sample 0 is the original response). `analysis/repeat_samples.py` measures test-retest (`analysis/out/repeat_samples.md`).
    - Accuracy does not drift between the two days in any run (exact McNemar p ≥ 0.06).
    - **For gpt-oss at low effort, the listed heuristics capture the systematic errors.** A wrong construction (a colouring, assignment or packing) recurs in the second sample:
      - 48% (gpt-oss-120b) and 31% (gpt-oss-20b) of the time when it equals a listed heuristic's answer;
      - 6% and 3% of the time when it equals none.

      So the unmatched constructions behave like noise, as the mixture's q assumes.
    - **For Qwen3 direct, they do not.** Unmatched wrong constructions recur 49% (14B) and 24% (32B) of the time.
      - Many are template answers that no listed heuristic produces: all-true, all-false or alternating SAT assignments, and colours cycled in the listed order.
      - Qwen3 samples at temperature 0.7 with top-k 20, which makes any answer likelier to repeat, so compare matched with unmatched within a model, not repeat rates across models.
    - **Template members, exploratory (Andrew, 2026-11-30: a contrast and for completeness, not the primary question)** ([TEMPLATES.md](TEMPLATES.md)): seven rules added after seeing the data, as an off-by-default overlay. Under KEQ-r (reduced settings) they take half or more of the weight in Qwen3's direct A/H E5 and C E5 SAT fits and 0.21 of Qwen3-14B's colourings, cover 120 of the 598 repeated unmatched answers (none of the knapsack ones), take ≤ 0.01 in the thinking condition but 0.09–0.21 (ALL-FALSE, inverted-rule items) for gpt-oss on A/H E5, and move C E5's direct POLARITY weight (0.43 → 0.06, 0.56 → 0.25).
    - **The per-item strategy likelihood (Andrew approved building it, 2026-12-01)** ([PER_ITEM_LIKELIHOOD.md](PER_ITEM_LIKELIHOOD.md)): an option, off by default, in which an item's samples share a strategy distribution Dirichlet(α π), α estimated. On the repeat runs Qwen3's direct runs keep their strategy per item (λ = 1/(1 + α) of 0.45–1.00 on colouring, knapsack and C E5; +16 to +127 log-likelihood units), gpt-oss's low-effort runs mostly redraw (λ 0–0.26). That is not a model difference: the Qwen3 runs answer directly at temperature 0.7 with top-k 20 and the gpt-oss runs reason first at temperature 1.0, so model, condition and sampling change together; and Qwen3's λ comes mostly from answers that repeat or land near the same member. It reproduces gpt-oss's member-answer recurrence (57 expected, 60 observed) and, with templates, Qwen3's on A/H E5, but not the repeats of off-zoo answers or near misses, which need members and a slip shared per item. Weights move little; no finding changes.
  - ~~The OpenRouter account id in stored error text.~~ Decided 2026-11-19 (Andrew): redact it going forward (#48). Runs committed before then keep it.
  - ~~Where the results page lives.~~ Decided 2026-11-18 (Andrew): GitHub Pages, serving `docs/` from `main`: <https://qemqemqem.github.io/reasoning_heuristics/results/2026-11-18-results.html>. `docs/.nojekyll` makes Pages serve the files as they are.
- **From the 2026-11-17 review** (its "Design questions" section):
  - selection filters that depend on one member's behaviour vs SCOPE §6 rule 6;
  - where the rebuilt review page lives;
  - `MM-S1` vs mSentential, and the CW-MIN reading.

- **Theory-driven design changes** ([theory/README.md](theory/README.md) §5): composite members, SAT sizes centred on each model's budget line, depth up to 12–16, prompt given twice, adjacency vs shuffled edge lists. The generators support all of them as options. Whether they become defaults is undecided.
- **Scope decisions** ([SCOPE.md](SCOPE.md) §9):
  - recommended vs lean full-study plan (can wait for the pilot);
  - Stage 1 verticals as proposed;
  - the Phase 2 gate threshold;
  - who hand-labels traces.
- **Design questions** ([DESIGN.md](DESIGN.md) §9):
  - pilot domains;
  - showcase for interpretability;
  - which length measure H2 is judged on;
  - whether the v1 co-authors join;
  - runner choice.
- **DESIGN.md is out of date.** It should be revised to match SCOPE, the theory notes and the paper outline, or marked as historical.

## Running what exists

```
pip install -e '.[dev]'                            # into a virtualenv; pulls python-sat and PyETR 1.0.0
python -m reasoning_heuristics.generate --vertical C --eval E1 --tier dev --seed 1
python -m reasoning_heuristics.review              # all smoke and dev sets, packets, summary
python scripts/review_page/build_review.py out.html
pytest -q
```

API keys go in `keys.env`, which is gitignored. The runner reads `OPENROUTER_API_KEY` from the environment; see [RUNNER.md](RUNNER.md).
