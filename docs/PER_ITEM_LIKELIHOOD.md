# The per-item strategy likelihood

*2026-12-01. An option for the mixture fits, off by default: a model's repeated samples of one item share a strategy distribution instead of being independent draws. The code is `mixture._PerItemStepper` (the likelihood and its EM), behind `UnitModel(per_item=True)`; `fake.simulate_samples` draws repeated samples from it; `python -m reasoning_heuristics.identify.recovery per-item` is its recovery harness; `analysis/per_item_eval.py` fits it to the repeat runs. The numbers are in [analysis/out/per_item/](../analysis/out/per_item/), and the tables below come from `python analysis/per_item_eval.py tables`. No committed result changes: every fit, table and page is as it was, and the code's default path reproduces the committed numbers exactly (§2.4).*

**Summary.**

- **The model.** On each item a strategy distribution θ ~ Dirichlet(α π) over the members and q; each sample picks its strategy from θ and answers through the slip model, slips independent per sample. The likelihood is computed exactly (a Pólya urn summed over set partitions of the samples). α → ∞ is the current model, α → 0 one strategy per item, and one sample per item is the current likelihood exactly. α is estimated on a log scale by the same EM, with a cluster-bootstrap interval. The tests (§3) check every limit and the closed forms.
- **Recovery with two samples per item at pilot sizes (§4).** RECOVERY_SUMMARY
- **The repeat runs (§5).** Qwen3 in the direct condition keeps its strategy per item: two samples share a strategy draw with probability λ = 1/(1 + α) of 0.45–1.00 on colouring, knapsack and C E5, and the per-item likelihood gains 16–127 log-likelihood units for one parameter. gpt-oss at low effort mostly redraws (λ 0–0.26, gains of 12 at most).
- **Recurrence, before → after.** Members' wrong answers recur on 99 items: 34 expected with independent draws, 62 per item, and for gpt-oss 32 → 57 against 60 observed. Answers that match no member recur on 637 items: 19 → 24 expected, because q (and a slip) draws afresh for every sample. With template members, the templates' answers recur on 124 items: 58 → 88 expected, and on A/H E5 SAT the per-item fits reproduce them (41 observed, 22 → 38.5 for Qwen3-14B).
- **What is left (§5.2).** Repeated near misses (309 of Qwen3's 316 repeated unmatched knapsack answers are within three items of a member) and exact repeats of members that usually slip (C E5's all-true assignment: 41 observed, 20 expected): execution is fixed per item, not just the choice of procedure. A slip shared by the samples of a table is the next extension. Far answers that recur (87 of Qwen3-14B's 117 repeated colourings are more than six vertices from every member) are members the zoo lacks.
- **The weights hardly move** (§5.3): no weight moves by more than 0.03 on 13 of 16 fits (15 with templates); the exceptions are Qwen3-32B's direct knapsack (RATIO+BEST-SINGLE 0.55 → 0.43) and Qwen3-14B's direct C E5 without templates (POLARITY 0.43 → 0.38). The intervals do not widen. **No finding changes** (§6).
- **Compute.** Everything heavy ran on the agent box, which was shared and loaded, so the settings are lighter than the committed analyses': COMPUTE_NOTE

## 1. Why

The mixture fit treats every response as an independent draw from P(y | x) = Σ_h π_h P(y | h, x) + π₀ q(y | x), two responses to the same item included. The repeat samples refute that. The eight cheap runs (direct and low effort, pc20 and pc40) were redrawn with a second sample of every item (PR #51), and wrong answers recur far more often than independent draws allow ([NOISE_MODEL.md §4.7](NOISE_MODEL.md#47-recurrence-do-wrong-answers-repeat-as-often-as-the-fitted-model-says)):

- Qwen3 in the direct condition repeats an answer that no member gives on 117–163 items of a unit, where every fitted noise model expects 0–6.5;
- with the exploratory template members ([TEMPLATES.md](TEMPLATES.md)), Qwen3's eight direct-condition fits expect 57 repeated unmatched answers against 598 observed, and on Qwen3-14B's A/H E5 and C E5 SAT, where templates matter most, 18.7 and 18.3 repeats of a template's own answer against 41 and 41;
- answers that are a member's own repeat more than any per-draw mixture allows (gpt-oss-120b colouring: 24 observed, 13 expected).

A model that follows a procedure should give the same answer to an item again; a per-response mixture redraws the procedure every time. NOISE_MODEL §5.5 item 2 proposed a repeat-aware likelihood that uses the recurrence instead of checking it afterwards. This page builds it, tests it, checks that it is identified at pilot sizes with two samples per item, and fits it to the eight repeat runs.

## 2. The model

### 2.1 Strategies per item

On item x the model draws a strategy distribution θ_x ~ Dirichlet(α π(x)) over the components: the members available on x and q, with π(x) the weights renormalised over them (the Luce rule the fit already uses for availability). Each of the item's N samples picks a strategy from θ_x and answers through the slip model:

P(y_1, …, y_N | x) = E_θ[ Π_k Σ_h θ_h P(y_k | h, x) ].

- **α → ∞** gives θ_x = π(x) on every item: independent draws, the current likelihood.
- **α → 0** gives one strategy per item, P = Σ_h π_h Π_k P(y_k | h, x) (NOISE_MODEL §5.5 item 2's "a member chosen once per item").
- **N = 1** gives the current likelihood exactly, at any α: α is identified only by items with two or more samples.
- With two samples, E[θ_h θ_h'] = απ_h(απ_h' + δ_hh') / (α(α + 1)), so the two samples share a strategy draw with probability **λ = 1/(1 + α)** and are otherwise independent: P(y_1, y_2) = (1 − λ) m(y_1) m(y_2) + λ Σ_h π_h P(y_1 | h) P(y_2 | h), with m the current mixture. λ is the scale the tables report alongside α.

**Computed exactly.** Integrating θ out, the samples' strategies follow a Pólya urn, P(z_k = h | z_<k) = (απ_h + n_h)/(α + k − 1). That is a Chinese restaurant process: the samples fall into "tables" (a set partition of the N samples) with probability α^|P| Π_b (|b| − 1)! / α^(N) (α^(N) the rising factorial), and each table draws its strategy from π(x) independently. So

P(y_1..y_N | x) = Σ_P [α^|P| Π_b (|b| − 1)! / α^(N)] Π_b Σ_h π_h(x) Π_{k ∈ b} P(y_k | h, x),

a sum over the Bell(N) set partitions of the samples (2 for N = 2, 15 for N = 4; the code allows up to 6).

**q is a strategy like the members.** An item whose strategy is q draws its samples from q independently. So q never repeats an answer by itself: the per-item model can say that the items where a model goes off the zoo are the same items in both samples, but not that it gives the same off-zoo answer twice. Only a deterministic member (a zoo member or a template) makes an exact repeat likely.

**Slips are independent per sample** (decided here, the default and the only option built). Given a strategy, each sample slips, or not, on its own, and lands on its own near miss. This keeps the slip model exactly the one the independent fit uses, so the two likelihoods differ only in how strategies are drawn, and α measures that alone. The alternative, slips shared by the samples of a table (both exact or both slipped, and a slipped table landing on one near miss), would make a member's near misses and its exact answer repeat. It is not built here; §5.2 shows that the residue it would address is large in Qwen3's direct condition, so it is the natural next extension.

### 2.2 Estimation

The same EM as the noise-model options (`mixture._GeneralStepper`), extended (`mixture._PerItemStepper`):

- **E-step:** for each item, the posterior over set partitions and over each table's strategy. From it, each row's responsibility (which component produced this sample, given the item's data) and the expected number of tables per strategy.
- **M-step:** the slip rate, the kernel and the strata q as before, from the rows' responsibilities (each sample slips, or draws from q, on its own); the weights by the same Luce MM step, with expected tables in place of rows; and log α by a one-dimensional concave M-step, maximising Σ_x w_x (E[tables_x] log α − log α^(N_x)) by bisection. SQUAREM acceleration covers log α too.
- **Bounds:** log α between log 0.001 and log 10⁴ (λ between 0.999 and 0.0001). An estimate at a bound is reported as such, and an interval whose end is at a bound runs on to that bound's limit.
- **Starts:** a point estimate starts log α at −4, 0, 4 and 8 and keeps the best likelihood. The likelihood can have more than one local optimum: on C E5, Qwen3-14B direct, EM from log α ≤ 2 stopped at α's lower bound 0.8 log-likelihood units below the optimum at log α = −4.5 that larger starts reach.
- **Intervals:** the cluster bootstrap as before (clusters of items resampled, an item's samples always together), every parameter refitted from the point estimate; α's interval is the percentile interval of the replicates' log α.

### 2.3 Where it enters

`UnitModel(unit, noise=..., per_item=True)` sets `Tensors.per_item`; `mixture.fit` and `mixture.em` then take the per-item path (with any noise model, the pre-registered one included), and the fit reports α in `extra["per_item"]` (`log_alpha`, `alpha`, `log_alpha_ci`, `same_strategy` = λ and its interval, `at_bound`, `items_by_samples`). Rows with the same item index are one item's samples. `fake.simulate_samples(um, scenario, rng, samples)` draws repeated samples, with the scenario's `alpha` (None: independent samples). Without the option nothing changes.

### 2.4 Nothing else changes

The general EM's update was split into an E-step and an M-step method with the same operations in the same order, and `simulate`'s answer draw moved into a helper with the same random stream. Rerun at this branch on the agent box, `noise_model_eval.py fits --noise M0` on C E2 knapsack, gpt-oss-20b (the committed `m0_check.json`: the default EM, its bootstrap and 100 refitted fake data sets) and `fits --noise KEQ-r` on the same fit (the committed `fits_KEQ-r.json` entry: the general EM) reproduce every committed number exactly; and `recurrence --noise KEQ-r --templates` (the simulator, 400 pairs per item on the 24 fits with templates) reproduces the committed `analysis/out/templates/recurrence_KEQ-r.json` exactly. The tests check the same on the dev items (§3).

## 3. Tests

`tests/test_identify_per_item.py`, written before the code:

- **N = 1 is the current likelihood**, under M0 and KEQ-r, at α from e⁻⁵ to e¹²; one EM step moves every parameter the same way; a fit with one sample per item equals the current fit and reports α as not identified.
- **α → ∞ is independent draws:** with three samples per item the log-likelihood at α = 10¹⁴ equals the independent one (relative error 10⁻¹⁰), the gap shrinks as α grows, and a fit with α held there equals the independent fit.
- **α → 0 is one strategy per item.**
- **The N = 2 closed form** Σ_h,h' απ_h(απ_h' + δ_hh')/(α(α + 1)) P(y_1 | h) P(y_2 | h') equals the engine's set-partition sum (α from 0.05 to 300), and a **brute-force Pólya-urn sum** over every strategy sequence equals it for N = 3 and 4.
- **The sampler:** the urn's two-sample joint frequencies match E[θ_h θ_h'] (40,000 draws), `simulate` draws exactly what it drew before, and `simulate_samples` pairs every item.
- **Recovery, quick:** on 300 dev knapsack items with two samples, λ comes back within 0.1 at α = 0.3 and 30 and the 60/30/10 weights within 0.06; sticky pairs push α to its lower bound, independent pairs give λ < 0.12 with the interval reaching α's upper bound; the point estimate is at least as good as any single start.
- **Options fail loudly:** `fix_alpha` without the per-item model, `fix_rho` with it, and clustered or truncated scenarios in `simulate_samples` raise.
- **The recovery harness** runs end to end (`recovery per-item`, tiny settings).

## 4. Recovery at pilot sizes with two samples per item

The Stage 0 design (NOISE_MODEL §4.3) with repeats: on the four gated units at their pilot sizes (pc20: C E2 colouring and knapsack, A/H E5 SAT; pc40: C E5 SAT with the state given), the planted 60/30/10 triple of RECOVERY.md answers every item twice under the pre-registered noise (ε = 0.1, ρ = 0.3, uniform q), the two samples' strategies drawn per item at α = 0.3, 3, 30 and ∞ (λ = 0.77, 0.25, 0.03, 0), and pure q. Each replicate is fitted with the per-item likelihood under KEQ-r (100 bootstrap draws, percentile intervals), and with independent draws on the same data. The weights get RECOVERY.md's gates (|bias| ≤ 0.05 on every identified quantity, coverage ≥ 0.9 on every planted one, median width ≤ 0.2); α gets the same thresholds on the λ scale, an interval with an end at α's bound running on to that bound's limit. 60 replicates per scenario (Stage 0 ran 100); colouring, by far the slowest unit (about 2.5 minutes per replicate on the loaded box), ran 30 replicates of α = 0.3, α = ∞ and pure q only, without the independent refits.

<!-- BEGIN pi:recovery -->
<!-- END pi:recovery -->

RECOVERY_PROSE

## 5. The repeat runs

<!-- BEGIN pi:settings -->
<!-- END pi:settings -->

Each of the 16 gated (unit, run) pairs of the eight repeat runs is fitted on both samples under KEQ-r, twice: with independent draws and with the per-item likelihood; then again with the template members. "Independent" here is the current likelihood on both samples, so it differs from the committed one-sample KEQ-r fits only by the second sample.

### 5.1 α

<!-- BEGIN pi:alpha -->
<!-- END pi:alpha -->

- **Qwen3 in the direct condition keeps its strategy per item.** Two samples share a strategy draw with probability λ = 0.45–1.00 on its colouring, knapsack and C E5 fits, and the per-item likelihood gains 16–127 log-likelihood units there for one parameter (Qwen3-32B knapsack puts α at its lower bound: one strategy per item). On A/H E5 SAT α is at its lower bound too, but π₀ is 0.97–0.98 there and the gain is 1–4 units: almost everything is q, and q's samples are independent whatever α is, so λ only describes the few answers that are not q's.
- **gpt-oss at low effort mostly redraws.** λ is 0.21–0.26 on gpt-oss-120b colouring and both knapsack fits (gains of 12 units), and 0–0.14 elsewhere with gains under 3; on four of its eight fits the interval reaches λ = 0 (α = ∞, independent draws).
- **The intervals are wide** where items are few or π₀ is large (C E5, 120 items: λ [0.44, 0.77] for Qwen3-32B), as the recovery runs predict (§4).
- **With template members** the picture for Qwen3's SAT fits changes, because a template is a deterministic member whose answer can repeat. On A/H E5 SAT, Qwen3-14B goes from α at its bound with π₀ ≈ 1 to λ = 0.32 [0.17, 0.44] with the templates carrying the answers (gain +16); on C E5 SAT λ is 0.82 and 0.63. Colouring and knapsack are unchanged (CYCLE takes 0.17–0.18 of Qwen3-14B's colourings, and λ there falls from 0.90 to 0.63).

### 5.2 Recurrence: predicted against observed

Items whose two answers are the same wrong answer, by sample 0's class (as in NOISE_MODEL §4.7): observed, then expected under the independent and the per-item fit; then the same two with template members. The last column counts the unmatched repeats that are a template's answer, under the fits with templates. Expected counts are means over the fake pair data sets.

<!-- BEGIN pi:recurrence -->
<!-- END pi:recurrence -->

- **Stickiness alone barely moves the repeats of answers no member gives.** Over Qwen3's eight direct fits, 598 items repeat such an answer; the independent fits expect 16, the per-item fits 21. That is by construction: an unmatched answer is q's or a slip's, and both draw afresh for every sample, so the per-item model can put both samples of an item on q but cannot make them the same answer.
- **Members' own answers repeat more, and for gpt-oss about as often as observed.** Over gpt-oss's eight fits, 60 items repeat a member's wrong answer; the independent fits expect 32, the per-item fits 57. Identical answers, right or wrong, go from 340 to 389 against 465 observed. For Qwen3 direct the per-item fits expect 5.6 member repeats against 39 (independent: 2.1): its members slip at ε = 0.84–1.0, so even a member kept for both samples rarely gives its exact answer twice.
- **Special tokens** (gpt-oss's UNSAT on A/H E5 and C E5): 23 observed, 14 → 16 expected.
- **With template members it moves where templates match.** The templates' own answers recur on 120 of Qwen3's items (124 with gpt-oss's four). The independent fits with templates expect 56 of them, which is TEMPLATES.md's 57 again; the per-item fits expect 86. On A/H E5 SAT the per-item fits reproduce them: 41 observed, 22.0 → 38.5 expected (Qwen3-14B), 15 observed, 9.8 → 12.9 (Qwen3-32B), and these two fits pass every pair check. CYCLE on Qwen3-14B's colourings goes from 4.5 to 13.4 against 21. On C E5 SAT it does not move: Qwen3-14B repeats the all-true assignment on 41 items, and the fits expect 19.6 and 20.3, because ALL-TRUE slips at ε = 0.57 there and two samples that both use it give its exact answer only (1 − ε)² ≈ 0.18 of the time, kept or not.

Where the repeated unmatched answers lie (`per_item_eval.py observed`, data only): within reach of a slipping member's slip under KEQ-r, so that a slip both samples share could produce them, and the distance to the nearest zoo member.

<!-- BEGIN pi:observed -->
<!-- END pi:observed -->

The repeated near misses are the rest of the gap. Of Qwen3's 316 repeated unmatched knapsack answers, 309 are within the reach of a slipping member's slip (one to three items from a member's packing: under-filled greedy packings); so are 63 of the 66 on C E5, Qwen3-14B. With slips independent per sample, two samples land on the same near miss only by chance. On colouring it is different: 87 of Qwen3-14B's 117 repeated colourings are more than six vertices from every member, answers no member and no slip produces (TEMPLATES' CYCLE covers 21 of them).

So the data split the residue in two. Answers far from every member that recur are members the zoo lacks; nothing in the noise model or the strategy model makes q repeat, and it should not. Answers near a member that recur, and members' exact answers recurring at the rate gpt-oss shows and Qwen3 exceeds, say that the execution is fixed per item too, not just the choice of procedure: a model that slips on an item slips the same way again. That is a slip shared by the samples that share a strategy, the alternative §2.1 left out; it is the next extension if the direct condition's residue matters.

### 5.3 How the weights move

Per fit, independent → per-item: q's weight, the slip rate, every weight that moves by more than 0.03, and the widest 95% interval.

<!-- BEGIN pi:weights -->
<!-- END pi:weights -->

With template members:

<!-- BEGIN pi:weights-templates -->
<!-- END pi:weights-templates -->

The weights barely move. On 13 of the 16 fits (15 with templates) no weight moves by more than 0.03, and on a third, Qwen3-14B's colourings, only π₀ does (0.94 → 0.90). The two exceptions are Qwen3's direct fits where most answers are near misses that recur: Qwen3-32B knapsack (RATIO+BEST-SINGLE 0.55 → 0.43, DIFF 0.13 → 0.18, π₀ 0.11 → 0.16, with α at its lower bound) and Qwen3-14B C E5 without templates (POLARITY 0.43 → 0.38, DPLL 0.03 → 0.12, π₀ 0.33 → 0.28; with templates ALL-TRUE takes 0.94 → 0.92 and POLARITY 0.04 → 0.05). The intervals do not widen either: the cluster bootstrap already resamples an item's two samples together, so the independent fit's intervals were already honest about the dependence between them as far as the weights go (and the recovery runs say the same, §4). The slip rate moves by at most 0.02, except on Qwen3-14B's colourings with templates (0.31 → 0.39).

### 5.4 Predictive checks

The single-answer checks (exact, beyond reach, special token, distance profile) on both samples' answers, and the pair checks (same-wrong repeats per class, identical answers), each against the fake pair data sets drawn from the fit; "pass" if none fails.

<!-- BEGIN pi:ppc -->
<!-- END pi:ppc -->

- **The pair checks are new, and almost every fit fails them, independent or per-item:** without templates 2 of 16 pass under either likelihood (C E5, gpt-oss), with templates 2 independent and 4 per-item (adding Qwen3's two A/H E5 fits). The unmatched repeats fail on 12 of 16 fits under both likelihoods (10 per-item with templates). The member repeats fail on 5 independent fits and 3 per-item ones (6 and 2 with templates): stickiness is what members need.
- **The single-answer checks are about the marginal distribution, which the per-item model leaves almost where it was:** 7 of 16 fits pass them independent, 6 per-item (11 and 10 with templates). The per-item fits fail "exact" on two C E5 fits that pass it independently: with α free, the fit trades a little of the marginal for the pairs.

## 6. What changes for the findings

Nothing committed changes: every result, table and page reproduces, and the option is off.

- **The findings page's fitted weights** (claim 2: EXACT in C E5's thinking condition, POLARITY in its direct condition) are untouched where it matters. The thinking condition has no repeats, so the per-item likelihood is the current one there. In the direct condition POLARITY moves 0.43 → 0.38 (Qwen3-14B) and 0.63 → 0.60 (Qwen3-32B) between the two-sample independent and per-item fits, inside its interval; with templates it stays at 0.04–0.05 and 0.27–0.29. The claim's caveat (a near-all-true default) stands as written.
- **Claim 4 and NOISE_MODEL §4.7, the recurrence of the direct condition's wrong answers:** the per-item likelihood shows strategy choice is per item, strongly for Qwen3 direct (λ 0.45–1.00 on colouring, knapsack and C E5, gains of 16–127 log-likelihood units) and weakly for gpt-oss at low effort (λ 0–0.26). With a template that names the procedure it reproduces the recurrence (A/H E5); without one it cannot, because q's answers do not repeat. What still recurs beyond it is near misses (knapsack: 309 of 316 within three items of a member) and exact answers of members that usually slip (C E5's ALL-TRUE): execution, not just choice, is fixed per item. Read the §4.7 gap as "missing members plus per-item execution", not as noise.
- **gpt-oss's member answers recur (31–48% on the findings page) about as a per-item strategy predicts:** 57 expected against 60 observed over its eight fits, with λ ≈ 0.2–0.26 where there is signal and the same weights. That is evidence that its members describe procedures it follows item by item.
- **For the analysis plan:** with one sample per item, nothing changes and nothing can. With repeats, fit the per-item likelihood alongside the independent one and report α: it is a new descriptive statistic (how fixed a model's strategy is per item), and the weights and their intervals agree with the independent fit's. More repeats per item, not more items, are what identify α and what would test a shared-slip extension.

## 7. Limits

- **α is identified only by items with two or more samples.** Every committed run but the eight repeat runs has one sample per item, so there the per-item likelihood is the current one; the option changes nothing on them.
- **Two samples, cheap conditions only.** The repeats cover the direct and low-effort conditions on four units. The thinking condition, the project's primary question, has no repeats; α there is unknown.
- **One α per fit.** Stickiness is one number for every member and q. A member followed deliberately may be stickier than a slip-prone one; per-strategy stickiness needs another construction (a stay probability per strategy, say), not built.
- **q cannot repeat itself.** Off-zoo answers that recur are a missing member, not stickiness; the per-item likelihood says which items go off-zoo together, not which answer they give. Templates are one way to name such members; the rest of the residue (§5.2) has no rule yet.
- **Slips are independent per sample** (§2.1). A repeated near miss of a member counts against stickiness rather than for it.
- **Exploratory.** The model was specified after seeing the repeat samples, so fits with it are exploratory on these runs, as KEQ-r and the templates are.

## Reproduce

Everything heavy runs on the agent box (`remote-run`), three worker processes, niced; `analysis/per_item_run.sh` holds the steps. What was run, in order (the box was shared and loaded on 2026-12-01/02, so colouring's recovery is reduced, §4):

```bash
remote-run start per-item -- bash analysis/per_item_run.sh fits fits-templates recovery-pc40 recovery-pc20-ah \
    recovery-pc20-knapsack recovery-pc20-colouring
remote-run fetch per-item analysis/out/per_item
# the observed repeats' distances (data only, a minute)
python analysis/per_item_eval.py observed
# this page's tables
python analysis/per_item_eval.py tables --write-doc     # or --check (a test runs it)
```

One step by hand, e.g. `OMP_NUM_THREADS=1 python analysis/per_item_eval.py fits --noise KEQ-r --ppc-reps 30 --workers 3 --out analysis/out/per_item/fits_KEQ-r.json`. In code: `UnitModel(unit, noise=CANDIDATES["KEQ-r"], per_item=True)`, then `fit(um.tensors(obs))`; α is in `res.extra["per_item"]`.
