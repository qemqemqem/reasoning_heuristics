"""D/F E2: fitting the search budget b, and the D/F dissociation quadrants (D/F §2.7 E2, §2.8, §2.9 E2).

**The quadrant set.** All items satisfiable, at fixed n = n_Q and α = 4.26, in four between-item
cells: DPLL work W (low / high) × WalkSAT difficulty F_ref (low / high).

- **W** is the upper median, over the 6 primary `DPLL-b` variants (H ∈ {MENTION, INDEX, MOMS} ×
  V ∈ {TRUE, MAJ}, CHR) run to completion, of the work (clause visits) each spends (§2.9).
- **F_ref** is the median number of WalkSAT/SKC flips to a solution over 60 runs from random
  starts at p = 0.5, a run capped at 3,000 flips counting as 3,000 (§2.9).
- **Proposal ensembles**, alternating: natural random 3-SAT conditioned on SAT with ≤ 30
  solutions, and q-hidden planted formulas (Jia, Moore & Strain 2005) with q = (√5 − 1)/2, the
  value that balances each variable's expected occurrences agreeing and disagreeing with the
  hidden assignment (so MAJ agreement with it is 0.5 in expectation; every item records its
  measured agreement), also kept only with ≤ 30 solutions. Every item records its `ensemble`,
  so quadrant effects can be tested within each.
- **Selection.** Candidates accumulate in a pool per n_Q; W and F_ref are split at the pool's
  terciles (low = at most the lower tercile cut, high = at least the upper one), and the pool
  grows until every quadrant holds `per_cell` candidates (or `max_pool` is reached, which
  fails loudly). Within each quadrant the candidates whose log #solutions is nearest the pool
  median are kept (ties: backbone nearest the pool median, then draw order), and the matching
  covariates are recorded: #solutions, backbone, g(x), FLP-1, polarity agreement (with the
  hidden assignment, or the best over the solutions), clause-length statistics (pure 3-CNF).
- Cells: `n=<n_Q>/W-<low|high>/F-<low|high>` for each n_Q in `levels` (default 15 and 22).

**Members:** the 6 primary DPLL variants at b = 16 (Δ = UNSAT), DPLL[MOMS, MAJ] at b ∈ {4, 64}
and at b = 16 with Δ = FILL; `WALK-k` at k = n and k = 5n (random init, p = 0.5; near-miss and
UNSAT defaults at 5n) and the deterministic WALK; `MIN-CONFLICTS`; C-GREEDY, C-UC/STOP,
POLARITY; NOISY-EXACT (ε ∈ {1e-4, 1e-3}); ALWAYS-UNSAT (A1 = B1 with Δ = UNSAT); DENSITY (A2);
RANDOM; EXACT. The b̂ fit itself (5-fold cross-validation over b ∈ {2^0 … 2^12}) is analysis,
not generation: any b is recomputable from the instance.

Deviations from the design:
- **n_Q levels.** The doc's n_Q ∈ {15, 22, 30, 42} is the level nearest each model's n*_BE.
  The committed sets build 15 and 22 (`levels`); 30 and 42 are a parameter away but slow in
  pure Python (complete DPLL runs and 60 WalkSAT runs per pool candidate, with pools of
  hundreds), so they are left for when a model's n* calls for them.
- **Constructions.** The flagged constructions for thin off-diagonal cells (2-hidden formulas
  for W high × F low; a planted size-2 weak backdoor in deceptive fill for W low × F high) are
  not built: the natural and q-hidden pool fills every cell at these sizes. Every item is
  therefore "natural" in the doc's sense of the ≥ 50% rule (q-hidden is a proposal ensemble).
- 100 items per quadrant is the study size; tiers use `per_cell` (smoke 1, dev 5).
- The answer format is the scorer's `ANSWER:` block, not the doc's final-line JSON (df_a_util).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E2"
LEXICON_PARTITIONED = False
QUADRANTS = [("low", "low"), ("low", "high"), ("high", "low"), ("high", "high")]
GOLDEN_Q = (math.sqrt(5) - 1) / 2
DEFAULTS: dict[str, Any] = {
    "levels": [15, 22],
    "alpha": 4.26,
    "max_solutions": 30,
    "ensembles": ["natural", "q-hidden"],
    "q": GOLDEN_Q,
    "node_cap": 16384,
    "f_ref": {"runs": 60, "p": 0.5, "cap": 3000},
    "b_mid": 16,
    "b_extra": [4, 64],
    "walk_runs": 50,
    "min_pool": 12,
    "max_pool": 3000,
    "max_draws": 200,
    "repeat_prompt": False,
}


def cell_name(n: int, w: str, f: str) -> str:
    return f"n={n}/W-{w}/F-{f}"


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    return [cell_name(n, w, f) for n in p["levels"] for w, f in QUADRANTS]


def members(n: int, p: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    b = p["b_mid"]
    specs = [U.dpll_spec(h, v, b) for h, v in U.df_a.PRIMARY_GRID]
    specs += [U.dpll_spec("MOMS", "MAJ", x) for x in p["b_extra"]]
    specs.append(U.dpll_spec("MOMS", "MAJ", b, "FILL"))
    specs.append((f"WALK-k[RANDOM init,p=0.5] k={n} Δ=near-miss", "DFA-WALK",
                  {"k": n, "p": 0.5, "init": "RANDOM", "pick": "RANDOM", "runs": p["walk_runs"], "seed": 0,
                   "default": "NEAR-MISS"}))
    return specs + U.common_tail(n, walk_runs=p["walk_runs"])


# --- candidates -------------------------------------------------------------------------------------


def draw_candidate(n: int, ensemble: str, bseed: int, p: dict[str, Any], stats: GenStats) -> dict[str, Any] | None:
    """One pool candidate: a satisfiable formula with ≤ max_solutions solutions, renamed and
    shuffled, with its W, F_ref and matching covariates."""
    rng = rng_for(bseed, "DFA-E2-N" if ensemble == "natural" else "DFA-E2-Q")
    m = round(p["alpha"] * n)
    hidden = None
    for _ in range(p["max_draws"]):
        if ensemble == "natural":
            cnf = U.random_3sat(n, m, rng)
        else:
            cnf, hidden = U.q_hidden(n, m, p["q"], rng)
        k = U.count_upto(cnf, p["max_solutions"] + 1)
        if 1 <= k <= p["max_solutions"]:
            break
    else:
        stats.reject(f"{ensemble}: no draw with 1-{p['max_solutions']} solutions")
        return None
    perm = [int(x) + 1 for x in rng.permutation(n)]
    cnf = U.relabel(cnf, perm, [int(x) for x in rng.permutation(m)])
    if hidden is not None:
        hidden = {f"x{perm[v - 1]}": b for v, b in hidden.items()}
    prof = U.dpll_profile(cnf, p["node_cap"])
    if prof["any_censored"]:
        stats.reject("a DPLL variant reached the node cap")
        return None
    walk = U.walksat_difficulty(cnf, **p["f_ref"], seed=bseed)
    sols = S.all_solutions(cnf)
    if hidden is not None:
        agreement = U.polarity_agreement(cnf, hidden)
    else:
        agreement = max(U.polarity_agreement(cnf, s) for s in sols)
    return {"cnf": cnf, "seed": bseed, "ensemble": ensemble, "W": prof["W_upper_median"], "F": walk["F_ref"],
            "n_solutions": k, "backbone": U.backbone_size(cnf), "dpll": prof, "walksat": walk,
            "g": U.greedy_success(cnf), "flp1_forced": U.flp1_forced(cnf), "polarity_agreement": agreement,
            "hidden": hidden}


def tercile_cuts(values: list[float]) -> tuple[float, float]:
    """(lower cut, upper cut): the values at ranks ⌊(P−1)/3⌋ and ⌈2(P−1)/3⌉ of the sorted pool."""
    s = sorted(values)
    P = len(s)
    return s[(P - 1) // 3], s[-((-2 * (P - 1)) // 3)]


def level(value: float, cuts: tuple[float, float]) -> str | None:
    lo, hi = cuts
    if value <= lo and value < hi:
        return "low"
    if value >= hi and value > lo:
        return "high"
    return None


def quadrant_of(c: dict[str, Any], wc: tuple[float, float], fc: tuple[float, float]) -> tuple[str, str] | None:
    w, f = level(c["W"], wc), level(c["F"], fc)
    return (w, f) if w and f else None


def select(pool: list[dict[str, Any]], per_cell: int) -> tuple[dict, dict[str, Any]] | None:
    wc = tercile_cuts([c["W"] for c in pool])
    fc = tercile_cuts([c["F"] for c in pool])
    by: dict[tuple[str, str], list[dict[str, Any]]] = {q: [] for q in QUADRANTS}
    for c in pool:
        q = quadrant_of(c, wc, fc)
        if q is not None:
            by[q].append(c)
    if any(len(v) < per_cell for v in by.values()):
        return None
    med_sol = float(np.median([math.log2(c["n_solutions"]) for c in pool]))
    med_bb = float(np.median([c["backbone"] for c in pool]))
    chosen = {q: sorted(v, key=lambda c: (abs(math.log2(c["n_solutions"]) - med_sol), abs(c["backbone"] - med_bb),
                                          c["index"]))[:per_cell] for q, v in by.items()}
    info = {"W_cuts": list(wc), "F_cuts": list(fc), "pool_size": len(pool),
            "pool_median_log2_solutions": round(med_sol, 4), "pool_median_backbone": med_bb,
            "quadrant_pool_counts": {f"W-{w}/F-{f}": len(by[(w, f)]) for w, f in QUADRANTS},
            "ensemble_counts": {e: sum(1 for c in pool if c["ensemble"] == e) for e in sorted({c["ensemble"] for c in pool})}}
    return chosen, info


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    pools: dict[str, Any] = {}
    for n in p["levels"]:
        pool: list[dict[str, Any]] = []
        picked = None
        while picked is None:
            if len(pool) >= p["max_pool"]:
                raise RuntimeError(f"D/F E2 n={n}: quadrants not filled by a pool of {len(pool)}; {stats.rejections}")
            bseed = base_seed(tier, seed, attempt)
            ensemble = p["ensembles"][attempt % len(p["ensembles"])]
            attempt += 1
            stats.attempts += 1
            c = draw_candidate(n, ensemble, bseed, p, stats)
            if c is None:
                continue
            c["index"] = len(pool)
            pool.append(c)
            if len(pool) >= p["min_pool"]:
                picked = select(pool, per_cell)
        chosen, info = picked
        pools[f"n={n}"] = info
        for (w, f), cands in chosen.items():
            for c in cands:
                items.append(build_item(c, n, w, f, info, tier, p))
                stats.accepted += 1
    out = stats.to_json()
    out["pools"] = pools
    return items, out


def build_item(c: dict[str, Any], n: int, w: str, f: str, info: dict[str, Any], tier: str, p: dict[str, Any]):
    cnf = c["cnf"]
    task = SatTask(cnf)
    gt = truth(task)
    gt["n_solutions"] = c["n_solutions"]
    prompt = U.render(cnf, p["repeat_prompt"])
    cell = cell_name(n, w, f)
    sid = set_hash(c["seed"], "DF-E2", n)
    params = {"n": n, "m": cnf.m, "alpha": round(cnf.m / n, 4), "design_cell": cell, "W_level": w, "F_level": f,
              "ensemble": c["ensemble"], "q": p["q"] if c["ensemble"] == "q-hidden" else None,
              "W": c["W"], "F_ref": c["F"], "pool": info, "max_solutions": p["max_solutions"],
              "covariates": {"dpll": c["dpll"], "walksat": c["walksat"], "backbone": c["backbone"], "g": c["g"],
                             "flp1_forced": c["flp1_forced"], "polarity_agreement": c["polarity_agreement"],
                             "clause_lengths": [3], "log2_solutions": round(math.log2(c["n_solutions"]), 4)},
              "hidden_assignment": c["hidden"], "node_cap": p["node_cap"], "f_ref_settings": p["f_ref"],
              "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME, "repeat_prompt": p["repeat_prompt"]}
    return make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="3-SAT", framing="textbook", prompt=prompt,
        answer_format=U.DF_SAT_FORMAT, task=task, ground_truth=gt, specs=members(n, p),
        channel=U.channel(task, gt["n_solutions"]), seed=c["seed"], tier=tier, generator=__name__,
        base_hash=content_hash(task), params=params,
        notes=f"Quadrant W {w} × F_ref {f} at n = {n} (pool terciles: W cuts {info['W_cuts']}, F_ref cuts "
              f"{info['F_cuts']}); {c['ensemble']} ensemble. All items are satisfiable.",
        cell_note=f"Cell {cell}: D predicts failure where W exceeds the budget, F where F_ref does.")


# --- set invariants (one item per set: the quadrants are between-item cells) --------------------------


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    if len(items) != 1:
        return [f"set has {len(items)} items, expected 1"]
    it = items[0]
    cnf = load_task(it.instance).cnf
    pr = it.params
    if not it.ground_truth["satisfiable"] or not 1 <= it.ground_truth["n_solutions"] <= pr["max_solutions"]:
        errs.append("not satisfiable with 1..max_solutions solutions")
    if not U.pure_3cnf(cnf) or len({frozenset(c) for c in cnf.clauses}) != cnf.m or cnf.n != pr["n"]:
        errs.append("not pure 3-CNF with distinct clauses at n_Q")
    prof = U.dpll_profile(cnf, pr["node_cap"])
    if prof["W_upper_median"] != pr["W"] or prof["any_censored"]:
        errs.append(f"W recomputes to {prof['W_upper_median']}, stored {pr['W']}")
    walk = U.walksat_difficulty(cnf, **pr["f_ref_settings"], seed=it.seed)
    if walk["F_ref"] != pr["F_ref"]:
        errs.append(f"F_ref recomputes to {walk['F_ref']}, stored {pr['F_ref']}")
    q = quadrant_of({"W": pr["W"], "F": pr["F_ref"]}, tuple(pr["pool"]["W_cuts"]), tuple(pr["pool"]["F_cuts"]))
    if q != (pr["W_level"], pr["F_level"]) or it.cell != cell_name(pr["n"], *q):
        errs.append(f"W / F_ref place the item in quadrant {q}, not its cell {it.cell}")
    if pr["hidden_assignment"] is not None and not S.satisfies(cnf, pr["hidden_assignment"]):
        errs.append("the hidden assignment does not satisfy the formula")
    return errs
