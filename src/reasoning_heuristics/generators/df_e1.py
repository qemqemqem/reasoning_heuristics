"""D/F E1: the budget-line sweep, with a density arm (D/F §2.7 E1, §2.8, §2.9 E1).

**Size sweep.** Matched SAT/UNSAT pairs one literal sign apart (Zhang, Chen & Chen 2026) at
α = 4.26 on the global grid n ∈ {8, 10, 12, 15, 18, 22, 26, 30, 36, 42, 50, 60, 72}. A pair is
built as §2.9 specifies: draw random 3-SAT(n, round(4.26 n)) (three distinct variables per
clause, no repeated clause) until it is UNSAT; then try single literal flips in random order
(incrementally, with selector variables) until one gives a SAT twin with 1-4 solutions; then
rename the variables at random and shuffle the clause order, the same way in both members. The
UNSAT draw is the base item; the SAT twin is derived from it. Cells: `size/n=<n>/UNSAT` and
`size/n=<n>/SAT`, one pair per item per cell.

**Density arm.** Unpaired natural random 3-SAT at n_density (default 22) for α ∈ {3.0, 3.5,
3.9, 4.26, 4.6, 5.2, 6.0}, SAT or UNSAT as drawn. Cells `density/α=<α>`.

Budgets (2k / 8k / 32k caps, DIR) are runner conditions, not item cells: every item is run at
every budget. n*_BE comes from the E0 pilot, so the committed sets cover the whole grid and
each model runs its 9 levels around n*.

**Members** (witness channel: an assignment, or UNSAT): the 6 primary `DPLL-b` variants
(H ∈ {MENTION, INDEX, MOMS} × V ∈ {TRUE, MAJ}, CHR) at b = 64 nodes with Δ = UNSAT;
DPLL[MOMS, MAJ] at b ∈ {8, 512} (Δ = UNSAT) and b = 64 with Δ = FILL, and DPLL[MENTION, TRUE]
at b = 64 with Δ = FILL; `WALK-k` (random init, p = 0.5, k = 5n, near-miss and UNSAT defaults)
and the deterministic WALK (POLARITY init, p = 0, FIRST clause); `MIN-CONFLICTS` (random init,
k = 5n); C-GREEDY (MENTION, never revises, outputs the full assignment), C-UC/STOP, POLARITY;
NOISY-EXACT at ε ∈ {1e-4, 1e-3} (DPLL[MOMS, MAJ] to completion, slip-free with probability
(1 − ε)^W); ALWAYS-UNSAT (A1, which is also B1 UP-k / FLP-1 with Δ = UNSAT: both are idle on
pure 3-CNF, and every item records FLP-1's forced-literal count, 0); DENSITY (A2, θ = 4.26);
RANDOM (H); EXACT. b is fitted per model and budget (§2.7 E2), so the listed b values are a
preview; any b is recomputable from the instance.

**Covariates** (`params.covariates`, §2.7 E1 step 5): N and W of the 6 primary DPLL variants
run to completion or to `node_cap` (default 4096 = the top of the b grid) nodes, flagged `censored` above it (W at the
cap is then a lower bound), and their upper median W; WalkSAT difficulty F_ref (SAT items);
greedy success g(x) (C-GREEDY in MENTION and INDEX order, C-UC/STOP, and the share of random
orders); FLP-1's forced literals (UP and FLP-1 idle on pure 3-CNF); the solution count; the
backbone size (SAT items); the size of a minimal unsatisfiable subset (UNSAT items,
deletion-based, deterministic).

Deviations from the design, all for generation time (pure Python, one minute per eval):
- N and W are capped at `node_cap` nodes (the doc stores them uncapped). The b grid's top is
  2^12 = 4096, so every listed prediction is exact; only the collapse covariate is censored,
  at the large-n levels for the static orders.
- F_ref uses 20 WalkSAT runs at p = 0.5, capped at 3,000 flips (the doc: 100 runs at
  p ∈ {0.2, 0.5}); `f_ref_runs` raises it.
- CBJ's N and W are not stored (CBJ is a secondary variant, not built in heuristics/df_a.py).
- The number of solutions is exact (the doc: enumeration up to 10^4, else approximate).
- The themed twin (product-configuration rendering, §2.9) is not built.
- The answer format is the scorer's `ANSWER:` block, not the doc's final-line JSON (df_a_util).
"""

from __future__ import annotations

from typing import Any

from pysat.solvers import Solver

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E1"
LEXICON_PARTITIONED = False
DEFAULTS: dict[str, Any] = {
    "levels": [8, 10, 12, 15, 18, 22, 26, 30, 36, 42, 50, 60, 72],
    "alpha": 4.26,
    "density_alphas": [3.0, 3.5, 3.9, 4.26, 4.6, 5.2, 6.0],
    "n_density": 22,
    "arms": ["size", "density"],
    "b_mid": 64,
    "b_extra": [8, 512],
    "max_solutions": 4,
    "node_cap": 4096,
    "walk_runs": 50,
    "f_ref_runs": 20,
    "max_attempts": 20_000,
    "repeat_prompt": False,
}


def _fmt_alpha(a: float) -> str:
    return f"{a:g}"


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    out = []
    if "size" in p["arms"]:
        for n in p["levels"]:
            out += [f"size/n={n}/UNSAT", f"size/n={n}/SAT"]
    if "density" in p["arms"]:
        out += [f"density/α={_fmt_alpha(a)}" for a in p["density_alphas"]]
    return out


def members(n: int, p: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    b = p["b_mid"]
    specs = [U.dpll_spec(h, v, b) for h, v in U.df_a.PRIMARY_GRID]
    specs += [U.dpll_spec("MOMS", "MAJ", x) for x in p["b_extra"]]
    specs += [U.dpll_spec("MOMS", "MAJ", b, "FILL"), U.dpll_spec("MENTION", "TRUE", b, "FILL")]
    return specs + U.common_tail(n, walk_runs=p["walk_runs"])


# --- the pair -----------------------------------------------------------------------------------------


def find_twin(cnf: CNF, rng, max_solutions: int) -> tuple[CNF, int, int, int] | None:
    """Single literal flips of an UNSAT formula, in random order, until one is SAT with 1..max
    solutions. Incremental: clause i carries selector s_i; each flipped clause its own selector.
    Returns (twin, clause index, literal position, solutions) or None."""
    n, m = cnf.n, cnf.m
    existing = {frozenset(c) for c in cnf.clauses}
    cands = [(i, j) for i in range(m) for j in range(len(cnf.clauses[i]))]
    order = [cands[int(t)] for t in rng.permutation(len(cands))]
    sel = [n + 1 + i for i in range(m)]
    top = n + m
    with Solver(name=U.GEN_SOLVER, bootstrap_with=[list(c) + [-sel[i]] for i, c in enumerate(cnf.clauses)]) as s:
        for i, j in order:
            c = list(cnf.clauses[i])
            c[j] = -c[j]
            if frozenset(c) in existing:
                continue
            top += 1
            s.add_clause(c + [-top])
            if not s.solve(assumptions=[x for k, x in enumerate(sel) if k != i] + [top]):
                continue
            twin = cnf.with_clauses(cnf.clauses[:i] + (tuple(c),) + cnf.clauses[i + 1:])
            k = U.count_upto(twin, max_solutions + 1)
            if 1 <= k <= max_solutions:
                return twin, i, j, k
    return None


def covariates(cnf: CNF, sat: bool, p: dict[str, Any], seed: int) -> dict[str, Any]:
    out: dict[str, Any] = {"dpll": U.dpll_profile(cnf, p["node_cap"]), "g": U.greedy_success(cnf),
                           "flp1_forced": U.flp1_forced(cnf)}
    if sat:
        out["walksat"] = U.walksat_difficulty(cnf, runs=p["f_ref_runs"], seed=seed)
        out["backbone"] = U.backbone_size(cnf)
    else:
        out["mus_size"] = U.mus_size(cnf)
    return out


def build_item(task: SatTask, cell: str, set_id: str, bseed: int, tier: str, p: dict[str, Any], base_hash: str,
               source_hash: str | None, pair_id: str | None, info: dict[str, Any], note: str) -> Any:
    cnf = task.cnf
    gt = truth(task)
    if gt["satisfiable"]:  # the EXACT set's size (rechecked by the independent model counter)
        gt["n_solutions"] = U.n_solutions(cnf)
    prompt = U.render(cnf, p["repeat_prompt"])
    params = {**info, "n": cnf.n, "m": cnf.m, "alpha": round(cnf.m / cnf.n, 4), "design_cell": cell,
              "covariates": covariates(cnf, gt["satisfiable"], p, bseed),
              "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
              "repeat_prompt": p["repeat_prompt"]}
    return make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="3-SAT", framing="textbook",
        prompt=prompt, answer_format=U.DF_SAT_FORMAT, task=task, ground_truth=gt, specs=members(cnf.n, p),
        channel=U.channel(task, gt.get("n_solutions", 0)), seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
        source_hash=source_hash, pair_id=pair_id, params=params, notes=note,
        cell_note=f"Cell {cell}: compare accuracy along W / budget (D), W alone (NOISY-EXACT), g(x) (C) and pair-level "
                  "agreement (A).")


def make_pair(n: int, bseed: int, tier: str, p: dict[str, Any], stats: GenStats) -> list | None:
    rng = rng_for(bseed, "DFA-E1-P")
    m = round(p["alpha"] * n)
    draws = 0
    while True:
        draws += 1
        if draws > 200:
            stats.reject("no UNSAT draw in 200")
            return None
        base = U.random_3sat(n, m, rng)
        if S.solve(base) is None:
            break
    found = find_twin(base, rng, p["max_solutions"])
    if found is None:
        stats.reject("no single flip gives a SAT twin with 1-4 solutions")
        return None
    twin, ci, lj, _ = found
    perm = [int(x) + 1 for x in rng.permutation(n)]
    order = [int(x) for x in rng.permutation(m)]
    unsat_cnf, sat_cnf = U.relabel(base, perm, order), U.relabel(twin, perm, order)
    unsat_task, sat_task = SatTask(unsat_cnf), SatTask(sat_cnf)
    base_hash = content_hash(unsat_task)
    sid = set_hash(bseed, "DF-E1", n)
    pair_id = f"E1-{sid}"
    flip = {"clause": f"C{order.index(ci) + 1}", "position": lj + 1}
    info = {"arm": "size", "flip": flip, "draws": draws, "target_alpha": p["alpha"], "max_solutions": p["max_solutions"]}
    note = (f"Matched pair at n = {n}: the two formulas differ only in the sign of literal {lj + 1} of clause "
            f"{flip['clause']}, which decides SAT vs UNSAT; names, clause order and literal order are shared.")
    return [build_item(unsat_task, f"size/n={n}/UNSAT", sid, bseed, tier, p, base_hash, None, pair_id, info, note),
            build_item(sat_task, f"size/n={n}/SAT", sid, bseed, tier, p, base_hash, base_hash, pair_id, info, note)]


def make_density(alpha: float, bseed: int, tier: str, p: dict[str, Any]) -> list:
    n = p["n_density"]
    rng = rng_for(bseed, "DFA-E1-D")
    cnf = U.shuffle_names(U.random_3sat(n, round(alpha * n), rng), rng)
    task = SatTask(cnf)
    sid = set_hash(bseed, "DF-E1-density", alpha)
    cell = f"density/α={_fmt_alpha(alpha)}"
    note = f"Density arm: natural random 3-SAT at n = {n}, α = {alpha:g} (unpaired; SAT or UNSAT as drawn)."
    return [build_item(task, cell, sid, bseed, tier, p, content_hash(task), None, None,
                       {"arm": "density", "target_alpha": alpha}, note)]


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    if "size" in p["arms"]:
        for n in p["levels"]:
            done = 0
            while done < per_cell:
                bseed = base_seed(tier, seed, attempt)
                attempt += 1
                stats.attempts += 1
                CC.guard(attempt, p, stats, f"D/F E1 n={n}")
                pair = make_pair(n, bseed, tier, p, stats)
                if pair is None:
                    continue
                problems = check_set(pair)
                if problems:
                    stats.reject("set invariant failed: " + problems[0][:60])
                    continue
                items += pair
                done += 1
                stats.accepted += 1
    if "density" in p["arms"]:
        for alpha in p["density_alphas"]:
            for _ in range(per_cell):
                bseed = base_seed(tier, seed, attempt)
                attempt += 1
                stats.attempts += 1
                items += make_density(alpha, bseed, tier, p)
                stats.accepted += 1
    out = stats.to_json()
    out["sat_share_by_density"] = {
        _fmt_alpha(a): sum(1 for it in items if it.params["arm"] == "density" and it.params["target_alpha"] == a
                           and it.ground_truth["satisfiable"])
        for a in p["density_alphas"]} if "density" in p["arms"] else {}
    return items, out


# --- set invariants -----------------------------------------------------------------------------------


def _independent_flp1_idle(cnf: CNF) -> bool:
    """Validator path: no single literal conflicts under CaDiCaL's propagation (FLP-1 idle)."""
    with Solver(name=U.CHECK_SOLVER, bootstrap_with=[list(c) for c in cnf.clauses]) as s:
        return all(s.propagate(assumptions=[lit])[0] for v in range(1, cnf.n + 1) for lit in (v, -v))


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    arm = items[0].params.get("arm")
    tasks = [load_task(it.instance) for it in items]
    for it, t in zip(items, tasks):
        cnf = t.cnf
        if not U.pure_3cnf(cnf) or len({frozenset(c) for c in cnf.clauses}) != cnf.m:
            errs.append(f"{it.cell}: not pure 3-CNF with distinct clauses")
        if (it.params["covariates"]["flp1_forced"] == 0) != _independent_flp1_idle(cnf):
            errs.append(f"{it.cell}: FLP-1 forced count disagrees with the independent propagation check")
        if cnf.var_names != U.names(cnf.n):
            errs.append(f"{it.cell}: variables are not x1..xn")
    if arm == "density":
        if len(items) != 1:
            return errs + [f"density set has {len(items)} items"]
        it, t = items[0], tasks[0]
        if t.cnf.m != round(it.params["target_alpha"] * t.cnf.n):
            errs.append("density item: m != round(α n)")
        return errs
    by = {it.cell.rsplit("/", 1)[1]: (it, t) for it, t in zip(items, tasks)}
    if sorted(by) != ["SAT", "UNSAT"]:
        return errs + [f"pair has cells {sorted(by)}"]
    (u, tu), (s, ts) = by["UNSAT"], by["SAT"]
    if u.ground_truth["satisfiable"] or not s.ground_truth["satisfiable"]:
        errs.append("the pair is not one UNSAT and one SAT formula")
    if not 1 <= s.ground_truth["n_solutions"] <= s.params["max_solutions"]:
        errs.append(f"SAT twin has {s.ground_truth['n_solutions']} solutions")
    a, b = tu.cnf, ts.cnf
    if a.var_names != b.var_names or a.m != b.m or a.m != round(u.params["target_alpha"] * a.n):
        errs.append("names or sizes differ, or m != round(4.26 n)")
    diffs = [(i, j) for i, (ca, cb) in enumerate(zip(a.clauses, b.clauses)) for j, (x, y) in enumerate(zip(ca, cb)) if x != y]
    if len(diffs) != 1 or a.clauses[diffs[0][0]][diffs[0][1]] != -b.clauses[diffs[0][0]][diffs[0][1]]:
        errs.append(f"the pair differs in {len(diffs)} literal positions, not one sign")
    elif s.params["flip"] != {"clause": f"C{diffs[0][0] + 1}", "position": diffs[0][1] + 1}:
        errs.append("recorded flip position is wrong")
    if abs(tokens.count(u.prompt) - tokens.count(s.prompt)) > 2:
        errs.append("pair prompts differ by more than 2 tokens")
    if u.prompt.count("NOT ") - s.prompt.count("NOT ") not in (1, -1):
        errs.append("pair prompts do not differ by one NOT")
    return errs
