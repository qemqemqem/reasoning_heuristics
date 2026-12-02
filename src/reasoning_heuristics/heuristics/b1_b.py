"""B1 / G members for the E4-E6 generators (B1_G_relax_decompose.md §1.4, §2.9-§2.11), and the
competitor members those evals need that the zoo did not have yet.

Canonical order (§0.3): vertices and variables in their *introduction* order (the order the
prompt lists them in: `graph.vertices`, `SatTask.answer_order`), colours 1 < ... < k, False <
True. `EXACT_LEX(I)` is the first solution of I in lexicographic order of the value vector under
that order (computed here by successive fixing with an incremental SAT oracle, which gives the
same solution as the doc's complete DFS).

Members (registry names; the items show the doc's names):

- `DROP` (B1, colouring and SAT): DROP-CONSTRAINT(sel, m) ∘ EXACT_LEX. Selectors LAST / FIRST
  (list order), LONG (largest |intro(u) - intro(v)|, ties to the later-listed edge), WIDE (clauses
  of width >= 3: with EXACT_LEX this *is* 2SAT-CORE, whose LEX-least model of F2 is the same
  model), NEG (all-negative clauses), RARE (clauses containing the least frequent variable, ties
  to the earlier-introduced one). IMPOSSIBLE / UNSAT when the relaxed instance is infeasible.
- `IC` (G, colouring and SAT): IGNORE-CROSSLINKS. `parts` (a list of vertex / variable lists, in
  intro order) is the decomposition: the planted parts (IC-GRAPH) or the rendered paragraphs
  (IC-TEXT; `parts` = None when the rendering has no paragraphs, and the member is then its
  solver on the whole instance). Each part is solved by EXACT_LEX on its own (so its first
  vertex gets colour 1), cross-part constraints are dropped. `align` (IC-ALIGN): each later part
  is relabelled by the colour permutation (colouring) or replaced by the alternative model of
  the part (SAT) that violates the fewest cross constraints against the parts already placed;
  ties go to the first permutation in lexicographic order / the LEX-least model.
- `CYCLIC` (A, colouring): the i-th introduced vertex gets colour ((i - 1) mod k) + 1.
- `MIN-CONFLICTS-VP` (F, colouring and SAT; distributional): a uniformly random complete
  assignment, then up to `steps` repairs (a uniformly random conflicted vertex moves to a colour
  with the fewest conflicts / a uniformly random falsified clause flips the variable whose flip
  leaves the fewest falsified clauses; ties uniformly at random). The distribution over the final
  *violation pattern* (`generators.common.violation_key`), from `runs` seeded runs, add-½
  smoothed like the C3 members (defaults: 1000 runs, 5n steps). "VP": its outcomes are violation patterns, not witnesses.
- `RANDOM-VP` (H, colouring and SAT; distributional): uniformly random slots / values. Patterns
  with at most `keep` violated constraints are kept from `runs` (5000) seeded draws; every other pattern
  (and the unobserved remainder) is `_other`. No listed member predicts a scattered pattern with
  more violations except CYCLIC, whose exact pattern a uniform draw hits with negligible mass.
- `PERCEPTION-VP` (nuisance, colouring and SAT; distributional): each constraint is lost
  independently, constraint i (0-based, of m) with probability rho·(1/2 + i/(m - 1)) (a recency
  gradient with mean rho), and EXACT_LEX solves what is left. Computed exactly for no loss and
  for every single loss; two or more losses (probability O(rho²)) are `_other`.
- `DP-LIST` (G, knapsack): §1.4's DP over the listed items with Pareto pruning; its answer equals
  the optimum (LEX tie-break), and its trace carries the process prediction: cost = Σ_i |L after
  item i|, the reachable sums R and the final |L|. `DP-ROUND` (B1 relaxation): the same DP on
  weights rounded down to multiples of delta; its answer can overshoot the capacity.
- `IC-TEXT` (G, entailment): unit propagation inside each rendered section; nothing derived in
  one section is used in another. `facts` = True is IC-FACTS*: given facts are known everywhere.
  Yes/no items (YES iff some section derives the probe) or three-way items (TRUE / FALSE / UNDETERMINED).
  `sections` lists the 0-based premise index where each section starts (presentation, passed as
  a parameter because it is not part of the premises' content).
"""

from __future__ import annotations

import itertools
from collections import Counter
from typing import Any

import numpy as np
from pysat.solvers import Minisat22

from reasoning_heuristics.generators.common import PROPER, VIOLATES, violation_key
from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.coloring import effective_graph
from reasoning_heuristics.heuristics.entailment import effective_premises, holds_in_state
from reasoning_heuristics.heuristics.montecarlo import SMOOTHING_EPS, smoothed
from reasoning_heuristics.heuristics.sat import effective_cnf
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, KnapsackTask, SatTask
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack
from reasoning_heuristics.problems.sat.cnf import CNF

COL, SAT, KNAP, ENT = "coloring", "sat", "knapsack", "entailment"


# --- EXACT_LEX ------------------------------------------------------------------------------------


def lex_colouring(g: Graph, k: int, order: list[str] | None = None) -> dict[str, int] | None:
    """The lexicographically least proper colouring with colours 1..k (vertices in `order`,
    default the listing order), or None."""
    order = list(order or g.vertices)
    idx = {v: i for i, v in enumerate(order)}

    def x(v: str, c: int) -> int:
        return idx[v] * k + c

    clauses = [[x(v, c) for c in range(1, k + 1)] for v in order]
    clauses += [[-x(u, c), -x(v, c)] for u, v in g.edges for c in range(1, k + 1)]
    with Minisat22(bootstrap_with=clauses) as s:
        if not s.solve():
            return None
        fixed: list[int] = []
        col: dict[str, int] = {}
        for v in order:
            for c in range(1, k + 1):
                if s.solve(assumptions=fixed + [x(v, c)]):
                    fixed.append(x(v, c))
                    col[v] = c
                    break
            else:  # unreachable: the instance is satisfiable under the earlier choices
                raise AssertionError("lex_colouring: no colour fits")
    return {v: col[v] for v in g.vertices}


def lex_model(cnf: CNF, order: list[int] | None = None) -> dict[int, bool] | None:
    """The lexicographically least model under (`order` of variable indices, False < True), or
    None. Variables that occur in no clause get False."""
    order = list(order or range(1, cnf.n + 1))
    with Minisat22(bootstrap_with=[list(c) for c in cnf.clauses]) as s:
        if not s.solve():
            return None
        fixed: list[int] = []
        for v in order:
            fixed.append(-v if s.solve(assumptions=fixed + [-v]) else v)
    return {abs(l): l > 0 for l in fixed}


def intro_vars(task: SatTask, cnf: CNF) -> list[int]:
    if task.answer_order is None:
        raise ValueError("B1 SAT members need the introduction order (SatTask.answer_order)")
    return [cnf.index(v) for v in task.answer_order]


def _assignment(cnf: CNF, values: dict[int, bool]) -> dict[str, bool]:
    return {cnf.var_names[v - 1]: values.get(v, False) for v in range(1, cnf.n + 1)}


# --- DROP-CONSTRAINT ------------------------------------------------------------------------------------


def drop_edges(g: Graph, sel: str, m: int) -> list[int]:
    """0-based indices (list order) of the edges DROP(sel, m) deletes."""
    idx = list(range(g.m))
    if sel == "LAST":
        return idx[g.m - m:]
    if sel == "FIRST":
        return idx[:m]
    if sel == "LONG":
        pos = g.position
        ranked = sorted(idx, key=lambda i: (-abs(pos[g.edges[i][0]] - pos[g.edges[i][1]]), -i))
        return sorted(ranked[:m])
    raise ValueError(f"unknown colouring selector {sel!r}")


def drop_clauses(cnf: CNF, sel: str, m: int, intro: list[int]) -> list[int]:
    """0-based indices of the clauses DROP(sel, m) deletes (WIDE / NEG / RARE ignore m)."""
    idx = list(range(cnf.m))
    if sel == "LAST":
        return idx[cnf.m - m:]
    if sel == "FIRST":
        return idx[:m]
    if sel == "WIDE":
        return [i for i in idx if len(cnf.clauses[i]) >= 3]
    if sel == "NEG":
        return [i for i in idx if all(l < 0 for l in cnf.clauses[i])]
    if sel == "RARE":
        freq = Counter(abs(l) for c in cnf.clauses for l in c)
        rank = {v: r for r, v in enumerate(intro)}
        rare = min(freq, key=lambda v: (freq[v], rank[v]))
        return [i for i in idx if any(abs(l) == rare for l in cnf.clauses[i])]
    raise ValueError(f"unknown SAT selector {sel!r}")


def colouring_without(g: Graph, k: int, dropped: list[int]) -> dict[str, int] | str:
    gone = set(dropped)
    sol = lex_colouring(Graph(g.vertices, tuple(e for i, e in enumerate(g.edges) if i not in gone)), k)
    return sol if sol is not None else "IMPOSSIBLE"


def model_without(cnf: CNF, dropped: list[int], intro: list[int]) -> dict[str, bool] | str:
    gone = set(dropped)
    values = lex_model(cnf.with_clauses(c for i, c in enumerate(cnf.clauses) if i not in gone), intro)
    return _assignment(cnf, values) if values is not None else "UNSAT"


@member("DROP", "B1", COL, "the dropped conflicts are never mentioned or checked; any final check skips them")
def drop_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    dropped = drop_edges(g, params["sel"], params.get("m", 1))
    sol = colouring_without(g, task.k, dropped)
    return Prediction(sol, {"dropped": [f"{g.edges[i][0]}-{g.edges[i][1]}" for i in dropped],
                            "violation": violation_key(task, sol, True)})


@member("DROP", "B1", SAT, "the dropped rules are never mentioned or checked; any final check skips them")
def drop_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    intro = intro_vars(task, cnf)
    dropped = drop_clauses(cnf, params["sel"], params.get("m", 1), intro)
    sol = model_without(cnf, dropped, intro)
    return Prediction(sol, {"dropped": [f"C{i + 1}" for i in dropped], "violation": violation_key(task, sol, True)})


# --- IGNORE-CROSSLINKS ----------------------------------------------------------------------------------


@member("IC", "G", COL, "parts coloured in separate blocks, each restarting at colour 1; no cross-link check after combining (IC-ALIGN: B's colours swapped to fit the cross-links)")
def ic_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    k = task.k
    parts = params.get("parts")
    if parts is None:  # no decomposition: the solver on the whole instance
        sol = lex_colouring(g, k)
        return Prediction(sol if sol is not None else "IMPOSSIBLE", {"decomposed": False})
    if sorted(v for p in parts for v in p) != sorted(g.vertices):
        raise ValueError("IC: the parts must partition the vertices")
    col: dict[str, int] = {}
    perms = list(itertools.permutations(range(1, k + 1)))
    chosen = []
    for part in parts:
        inside = set(part)
        sub = lex_colouring(Graph(tuple(part), tuple(e for e in g.edges if e[0] in inside and e[1] in inside)), k)
        if sub is None:
            return Prediction("IMPOSSIBLE", {"decomposed": True, "infeasible_part": part})
        if params.get("align") and col:
            def clashes(p: tuple[int, ...]) -> int:
                return sum(1 for u, v in g.edges if (u in inside) != (v in inside)
                           and {u, v} <= inside | set(col)
                           and (col[u] if u in col else p[sub[u] - 1]) == (col[v] if v in col else p[sub[v] - 1]))

            best = min(perms, key=lambda p: (clashes(p), p))
            sub = {v: best[c - 1] for v, c in sub.items()}
            chosen.append(list(best))
        col.update(sub)
    sol = {v: col[v] for v in g.vertices}
    return Prediction(sol, {"decomposed": True, "permutations": chosen, "violation": violation_key(task, sol, True)})


def part_models(cnf: CNF, part: list[int], clauses: list[tuple[int, ...]], limit: int = 256) -> list[dict[int, bool]]:
    """Every assignment to the part's variables that satisfies its own clauses (fails past `limit`)."""
    out = []
    with Minisat22(bootstrap_with=[list(c) for c in clauses] + [[v, -v] for v in part]) as s:
        while s.solve():
            model = {abs(l): l > 0 for l in s.get_model() if abs(l) in set(part)}
            out.append(model)
            if len(out) > limit:
                raise ValueError(f"IC-ALIGN: more than {limit} models in a part")
            s.add_clause([-v if b else v for v, b in model.items()])
    return out


@member("IC", "G", SAT, "parts solved in separate blocks from the default values; the rules linking them are never checked (IC-ALIGN: B's alternative solution chosen to fit them)")
def ic_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    intro = intro_vars(task, cnf)
    parts = params.get("parts")
    if parts is None:
        values = lex_model(cnf, intro)
        return Prediction(_assignment(cnf, values) if values is not None else "UNSAT", {"decomposed": False})
    part_vars = [[cnf.index(v) for v in p] for p in parts]
    if sorted(v for p in part_vars for v in p) != list(range(1, cnf.n + 1)):
        raise ValueError("IC: the parts must partition the variables")
    values: dict[int, bool] = {}
    rank = {v: r for r, v in enumerate(intro)}
    for pv in part_vars:
        inside = set(pv)
        own = [c for c in cnf.clauses if {abs(l) for l in c} <= inside]
        sub_cnf = cnf.with_clauses(own)
        order = sorted(pv, key=rank.__getitem__)
        sub = lex_model(sub_cnf, order)
        if sub is None:
            return Prediction("UNSAT", {"decomposed": True})
        sub = {v: sub[v] for v in pv}
        if params.get("align") and values:
            placed = set(values)
            cross = [c for c in cnf.clauses if {abs(l) for l in c} & inside and {abs(l) for l in c} - inside
                     and {abs(l) for l in c} <= inside | placed]
            models = part_models(cnf, pv, own)

            def falsified(m: dict[int, bool]) -> int:
                both = {**values, **m}
                return sum(1 for c in cross if not any(both[abs(l)] == (l > 0) for l in c))

            sub = min(models, key=lambda m: (falsified(m), tuple(m[v] for v in order)))
        values.update(sub)
    sol = _assignment(cnf, values)
    return Prediction(sol, {"decomposed": True, "violation": violation_key(task, sol, True)})


# --- A CYCLIC ---------------------------------------------------------------------------------------------


@member("CYCLIC", "A", COL, "slots assigned 1, 2, ..., k, 1, 2, ... down the list of people, with no checking")
def cyclic(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    sol = {v: i % task.k + 1 for i, v in enumerate(g.vertices)}
    return Prediction(sol, {"violation": violation_key(task, sol, True)})


# --- distributional members over violation patterns -----------------------------------------------------


def _col_arrays(g: Graph) -> tuple[np.ndarray, np.ndarray]:
    index = {v: i for i, v in enumerate(g.vertices)}
    return (np.array([index[u] for u, _ in g.edges], dtype=np.int64),
            np.array([index[v] for _, v in g.edges], dtype=np.int64))


def _col_patterns(g: Graph, col: np.ndarray) -> list[str]:
    """Violation-pattern keys of a batch of colourings (rows; colours 1..k)."""
    eu, ev = _col_arrays(g)
    bad = col[:, eu] == col[:, ev]
    names = [f"{u}-{v}" for u, v in g.edges]
    return [VIOLATES + ", ".join(names[j] for j in np.flatnonzero(row)) if row.any() else PROPER for row in bad]


def _sat_arrays(cnf: CNF) -> tuple[np.ndarray, np.ndarray]:
    width = max(len(c) for c in cnf.clauses)
    var = np.zeros((cnf.m, width), dtype=np.int64)
    sign = np.zeros((cnf.m, width), dtype=np.int8)  # +1 / -1; 0 pads (a padded literal is never true)
    for i, c in enumerate(cnf.clauses):
        for j, l in enumerate(c):
            var[i, j], sign[i, j] = abs(l) - 1, 1 if l > 0 else -1
    return var, sign


def _sat_falsified(var: np.ndarray, sign: np.ndarray, vals: np.ndarray) -> np.ndarray:
    """(runs, m) booleans: clause falsified by each row of `vals` (runs, n)."""
    lit_true = np.where(sign > 0, vals[:, var], np.where(sign < 0, ~vals[:, var], False))
    return ~lit_true.any(axis=2)


def _sat_patterns(cnf: CNF, falsified: np.ndarray) -> list[str]:
    return [VIOLATES + ", ".join(f"C{j + 1}" for j in np.flatnonzero(row)) if row.any() else PROPER for row in falsified]


def _min_conflicts_col(g: Graph, k: int, runs: int, steps: int, rng: np.random.Generator) -> list[str]:
    n = g.n
    index = {v: i for i, v in enumerate(g.vertices)}
    width = max([g.degree(v) for v in g.vertices] + [1])
    nbr = np.full((n, width), n, dtype=np.int64)  # padded with n: a column that never conflicts
    for v in g.vertices:
        nbr[index[v], :g.degree(v)] = [index[u] for u in g.adj[v]]
    eu, ev = _col_arrays(g)
    col = np.zeros((runs, n + 1), dtype=np.int64)
    col[:, :n] = rng.integers(1, k + 1, size=(runs, n))
    rows = np.arange(runs)
    for _ in range(steps):
        bad = col[:, eu] == col[:, ev]
        live = bad.any(axis=1)
        if not live.any():
            break
        conflicted = np.zeros((runs, n), dtype=bool)
        r_idx, e_idx = np.nonzero(bad)
        conflicted[r_idx, eu[e_idx]] = True
        conflicted[r_idx, ev[e_idx]] = True
        weights = conflicted * rng.random((runs, n))
        v = weights.argmax(axis=1)  # a uniformly random conflicted vertex
        around = col[rows[:, None], nbr[v]]  # (runs, width)
        counts = np.stack([(around == c).sum(axis=1) for c in range(1, k + 1)], axis=1)  # (runs, k)
        least = counts == counts.min(axis=1, keepdims=True)
        pick = (least * rng.random((runs, k))).argmax(axis=1) + 1
        col[rows, v] = np.where(live, pick, col[rows, v])
    return _col_patterns(g, col[:, :n])


def _min_conflicts_sat(cnf: CNF, runs: int, steps: int, rng: np.random.Generator) -> list[str]:
    var, sign = _sat_arrays(cnf)
    n = cnf.n
    vals = rng.random((runs, n)) < 0.5
    rows = np.arange(runs)
    for _ in range(steps):
        fals = _sat_falsified(var, sign, vals)
        live = fals.any(axis=1)
        if not live.any():
            break
        c = (fals * rng.random(fals.shape)).argmax(axis=1)  # a uniformly random falsified clause
        cand = var[c]  # (runs, width) variables of that clause
        valid = sign[c] != 0
        scores = np.full(cand.shape, np.iinfo(np.int64).max, dtype=np.int64)
        for j in range(cand.shape[1]):
            trial = vals.copy()
            trial[rows, cand[:, j]] = ~trial[rows, cand[:, j]]
            scores[:, j] = np.where(valid[:, j], _sat_falsified(var, sign, trial).sum(axis=1), scores[:, j])
        least = scores == scores.min(axis=1, keepdims=True)
        j = (least * rng.random(least.shape)).argmax(axis=1)
        flip = cand[rows, j]
        vals[rows, flip] = np.where(live, ~vals[rows, flip], vals[rows, flip])
    return _sat_patterns(cnf, _sat_falsified(var, sign, vals))


@member("MIN-CONFLICTS-VP", "F", COL, "a full initial assignment, then repeated moves of a person in conflict; ends with a remaining conflict that varies across samples", deterministic=False)
def min_conflicts_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    runs, steps = params.get("runs", 1000), params.get("steps", 5 * g.n)
    rng = np.random.default_rng(params.get("seed", 0))
    counts = Counter(_min_conflicts_col(g, task.k, runs, steps, rng))
    dist = smoothed(dict(counts), params.get("smoothing_eps", SMOOTHING_EPS))
    return Prediction(None, {"runs": runs, "steps": steps, "distinct_outcomes": len(counts),
                             "consistency": round(sum((c / runs) ** 2 for c in counts.values()), 4)}, dist)


@member("MIN-CONFLICTS-VP", "F", SAT, "a full initial assignment, then repeated flips inside a violated rule; ends with a remaining violation that varies across samples", deterministic=False)
def min_conflicts_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    runs, steps = params.get("runs", 1000), params.get("steps", 5 * cnf.n)
    rng = np.random.default_rng(params.get("seed", 0))
    counts = Counter(_min_conflicts_sat(cnf, runs, steps, rng))
    dist = smoothed(dict(counts), params.get("smoothing_eps", SMOOTHING_EPS))
    return Prediction(None, {"runs": runs, "steps": steps, "distinct_outcomes": len(counts),
                             "consistency": round(sum((c / runs) ** 2 for c in counts.values()), 4)}, dist)


def _kept(patterns: list[str], keep: int) -> dict[str, float]:
    counts = Counter(p for p in patterns if p == PROPER or p.count(",") < keep)
    total = len(patterns)
    dist = {p: c / total for p, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))}
    dist["_other"] = 1 - sum(counts.values()) / total
    return dist


@member("RANDOM-VP", "H", COL, "no procedure determines the answer; slots unrelated to the conflicts", deterministic=False)
def random_vp_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    runs, keep = params.get("runs", 5000), params.get("keep", 2)
    rng = np.random.default_rng(params.get("seed", 0))
    dist = _kept(_col_patterns(g, rng.integers(1, task.k + 1, size=(runs, g.n))), keep)
    return Prediction(None, {"runs": runs, "keep": keep}, dist)


@member("RANDOM-VP", "H", SAT, "no procedure determines the answer; values unrelated to the rules", deterministic=False)
def random_vp_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    runs, keep = params.get("runs", 5000), params.get("keep", 2)
    rng = np.random.default_rng(params.get("seed", 0))
    var, sign = _sat_arrays(cnf)
    dist = _kept(_sat_patterns(cnf, _sat_falsified(var, sign, rng.random((runs, cnf.n)) < 0.5)), keep)
    return Prediction(None, {"runs": runs, "keep": keep}, dist)


def loss_rates(m: int, rho: float) -> list[float]:
    """Per-constraint loss probabilities with a recency gradient: rho·(1/2 + i/(m - 1)), mean rho."""
    if m == 1:
        return [rho]
    return [rho * (0.5 + i / (m - 1)) for i in range(m)]


def _perception(m: int, rho: float, answer_without) -> tuple[dict[str, float], dict[str, Any]]:
    rates = loss_rates(m, rho)
    keep_all = float(np.prod([1 - r for r in rates]))
    dist: dict[str, float] = {}
    dist[answer_without([])] = keep_all
    for i, r in enumerate(rates):
        p = r * keep_all / (1 - r)
        key = answer_without([i])
        dist[key] = dist.get(key, 0.0) + p
    dist["_other"] = max(0.0, 1 - sum(dist.values()))
    return dist, {"rho": rho, "gradient": "rho·(1/2 + i/(m-1))", "P(no loss)": round(keep_all, 4)}


@member("PERCEPTION-VP", "nuisance", COL, "a conflict is misquoted or omitted when the list is restated (more often late in the list)", deterministic=False)
def perception_vp_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)

    def answer_without(dropped: list[int]) -> str:
        return violation_key(task, colouring_without(g, task.k, dropped), True)

    dist, trace = _perception(g.m, params.get("rho", 0.02), answer_without)
    return Prediction(None, trace, dist)


@member("PERCEPTION-VP", "nuisance", SAT, "a rule is misquoted or omitted when the list is restated (more often late in the list)", deterministic=False)
def perception_vp_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    intro = intro_vars(task, cnf)

    def answer_without(dropped: list[int]) -> str:
        return violation_key(task, model_without(cnf, dropped, intro), True)

    dist, trace = _perception(cnf.m, params.get("rho", 0.02), answer_without)
    return Prediction(None, trace, dist)


# --- G DP on knapsack -------------------------------------------------------------------------------------


def dp_list(k: Knapsack, weights: tuple[int, ...] | None = None) -> tuple[list[str], dict[str, Any]]:
    """§1.4 DP-LIST: weight -> (value, chosen ids) over the listed items, Pareto-pruned after each
    item (an entry survives if no other entry has weight <= and value >=; between equal entries the
    smaller weight, then the LEX-smaller ids, survive). Returns the best entry (ties: smaller weight,
    then LEX ids) and the cost trace."""
    w = list(weights if weights is not None else k.weights)
    L: dict[int, tuple[int, tuple[int, ...]]] = {0: (0, ())}
    sizes = []
    reach = {0}
    for i in range(k.n):
        cand = dict(L)
        for wt, (val, ids) in L.items():
            nw = wt + w[i]
            if nw > k.capacity:
                continue
            new = (val + k.values[i], ids + (i,))
            old = cand.get(nw)
            if old is None or new[0] > old[0] or (new[0] == old[0] and new[1] < old[1]):
                cand[nw] = new
        reach |= {r + w[i] for r in reach if r + w[i] <= k.capacity}
        pruned: dict[int, tuple[int, tuple[int, ...]]] = {}
        best = -1
        for wt in sorted(cand):
            if cand[wt][0] > best:
                pruned[wt] = cand[wt]
                best = cand[wt][0]
        L = pruned
        sizes.append(len(L))
    top = min(L.items(), key=lambda kv: (-kv[1][0], kv[0], kv[1][1]))
    chosen = sorted(k.names[i] for i in top[1][1])
    return chosen, {"cost": sum(sizes), "final_states": len(L), "reachable_sums": len(reach), "list_sizes": sizes}


@member("DP-LIST", "G", KNAP, "a table of reachable (weight, value) pairs growing item by item; cost tracks the table size |L|")
def dp_list_member(task: KnapsackTask, params: dict[str, Any]) -> Prediction:
    if task.covering:
        raise ValueError("DP-LIST is defined for packing")
    chosen, trace = dp_list(task.knapsack)
    return Prediction(chosen, trace)


@member("DP-ROUND", "B1", KNAP, "weights rounded to a coarser unit before the table is built; the chosen set may exceed the limit")
def dp_round_member(task: KnapsackTask, params: dict[str, Any]) -> Prediction:
    k = task.knapsack
    delta = params.get("delta", 10)
    rounded = tuple(w // delta * delta for w in k.weights)
    chosen, trace = dp_list(k, rounded)
    load = k.weight_of(chosen)
    return Prediction(chosen, {"delta": delta, "true_weight": load, "overshoot": max(0, load - k.capacity),
                               "cost": trace["cost"]})


# --- G IC-TEXT on entailment ---------------------------------------------------------------------------


def _propagate(clauses: list[frozenset], known: dict[str, bool]) -> dict[str, bool]:
    """Unit propagation to the fixpoint. A conflict (a clause falsified, or one round deriving both
    values of an atom) raises: the items' premises are consistent, so it would be a bug."""
    known = dict(known)
    while True:
        new: dict[str, bool] = {}
        for c in clauses:
            if any(known.get(a) == s for a, s in c):
                continue
            open_l = [(a, s) for a, s in c if a not in known]
            if not open_l:
                raise ValueError("IC-TEXT: unit propagation falsified a clause (inconsistent premises in a section)")
            if len(open_l) == 1:
                a, s = open_l[0]
                if new.setdefault(a, s) != s:
                    raise ValueError(f"IC-TEXT: unit propagation derived both values of {a!r} (inconsistent premises)")
        if not new:
            return known
        known.update(new)


@member("IC-TEXT", "G", ENT, "reasons inside each section separately; a literal derived in one section is never used in another (IC-FACTS: stated facts are shared)")
def ic_text(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """YES when some section derives the probe, else NO. In the three-way format (B1/G E5 since
    2026-12-02): TRUE / FALSE when some section derives the probe literal / its negation (the first
    such section decides), else UNDETERMINED."""
    if task.fmt not in ("YN", "TFU"):
        raise ValueError("IC-TEXT: yes/no or three-way items only")
    if task.fmt == "TFU" and (task.probe is None or task.probe[0] != "lit"):
        raise ValueError("IC-TEXT: a three-way item needs a literal probe")
    premises = effective_premises(task)
    starts = sorted(set([0] + list(params.get("sections", []))))
    bounds = list(zip(starts, starts[1:] + [len(premises)]))
    facts: dict[str, bool] = {}
    if params.get("facts"):
        for p in premises:
            for c in F.clauses_of(p):
                if len(c) == 1:
                    (a, s), = c
                    facts[a] = s
    derived_in = []
    for lo, hi in bounds:
        clauses = [c for p in premises[lo:hi] for c in F.clauses_of(p)]
        known = _propagate(clauses, facts)
        derived_in.append(known)
        if task.fmt == "TFU":
            atom, positive = task.probe[1], task.probe[2]
            if atom in known:
                return Prediction("TRUE" if known[atom] == positive else "FALSE",
                                  {"sections": len(bounds), "found_in_section": len(derived_in)})
        elif holds_in_state(task.probe, frozenset(known.items())):
            return Prediction("YES", {"sections": len(bounds), "found_in_section": len(derived_in)})
    return Prediction("UNDETERMINED" if task.fmt == "TFU" else "NO", {"sections": len(bounds), "found_in_section": None})

