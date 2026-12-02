# The per-item strategy likelihood

*2026-12-01. An option for the mixture fits, off by default: a model's repeated samples of one item share a strategy distribution instead of being independent draws. The code is `mixture._PerItemStepper` (the likelihood and its EM), behind `UnitModel(per_item=True)`; `fake.simulate_samples` draws repeated samples from it; `python -m reasoning_heuristics.identify.recovery per-item` is its recovery harness; `analysis/per_item_eval.py` fits it to the repeat runs. The numbers are in [analysis/out/per_item/](../analysis/out/per_item/), and the tables below come from `python analysis/per_item_eval.py tables`. No committed result changes: every fit, table and page is as it was, and the code's default path reproduces the committed numbers exactly (§2.4).*

**Summary.**

- **The model.** On each item a strategy distribution θ ~ Dirichlet(α π) over the members and q; each sample picks its strategy from θ and answers through the slip model, slips independent per sample. The likelihood is computed exactly (a Pólya urn summed over set partitions of the samples). α → ∞ is the current model, α → 0 one strategy per item, and one sample per item is the current likelihood exactly. α is estimated on a log scale by the same EM, with a cluster-bootstrap interval. That interval can be too narrow where the estimate sits at a bound: on A/H E5 SAT, Qwen3's reported [1.00, 1.00] is [0.00, 1.00] when each replicate also tries four starts (§2.2). The tests (§3) check every limit and the closed forms.
- **Recovery with two samples per item at pilot sizes (§4).** The planted 60/30/10 mixture passes RECOVERY.md's gates at every planted α on A/H E5 SAT and knapsack, at three of the four on C E5 (coverage 0.88 at α = 3), and at one of the two run on colouring (coverage 0.87 at α = ∞); pure q fails where it failed in Stage 0 under KEQ-r (the boundary; C E5 by definition). Ignoring the stickiness (independent draws on the same data) costs the weights little. α is recovered with little bias (mean λ within 0.03 of the truth, a little high where λ is near its floor of 0; coverage 0.87–1.00) but coarsely: λ's interval is 0.14–0.32 wide at λ = 0.77 and 0.25, so the width gate fails on the 100- and 120-item units and on knapsack at α = 3; it tells sticky from independent clearly, and finer distinctions need more data with repeats.
- **The repeat runs (§5).** In Qwen3's direct-condition runs two samples share a strategy draw with probability λ = 1/(1 + α) of 0.45–1.00 on colouring, knapsack and C E5, and the per-item likelihood gains 16–127 log-likelihood units for one parameter. In gpt-oss's low-effort runs the strategy is mostly redrawn (λ 0–0.26, gains of 12.5 at most). **This is a contrast between two kinds of run, not between two models:** the Qwen3 runs answer directly (no reasoning, at most 1,024 tokens) at temperature 0.7 with top-p 0.8 and top-k 20, while the gpt-oss runs reason first at temperature 1.0 with top-p 1.0, so model family, condition and sampling settings change together (§5.1). And Qwen3's stickiness is mostly answers that land on or near the same member's answer, identical near misses above all (§5.2): its members slip at ε = 0.84–1.0, so a "strategy" there is mostly a neighbourhood of answers.
- **Recurrence, before → after.** Members' wrong answers recur on 99 items: 34 expected with independent draws, 62 per item, and for gpt-oss 32 → 57 against 60 observed (in total; by unit it misses in both directions, §5.2). Answers that match no member recur on 637 items: 19 → 24 expected, because q (and a slip) draws afresh for every sample. With template members, the templates' answers recur on 124 items: 58 → 88 expected, and on A/H E5 SAT the per-item fits reproduce them (41 observed, 22 → 38.5 for Qwen3-14B).
- **What is left (§5.2).** Repeated near misses (309 of Qwen3's 316 repeated unmatched knapsack answers are within three items of a member) and exact repeats of members that usually slip (C E5's all-true assignment: 41 observed, 20 expected): in these direct runs the answer itself, not just the choice of procedure, is largely fixed per item, which low-temperature, top-k sampling favours whatever the model computes. A slip shared by the samples of a table is the next extension. Far answers that recur (87 of Qwen3-14B's 117 repeated colourings are more than six vertices from every member) are best read as members the zoo lacks.
- **The weights hardly move** (§5.3): no weight moves by more than 0.03 on 13 of 16 fits (15 with templates); the exceptions are Qwen3-32B's direct knapsack (RATIO+BEST-SINGLE 0.55 → 0.43) and Qwen3-14B's direct C E5 without templates (DPLL from state 0.03 → 0.12, POLARITY 0.43 → 0.38). The intervals barely change. **No finding changes** (§6).
- **Compute.** Everything heavy ran on the agent box, which was shared and loaded, so the settings are lighter than the committed analyses': 1000 bootstrap draws per fit (the committed fits: 2000), 30 fake data sets for the single-answer checks (100), 400 fake pair data sets for the recurrence (as before); recovery with 60 replicates per scenario (Stage 0: 100), percentile intervals only, and colouring reduced to three scenarios of 30 replicates. Nothing heavy ran on the laptop.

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
- **Starts:** a point estimate starts log α at −4, 0, 4 and 8 and keeps the best likelihood. The likelihood can have more than one local optimum: on C E5, Qwen3-14B direct, EM started at log α = −6, −5, …, 9 stopped at α's lower bound from 11 of the 16 starts, 0.8 log-likelihood units below the optimum at log α = −4.5 that the starts 3 and 6 to 9 reach.
- **Intervals:** the cluster bootstrap as before (clusters of items resampled, an item's samples always together), every parameter refitted from the point estimate; α's interval is the percentile interval of the replicates' log α.
- **α's interval can be too narrow at a bound.** Each bootstrap replicate starts at the estimate's α (only the point estimate tries the four starts), and where the likelihood in α has more than one mode a replicate whose own optimum lies elsewhere can stay where it started. A reviewer's check (PR #70, on the 16 fits without templates: 200 replicates per fit, colouring 100, each replicate also started from the four starts and the best kept) found that this matters only on A/H E5 SAT. There Qwen3-14B's and Qwen3-32B's λ intervals, [1.00, 1.00] in the table, become [0.00, 1.00] (32 and 78 of the 200 replicates find a better optimum), and gpt-oss-20b's [0.00, 0.16] becomes about [0.00, 0.20]. On the other 13 fits the two intervals agree to within 0.005 (for example Qwen3-32B knapsack [0.93, 1.00], Qwen3-14B C E5 [0.89, 1.00], Qwen3-14B colouring [0.64, 1.00], gpt-oss-20b knapsack [0.12, 0.37]). The profile likelihood (a drop of 1.92) agrees with the bootstrap away from the bounds (gpt-oss-20b knapsack [0.17, 0.36], Qwen3-32B C E5 [0.48, 0.71]) and gives [0.60, 1.00] for Qwen3-14B on A/H E5. Starting every replicate from several values of α would cost about five times the bootstrap and is not built. Until it is, read an interval marked ‡ in §5.1 (an estimate at a bound) as a lower bound on the uncertainty.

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
- **Recovery, quick:** on 300 dev knapsack items with two samples, λ comes back within 0.1 at α = 0.3 and 30 and the 60/30/10 weights within 0.06; sticky pairs push α below 0.05, independent pairs give λ < 0.12 with the interval reaching α's upper bound; the point estimate is at least as good as any single start.
- **Options fail loudly:** `fix_alpha` without the per-item model, `fix_rho` with it, and clustered or truncated scenarios in `simulate_samples` raise.
- **The recovery harness** runs end to end (`recovery per-item`, tiny settings).

## 4. Recovery at pilot sizes with two samples per item

The Stage 0 design (NOISE_MODEL §4.3) with repeats: on the four gated units at their pilot sizes (pc20: C E2 colouring and knapsack, A/H E5 SAT; pc40: C E5 SAT with the state given), the planted 60/30/10 triple of RECOVERY.md answers every item twice under the pre-registered noise (ε = 0.1, ρ = 0.3, uniform q), the two samples' strategies drawn per item at α = 0.3, 3, 30 and ∞ (λ = 0.77, 0.25, 0.03, 0), and pure q. Each replicate is fitted with the per-item likelihood under KEQ-r (100 bootstrap draws, percentile intervals), and with independent draws on the same data. The weights get RECOVERY.md's gates (|bias| ≤ 0.05 on every identified quantity, coverage ≥ 0.9 on every planted one, median width ≤ 0.2); α gets the same thresholds on the λ scale, an interval with an end at α's bound running on to that bound's limit. 60 replicates per scenario (Stage 0 ran 100); colouring, by far the slowest unit per replicate, ran 30 replicates of α = 0.3, α = ∞ and pure q only, without the independent refits.

<!-- BEGIN pi:recovery -->
| Unit | Items | Planted | Weights: max \|bias\| / min coverage / median width | Weights' gates (percentile intervals) | Same strategy 1/(1+α): truth / mean / coverage / median width | α's gates | Independent fit's weights: max \|bias\| / min coverage / median width |
|---|---|---|---|---|---|---|---|
| C E2 colouring | 300 (pc20) | 60/30/10, α = 0.3 | 0.008 / 0.90 / 0.09 | PASS | 0.77 / 0.77 / 0.93 / 0.14 | PASS | – |
| C E2 colouring | 300 (pc20) | 60/30/10, α = ∞ (independent) | 0.004 / 0.87 / 0.07 | fail (coverage) | 0.00 / 0.02 / 0.93 / 0.06 | PASS | – |
| C E2 colouring | 300 (pc20) | pure q | 0.000 / 1.00 / 0.00 | PASS | not identified | – | – |
| C E2 knapsack | 300 (pc20) | 60/30/10, α = 0.3 | 0.004 / 0.92 / 0.14 | PASS | 0.77 / 0.74 / 0.92 / 0.20 | PASS | 0.004 / 0.92 / 0.14 |
| C E2 knapsack | 300 (pc20) | 60/30/10, α = 3 | 0.003 / 0.93 / 0.12 | PASS | 0.25 / 0.23 / 0.92 / 0.26 | fail (width) | 0.003 / 0.93 / 0.12 |
| C E2 knapsack | 300 (pc20) | 60/30/10, α = 30 | 0.012 / 0.92 / 0.10 | PASS | 0.03 / 0.05 / 0.93 / 0.17 | PASS | 0.012 / 0.97 / 0.10 |
| C E2 knapsack | 300 (pc20) | 60/30/10, α = ∞ (independent) | 0.006 / 0.90 / 0.10 | PASS | 0.00 / 0.02 / 1.00 / 0.09 | PASS | 0.006 / 0.88 / 0.10 |
| C E2 knapsack | 300 (pc20) | pure q | 0.038 / 0.02 / 0.09 | fail (coverage) | not identified | – | 0.039 / 0.02 / 0.09 |
| A/H E5 SAT | 100 (pc20) | 60/30/10, α = 0.3 | 0.011 / 0.92 / 0.14 | PASS | 0.77 / 0.76 / 0.87 / 0.23 | fail (coverage, width) | 0.010 / 0.85 / 0.14 |
| A/H E5 SAT | 100 (pc20) | 60/30/10, α = 3 | 0.004 / 0.90 / 0.12 | PASS | 0.25 / 0.24 / 0.93 / 0.30 | fail (width) | 0.005 / 0.87 / 0.12 |
| A/H E5 SAT | 100 (pc20) | 60/30/10, α = 30 | 0.006 / 0.90 / 0.11 | PASS | 0.03 / 0.04 / 0.90 / 0.16 | PASS | 0.006 / 0.92 / 0.11 |
| A/H E5 SAT | 100 (pc20) | 60/30/10, α = ∞ (independent) | 0.003 / 0.92 / 0.11 | PASS | 0.00 / 0.02 / 1.00 / 0.12 | PASS | 0.003 / 0.90 / 0.11 |
| A/H E5 SAT | 100 (pc20) | pure q | 0.024 / 0.50 / 0.07 | fail (coverage) | not identified | – | 0.023 / 0.45 / 0.07 |
| C E5 SAT, state given | 120 (pc40) | 60/30/10, α = 0.3 | 0.006 / 0.90 / 0.17 | PASS | 0.77 / 0.77 / 0.90 / 0.24 | fail (width) | 0.007 / 0.90 / 0.17 |
| C E5 SAT, state given | 120 (pc40) | 60/30/10, α = 3 | 0.005 / 0.88 / 0.14 | fail (coverage) | 0.25 / 0.26 / 0.93 / 0.32 | fail (width) | 0.006 / 0.88 / 0.14 |
| C E5 SAT, state given | 120 (pc40) | 60/30/10, α = 30 | 0.004 / 0.92 / 0.13 | PASS | 0.03 / 0.04 / 0.88 / 0.15 | fail (coverage) | 0.004 / 0.93 / 0.13 |
| C E5 SAT, state given | 120 (pc40) | 60/30/10, α = ∞ (independent) | 0.002 / 0.92 / 0.12 | PASS | 0.00 / 0.02 / 1.00 / 0.13 | PASS | 0.002 / 0.92 / 0.12 |
| C E5 SAT, state given | 120 (pc40) | pure q † | 0.522 / 0.00 / 0.12 | fail (bias, coverage) | not identified | – | 0.522 / 0.00 / 0.13 |
<!-- END pi:recovery -->

- **The weights pass at pilot sizes with two samples per item.** On A/H E5 SAT and knapsack the 60/30/10 mixture passes every gate at every planted α (largest bias 0.012, coverage 0.90–0.93, median width 0.10–0.14); on C E5 it passes at three of the four, with coverage 0.88 at α = 3 (60 replicates: a coverage of 0.9 is estimated to about ±0.04). On colouring (reduced run: 30 replicates of α = 0.3, α = ∞ and pure q) the mixture passes at α = 0.3 and misses coverage narrowly at α = ∞ (0.87 on EXACT, where 30 replicates estimate a coverage of 0.9 to about ±0.06), and pure q passes.
- **α is recovered with little bias, but its interval is wide at these sizes.** The mean of λ = 1/(1 + α) is within 0.03 of the truth everywhere (a little high at α = 30 and ∞, where λ is near its floor of 0), and its interval covers 0.87–1.00 of the time. Its median width is 0.14–0.32 at α = 0.3 and 3 (λ = 0.77 and 0.25): the width gate (0.2) fails on the 100- and 120-item units at both and on knapsack at α = 3, and passes on the 300-item units at α = 0.3 (knapsack 0.20, colouring 0.14). At α = 30 and ∞ it is 0.06–0.17 and passes. Coverage misses 0.9 twice, narrowly (0.87, A/H E5 at α = 0.3; 0.88, C E5 at α = 30). So two samples per item on 100–300 items tell sticky from independent apart clearly, and a λ of 0.25 from one of 0.77, but not 0.25 from 0.4: α is a coarse statistic at pilot sizes. Only items with two or more samples inform it; whether a third sample per item would narrow it faster than more items answered twice was not run.
- **Ignoring the stickiness costs the weights little.** Fitted with independent draws, the same data give the same bias and width; coverage is within 0.05 of the per-item fit's on C E5 and knapsack and somewhat lower on A/H E5 at α = 0.3 and 3 (0.85 and 0.87 against 0.92 and 0.90), within what 60 replicates can resolve. The cluster bootstrap keeps an item's samples together, which is what protects the independent fit's intervals.
- **Pure q leaks no more than before.** Pure q fails the gates as it does in Stage 0 under KEQ-r, with or without the per-item likelihood: on knapsack and A/H E5 q's interval covers 1 in 2% and 50% of replicates (Stage 0: 2% and 51%; the boundary), with 0.04 and 0.02 of the data on members; on colouring it passes; on C E5 it fails by definition (†, NOISE_MODEL §4.3: under the strata q a constant UNSAT is ALWAYS-UNSAT's, so the planted "π₀ = 1" is half ALWAYS-UNSAT; the fit gives π₀ 0.48). α is not identified there: q's samples are independent whatever α is.

## 5. The repeat runs

<!-- BEGIN pi:settings -->
Settings: both samples, 1000 cluster-bootstrap draws per fit; 400 fake pair data sets per fit for the recurrence and the pair checks, the first 30 of them for the single-answer checks.
<!-- END pi:settings -->

Each of the 16 gated (unit, run) pairs of the eight repeat runs is fitted on both samples under KEQ-r, twice: with independent draws and with the per-item likelihood; then again with the template members. "Independent" here is the current likelihood on both samples, so it differs from the committed one-sample KEQ-r fits only by the second sample.

### 5.1 α

<!-- BEGIN pi:alpha -->
| Unit | Run | Items answered twice | α [95%] | Same strategy, 1/(1+α) | Δ log L | With templates: α [95%] | Same strategy | Δ log L |
|---|---|---|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | 300 | 0.11 [0.001, 0.62] | 0.90 [0.62, 1.00] | +43.1 | 0.58 [0.3, 1.2] | 0.63 [0.46, 0.77] | +42.9 |
| C E2 colouring | Qwen3-32B direct | 299 | 1.2 [0.52, 3.3] | 0.45 [0.23, 0.66] | +16.2 | 1.2 [0.56, 3.4] | 0.45 [0.23, 0.64] | +16.2 |
| C E2 colouring | gpt-oss-20b low effort | 299 | 18 [7, 1e4] | 0.05 [0.00, 0.13] | +1.2 | 18 [7.4, 1e4] | 0.05 [0.00, 0.12] | +1.2 |
| C E2 colouring | gpt-oss-120b low effort | 300 | 3.9 [2.4, 7.7] | 0.21 [0.12, 0.30] | +12.5 | 3.9 [2.4, 8.3] | 0.21 [0.11, 0.30] | +12.5 |
| C E2 knapsack | Qwen3-14B direct | 300 | 0.1 [0.014, 0.25] | 0.91 [0.80, 0.99] | +127.0 | 0.1 [0.013, 0.26] | 0.91 [0.79, 0.99] | +127.0 |
| C E2 knapsack | Qwen3-32B direct | 300 | 0.001 [0.001, 0.089] (lower bound) | 1.00 [0.92, 1.00] ‡ | +120.9 | 0.001 [0.001, 0.082] (lower bound) | 1.00 [0.92, 1.00] ‡ | +120.9 |
| C E2 knapsack | gpt-oss-20b low effort | 300 | 3.1 [1.7, 8.2] | 0.25 [0.11, 0.37] | +11.9 | 3.1 [1.8, 7.5] | 0.25 [0.12, 0.36] | +11.9 |
| C E2 knapsack | gpt-oss-120b low effort | 300 | 2.9 [1.3, 17] | 0.26 [0.05, 0.43] | +11.9 | 2.9 [1.2, 14] | 0.26 [0.07, 0.45] | +11.9 |
| A/H E5 SAT | Qwen3-14B direct | 100 | 0.001 [0.001, 0.0011] (lower bound) | 1.00 [1.00, 1.00] ‡ | +3.9 | 2.1 [1.3, 5] | 0.32 [0.17, 0.44] | +15.8 |
| A/H E5 SAT | Qwen3-32B direct | 90 | 0.001 [0.001, 0.0032] (lower bound) | 1.00 [1.00, 1.00] ‡ | +0.9 | 5 [2.1, 1e4] | 0.17 [0.00, 0.33] | +1.6 |
| A/H E5 SAT | gpt-oss-20b low effort | 93 | 1e4 [5.1, 1e4] (upper bound) | 0.00 [0.00, 0.16] ‡ | -0.0 | 6 [1.1, 1e4] | 0.14 [0.00, 0.49] | +0.9 |
| A/H E5 SAT | gpt-oss-120b low effort | 98 | 68 [1.5, 1e4] | 0.01 [0.00, 0.41] | +0.0 | 8.6 [1.1, 1e4] | 0.10 [0.00, 0.47] | +0.2 |
| C E5 SAT, state given | Qwen3-14B direct | 120 | 0.011 [0.001, 0.15] | 0.99 [0.87, 1.00] | +58.4 | 0.21 [0.001, 1.8] | 0.82 [0.36, 1.00] | +15.6 |
| C E5 SAT, state given | Qwen3-32B direct | 120 | 0.62 [0.3, 1.3] | 0.62 [0.44, 0.77] | +24.5 | 0.6 [0.32, 1.1] | 0.63 [0.47, 0.76] | +32.7 |
| C E5 SAT, state given | gpt-oss-20b low effort | 120 | 6.4 [2.4, 1e4] | 0.14 [0.00, 0.29] | +2.6 | 7.1 [2.6, 1e4] | 0.12 [0.00, 0.28] | +2.2 |
| C E5 SAT, state given | gpt-oss-120b low effort | 120 | 18 [2.9, 1e4] | 0.05 [0.00, 0.26] | +0.3 | 59 [4.4, 1e4] | 0.02 [0.00, 0.18] | +0.0 |
<!-- END pi:alpha -->

‡ The estimate is at a bound of α, where the bootstrap interval can be too narrow (§2.2). On A/H E5 SAT it is: with four starts per replicate, Qwen3-14B's and Qwen3-32B's intervals are [0.00, 1.00], and gpt-oss-20b's is about [0.00, 0.20]. On Qwen3-32B's knapsack it is not ([0.93, 1.00] either way).

- **Qwen3's direct-condition runs keep their strategy per item.** Two samples share a strategy draw with probability λ = 0.45–1.00 on its colouring, knapsack and C E5 fits, and the per-item likelihood gains 16–127 log-likelihood units there for one parameter (Qwen3-32B knapsack puts α at its lower bound: one strategy per item). On A/H E5 SAT α is at its lower bound too, but π₀ is 0.97–0.98 there and the gain is 1–4 units: almost everything is q, and q's samples are independent whatever α is, so λ only describes the few answers that are not q's. Its interval there, [1.00, 1.00], is an artefact of the bootstrap (§2.2): read α on A/H E5 SAT as not identified.
- **gpt-oss's low-effort runs mostly redraw.** λ is 0.21–0.26 on gpt-oss-120b colouring and both knapsack fits (gains of about 12 units), and 0–0.14 elsewhere with gains under 3; on five of its eight fits the interval reaches λ = 0 (α = ∞, independent draws).
- **This is not a model difference.** The two families were run differently, so the contrast cannot be pinned on the model. The Qwen3 repeat runs are the direct condition: no reasoning, a system prompt that asks for the final answer only, at most 1,024 tokens, sampled at temperature 0.7 with top-p 0.8 and top-k 20. The gpt-oss runs reason first (low effort, up to 32,768 tokens) at temperature 1.0 and top-p 1.0. Lower temperature and truncated sampling make a second sample more like the first whatever the model computes, and a reasoning trace gives a sample many more places to diverge. So λ here describes a run (model, condition and sampling settings together), not Qwen3 or gpt-oss. For how LLMs reason in general, the result fits this picture: when a model answers directly, the item fixes much of what it does, often down to the answer; when it samples a reasoning trace first, the procedure behind the answer is redrawn more often. These runs cannot tell that picture from a difference between the families or from the sampling settings. That needs repeats of one model in both conditions under the same sampling settings, and the thinking condition has no repeats yet (§7).
- **The intervals are wide** where items are few or π₀ is large (C E5, 120 items: λ [0.44, 0.77] for Qwen3-32B), as the recovery runs predict (§4).
- **With template members** the picture for Qwen3's SAT fits changes, because a template is a deterministic member whose answer can repeat. On A/H E5 SAT, Qwen3-14B goes from α at its bound with π₀ ≈ 1 to λ = 0.32 [0.17, 0.44] with the templates carrying the answers (gain +16); on C E5 SAT λ is 0.82 and 0.63. Knapsack and Qwen3-32B's colourings are unchanged; on Qwen3-14B's colourings CYCLE takes 0.17–0.18 of the weight and λ falls from 0.90 to 0.63.

### 5.2 Recurrence: predicted against observed

Items whose two answers are the same wrong answer, by sample 0's class (as in NOISE_MODEL §4.7): observed, then expected under the independent and the per-item fit; then the same two with template members. The last column counts the unmatched repeats that are a template's answer, under the fits with templates. Expected counts are means over the fake pair data sets.

<!-- BEGIN pi:recurrence -->
| Unit | Run | Items answered twice | Unmatched: observed / independent / per-item · with templates: independent / per-item | Member's answer: observed / independent / per-item · with templates: independent / per-item | Special token: observed / independent / per-item · with templates: independent / per-item | Unmatched repeats of a template's answer: observed / independent / per-item (with templates) |
|---|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | 300 | 117 / 4.6 / 5.0 · 4.5 / 13.4 | 0 / 0.0 / 0.0 · 0.0 / 0.6 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 21 / 4.5 / 13.4 |
| C E2 colouring | Qwen3-32B direct | 299 | 17 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 |
| C E2 colouring | gpt-oss-20b low effort | 299 | 2 / 0.1 / 0.1 · 0.1 / 0.1 | 9 / 4.8 / 5.3 · 4.7 / 5.1 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 |
| C E2 colouring | gpt-oss-120b low effort | 300 | 17 / 0.2 / 0.2 · 0.1 / 0.2 | 24 / 12.4 / 16.7 · 12.5 / 17.0 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 |
| C E2 knapsack | Qwen3-14B direct | 300 | 153 / 2.2 / 4.7 · 2.0 / 4.6 | 22 / 1.5 / 4.2 · 1.5 / 4.0 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 |
| C E2 knapsack | Qwen3-32B direct | 300 | 163 / 2.2 / 4.3 · 2.1 / 4.4 | 17 / 0.6 / 1.4 · 0.6 / 1.4 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 |
| C E2 knapsack | gpt-oss-20b low effort | 300 | 6 / 0.1 / 0.2 · 0.1 / 0.1 | 13 / 8.2 / 18.1 · 8.3 / 17.9 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 |
| C E2 knapsack | gpt-oss-120b low effort | 300 | 9 / 0.0 / 0.0 · 0.1 / 0.1 | 14 / 6.6 / 16.2 · 6.8 / 16.3 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 |
| A/H E5 SAT | Qwen3-14B direct | 100 | 46 / 6.8 / 6.6 · 22.0 / 38.5 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 41 / 22.0 / 38.5 |
| A/H E5 SAT | Qwen3-32B direct | 90 | 17 / 0.2 / 0.2 · 9.8 / 13.0 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 1 / 0.1 / 0.2 · 0.1 / 0.2 | 15 / 9.8 / 12.9 |
| A/H E5 SAT | gpt-oss-20b low effort | 93 | 4 / 1.7 / 1.7 · 1.4 / 2.2 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 12 / 7.1 / 6.9 · 7.0 / 7.5 | 4 / 1.4 / 2.2 |
| A/H E5 SAT | gpt-oss-120b low effort | 98 | 1 / 0.5 / 0.5 · 0.2 / 0.4 | 0 / 0.0 / 0.0 · 0.0 / 0.1 | 5 / 2.5 / 2.7 · 2.5 / 2.7 | 0 / 0.1 / 0.3 |
| C E5 SAT, state given | Qwen3-14B direct | 120 | 66 / 0.0 / 0.0 · 19.9 / 20.7 | 0 / 0.0 / 0.0 · 0.0 / 1.0 | 0 / 0.0 / 0.0 · 0.0 / 0.1 | 41 / 19.6 / 20.3 |
| C E5 SAT, state given | Qwen3-32B direct | 120 | 19 / 0.0 / 0.0 · 0.4 / 0.5 | 0 / 0.0 / 0.0 · 0.1 / 0.2 | 0 / 0.1 / 2.2 · 0.1 / 2.3 | 2 / 0.3 / 0.4 |
| C E5 SAT, state given | gpt-oss-20b low effort | 120 | 0 / 0.0 / 0.0 · 0.0 / 0.2 | 0 / 0.1 / 0.3 · 0.0 / 0.2 | 6 / 4.3 / 6.1 · 4.2 / 5.9 | 0 / 0.0 / 0.2 |
| C E5 SAT, state given | gpt-oss-120b low effort | 120 | 0 / 0.0 / 0.0 · 0.0 / 0.0 | 0 / 0.1 / 0.2 · 0.0 / 0.1 | 0 / 0.0 / 0.1 · 0.0 / 0.1 | 0 / 0.0 / 0.0 |
| **All 16 fits** |  | 3259 | 637 / 18.8 / 23.6 · 62.7 / 98.3 | 99 / 34.4 / 62.3 · 34.5 / 63.9 | 24 / 14.2 / 18.1 · 14.0 / 18.8 | 124 / 57.7 / 88.3 |
<!-- END pi:recurrence -->

- **Stickiness alone barely moves the repeats of answers no member gives.** Over Qwen3's eight direct fits, 598 items repeat such an answer; the independent fits expect 16, the per-item fits 21. That is by construction: an unmatched answer is q's or a slip's, and both draw afresh for every sample, so the per-item model can put both samples of an item on q but cannot make them the same answer.
- **Members' own answers repeat more, and for gpt-oss about as often as observed in total.** Over gpt-oss's eight fits, 60 items repeat a member's wrong answer; the independent fits expect 32, the per-item fits 57. The total hides misfit by unit, in both directions: on knapsack 27 observed against 34 expected per item, on colouring 33 against 22. Identical answers, right or wrong, go from 340 to 389 against 465 observed. For Qwen3 direct the per-item fits expect 5.6 member repeats against 39 (independent: 2.1): its members slip at ε = 0.84–1.0, so even a member kept for both samples rarely gives its exact answer twice. Of Qwen3's 645 items with identical answers, right or wrong, the independent fits expect 21 and the per-item fits 42.
- **What carries Qwen3's α.** At each fitted state, an item's pair favours a shared strategy draw when Σ_h π_h(x) P(y₁ | h) P(y₂ | h) exceeds m(y₁) m(y₂). Every identical pair does (that ratio is at least 1 whenever y₁ = y₂), so every repeated near miss counts towards stickiness: on knapsack all 148 and 161 of Qwen3-14B's and -32B's, on C E5 all 63 of Qwen3-14B's. So do many pairs of different answers, wherever both answers are likelier under the same members (87 of Qwen3-32B's 120 on knapsack, 66 of Qwen3-14B's 118; reviewer's check on the committed states, PR #70). Qwen3's high λ therefore says mostly that its two answers to an item are the same or close to the same member's answer, not that it ran a member's procedure exactly twice: with slips independent per sample the model can express a repeated answer only as a shared strategy.
- **Special tokens** (gpt-oss's UNSAT on A/H E5 and C E5): 23 observed, 14 → 16 expected.
- **With template members it moves where templates match.** The templates' own answers recur on 120 of Qwen3's items (124 with gpt-oss's four). The independent fits with templates expect 56 of them, which is TEMPLATES.md's 57 again; the per-item fits expect 86. On A/H E5 SAT the per-item fits reproduce them: 41 observed, 22.0 → 38.5 expected (Qwen3-14B), 15 observed, 9.8 → 12.9 (Qwen3-32B), and these two fits pass every pair check. CYCLE on Qwen3-14B's colourings goes from 4.5 to 13.4 against 21. On C E5 SAT it does not move: Qwen3-14B repeats the all-true assignment on 41 items, and the fits expect 19.6 and 20.3, because ALL-TRUE slips at ε = 0.57 there and two samples that both use it give its exact answer only (1 − ε)² ≈ 0.18 of the time, kept or not.

Where the repeated unmatched answers lie (`per_item_eval.py observed`, data only): within reach of a slipping member's slip under KEQ-r, so that a slip both samples share could produce them, and the distance to the nearest zoo member.

<!-- BEGIN pi:observed -->
| Unit | Run | Repeated unmatched answers | Within a slipping member's reach | Nearest member at 1 | Nearest member at 2 | Nearest member at 3 | Nearest member at 4-6 | Nearest member at >6 | No member to compare |
|---|---|---|---|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | 117 | 28 (reach 6) | 0 | 0 | 3 | 27 | 87 | 0 |
| C E2 colouring | Qwen3-32B direct | 17 | 12 (reach 6) | 0 | 1 | 3 | 8 | 5 | 0 |
| C E2 colouring | gpt-oss-20b low effort | 2 | 2 (reach 6) | 0 | 1 | 0 | 1 | 0 | 0 |
| C E2 colouring | gpt-oss-120b low effort | 17 | 17 (reach 6) | 2 | 2 | 0 | 13 | 0 | 0 |
| C E2 knapsack | Qwen3-14B direct | 153 | 148 (reach 3) | 81 | 35 | 32 | 5 | 0 | 0 |
| C E2 knapsack | Qwen3-32B direct | 163 | 161 (reach 3) | 62 | 76 | 23 | 2 | 0 | 0 |
| C E2 knapsack | gpt-oss-20b low effort | 6 | 6 (reach 3) | 1 | 3 | 2 | 0 | 0 | 0 |
| C E2 knapsack | gpt-oss-120b low effort | 9 | 9 (reach 3) | 2 | 4 | 3 | 0 | 0 | 0 |
| A/H E5 SAT | Qwen3-14B direct | 46 | 17 (reach 4) | 1 | 4 | 5 | 26 | 10 | 0 |
| A/H E5 SAT | Qwen3-32B direct | 17 | 7 (reach 4) | 2 | 2 | 1 | 9 | 3 | 0 |
| A/H E5 SAT | gpt-oss-20b low effort | 4 | 4 (reach 4) | 0 | 1 | 2 | 1 | 0 | 0 |
| A/H E5 SAT | gpt-oss-120b low effort | 1 | 0 (reach 4) | 0 | 0 | 0 | 1 | 0 | 0 |
| C E5 SAT, state given | Qwen3-14B direct | 66 | 63 (reach 6) | 1 | 8 | 15 | 39 | 3 | 0 |
| C E5 SAT, state given | Qwen3-32B direct | 19 | 18 (reach 6) | 2 | 2 | 6 | 8 | 1 | 0 |
<!-- END pi:observed -->

The repeated near misses are the rest of the gap. Of Qwen3's 316 repeated unmatched knapsack answers, 309 are within the reach of a slipping member's slip (one to three items from a member's packing: under-filled greedy packings); so are 63 of the 66 on C E5, Qwen3-14B. With slips independent per sample, two samples land on the same near miss only by chance. On colouring it is different: 87 of Qwen3-14B's 117 repeated colourings are more than six vertices from every member, answers no member and no slip produces (TEMPLATES' CYCLE covers 21 of the 117).

So the data split the residue in two. Answers far from every member that recur are members the zoo lacks; nothing in the noise model or the strategy model makes q repeat, and it should not. Answers near a member that recur, and members' exact answers recurring at the rate gpt-oss's runs show and Qwen3's runs exceed (each against its own fit), say that the answer is fixed per item too, not just the choice of procedure: a run that slips on an item slips the same way again. In Qwen3's direct runs, sampled at temperature 0.7 with top-k 20, some of that may be the sampling itself, which makes a second sample more like the first whatever the model computes (§5.1). A slip shared by the samples that share a strategy, the alternative §2.1 left out, would model it; it is the next extension if the direct condition's residue matters.

### 5.3 How the weights move

Per fit, independent → per-item: q's weight, the slip rate, every weight that moves by more than 0.03, and the widest 95% interval.

<!-- BEGIN pi:weights -->
| Unit | Run | π₀ (q): independent → per-item | ε | Weights that move by more than 0.03 | Widest 95% interval |
|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | 0.94 → 0.90 | 1.00 → 1.00 | unexplained (q) 0.94 → 0.90 | 0.09 → 0.11 |
| C E2 colouring | Qwen3-32B direct | 0.84 → 0.84 | 1.00 → 1.00 | none | 0.11 → 0.12 |
| C E2 colouring | gpt-oss-20b low effort | 0.09 → 0.09 | 0.62 → 0.62 | none | 0.10 → 0.10 |
| C E2 colouring | gpt-oss-120b low effort | 0.01 → 0.01 | 0.43 → 0.43 | none | 0.13 → 0.13 |
| C E2 knapsack | Qwen3-14B direct | 0.08 → 0.10 | 0.85 → 0.84 | none | 0.32 → 0.27 |
| C E2 knapsack | Qwen3-32B direct | 0.11 → 0.16 | 0.94 → 0.92 | RATIO+BEST-SINGLE = RATIO-PREFIX 0.55 → 0.43; unexplained (q) 0.11 → 0.16; DIFF 0.13 → 0.18 | 0.35 → 0.29 |
| C E2 knapsack | gpt-oss-20b low effort | 0.02 → 0.03 | 0.26 → 0.25 | none | 0.13 → 0.13 |
| C E2 knapsack | gpt-oss-120b low effort | 0.02 → 0.02 | 0.15 → 0.14 | none | 0.13 → 0.14 |
| A/H E5 SAT | Qwen3-14B direct | 1.00 → 0.97 | 1.00 → 1.00 | none | 0.05 → 0.09 |
| A/H E5 SAT | Qwen3-32B direct | 1.00 → 0.98 | 1.00 → 1.00 | none | 0.07 → 0.06 |
| A/H E5 SAT | gpt-oss-20b low effort | 0.85 → 0.85 | 0.91 → 0.91 | none | 0.17 → 0.17 |
| A/H E5 SAT | gpt-oss-120b low effort | 0.67 → 0.67 | 0.71 → 0.71 | none | 0.22 → 0.22 |
| C E5 SAT, state given | Qwen3-14B direct | 0.33 → 0.28 | 1.00 → 0.99 | DPLL from state (D) 0.03 → 0.12; POLARITY (C0, ignores state) 0.43 → 0.38; unexplained (q) 0.33 → 0.28 | 0.31 → 0.27 |
| C E5 SAT, state given | Qwen3-32B direct | 0.07 → 0.07 | 0.98 → 0.98 | none | 0.24 → 0.23 |
| C E5 SAT, state given | gpt-oss-20b low effort | 0.05 → 0.05 | 0.68 → 0.68 | none | 0.18 → 0.18 |
| C E5 SAT, state given | gpt-oss-120b low effort | 0.05 → 0.04 | 0.42 → 0.43 | none | 0.13 → 0.13 |
<!-- END pi:weights -->

With template members:

<!-- BEGIN pi:weights-templates -->
| Unit | Run | π₀ (q): independent → per-item | ε | Weights that move by more than 0.03 | Widest 95% interval |
|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | 0.82 → 0.80 | 0.31 → 0.39 | none | 0.13 → 0.14 |
| C E2 colouring | Qwen3-32B direct | 0.84 → 0.84 | 1.00 → 1.00 | none | 0.12 → 0.12 |
| C E2 colouring | gpt-oss-20b low effort | 0.09 → 0.09 | 0.62 → 0.62 | none | 0.10 → 0.10 |
| C E2 colouring | gpt-oss-120b low effort | 0.01 → 0.01 | 0.43 → 0.43 | none | 0.13 → 0.13 |
| C E2 knapsack | Qwen3-14B direct | 0.08 → 0.10 | 0.85 → 0.84 | none | 0.32 → 0.27 |
| C E2 knapsack | Qwen3-32B direct | 0.11 → 0.16 | 0.94 → 0.92 | RATIO+BEST-SINGLE = RATIO-PREFIX 0.55 → 0.43; unexplained (q) 0.11 → 0.16; DIFF 0.13 → 0.18 | 0.33 → 0.28 |
| C E2 knapsack | gpt-oss-20b low effort | 0.02 → 0.03 | 0.26 → 0.25 | none | 0.12 → 0.13 |
| C E2 knapsack | gpt-oss-120b low effort | 0.02 → 0.02 | 0.15 → 0.14 | none | 0.14 → 0.14 |
| A/H E5 SAT | Qwen3-14B direct | 0.19 → 0.20 | 0.04 → 0.03 | none | 0.22 → 0.22 |
| A/H E5 SAT | Qwen3-32B direct | 0.52 → 0.52 | 0.16 → 0.17 | none | 0.19 → 0.20 |
| A/H E5 SAT | gpt-oss-20b low effort | 0.68 → 0.69 | 0.44 → 0.42 | none | 0.23 → 0.22 |
| A/H E5 SAT | gpt-oss-120b low effort | 0.59 → 0.58 | 0.59 → 0.60 | none | 0.25 → 0.25 |
| C E5 SAT, state given | Qwen3-14B direct | 0.01 → 0.01 | 0.57 → 0.57 | none | 0.10 → 0.11 |
| C E5 SAT, state given | Qwen3-32B direct | 0.00 → 0.00 | 0.91 → 0.91 | none | 0.27 → 0.24 |
| C E5 SAT, state given | gpt-oss-20b low effort | 0.03 → 0.02 | 0.63 → 0.63 | none | 0.17 → 0.16 |
| C E5 SAT, state given | gpt-oss-120b low effort | 0.05 → 0.05 | 0.41 → 0.41 | none | 0.12 → 0.12 |
<!-- END pi:weights-templates -->

The weights barely move. On 13 of the 16 fits (15 with templates) no weight moves by more than 0.03, and on a third, Qwen3-14B's colourings, only π₀ does (0.94 → 0.90). The two exceptions are Qwen3's direct fits where most answers are near misses that recur: Qwen3-32B knapsack (RATIO+BEST-SINGLE 0.55 → 0.43, DIFF 0.13 → 0.18, π₀ 0.11 → 0.16, with α at its lower bound) and Qwen3-14B C E5 without templates (POLARITY 0.43 → 0.38, DPLL 0.03 → 0.12, π₀ 0.33 → 0.28; with templates ALL-TRUE takes 0.94 → 0.92 and POLARITY 0.04 → 0.05). The intervals barely change either (each fit's widest moves by −0.06 to +0.04): the cluster bootstrap already resamples an item's two samples together, so the independent fit's intervals were already honest about the dependence between them as far as the weights go (and the recovery runs say the same, §4). The slip rate moves by at most 0.02, except on Qwen3-14B's colourings with templates (0.31 → 0.39).

### 5.4 Predictive checks

The single-answer checks (exact, beyond reach, special token, distance profile) on both samples' answers, and the pair checks (same-wrong repeats per class, identical answers), each against the fake pair data sets drawn from the fit; "pass" if none fails.

<!-- BEGIN pi:ppc -->
| Unit | Run | Independent | Per-item | With templates: independent | Per-item |
|---|---|---|---|---|---|
| C E2 colouring | Qwen3-14B direct | beyond_reach, distance; pairs: unmatched, same answer | pass; pairs: unmatched, same answer | beyond_reach, distance; pairs: unmatched, same answer | beyond_reach; pairs: unmatched, same answer |
| C E2 colouring | Qwen3-32B direct | beyond_reach, distance; pairs: unmatched, same answer | beyond_reach, distance; pairs: unmatched, same answer | beyond_reach, distance; pairs: unmatched, same answer | beyond_reach, distance; pairs: unmatched, same answer |
| C E2 colouring | gpt-oss-20b low effort | pass; pairs: unmatched, member, same answer | pass; pairs: unmatched, same answer | pass; pairs: unmatched, member, same answer | pass; pairs: unmatched, same answer |
| C E2 colouring | gpt-oss-120b low effort | beyond_reach; pairs: unmatched, member, same answer | beyond_reach; pairs: unmatched, member, same answer | beyond_reach; pairs: unmatched, member, same answer | beyond_reach; pairs: unmatched, same answer |
| C E2 knapsack | Qwen3-14B direct | pass; pairs: unmatched, member, same answer | pass; pairs: unmatched, member, same answer | pass; pairs: unmatched, member, same answer | pass; pairs: unmatched, member, same answer |
| C E2 knapsack | Qwen3-32B direct | pass; pairs: unmatched, member, same answer | beyond_reach, distance; pairs: unmatched, member, same answer | pass; pairs: unmatched, member, same answer | pass; pairs: unmatched, member, same answer |
| C E2 knapsack | gpt-oss-20b low effort | beyond_reach; pairs: unmatched, same answer | beyond_reach; pairs: unmatched, same answer | beyond_reach; pairs: unmatched, member, same answer | beyond_reach; pairs: unmatched, same answer |
| C E2 knapsack | gpt-oss-120b low effort | pass; pairs: unmatched, member, same answer | beyond_reach; pairs: unmatched, same answer | pass; pairs: unmatched, member, same answer | beyond_reach; pairs: unmatched, same answer |
| A/H E5 SAT | Qwen3-14B direct | beyond_reach; pairs: unmatched, same answer | beyond_reach; pairs: unmatched, same answer | pass; pairs: unmatched, same answer | pass; pairs: pass |
| A/H E5 SAT | Qwen3-32B direct | pass; pairs: unmatched, same answer | pass; pairs: unmatched, same answer | pass; pairs: unmatched, same answer | pass; pairs: pass |
| A/H E5 SAT | gpt-oss-20b low effort | beyond_reach; pairs: special, same answer | beyond_reach; pairs: special, same answer | pass; pairs: unmatched, special, same answer | pass; pairs: same answer |
| A/H E5 SAT | gpt-oss-120b low effort | pass; pairs: same answer | pass; pairs: same answer | pass; pairs: same answer | pass; pairs: same answer |
| C E5 SAT, state given | Qwen3-14B direct | beyond_reach, special, distance; pairs: unmatched, same answer | exact, beyond_reach, special, distance; pairs: unmatched, same answer | pass; pairs: unmatched, same answer | pass; pairs: unmatched, same answer |
| C E5 SAT, state given | Qwen3-32B direct | special; pairs: unmatched, same answer | exact, special; pairs: unmatched, same answer | pass; pairs: unmatched, same answer | pass; pairs: unmatched, same answer |
| C E5 SAT, state given | gpt-oss-20b low effort | pass; pairs: pass | pass; pairs: pass | pass; pairs: pass | pass; pairs: pass |
| C E5 SAT, state given | gpt-oss-120b low effort | exact, beyond_reach, special, distance; pairs: pass | beyond_reach, special; pairs: pass | beyond_reach, special; pairs: pass | beyond_reach, special; pairs: pass |
<!-- END pi:ppc -->

- **The pair checks are new, and almost every fit fails them, independent or per-item:** without templates 2 of 16 pass under either likelihood (C E5, gpt-oss), with templates 2 independent and 4 per-item (adding Qwen3's two A/H E5 fits). The unmatched repeats fail on 12 of 16 fits under both likelihoods (10 per-item with templates). The member repeats fail on 5 independent fits and 3 per-item ones (6 and 2 with templates): stickiness is what members need.
- **The single-answer checks are about the marginal distribution, which the per-item model leaves almost where it was:** 7 of 16 fits pass them independent, 6 per-item (11 and 10 with templates). The per-item fits fail "exact" on two C E5 fits that pass it independently: with α free, the fit trades a little of the marginal for the pairs.

## 6. What changes for the findings

Nothing committed changes: every result, table and page reproduces, and the option is off.

- **The findings page's fitted weights** (claim 2: EXACT in C E5's thinking condition, POLARITY in its direct condition) are untouched where it matters. The thinking condition has no repeats, so the per-item likelihood is the current one there. In the direct condition POLARITY moves 0.43 → 0.38 (Qwen3-14B) and 0.63 → 0.60 (Qwen3-32B) between the two-sample independent and per-item fits, inside its interval; with templates it stays at 0.04–0.05 and 0.27–0.29. The claim's caveat (a near-all-true default) stands as written.
- **Claim 4 and NOISE_MODEL §4.7, the recurrence of the direct condition's wrong answers:** the per-item likelihood finds the strategy largely fixed per item in Qwen3's direct runs (λ 0.45–1.00 on colouring, knapsack and C E5, gains of 16–127 log-likelihood units) and mostly redrawn in gpt-oss's low-effort runs (λ 0–0.26). Those two kinds of run differ in model, condition and sampling settings at once, so this is not a model difference (§5.1). With a template that names the procedure it reproduces the recurrence (A/H E5); without one it cannot, because q's answers do not repeat. What still recurs beyond it is near misses (knapsack: 309 of 316 within three items of a member) and exact answers of members that usually slip (C E5's ALL-TRUE): in the direct runs the answer itself, not just the choice of procedure, is largely fixed per item, which their low-temperature, top-k sampling favours. Read the §4.7 gap as missing members plus answers fixed per item, not as noise.
- **gpt-oss's member answers recur (31–48% on the findings page) about as a per-item strategy predicts in total:** 57 expected against 60 observed over its eight fits, with λ ≈ 0.2–0.26 where there is signal and the same weights. That is consistent with gpt-oss following those members' procedures more on some items than on others. It does not separate a procedure chosen per item from an answer that the item itself invites, and the total hides misfit by unit (knapsack 27 observed against 34 expected, colouring 33 against 22; §5.2).
- **For the analysis plan:** with one sample per item, nothing changes and nothing can. With repeats, fit the per-item likelihood alongside the independent one and report α: it is a new descriptive statistic (how fixed a run's strategy is per item), comparable only between runs with the same condition and sampling settings, and the weights and their intervals agree with the independent fit's. Repeats are what identify α (items answered once carry no information about it), and more samples per item are what would test a shared-slip extension.

## 7. Limits

- **α is identified only by items with two or more samples.** Every committed run but the eight repeat runs has one sample per item, so there the per-item likelihood is the current one; the option changes nothing on them.
- **Two samples, cheap conditions only.** The repeats cover the direct and low-effort conditions on four units. The thinking condition, the project's primary question, has no repeats; α there is unknown.
- **Model, condition and sampling are confounded.** Every Qwen3 repeat run is the direct condition (temperature 0.7, top-p 0.8, top-k 20, at most 1,024 tokens, no reasoning) and every gpt-oss repeat run is low-effort reasoning (temperature 1.0, top-p 1.0). No comparison of α here is a comparison of models, or of conditions, on its own (§5.1).
- **One α per fit.** Stickiness is one number for every member and q. A member followed deliberately may be stickier than a slip-prone one; per-strategy stickiness needs another construction (a stay probability per strategy, say), not built.
- **q cannot repeat itself.** Off-zoo answers that recur are a missing member, not stickiness; the per-item likelihood says which items go off-zoo together, not which answer they give. Templates are one way to name such members; the rest of the residue (§5.2) has no rule yet.
- **Slips are independent per sample** (§2.1). A repeated near miss is then two samples that share a strategy and happen to slip to the same answer. It still counts towards stickiness (every identical pair does, §5.2), so λ takes up answer-level repetition that a shared slip would explain, and it cannot say whether a repeated near miss is one procedure run twice in the same way or one answer produced twice.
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
