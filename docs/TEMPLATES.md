# Template members (exploratory)

*2026-11-30. An exploratory addition to the zoo for the direct condition, as a contrast and for completeness. The code is `src/reasoning_heuristics/identify/templates.py` (an analysis-time overlay, off by default) and `analysis/noise_model_eval.py --templates`; the numbers are in [analysis/out/templates/](../analysis/out/templates/), and the tables below come from `analysis/templates_report.py`. No committed result changes: the pre-registered zoo, the items, the M0 and KEQ-r results and the results page are as they were.*

**Why.** The repeat samples showed that Qwen3's direct (thinking-off) answers that match no zoo member recur: two samples of an item give the same unmatched wrong answer 24–49% of the time, where the fitted noise models expect almost none ([NOISE_MODEL.md §4.7](NOISE_MODEL.md#47-recurrence-do-wrong-answers-repeat-as-often-as-the-fitted-model-says)). Many of them are templates: all-true, all-false or alternating assignments, and colourings that ignore the graph. NOISE_MODEL §5.5 item 1 proposed adding deterministic members for them.

**Andrew's framing (2026-11-30):** "Sure, add as exploratory, but I think this exposes that direct answers from nonreasoning agents is not our primary question. So, this is more something we're adding as a contrast and for completeness." The project's question is which heuristics models use when they reason; the direct condition is the contrast arm ([decision](decisions/2026-11-17-direct-answer-arm.md)).

**Summary (reduced settings, §2).**

- **Where templates take weight:**
  - On A/H E5 SAT the four assignment templates take 0.76 of Qwen3-14B's direct answers (π₀ 0.99 → 0.24) and 0.50 of Qwen3-32B's (π₀ 0.99 → 0.50). ε falls from its cap to 0.03 and 0.24.
  - On C E5 SAT, ALL-TRUE with the given values kept takes 0.89 and 0.47. Qwen3-14B answers exactly that on 50 of 120 items.
  - On C E2 colouring, CYCLE (every vertex its own colour) takes 0.21 of Qwen3-14B's answers and nothing of Qwen3-32B's.
  - INPUT-PREFIX matches no answer in any run.
- **The repeated residue:** of the 598 direct-condition items whose two samples repeat an answer no zoo member gives, 120 repeat a template's answer. Leave out knapsack, where none do, and that is 120 of 282.
- **Recurrence still under-predicted:** with templates the fits expect 57 such repeats instead of 17. That is still far short, because a per-response mixture redraws the template for each response, while the model mostly keeps one per item.
- **Thinking condition:** templates take at most 0.01.
- **Not near zero everywhere:**
  - On gpt-oss at low effort, ALL-FALSE takes 0.21 (gpt-oss-20b) and 0.09 (gpt-oss-120b) on A/H E5 SAT. These come from 13 and 4 all-false answers, nearly all on the inverted-rule items, and the fit is worse than without templates (Δ log L −10 and −7).
  - ALL-TRUE takes 0.02–0.03 on C E5.
- **A finding moves:** on C E5's direct condition, ALL-TRUE takes most of POLARITY's weight (0.43 → 0.06 for Qwen3-14B, 0.56 → 0.25 for Qwen3-32B). The findings page quotes that POLARITY weight (claim 2), so read it as "a near-all-true default" until this is settled.

**Everything here is exploratory.** The templates were defined after seeing the direct condition's answers (the repeat-samples analysis and NOISE_MODEL §2.2 list them), so fits that include them are not pre-registered (SCOPE §6, DESIGN §5), on these runs or as a test of anything. Each rule was fixed before any fit with it was run and none was changed after, but which rules to write down was chosen from the data.

## 1. The templates

Each is deterministic, computed from the item's instance, and family A1 ("template"). "Listed order" is the order the answer lists the variables or vertices (the prompt's), or the order the prompt lists them where the answer has none. Every zoo member keeps a task's given values (C E5's partial assignment), and the templates do too, except POLARITY-NO-STATE.

| Template | Units | Answer |
|---|---|---|
| ALL-TRUE | A/H E5 SAT, C E5 SAT | every variable true (given values kept) |
| ALL-FALSE | A/H E5 SAT, C E5 SAT | every variable false (given values kept) |
| ALT-TF | A/H E5 SAT, C E5 SAT | the listed variables alternate true, false, true, …, by position (given values kept) |
| ALT-FT | A/H E5 SAT, C E5 SAT | the same, starting false |
| POLARITY-NO-STATE | C E5 SAT | C0 POLARITY (each variable's majority sign over the clauses, ties true) on every variable, the given values ignored |
| CYCLE | C E2 colouring | the listed vertices get colours 1, 2, …, K, 1, 2, … in turn, K the palette the task allows: its k on a k-colour task; C E2 asks for as few colours as possible and sets no palette, so K = n and every vertex gets its own colour |
| INPUT-PREFIX | C E2 knapsack | items in the listed order while they fit; stops at the first one that does not |

Both phases of the alternation are members, since neither is more natural a priori. INPUT-PREFIX is the "greedy that stops early": the zoo already has the rule `-PREFIX` (stop at the first misfit) for the ratio order (RATIO-PREFIX) and `-FIT` (skip it and go on) for the listed order (INPUT-FIT); INPUT-PREFIX completes the pair, with the listed order as the shallowest order for a direct answer.

**Not already in the zoo.** No zoo member of these units answers any of them on every item: ALWAYS-SAT is a decision ("a witness exists"), not an assignment; C E5's "POLARITY (C0, ignores state)" ignores the given values when it scores the other variables but keeps them in its answer; RATIO-PREFIX stops early in value-per-weight order. On single items the templates coincide with a member sometimes: INPUT-PREFIX equals INPUT-FIT on 140 of the 300 C E2 knapsack items (where nothing misfits, or nothing after the first misfit fits) and LARGEST-FIT on 4; POLARITY-NO-STATE equals POLARITY on 5 of the 120 C E5 items (where the majority signs agree with the given values). The other templates equal no member on any item.

**Left out.** Qwen3-14B also cycles colours with 4–9 colours (47 of its 300 C E2 colourings), but the number varies by answer and follows neither the chromatic number nor the maximum degree, so no K can be fixed in advance; a member that takes any K would be fitted to these answers. The direct condition's other recurring answers (near-all-true C E5 assignments that set 60–80% of the variables true, packings that drop items from a greedy one) have no one-sentence rule that is not read off the data.

## 2. How they enter the fits

- **An overlay, behind an option.** `UnitModel(unit, noise=..., extra_members=template_preds)` adds each template's prediction to every item's own as an extra column; without `extra_members` the code path is the committed one. `noise_model_eval.py fits --templates` and `recurrence --templates` use it. With the option off, `fits --noise KEQ-r` reproduces the committed KEQ-r fit exactly (checked on C E2 knapsack, gpt-oss-20b: weights, intervals and every noise parameter), and the tests check that tensors and fits are identical (`tests/test_identify_templates.py`).
- **KEQ-r, with its reach unchanged.** KEQ-r's automatic reach depends on the members' palette on colourings; CYCLE's sixteen colours would widen it, so the reach is computed from the zoo's members only (3 for knapsack, 4 for A/H E5 SAT, 6 for colouring and C E5 SAT, as before).
- **Constant answers are not q's.** ALL-TRUE and ALL-FALSE on A/H E5 SAT, and CYCLE on C E2 colouring, answer a one-answer stratum of KEQ-r's q (all variables true, none true, all vertices distinct) on every item. q could put its own point mass there, and the template's weight and q's mass on that stratum would be one ridge, as τ and ALWAYS-UNSAT's weight are (NOISE_MODEL §3). So, as for τ, q keeps those strata empty and the template carries the constant answer. On C E5 the given values keep every template off a one-answer stratum.
- **Settings: reduced.** The 24 gated fits (four units, six pilot runs). The agent box was unreachable on 2026-11-30/12-01, so the fits with templates ran on the laptop with fewer draws than `fits`'s defaults (below); recovery at the estimate (refitting the fake data) was not run. The percentile intervals rest on fewer draws and the predictive checks' 5–95% ranges on fewer fake data sets than the committed KEQ-r fits they are compared with; rerunning on the box at full settings is one command (Reproduce). The recurrence check simulates pairs per item from each fit, as NOISE_MODEL §4.7 does, and classifies answers by the zoo's members only, so "unmatched" means the same with and without templates.

<!-- BEGIN tm:settings -->
With templates: 200 cluster-bootstrap draws per fit, 50 fake data sets per fit for the predictive checks (not refitted), 400 simulated pairs per item for the recurrence check. Without templates (the committed KEQ-r fits): 2000 draws, 100 fake data sets refitted with 200 draws each, 400 pairs.
<!-- END tm:settings -->

- **Fix needed on the way.** The near-miss kernel for colourings listed every colour naming of the answer (`_perms`); from CYCLE's sixteen-colour answer that is up to 17! namings. Above 200,000 namings `PartitionSpace.slip` now counts the ones within a slip's reach by an exact DP (`spaces._naming_hist`); below that, which covers every committed fit, the code is unchanged. Tests check it against enumeration and that the kernel is still a pmf.

## 3. Results

### 3.1 How often the answers are a template's

<!-- BEGIN tm:matches -->
| Unit | Run | Answers fitted | Answers equal to each template's |
|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | 300 | CYCLE 42 |
| C E2 colouring | Qwen3-32B direct | 300 | CYCLE 0 |
| C E2 knapsack | Qwen3-14B direct | 300 | INPUT-PREFIX 0 |
| C E2 knapsack | Qwen3-32B direct | 300 | INPUT-PREFIX 0 |
| A/H E5 SAT | Qwen3-14B direct | 100 | ALL-FALSE 18 · ALL-TRUE 6 · ALT-FT 15 · ALT-TF 35 |
| A/H E5 SAT | Qwen3-32B direct | 95 | ALL-FALSE 0 · ALL-TRUE 3 · ALT-FT 0 · ALT-TF 33 |
| C E5 SAT, state given | Qwen3-14B direct | 120 | ALL-FALSE 0 · ALL-TRUE 50 · ALT-FT 0 · ALT-TF 0 · POLARITY-NO-STATE 0 |
| C E5 SAT, state given | Qwen3-32B direct | 120 | ALL-FALSE 1 · ALL-TRUE 5 · ALT-FT 0 · ALT-TF 0 · POLARITY-NO-STATE 0 |
| C E2 colouring | Qwen3-14B thinking | 299 | CYCLE 0 |
| C E2 colouring | Qwen3-32B thinking | 290 | CYCLE 0 |
| C E2 knapsack | Qwen3-14B thinking | 278 | INPUT-PREFIX 0 |
| C E2 knapsack | Qwen3-32B thinking | 296 | INPUT-PREFIX 0 |
| A/H E5 SAT | Qwen3-14B thinking | 95 | ALL-FALSE 0 · ALL-TRUE 0 · ALT-FT 0 · ALT-TF 0 |
| A/H E5 SAT | Qwen3-32B thinking | 95 | ALL-FALSE 1 · ALL-TRUE 0 · ALT-FT 0 · ALT-TF 0 |
| C E5 SAT, state given | Qwen3-14B thinking | 118 | ALL-FALSE 0 · ALL-TRUE 0 · ALT-FT 0 · ALT-TF 0 · POLARITY-NO-STATE 0 |
| C E5 SAT, state given | Qwen3-32B thinking | 117 | ALL-FALSE 0 · ALL-TRUE 0 · ALT-FT 0 · ALT-TF 0 · POLARITY-NO-STATE 0 |
| C E2 colouring | gpt-oss-120b low effort | 300 | CYCLE 0 |
| C E2 colouring | gpt-oss-20b low effort | 299 | CYCLE 0 |
| C E2 knapsack | gpt-oss-120b low effort | 300 | INPUT-PREFIX 0 |
| C E2 knapsack | gpt-oss-20b low effort | 300 | INPUT-PREFIX 0 |
| A/H E5 SAT | gpt-oss-120b low effort | 99 | ALL-FALSE 4 · ALL-TRUE 1 · ALT-FT 0 · ALT-TF 0 |
| A/H E5 SAT | gpt-oss-20b low effort | 97 | ALL-FALSE 13 · ALL-TRUE 2 · ALT-FT 0 · ALT-TF 0 |
| C E5 SAT, state given | gpt-oss-120b low effort | 120 | ALL-FALSE 0 · ALL-TRUE 1 · ALT-FT 0 · ALT-TF 0 · POLARITY-NO-STATE 0 |
| C E5 SAT, state given | gpt-oss-20b low effort | 120 | ALL-FALSE 0 · ALL-TRUE 1 · ALT-FT 0 · ALT-TF 0 · POLARITY-NO-STATE 0 |
<!-- END tm:matches -->

### 3.2 The direct condition

Each template's weight with its 95% percentile interval; π₀ and ε without templates (the committed KEQ-r fit) and with them; the zoo's weights that move by 0.05 or more; the predictive checks that fail; the change in log-likelihood and in free parameters. The two models are not nested: where a template answers a one-answer stratum, q loses that stratum (−1 parameter each, so A/H E5's four templates and two item sizes net 0), and the template must slip at the shared ε where q's point mass did not. So Δ log L can be negative.

<!-- BEGIN tm:direct -->
| Unit | Run | Template weights [95%] | π₀ (q): KEQ-r → + templates | ε | Zoo weights moving ≥ 0.05 | Predictive checks failed | Δ log L (Δ params) |
|---|---|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | CYCLE 0.21 [0.13, 0.26] | 0.95 [0.90, 0.99] → 0.78 [0.74, 0.87] | 1.00 (cap) → 0.36 | none | beyond_reach → beyond_reach | -6 (+0) |
| C E2 colouring | Qwen3-32B direct | CYCLE 0.00 [0.00, 0.00] | 0.83 [0.75, 0.90] → 0.83 [0.75, 0.89] | 1.00 (cap) → 1.00 (cap) | none | beyond_reach, distance → beyond_reach, distance | +0 (+0) |
| C E2 knapsack | Qwen3-14B direct | INPUT-PREFIX 0.00 [0.00, 0.00] | 0.08 [0.03, 0.15] → 0.08 [0.03, 0.14] | 0.85 → 0.85 | none | pass → pass | +0 (+1) |
| C E2 knapsack | Qwen3-32B direct | INPUT-PREFIX 0.00 [0.00, 0.00] | 0.11 [0.04, 0.18] → 0.11 [0.05, 0.17] | 0.94 → 0.94 | none | pass → pass | +0 (+1) |
| A/H E5 SAT | Qwen3-14B direct | ALL-TRUE 0.06 [0.01, 0.13]<br>ALL-FALSE 0.18 [0.09, 0.29]<br>ALT-TF 0.37 [0.25, 0.49]<br>ALT-FT 0.15 [0.07, 0.22] | 0.99 [0.91, 1.00] → 0.24 [0.14, 0.34] | 1.00 (cap) → 0.03 | none | pass → pass | +348 (+0) |
| A/H E5 SAT | Qwen3-32B direct | ALL-TRUE 0.04 [0.01, 0.08]<br>ALL-FALSE 0.00 [0.00, 0.00]<br>ALT-TF 0.42 [0.29, 0.54]<br>ALT-FT 0.04 [0.00, 0.11] | 0.99 [0.88, 1.00] → 0.50 [0.39, 0.62] | 1.00 (cap) → 0.24 | none | distance → pass | +263 (+0) |
| C E5 SAT, state given | Qwen3-14B direct | ALL-TRUE 0.89 [0.83, 0.97]<br>ALL-FALSE 0.00 [0.00, 0.00]<br>ALT-TF 0.00 [0.00, 0.00]<br>ALT-FT 0.01 [0.00, 0.03]<br>POLARITY-NO-STATE 0.00 [0.00, 0.00] | 0.33 [0.21, 0.46] → 0.01 [0.00, 0.03] | 1.00 → 0.57 | GREEDY-MENTION from state (C1) 0.20 → 0.00; POLARITY (C0, ignores state) 0.43 → 0.06 | beyond_reach, distance → pass | +717 (+5) |
| C E5 SAT, state given | Qwen3-32B direct | ALL-TRUE 0.47 [0.36, 0.57]<br>ALL-FALSE 0.01 [0.00, 0.03]<br>ALT-TF 0.07 [0.01, 0.15]<br>ALT-FT 0.00 [0.00, 0.03]<br>POLARITY-NO-STATE 0.00 [0.00, 0.00] | 0.09 [0.03, 0.15] → 0.00 [0.00, 0.01] | 0.96 → 0.91 | GREEDY-MENTION from state (C1) 0.12 → 0.04; POLARITY (C0, ignores state) 0.56 → 0.25 | special → pass | +173 (+5) |
<!-- END tm:direct -->

- **A/H E5 SAT:** both models give the alternating assignment starting true more than any other (0.37, 0.42). Qwen3-14B also gives all-false (0.18) and the other phase (0.15). With the templates, ε falls from its cap to 0.03 and 0.24: their answers are given exactly. Qwen3-32B's remaining failed check (distance) passes.
- **C E5 SAT:** "keep the given values, set the rest true" is the main direct-condition answer of Qwen3-14B (0.89; π₀ 0.33 → 0.01) and half of Qwen3-32B's (0.47). It takes most of the weight POLARITY and GREEDY-MENTION had, because their answers are mostly true too (POLARITY breaks ties to true). Every check now passes on both fits. POLARITY-NO-STATE matches no answer.
- **C E2 colouring:** CYCLE is exactly the 42 all-distinct colourings of Qwen3-14B. Before, q's one-answer stratum carried them at ε = 1; now CYCLE does, with ε 0.36. The likelihood is 6 units lower, because CYCLE has to slip at the shared rate. "Beyond reach" still fails: the far answers are poor 4–7-colourings of the graph, not templates. Qwen3-32B gives no all-distinct colouring.
- **C E2 knapsack:** INPUT-PREFIX matches no answer and takes nothing. The under-filled packings are not prefixes of the listed order.

### 3.3 The repeated residue

Items whose two samples are the same wrong answer matching no zoo member, observed, then expected under KEQ-r without and with templates (the sum over items of the fit's probability of that event); then, of the observed ones, those that are a template's answer, against what the template fit expects.

<!-- BEGIN tm:recurrence -->
| Unit | Run | Items answered twice | Unmatched repeats: observed / KEQ-r / + templates | … a template's answer: observed / + templates | By template: observed / expected | Member's answer repeats: observed / KEQ-r / + templates |
|---|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | 300 | 117 / 6.0 / 5.8 | 21 / 5.8 | CYCLE 21 / 5.8 | 0 / 0.0 / 0.0 |
| C E2 colouring | Qwen3-32B direct | 299 | 17 / 0.0 / 0.0 | 0 / 0.0 | CYCLE 0 / 0.0 | 0 / 0.0 / 0.0 |
| C E2 knapsack | Qwen3-14B direct | 300 | 153 / 2.0 / 2.0 | 0 / 0.0 | INPUT-PREFIX 0 / 0.0 | 22 / 1.5 / 1.5 |
| C E2 knapsack | Qwen3-32B direct | 300 | 163 / 2.3 / 2.3 | 0 / 0.0 | INPUT-PREFIX 0 / 0.0 | 17 / 0.6 / 0.6 |
| A/H E5 SAT | Qwen3-14B direct | 100 | 46 / 6.2 / 18.7 | 41 / 18.7 | ALL-FALSE 10 / 3.1<br>ALL-TRUE 4 / 0.4<br>ALT-FT 3 / 2.2<br>ALT-TF 24 / 13.0 | 0 / 0.0 / 0.0 |
| A/H E5 SAT | Qwen3-32B direct | 90 | 17 / 0.2 / 9.1 | 15 / 9.1 | ALL-FALSE 0 / 0.0<br>ALL-TRUE 0 / 0.1<br>ALT-FT 0 / 0.1<br>ALT-TF 15 / 8.9 | 0 / 0.0 / 0.0 |
| C E5 SAT, state given | Qwen3-14B direct | 120 | 66 / 0.0 / 18.6 | 41 / 18.3 | ALL-FALSE 0 / 0.0<br>ALL-TRUE 41 / 18.3<br>ALT-FT 0 / 0.0<br>ALT-TF 0 / 0.0<br>POLARITY-NO-STATE 0 / 0.0 | 0 / 0.0 / 0.1 |
| C E5 SAT, state given | Qwen3-32B direct | 120 | 19 / 0.0 / 0.3 | 2 / 0.2 | ALL-FALSE 0 / 0.0<br>ALL-TRUE 2 / 0.2<br>ALT-FT 0 / 0.0<br>ALT-TF 0 / 0.0<br>POLARITY-NO-STATE 0 / 0.0 | 0 / 0.1 / 0.0 |
| C E2 colouring | gpt-oss-120b low effort | 300 | 17 / 0.1 / 0.2 | 0 / 0.0 | CYCLE 0 / 0.0 | 24 / 13.3 / 13.4 |
| C E2 colouring | gpt-oss-20b low effort | 299 | 2 / 0.1 / 0.1 | 0 / 0.0 | CYCLE 0 / 0.0 | 9 / 3.9 / 3.8 |
| C E2 knapsack | gpt-oss-120b low effort | 300 | 9 / 0.1 / 0.1 | 0 / 0.0 | INPUT-PREFIX 0 / 0.0 | 14 / 7.9 / 7.9 |
| C E2 knapsack | gpt-oss-20b low effort | 300 | 6 / 0.1 / 0.1 | 0 / 0.0 | INPUT-PREFIX 0 / 0.0 | 13 / 8.2 / 8.2 |
| A/H E5 SAT | gpt-oss-120b low effort | 98 | 1 / 0.3 / 0.1 | 0 / 0.1 | ALL-FALSE 0 / 0.1<br>ALL-TRUE 0 / 0.0<br>ALT-FT 0 / 0.0<br>ALT-TF 0 / 0.0 | 0 / 0.0 / 0.0 |
| A/H E5 SAT | gpt-oss-20b low effort | 93 | 4 / 1.8 / 1.0 | 4 / 0.9 | ALL-FALSE 4 / 0.9<br>ALL-TRUE 0 / 0.0<br>ALT-FT 0 / 0.0<br>ALT-TF 0 / 0.0 | 0 / 0.0 / 0.0 |
| C E5 SAT, state given | gpt-oss-120b low effort | 120 | 0 / 0.0 / 0.1 | 0 / 0.0 | ALL-FALSE 0 / 0.0<br>ALL-TRUE 0 / 0.0<br>ALT-FT 0 / 0.0<br>ALT-TF 0 / 0.0<br>POLARITY-NO-STATE 0 / 0.0 | 0 / 0.1 / 0.0 |
| C E5 SAT, state given | gpt-oss-20b low effort | 120 | 0 / 0.0 / 0.0 | 0 / 0.0 | ALL-FALSE 0 / 0.0<br>ALL-TRUE 0 / 0.0<br>ALT-FT 0 / 0.0<br>ALT-TF 0 / 0.0<br>POLARITY-NO-STATE 0 / 0.0 | 0 / 0.0 / 0.0 |
<!-- END tm:recurrence -->

- **What the templates take:** of the direct condition's repeated unmatched answers, they cover 41 of 46 (A/H E5, Qwen3-14B), 15 of 17 (A/H E5, Qwen3-32B), 41 of 66 (C E5, Qwen3-14B), 21 of 117 (colouring, Qwen3-14B), 2 of 19 (C E5, Qwen3-32B), and none of the 17 colouring and 316 knapsack repeats. Overall that is 120 of 598.
- **What the fits expect:** 57 repeats instead of 17. For colouring that is no change (6.0 → 5.8), since q's point mass already produced the all-distinct colouring.
- **Still short of the data.** Even for the template answers themselves the fits expect 18.7 against 41 (A/H E5, Qwen3-14B) and 18.3 against 41 (C E5, Qwen3-14B). A mixture that redraws the procedure for every response cannot repeat as often as a model that keeps one per item: Qwen3 picks the same template for an item again much more often than its weights imply. The repeat-aware likelihood of NOISE_MODEL §5.5 item 2 would fit that directly. *Built on 2026-12-01 ([PER_ITEM_LIKELIHOOD.md](PER_ITEM_LIKELIHOOD.md)): on both samples the per-item fits expect 38.5 against 41 on A/H E5, but still 20 against 41 on C E5, where ALL-TRUE usually slips.*
- **Not templates:** the rest of the residue is Qwen3-32B's 3-colourings, the under-filled packings and the near-all-true C E5 assignments that are not exactly all-true. No one-line rule covers them (§1, "Left out").

### 3.4 Elsewhere: the thinking condition and gpt-oss

A sanity check: templates should take about nothing where models reason.

<!-- BEGIN tm:others -->
| Unit | Run | Largest template weight [95%] | All templates | π₀ | Zoo weights moving ≥ 0.02 | Predictive checks failed | Δ log L |
|---|---|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B thinking | CYCLE 0.00 [0.00, 0.00] | 0.00 | 0.00 → 0.00 | none | exact, beyond_reach, distance → exact, beyond_reach, distance | +0 |
| C E2 colouring | Qwen3-32B thinking | CYCLE 0.00 [0.00, 0.00] | 0.00 | 0.00 → 0.00 | none | beyond_reach, distance → exact, beyond_reach, distance | +0 |
| C E2 knapsack | Qwen3-14B thinking | INPUT-PREFIX 0.00 [0.00, 0.00] | 0.00 | 0.01 → 0.01 | none | pass → pass | +0 |
| C E2 knapsack | Qwen3-32B thinking | INPUT-PREFIX 0.00 [0.00, 0.00] | 0.00 | 0.01 → 0.01 | none | pass → pass | +0 |
| A/H E5 SAT | Qwen3-14B thinking | ALL-TRUE 0.00 [0.00, 0.00] | 0.00 | 0.58 → 0.58 | none | pass → pass | +0 |
| A/H E5 SAT | Qwen3-32B thinking | ALL-FALSE 0.01 [0.00, 0.03] | 0.01 | 0.56 → 0.55 | none | beyond_reach → pass | -1 |
| C E5 SAT, state given | Qwen3-14B thinking | ALL-TRUE 0.00 [0.00, 0.00] | 0.00 | 0.02 → 0.02 | none | pass → pass | -0 |
| C E5 SAT, state given | Qwen3-32B thinking | ALL-TRUE 0.01 [0.00, 0.03] | 0.01 | 0.00 → 0.00 | none | special → pass | +0 |
| C E2 colouring | gpt-oss-120b low effort | CYCLE 0.00 [0.00, 0.00] | 0.00 | 0.02 → 0.02 | none | beyond_reach → beyond_reach | +0 |
| C E2 colouring | gpt-oss-20b low effort | CYCLE 0.00 [0.00, 0.00] | 0.00 | 0.10 → 0.10 | none | pass → pass | +0 |
| C E2 knapsack | gpt-oss-120b low effort | INPUT-PREFIX 0.00 [0.00, 0.00] | 0.00 | 0.01 → 0.01 | none | pass → pass | +0 |
| C E2 knapsack | gpt-oss-20b low effort | INPUT-PREFIX 0.00 [0.00, 0.00] | 0.00 | 0.02 → 0.02 | none | beyond_reach → beyond_reach | +0 |
| A/H E5 SAT | gpt-oss-120b low effort | ALL-FALSE 0.09 [0.01, 0.12] | 0.11 | 0.68 → 0.59 | none | pass → pass | -7 |
| A/H E5 SAT | gpt-oss-20b low effort | ALL-FALSE 0.21 [0.12, 0.27] | 0.24 | 0.87 → 0.67 | C1 GREEDY 0.06 → 0.04 | beyond_reach → pass | -10 |
| C E5 SAT, state given | gpt-oss-120b low effort | ALL-TRUE 0.02 [0.00, 0.05] | 0.03 | 0.06 → 0.05 | none | beyond_reach, special → beyond_reach, special | +11 |
| C E5 SAT, state given | gpt-oss-20b low effort | ALL-TRUE 0.03 [0.00, 0.05] | 0.04 | 0.09 → 0.07 | none | pass → pass | +14 |
<!-- END tm:others -->

- **Thinking condition (Qwen3):** no template takes more than 0.01, and no zoo weight moves by 0.02.
- **gpt-oss at low effort:** colouring and knapsack take nothing either.
- **gpt-oss, A/H E5 SAT: not near zero.** ALL-FALSE takes 0.21 [0.12, 0.27] (gpt-oss-20b) and 0.09 [0.01, 0.12] (gpt-oss-120b).
  - It is the 13 and 4 all-false answers.
  - 12 of gpt-oss-20b's 13 are on the inverted-rule items (I, I+R), where a clause holds when one of its literals is false. So they look like a reading of the inversion ("make the conditions false"), not a template ignoring the instance.
  - The fits are worse with the template than with q's point mass (Δ log L −10 and −7). The rule above sends a constant answer to the template, but the template must slip at the shared ε.
  - Read these weights as "the share of all-false answers", not as evidence of a template.
- **gpt-oss, C E5 SAT:** ALL-TRUE takes 0.02–0.03, within the ≤ 0.05 that KEQ-r leaks to members from pure noise (NOISE_MODEL §5.2).
- **Checks on fits the templates don't touch:** some flip both ways (Qwen3-32B thinking colouring gains an "exact" failure; Qwen3-32B thinking A/H E5 and C E5 each lose one). That is the noise of 50 unrefitted fake data sets against the committed 100 refitted ones, not the templates.

## Reproduce

```bash
# what produced the committed numbers (the laptop, reduced settings): the fits with templates ...
OMP_NUM_THREADS=1 PYTHONPATH=src nice -n 10 python analysis/noise_model_eval.py fits --noise KEQ-r --templates \
    --n-boot 200 --recovery-reps 50 --recovery-boot 0 --workers 3 --out analysis/out/templates/fits_KEQ-r.json
# ... then the recurrence check under them, against the repeat samples
OMP_NUM_THREADS=1 PYTHONPATH=src nice -n 10 python analysis/noise_model_eval.py recurrence --noise KEQ-r --templates \
    --fits-dir analysis/out/templates --repeats data/runs --workers 3 --out analysis/out/templates/recurrence_KEQ-r.json
# the same at fits's full settings (2000 draws, 100 fake data sets), on the agent box
bash analysis/noise_model_run.sh templates:KEQ-r templates-recurrence:KEQ-r
# this page's tables
python analysis/templates_report.py --write-doc        # or --check
```
