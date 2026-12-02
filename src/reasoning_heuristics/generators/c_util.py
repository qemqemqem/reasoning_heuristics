"""Helpers for C E4 and C E6 (generator path).

- Colouring counts at E4's sizes. The witness channel's EXACT set for a k-colouring task is the
  partitions of V into at most k independent sets, so its size is needed exactly. At n = 50 and
  mean degree 3 there are ~10^10 of them (too many to enumerate), while near the colouring
  threshold the graphs are too wide for variable elimination but have few colourings. So
  `partition_counts` enumerates when there are at most ENUM_LIMIT partitions and otherwise
  evaluates the chromatic polynomial P(j), j = 1..k, by integer variable elimination (min-degree
  order) and converts: partitions with exactly j classes = sum_i (-1)^i C(j, i) P(j - i) / j!.
  Both routes are exact; the validator recounts with its own code (validate/independent_c.py).
- Member success on an item (E4's s_h(i)): 1/0 for a deterministic member (its answer is a valid
  solution of the stated problem), a probability for a distributional one.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

import numpy as np

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S

ENUM_LIMIT = 20_000
MAX_VE_WIDTH = 14
_LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def ve_colourings(g: Graph, k: int) -> int:
    """Proper colourings of g with colours 1..k (labelled), by variable elimination over int64
    factors in min-degree order (ties: listing position). Raises if an elimination is wider than
    MAX_VE_WIDTH or an entry could overflow int64."""
    if g.n == 0:
        return 1
    neq = (1 - np.eye(k, dtype=np.int64))
    factors: list[tuple[tuple[str, ...], np.ndarray]] = [((u, v), neq) for u, v in g.edges]
    adj = {v: set(g.adj[v]) for v in g.vertices}
    pos = g.position
    remaining = set(g.vertices)
    total = 1
    while remaining:
        x = min(remaining, key=lambda v: (len(adj[v] & remaining), pos[v]))
        involved = [f for f in factors if x in f[0]]
        factors = [f for f in factors if x not in f[0]]
        remaining.discard(x)
        if not involved:
            total *= k
            continue
        scope = sorted(set().union(*[set(f[0]) for f in involved]) - {x}, key=lambda v: pos[v])
        if len(scope) > MAX_VE_WIDTH:
            raise OverflowError(f"elimination width {len(scope)} > {MAX_VE_WIDTH}")
        if k * math.prod(int(f[1].max()) for f in involved) >= 2 ** 62:
            raise OverflowError("an eliminated factor could overflow int64")
        lab = {v: _LETTERS[i] for i, v in enumerate([x] + scope)}
        expr = ",".join("".join(lab[v] for v in f[0]) for f in involved) + "->" + "".join(lab[v] for v in scope)
        new = np.einsum(expr, *[f[1] for f in involved])
        if not scope:
            total *= int(new)
            continue
        factors.append((tuple(scope), new))
        for a in scope:
            adj[a] |= set(scope) - {a}
    for _, arr in factors:  # scalars only remain (every vertex is eliminated)
        total *= int(arr)
    return total


def partition_counts(g: Graph, k: int) -> dict[int, int]:
    """{j: partitions of V into exactly j non-empty independent sets}, j = 1..k (zeros dropped)."""
    masks = G.enumerate_partitions(g, k, ENUM_LIMIT)
    if masks is not None:
        return dict(sorted(Counter(len(m) for m in masks).items()))
    P = {0: 0 if g.n else 1, **{j: ve_colourings(g, j) for j in range(1, k + 1)}}
    out = {}
    for j in range(1, k + 1):
        onto = sum((-1) ** i * math.comb(j, i) * P[j - i] for i in range(j + 1))
        if onto % math.factorial(j):
            raise ArithmeticError(f"{onto} colourings onto {j} colours is not divisible by {j}!")
        if onto:
            out[j] = onto // math.factorial(j)
    return out


def labelled_colourings(counts: dict[int, int], k: int) -> int:
    """Proper colourings with colours 1..k, from the partition counts by number of classes."""
    return sum(c * math.perm(k, j) for j, c in counts.items())


# --- SAT model counts ---------------------------------------------------------------------------------------


def count_models(cnf: S.CNF) -> int:
    """Satisfying assignments over all declared variables: DPLL with unit propagation that splits the
    residual formula into connected components, counts each separately (cached), and branches on
    the most frequent variable. ~6x faster than c_common's counter at n = 40, alpha = 2 (~10^7
    models). The validators recount with their own code (`independent._count_models`)."""
    clauses = [frozenset(c) for c in cnf.clauses]
    if any(not c for c in clauses):
        return 0
    cache: dict[frozenset, int] = {}

    def variables(cls) -> set[int]:
        return {abs(l) for c in cls for l in c}

    def assign(cls, lit: int):
        out = []
        for c in cls:
            if lit in c:
                continue
            if -lit in c:
                c = c - {-lit}
                if not c:
                    return None
            out.append(c)
        return out

    def components(cls: list) -> list[list]:
        parent: dict[int, int] = {}

        def find(v: int) -> int:
            while parent.setdefault(v, v) != v:
                parent[v] = parent[parent[v]]
                v = parent[v]
            return v

        for c in cls:
            it = iter(c)
            a = abs(next(it))
            for l in it:
                parent[find(abs(l))] = find(a)
        groups: dict[int, list] = {}
        for c in cls:
            groups.setdefault(find(abs(next(iter(c)))), []).append(c)
        return list(groups.values())

    def solve(cls: list) -> int:
        """Models of `cls` (no empty clause) over exactly its own variables."""
        nv = len(variables(cls))
        work: list | None = cls
        fixed = 0
        while True:
            unit = next((c for c in work if len(c) == 1), None)
            if unit is None:
                break
            work = assign(work, next(iter(unit)))
            fixed += 1
            if work is None:
                return 0
        if not work:
            return 2 ** (nv - fixed)
        result = 2 ** (nv - fixed - len(variables(work)))  # variables the propagation freed
        for comp in components(work):
            key = frozenset(comp)
            if key not in cache:
                cache[key] = branch(comp)
            result *= cache[key]
            if result == 0:
                return 0
        return result

    def branch(comp: list) -> int:
        occ = Counter(abs(l) for c in comp for l in c)
        v = max(occ, key=lambda x: (occ[x], -x))
        total = 0
        for lit in (v, -v):
            sub = assign(comp, lit)
            if sub is None:
                continue
            total += (solve(sub) if sub else 1) * 2 ** (len(occ) - 1 - len(variables(sub)))
        return total

    return solve(clauses) * 2 ** (cnf.n - len(variables(clauses)))


# --- fast samplers and filters for E4's pair search ---------------------------------------------------------


def labelled_3sat(rng, n: int, alpha: float) -> S.CNF:
    """Uniform random 3-SAT (3 distinct variables per clause, fair signs), m = round(alpha n), with
    labels x10-x99 ascending along first mention (the natural format; as C E5's `labelled_cnf`,
    whose per-clause sampling is ~50x slower)."""
    m = int(round(alpha * n))
    vs = np.argsort(rng.random((m, n)), axis=1)[:, :3] + 1
    signs = rng.integers(0, 2, size=(m, 3)) * 2 - 1
    clauses = tuple(tuple(int(x) for x in row) for row in vs * signs)
    labels = CC.labels_for(n, "x", rng)
    mention = list(dict.fromkeys(abs(l) for c in clauses for l in c))
    mention += [v for v in range(1, n + 1) if v not in set(mention)]
    names: list[str] = [""] * n
    for i, v in enumerate(mention):
        names[v - 1] = labels[i]
    return S.CNF(tuple(names), clauses)


def uc_det_succeeds(cnf: S.CNF) -> bool:
    """Does UC-DET (the zoo's `UC`, -ABORT) reach a full assignment with no falsified clause?

    The same run as `heuristics.sat._unit_style(.., "UC")` (the lowest-index unit clause first,
    else the first unassigned variable in mention order set T; stop at the first falsified clause),
    with incremental clause counts instead of rescanning every clause at every step. Clauses must
    have distinct variables. The tests check it against the zoo member."""
    import heapq

    n, m = cnf.n, cnf.m
    occ: list[list[tuple[int, bool]]] = [[] for _ in range(n + 1)]
    free = [0] * m
    for i, c in enumerate(cnf.clauses):
        if len({abs(l) for l in c}) != len(c):
            raise ValueError("uc_det_succeeds needs clauses with distinct variables")
        for l in c:
            occ[abs(l)].append((i, l > 0))
        free[i] = len(c)
    sat = [False] * m
    units = [i for i in range(m) if free[i] == 1]
    heapq.heapify(units)
    if any(free[i] == 0 for i in range(m)):
        return False
    mentioned = list(dict.fromkeys(abs(l) for c in cnf.clauses for l in c))
    listing = mentioned + [v for v in range(1, n + 1) if v not in set(mentioned)]
    value: dict[int, bool] = {}
    nxt = 0
    while len(value) < n:
        lit = None
        while units:
            i = units[0]
            if sat[i] or free[i] != 1:
                heapq.heappop(units)
                continue
            lit = next(l for l in cnf.clauses[i] if abs(l) not in value)
            break
        if lit is None:
            while listing[nxt] in value:
                nxt += 1
            lit = listing[nxt]
        v, b = abs(lit), lit > 0
        value[v] = b
        for i, positive in occ[v]:
            if sat[i]:
                continue
            if positive == b:
                sat[i] = True
            else:
                free[i] -= 1
                if free[i] == 0:
                    return False
                if free[i] == 1:
                    heapq.heappush(units, i)
    return True


# --- member success (E4's s_h(i)) ------------------------------------------------------------------------


def valid_answer(task: Any, answer: Any) -> bool:
    """Is a deterministic answer a valid solution of the stated problem (a satisfying assignment /
    a proper colouring with colours 1..k)? A give-up string is not."""
    if not isinstance(answer, dict):
        return False
    if task.domain == "sat":
        return set(answer) == set(task.cnf.var_names) and S.satisfies(task.cnf, answer)
    if task.domain == "coloring":
        k = task.k
        return (set(answer) == set(task.graph.vertices) and all(1 <= c <= k for c in answer.values())
                and G.is_proper(task.graph, answer))
    raise ValueError(task.domain)


def member_success(task: Any, preds: dict[str, dict[str, Any]], random_success: float) -> dict[str, float]:
    """P(the member's answer is valid) for every listed member.

    - EXACT: 1 (the items are satisfiable / colourable);
    - a deterministic answer: 1 if valid, else 0;
    - RANDOM (H): `random_success` (computed by the caller from the solution count);
    - a distribution: the mass on "_exact" plus every key that is a valid answer, except the
      smoothing class "_other"; the give-up keys (UNSAT, IMPOSSIBLE) count as failures. The
      -ABORT Monte Carlo members (RO-GREEDY, RO-FF) only ever complete valid answers, which the
      tests check, so their keys are not re-parsed here."""
    out: dict[str, float] = {}
    give_up = {"UNSAT", "IMPOSSIBLE", "_other", "SAT", "POSSIBLE"}
    for label, rec in preds.items():
        member = rec["member"]
        if member == "EXACT":
            out[label] = 1.0
        elif member == "RANDOM":
            out[label] = random_success
        elif rec["answer"] is not None:
            out[label] = 1.0 if valid_answer(task, rec["answer"]) else 0.0
        elif rec.get("distribution"):
            out[label] = sum(p for key, p in rec["distribution"].items() if key not in give_up)
        else:
            raise ValueError(f"{label}: no answer and no distribution")
    return out
