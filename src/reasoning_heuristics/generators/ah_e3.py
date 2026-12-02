"""A/H E3: knee location under finite-size scaling (the shared alpha x n sweep).

Design (A/H §2.6 E3, §2.8 E3). Natural random instances on a density x size grid, with no
rejection, so the generator's own distribution is kept and g is stored. One item per base; a
"set" is one item (there is no counterfactual structure: the dissociation comes from the
trajectory across n, from cells that share m at different alpha, and from E2).

- SAT: uniform random 3-SAT (3 distinct variables per clause, signs Bernoulli(1/2)), m =
  round(alpha n), alpha in {3.0, 3.4, 3.8, 4.0, 4.26, 4.5, 4.8, 5.2, 6.0} x n in {10, 15, 20, 30,
  40}: 45 cells. CNF textbook framing (the library's E3 template). Several cells share m at
  different alpha (n = 10, alpha = 6.0 / n = 15, alpha = 4.0 / n = 20, alpha = 3.0 all have m =
  60), which is what separates DENSITY from LENGTH within one tier.
- COL: G(n, m) on n people, m = round(d n / 2), k = 3, pairs listed in random order (rooms
  framing, as A/H E2). The doc says only "mean degree in 9 levels around the 3-colouring
  transition"; the grid here is d in {2.5, 3.0, 3.4, 3.7, 4.0, 4.3, 4.69, 5.2, 6.0} x the same n:
  45 cells. At n = 10-40 the measured transition sits near d = 3-4.3, well below the asymptotic
  4.69 (kept as a level: it is the DENSITY default), so most levels lie around it; a first grid
  centred on 4.69 left five levels with no colourable graph. The top level stops at 6.0 so that
  G(10, 30) still has ~10^5 isomorphism classes (no dev/test isomorphs).

Members. SAT: the A/H SAT list (`ah_common.sat_members`), with the illustrative LENGTH-M
threshold at m = 85 (alpha 4.26 at the middle n = 20). Two speed changes, recorded in each
member's params: SAMPLE-8 is `SAMPLE-m-DPLL` (the same model; its solution count comes from a
DPLL counter, since enumerating ~10^5 solutions at n = 40 takes seconds), and the Monte Carlo
members use fewer runs (PERCEPTION-NOISE 50, WALK-200 10 runs) to keep the 90-cell sweep near a
minute of CPU. COL: the A/H colouring list without SAMPLE-8. Its P(possible) = 1 - (1 - s/3^n)^8
needs the number s of proper 3-colourings, which the zoo's partition enumeration cannot reach at
n = 30-40. s/3^n is about (2/3)^m: on the sparsest cell (d = 2.5, measured on dev draws) SAMPLE-8
puts 3-7% on "possible" at n = 10, < 0.5% at n = 15 and < 0.05% at n = 20, less on denser cells,
so on this channel it is ALWAYS-IMPOSSIBLE outside the smallest, sparsest cells.

Recorded per item (`params`): the grid cell, n, m, alpha_U / alpha_D (SAT) or mean degree U / D
(COL), prompt tokens; SAT hardness covariates (solution count, log2 solution density). Greedy, UC, WalkSAT and DPLL-b outcomes are the members'
own predictions, and NOISY-EXACT-STEP's trace feature L is the complete DPLL's step count. The
generation stats report the empirical P(positive) per cell.

Not built: the sweep's study size (40 items per cell; dev is 5) and the doc's optional n = 50
(`sat_ns` / `col_ns` take any sizes).
"""

from __future__ import annotations

import math
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import ah_common as A
from reasoning_heuristics.generators.common import GenStats, MemberSpec, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.ah_a import count_models
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.lexicon import PEOPLE, fixed_width_names
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.coloring.render import render_rooms
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.render import render_textbook
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "A/H", "E3"
LEXICON_PARTITIONED = False
DOMAINS = ("SAT", "COL")
SAT_ALPHAS = (3.0, 3.4, 3.8, 4.0, 4.26, 4.5, 4.8, 5.2, 6.0)
COL_DEGREES = (2.5, 3.0, 3.4, 3.7, 4.0, 4.3, 4.69, 5.2, 6.0)
NS = (10, 15, 20, 30, 40)
SAT_LENGTH_THETA = 85  # clauses: alpha 4.26 at n = 20
COL_LENGTH_THETA = 47  # pairs: mean degree 4.69 at n = 20
ROOM_RULE = "No two enemies may share a room."


def _grid(params: dict[str, Any], domain: str) -> list[tuple[int, float]]:
    if domain == "SAT":
        return [(n, a) for n in params.get("sat_ns", NS) for a in params.get("sat_alphas", SAT_ALPHAS)]
    return [(n, d) for n in params.get("col_ns", NS) for d in params.get("col_degrees", COL_DEGREES)]


def cell_name(domain: str, n: int, x: float) -> str:
    return f"SAT/n={n}/a={x}" if domain == "SAT" else f"COL/n={n}/d={x}"


def cells(params: dict[str, Any]) -> list[str]:
    return [cell_name(d, n, x) for d in params.get("domains", DOMAINS) for n, x in _grid(params, d)]


def _with(specs: list[MemberSpec], label: str, name: str | None = None, **params: Any) -> list[MemberSpec]:
    """`specs` with one member's registry name and/or params replaced."""
    out = []
    for lbl, nm, p in specs:
        if lbl == label:
            nm, p = name or nm, {**p, **params}
        out.append((lbl, nm, p))
    if label not in {s[0] for s in specs}:
        raise KeyError(label)
    return out


def sat_specs(walk_runs: int, perception_runs: int) -> list[MemberSpec]:
    specs = A.sat_members(SAT_LENGTH_THETA, budget=8, walk_runs=walk_runs)
    specs = _with(specs, "H SAMPLE-8", "SAMPLE-m-DPLL")
    return _with(specs, "PERCEPTION-NOISE", runs=perception_runs)


def col_specs(perception_runs: int) -> list[MemberSpec]:
    specs = [s for s in A.col_members(3, COL_LENGTH_THETA) if s[0] != "H SAMPLE-8"]
    return _with(specs, "PERCEPTION-NOISE", runs=perception_runs)


def _sat_item(rng, bseed: int, tier: str, n: int, alpha: float, walk_runs: int, perception_runs: int):
    m = round(alpha * n)
    cnf = S.random_ksat(n, m, 3, rng, tuple(fixed_width_names("x", n)))
    task = SatTask(cnf)
    prompt = render_textbook(cnf)
    s = count_models(n, cnf.clauses)
    n_used = len(cnf.used_vars())
    gt = {**truth(task), "n_solutions": s}
    params = {"grid": {"n": n, "alpha": alpha}, "n_decl": n, "n_used": n_used, "m": m,
              "alpha_U": round(m / n_used, 3), "alpha_D": round(m / n, 3),
              "n_solutions": s, "log2_solution_density": round(math.log2(s) - n, 3) if s else None,
              "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
              "length_theta": SAT_LENGTH_THETA, "rejection": "none (natural random 3-SAT)"}
    cell = cell_name("SAT", n, alpha)
    set_id = set_hash(bseed, 'SAT', n, alpha)
    return make_item(vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="SAT", framing="CNF textbook",
                     prompt=prompt, answer_format=A.SAT_FORMAT, task=task, ground_truth=gt,
                     specs=sat_specs(walk_runs, perception_runs), channel=A.SAT_CHANNEL, seed=bseed, tier=tier,
                     generator=__name__, base_hash=sha(task.content_key()), params=params,
                     notes="Shared alpha x n sweep: natural random 3-SAT, no rejection; g stored.",
                     cell_note=f"Cell n = {n}, alpha = {alpha} (m = {m}).")


def _col_item(rng, bseed: int, tier: str, n: int, degree: float, perception_runs: int):
    m = round(degree * n / 2)
    names = [PEOPLE[i] for i in rng.choice(len(PEOPLE), size=n, replace=False)]
    g = G.random_gnm(names, m, rng)
    g = Graph(tuple(names), tuple(g.edges[i] for i in rng.permutation(m)))
    task = ColouringTask(g, 3)
    prompt = render_rooms(g, 3, "enemies", ROOM_RULE)
    used = sum(1 for v in g.vertices if g.degree(v) > 0)
    params = {"grid": {"n": n, "mean_degree": degree}, "n_decl": n, "n_used": used, "m": m,
              "mean_degree_U": round(2 * m / used, 3) if used else None, "mean_degree_D": round(2 * m / n, 3),
              "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
              "length_theta": COL_LENGTH_THETA, "rejection": "none (natural G(n, m))"}
    cell = cell_name("COL", n, degree)
    set_id = set_hash(bseed, 'COL', n, degree)
    return make_item(vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="COL", framing="rooms (themed)",
                     prompt=prompt, answer_format=A.COL_FORMAT, task=task, ground_truth=truth(task),
                     specs=col_specs(perception_runs), channel=A.COL_CHANNEL, seed=bseed, tier=tier,
                     generator=__name__, base_hash=sha(task.content_key()), params=params,
                     notes="Shared mean-degree x n sweep: natural G(n, m), no rejection; colourability stored.",
                     cell_note=f"Cell n = {n}, mean degree = {degree} (m = {m}).")


def generate(tier: str, seed: int, per_cell: int | None = None, domains: list[str] | None = None,
             sat_ns: list[int] = NS, sat_alphas: list[float] = SAT_ALPHAS, col_ns: list[int] = NS,
             col_degrees: list[float] = COL_DEGREES, walk_runs: int = 10, perception_runs: int = 50) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    grid_params = {"sat_ns": sat_ns, "sat_alphas": sat_alphas, "col_ns": col_ns, "col_degrees": col_degrees}
    stats = GenStats()
    positive: dict[str, list[int]] = {}
    items: list = []
    attempt = 0
    for domain in (domains or DOMAINS):
        for n, x in _grid(grid_params, domain):
            for _ in range(per_cell):
                bseed = base_seed(tier, seed, attempt)
                attempt += 1
                stats.attempts += 1
                rng = rng_for(bseed, f"AH-E3-{domain}")
                if domain == "SAT":
                    it = _sat_item(rng, bseed, tier, n, x, walk_runs, perception_runs)
                    pos = it.ground_truth["satisfiable"]
                else:
                    it = _col_item(rng, bseed, tier, n, x, perception_runs)
                    pos = it.ground_truth["colourable"]
                problems = check_set([it]) + ([] if A.discriminates(it) else [f"{it.cell} does not discriminate"])
                if problems:  # no rejection by design: a failed invariant is a bug
                    raise RuntimeError(f"A/H E3 {it.cell}: {problems}")
                items.append(it)
                stats.accepted += 1
                positive.setdefault(it.cell, []).append(int(pos))
    out = stats.to_json()
    out["positive_rate_by_cell"] = {c: round(sum(v) / len(v), 3) for c, v in positive.items()}
    return items, out


def check_set(items: list) -> list[str]:
    """One item per set: the instance is the cell's random model (sizes, clause shape, simple graph)."""
    errs: list[str] = []
    if len(items) != 1:
        return [f"expected one item per set, got {len(items)}"]
    it = items[0]
    task = load_task(it.instance)
    grid = it.params["grid"]
    n = grid["n"]
    if it.domain == "SAT":
        cnf = task.cnf
        alpha = grid["alpha"]
        if it.cell != cell_name("SAT", n, alpha):
            errs.append(f"cell {it.cell} does not match the grid point {grid}")
        if cnf.n != n or cnf.m != round(alpha * n) or it.params["m"] != cnf.m:
            errs.append(f"sizes n = {cnf.n}, m = {cnf.m} do not match n = {n}, alpha = {alpha}")
        if any(len(c) != 3 or len({abs(l) for l in c}) != 3 for c in cnf.clauses):
            errs.append("a clause does not have three distinct variables")
        if task.declared is not None or task.fixed:
            errs.append("declared-variable or fixed-value context on a sweep item")
        gt = it.ground_truth
        if (gt["n_solutions"] > 0) != gt["satisfiable"]:
            errs.append("solution count disagrees with satisfiability")
    else:
        g = task.graph
        d = grid["mean_degree"]
        if it.cell != cell_name("COL", n, d):
            errs.append(f"cell {it.cell} does not match the grid point {grid}")
        if g.n != n or g.m != round(d * n / 2) or task.k != 3:
            errs.append(f"sizes n = {g.n}, m = {g.m}, k = {task.k} do not match n = {n}, d = {d}, k = 3")
        if len({frozenset(e) for e in g.edges}) != g.m or any(u == v for u, v in g.edges):
            errs.append("not a simple graph")
    return errs
