# Status

*Current state of the work as of 2026-12-02. Update this file when a stage finishes or a decision is made.*

## Summary

The design work, generators for every designed eval (2026-12-02), the identification engine and the first model runs are done. **Preliminary results are in: [results page](results/2026-11-18-results.html)** **Overview of how the project fits together (2026-11-30): [report PDF](reports/2026-11-30-overview/report.pdf).** **What the first evidence says about how language models reason (2026-12-01, preliminary): [report PDF](reports/2026-12-02-heuristics-evidence/report.pdf).** (dev split, one sample per item, not pre-registered). About $30 of the API budget is spent. The budget was $40 and is $60 since 2026-12-01 (Andrew raised it by $20).

- We have:
  - a literature review;
  - a design document;
  - eval designs for seven verticals with 649 hand-built example questions;
  - theoretical priors for every heuristic family;
  - a paper outline with stand-in values;
  - a scope and budget plan for real results at about $95.
- **Generators for all 54 designed evals are built (2026-12-02):** the original 50, plus A/H E10 and D/F E9, E10 and E11 from the taxonomy review (D/F E10 and E11 in #83). They give 1,266 smoke and 6,330 dev items. [GENERATORS.md](GENERATORS.md) lists every eval with its cells, deviations and runner needs.
  - *Verified:* unit tests; every ground truth recomputed independently by the validators, and every item passes validation, with no dev-to-test leakage and no hash collisions; CI regenerates every set and checks it byte for byte; an AI review of every generator diff before merge.
  - *Second pass (2026-12-02, #86–#88), before any model run:* the scorer reads the I vertical's "Botany: slot 2" answers and B1/G's "cannot be determined" (scorer-1.11.0), and I E7's IMPOSSIBLE (scorer-1.12.0); B1/G E3 and E5's entailment arm are balanced across TRUE, FALSE and UNDETERMINED; B4/C4 E6c's panels fall outside Schaefer's tractable classes; B4/C4 E5 gains MM-S1-ALT, the mental-models suppression account; the I vertical uses one encoding convention, with I E6 on I E1's bases and a new answer-order cell, L-XORD-OUT. Regenerated: B1/G E3 and E5, B4/C4 E5 and E6, I E4–E7. [heuristic_member_classes.csv](heuristic_member_classes.csv) follows the zoo: `tests/test_member_classes.py` fails when a member has no row.
  - *Open before the main runs:* a human review of the items (the review page is stale and covers only the ten Stage 1 evals; the new evals have review packets only); runner support for the spec evals (A/H E8, B4/C4 E7, C E6, D/F E8's cells other than BASE, and E E6's ASW and FLIP items); calibrating item sizes so the hardest cell scores 40–80%, then freezing them; the pilot and power analysis. No model has run on the 44 new evals.
- **A project review on 2026-11-17 found real defects** ([reviews/2026-11-17-project-review.md](reviews/2026-11-17-project-review.md)). Ground truth was right on every item. But several zoo members collapsed into trivial ones, the per-item likelihood tables credited the exact solver with invalid answers, item identity had gaps, and B4/C4 E1 didn't reproduce. The fixes have merged (#7, #12, #13, #14), and every item set was regenerated with them (#16). What is still open is listed in the review, under [Open after the fixes](reviews/2026-11-17-project-review.md#open-after-the-fixes).
- **Don't mark the review page yet.** It still shows the pre-fix items, so it is stale until it is rebuilt from the regenerated sets. It also needs a home other than claude.ai.
- The runner and scorer are built (#8). The runs are scored with scorer-1.5.1 (#32); the scorer is at 1.12.0 since the 2026-12-02 generators added answer formats, the pre-run fixes (#86) and the I vertical's one convention (#88). The identification engine and the recovery harness are built (#17, #24, #27): mixture weights are reported only where fake-model recovery passes, which on the regenerated items means a few units at 20 or 40 items per cell ([RECOVERY.md](RECOVERY.md)).
- Runs (#18–#31, #34): dev items (5 per cell) for every model and condition, and pilot items (20 and 40 per cell, `data/items/pc20`, `pc40`) on the gated units, for Qwen3-14B and Qwen3-32B (thinking off, and thinking at high effort) and gpt-oss-20b and gpt-oss-120b (low effort; dev also at high effort). gpt-oss-20b at high effort on dev came in last (#34): 462 of its 1,270 responses hit the token cap.

## Where each part stands

| Part | State | Where |
|---|---|---|
| Literature review | Done: six reports and a synthesis | [LITERATURE.md](LITERATURE.md), [literature/](literature/) |
| Design document | Draft v0.2 (2026-11-13). Partly superseded by the scope, theory and skeleton documents, which win where they disagree | [DESIGN.md](DESIGN.md) |
| Heuristic zoo | The families of PAPER_SKELETON Table 4, plus two nuisance models (slips and misreading). 268 members are coded (91 before the 2026-12-02 generators), each with a family and a class by origin. The erotetic theory (alternative dropping, Andrew's ICLR 2026 paper) is family B4e since 2026-12-02: mapped across domains, audited, and computed post hoc where items do not list it ([HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md) §3.3–3.4) | [PAPER_SKELETON.md](PAPER_SKELETON.md) §5, [verticals/](verticals/), [HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md), [heuristic_member_classes.csv](heuristic_member_classes.csv) |
| Eval designs | 7 verticals, 54 evals (8 of them in the cross-formalism vertical): the original 50, plus A/H E10 and D/F E9, E10 and E11 from the taxonomy review (2026-12-01). Each eval names the heuristic it supports, the competitors it disconfirms, and hypotheses about the answer, the aggregate result and the chain of thought | [verticals/](verticals/) |
| Example questions | 649 hand-checked items, every prediction computed by code | [data/examples/](../data/examples/) |
| Theoretical priors | Done. Three lenses (what transformers can compute, what RASP-L simplicity predicts they learn, what LLMs already do), with a verdict per family in direct and thinking mode. Corrected on 2026-11-17 after a reproducibility audit, before any model output was analysed (no verdict changed; see the corrections log). **Frozen at git tag `priors-frozen-2026-11-17`** | [theory/README.md](theory/README.md) |
| Paper outline | Stand-in values, with theory priors filled in. Priors frozen (tag `priors-frozen-2026-11-17`) | [PAPER_SKELETON.md](PAPER_SKELETON.md) |
| Scope and budget | About $15–20 for preliminary results and about $95 for real results (gpt-oss-20b and 120b) | [SCOPE.md](SCOPE.md) |
| Shared engineering: item schema, domain library, heuristic zoo code, counterfactual tooling, validators | Built and tested. The 2026-11-17 review found defects in the zoo, the validators and the likelihood tables, fixed in #12 (validators), #13 (generators and tables) and #14 (zoo). CI runs the tests on every PR (#3) | `src/reasoning_heuristics/`, [GENERATORS.md](GENERATORS.md), [review](reviews/2026-11-17-project-review.md) |
| Generators (Stage 1 and 2, SCOPE §5) | **Built for all 54 evals (2026-12-02):** the ten Stage 1 evals of #16, 42 more built by parallel agents in 17 PRs between #57 and #77 (most merged through the integration batches #79, #81, #82 and #84), and D/F E10 and E11 (#83). 1,266 smoke and 6,330 dev items, all passing validation, every listed cell filled, no dev-to-test leakage, no hash collisions. CI regenerates each vertical's sets on every PR and checks them byte for byte. The second pass (#86–#88) fixed design flaws found in review and regenerated B1/G E3 and E5, B4/C4 E5 and E6, and I E4–E7. Some designed cells or arms aren't built, and each eval's known deviations are listed in GENERATORS.md. Five evals are wholly or partly specs that need runner support. No human review and no model run on the 44 new evals yet | `src/reasoning_heuristics/generators/`, `data/items/`, [GENERATORS.md](GENERATORS.md), [review/summary.md](../review/summary.md) |
| Manual review of items | No marks yet. The page covers the ten Stage 1 evals only, and is **stale**: it shows the pre-fix items. Rebuild it from the regenerated sets, extend it to the new evals, and give it a home other than claude.ai, before marking. The new evals have review packets (`review/<V>_<E>.md`) but no human review | [Review page](https://claude.ai/artifact/AEidKBQZisLzHB8BudFtb1), `scripts/review_page/`, `review/` |
| Runner (OpenRouter client, cache, cost guard, manifests) and scorer | Built and tested with the HTTP layer mocked: thin custom runner, thinking and direct conditions, one versioned scorer (scorer-1.14.0 reads every new answer format, and since 1.14.0 reads generously, and with a flag, the unambiguous answers the strict parse leaves unread; [RUNNER.md](RUNNER.md#the-scorer)). Forced final answers for responses cut at the cap (`force.py`) built, not yet run live. No batch endpoint yet. The spec items (A/H E8, B4/C4 E7, C E6, D/F E8, E E6's ASW and FLIP) need continuations or prefill, not built; the runner skips them | [RUNNER.md](RUNNER.md), [GENERATORS.md](GENERATORS.md#spec-items-what-the-runner-still-needs), `src/reasoning_heuristics/evals/` |
| Identification engine (mixture fit with a slip model) | Built: cluster bootstrap with percentile and BCa intervals, permutation baselines, error agreement (#17, #24) | `src/reasoning_heuristics/identify/` |
| Recovery harness (fake models with planted mixtures) | Built and run on every unit at 5, 10, 20 and 40 items per cell (#24, #27). The gates pass, with both nulls, only on C E2 colouring and A/H E5 SAT at 20 and 40, and on A/H E5 colouring and C E5 SAT with a given state at 40; knapsack's mixture passes at 20 and 40 | [RECOVERY.md](RECOVERY.md) |
| Trace pipeline (codebook, parsers, LLM coder, faithfulness probes) | Started: a rule-based parser for colouring traces and an LLM coder for the reasons given before IMPOSSIBLE (#72). The faithfulness probes exist as specs (A/H E8, B4/C4 E7, C E6, D/F E8) and wait for runner support | SCOPE §4 item 6, [TRACES.md](TRACES.md) |
| Model runs | Smoke, dev and pilot runs done for gpt-oss-20b, gpt-oss-120b, Qwen3-14B and Qwen3-32B (#15, #18–#31, #34), on the ten Stage 1 evals; every run scored with scorer-1.5.1 (#32, #34). None yet on the 44 evals added on 2026-12-02. About $29 spent in all, every call listed in the ledger | `data/runs/`, `data/runs/LEDGER.md` |
| Analysis and results page | Fits, predictive checks (including a distance-profile check), error agreement against permutation chance, descriptive counts, and a self-contained HTML page with hand-written claims | `analysis/prelim_2026_11_18.py`, `analysis/results_page.py`, [results page](results/2026-11-18-results.html), [findings](results/findings.html) |
| Phase 2 (mechanistic interpretability) | Gated on behavioural evidence | SCOPE §8 |

## What the first data say (2026-11-18, preliminary)

The [results page](results/2026-11-18-results.html) has the numbers, intervals, chance levels and strength labels. In brief:

- **Some errors carry greedy signatures.** On colouring, a wrong colouring that equals any member's is usually first fit in the listed vertex order (40–99 per run, against about 1 from a random-order first fit). On knapsack, gpt-oss's wrong packings often equal a greedy rule's, but mostly because they are near-optimal; the part specific to greedy is modest.
- **The thinking condition matters most.** Qwen3 is correct far more often in the thinking condition than in the direct one, which also differs in token cap, system prompt and sampling, and its wrong colourings are often listing-order first fit's. That fits the priors' "truncated exact search, seeded by greedy", though answers alone cannot show the search.
- **The mixture model rarely fits.** Of 24 fits, 14 have the slip rate at its cap, and only 4, all near ceiling, pass every predictive check (6 without a check added after seeing the data). The near-miss noise model is the weak link (see Open decisions).
- **Effort removes the errors in gpt-oss.** At high effort gpt-oss gets nearly everything it finishes right. Paired by item on dev, of the 542 items gpt-oss-20b got wrong at low effort, 190 become correct, 347 run out of tokens and 4 stay wrong. That includes the 3-colourable graphs it called impossible. The two runs differ only in the effort setting.
- **False impossibility.** gpt-oss and Qwen3 in the thinking condition often call 3-colourable graphs impossible (C E5), and gpt-oss-20b at low effort often calls satisfiable formulas UNSAT. The give-ups are as common on control items, where list-order greedy succeeds, as on the items where it gets stuck.
- **Textbook transfer.** Under a redefined connective (A/H E5 entailment), gpt-oss-120b at low effort mostly answers the textbook problem; a reworded restatement just before the question fixes most of it (retention or clearer wording; not yet separated).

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
2. **Review the items.** Rebuild the review page from the regenerated items, then mark the 50 items keep, fix or drop. The marks become generator changes, not edits to single items. The 44 evals added on 2026-12-02 need the same review.
3. ~~Build the runner.~~ Done (#8): a thin custom OpenRouter runner, as SCOPE §4 specifies, with thinking and direct conditions and one versioned scorer.
4. ~~Build the identification engine and recovery harness.~~ Done (#17, #24, #27); see RECOVERY.md for where the gates pass.
5. ~~First runs.~~ Done: smoke, dev and pilot runs (#15, #18–#31, #34), with preliminary results (#28, #29 and the results page). Still to do: calibrate sizes so the hardest cell scores 40–80%, and freeze. The noise model is decided: KEQ-r (2026-11-19, #50; Open decisions).
6. **Pilot and power analysis.** The Stage 2 generators (SCOPE §5) are built (2026-12-02).

## Open decisions

- **Decided 2026-12-01 (Andrew):**
  - **Generators for all 50 evals**, built by parallel agents, with evals added for any heuristic family the taxonomy review finds missing. Done 2026-12-02: 54 evals ([GENERATORS.md](GENERATORS.md)). Four evals came from the review's proposals: A/H E10 and D/F E9, E10 and E11, all merged.
  - **Heuristic classes:** the families get a coarser class by origin (simple answers such as default and random; graph theory; logic and SAT; and so on), shown in the overview report's appendix. A research review checks for missing sophisticated families.
  - **A results document** for Andrew: the heuristics, the evidence for each, and the theory of why models might use them. It also goes into the overview report as a preliminary results section.
  - **Budget +$20 (to $60; about $30 left)** for four steps:
    1. code the stored reasoning traces;
    2. the per-item (N-sample) likelihood;
    3. targeted items where the heuristics disagree;
    4. a pre-registered rerun on fresh items, two samples per item.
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
