"""B4/C4 E6 CSP members (B4/C4 §1.1 "CSP members (E6)"): phantom constraints, converse constraints,
online clause order, and the witness-channel nuisance members E6 needs.

Colouring (E6a co-mention pairs, E6b edge order):

- ADD-CONSTRAINT (B4): a phantom edge between every pair co-mentioned in a non-constraint
  sentence (`params["pairs"]`, the item's co-mention pair, or none), then exact k-colouring. Like
  EXACT it answers the decision, POSSIBLE (set-valued: any proper colouring of the graph plus the
  phantom edges) or IMPOSSIBLE.
- HALLUC-CONSTRAINT (nuisance): a phantom edge at a random non-edge, with probability `p` per item,
  whatever the prompt says. P(IMPOSSIBLE) = p x (share of non-edges whose addition makes the graph
  non-k-colourable), computed exactly; the rest is spread like EXACT (an approximation: a phantom
  edge that keeps the graph colourable narrows the solution set, which is ignored).
- A2-ADDED-SENTENCE (A2): an error rate that rises when any extra sentence is present
  (`params["added_sentence"]`), the same for a forced and a free pair. Errors are split evenly
  between IMPOSSIBLE and an invalid schedule (the doc gives only the error rate).
- PERCEPTION-NOISE-W (nuisance): exact on a misread conflict list (each conflict dropped w.p.
  p_d, one random non-conflict added w.p. p_a; Monte Carlo, fixed seed). The misread solution is
  IMPOSSIBLE, valid for the stated graph (spread like EXACT), or invalid (other). The zoo's
  PERCEPTION-NOISE answers on the decision channel only, where POSSIBLE would land on other.

SAT (E6c switch panels; rendering convention of `generators/b4_b_util.py`: a two-literal clause
with one negative and one positive literal is rendered "If the X switch is on, then the Y switch
is on", X the negated variable; literals are stored in rendered order):

- BICOND-SAT (B4): every rendered implication also read in the converse; exact. UNSAT, or SAT
  (set-valued: any model of the formula plus the converses).
- ONLINE-CLAUSE (C4): the rules in listed order; a rule not yet satisfied is satisfied by setting
  its first unassigned switch (in the rule's wording order) to the value that makes it true; a
  rule with no unassigned switch left stays violated; nothing is revisited; unmentioned switches
  end off. Reconstructed from the library's E6c computations (it reproduces all four cells).
- C1-GREEDY-SAT (C1): switches in panel order, on unless that falsifies a rule under the partial
  assignment, else off; gives up (UNSAT) when both falsify one (B4/C4 §1.1 C1 GREEDY-MODEL).
- UP+DEFAULT (B1): unit propagation to a fixpoint (B1 `UP`, the zoo's `unit_propagate`), then
  every remaining switch off; UNSAT on a propagation conflict.
- NOISY-EXACT-W, PERCEPTION-NOISE-W (nuisance): the SAT members of the same names in `sat.py`
  answer SAT / UNSAT, which a witness channel files under other; these put a valid answer's mass
  on EXACT's solution set (`_exact`).
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.coloring import effective_graph
from reasoning_heuristics.heuristics.sat import clause_state, effective_cnf, unit_propagate
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF

COL, SAT = "coloring", "sat"


# --- colouring ---------------------------------------------------------------------------------


def with_edges(g: Graph, pairs: list[tuple[str, str]]) -> tuple[Graph, list[tuple[str, str]]]:
    """g plus the pairs that are not already edges (in the order given)."""
    added = []
    for u, v in pairs:
        if not g.has_edge(u, v) and frozenset((u, v)) not in {frozenset(e) for e in added}:
            added.append((u, v))
    return Graph(g.vertices, g.edges + tuple(added)), added


@member("ADD-CONSTRAINT", "B4", COL, "K16 PHANTOM-EDGE: treats the co-mentioned pair as conflicting (restates it among the "
        "conflicts or requires different days); declares IMPOSSIBLE when that pair must share a day")
def add_constraint(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    g2, added = with_edges(g, [tuple(p) for p in params.get("pairs", [])])
    sol = G.k_colour(g2, params.get("k", task.k), task.fixed_dict())
    trace: dict[str, Any] = {"phantom_edges": [f"{u}-{v}" for u, v in added], "set_valued": sol is not None}
    if sol is None:
        return Prediction("IMPOSSIBLE", trace)
    trace["witness"] = sol
    return Prediction("POSSIBLE", trace)


@member("HALLUC-CONSTRAINT", "nuisance", COL, "occasionally restates a conflict that is not in the list, unrelated to "
        "any co-mention sentence", deterministic=False)
def halluc_constraint(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    k = params.get("k", task.k)
    p = params.get("p", 0.3)
    non_edges = [e for e in itertools.combinations(g.vertices, 2) if not g.has_edge(*e)]
    breaking = [e for e in non_edges if not G.k_colourable_sat(Graph(g.vertices, g.edges + (e,)), k)]
    p_imp = p * len(breaking) / len(non_edges) if non_edges else 0.0
    trace = {"p": p, "non_edges": len(non_edges), "breaking_non_edges": [f"{u}-{v}" for u, v in breaking]}
    return Prediction(None, trace, {"IMPOSSIBLE": p_imp, "_exact": 1 - p_imp})


@member("A2-ADDED-SENTENCE", "A2", COL, "no specific mention of the co-mentioned pair; more errors whenever any extra "
        "sentence is present", deterministic=False)
def a2_added_sentence(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    err = params.get("base", 0.10) + (params.get("bump", 0.20) if params.get("added_sentence", False) else 0.0)
    trace = {"added_sentence": bool(params.get("added_sentence", False)), "p_error": round(err, 6)}
    return Prediction(None, trace, {"_exact": 1 - err, "IMPOSSIBLE": err / 2, "_other": err / 2})


@member("PERCEPTION-NOISE-W", "nuisance", COL, "restates one conflict wrongly (dropped or invented) and solves the "
        "misread problem", deterministic=False)
def perception_noise_colouring(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    k = params.get("k", task.k)
    p_d, p_a, runs = params.get("p_d", 0.02), params.get("p_a", 0.05), params.get("runs", 100)
    rng = np.random.default_rng(params.get("seed", 0))
    non_edges = [e for e in itertools.combinations(g.vertices, 2) if not g.has_edge(*e)]
    counts = {"IMPOSSIBLE": 0, "_exact": 0, "_other": 0}
    for _ in range(runs):
        edges = [e for e in g.edges if rng.random() >= p_d]
        if non_edges and rng.random() < p_a:
            edges.append(non_edges[int(rng.integers(len(non_edges)))])
        sol = G.k_colour(Graph(g.vertices, tuple(edges)), k, task.fixed_dict())
        counts["IMPOSSIBLE" if sol is None else "_exact" if G.is_proper(g, sol) else "_other"] += 1
    return Prediction(None, {"p_d": p_d, "p_a": p_a, "runs": runs}, {o: c / runs for o, c in counts.items()})


# --- SAT ------------------------------------------------------------------------------------------


def implications(cnf: CNF) -> list[tuple[int, int]]:
    """(antecedent, consequent) variables of the clauses rendered as "if X is on, then Y is on"."""
    out = []
    for c in cnf.clauses:
        if len(c) == 2 and (c[0] < 0) != (c[1] < 0):
            neg, pos = (c[0], c[1]) if c[0] < 0 else (c[1], c[0])
            out.append((-neg, pos))
    return out


def converse_closure(cnf: CNF) -> CNF:
    """The formula plus the converse of every rendered implication (BICOND-SAT's reading)."""
    extra = [(-y, x) for x, y in implications(cnf)]
    return cnf.with_clauses(list(cnf.clauses) + extra)


@member("BICOND-SAT", "B4", SAT, "K5 CONVERSE: treats 'if X is on then Y is on' as also 'if Y is on then X is on'; "
        "derives a contradiction from the converses")
def bicond_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    closed = converse_closure(effective_cnf(task))
    sol = S.solve(closed, task.fixed_dict())
    trace: dict[str, Any] = {"converses": len(closed.clauses) - len(task.cnf.clauses), "set_valued": sol is not None}
    if sol is None:
        return Prediction("UNSAT", trace)
    trace["witness"] = sol
    return Prediction("SAT", trace)


@member("ONLINE-CLAUSE", "C4", SAT, "K7 goes through the rules in listed order, satisfying each unsatisfied rule by "
        "setting its first unassigned switch, never revisits")
def online_clause(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    values = {cnf.index(k): v for k, v in task.fixed}
    order, violated = [], []
    for i, c in enumerate(cnf.clauses):
        state, open_lits = clause_state(c, values)
        if state == "sat":
            continue
        if state == "falsified":
            violated.append(f"R{i + 1}")
            continue
        lit = open_lits[0]
        values[abs(lit)] = lit > 0
        order.append(cnf.var_names[abs(lit) - 1])
    for v in range(1, cnf.n + 1):
        values.setdefault(v, False)
    assignment = S.to_assignment(cnf, values)
    return Prediction(assignment, {"commit_order": order, "violated": violated, "revisions": 0})


@member("C1-GREEDY-SAT", "C1", SAT, "assigns switches in panel order, trying 'on' first, no backtracking; gives up at the "
        "first dead end")
def c1_greedy_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    values = {cnf.index(k): v for k, v in task.fixed}
    order = []
    for v in range(1, cnf.n + 1):
        if v in values:
            continue
        for value in (True, False):
            values[v] = value
            if not any(clause_state(c, values)[0] == "falsified" for c in cnf.clauses):
                break
        else:
            return Prediction("UNSAT", {"commit_order": order, "dead_end": cnf.var_names[v - 1]})
        order.append(cnf.var_names[v - 1])
    return Prediction(S.to_assignment(cnf, values), {"commit_order": order})


@member("UP+DEFAULT", "B1", SAT, "propagates forced settings (e.g. 'X is off' and its consequences), then sets every "
        "remaining switch off")
def up_default(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    values, refuted, rounds = unit_propagate(cnf, {cnf.index(k): v for k, v in task.fixed}, None)
    if refuted:
        return Prediction("UNSAT", {"rounds": rounds})
    derived = sorted(cnf.var_names[v - 1] for v in values)
    for v in range(1, cnf.n + 1):
        values.setdefault(v, params.get("default", False))
    assignment = S.to_assignment(cnf, values)
    return Prediction(assignment, {"rounds": rounds, "derived": derived,
                                   "falsified": [f"R{i + 1}" for i in S.falsified_clauses(cnf, assignment)]})


@member("NOISY-EXACT-W", "nuisance", SAT, "systematic search with one unsystematic slip (a mis-copied constraint) at a "
        "random point", deterministic=False)
def noisy_exact_witness(task: SatTask, params: dict[str, Any]) -> Prediction:
    """The exact answer survives the L = m rules read with probability (1 - p)^L; otherwise an
    invalid answer (other)."""
    cnf = effective_cnf(task)
    p = params.get("p", 0.01)
    q = (1 - p) ** cnf.m
    exact = "_exact" if S.solve(cnf, task.fixed_dict()) is not None else "UNSAT"
    return Prediction(None, {"p": p, "L": cnf.m, "P(exact)": round(q, 6)}, {exact: q, "_other": 1 - q})


@member("PERCEPTION-NOISE-W", "nuisance", SAT, "restates one rule wrongly (dropped rule or flipped switch) and solves "
        "the misread problem", deterministic=False)
def perception_noise_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    p_d, p_f, runs = params.get("p_d", 0.02), params.get("p_f", 0.01), params.get("runs", 200)
    rng = np.random.default_rng(params.get("seed", 0))
    counts = {"UNSAT": 0, "_exact": 0, "_other": 0}
    for _ in range(runs):
        kept = [c for c in cnf.clauses if rng.random() >= p_d]
        flips = [rng.random(len(c)) < p_f for c in kept]
        misread = [tuple(-l if f else l for l, f in zip(c, fs)) for c, fs in zip(kept, flips)]
        sol = S.solve(cnf.with_clauses(misread), task.fixed_dict()) if misread else {n: False for n in cnf.var_names}
        counts["UNSAT" if sol is None else "_exact" if S.satisfies(cnf, sol) else "_other"] += 1
    return Prediction(None, {"p_d": p_d, "p_f": p_f, "runs": runs}, {o: c / runs for o, c in counts.items()})
