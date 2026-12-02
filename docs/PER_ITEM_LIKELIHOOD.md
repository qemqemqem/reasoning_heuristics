# The per-item strategy likelihood

*2026-12-01. An option for the mixture fits, off by default: a model's repeated samples of one item share a strategy distribution instead of being independent draws. The code is `mixture._PerItemStepper` (the likelihood and its EM), behind `UnitModel(per_item=True)`; `fake.simulate_samples` draws repeated samples from it; `python -m reasoning_heuristics.identify.recovery per-item` is its recovery harness; `analysis/per_item_eval.py` fits it to the repeat runs. The numbers are in [analysis/out/per_item/](../analysis/out/per_item/), and the tables below come from `python analysis/per_item_eval.py tables`. No committed result changes: every fit, table and page is as it was, and the code's default path reproduces the committed numbers exactly (§2.4).*

SUMMARY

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

**Slips are independent per sample** (decided here, the default and the only option built). Given a strategy, each sample slips, or not, on its own, and lands on its own near miss. The alternative, one slip per table, would make a member's near misses repeat exactly; it is not built, because a slip that recurs is better read as a procedure of its own, and the data below say whether the residue of repeated near misses is large enough to need it (§5).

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

The Stage 0 design (NOISE_MODEL §4.3) with repeats: on the four gated units at their pilot sizes (pc20: C E2 colouring and knapsack, A/H E5 SAT; pc40: C E5 SAT with the state given), the planted 60/30/10 triple of RECOVERY.md answers every item twice under the pre-registered noise (ε = 0.1, ρ = 0.3, uniform q), the two samples' strategies drawn per item at α = 0.3, 3, 30 and ∞ (λ = 0.77, 0.25, 0.03, 0), and pure q. Each replicate is fitted with the per-item likelihood under KEQ-r, and with independent draws on the same data. The weights get RECOVERY.md's gates (|bias| ≤ 0.05 on every identified quantity, coverage ≥ 0.9 on every planted one, median width ≤ 0.2); α gets the same thresholds on the λ scale.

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

ALPHA_PROSE

### 5.2 Recurrence: predicted against observed

Items whose two answers are the same wrong answer, by sample 0's class (as in NOISE_MODEL §4.7): observed, then expected under the independent and the per-item fit; then the same two with template members. The last column counts the unmatched repeats that are a template's answer, under the fits with templates. Expected counts are means over the fake pair data sets.

<!-- BEGIN pi:recurrence -->
<!-- END pi:recurrence -->

RECURRENCE_PROSE

Where the repeated unmatched answers lie (`per_item_eval.py observed`, data only): within reach of a slipping member's slip under KEQ-r, so that a slip both samples share could produce them, and the distance to the nearest zoo member.

<!-- BEGIN pi:observed -->
<!-- END pi:observed -->

OBSERVED_PROSE

### 5.3 How the weights move

Per fit, independent → per-item: q's weight, the slip rate, every weight that moves by more than 0.03, and the widest 95% interval.

<!-- BEGIN pi:weights -->
<!-- END pi:weights -->

With template members:

<!-- BEGIN pi:weights-templates -->
<!-- END pi:weights-templates -->

WEIGHTS_PROSE

### 5.4 Predictive checks

The single-answer checks (exact, beyond reach, special token, distance profile) on both samples' answers, and the pair checks (same-wrong repeats per class, identical answers), each against the fake pair data sets drawn from the fit; "pass" if none fails.

<!-- BEGIN pi:ppc -->
<!-- END pi:ppc -->

PPC_PROSE

## 6. What changes for the findings

FINDINGS_PROSE

## 7. Limits

- **α is identified only by items with two or more samples.** Every committed run but the eight repeat runs has one sample per item, so there the per-item likelihood is the current one; the option changes nothing on them.
- **Two samples, cheap conditions only.** The repeats cover the direct and low-effort conditions on four units. The thinking condition, the project's primary question, has no repeats; α there is unknown.
- **One α per fit.** Stickiness is one number for every member and q. A member followed deliberately may be stickier than a slip-prone one; per-strategy stickiness needs another construction (a stay probability per strategy, say), not built.
- **q cannot repeat itself.** Off-zoo answers that recur are a missing member, not stickiness; the per-item likelihood says which items go off-zoo together, not which answer they give. Templates are one way to name such members; the rest of the residue (§5.2) has no rule yet.
- **Slips are independent per sample** (§2.1). A repeated near miss of a member counts against stickiness rather than for it.
- **Exploratory.** The model was specified after seeing the repeat samples, so fits with it are exploratory on these runs, as KEQ-r and the templates are.

## Reproduce

Everything heavy runs on the agent box (`remote-run`), three worker processes, niced; `analysis/per_item_run.sh` holds the steps.

```bash
# the 16 fits, independent and per-item, with recurrence and predictive checks (without and with templates)
remote-run start per-item -- bash analysis/per_item_run.sh fits fits-templates recovery-pc20 recovery-pc40
remote-run fetch per-item analysis/out/per_item
# or one step by hand
OMP_NUM_THREADS=1 python analysis/per_item_eval.py fits --noise KEQ-r --workers 3 --out analysis/out/per_item/fits_KEQ-r.json
OMP_NUM_THREADS=1 python -m reasoning_heuristics.identify.recovery per-item --items data/items/pc20 --label pc20 \
    --units 'C_E2/colouring;C_E2/knapsack;AH_E5/SAT' --alphas 0.3,3,30,inf --null-q --reps 100 --boot 100 \
    --noise KEQ-r --independent --workers 3 --out analysis/out/per_item/recovery_pc20_KEQ-r.json
# this page's tables
python analysis/per_item_eval.py tables --write-doc     # or --check
```

In code: `UnitModel(unit, noise=CANDIDATES["KEQ-r"], per_item=True)`, then `fit(um.tensors(obs))`; α is in `res.extra["per_item"]`.
