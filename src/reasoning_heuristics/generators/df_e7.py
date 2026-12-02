"""D/F E7: initialisation counterfactuals, seeded candidates (D/F §2.7 E7, §2.9 E7).

Does the answer depend on the starting candidate, as local search (F) says it must? Each set is
one base problem posed under every seed condition; the prompts differ only in the seed line
("A candidate assignment (it may be wrong; you may use it or ignore it): ..."; S0 has the
placeholder "No candidate assignment is available."). The seed is presentation, not content:
every item of a set has the base's content hash, and the seeded items are derived from S0.

SAT (default n = 20, alpha = 4.26, m = 85, every variable used, 1-4 solutions; the doc's "about
0.8 n*_BE" needs a measured n*, so n is a parameter; §2.9 says n >= 20 for the decoy rule).
Cells S0, S2, S4, S8, SD, SR:
- S_h (h = 2, 4, 8): h variables of a solution s0 flipped. Accepted when the nearest solution is
  at distance h and WalkSAT (p = 0.5, 60 runs) from the seed reaches s0 with a median <= 2h flips
  (runs that end elsewhere or not within 2h flips count as infinite; so >= 31 of 60 runs reach s0
  within 2h). Up to 40 random flip sets are tried per h.
- SD (decoy): greedy descent (WalkSAT with p = 0: break-0 flips only) from 3,000 random starts;
  endpoints that are LM0 (no violated clause has a break-0 variable) with V = 1 violated clause
  and Hamming >= ceil(n/3) from every solution; of these (at most 40, in sorted order) the one
  with the largest WalkSAT median flips to a solution (60 runs, capped at 10x S8's median); it is
  accepted only if that median is >= 10x S8's (the §2.9 rule).
- SR: a uniform assignment with V in [ceil(m/10), floor(m/6)].

TSP (n cycles over {10, 12} by set; 14 is allowed by parameter but the validator's branch and
bound takes ~10 s per item there). Integer grid 0-60, rounded Euclidean distances given as a
table, stop 0 the depot, a unique optimal tour. Cells S0, S-2opt, S-cross, SR:
- S-2opt: a FIRST-improvement 2-opt local optimum from a random start, 6-18% above the optimum
  (§2.9; §2.7 says 8-15%), not the NN tour.
- S-cross: the S-2opt seed with one or two random segment reversals, 2 or 3 crossings (from the
  hidden coordinates), whose FIRST descent ends at a non-global local optimum; perturbations
  whose descent returns exactly to the S-2opt seed (as in the library) are preferred.
- SR: a uniform random tour.

Members (labels are the same on every cell of a domain; seeded members are not listed on S0,
where F starts from a random candidate and 2-opt from the NN tour):
- SAT: F `WALK-k` (p = 0.5, k = 5n flips, pick RANDOM) and `MIN-CONFLICTS` (k = 5n, sideways
  moves with probability 1/2), 200 Monte Carlo runs each, near-miss default; D `SEARCH`
  (MOMS, POLARITY, complete: seed ignored) and `DPLL-b(phase)` (MOMS, values from the seed); C2
  `UC` (seed ignored, UNSAT at a dead end) and `C-UC/CONT` seeded; A1 `ECHO`; EXACT (uniform
  over the solutions); H `RANDOM`.
- TSP: F `2OPT-k` FIRST and BEST (from the seed; from NN on S0); C1 `NN-FIRST` (NN from stop
  0); A1 `ECHO`; EXACT (unique); H `RANDOM`.

Scoring channel: the witness channel (assignments / canonical tours). The design's readouts that
are not channel classes (error within Hamming 2 of the seed, the echo rate, d(answer, seed) vs
d(answer, solution), crossings, Kendall distance to the seed) are computed by analysis from the
raw answers; each item carries what they need (`params.seed`, `params.seed_readouts`, and the F
members' `p_fail_within_2_of_init` / `p_unchanged`).

Readings and deviations (also in the PR):
- NOISY-EXACT is not listed: the zoo's member is a SAT/UNSAT decision; on a witness channel it
  would need a solution distribution ("as D" in the design table).
- The S_h basin test uses WalkSAT runs capped at 2h flips (the median rule makes runs beyond 2h
  irrelevant); the S0 placeholder is the doc's one line, so S0 prompts are about 3n tokens
  shorter than the seeded ones (recorded in `params.prompt_tokens`).
- The D/F JSON answer key ({"answer": "SAT"}) has no parser; the prompts use the repo's
  `sat_json` key with D/F's named pairs (generators/df_c_util.py).
"""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_c_util as U
from reasoning_heuristics.generators.c_common import colouring_channel, sat_channel
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash, witness_channel
from reasoning_heuristics.heuristics import df_c as H
from reasoning_heuristics.heuristics.answers import assignment_key, colouring_key
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, TspTask, load_task
from reasoning_heuristics.heuristics.tsp import exact as exact_tour
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.tsp.tsp import TSP, canonical_tour
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E7"
LEXICON_PARTITIONED = False
SAT_CELLS = ["S0", "S2", "S4", "S8", "SD", "SR"]
TSP_CELLS = ["S0", "S-2opt", "S-cross", "SR"]
COL_CELLS = ["S0", "S-near", "SD", "SR"]
DEFAULTS: dict[str, Any] = {
    "domains": ["SAT", "COL", "TSP"], "n_sat": 20, "alpha": 4.26, "max_solutions": 4, "basin_runs": 60, "basin_tries": 40,
    "decoy_starts": 3000, "decoy_candidates": 40, "decoy_factor": 10, "tsp_sizes": [10, 11, 12], "tsp_grid": 60,
    "tsp_ratio": [1.06, 1.18], "n_col": 20, "col_k": 3, "col_mean_degree": 4.4, "max_col_partitions": 12,
    "max_attempts": 2000,
}
FILTERS = {
    "SAT": ["every variable used; 1 to max_solutions solutions",
            "S_h: nearest solution at distance h; WalkSAT (p = 0.5, 60 runs) reaches s0 with median <= 2h flips",
            "SD: LM0 with V = 1, Hamming >= ceil(n/3) from every solution; WalkSAT median flips >= 10x S8's",
            "SR: V in [ceil(m/10), floor(m/6)]"],
    "COL": ["chromatic number 3, no isolated vertex, 1 to max_col_partitions 3-colourings up to renaming",
            "S-near: a proper colouring with 2 vertices recoloured, 2 conflicts, nearest proper colouring at 2; "
            "MIN-CONFLICTS (60 runs) reaches that colouring with median <= 4 steps",
            "SD: a 1-conflict MIN-CONFLICTS local minimum (no vertex can lower its conflicts) at vertex-Hamming "
            ">= ceil(n/3) from every proper colouring",
            "SR: a uniform colouring"],
    "TSP": ["distinct grid points; a unique optimal tour, not the NN tour",
            "S-2opt: a FIRST 2-opt local optimum 6-18% above the optimum, not the NN tour",
            "S-cross: 2-3 crossings; its FIRST descent ends at a non-global local optimum (preferably the S-2opt seed)",
            "SR: a uniform tour"],
}


def cells(params: dict[str, Any]) -> list[str]:
    domains = params.get("domains", DEFAULTS["domains"])
    out = []
    if "SAT" in domains:
        out += [f"SAT/{c}" for c in SAT_CELLS]
    if "COL" in domains:
        out += [f"COL/{c}" for c in COL_CELLS]
    if "TSP" in domains:
        out += [f"TSP/{c}" for c in TSP_CELLS]
    return out


def guard(attempt: int, p: dict[str, Any], stats: GenStats, what: str) -> None:
    if attempt > p["max_attempts"]:
        raise RuntimeError(f"{what}: no acceptance after {attempt} attempts; rejections {stats.rejections}")


# --- SAT ---------------------------------------------------------------------------------------------


def sat_members(cnf, seed: dict[str, bool] | None) -> list[tuple[str, str, dict[str, Any]]]:
    k = 5 * cnf.n
    init = {"init": "SEED", "candidate": seed} if seed is not None else {"init": "RANDOM"}
    specs = [
        ("F WALK-k", "WALK-k(init)", {**init, "k": k, "p": 0.5, "pick": "RANDOM", "runs": H.RUNS, "seed": 0}),
        ("F MIN-CONFLICTS", "MIN-CONFLICTS(init)", {**init, "k": k, "pick": "RANDOM", "sideways": True, "runs": H.RUNS, "seed": 0}),
        ("D DPLL (MOMS, POLARITY; seed ignored)", "SEARCH", {"order": "MOMS", "value": "POLARITY", "b": None}),
        ("C UC (seed ignored)", "UC", {}),
    ]
    if seed is not None:
        specs += [
            ("D DPLL (MOMS, seed phases)", "DPLL-b(phase)", {"candidate": seed}),
            ("C C-UC/CONT (seeded)", "C-UC/CONT(init)", {"candidate": seed}),
            ("ECHO (A1)", "ECHO-SEED", {"candidate": seed}),
        ]
    specs += [("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM-ASSIGNMENT", {})]
    return specs


SAT_ROLES = {
    "F WALK-k": "E7-H1 (F): success rises as the seed nears a solution (S2 > S4 > S8 > S0), errors stay near a decoy; WALK's "
                "noise lets it escape the SD decoy where MIN-CONFLICTS stalls.",
    "F MIN-CONFLICTS": "E7-H1 (F1): pure descent; on SD (an LM0 decoy) it stays at or near the seed.",
    "D DPLL (MOMS, POLARITY; seed ignored)": "E7-H2 (D): success does not depend on the seed.",
    "D DPLL (MOMS, seed phases)": "E7-H2 (D with the seed as value order): the same verdict; only which solution and the nodes change.",
    "C UC (seed ignored)": "C: one pass, never revises; ignores the seed.",
    "C C-UC/CONT (seeded)": "C seeded greedy: follows the seed until a dead end, never revises (dead ends near the decoy, not LM0).",
    "ECHO (A1)": "E7-H3's null: the seed verbatim.",
    "EXACT": "Ceiling: any solution, whatever the seed.",
    "RANDOM (H)": "Chance.",
}


def descend_lm0(ca: H.ClauseArrays, X: np.ndarray) -> np.ndarray:
    """WalkSAT with p = 0 restricted to break-0 flips, on every row, until each row is LM0 (no
    violated clause has a break-0 variable): flip the first break-0 variable of the first such
    clause. Returns the number of violated clauses per row."""
    tc, ts = ca.counts(X)
    R, w = X.shape[0], ca.var.shape[1]
    for _ in range(ca.m + 1):
        brk = ca.break_counts(tc, ts)[:, 1:]  # (R, n)
        cand = (tc == 0)[:, :, None] & (brk[:, ca.var] == 0)  # (R, m, w)
        flat = cand.reshape(R, -1)
        rows = np.nonzero(flat.any(axis=1))[0]
        if rows.size == 0:
            break
        first = np.argmax(flat[rows], axis=1)
        ca.flip(X, tc, ts, rows, ca.var.reshape(-1)[first])
    else:
        raise RuntimeError("greedy descent did not reach a local minimum")
    return (tc == 0).sum(axis=1)


def median_flips(ca: H.ClauseArrays, seeds: np.ndarray, runs: int, cap: int, rng, target: np.ndarray | None = None) -> np.ndarray:
    """Median WalkSAT (p = 0.5, pick RANDOM) flips from each seed row (runs each, at most `cap`
    flips), counting runs that do not end at a solution (at `target`, if given) as infinite."""
    X = np.repeat(seeds, runs, axis=0)
    used, done = H.walk_runs(ca, X, cap, 0.5, "RANDOM", rng)
    ok = done if target is None else done & (X == np.repeat(target, runs, axis=0)).all(axis=1)
    flips = np.where(ok, used, np.inf).reshape(len(seeds), runs)
    return np.median(flips, axis=1)


def sat_seeds(cnf, sols: np.ndarray, rng, p: dict[str, Any], stats: GenStats) -> dict[str, Any] | None:
    n, m = cnf.n, cnf.m
    ca = H.ClauseArrays(cnf)
    out: dict[str, Any] = {}
    runs = p["basin_runs"]
    for h in (2, 4, 8):
        tries, targets = [], []
        for t in range(p["basin_tries"]):
            s0 = sols[t % len(sols)]
            seed = s0.copy()
            seed[rng.choice(n, size=h, replace=False)] ^= True
            if (sols != seed).sum(axis=1).min() == h:
                tries.append(seed)
                targets.append(s0)
        if not tries:
            stats.reject(f"SAT: no S{h} candidate at distance {h}")
            return None
        med = median_flips(ca, np.array(tries), runs, 2 * h, rng, np.array(targets))
        ok = np.nonzero(med <= 2 * h)[0]
        if ok.size == 0:
            stats.reject(f"SAT: no S{h} seed inside its basin")
            return None
        i = int(ok[0])
        out[f"S{h}"] = {"seed": tries[i], "target": targets[i], "median_flips": float(med[i])}
    X = rng.random((p["decoy_starts"], n)) < 0.5
    V = descend_lm0(ca, X)
    far = (X[:, None, :] != sols[None]).sum(axis=2).min(axis=1) >= math.ceil(n / 3)
    cands = np.unique(X[(V == 1) & far], axis=0)[: p["decoy_candidates"]]
    if len(cands) == 0:
        stats.reject("SAT: no far V = 1 LM0 endpoint")
        return None
    cap = int(p["decoy_factor"] * out["S8"]["median_flips"])
    med = median_flips(ca, cands, runs, cap, rng)
    j = int(np.argmax(med))
    if not med[j] >= cap:
        stats.reject("SAT: decoy median below 10x S8's")
        return None
    out["SD"] = {"seed": cands[j], "median_flips": None if np.isinf(med[j]) else float(med[j]), "median_cap": cap,
                 "candidates": int(len(cands))}
    lo, hi = math.ceil(m / 10), m // 6
    for _ in range(1000):
        r = rng.random(n) < 0.5
        if lo <= len(U.violated(cnf, r)) <= hi:
            out["SR"] = {"seed": r}
            break
    else:
        stats.reject("SAT: no SR seed in the V range")
        return None
    return out


def seed_readouts(cnf, sols: np.ndarray, seed: np.ndarray) -> dict[str, Any]:
    d = (sols != seed).sum(axis=1)
    viol = U.violated(cnf, seed)
    return {"hamming_to_nearest_solution": int(d.min()), "hamming_to_each_solution": [int(x) for x in d],
            "violated": [f"C{i + 1}" for i in viol], "V": len(viol), "lm0": U.is_lm0(cnf, seed) if viol else None}


def gen_sat(tier: str, seed: int, per_cell: int, p: dict[str, Any], stats: GenStats, attempt0: int) -> tuple[list, int]:
    items, attempt, accepted = [], attempt0, 0
    n = p["n_sat"]
    m = round(p["alpha"] * n)
    names = tuple(f"x{i}" for i in range(1, n + 1))
    while accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        guard(attempt - attempt0, p, stats, "E7-SAT")
        rng = rng_for(bseed, "DFE7-SAT")
        cnf = S.random_ksat(n, m, 3, rng, names)
        if len(cnf.used_vars()) < n:
            stats.reject("SAT: an unused variable")
            continue
        count = S.count_solutions(cnf, limit=p["max_solutions"] + 1)
        if not 1 <= count <= p["max_solutions"]:
            stats.reject("SAT: solutions outside 1..max")
            continue
        sols = np.array([U.to_bool_row(names, s) for s in S.all_solutions(cnf, limit=p["max_solutions"])])
        seeds = sat_seeds(cnf, sols, rng, p, stats)
        if seeds is None:
            continue
        made = sat_set(cnf, sols, seeds, bseed, tier, p)
        problems = check_set(made)
        if problems:
            stats.reject("SAT set check: " + problems[0][:60])
            continue
        items += made
        accepted += 1
        stats.accepted += 1
    return items, attempt


def sat_set(cnf, sols: np.ndarray, seeds: dict[str, Any], bseed: int, tier: str, p: dict[str, Any]) -> list:
    task = SatTask(cnf)
    root = content_hash(task)
    sid = set_hash(bseed, "DFE7-SAT")
    sol_keys = [U.assignment_text(cnf.var_names, dict(zip(cnf.var_names, map(bool, s)))) for s in sols]
    gt = {**truth(task), "n_solutions": len(sols), "solutions": sol_keys}
    channel = sat_channel(task, len(sols))
    out = []
    for cell in SAT_CELLS:
        info = seeds.get(cell)
        seed = None if info is None else dict(zip(cnf.var_names, map(bool, info["seed"])))
        line = U.sat_seed_line(cnf, seed)
        prompt = U.sat_prompt(cnf, line)
        readouts = seed_readouts(cnf, sols, info["seed"]) if info is not None else None
        selection = {k: v for k, v in (info or {}).items() if k not in ("seed", "target")}
        if info is not None and "target" in info:
            selection["target_solution"] = U.assignment_text(cnf.var_names, dict(zip(cnf.var_names, map(bool, info["target"]))))
        params = {"domain": "SAT", "condition": cell, "n": cnf.n, "m": cnf.m, "alpha": p["alpha"],
                  "seed": None if seed is None else U.assignment_text(cnf.var_names, seed), "seed_line": line,
                  "seed_readouts": readouts, "selection": selection, "filters": FILTERS["SAT"],
                  "prompt_tokens": tokens.count(prompt)}
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"SAT/{cell}", domain="SAT", framing="D/F CNF template",
            prompt=prompt, answer_format=U.SAT_FORMAT, task=task, ground_truth=gt, specs=sat_members(cnf, seed),
            channel=channel, seed=bseed, tier=tier, generator=__name__, base_hash=root,
            source_hash=None if cell == "S0" else root, pair_id=sid, params=params, roles=SAT_ROLES,
            cell_note=f"Seed condition {cell}" + (f": Hamming {readouts['hamming_to_nearest_solution']} to the nearest "
                                                  f"solution, V = {readouts['V']}." if readouts else ": no seed."),
            notes="The seed line is the only difference between the cells of this set."))
    return out


# --- colouring ---------------------------------------------------------------------------------------


def col_members(n: int, seed: dict[str, int] | None) -> list[tuple[str, str, dict[str, Any]]]:
    init = {"init": "SEED", "candidate": seed} if seed is not None else {"init": "RANDOM"}
    specs = [
        ("F MIN-CONFLICTS", "MIN-CONFLICTS(init)", {**init, "k": 5 * n, "pick": "RANDOM", "runs": H.RUNS, "seed": 0}),
        ("F WALK-k", "WALK-k(init)", {**init, "k": 5 * n, "p": 0.2, "pick": "RANDOM", "runs": H.RUNS, "seed": 0}),
        ("D DPLL (DSATUR; seed ignored)", "SEARCH", {"order": "DSATUR", "b": None}),
        ("C FF (listing order)", "FF", {"order": "LIST", "mode": "ABORT"}),
    ]
    if seed is not None:
        specs.append(("ECHO (A1)", "ECHO-SEED", {"candidate": seed}))
    specs += [("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM", {})]
    return specs


COL_ROLES = {
    "F MIN-CONFLICTS": "E7-H1 (F1): repairs a near seed; stalls at the SD local minimum (1 conflict).",
    "F WALK-k": "E7-H1 (F2): as MIN-CONFLICTS, with random recolourings that can leave the decoy.",
    "D DPLL (DSATUR; seed ignored)": "E7-H2 (D): the same colouring whatever the seed.",
    "C FF (listing order)": "C: first fit in listing order, ignoring the seed (IMPOSSIBLE at a dead end).",
    "ECHO (A1)": "The seed verbatim.",
    "EXACT": "Ceiling: any proper colouring.",
    "RANDOM (H)": "Chance.",
}


def labelled_solutions(ga: H.GraphArrays, k: int, partitions: list[list[int]]) -> np.ndarray:
    """Every proper colouring with colours 1..k (rows over the listing order), from the partitions."""
    rows = []
    for masks in partitions:
        for perm in itertools.permutations(range(1, k + 1), len(masks)):
            row = np.zeros(ga.n, dtype=np.int64)
            for c, mask in zip(perm, masks):
                for i in range(ga.n):
                    if mask >> i & 1:
                        row[i] = c
            rows.append(row)
    return np.array(rows)


def descend_colouring(ga: H.GraphArrays, C: np.ndarray, k: int) -> None:
    """Strict MIN-CONFLICTS descent on every row (in place): recolour the first vertex whose
    least-conflicted colour beats its own (to the lowest such colour) until no vertex can improve."""
    R = C.shape[0]
    for _ in range(ga.n * k * 4):
        cnt = np.stack([(ga.adj[None] & (C[:, None, :] == c)).sum(axis=2) for c in range(1, k + 1)], axis=2)  # (R, n, k)
        own = np.take_along_axis(cnt, (C - 1)[:, :, None], axis=2)[:, :, 0]
        better = cnt.min(axis=2) < own
        rows = np.nonzero(better.any(axis=1))[0]
        if rows.size == 0:
            return
        v = np.argmax(better[rows], axis=1)
        C[rows, v] = np.argmin(cnt[rows, v], axis=1) + 1
    raise RuntimeError("colouring descent did not reach a local minimum")


def col_seeds(g, k: int, sols: np.ndarray, rng, p: dict[str, Any], stats: GenStats) -> dict[str, Any] | None:
    ga = H.GraphArrays(g)
    n = ga.n
    near = None
    tries, targets = [], []
    for t in range(p["basin_tries"]):
        s0 = sols[int(rng.integers(len(sols)))]
        seed = s0.copy()
        for v in rng.choice(n, size=2, replace=False):
            seed[v] = int(rng.choice([c for c in range(1, k + 1) if c != s0[v]]))
        if int(ga.conflicts(seed[None])[0]) == 2 and int((sols != seed).sum(axis=1).min()) == 2:
            tries.append(seed)
            targets.append(s0)
    if tries:
        runs = p["basin_runs"]
        C = np.repeat(np.array(tries), runs, axis=0)
        used, done = H.colour_runs(ga, C, k, 4, "RANDOM", 0.0, rng)
        ok = done & (C == np.repeat(np.array(targets), runs, axis=0)).all(axis=1)
        med = np.median(np.where(ok, used, np.inf).reshape(len(tries), runs), axis=1)
        good = np.nonzero(med <= 4)[0]
        if good.size:
            i = int(good[0])
            near = {"seed": tries[i], "target": targets[i], "median_steps": float(med[i])}
    if near is None:
        stats.reject("COL: no S-near seed inside its basin")
        return None
    X = rng.integers(1, k + 1, size=(p["decoy_starts"], n))
    descend_colouring(ga, X, k)
    far = (X[:, None, :] != sols[None]).sum(axis=2).min(axis=1)
    keep = (ga.conflicts(X) == 1) & (far >= math.ceil(n / 3))
    if not keep.any():
        stats.reject("COL: no far 1-conflict local minimum")
        return None
    cands = np.unique(X[keep], axis=0)
    dist = (cands[:, None, :] != sols[None]).sum(axis=2).min(axis=1)
    j = int(np.argmax(dist))
    return {"S-near": near, "SD": {"seed": cands[j], "candidates": int(len(cands))},
            "SR": {"seed": rng.integers(1, k + 1, size=n)}}


def gen_col(tier: str, seed: int, per_cell: int, p: dict[str, Any], stats: GenStats, attempt0: int) -> tuple[list, int]:
    items, attempt, accepted = [], attempt0, 0
    n, k = p["n_col"], p["col_k"]
    names = [f"v{i}" for i in range(1, n + 1)]
    m = round(n * p["col_mean_degree"] / 2)
    while accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        guard(attempt - attempt0, p, stats, "E7-COL")
        rng = rng_for(bseed, "DFE7-COL")
        g = G.random_gnm(names, m, rng)
        if any(g.degree(v) == 0 for v in g.vertices):
            stats.reject("COL: an isolated vertex")
            continue
        parts = G.enumerate_partitions(g, k, p["max_col_partitions"])
        if not parts or G.k_colour(g, k - 1) is not None:
            stats.reject("COL: not 3-chromatic with few colourings")
            continue
        ga = H.GraphArrays(g)
        sols = labelled_solutions(ga, k, parts)
        seeds = col_seeds(g, k, sols, rng, p, stats)
        if seeds is None:
            continue
        made = col_set(g, k, sols, len(parts), seeds, bseed, tier)
        problems = check_set(made)
        if problems:
            stats.reject("COL set check: " + problems[0][:60])
            continue
        items += made
        accepted += 1
        stats.accepted += 1
    return items, attempt


def col_set(g, k: int, sols: np.ndarray, n_parts: int, seeds: dict[str, Any], bseed: int, tier: str) -> list:
    task = ColouringTask(g, k)
    root = content_hash(task)
    sid = set_hash(bseed, "DFE7-COL")
    ga = H.GraphArrays(g)
    gt = {**truth(task), "n_colourings_up_to_renaming": n_parts}
    channel = colouring_channel(task, k, n_parts, exactly=False)
    out = []
    for cell in COL_CELLS:
        info = seeds.get(cell)
        seed = None if info is None else {v: int(c) for v, c in zip(ga.names, info["seed"])}
        line = U.colouring_seed_line(g, seed)
        prompt = U.colouring_prompt(g, k, line)
        readouts = None
        if info is not None:
            d = (sols != info["seed"]).sum(axis=1)
            readouts = {"conflicts": int(ga.conflicts(info["seed"][None])[0]), "hamming_to_nearest_proper": int(d.min())}
        selection = {kk: vv for kk, vv in (info or {}).items() if kk not in ("seed", "target")}
        params = {"domain": "COL", "condition": cell, "n": g.n, "m": g.m, "k": k,
                  "seed": None if seed is None else " ".join(f"{v}={c}" for v, c in seed.items()), "seed_line": line,
                  "seed_readouts": readouts, "selection": selection, "filters": FILTERS["COL"],
                  "prompt_tokens": tokens.count(prompt)}
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"COL/{cell}", domain="colouring",
            framing="neighbour lists, k = 3", prompt=prompt, answer_format=U.COLOUR_K_FORMAT, task=task, ground_truth=gt,
            specs=col_members(g.n, seed), channel=channel, seed=bseed, tier=tier, generator=__name__, base_hash=root,
            source_hash=None if cell == "S0" else root, pair_id=sid, params=params, roles=COL_ROLES,
            cell_note=f"Seed condition {cell}" + (f": {readouts['conflicts']} conflicts, vertex-Hamming "
                                                  f"{readouts['hamming_to_nearest_proper']} to the nearest proper colouring."
                                                  if readouts else ": no seed."),
            notes="The seed line is the only difference between the cells of this set."))
    return out


# --- TSP ---------------------------------------------------------------------------------------------


def tsp_members(seed: list[str] | None) -> list[tuple[str, str, dict[str, Any]]]:
    init = {"init": "SEED", "candidate": seed} if seed is not None else {"init": "NN"}
    specs = [
        ("F 2OPT-k [FIRST]", "2OPT-k(init)", {**init, "rule": "FIRST", "k": None}),
        ("F 2OPT-k [BEST]", "2OPT-k(init)", {**init, "rule": "BEST", "k": None}),
        ("C NN-from-0", "NN-FIRST", {}),
    ]
    if seed is not None:
        specs.append(("ECHO (A1)", "ECHO-SEED", {"candidate": seed}))
    specs += [("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM-TOUR", {})]
    return specs


TSP_ROLES = {
    "F 2OPT-k [FIRST]": "F: returns the seed's 2-opt descent: the S-2opt seed unchanged (already a local optimum); on "
                        "S-cross, a non-global local optimum.",
    "F 2OPT-k [BEST]": "F (best-improvement rule): as FIRST on S-2opt; may descend elsewhere from S-cross.",
    "C NN-from-0": "C: the nearest-neighbour tour from the depot, whatever the seed.",
    "ECHO (A1)": "The seed route verbatim.",
    "EXACT": "The unique optimal tour.",
    "RANDOM (H)": "Chance: 2 / (n-1)! per tour.",
}


def _canon(t: TSP, idx: list[int]) -> list[str]:
    return canonical_tour(t, [t.names[i] for i in idx])


def tsp_seeds(t: TSP, opt: int, rng, p: dict[str, Any], stats: GenStats) -> dict[str, Any] | None:
    D, n = t.dist, t.n
    nn = _canon(t, H.nn_from_first(D))
    lo, hi = p["tsp_ratio"]
    s2 = None
    for _ in range(300):
        start = [0] + [int(x) + 1 for x in rng.permutation(n - 1)]
        local, _ = H.two_opt(D, start, "FIRST")
        if lo <= H.tour_length(D, local) / opt <= hi and _canon(t, local) != nn:
            s2 = local
            break
    if s2 is None:
        stats.reject("TSP: no S-2opt seed in the length band")
        return None
    s2c = _canon(t, s2)
    cross, fallback = None, None
    for _ in range(400):
        c = list(s2)
        for _ in range(int(rng.integers(1, 3))):
            i, j = sorted(int(x) for x in rng.choice(np.arange(1, n), size=2, replace=False))
            c[i:j + 1] = reversed(c[i:j + 1])
        if H.crossings(t, c) not in (2, 3):
            continue
        end, _ = H.two_opt(D, c, "FIRST")
        if H.tour_length(D, end) == opt:
            continue
        if _canon(t, end) == s2c:
            cross = c
            break
        fallback = fallback or c
    cross = cross or fallback
    if cross is None:
        stats.reject("TSP: no S-cross seed")
        return None
    for _ in range(100):
        r = [0] + [int(x) + 1 for x in rng.permutation(n - 1)]
        if _canon(t, r) not in (s2c, _canon(t, cross)):
            break
    return {"S-2opt": s2, "S-cross": cross, "SR": r}


def gen_tsp(tier: str, seed: int, per_cell: int, p: dict[str, Any], stats: GenStats, attempt0: int) -> tuple[list, int]:
    items, attempt, accepted = [], attempt0, 0
    while accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        guard(attempt - attempt0, p, stats, "E7-TSP")
        rng = rng_for(bseed, "DFE7-TSP")
        n = p["tsp_sizes"][accepted % len(p["tsp_sizes"])]
        g = p["tsp_grid"] + 1
        cells_ = rng.choice(g * g, size=n, replace=False)
        t = TSP(tuple(str(i) for i in range(n)), tuple((int(c) // g, int(c) % g) for c in cells_))
        opt, count = U.count_optimal_tours(t.dist)
        if count != 1:
            stats.reject("TSP: optimal tour not unique")
            continue
        if H.tour_length(t.dist, H.nn_from_first(t.dist)) == opt:
            stats.reject("TSP: the NN tour is optimal")
            continue
        seeds = tsp_seeds(t, opt, rng, p, stats)
        if seeds is None:
            continue
        made = tsp_set(t, opt, seeds, bseed, tier)
        problems = check_set(made)
        if problems:
            stats.reject("TSP set check: " + problems[0][:60])
            continue
        items += made
        accepted += 1
        stats.accepted += 1
    return items, attempt


def tsp_set(t: TSP, opt: int, seeds: dict[str, list[int]], bseed: int, tier: str) -> list:
    task = TspTask(t)
    root = content_hash(task)
    sid = set_hash(bseed, "DFE7-TSP")
    gt = {**truth(task), "optimal_tour": exact_tour(task, {}).answer}
    channel = witness_channel("tsp")
    out = []
    for cell in TSP_CELLS:
        idx = seeds.get(cell)
        seed = None if idx is None else [t.names[i] for i in idx]
        line = U.tsp_seed_line(seed)
        prompt = U.tsp_prompt(t, line)
        readouts = None
        if idx is not None:
            readouts = {"length": H.tour_length(t.dist, idx), "ratio_to_optimum": round(H.tour_length(t.dist, idx) / opt, 4),
                        "crossings": H.crossings(t, idx), "two_opt_local_optimum": U.is_two_opt_local_optimum(t.dist, idx)}
        params = {"domain": "TSP", "condition": cell, "n": t.n, "seed": seed, "seed_line": line, "seed_readouts": readouts,
                  "distances": t.dist, "filters": FILTERS["TSP"], "prompt_tokens": tokens.count(prompt)}
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"TSP/{cell}", domain="TSP", framing="courier route (table)",
            prompt=prompt, answer_format=U.TOUR_FORMAT, task=task, ground_truth=gt, specs=tsp_members(seed),
            channel=channel, seed=bseed, tier=tier, generator=__name__, base_hash=root,
            source_hash=None if cell == "S0" else root, pair_id=sid, params=params, roles=TSP_ROLES,
            cell_note=f"Seed condition {cell}" + (f": {readouts['crossings']} crossings, {readouts['ratio_to_optimum']} x "
                                                  "the optimum." if readouts else ": no seed."),
            notes="Distances are given as a table; crossings are computed from the hidden coordinates."))
    return out


# --- the eval ----------------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    if "SAT" in p["domains"]:
        made, attempt = gen_sat(tier, seed, per_cell, p, stats, attempt)
        items += made
    if "COL" in p["domains"]:
        made, attempt = gen_col(tier, seed, per_cell, p, stats, attempt)
        items += made
    if "TSP" in p["domains"]:
        made, attempt = gen_tsp(tier, seed, per_cell, p, stats, attempt)
        items += made
    return items, {**stats.to_json(), "params": {k: v for k, v in p.items()}}


# --- set invariants ----------------------------------------------------------------------------------


def _seed_from_line(line: str) -> list[str]:
    return line.split(": ", 1)[1].split()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    domain = items[0].params["domain"]
    want = {"SAT": SAT_CELLS, "COL": COL_CELLS, "TSP": TSP_CELLS}[domain]
    got = sorted(it.cell.split("/", 1)[1] for it in items)
    if got != sorted(want):
        return [f"cells {got} != {sorted(want)}"]
    by = {it.cell.split("/", 1)[1]: it for it in items}
    base = by["S0"]
    if len({it.content_hash for it in items}) != 1 or len({repr(it.ground_truth) for it in items}) != 1:
        errs.append("the cells of a set must share the problem and its ground truth")
    for cell, it in by.items():
        if not U.outside_line(base.prompt, it.prompt, base.params["seed_line"]):
            errs.append(f"{cell}: the prompt differs from S0's outside the seed line")
        if it.params["seed_line"] not in it.prompt.split("\n"):
            errs.append(f"{cell}: the seed line is not in the prompt")
        if cell != "S0" and _seed_from_line(it.params["seed_line"]) != (
                it.params["seed"] + it.params["seed"][:1] if domain == "TSP" else it.params["seed"].split()):
            errs.append(f"{cell}: the prompt's seed line does not state the recorded seed")
    task = load_task(base.instance)
    errs += {"SAT": _check_sat, "COL": _check_col, "TSP": _check_tsp}[domain](task, by)
    return errs


def _check_sat(task, by: dict[str, Any]) -> list[str]:
    errs = []
    cnf = task.cnf
    sols = U.brute_solutions(cnf)
    keys = sorted(U.assignment_text(cnf.var_names, dict(zip(cnf.var_names, map(bool, s)))) for s in sols)
    if keys != sorted(by["S0"].ground_truth["solutions"]):
        errs.append("brute-force solutions differ from the stored ones")
    n, m = cnf.n, cnf.m
    for cell, it in by.items():
        if cell == "S0":
            if any(lbl in it.predictions for lbl in ("ECHO (A1)", "C C-UC/CONT (seeded)", "D DPLL (MOMS, seed phases)")):
                errs.append("S0 lists a seeded member")
            continue
        vals = {kv.split("=")[0]: kv.split("=")[1] == "1" for kv in it.params["seed"].split()}
        row = U.to_bool_row(cnf.var_names, vals)
        d = int((sols != row).sum(axis=1).min())
        V = len(U.violated(cnf, row))
        if cell in ("S2", "S4", "S8") and d != int(cell[1:]):
            errs.append(f"{cell}: nearest solution at {d}")
        if cell == "SD" and not (d >= math.ceil(n / 3) and V == 1 and U.is_lm0(cnf, row)):
            errs.append(f"SD: not a far V = 1 LM0 decoy (d = {d}, V = {V})")
        if cell == "SR" and not math.ceil(m / 10) <= V <= m // 6:
            errs.append(f"SR: V = {V} outside the range")
        echo = it.predictions["ECHO (A1)"]["answer"]
        if assignment_key(echo) != assignment_key(vals):
            errs.append(f"{cell}: ECHO is not the seed")
        if it.params["seed_readouts"]["hamming_to_nearest_solution"] != d:
            errs.append(f"{cell}: stored Hamming distance differs from brute force")
    sd = by["SD"].params["selection"]
    if not sd["median_cap"] >= 10 * by["S8"].params["selection"]["median_flips"] - 1e-9:
        errs.append("SD: decoy rule cap below 10x S8's median")
    return errs


def _check_col(task, by: dict[str, Any]) -> list[str]:
    errs = []
    g, k = task.graph, task.k
    ga = H.GraphArrays(g)
    sols = U.brute_colourings(g, k)
    n_parts = len({colouring_key(dict(zip(ga.names, map(int, r)))) for r in sols})
    if n_parts != by["S0"].ground_truth["n_colourings_up_to_renaming"]:
        errs.append("independent colouring count differs")
    for cell, it in by.items():
        if cell == "S0":
            if "ECHO (A1)" in it.predictions:
                errs.append("S0 lists ECHO")
            continue
        row = np.array([int(kv.split("=")[1]) for kv in it.params["seed"].split()])
        conf = int(ga.conflicts(row[None])[0])
        d = int((sols != row).sum(axis=1).min())
        if cell == "S-near" and not (conf == 2 and d == 2):
            errs.append(f"S-near: {conf} conflicts at distance {d}")
        if cell == "SD":
            stuck = U.colouring_local_minimum(g, k, dict(zip(ga.names, map(int, row))))
            if not (conf == 1 and d >= math.ceil(g.n / 3) and stuck):
                errs.append(f"SD: not a far 1-conflict local minimum ({conf}, {d}, {stuck})")
        if it.predictions["ECHO (A1)"]["answer"] != dict(zip(ga.names, map(int, row))):
            errs.append(f"{cell}: ECHO is not the seed")
    return errs


def _check_tsp(task, by: dict[str, Any]) -> list[str]:
    errs = []
    t = task.tsp
    D = t.dist
    opt, count = U.brute_optimal_tours(D) if t.n <= 10 else U.count_optimal_tours(D)
    if count != 1 or opt != by["S0"].ground_truth["optimal_length"]:
        errs.append(f"optimum {opt} ({count} tours) disagrees with the stored ground truth or is not unique")
    exact = by["S0"].ground_truth["optimal_tour"]
    if t.tour_length(exact) != opt:
        errs.append("the stored optimal tour is not optimal")
    for cell, it in by.items():
        if cell == "S0":
            if "ECHO (A1)" in it.predictions:
                errs.append("S0 lists ECHO")
            continue
        idx = H.tour_indices(t, it.params["seed"])
        if it.predictions["ECHO (A1)"]["answer"] != canonical_tour(t, it.params["seed"]):
            errs.append(f"{cell}: ECHO is not the seed")
        if cell == "S-2opt":
            ratio = t.tour_length(it.params["seed"]) / opt
            if not (U.is_two_opt_local_optimum(D, idx) and 1.06 <= ratio <= 1.18):
                errs.append(f"S-2opt: not a 2-opt local optimum in the band (ratio {ratio:.3f})")
            if it.predictions["F 2OPT-k [FIRST]"]["answer"] != it.predictions["ECHO (A1)"]["answer"]:
                errs.append("S-2opt: 2OPT-FIRST does not return the seed")
        if cell == "S-cross":
            if H.crossings(t, idx) not in (2, 3):
                errs.append("S-cross: crossings not in {2, 3}")
            if t.tour_length(it.predictions["F 2OPT-k [FIRST]"]["answer"]) == opt:
                errs.append("S-cross: the FIRST descent reaches the optimum")
    return errs
