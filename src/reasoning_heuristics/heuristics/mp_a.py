"""Message-passing members (vertical E §1.3) for E E1-E3, plus the competitors those evals read on
one variable's value. Built by the mp-a generator pass; a later pass may merge it with the E4-E6
members.

Two readouts, named in the registry so they cannot collide with members of the same family that
answer with whole assignments:

- `<NAME>/value` answers "which value does the target variable take?" (`SatTask.target`) with
  `{target: bool}`. A member whose rule ties (BP's β = 0, an unforced WP / UP variable, a
  balanced local count) answers the doc's seeded coin, scored as ½ each way: the distribution
  {"True": 0.5, "False": 0.5}. A member that finds no value (a contradiction) answers "UNSAT",
  which has no reading on the value channel (class other).
- `<NAME>/decision` answers E3's satisfiability / two-colourability question: SAT / UNSAT or
  POSSIBLE / IMPOSSIBLE.

Members (E §1.3; the round indexing is the doc's):

- `BP-t` (sum-product for the uniform measure on solutions, synchronous): t variable updates
  between t + 1 clause updates, so BP-0 is weighted POLARITY. t = None is BP-∞ (max-change
  < 1e-6 or 200 rounds; retried with damping 0.5 if it does not converge, and flagged). A
  CONFLICT is a variable whose two marginal weights are both zero.
- `BP-t-CAUSAL` (prefix BP): the message from variable j to clause a uses only j's clauses
  printed before a; the readout at the target uses all of its clauses.
- `WP-t` (warning propagation): t + 1 warning rounds; a variable is forced by the sign of its
  warning sum, and warnings in both directions are a contradiction. With this indexing WP-t
  derives what the repo's `UP-t` derives on conflict-free formulas (the repo's UP-k counts the
  unit facts as round 0; B1's doc counts them as round 1, whence the doc's "WP-t = UP-(t+1)").
- `LOCAL-EXACT-r`: exact model counting on C_r(v) (every clause with a variable within
  interaction-graph distance r of v): the backbone value there, else the majority value, else
  the coin; UNSAT if C_r(v) is unsatisfiable. The decision version answers UNSAT if some
  variable's C_r is unsatisfiable; the colouring version IMPOSSIBLE if some node's radius-r
  ball (induced, with the fixed colours inside it) cannot be coloured.
- `EQ-CONTRACT+POL`: merge variables linked by 2-clause equivalence pairs (a ∨ ¬b, ¬a ∨ b) or
  anti-equivalence pairs (a ∨ b, ¬a ∨ ¬b), then POLARITY of the target's merged class over the
  remaining clauses (ties to True, as C0 POLARITY).
- `E-in-D`: DPLL with BP-t values. Reading: β is computed once on the stated formula (static
  value heuristic); variables are branched in order of |β| (ties: first mention), each tried
  first at sign(β) (tie: True), unit propagation after every assignment, chronological
  backtracking; complete (the first solution's value is the answer: on a backbone target that is
  its backbone value whatever the order, so the search is skipped there), or with a budget of b
  decisions, after which the target's current value, or its BP value, is the answer. The search
  runs on the target's connected component (decisions elsewhere cannot conflict with it, so the
  first solution reached gives the target the same value).
- `WALK-k`: WalkSAT/SKC (noise p, the falsified clause picked uniformly) for k flips from a
  uniform random start; the answer is the target's value when the run stops, success or not.
  A distribution over `runs` seeded runs.
- `SAMPLER`: the exact marginal P(target = True) over all solutions (H, uniform sampler).
- `EXACT`: the backbone value, or the coin when both values extend to solutions (any answer
  is then correct). `NOISY-EXACT`: EXACT with a slip probability ε = ½(1 − (1 − p)^m).
- `PERCEPTION-NOISE`: the exact marginal on a misread formula (readout "marginal", for
  preference questions) or the exact answer, the coin when the misread frees the target (readout
  "answer", for backbone questions), averaged over `runs` seeded single misreads (one literal
  occurrence, uniform, has its sign flipped); a misread that makes the formula unsatisfiable
  leaves no value to read and gives the coin (the value channel has no "other" answer for it).
- `RANDOM` (coin), `ALWAYS-TRUE` (A1), `PRIMACY` / `RECENCY` (A2: the sign of the target's
  first / last mention in the printed clauses).

Colouring (E3 decision versions): `BP-t` (lists L_i, q colours; CONFLICT = all-zero marginal
within the t rounds), `WP-t` (singleton propagation, an empty list is a CONFLICT),
`LOCAL-EXACT-r`, `NOISY-EXACT` and `PERCEPTION-NOISE` (one edge endpoint misread, the fixed
colours kept).

Heavy shared quantities (the exact marginal, BP runs) are cached on the task, which is a frozen
dataclass: a validator that rebuilds an equal task from its JSON gets the cached value, and a
task that does not round-trip misses the cache and is recomputed.
"""

from __future__ import annotations

import bisect
import math
import random
from collections import Counter, deque
from functools import lru_cache
from typing import Any

import numpy as np
from pysat.solvers import Minisat22

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.coloring import effective_graph
from reasoning_heuristics.heuristics.sat import effective_cnf, unit_propagate
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF

SAT, COL = "sat", "coloring"
TIE = 1e-9  # |β| at or below this is a tie
COIN = {"True": 0.5, "False": 0.5}
BP_MAX_ROUNDS, BP_TOL = 200, 1e-6

CACHE = 8192


def r6(x: float) -> float:
    """A float as stored on an item: 6 decimals, and never -0.0 (JSON writes the sign)."""
    return round(x, 6) + 0.0


# --- the formula as arrays -------------------------------------------------------------------------


class FactorGraph:
    """Edges (clause, variable, sign) of a CNF, in clause order then literal order."""

    def __init__(self, cnf: CNF):
        self.n, self.m = cnf.n, cnf.m
        self.clauses = cnf.clauses
        self.width = max((len(c) for c in cnf.clauses), default=1)
        W = self.width
        self.mask = np.zeros((self.m, W), dtype=bool)
        e_var, e_sign, e_clause = [], [], []
        for a, c in enumerate(cnf.clauses):
            for k, l in enumerate(c):
                self.mask[a, k] = True
                e_var.append(abs(l) - 1)
                e_sign.append(1 if l > 0 else -1)
                e_clause.append(a)
        self.e_var = np.asarray(e_var, dtype=np.int64)
        self.e_sign = np.asarray(e_sign, dtype=np.int64)
        self.e_clause = np.asarray(e_clause, dtype=np.int64)
        self.E = len(e_var)
        self.group = 2 * self.e_var + (self.e_sign > 0)  # (variable, sign) group of each edge

    def others_product(self, x: np.ndarray, pad: float = 1.0) -> np.ndarray:
        """For each edge, the product of x over the other edges of its clause (empty product 1)."""
        M = np.full(self.mask.shape, pad, dtype=float)
        M[self.mask] = x
        W = self.width
        pre = np.ones_like(M)
        suf = np.ones_like(M)
        for k in range(1, W):
            pre[:, k] = pre[:, k - 1] * M[:, k - 1]
            suf[:, W - 1 - k] = suf[:, W - k] * M[:, W - k]
        return (pre * suf)[self.mask]


@lru_cache(maxsize=CACHE)
def factor_graph(cnf: CNF) -> FactorGraph:
    return FactorGraph(cnf)


def _require_plain(task: SatTask) -> CNF:
    if task.fixed:
        raise ValueError("the mp-a members read the stated formula only; fixed values are not supported")
    return effective_cnf(task)


def _target(task: SatTask) -> int:
    if task.target is None:
        raise ValueError("a /value member needs the task's target variable")
    return task.cnf.index(task.target) - 1  # 0-based


def _value(task: SatTask, value: bool) -> dict[str, bool]:
    return {task.target: bool(value)}


# --- BP ---------------------------------------------------------------------------------------------


def _group_products(fg: FactorGraph, f: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Per (variable, sign) group: the product of the non-zero factors and the number of zero
    factors; and per edge its factor with zeros replaced by 1, and whether it is zero.

    Only correctly rounded arithmetic (×, ÷, +, −) in a fixed order is used: no exp or log, whose
    vectorised implementations differ in the last bit between CPUs (AVX2 vs AVX-512), so BP's
    numbers, and every tie and order built on them, are the same on every machine."""
    zero = f <= 0.0
    nz = np.where(zero, 1.0, f)
    P = np.ones(2 * fg.n)
    np.multiply.at(P, fg.group, nz)  # sequential, in edge order
    Z = np.bincount(fg.group, weights=zero.astype(float), minlength=2 * fg.n)
    return P, Z, nz, zero


def _clause_update(fg: FactorGraph, u: np.ndarray) -> np.ndarray:
    """η[a→i] = Π_{j∈∂a\\i} μ[j→a](literal of j false); u holds P(literal false) per edge."""
    return fg.others_product(u)


def _var_update(fg: FactorGraph, eta: np.ndarray) -> np.ndarray:
    """μ[i→a](literal of i in a false) ∝ Π_{b∋i, b≠a, same sign}(1 − η_b), normalised against
    Π_{b∋i, opposite sign}(1 − η_b). A cavity with both weights zero sends ½."""
    P, Z, nz, zero = _group_products(fg, 1.0 - eta)
    g, go = fg.group, fg.group ^ 1
    same = np.where(Z[g] - zero > 0, 0.0, P[g] / nz)
    opp = np.where(Z[go] > 0, 0.0, P[go])
    den = same + opp
    return np.where(den > 0, same / np.where(den > 0, den, 1.0), 0.5)


def _marginals(fg: FactorGraph, eta: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(M(True), M(False)) per variable, unnormalised: M(σ) = Π over clauses where σ falsifies
    the variable's literal of (1 − η)."""
    P, Z, _, _ = _group_products(fg, 1.0 - eta)
    prod = np.where(Z > 0, 0.0, P)
    return prod[0::2], prod[1::2]  # True is hurt by negative occurrences (group 2i), False by positive


def _beta(mt: np.ndarray, mf: np.ndarray) -> np.ndarray:
    den = mt + mf
    return np.where(den > 0, (mt - mf) / np.where(den > 0, den, 1.0), 0.0)


@lru_cache(maxsize=CACHE)
def bp_run(cnf: CNF, t: int | None, damping: float = 0.0) -> dict[str, Any]:
    """BP-t on the stated formula. Returns β and P(True) per variable (0-based arrays as tuples),
    the variables in CONFLICT at the end, the first round (number of clause updates) at which any
    CONFLICT appeared, and for BP-∞ the rounds, convergence and damping used."""
    fg = factor_graph(cnf)
    first_conflict = None

    def check(eta: np.ndarray, r: int) -> None:
        nonlocal first_conflict
        mt, mf = _marginals(fg, eta)
        if first_conflict is None and np.any((mt + mf) <= 0):
            first_conflict = r

    info: dict[str, Any] = {}
    if t is not None:
        u = np.full(fg.E, 0.5)
        for r in range(1, t + 1):
            eta = _clause_update(fg, u)
            check(eta, r)
            new = _var_update(fg, eta)
            u = (1 - damping) * new + damping * u
        eta = _clause_update(fg, u)
        check(eta, t + 1)
    else:
        for delta in (0.0, 0.5):
            u = np.full(fg.E, 0.5)
            converged, rounds = False, 0
            for rounds in range(1, BP_MAX_ROUNDS + 1):
                eta = _clause_update(fg, u)
                new = (1 - delta) * _var_update(fg, eta) + delta * u
                done = float(np.max(np.abs(new - u))) < BP_TOL if fg.E else True
                u = new
                if done:
                    converged = True
                    break
            if converged:
                break
        eta = _clause_update(fg, u)
        check(eta, rounds + 1)
        info = {"rounds": rounds, "converged": converged, "damping": delta}
    mt, mf = _marginals(fg, eta)
    den = mt + mf
    p = np.where(den > 0, mt / np.where(den > 0, den, 1.0), 0.5)
    conflict = tuple(int(i) for i in np.nonzero(den <= 0)[0])
    return {"beta": tuple(float(x) for x in _beta(mt, mf)), "p_true": tuple(float(x) for x in p),
            "conflict": conflict, "first_conflict_round": first_conflict, **info}


@lru_cache(maxsize=CACHE)
def bp_causal_run(cnf: CNF, t: int) -> dict[str, Any]:
    """BP-t-CAUSAL: μ[j→a] uses only j's clauses b printed before a (π(b) < π(a)); clause
    updates and the final marginals are as in BP-t."""
    fg = factor_graph(cnf)
    by_var: dict[int, list[int]] = {}
    for e in range(fg.E):  # edges are in clause order, so each list is in print order
        by_var.setdefault(int(fg.e_var[e]), []).append(e)
    u = np.full(fg.E, 0.5)
    for _ in range(t):
        eta = _clause_update(fg, u)
        f = 1.0 - eta
        new = np.empty(fg.E)
        for edges in by_var.values():
            prod = {1: 1.0, -1: 1.0}
            for e in edges:
                s = int(fg.e_sign[e])
                same, opp = prod[s], prod[-s]
                den = same + opp
                new[e] = same / den if den > 0 else 0.5
                prod[s] *= f[e]
        u = new
    eta = _clause_update(fg, u)
    mt, mf = _marginals(fg, eta)
    den = mt + mf
    p = np.where(den > 0, mt / np.where(den > 0, den, 1.0), 0.5)
    return {"beta": tuple(float(x) for x in _beta(mt, mf)), "p_true": tuple(float(x) for x in p),
            "conflict": tuple(int(i) for i in np.nonzero(den <= 0)[0])}


def _sign_answer(task: SatTask, beta: float, extra: dict[str, Any]) -> Prediction:
    if beta > TIE:
        return Prediction(_value(task, True), extra)
    if beta < -TIE:
        return Prediction(_value(task, False), extra)
    return Prediction(None, {**extra, "tie": True}, dict(COIN))


@member("BP-t/value", "E", SAT, "sweeps over the target's neighbourhood: tallies, second-order votes, graded language; trace radius <= t; no backtracking")
def bp_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    v = _target(task)
    res = bp_run(cnf, params.get("t"), params.get("damping", 0.0))
    extra = {"beta": r6(res["beta"][v]), "p_true": r6(res["p_true"][v]),
             **{k: res[k] for k in ("rounds", "converged", "damping") if k in res}}
    if v in res["conflict"]:
        return Prediction("UNSAT", {**extra, "conflict": True})
    return _sign_answer(task, res["beta"][v], extra)


@member("BP-t-CAUSAL/value", "E", SAT, "as BP-t, but every piece of evidence cited comes from clauses read before the clause it is passed into")
def bp_causal_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    v = _target(task)
    res = bp_causal_run(cnf, params["t"])
    extra = {"beta": r6(res["beta"][v]), "p_true": r6(res["p_true"][v])}
    if v in res["conflict"]:
        return Prediction("UNSAT", {**extra, "conflict": True})
    return _sign_answer(task, res["beta"][v], extra)


@member("BP-t/decision", "E", SAT, "rounds of graded messages; 'impossible' only when a variable is squeezed from both sides within t rounds")
def bp_decision(task: SatTask, params: dict[str, Any]) -> Prediction:
    """R-sat: UNSAT iff a CONFLICT appears within the rounds; otherwise SAT."""
    res = bp_run(_require_plain(task), params["t"], 0.0)
    r = res["first_conflict_round"]
    return Prediction("UNSAT" if r is not None else "SAT", {"first_conflict_round": r})


# --- WP and UP --------------------------------------------------------------------------------------


@lru_cache(maxsize=CACHE)
def wp_run(cnf: CNF, t: int) -> dict[str, Any]:
    """WP-t: t + 1 rounds of warnings. Returns the warning sum H per variable, the variables with
    warnings in both directions, and the first round with any contradiction."""
    fg = factor_graph(cnf)
    u = np.zeros(fg.E)
    first = None
    for r in range(1, t + 2):
        Hs = np.bincount(fg.e_var, weights=fg.e_sign * u, minlength=fg.n)
        h = Hs[fg.e_var] - fg.e_sign * u  # cavity field of j w.r.t. the clause of the edge
        pushed_false = (h * fg.e_sign < 0).astype(float)
        u = fg.others_product(pushed_false)
        warned = u > 0.5
        pos = np.bincount(fg.e_var, weights=(warned & (fg.e_sign > 0)).astype(float), minlength=fg.n)
        neg = np.bincount(fg.e_var, weights=(warned & (fg.e_sign < 0)).astype(float), minlength=fg.n)
        if first is None and np.any((pos > 0) & (neg > 0)):
            first = r
    H = np.bincount(fg.e_var, weights=fg.e_sign * u, minlength=fg.n)
    contradiction = tuple(int(i) for i in np.nonzero((pos > 0) & (neg > 0))[0])
    return {"H": tuple(int(round(x)) for x in H), "contradiction": contradiction, "first_contradiction_round": first}


@member("WP-t/value", "E/B1", SAT, "forcing chains that start at unit clauses only; categorical; silent ('cannot be determined') otherwise")
def wp_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    res = wp_run(_require_plain(task), params["t"])
    v = _target(task)
    H = res["H"][v]
    if v in res["contradiction"]:
        return Prediction("UNSAT", {"H": H, "contradiction": True})
    if H != 0:
        return Prediction(_value(task, H > 0), {"H": H})
    return Prediction(None, {"H": 0, "unforced": True}, dict(COIN))


@member("WP-t/decision", "E/B1", SAT, "forcing chains from unit clauses; 'impossible' only when two chains collide within t rounds")
def wp_decision(task: SatTask, params: dict[str, Any]) -> Prediction:
    res = wp_run(_require_plain(task), params["t"])
    r = res["first_contradiction_round"]
    return Prediction("UNSAT" if r is not None else "SAT", {"first_contradiction_round": r})


@member("UP-k/value", "B1", SAT, "'clause becomes unit -> forced' chains from unit clauses; nothing graded; silent when no unit clause reaches the target")
def up_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    """B1 UP-k (the repo's `unit_propagate`, k rounds after the unit facts); the target's derived
    value, or the coin when it is not derived; UNSAT on a propagation conflict."""
    cnf = _require_plain(task)
    values, refuted, r = unit_propagate(cnf, {}, params.get("k"))
    v = _target(task) + 1
    if refuted:
        return Prediction("UNSAT", {"refuted": True, "rounds": r})
    if v in values:
        return Prediction(_value(task, values[v]), {"derived": True, "rounds": r})
    return Prediction(None, {"derived": False, "rounds": r}, dict(COIN))


# --- exact counting (generator path) -----------------------------------------------------------------


def _assign(cls: frozenset, lit: int) -> frozenset | None:
    out = []
    for c in cls:
        if lit in c:
            continue
        if -lit in c:
            c = c - {-lit}
            if not c:
                return None
        out.append(c)
    return frozenset(out)


def _vars(cls: frozenset) -> set[int]:
    return {abs(l) for c in cls for l in c}


def _components(cls: frozenset) -> list[frozenset]:
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in cls:
        vs = [abs(l) for l in c]
        for w in vs[1:]:
            a, b = find(vs[0]), find(w)
            if a != b:
                parent[a] = b
    groups: dict[int, list] = {}
    for c in cls:
        groups.setdefault(find(abs(next(iter(c)))), []).append(c)
    return [frozenset(g) for g in groups.values()]


def count_models(clauses) -> int:
    """Models over the variables that occur in `clauses` (DPLL with unit propagation, component
    decomposition and a cache)."""
    memo: dict[frozenset, int] = {}

    def cnt(cls: frozenset) -> int:
        if not cls:
            return 1
        if cls in memo:
            return memo[cls]
        nv = len(_vars(cls))
        unit = next((c for c in cls if len(c) == 1), None)
        if unit is not None:
            (lit,) = unit
            sub = _assign(cls, lit)
            res = 0 if sub is None else cnt(sub) * 2 ** (nv - 1 - len(_vars(sub)))
            memo[cls] = res
            return res
        comps = _components(cls)
        if len(comps) > 1:
            res = 1
            for comp in comps:
                res *= cnt(comp)
                if res == 0:
                    break
            memo[cls] = res
            return res
        occ = Counter(abs(l) for c in cls for l in c)
        v = max(occ, key=lambda x: (occ[x], -x))
        res = 0
        for lit in (v, -v):
            sub = _assign(cls, lit)
            if sub is not None:
                res += cnt(sub) * 2 ** (nv - 1 - len(_vars(sub)))
        memo[cls] = res
        return res

    cls = frozenset(frozenset(c) for c in clauses)
    if frozenset() in cls:
        return 0
    return cnt(cls)


def split_counts(clauses, v: int) -> tuple[int, int]:
    """(models with variable v True, with v False), over the variables of `clauses` (1-based v)."""
    cls = frozenset(frozenset(c) for c in clauses)
    allv = _vars(cls) | {v}
    out = []
    for lit in (v, -v):
        sub = _assign(cls, lit)
        out.append(0 if sub is None else count_models(sub) * 2 ** (len(allv) - 1 - len(_vars(sub))))
    return out[0], out[1]


def component_of(cnf: CNF, v: int) -> list[tuple[int, ...]]:
    """The clauses of the connected component (in the interaction graph) that holds variable v."""
    occ: dict[int, list[int]] = {}
    for i, c in enumerate(cnf.clauses):
        for l in c:
            occ.setdefault(abs(l), []).append(i)
    seen_v, seen_c, queue = {v}, set(), deque([v])
    while queue:
        x = queue.popleft()
        for i in occ.get(x, ()):
            if i not in seen_c:
                seen_c.add(i)
                for l in cnf.clauses[i]:
                    if abs(l) not in seen_v:
                        seen_v.add(abs(l))
                        queue.append(abs(l))
    return [cnf.clauses[i] for i in sorted(seen_c)]


def _solvable(clauses, assumptions=()) -> bool:
    with Minisat22(bootstrap_with=[list(c) for c in clauses]) as s:
        return bool(s.solve(assumptions=list(assumptions)))


def _both_values(cnf: CNF, v: int) -> tuple[bool, bool]:
    """Whether v = True, and whether v = False, extend to a solution (one solver, two calls)."""
    with Minisat22(bootstrap_with=[list(c) for c in cnf.clauses]) as s:
        return bool(s.solve(assumptions=[v])), bool(s.solve(assumptions=[-v]))


@lru_cache(maxsize=CACHE)
def exact_marginal(cnf: CNF, v: int) -> float | None:
    """P(variable v = True) over the solutions (1-based v), None if the formula is unsatisfiable.
    Backbone variables are settled with two solver calls; a free variable's marginal is counted
    on its own component (the other components cancel in the ratio)."""
    t, f = _both_values(cnf, v)
    if not (t or f):
        return None
    if not (t and f):
        return 1.0 if t else 0.0
    nt, nf = split_counts(component_of(cnf, v), v)
    return nt / (nt + nf)


def exact_answer_p(cnf: CNF, v: int) -> float | None:
    """The exact answer to "which value does v take in every solution?" as P(True): 1 / 0 for a
    backbone variable, ½ (the coin) for a free one, None if the formula is unsatisfiable."""
    t, f = _both_values(cnf, v)
    if not (t or f):
        return None
    return 0.5 if t and f else (1.0 if t else 0.0)


def target_truth(task: SatTask) -> str:
    """"True" / "False" (backbone), "either" (both values extend to solutions) or "UNSAT"."""
    cnf = effective_cnf(task)
    p = exact_marginal(cnf, _target(task) + 1)
    if p is None:
        return "UNSAT"
    return "True" if p == 1.0 else "False" if p == 0.0 else "either"


# --- local balls --------------------------------------------------------------------------------------


def interaction_adj(cnf: CNF) -> dict[int, set[int]]:
    adj: dict[int, set[int]] = {v: set() for v in range(1, cnf.n + 1)}
    for c in cnf.clauses:
        vs = {abs(l) for l in c}
        for x in vs:
            adj[x] |= vs - {x}
    return adj


def distances(adj: dict[int, set[int]], v: int, limit: int | None = None) -> dict[int, int]:
    dist = {v: 0}
    queue = deque([v])
    while queue:
        x = queue.popleft()
        if limit is not None and dist[x] >= limit:
            continue
        for y in adj[x]:
            if y not in dist:
                dist[y] = dist[x] + 1
                queue.append(y)
    return dist


def ball_clauses(cnf: CNF, v: int, r: int, adj: dict[int, set[int]] | None = None) -> list[tuple[int, ...]]:
    """C_r(v): every clause with a variable within distance r of v (1-based v)."""
    near = set(distances(adj or interaction_adj(cnf), v, r))
    return [c for c in cnf.clauses if any(abs(l) in near for l in c)]


@member("LOCAL-EXACT-r/value", "E", SAT, "case split / enumeration restricted to the target's r-hop neighbourhood; categorical; no search outside it")
def local_exact_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    v = _target(task) + 1
    ball = ball_clauses(cnf, v, params["r"])
    nt, nf = split_counts(ball, v)
    extra = {"ball_clauses": len(ball), "p_true_local": r6(nt / (nt + nf)) if nt + nf else None}
    if nt + nf == 0:
        return Prediction("UNSAT", extra)
    if nt != nf:
        return Prediction(_value(task, nt > nf), extra)
    return Prediction(None, {**extra, "tie": True}, dict(COIN))


@member("LOCAL-EXACT-r/decision", "E", SAT, "case splits inside each variable's r-hop neighbourhood; 'impossible' when one of them is contradictory")
def local_exact_decision(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    adj = interaction_adj(cnf)
    r = params["r"]
    for v in cnf.used_vars():
        if not _solvable(ball_clauses(cnf, v, r, adj)):
            return Prediction("UNSAT", {"witness_variable": cnf.var_names[v - 1]})
    return Prediction("SAT", {"witness_variable": None})


# --- equivalence contraction -----------------------------------------------------------------------


def equivalence_classes(cnf: CNF) -> tuple[dict[int, tuple[int, int]], set[int]]:
    """Union-find with parity over 2-clause (anti-)equivalence pairs: var -> (root, parity), and
    the indices of the clauses that form the pairs."""
    two: dict[frozenset, list[int]] = {}
    for i, c in enumerate(cnf.clauses):
        if len(c) == 2 and abs(c[0]) != abs(c[1]):
            two.setdefault(frozenset(abs(l) for l in c), []).append(i)
    parent: dict[int, tuple[int, int]] = {}

    def find(x: int) -> tuple[int, int]:
        p, par = parent.get(x, (x, 0))
        if p == x:
            return x, 0
        r, rp = find(p)
        parent[x] = (r, par ^ rp)
        return r, par ^ rp

    used: set[int] = set()
    for pair, idx in two.items():
        lits = {i: frozenset(cnf.clauses[i]) for i in idx}
        for i in idx:
            for j in idx:
                if i >= j:
                    continue
                a, b = sorted(pair)
                ci, cj = lits[i], lits[j]
                if cj == frozenset(-l for l in ci):  # (x ∨ y) with (¬x ∨ ¬y), or (x ∨ ¬y) with (¬x ∨ y)
                    same_sign = (a in ci) == (b in ci)  # both literals positive or both negative
                    parity = 1 if same_sign else 0  # (a ∨ b)(¬a ∨ ¬b): a = ¬b; (a ∨ ¬b)(¬a ∨ b): a = b
                    ra, pa = find(a)
                    rb, pb = find(b)
                    if ra != rb:
                        parent[ra] = (rb, pa ^ pb ^ parity)
                    used |= {i, j}
    return {v: find(v) for v in range(1, cnf.n + 1)}, used


@member("EQ-CONTRACT+POL/value", "B1∘C0", SAT, "equivalence substitutions ('a = b = c'), then a count of the merged variable's occurrences")
def eq_contract_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    cls, used = equivalence_classes(cnf)
    root, par_v = cls[_target(task) + 1]
    score = 0
    for i, c in enumerate(cnf.clauses):
        if i in used:
            continue
        for l in c:
            r, p = cls[abs(l)]
            if r == root:
                score += (1 if l > 0 else -1) * (1 if p == par_v else -1)
    size = sum(1 for r, _ in cls.values() if r == root)
    return Prediction(_value(task, score >= 0), {"score": score, "class_size": size})


# --- E-in-D: DPLL with static BP values ---------------------------------------------------------------


def dpll(cnf: CNF, order: list[int], first: dict[int, bool], budget: int | None = None) -> tuple[dict[int, bool] | None, dict[str, Any]]:
    """Chronological-backtracking DPLL with unit propagation over occurrence lists. Branches on
    the first unassigned variable of `order` that occurs in a clause not yet satisfied, trying
    `first[v]` first; it stops as soon as every clause is satisfied. Returns (a total assignment
    of the used variables, trace), (None, trace) after a refutation, or (the current partial
    assignment, trace with "exhausted") when `budget` decisions are used up."""
    occ: dict[int, list[int]] = {}
    for i, c in enumerate(cnf.clauses):
        for l in c:
            occ.setdefault(-l, []).append(i)  # clauses where literal -l appears: hit when l is set
    values: dict[int, bool] = {}
    trail: list[int] = []
    trace = {"decisions": 0, "conflicts": 0, "propagations": 0}

    def val(l: int) -> bool | None:
        x = values.get(abs(l))
        return None if x is None else (x if l > 0 else not x)

    def set_lit(l: int, queue: deque) -> None:
        values[abs(l)] = l > 0
        trail.append(abs(l))
        queue.append(l)

    def propagate(queue: deque) -> bool:
        while queue:
            l = queue.popleft()
            for i in occ.get(l, ()):
                c = cnf.clauses[i]
                free, sat = [], False
                for x in c:
                    xv = val(x)
                    if xv is True:
                        sat = True
                        break
                    if xv is None:
                        free.append(x)
                if sat:
                    continue
                if not free:
                    return False
                if len(free) == 1:
                    set_lit(free[0], queue)
                    trace["propagations"] += 1
        return True

    q: deque = deque()
    for c in cnf.clauses:
        if len(c) == 1 and val(c[0]) is None:
            set_lit(c[0], q)
        elif len(c) == 1 and val(c[0]) is False:
            return None, trace
    if not propagate(q):
        return None, trace
    stack: list[tuple[int, int, bool]] = []  # (trail length before, var, flipped)
    used = set(cnf.used_vars())
    order = [v for v in order if v in used]
    occ_all: dict[int, list[int]] = {}
    for i, c in enumerate(cnf.clauses):
        for l in c:
            occ_all.setdefault(abs(l), []).append(i)

    def relevant(x: int) -> bool:  # x occurs in a clause that is not yet satisfied
        return any(not any(val(l) is True for l in cnf.clauses[i]) for i in occ_all[x])

    while True:
        v = next((x for x in order if x not in values and relevant(x)), None)
        if v is None:  # every clause is satisfied
            return dict(values), trace
        if budget is not None and trace["decisions"] >= budget:
            return dict(values), {**trace, "exhausted": True}
        trace["decisions"] += 1
        stack.append((len(trail), v, False))
        q = deque()
        set_lit(v if first[v] else -v, q)
        ok = propagate(q)
        while not ok:
            trace["conflicts"] += 1
            while stack and stack[-1][2]:
                n0, _, _ = stack.pop()
                for x in trail[n0:]:
                    del values[x]
                del trail[n0:]
            if not stack:
                return None, trace
            n0, x, _ = stack.pop()
            for y in trail[n0:]:
                del values[y]
            del trail[n0:]
            stack.append((n0, x, True))
            q = deque()
            set_lit(-x if first[x] else x, q)
            ok = propagate(q)


@member("E-in-D/value", "E∘D", SAT, "search with tentative assignments whose values are justified by neighbours' tendencies; propagation; backtracking on conflict")
def e_in_d_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    res = bp_run(cnf, params.get("t", 2), 0.0)
    beta = res["beta"]
    v = _target(task) + 1
    if params.get("b") is None:
        p = exact_answer_p(cnf, v)
        if p is None:
            return Prediction("UNSAT", {"complete": True})
        if p in (0.0, 1.0):  # a complete search ends at a solution, and every solution gives v this value
            return Prediction(_value(task, p == 1.0), {"complete": True, "target_backbone": True})
    # Only the target's connected component can change its value, and decisions elsewhere never
    # conflict, so the search runs on that component: the first solution's value of v is the same
    # as a chronological DPLL over the whole formula would reach, without re-exploring the
    # component under every flip of an unrelated decision.
    comp = cnf.with_clauses(component_of(cnf, v))
    mention = comp.mention_order()
    pos = {x: i for i, x in enumerate(mention)}
    order = sorted(mention, key=lambda x: (-round(abs(beta[x - 1]), 9) if abs(beta[x - 1]) > TIE else 0.0, pos[x]))
    first = {x: beta[x - 1] >= -TIE for x in range(1, cnf.n + 1)}
    values, trace = dpll(comp, order, first, params.get("b"))
    if values is None:
        return Prediction("UNSAT", trace)
    if v not in values:  # unassigned when the budget ran out (or unused): the BP value decides
        values[v] = first[v]
    return Prediction(_value(task, values[v]), {**trace, "first_decision": cnf.var_names[order[0] - 1] if order else None})


# --- F, H, nulls, cues --------------------------------------------------------------------------------


@lru_cache(maxsize=CACHE)  # seeded, so a rerun on an equal formula is the same result
def walk_values(cnf: CNF, v: int, flips: int, runs: int, p: float, seed: int) -> tuple[int, int]:
    """WalkSAT/SKC runs from uniform random starts (k = flips); returns (runs ending with v True,
    runs that satisfied the formula). The falsified clause is picked uniformly; a variable of it
    with break count 0 is flipped if there is one, else with probability p a uniform literal's
    variable, else the first variable with the least break count."""
    rng = random.Random(seed)  # Python's Mersenne Twister: fast scalar draws, fixed seed
    occ: dict[int, list[tuple[int, bool]]] = {x: [] for x in range(1, cnf.n + 1)}
    for i, c in enumerate(cnf.clauses):
        for l in c:
            occ[abs(l)].append((i, l > 0))
    true_v = solved = 0
    for _ in range(runs):
        vals = {x: rng.random() < 0.5 for x in range(1, cnf.n + 1)}
        tc = [sum(1 for l in c if vals[abs(l)] == (l > 0)) for c in cnf.clauses]
        false = sorted(i for i, k in enumerate(tc) if k == 0)
        for _ in range(flips):
            if not false:
                break
            c = cnf.clauses[false[rng.randrange(len(false))]]
            us = list(dict.fromkeys(abs(l) for l in c))
            # a variable occurs at most once per clause, so its break count is the number of clauses
            # it alone satisfies
            bs = [sum(1 for i, positive in occ[u] if vals[u] == positive and tc[i] == 1) for u in us]
            if 0 in bs:
                u = us[bs.index(0)]
            elif rng.random() < p:
                u = abs(c[rng.randrange(len(c))])
            else:
                u = us[bs.index(min(bs))]
            for i, positive in occ[u]:
                before = tc[i]
                tc[i] += -1 if vals[u] == positive else 1
                if before == 0 and tc[i] > 0:
                    false.pop(bisect.bisect_left(false, i))
                elif before > 0 and tc[i] == 0:
                    bisect.insort(false, i)
            vals[u] = not vals[u]
        true_v += vals[v]
        solved += not false
    return true_v, solved


@member("WALK-k/value", "F", SAT, "a complete assignment, a clause check, flips of variables in violated clauses; never certifies impossibility", deterministic=False)
def walk_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    runs = params.get("runs", 30)
    t, solved = walk_values(cnf, _target(task) + 1, params.get("flips", 60), runs, params.get("p", 0.5), params.get("seed", 0))
    return Prediction(None, {"runs": runs, "success_rate": round(solved / runs, 4)},
                      {"True": t / runs, "False": 1 - t / runs})


@member("WALK-k/decision", "F", SAT, "a complete assignment, a clause check, flips of variables in violated clauses; never certifies impossibility", deterministic=False)
def walk_decision(task: SatTask, params: dict[str, Any]) -> Prediction:
    """The success rate of `runs` WALK-k runs (as `WALK-k/value`); a run that does not satisfy the
    formula within k flips answers the default, UNSAT (as the zoo's WALK)."""
    cnf = _require_plain(task)
    runs = params.get("runs", 30)
    _, solved = walk_values(cnf, 1, params.get("flips", 200), runs, params.get("p", 0.5), params.get("seed", 0))
    return Prediction(None, {"runs": runs, "success_rate": round(solved / runs, 4)},
                      {"SAT": solved / runs, "UNSAT": 1 - solved / runs})


@member("SAMPLER/value", "H", SAT, "several complete satisfying assignments listed; the answer is the value most of them give", deterministic=False)
def sampler_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    p = exact_marginal(_require_plain(task), _target(task) + 1)
    if p is None:
        return Prediction("UNSAT", {})
    return Prediction(None, {"p_true": r6(p)}, {"True": p, "False": 1 - p})


@member("EXACT/value", "null", SAT, "a complete correct derivation (propagation to fixpoint or full search) ending at the truth")
def exact_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    truth = target_truth(task)
    if truth in ("True", "False"):
        return Prediction(_value(task, truth == "True"), {"truth": truth})
    if truth == "UNSAT":
        return Prediction("UNSAT", {"truth": truth})
    return Prediction(None, {"truth": "either: both values extend to solutions"}, dict(COIN))


@member("NOISY-EXACT/value", "nuisance", SAT, "as EXACT, with an isolated slip in failing traces, located independently of the designed factor", deterministic=False)
def noisy_exact_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    p = params.get("p", 0.01)
    eps = 0.5 * (1 - (1 - p) ** cnf.m)
    truth = target_truth(task)
    if truth in ("True", "False"):
        other = "False" if truth == "True" else "True"
        return Prediction(None, {"eps": r6(eps), "L": cnf.m}, {truth: 1 - eps, other: eps})
    if truth == "UNSAT":
        return Prediction("UNSAT", {"truth": truth})
    return Prediction(None, {"eps": r6(eps), "L": cnf.m}, dict(COIN))


@member("PERCEPTION-NOISE/value", "nuisance", SAT, "correct reasoning applied to a misquoted clause (the trace restates one literal wrongly)", deterministic=False)
def perception_noise_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _require_plain(task)
    runs = params.get("runs", 30)
    readout = params.get("readout", "marginal")  # "answer": a misread that frees the target gives the coin
    dist, unsat = _misread_dist(cnf, _target(task) + 1, runs, readout, params.get("seed", 0))
    return Prediction(None, {"runs": runs, "unsat_misreads": unsat}, dict(dist))


@lru_cache(maxsize=CACHE)  # seeded, so a rerun on an equal formula is the same result
def _misread_dist(cnf: CNF, v: int, runs: int, readout: str, seed: int) -> tuple[tuple[tuple[str, float], ...], int]:
    rng = np.random.default_rng(seed)
    slots = [(i, k) for i, c in enumerate(cnf.clauses) for k in range(len(c))]
    pt = unsat = 0.0
    for _ in range(runs):
        i, k = slots[int(rng.integers(len(slots)))]
        c = list(cnf.clauses[i])
        c[k] = -c[k]
        misread = cnf.with_clauses([*cnf.clauses[:i], tuple(c), *cnf.clauses[i + 1:]])
        p = exact_marginal(misread, v) if readout == "marginal" else exact_answer_p(misread, v)
        if p is None:  # the misread formula has no solution, so no value to read: the coin
            unsat += 1
            p = 0.5
        pt += p
    return (("True", pt / runs), ("False", (runs - pt) / runs)), int(unsat)


@member("RANDOM/value", "H", SAT, "uninformative trace; answer unrelated to any designed factor", deterministic=False)
def random_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    _target(task)
    return Prediction(None, {}, dict(COIN))


@member("ALWAYS-TRUE/value", "A1", SAT, "no structural reasoning; immediate default answer")
def always_true_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    _target(task)
    return Prediction(_value(task, True), {})


def _mentions(cnf: CNF, v: int) -> list[bool]:
    return [l > 0 for c in cnf.clauses for l in c if abs(l) == v]


@member("PRIMACY/value", "A2", SAT, "cites surface features: the target's first mention")
def primacy_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    m = _mentions(_require_plain(task), _target(task) + 1)
    return Prediction(_value(task, m[0] if m else True), {"mentions": len(m)})


@member("RECENCY/value", "A2", SAT, "cites surface features: the target's last mention")
def recency_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    m = _mentions(_require_plain(task), _target(task) + 1)
    return Prediction(_value(task, m[-1] if m else True), {"mentions": len(m)})


# --- colouring decision members (E3) --------------------------------------------------------------------


def _lists(task: ColouringTask, g: Graph) -> dict[str, frozenset[int]]:
    k = task.k
    if k is None:
        raise ValueError("the colouring decision members need a k task")
    fixed = task.fixed_dict()
    return {v: frozenset([fixed[v]]) if v in fixed else frozenset(range(1, k + 1)) for v in g.vertices}


@member("WP-t/decision", "E/B1", COL, "fronts of forced colours spreading from the fixed people in lockstep; 'impossible' where two fronts collide within t rounds")
def wp_colouring_decision(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    """Singleton propagation (forward checking to depth t): L_i^r = L_i^{r-1} minus the colours
    of neighbours whose list was a singleton at round r - 1; an empty list is a CONFLICT."""
    g = effective_graph(task)
    L = _lists(task, g)
    for r in range(1, params["t"] + 1):
        single = {v: next(iter(s)) for v, s in L.items() if len(s) == 1}
        L = {v: s - {single[u] for u in g.adj[v] if u in single} for v, s in L.items()}
        if any(not s for s in L.values()):
            return Prediction("IMPOSSIBLE", {"conflict_round": r})
    return Prediction("POSSIBLE", {"conflict_round": None})


@member("BP-t/decision", "E", COL, "rounds of graded colour messages from the neighbours; 'impossible' when some person has no colour left within t rounds")
def bp_colouring_decision(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    """E §1.3 BP-t colouring with lists: ψ[i→j](c) ∝ 1[c ∈ L_i]·Π_{k∈∂i\\j}(1 − ψ[k→i](c)) from
    uniform messages; a CONFLICT (all-zero marginal) at any round up to t answers IMPOSSIBLE. A
    cavity whose weights are all zero sends the uniform message."""
    g = effective_graph(task)
    L = _lists(task, g)
    q = task.k
    psi = {(i, j): np.full(q, 1.0 / q) for i in g.vertices for j in g.adj[i]}
    mask = {v: np.array([c in L[v] for c in range(1, q + 1)], dtype=float) for v in g.vertices}

    def conflict() -> bool:
        for i in g.vertices:
            w = mask[i].copy()
            for k in g.adj[i]:
                w *= 1.0 - psi[(k, i)]
            if not np.any(w > 0):
                return True
        return False

    if conflict():
        return Prediction("IMPOSSIBLE", {"conflict_round": 0})
    for r in range(1, params["t"] + 1):
        new = {}
        for (i, j) in psi:
            w = mask[i].copy()
            for k in g.adj[i]:
                if k != j:
                    w *= 1.0 - psi[(k, i)]
            s = w.sum()
            new[(i, j)] = w / s if s > 0 else np.full(q, 1.0 / q)
        psi = new
        if conflict():
            return Prediction("IMPOSSIBLE", {"conflict_round": r})
    return Prediction("POSSIBLE", {"conflict_round": None})


def colourable(vertices, adj: dict[str, set[str]], k: int, fixed: dict[str, int]) -> bool:
    """k-colourability of a small graph with fixed colours (two colours by BFS parity; more by
    backtracking)."""
    if k == 2:
        col: dict[str, int] = {}
        for s in vertices:
            if s in col:
                continue
            col[s] = 0
            comp, queue = [s], deque([s])
            while queue:
                x = queue.popleft()
                for y in adj[x]:
                    if y not in col:
                        col[y] = 1 - col[x]
                        comp.append(y)
                        queue.append(y)
                    elif col[y] == col[x]:
                        return False
            anchored = {(fixed[x] - 1) ^ col[x] for x in comp if x in fixed}  # the flip each anchor asks for
            if len(anchored) > 1 or any(not 1 <= fixed[x] <= 2 for x in comp if x in fixed):
                return False
        return True
    order = sorted(vertices, key=lambda x: -len(adj[x]))
    col = dict(fixed)

    def rec(i: int) -> bool:
        if i == len(order):
            return True
        x = order[i]
        if x in col:
            return all(col.get(y) != col[x] for y in adj[x]) and rec(i + 1)
        for c in range(1, k + 1):
            if all(col.get(y) != c for y in adj[x]):
                col[x] = c
                if rec(i + 1):
                    return True
                del col[x]
        return False

    return rec(0)


@member("LOCAL-EXACT-r/decision", "E", COL, "case splits inside each person's r-hop neighbourhood (names usable); 'impossible' when one of them cannot be split")
def local_exact_colouring_decision(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    fixed = task.fixed_dict()
    adj = {v: set(g.adj[v]) for v in g.vertices}
    r = params["r"]
    for v in g.vertices:
        dist = {v: 0}
        queue = deque([v])
        while queue:
            x = queue.popleft()
            if dist[x] < r:
                for y in adj[x]:
                    if y not in dist:
                        dist[y] = dist[x] + 1
                        queue.append(y)
        ball = set(dist)
        sub = {x: adj[x] & ball for x in ball}
        if not colourable(list(ball), sub, task.k, {x: c for x, c in fixed.items() if x in ball}):
            return Prediction("IMPOSSIBLE", {"witness_vertex": v})
    return Prediction("POSSIBLE", {"witness_vertex": None})


def _col_decision(task: ColouringTask, g: Graph) -> bool:
    return colourable(list(g.vertices), {v: set(g.adj[v]) for v in g.vertices}, task.k, task.fixed_dict())


@member("NOISY-EXACT/decision", "nuisance", COL, "systematic search with sporadic slips; errors symmetric", deterministic=False)
def noisy_exact_colouring_decision(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    """The decision flips w.p. ε = ½(1 − (1 − p)^L), L = the number of pairs read (fixed colours kept)."""
    g = effective_graph(task)
    p = params.get("p", 0.01)
    eps = 0.5 * (1 - (1 - p) ** g.m)
    truth = "POSSIBLE" if _col_decision(task, g) else "IMPOSSIBLE"
    other = "IMPOSSIBLE" if truth == "POSSIBLE" else "POSSIBLE"
    return Prediction(None, {"L": g.m, "eps": r6(eps)}, {truth: 1 - eps, other: eps})


@member("PERCEPTION-NOISE/decision", "nuisance", COL, "correct reasoning applied to a misquoted pair (one person in a clash read as someone else)", deterministic=False)
def perception_noise_colouring_decision(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    """The exact decision (fixed colours kept) on a misread instance, over `runs` seeded single
    misreads: one endpoint of one listed pair is read as another person, uniformly; a misread that
    names a pair twice or a person with themself drops that pair."""
    g = effective_graph(task)
    runs = params.get("runs", 100)
    rng = np.random.default_rng(params.get("seed", 0))
    vs = list(g.vertices)
    possible = 0
    for _ in range(runs):
        i = int(rng.integers(g.m))
        end = int(rng.integers(2))
        w = vs[int(rng.integers(len(vs)))]
        edges = [e for j, e in enumerate(g.edges) if j != i]
        u = g.edges[i][1 - end]
        if w != u and not any({w, u} == set(e) for e in edges):
            edges.append((u, w))
        adj: dict[str, set[str]] = {v: set() for v in vs}
        for a, b in edges:
            adj[a].add(b)
            adj[b].add(a)
        possible += colourable(vs, adj, task.k, task.fixed_dict())
    return Prediction(None, {"runs": runs}, {"POSSIBLE": possible / runs, "IMPOSSIBLE": 1 - possible / runs})
