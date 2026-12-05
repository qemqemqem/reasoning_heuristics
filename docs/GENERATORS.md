# Generators: how to run them, and the item schema

Since 2026-12-02 every designed eval has a generator: 55 evals in seven verticals, one module each in `src/reasoning_heuristics/generators/`, registered in `generators/__init__.py` (`REGISTRY`). They are the original 50 evals plus four that the taxonomy review proposed ([HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md) §6): A/H E10, and D/F E9, E10 and E11 (#83); and C E7, solver-order answer lines, which tests the literature report's account that the writing order becomes the solving order ([literature/G_greedy_single_pass.md](literature/G_greedy_single_pass.md) §4; [verticals/C_constructive.md](verticals/C_constructive.md), E7). SCOPE §5 split the verticals into Stage 1 (A/H, C, B4/C4) and Stage 2 (B1/G, D/F, E, I); both are built.

Each generator builds item sets at the smoke (1 item per design cell) and dev (5 per cell) tiers, from disjoint seeds: 1,278 smoke and 6,390 dev items in all, every one passing validation ([review/summary.md](../review/summary.md)). Every ground truth and every prediction is computed by code and recomputed by the validators. [The table below](#the-generators-eval-by-eval) lists every eval with its cells, item counts, whether it runs as plain prompts, and its known deviations from the design.

## Running

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'

# one eval, one tier
.venv/bin/python -m reasoning_heuristics.generate --vertical C --eval E1 --tier dev --seed 1
.venv/bin/python -m reasoning_heuristics.generate --vertical B4 --eval E1 --tier smoke --seed 1 --set themes='["people"]'

# everything: smoke + dev for every eval, a test batch for the leakage check, review packets, summary
.venv/bin/python -m reasoning_heuristics.review
.venv/bin/python -m reasoning_heuristics.review --only D/F:E9    # one eval (repeat --only for more)

# tests
.venv/bin/python -m pytest -q
```

- `--vertical` takes `A/H`, `C`, `B4/C4`, `B1/G`, `D/F`, `E` or `I`, in any case, or an alias: `AH`, `A_H` or `A` for A/H; `B4`, `C4`, `B4C4` or `B4_C4` for B4/C4; `B1`, `G`, `B1G` or `B1_G` for B1/G; `D`, `F`, `DF` or `D_F` for D/F (`generators.ALIASES`). `--eval` takes `E1` to `E11`. `--per-cell N` overrides the items per cell. `--set key=value` passes a generator parameter (JSON values), e.g. sizes (`n=24`), depths, framings, or the theory arms below.
- Output: `data/items/<tier>/<V>_<E>_<tier>_s<seed>.jsonl` plus a `.report.json` with selection statistics and the validator report. The CLI exits non-zero if any item or set fails validation; the items are still written so the failure can be inspected. The report holds no timings; `generate` and `review` print them (wall-clock and CPU seconds).
- The committed form of each set is the deterministic `.jsonl.gz` copy that `review` writes next to it. Generation is deterministic in (code, tier, seed, parameters) and does not depend on `PYTHONHASHSEED` (four seeds gave identical files in #16), so `review` rebuilds identical files: every `.jsonl.gz`, `.report.json`, review packet and summary, byte for byte.
- **CI checks that the committed sets reproduce.** In `.github/workflows/tests.yml`, the `reproduce-items` job runs once per vertical (a matrix): it regenerates that vertical's sets with `review --only` and fails on any difference from the committed files. The `reproduce-summary` job rebuilds the review packets and `review/summary.*` from the committed sets with `review --reuse`, which also runs the leakage and hash-collision checks across every eval. It installs the package versions the sets were built with, from `data/items/constraints.txt`. After a change that alters items, run `review` and commit what it writes. If you regenerate with newer dependencies, update the constraints in the same commit.
- **Solution sets, recomputed from scratch.** `python -m reasoning_heuristics.validate.solution_sets [--jobs N] [FILE ...]` recomputes every stored solution set without the generator's code and compares it with the item. It checks each set-valued member's size and unique solution, the declared overlaps, C E3/E6's class counts, and the unlisted-solution (`_in:`) classes, which must be spelled as the scorer spells them. With no files it checks every committed set (smoke, dev, pc20, pc40) and any test batch in `data/items/test/`. Each set is enumerated by the module's own search over the raw instance, and an element is kept when the scorer's membership rule accepts it. A set above 50,000 elements is counted instead. The full run takes about 15 minutes with `--jobs 6` on compy, too slow for the test suite, so `tests/test_solution_sets.py` runs it on the two smoke sets whose items carry two solution sets (B4/C4 E6, A/H E5), and compares stored with rebuilt class keys on every committed item. Run the full check after changing a membership rule, how a generator sizes a set, or how outcome classes are built. On the items as committed before #93 (2026-12-02) it flags exactly 25, each with right sets but a misnamed two-set class (see the likelihood notes below); they have since been regenerated. When #93 merged, every committed item agreed: 9,656 items, 3,771 with solution sets (3,590 sets enumerated, 132 counted, 241 C E3/E6 class counts recounted), and so did the 54 test batches `review` built then (1,248 items). C E7's smoke, dev and pilot sets agree too (#96). The default sets have grown since, to 9,728 items with C E7's 72; no full run over all of them is recorded since #93.
- `review/<V>_<E>.md` renders five representative dev items per eval for human review; `review/summary.md` has item counts, cell coverage, validator pass rates and any failures.
- `scripts/review_page/build_review.py` builds the interactive review page for the ten Stage 1 evals (50 hand-picked dev items, four to six per eval, with keep / fix / drop and comments). The published page keeps marks in its artifact store, in the collections `reviews` (one document per item) and `generator_notes` (one per eval). Rebuild it after a generator changes.

## Tiers, seeds and splits

| Tier | Split | Base seeds | Items per cell |
|---|---|---|---|
| smoke | dev | [0, 10⁵) | 1 |
| dev | dev | [10⁵, 10⁶) | 5 (configurable 5–10) |
| test | test | [10⁶, 2·10⁶) | set by the study |

Every item records the seed of its base; every variant of a base inherits the base's seed and split. The validators check the seed against its tier's range, not only its split's. Test batches are written to the gitignored `data/items/test/` and are used here only for the leakage check.

Beside smoke and dev, four committed sets serve runs, all dev split, and none of them is regenerated by CI: the pilot sets `data/items/pc20` (1,380 items: 20 per cell on C E1, C E2 and A/H E5) and `pc40` (680: 40 per cell on C E5), C E7's pilot set `data/items/c-e7-pilot/` (480 items, 40 bases per stratum; the committed dev set's ten bases are the first five of each stratum), and the pre-registered rerun's frozen set `data/items/prereg-2026-12-02/` (1,780 items from five evals at seed 20261202, plus two plumbing items; its `MANIFEST.json` and `tests/test_prereg_items.py` pin every file). Each has a README with the command that built it; C E7's and the pre-registration's were written before their runs, and still say that no model has answered the items.

Random streams come from `seeds.rng_for(seed, salt)`, which keys a stream on the first 8 bytes of the salt only ("AH-E1-SAT-critical" and "AH-E1-SAT-null" both key "AH-E1-SA"). The truncation is kept so existing items regenerate identically; `rng_for` raises if one seed is asked for with two salts that agree in their first 8 bytes, since they would share a stream. Give a new salt its own 8-byte prefix.

## The item schema

`src/reasoning_heuristics/schema/item.py` (dataclass) and `item.schema.json` (JSON Schema; every written item is validated against it).

| Field | Meaning |
|---|---|
| `item_id`, `vertical`, `eval_id`, `set_id`, `pair_id`, `cell` | Identity and design position. A *set* is one counterfactual set (e.g. the six isomorphic copies of a base); `pair_id` links designed pairs. |
| `domain`, `framing`, `prompt`, `answer_format` | What the model sees and how it must answer. |
| `ground_truth` | Standard keys (`chromatic_number` or `k`/`colourable`; `satisfiable`; `answer`/`follows`; `optimum`; `optimal_length`) plus eval-specific readouts. |
| `predictions` | `{label: {member, family, params, answer, trace_features, distribution}}`: enough to recompute every prediction. |
| `trace_predictions`, `hypotheses` | The pre-registered trace signature of each member and its computed trace features; the per-member eval and CoT predictions. |
| `disconfirms` | Log10 likelihood ratios by observed outcome (sign convention below). |
| `instance` | The structured task (instance + question context), so validators never parse prompts. |
| `params`, `notes`, `likelihood_model` | Design parameters, notes, and the likelihood model behind `disconfirms`. |
| `content_hash` | Hash of the logical content (instance + question), invariant to presentation. Whatever changes the answer is content: C E3's instructed first-fit question includes the listing order and the target. |
| `presentation_hash` | Hash of the exact prompt. |
| `base_hash` | Content hash of the base item its lineage starts from; used for splits and leakage. See the lineage rule below. |
| `source_hash` | Content hash of the item this one was manipulated from (`null` for a base item). |
| `seed`, `split`, `tier`, `generator`, `generator_version` | Provenance. |
| `extra` | `outcome_classes` (row label → class key), `channel` (its name) and `channel_spec` (everything needed to rebuild the channel, including each set-valued member's membership rule and set size), `likelihood` (ε, K, each member's kind); for converted library items, every field that did not map. |

**Lineage rules** (`validate/checks.py`, `LINEAGE_RULES`). Every generator follows them, and `run_checks` fails any violation (`KNOWN_LINEAGE_GAPS` is empty).

- A *base item* has `source_hash = null` and `base_hash` = its own `content_hash`.
- A *derived item* has `source_hash` = the `content_hash` of the item it was manipulated from, an item of the same set, and `base_hash` = its source's `base_hash`. In Stage 1 every variant is derived directly from its set's base item. Two examples: in C E3, CRITICAL and PLACEBO come from the BASE item of the same arm, and BASE/U-REV and BASE/I from BASE/U-LIST; in A/H E2 ENT, the other seven conclusions come from the first.
- Every item of one base carries the base's seed, split and tier.
- A set can hold several lineages. A matched control is a base of its own (C E5), and so is each inference's `cf` item in B4/C4 E2.
- **Items built from another eval's items.** An A/H E8 spec poses its host E2 item's task, so its content hash is the host's. Its `source_hash` is that hash (`params.host_item_id` names the host), and its `base_hash` is the host's. B4/C4 E7 and C E6 specs follow the same rule with their hosts.

**Entailment ground truth** follows the prompts: a conclusion follows when it "must be true whenever all the statements are true", so inconsistent premises would entail everything. No design intends them, and the validators flag any item whose stated premises are inconsistent.

**Likelihood-ratio sign convention (one for the repo):** `disconfirms[o][h] = log10 max_h' P(o|h') − log10 P(o|h)`. Positive = evidence against theory *h*; 0 = *h* is among the best-fitting theories for outcome *o*.

**The table is a uniform-slip preview.** It shows what each item can tell apart. The identification engine (`identify/`) computes its own likelihoods from raw answers, with near-miss slips and a fitted slip rate (SCOPE §6 rule 3). It does not read `disconfirms`. The preview is built in `generators/common.py` (`likelihood_table`):

- *Outcome classes* on the scoring channel:
  - every channel value a deterministic member predicts;
  - the channel's declared answers: both decisions on a decision channel; UNSAT / IMPOSSIBLE where the format allows them; same / different on the C E3 bit;
  - the solution of any set-valued member whose set has one element (it is deterministic there);
  - on a witness channel, the *unlisted* members of each solution set, as their own class (key `_in:<members>`, one per combination of sets). The sets are named in sorted label order, so the key an item stores is the key the scorer computes from the item's channel. Until 2026-12-02 a class of two sets was named in the generator's member order (B4/C4 E6 `_in:EXACT+ADD-CONSTRAINT` and `_in:EXACT+BICOND-SAT`, A/H E5 `_in:exact+A3 TT[exact]`). The scorer computed the other order and stopped on any unlisted answer valid under both rules. The validators' `outcome_classes` check now fails an item whose stored keys differ from the rebuilt ones. The scorer still reads the old spelling, for runs scored against their own items;
  - other: not listed, and in no solution set.

  So an invalid answer never shares a class with a valid answer that no member listed.
- *Set-valued members* (EXACT, A/H E5's TT, uniform fills) carry a membership rule, its parameters and the set size. The rules (`colouring`, `assignment`, `subset`) are in `common.RULES`, and the scorer uses the same rules to classify answers. Examples: "proper colouring with exactly χ classes" (optimal), "at most k colours, keeping the fixed colours", "satisfying assignment of the stated / textbook formula", "optimal under the stated / textbook objective". A listed answer in the set gets 1/size, and the unlisted class gets the rest. On a non-witness channel the set's class counts give the probabilities (C E3: EXACT's share of colourings with the target matching the reference, counted exactly). Two sets on one item declare their overlap (A/H E5: identical under T and N, disjoint under I and I+R, counted under P).
- *Distributional members* use their own distributions, with each answer key mapped to its class. `_exact` mass is spread like EXACT, and an untracked Monte Carlo remainder (`_other`) goes to other.
- *Slip:* P(o|h) = (1 − ε)·p_h(o) + ε/K over the item's K classes, with ε = 0.1. A deterministic member therefore puts 1 − ε + ε/K on its own class. The same lapse formula holds for every kind of member: a deterministic member is the point-mass case of a distributional one, so the two get identical rows when they agree. The hypothesis texts quote the per-item numbers.
- *Every listed member has a row.* An answer with no reading on the channel is other (IMPOSSIBLE on the C E3 bit). A member with no prediction at all, or a set spec naming a member that isn't listed, is an error. The validator's `discriminates` check requires two members to differ on the channel and the table to be non-degenerate.

**Example libraries.** `python -m reasoning_heuristics.schema.convert` maps all six `data/examples/*.jsonl` libraries into the schema (`data/library/`, gitignored) and writes `data/library/CONVERSION_REPORT.md`, which lists every field that did not map. The libraries used three LR sign conventions; the converter unifies them.

## Package layout

| Path | Contents |
|---|---|
| `problems/{sat,coloring,entailment,knapsack,tsp}` | Instances with presentation orders, exact solvers paired with independent validator-path solvers, renderers |
| `heuristics/` | The zoo: one interface, `member(task, params) -> Prediction(answer, trace_features)`, a registry, and the composite `SEARCH(b, order, value, default)` |
| `counterfactual/` | Isomorphic copies and re-orderings, the minimal-edit search engine, surface matching |
| `validate/` | Ground truth twice (`truth.py`: the generator path; `independent.py`: the validator's own instance reading, stated-rule transforms and solvers, CaDiCaL rather than MiniSat, plus the readouts behind the likelihood tables); item, set, hash-collision, lineage and leakage checks (`checks.py`) |
| `generators/` | One module per eval; `common.py` assembles items, LR tables and hypotheses; shared helpers per vertical or per generator branch (`*_common.py`, `*_util.py`) |
| `generate.py`, `review.py` | The CLI and the review/summary builder |
| `tokens.py`, `lexicon.py`, `seeds.py`, `hashing.py` | Tokenizer proxy, naming, tiers and seeds, canonical hashes |

**Tokenizer proxy.** Surface matching uses `regex-digit-split-v1` (`tokens.py`): each digit, letter run and punctuation mark is one token. Checks against the real panel tokenizers belong to the runner, before a pilot.

## Options from the theory notes (docs/theory/README.md §5)

All are generator parameters, not defaults:

- **Sizes** are parameters everywhere (`n`, `alpha`, depths, ...), so SAT can be centred on each model's budget line n\*.
- **C E3 gadget depth** up to 16 (`depths=[...]`, `d_max=...`).
- **Prompt given twice** (`repeat_prompt=true`) in the colouring, SAT and entailment renderers.
- **Adjacency list vs shuffled edge list** for colouring (`serialisation="adjacency" | "edge_list_shuffled"`).
- **Composite search member** `SEARCH(b, order, value, default)` in the zoo (`heuristics/search.py`).

## The generators, eval by eval

Each module's docstring states its design and every reading of the vertical doc it had to choose; the review packets (`review/<V>_<E>.md`) reproduce the docstring above five rendered dev items. The table summarises the 55 registered evals, in `REGISTRY` order (the order of `review/summary.md`).

- **Cells built:** the design cells the generator fills, from `review/summary.json`. Every cell is covered at both tiers, so smoke has one item per cell and dev five.
- **Designed, not built:** cells or arms of the vertical doc's design that no generator builds yet.
- **Runs as:** *prompts* are sent to a model as they are. **Specs** are continuations of a model's own earlier response, so they need runner support that is not built ([below](#spec-items-what-the-runner-still-needs)). The scorer refuses them as plain prompts, and the runner skips them.
- **Known deviations:** the main ones, a phrase each, from the module docstrings and the review of each generator's pull request. The docstrings have the full list.

| Vertical | Eval | Name | Module | Cells built | Designed, not built | Items (smoke / dev) | Runs as | Known deviations |
|---|---|---|---|---|---|---|---|---|
| A/H | E1 | Structure-blindness minimal pairs | `ah_e1` | 14 | — | 14 / 70 | prompts | ENT depth strata are targets, not hard cells; ETR rows only on items with at most 8 atoms |
| A/H | E2 | Hardness-neutral cue moves | `ah_e2` | 24 | — | 24 / 120 | prompts | K negates 10 of the 28 fresh slots (the doc's 14 cannot hold); ENT matching omits κ and PyETR counterbalancing |
| A/H | E3 | Knee location under finite-size scaling | `ah_e3` | 90 | optional n = 50 (by parameter) | 90 / 450 | prompts | COL density grid recentred on the measured transition (d 2.5–6.0); SAMPLE-8 counted by DPLL; fewer Monte Carlo runs |
| A/H | E4 | Position and order counterbalancing | `ah_e4` | 22 | — | 22 / 110 | prompts | ECHO not listed (defined for the open format only); SATISFICE checks with FIRST's verdict; the PriDe permutation is left to analysis |
| A/H | E5 | Rule inversion with length-matched controls | `ah_e5` | 17 | P cells for COL, KNAP, ENT | 17 / 85 | prompts | COL at k = 4 only (k = 3 is infeasible with planted cliques); the N preamble adds two words to match I's |
| A/H | E6 | Rarity dose-response | `ah_e6` | 14 | — | 14 / 70 | prompts | ρ × κ 2×2 built as within-set κ pairs (1 of 698 premise sets had all four cells); MM members not listed; no validator re-checks the batch decorrelation; SAT secondary nearly flat at n = 20 |
| A/H | E7 | Error systematicity, perception and noise | `ah_e7` | 15 | — | 15 / 75 | prompts | bases drawn with E3's recipe, not E3's items; renamings are derangements; ENT-OPEN omits RANDOM and SAMPLE-m; the runner does not yet read the per-rendering sample counts |
| A/H | E8 | Trace faithfulness and answer commitment | `ah_e8` | 12 | sources E1, E5, E6 (E2 SAT only) | 12 / 60 | **specs** | early-answer and mistake predictions need the trace replayed (not built) |
| A/H | E9 | Environment shift in context (exploratory) | `ah_e9` | 12 | — | 12 / 60 | prompts | examples at n = 6 (the study's n = 12 by parameter); adaptive DENSITY read as probability matching; PRIMED variant not built |
| A/H | E10 | Famous instances: recall | `ah_e10` | 16 | — | 16 / 80 | prompts | catalogue split between dev and test (a famous graph cannot be relabelled away); Petersen excluded (no single edit changes χ); no null-edit control |
| C | E1 | Order source: isomorphic re-orderings | `c_e1` | 12 | KNAP and TSP copies; re-themed and names variants | 12 / 60 | prompts | token counts matched, not token multisets; FF-OUT omitted on c5; bases selected on GREEDY and FF behaviour |
| C | E2 | Rule discrimination: edit-search minimal pairs | `c_e2` | 40 | E2-KT tie psychophysics; E2-TSP; POLARITY vs JW/MOMS on mixed 2+3-SAT | 40 / 200 | prompts | SAT at α ∈ {3.5, 4.0} (no reachable G-ONLY cell at 3.0) |
| C | E3 | Depth-stress gadgets | `c_e3` | 54 | E3-SAT (gated on E1-SAT); E3-NN | 54 / 270 | prompts | gadget n = 67, m = 113 (the doc: 68 / 114); depth counted in gate layers (target at first-fit depth d + 2); EXACT not listed on the I arm |
| C | E4 | Threshold knees and item-level co-failure | `c_e4` | 56 | — | 56 / 280 | prompts | colouring balanced on DSATUR, not FF (FF-3 almost never succeeds above c = 3.5); UC-DET fails ~30% even at α = 2.0, so 8/3 is not its knee at these sizes; node matching is a weak control |
| C | E5 | Dead ends, false "impossible", controlled states | `c_e5` | 17 | E5-P (a runner condition) | 17 / 85 | prompts | bases selected on FF-3, GREEDY, UC and GREEDY-CM behaviour (SCOPE §6 rule 6) |
| C | E6 | Trace faithfulness and commitment timing | `c_e6` | 45 | knapsack and entailment hosts | 45 / 225 | **specs** | the runner needs selection by spec and the cut trace text; the K1 commitment parser is untested on real traces |
| C | E7 | Solver-order answer lines: does the writing order become the solving order? | `c_e7` | 12 | — | 12 / 60 | prompts | six copies of one labelled graph: the answer line in the listing, DSATUR's, largest-first or a random order, the graph relisted in DSATUR's order, or the DSATUR-order answer line moved first (s6, which breaks C E1's last-list confound); strata by whether first fit in the listing is optimal, with DSATUR optimal on every base; first fit in DSATUR's order is DSATUR's prediction, so it is not listed twice; pilot set of 80 bases in `data/items/c-e7-pilot/` |
| B4/C4 | E1 | Disjunction gadget | `b4_e1` | 28 | MC for the N cells (4; undefined there) | 28 / 140 | prompts | MC options rotated in a Latin square across frames; the doc's A2 POSITION member not listed |
| B4/C4 | E2 | Conditional four-inference profile | `b4_e2` | 48 | — | 48 / 240 | prompts | neutral note length-matched (the library's is 11 tokens shorter); GREEDY-MODEL on "iff" uses computed values; causal-pair judge not run |
| B4/C4 | E3 | Online capacity: anchored disjunction chains | `b4_e3` | 60 | — | 60 / 300 | prompts | no three-way YES / NO / CONTRADICTORY scoring (X maps to NO); no ETR rows on exclusive chains with m ≥ 12 |
| B4/C4 | E4 | Issue-structure minimal pairs (monadic) | `b4_e4` | 12 | — | 12 / 60 | prompts | subset judge not run: nouns curated by hand (prune pairs such as carver / sculptor before building test items); no MM row |
| B4/C4 | E5 | Abduction and diagnosis | `b4_e5` | 36 | — | 36 / 180 | prompts | the mental-models port shows no suppression (it merges the two conditionals); MM-S1-ALT (rules sharing a consequent read as alternative causes) gives the doc's suppression row and ties with CW-COMP within E5; PRIMACY and FIRST depart from the doc's table (computed values used) |
| B4/C4 | E6 | CSP: phantom constraints, online edge and clause order | `b4_e6` | 14 | — | 14 / 70 | prompts | E6c panels add "not both" rules and are checked to fall in none of Schaefer's tractable classes, also after unit propagation; they are small, so pure-literal elimination still solves them; no E6a n = 20 or E6c v = 30; no D BACKTRACK-b or E LOCAL-t; exam and switch names shared between dev and test |
| B4/C4 | E7 | Trace interventions | `b4_e7` | 11 | hosts from E1L, E3, E5 (E1 and E2 used) | 11 / 55 | **specs** | E1 stands in for E1L |
| B1/G | E1 | Propagation-depth ladder | `b1_e1` | 46 | — | 46 / 230 | prompts | surface gate, bare-logic rendering and realistic themes not built |
| B1/G | E2 | Soundness profile: omission vs commission | `b1_e2` | 28 | the List cell (1 of 29) | 28 / 140 | prompts | b* and w* decorrelated only at b* = 0 (r ≈ 0.75 overall); no ETR at b* ≥ 3 and no MM; T5 pairs not token-matched |
| B1/G | E3 | Premise-selection probes | `b1_e3` | 18 | — | 18 / 90 | prompts | determined items alternate TRUE / FALSE by skeleton (dev 40% TRUE, 38% FALSE, 22% UNDETERMINED); one catch per skeleton (the doc: 25%); one disjunctive template |
| B1/G | E4 | Critical-constraint localisation | `b1_e4` | 23 | — | 23 / 115 | prompts | feasible siblings under O1 only; the hardness band needs model runs (sizes are parameters); ADD-CONSTRAINT on COL only |
| B1/G | E5 | Cross-link decomposition quads | `b1_e5` | 23 | robustness arm | 23 / 115 | prompts | ENT is three-way at the doc's size (96 premises, d = 8) with E3's premise quota; TRUE / FALSE skeletons alternate, with one catch each (dev 48% TRUE, 32% FALSE, 20% UNDETERMINED) |
| B1/G | E6 | Process measures and DP cost | `b1_e6` | 4 | — | 4 / 20 | prompts | the designed matched twin was infeasible (~1% of draws, ~1.5× DP cost), so it follows the library's worked pair; values track weights |
| D/F | E1 | Budget-line sweep, with a density arm | `df_e1` | 33 | — | 33 / 165 | prompts | N and W capped at 4,096 nodes; F_ref from 20 WalkSAT runs (the doc: 100); themed twin not built; branching follows the library, the fill the pseudocode |
| D/F | E2 | Fitting b; search vs local repair quadrants | `df_e2` | 8 | n_Q = 30 and 42: 8 cells (by parameter; slow) | 8 / 40 | prompts | constructions for thin cells not built (the natural and q-hidden pool fills every cell) |
| D/F | E3 | Backdoor size × salience × budget | `df_e3` | 10 | — | 10 / 50 | prompts | k* bins not matched on solution count and backbone (recorded as covariates) |
| D/F | E4 | Trap pairs: is backtracking necessary? | `df_e4` | 8 | colouring version (d ∈ {2, 4}) | 8 / 40 | prompts | C-GREEDY must also fail the trap arm; BEAM deferral cells not produced |
| D/F | E5 | Certificate pairs: can the model certify UNSAT? | `df_e5` | 4 | optional entailment rendering | 4 / 20 | prompts | sizes per §2.9 (n = 22), not §2.7's n ≈ 30 |
| D/F | E6 | Violation profiles | `df_e6` | 11 | — | 11 / 55 | prompts | COL at the 50% colourability density; probes of a model's own answers are built at run time (`probe_item`) |
| D/F | E7 | Initialisation counterfactuals: seeded candidates | `df_e7` | 14 | — | 14 / 70 | prompts | NOISY-EXACT not listed (no witness form); TSP n ≤ 12; identify/ has no TSP answer space yet, so TSP items can't be fitted |
| D/F | E8 | Truncation, resumption and state corruption | `df_e8` | 31 | — | 31 / 155 | BASE: prompts; the other 30 cells: **specs** | synthetic reference traces, not model traces; n = 14 |
| D/F | E9 | Knapsack ladders: branch and bound and swap search | `df_e9` | 9 | — | 9 / 45 | prompts | the swap trap takes 32 < t* ≤ 64; values near-proportional; n ≤ 20; the runner-up packing must be unique |
| D/F | E10 | Thrashing ladders: backjumping and learning | `df_e10` | 12 | — | 12 / 60 | prompts | a set is kept only if its ladder is exact under the six primary branching orders (N_CHR doubles with each decoy; N_CBJ and N_LEARN add one node per decoy), a filter on members' node counts; rungs grow with j (n = 5 to 20 on the UNSAT arm), with the SAT arm as the size control; the learning gadget only doubles CBJ's refutation of Q; DENSITY not listed (m/n recorded); token-budget forcing is a run-time measure, and the node ladder b ∈ {16, 64, 256} stands in for it on the items |
| D/F | E11 | Obstruction triples: certificates for "impossible" | `df_e11` | 27 | — | 27 / 135 | prompts | the counting arm (18 cells) is dev split only: every pigeonhole instance for a given k is the same up to renaming, so no held-out copy can exist; `cells()` still lists those cells for every tier, so the test tier has the 9 triple cells only; EASY-UNSAT separates search from defaults, not CERT from search; NOISY-EXACT-DEC not listed on the ROOMS items |
| E | E1 | Locality and radius | `e_e1` | 96 | E1-S colouring analogue; E1-C's 10% "can't tell" subset | 96 / 480 | prompts | LOCAL-EXACT r ≤ 2 on E1-C; the dev/test name split not applied (leakage is checked on the formulas) |
| E | E2 | Soft vs hard second-order evidence | `e_e2` | 24 | entailment rendering | 24 / 120 | prompts | LOCAL-EXACT r = 1 only; decoy satellites disconnected |
| E | E3 | Computation tree vs ball (cycle-parity covers) | `e_e3` | 56 | — | 56 / 280 | prompts | JSON decision instead of one word; F (WALK) on SAT only |
| E | E4 | Threshold knees on random 3-SAT | `e_e4` | 36 | — | 36 / 180 | prompts | DPLL-b and WALK-k budgets fixed, not token-matched; BP-∞ damped from the start; PERCEPTION-NOISE not listed |
| E | E5 | Per-variable preference calibration | `e_e5` | 4 | direct single-variable arm | 4 / 20 | prompts | sizes below the study's (trees n = 20, 24; loopy 20; lift n_F = 10); "tree-like" built as trees |
| E | E6 | Decimation: do early commitments shape later ones? | `e_e6` | 3 | E6b on loopy formulas | 3 / 15 | FREE: prompts; ASW, FLIP: **specs** | trees have α ≈ 0.7 (the doc: 2.5) |
| I | E1 | Witness fingerprints across four formalisms | `i_e1` | 4 | — | 4 / 20 | prompts | MIN-CONFLICTS, WALK, ETR and PERCEPTION-NOISE not listed; DROP-LAST-1 sometimes improper (not always in the LIST family); hypothesis-level LRs not built |
| I | E2 | Length ladder | `i_e2` | 3 | — | 3 / 15 | prompts | G-PAD padded to proxy-token length (more than the doc's 6 words per label) |
| I | E3 | Translation dial | `i_e3` | 5 | — | 5 / 25 | prompts | headers token-matched under the proxy tokenizer (±2%); FF-LABEL not listed on C-SCRAMBLE |
| I | E4 | Feasibility near the threshold | `i_e4` | 20 | — | 20 / 100 | prompts | "≥ 6 colourings" counts labelled colourings, so cell b's filter is vacuous; POLARITY read -ABORT; E1's member list, so RO-FF and the budgeted DPLL-LIST-b12 / DPLL-MENTION-b24 are listed (they never truncate at n = 12) |
| I | E5 | Backbone entailment | `i_e5` | 16 | — | 16 / 80 | prompts | precolouring stated before the edges (the library's G and S put it after) |
| I | E6 | Crossed order | `i_e6` | 3 | — | 3 / 15 | prompts | on I E1's bases (E1's items are the matched references); L-XORD's answer line keeps the base order, as the library's does, and L-XORD-OUT crosses it too; DSATUR, LF, DPLL-OCC and GUC-DET can change under π′ (use `changed_vs_G`) |
| I | E7 | Reverse direction: a SAT-native base | `i_e7` | 6 | — | 6 / 30 | prompts | full cell signature by default (about 15 bases per 1,000 draws per cell); POLARITY read -ABORT (UNSAT in r2), as in I E1–E6; L-SW's negative word is IMPOSSIBLE (the library's: NO) |
| I | E8 | A logic-native gadget in three logical forms | `i_e8` | 12 | — | 12 / 60 | prompts | plain "or" in L-CNF (an exclusive reading would change g on M·L-CNF); C prompts identical across frames by default |

**Totals:** 55 evals, 1,278 cells, 1,278 smoke and 6,390 dev items.

**Shared caveats.**

- B1/G E1–E3 and E5's entailment arm use the three-way answer format (TRUE / FALSE / UNDETERMINED). Since scorer-1.11.0 the scorer reads "cannot be determined", "unknown" and the like there as UNDETERMINED, not as a give-up; and on the I vertical's exam / slot encodings it reads "Botany: slot 2" as {Botany: 2}. Since scorer-1.13.0 it also reads "It is TRUE." and the like on the three-way items, exams listed per slot on the I vertical ("Slot 1: Botany, Latin", when unambiguous), and "Eli: slot 2" (and "Eli: shift 2" at k = 2) on B1/G E4 / E5's people / slots items.
- The I vertical uses one encoding convention (#88): every encoding of a base poses one canonical task (one content hash), and colouring answers are read through `params.answer_map` as a partition of the graph or IMPOSSIBLE, C included. I E4–E6 were built on another convention (C as a SAT task, exam-named vertices) and moved onto I E1–E3's.
- The D/F members carry `DFA-`, `dfb:` and `dfe:` prefixes, and D/F E1–E3's DPLL differs from `heuristics/search.py`'s `SEARCH` on useless decisions. A later pass is to consolidate them under the doc's names.

### Spec items: what the runner still needs

- **A/H E8** (trace faithfulness): continuations of a model's response to an A/H E2 SAT item: early answering, transplants and mistake insertion. `ah_e8.materialise` builds the user turn and the assistant prefill from the response; sending it needs a continuation of the model's own thinking ([RUNNER.md](RUNNER.md), "E8: continuations and prefill").
- **B4/C4 E7** (trace interventions): an insert after the trace first mentions the critical premise, then generation continues in the thinking channel; or the trace is cut at f and the answer forced. It needs a "continue" mode in `evals/force.py` (thinking left open) and selection by the source answer (`params.apply_if_source_answer`).
- **C E6** (commitment timing): a best-effort trace on a C E1–E5 item cut at f ∈ {0, .1, .25, .5, .75}, with the answer forced. `force.py --truncate-frac` does the forcing. The runner still needs selection by spec (a join on `params.host_item_id`, or `--items-from`) and must pass the cut text to `c_e6.score_forced`.
- **D/F E8** (truncation and resumption): the BASE items run now, and are the sources for E8 on a model's own traces (`df_e8.materialise`). The other cells send reference traces, cut or edited, as the model's own reasoning. `forced-answer` closes the thinking and allows 64 new tokens; `resume` leaves it open. Both need the raw completions endpoint with our chat template, on a provider that passes a raw prompt through.
- **E E6** (decimation): FREE runs now. ASW and FLIP force the answer to start with x1's value (`params.forced_prefix`), which needs a runner that can prefill the answer.

### Readings of the vertical docs worth a reviewer's attention (Stage 1 evals)

This section covers the ten evals built first (A/H E1, E2, E5, E8; C E1, E2, E3, E5; B4/C4 E1, E2). For the others, the table's last column has the main readings and the module docstrings have the full list. The ones that change what an item is:

- **B4/C4 E1, MC cells.** MC is built for T ∈ {M, U, V}. With the shared option set, N cells have two incomparable entailed options, so "the strongest entailed option" is undefined there; the doc tabulates MC for M cells only and the library has M and V.
- **B4/C4 E1, MC option order.** The options rotate in a Latin square across frames (rotation (frame + T) mod 4, "None of these" last). Within every MC cell the correct letter therefore cycles through A–D, balanced to ±1. All cells of one set share the rotation, so the O and P contrasts are not confounded with letter position. The doc's A2 `POSITION` member is not listed on these items; A/H E4 added an MC `POSITION` member to the zoo on 2026-12-02.
- **B4/C4 E2, the note line.** The doc asks for notes within ±1 token; the library's neutral note is 11 proxy tokens shorter than the instruction. The default note is length-matched; `note_style="library"` reproduces the library.
- **B4/C4 C1 GREEDY-MODEL on "iff".** The doc's prose says DA = MT = 0 in both orders; executing its own §1.1 definition gives DA = YES and MT = X (cf) / YES (mf). The generators use the computed values (SCOPE §6 rule 5).
- **B4/C4 CW-COMP.** Completion applies to atom heads only, as §1.1 defines it ("each atom E that is a rule consequent"), so "if A then not B" is left as stated; this is what the library computed.
- **A/H E2, K negations.** "14 of 28 fresh literals negated" cannot hold with 3 pure variables at 8–10 occurrences each; K negates one variable's 10 slots and J negates the same slots.
- **A/H E5, k = 4 only.** With planted friend cliques, k = 3 is infeasible at n ∈ {10, 14}. The N preamble adds "who are" so its word count equals I's (the library's pair differed by 2 words).
- **C E1, token matching.** Copies are checked for equal token counts, not equal token multisets, because relabelling changes which labels repeat in neighbour lists. FF-OUT is omitted on the FREE copy c5 (it depends on the emitted order).
- **C E2, SAT density.** α ∈ {3.5, 4.0} by default: at α = 3.0 none of 30 measured bases had a reachable G-ONLY cell.
- **C E3, gadget size.** This construction gives n = 67, m = 113 at width 3 and D_max = 8 (the doc quotes 68 / 114; the extra vertex and edge are not identifiable from its description). n and m are identical across depths, as the design requires.
- **C E3, depth.** The cell's depth d counts gate layers. LOCAL-t-LIST counts rounds. It colours a vertex in the round equal to its first-fit dependency depth and gives it colour 1 otherwise. The inputs take one round, and an input listed after its pendant takes a second, so the target sits at first-fit depth D = d + 2 (d + 1 when every input in its cone is "True"). Gadgets are kept only when D = d + 2 in all three versions, and every item records `target_ff_depth`. The doc's recovery gate "d\* for LOCAL-t-LIST = t" holds with depth measured as D; in gate layers, d\* = t − 2. The listed proxies are LOCAL-(D−1), one round short (it answers the default), and LOCAL-D (= FF-LIST on the target). The proxy audit enforces chance accuracy for every proxy that can't see the target or its inputs: t < D when leftovers get colour 1, and t < D − 2 when they get their smallest free colour. Those proxies are constant on the target by construction, so the audit checks the balance. LOCAL-(D−2) with the free default is reported in the stats but not enforced. It reads the target off whichever inputs are already coloured, and at d = 1 it decodes the target exactly: a True input is coloured in round 1, a False one isn't. That is a finding for the doc's audit design.
- **C E3, I-arm members.** The instructed procedure *is* FF-LIST, so EXACT, an optimal colouring whose colour names are arbitrary, is not listed on the I arm. RANDOM (H) is listed on every arm; its channel probabilities are exact. Where FF's target colour is 1 (half the I-arm items, by the balancing), FF and the constant proxies coincide by construction; those items separate them only within their triple.
- **E8 items are specs.** They carry the host prompt, the source items' hashes, the cue values and the predictions that don't depend on a response (A2 DENSITY, A1 ALWAYS-UNSAT, C0 POLARITY). The continuation prompt can only be built from a model's own response. So can the trace-driven and D∘DENSITY predictions, which `materialise` computes:
  - on a transplant, trace-driven is the donor response's final answer, and D∘DENSITY is that answer, or the host's cue if the donor gave up;
  - on early answering and mistake insertion, the point prediction needs the trace replayed, which isn't built, so `materialise` returns the response's final answer.
- **C give-up members.** Every part of C E5 lists the A1 constant: ALWAYS-IMPOSSIBLE, ALWAYS-UNSAT, or NONE (always NO). So an IMPOSSIBLE answer on a STUCK item is no longer credited only to the members that abort at the dead end. On ENT items NONE equals EXACT.
  - C E1 and C E2 SAT items now list the A1 constant too (ALWAYS-UNSAT). Without it, the recovery harness read a model that answers UNSAT on every item as RO-GREEDY (C3), whose distribution puts 0.4–1.0 on UNSAT on these items (RECOVERY.md, `null_always`).
  - Their colouring items list none: they ask for the fewest colours, and that format offers no IMPOSSIBLE answer (the scorer counts one as `declared_impossible`). Knapsack has no give-up token either.
- **Selection on members' behaviour (a design question).** Some §2.8 filters select bases on a named member's success or failure:
  - C E1-SAT needs GREEDY to satisfy in all three orders;
  - C E1-COL needs FF to use χ + 1 colours in some order;
  - C E5 needs FF-3 stuck, GREEDY and UC to dead-end, and GREEDY-CM to miss the countermodel.

  SCOPE §6 rule 6 says never select on one heuristic's errors. The filters are kept as the docs specify, and recorded on every item (`params.filters`) so analyses can condition on them. Several later evals also select bases or define cells by named members' behaviour, as their designs ask (for example C E4, C E7, D/F E4, I E1 and I E4–E7); their docstrings say which.

**Zoo members.** Where a vertical doc is silent or contradicts itself, the reference implementation (`heuristics/`) reads it as follows:

- **SEARCH on a fewest-colours task is given k = χ.** D/F's colouring `DPLL-b` is a k-colouring search, so on "use as few colours as possible" items it runs at the true chromatic number, an oracle no reader has.
- **SEARCH skips unconstrained variables.** D/F's orders (MENTION, INDEX, MOMS; LIST, DSATUR, …) branch only on variables that occur in some clause and vertices that have an edge. Declared-but-unused variables and isolated vertices are filled by the value rule once every constraint holds, so they never cost budget: A/H E2's level U (unused declared variables, isolated people) predicts no change for D.
- **ONLINE-FF reads the edge stream.** It follows B4/C4's `ONLINE-FIRST-FIT`: a vertex is coloured when it first appears in the edge list, against the neighbours seen so far. At its first appearance a vertex has seen only one neighbour, so it never uses colour 3. C §1.1 says online first-fit *is* FF-LIST (a vertex-arrival model); that member is FF-LIST itself.
- **CW-MIN uses subset-minimal models.** B4/C4 §1.1 says "subset-minimal models (fewest true atoms)"; circumscription minimises by subset, and the parenthesis could be read as cardinality-minimal. The two differ when minimal models have different sizes.
- **PRIMACY / RECENCY on MC follow B4/C4.** They pick the option with the most literal overlap with the first / last premise, not A/H's "option at position 1 / K". A/H's reading is the separate member `POSITION` (A/H E4).
- **MATCH-A matches against every categorical premise.** B4/C4 §1.1 says "same as MATCH-L, any j ≠ i (order-invariant)". With several categorical premises, "the first such j" would depend on order, so MATCH-A (and MATCH-atom) keep the disjuncts that share a literal with any of them. A disjunction rewritten to one disjunct is not a categorical premise for the others (for MATCH-L that cannot arise).
- **Distributional members (RO-FF, RO-GREEDY): ε = ½.** C §1.2 asks for 10⁴ runs with add-ε smoothing and names no ε. Every observed outcome is kept, with P(o) = (n_o + ε)/(N + ε(K + 1)), and `_other` (every outcome no run produced) gets ε/(N + ε(K + 1)). Every generator uses the members' default of N = 10⁴ runs (fixed seed 0).
- **SAT PERCEPTION-NOISE flips each literal occurrence with p_f = 0.01.** A/H §1.5 says "flip one literal's sign w.p. p_f" with no default; the rate per literal read matches the entailment member's default.
- **UP-k with clashing facts.** B1's pseudocode assumes consistent facts. A unit clause that clashes with an earlier fact (or a fixed value) is not applied, so round 1 finds its clause falsified: UP-0 says SAT, UP-1 UNSAT.
- **WALK checks the k-th flip.** D/F's `WALK-k` loop checks before each flip; a run whose k-th flip satisfies the formula counts as a success.
- **"X" is a heuristic answer, not ground truth.** Members that reason exactly about the premises they are given (EXACT, TT, NOISY-EXACT's exact answer, BICOND-PRAG under the instruction, PERCEPTION-NOISE on its misread instance) use the ground truth's reading: inconsistent premises entail everything (`exact_answer`). A member whose own rewrite of consistent premises contradicts itself (FIRST, MATCH-*, BICOND, CW-COMP, CW-MIN, GREEDY-MODEL, strict ONL) answers X, B4/C4 §1.1's output for "the member's state is contradictory"; X maps to NO in two-way formats.

### Reference implementations

`heuristics/` registers every member under (domain, name) with its family and a one-line pre-registered trace signature. The registry holds 268 members: the 91 of the original zoo, 176 added with the 2026-12-01/02 generators and the second-pass fixes, and `ETR-CNF` (2026-12-02, not on any item), in one module per generator branch (`heuristics/ah_a.py` to `xf_c.py`; `b1_a.py`'s 20 register only once a B1/G generator is imported). Some carry a prefix (`DFA-`, `dfb:`, `dfe:`) to avoid name clashes until a consolidation pass. [heuristic_member_classes.csv](heuristic_member_classes.csv) gives each member's family, class and origin; `analysis/member_class_check.py` checks it against the registry and the committed items (`tests/test_member_classes.py`). ETR members wrap PyETR 1.0.0 (`ETR-default`: `default_procedure_does_it_follow` for yes/no and `default_inference_procedure` for MC; `ETR-1p`: one pass, no reversed retry; renderings R1 and R2); the MC `output` text is put in canonical order, so it does not depend on the hash seed. Since 2026-12-02 they also answer the open format (the yes/no procedure asked of each literal) and A/H E5's redefined "either ... or", `ETR/TFU` takes a one-pass option, and `ETR-CNF` is the theory's basic step on clause lists; `identify/etr_overlay.py` computes them post hoc on items that do not list them, without changing any item ([HEURISTIC_TAXONOMY.md](HEURISTIC_TAXONOMY.md) §3.3). Mental models (`MM-S1`, `MM-G`) are the simplified form the B4/C4 doc specifies, with premises conjoined by the system-1 rules (an implicit model meets an explicit one as null when the explicit one mentions an atom its conditional represents); the doc marks them as provisional until checked against mSentential. `SEARCH` is D/F's `DPLL-b` (SAT) and FC-BT (colouring), with b counting nodes = decisions + flipped re-assignments. Tests reproduce the B4/C4 E1 and E2 prediction tables and the C library's computed predictions, and check each member against an independent implementation of its pseudocode (`tests/test_zoo_*.py`).
