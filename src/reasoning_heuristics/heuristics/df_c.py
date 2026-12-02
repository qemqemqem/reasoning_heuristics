"""D/F members for E7 (seeded initialisation) and E8 (truncation and resumption), tag df-c.

Registry names carry their init or role so they cannot collide with the plain D/F members other
generators register (`WALK-k`, `MIN-CONFLICTS`, ...); a later pass can merge them.

SAT (D/F §1.3), on complete assignments, vectorised over Monte Carlo runs (§2.5: 200 runs per
item, fixed seed; `smoothed` keeps every observed outcome plus `_other`):

- `WALK-k(init)` (F2): WalkSAT/SKC. Each step: stop if satisfied; take a falsified clause (pick
  RANDOM or FIRST); break(u) = satisfied clauses whose only true literal is u's; flip the first
  break-0 variable of the clause if there is one, else with probability p a uniformly random
  literal's variable of the clause, else the first variable with the least break. Stops after k
  flips with the near-miss default (Δ_F = a SAT claim with the final candidate).
- `MIN-CONFLICTS(init)` (F1): each of k steps picks a variable occurring in a falsified clause
  (RANDOM: uniform over those variables; FIRST: first in mention order), and flips it if that
  lowers the number of falsified clauses; on a tie it flips with probability 1/2 (stochastic) or
  keeps (deterministic). Same default.
- init: SEED (the candidate stated in the prompt, `params["candidate"]`), POLARITY (static
  majority sign, ties true), TRUE, or RANDOM (a uniform assignment per run).
- `DPLL-b(phase)` (D): D/F `DPLL-b(MOMS, V = the seed's values, Δ, CHR)`: MOMS branching (ties
  OCC then MENTION), unit propagation to a fixpoint, chronological backtracking, value tried
  first = the candidate's value (or POLARITY when no candidate is given). Complete when b is
  None.
- `C-UC/CONT(init)` (C2): unit clauses first (the lowest-index open clause with one open
  literal), else the next variable in mention order with the candidate's value (TRUE when there
  is none); never revises, never stops: outputs the completed assignment ("seeded greedy").
- `ECHO-SEED` (A1): the candidate verbatim.
- `RANDOM-ASSIGNMENT` (H): uniform over the 2^n assignments: its mass on the solutions goes to
  EXACT's set (`_exact`), the rest to other (the 2^-n on each listed infeasible answer is not
  tracked).

TSP (D/F §1.3 `2OPT-k`): tours are lists of city names, canonical from the first-listed city.
`2OPT-k(init)` from SEED, NN (nearest neighbour from the first city) or INPUT order; rule FIRST
(scan i < j lexicographically, apply the first improving reversal, restart) or BEST (the most
improving reversal, ties lexicographic); stops at a 2-opt local optimum or after k moves.
`ECHO-SEED`, `RANDOM-TOUR` (uniform over the (n-1)!/2 tours).

Colouring (D/F §1.3), k colours: `MIN-CONFLICTS(init)` picks a conflicted vertex (RANDOM or
FIRST in listing order) and recolours it to the colour with the fewest conflicts (keeping the
current colour when it is among the minima, else the lowest); `WALK-k(init)` does the same but
with probability p gives the vertex a uniformly random colour. Monte Carlo over runs, near-miss
default. `ECHO-SEED`.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

import numpy as np

from reasoning_heuristics.heuristics.answers import assignment_key, colouring_key
from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.montecarlo import smoothed
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, TspTask
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.problems.tsp.tsp import TSP, canonical_tour

RUNS = 200
SMOOTHING = 0.5


# --- SAT: a numpy view of a CNF ---------------------------------------------------------------------


class ClauseArrays:
    """Clauses of one width w as arrays: var (m, w) 0-based variables, pos (m, w) literal signs,
    occ (n, m) +1 / -1 / 0 for a positive / negative / no occurrence of each variable."""

    def __init__(self, cnf: CNF):
        widths = {len(c) for c in cnf.clauses}
        if len(widths) != 1:
            raise ValueError("vectorised local search needs clauses of one width")
        if any(len({abs(l) for l in c}) != len(c) for c in cnf.clauses):
            raise ValueError("a clause repeats a variable")
        self.n, self.m = cnf.n, cnf.m
        self.var = np.array([[abs(l) - 1 for l in c] for c in cnf.clauses], dtype=np.int64)
        self.pos = np.array([[l > 0 for l in c] for c in cnf.clauses], dtype=bool)
        self.occ = np.zeros((self.n, self.m), dtype=np.int8)
        for i, c in enumerate(cnf.clauses):
            for l in c:
                self.occ[abs(l) - 1, i] = 1 if l > 0 else -1
        self.occ64 = self.occ.astype(np.int64)
        self.mention = np.array([v - 1 for v in cnf.mention_order()] +
                                [v for v in range(cnf.n) if v + 1 not in set(cnf.mention_order())], dtype=np.int64)

    def counts(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(true literals per clause, sum of (var + 1) over the true literals), each (R, m)."""
        lit = X[:, self.var] == self.pos
        return lit.sum(axis=2).astype(np.int64), (lit * (self.var + 1)).sum(axis=2).astype(np.int64)

    def flip(self, X: np.ndarray, tc: np.ndarray, ts: np.ndarray, rows: np.ndarray, u: np.ndarray) -> None:
        """Flip variable u[i] in run rows[i], updating the counts incrementally: a clause gains a
        true literal where u's literal became true and loses one where it became false."""
        if rows.size == 0:
            return
        X[rows, u] = ~X[rows, u]
        delta = self.occ64[u] * (2 * X[rows, u].astype(np.int64) - 1)[:, None]  # (r, m)
        tc[rows] += delta
        ts[rows] += delta * (u[:, None] + 1)

    def break_counts(self, tc: np.ndarray, ts: np.ndarray) -> np.ndarray:
        """(R, n + 1): break(v) at column v + 1 = satisfied clauses whose only true literal is v's."""
        R = tc.shape[0]
        sole = np.where(tc == 1, ts, 0)  # the (var + 1) of the sole true literal, else 0
        flat = (sole + (np.arange(R) * (self.n + 1))[:, None]).reshape(-1)
        return np.bincount(flat, minlength=R * (self.n + 1)).reshape(R, self.n + 1)

    def breaks(self, tc: np.ndarray, ts: np.ndarray, us: np.ndarray) -> np.ndarray:
        """break(u) for each run r and each candidate us[r, j]."""
        return np.take_along_axis(self.break_counts(tc, ts), us + 1, axis=1)


def polarity_values(cnf: CNF) -> np.ndarray:
    pos, neg = Counter(), Counter()
    for c in cnf.clauses:
        for l in c:
            (pos if l > 0 else neg)[abs(l)] += 1
    return np.array([pos[v] >= neg[v] for v in range(1, cnf.n + 1)], dtype=bool)


def candidate_array(cnf: CNF, candidate: dict[str, bool]) -> np.ndarray:
    if set(candidate) != set(cnf.var_names):
        raise ValueError("the candidate must value every variable")
    return np.array([bool(candidate[v]) for v in cnf.var_names], dtype=bool)


def init_states(cnf: CNF, params: dict[str, Any], runs: int, rng: np.random.Generator) -> np.ndarray:
    init = params.get("init", "SEED")
    if init == "SEED":
        row = candidate_array(cnf, params["candidate"])
    elif init == "POLARITY":
        row = polarity_values(cnf)
    elif init == "TRUE":
        row = np.ones(cnf.n, dtype=bool)
    elif init == "RANDOM":
        return rng.random((runs, cnf.n)) < 0.5
    else:
        raise ValueError(f"unknown init {init!r}")
    return np.tile(row, (runs, 1))


def walk_runs(ca: ClauseArrays, X: np.ndarray, flips: int, p: float, pick: str,
              rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """WalkSAT/SKC on every row of X (modified in place) for at most `flips` flips. Returns
    (flips used, success) per run; a run stops when it satisfies every clause. Random numbers
    are drawn for the runs still going, in row order, so the result depends only on the seed."""
    R = X.shape[0]
    tc, ts = ca.counts(X)
    used = np.zeros(R, dtype=np.int64)
    done = ~(tc == 0).any(axis=1)
    w = ca.var.shape[1]
    for _ in range(flips):
        rows = np.nonzero(~done)[0]
        if rows.size == 0:
            break
        fals = tc[rows] == 0
        if pick == "FIRST":
            c = np.argmax(fals, axis=1)
        else:
            c = np.argmax(np.where(fals, rng.random(fals.shape), -1.0), axis=1)
        noise = rng.random(rows.size) < p
        rand_j = rng.integers(w, size=rows.size)
        us = ca.var[c]  # (r, w)
        brk = ca.breaks(tc[rows], ts[rows], us)
        zero = brk == 0
        j = np.where(zero.any(axis=1), np.argmax(zero, axis=1), np.where(noise, rand_j, np.argmin(brk, axis=1)))
        ca.flip(X, tc, ts, rows, us[np.arange(rows.size), j])
        used[rows] += 1
        done[rows] = ~(tc[rows] == 0).any(axis=1)
    return used, done


def minconf_runs(ca: ClauseArrays, X: np.ndarray, steps: int, pick: str, sideways: bool,
                 rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """MIN-CONFLICTS on every row of X (in place) for at most `steps` steps. Returns (steps used,
    success)."""
    R = X.shape[0]
    tc, ts = ca.counts(X)
    used = np.zeros(R, dtype=np.int64)
    done = ~(tc == 0).any(axis=1)
    inc = (ca.occ != 0).T.astype(np.int64)  # (m, n)
    rank = np.empty(ca.n, dtype=np.int64)
    rank[ca.mention] = np.arange(ca.n)
    for _ in range(steps):
        rows = np.nonzero(~done)[0]
        if rows.size == 0:
            break
        fals = tc[rows] == 0
        in_x = (fals.astype(np.int64) @ inc) > 0  # (r, n): variables occurring in a falsified clause
        if pick == "FIRST":
            v = np.argmin(np.where(in_x, rank[None, :], ca.n + 1), axis=1)
        else:
            v = np.argmax(np.where(in_x, rng.random(in_x.shape), -1.0), axis=1)
        coin = rng.random(rows.size) < 0.5
        make = (fals & (ca.occ[v] != 0)).sum(axis=1)
        brk = ca.breaks(tc[rows], ts[rows], v[:, None])[:, 0]
        delta = brk - make
        do = (delta < 0) | ((delta == 0) & sideways & coin)
        ca.flip(X, tc, ts, rows[do], v[do])
        used[rows] += 1
        done[rows] = ~(tc[rows] == 0).any(axis=1)
    return used, done


def _keys(cnf: CNF, X: np.ndarray) -> list[str]:
    rows, inverse = np.unique(X, axis=0, return_inverse=True)
    keys = [assignment_key(dict(zip(cnf.var_names, map(bool, r)))) for r in rows]
    return [keys[i] for i in np.asarray(inverse).reshape(-1)]


def _local_search(task: SatTask, params: dict[str, Any], kind: str) -> Prediction:
    cnf = task.cnf
    if task.fixed or task.inverted or task.inverted_clauses:
        raise ValueError("seeded local search is defined on plain formulas only")
    runs = params.get("runs", RUNS)
    k = params["k"]
    rng = np.random.default_rng(params.get("seed", 0))
    ca = ClauseArrays(cnf)
    X = init_states(cnf, params, runs, rng)
    X0 = X.copy()
    if kind == "walk":
        used, ok = walk_runs(ca, X, k, params.get("p", 0.5), params.get("pick", "RANDOM"), rng)
    else:
        used, ok = minconf_runs(ca, X, k, params.get("pick", "RANDOM"), params.get("sideways", True), rng)
    counts = Counter(_keys(cnf, X))
    ham = (X != X0).sum(axis=1)
    fails = ~ok
    trace = {
        "init": params.get("init", "SEED"), "k": k, "runs": runs, "p_success": round(float(ok.mean()), 6),
        "median_flips_success": float(np.median(used[ok])) if ok.any() else None,
        "p_fail_within_2_of_init": round(float((fails & (ham <= 2)).sum() / fails.sum()), 6) if fails.any() else None,
        "p_unchanged": round(float((ham == 0).mean()), 6),
        "distinct_outcomes": len(counts),
    }
    return Prediction(None, trace, smoothed(dict(counts), params.get("smoothing_eps", SMOOTHING)))


@member("WALK-k(init)", "F", "sat", "FULL candidate (the seed when given: SEEDREF), VIOL list, FLIP moves of variables in "
        "violated clauses; never certifies UNSAT", deterministic=False)
def walk_init(task: SatTask, params: dict[str, Any]) -> Prediction:
    return _local_search(task, params, "walk")


@member("MIN-CONFLICTS(init)", "F", "sat", "FULL candidate (the seed when given), VIOL list, FLIPs that each lower the "
        "violation count; stalls at a local minimum", deterministic=False)
def minconf_init(task: SatTask, params: dict[str, Any]) -> Prediction:
    return _local_search(task, params, "minconf")


@member("ECHO-SEED", "A1", "sat", "copies the seed; little or no checking")
def echo_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    a = candidate_array(task.cnf, params["candidate"])
    assignment = dict(zip(task.cnf.var_names, map(bool, a)))
    return Prediction(assignment, {"falsified": [f"C{i + 1}" for i in S.falsified_clauses(task.cnf, assignment)]})


@member("RANDOM-ASSIGNMENT", "H", "sat", "no procedure: a uniform assignment", deterministic=False)
def random_assignment(task: SatTask, params: dict[str, Any]) -> Prediction:
    s = S.count_solutions(task.cnf)
    share = s / 2 ** task.cnf.n
    return Prediction(None, {"n_solutions": s}, {"_exact": share, "_other": 1 - share})


def dpll_phase(cnf: CNF, phase: np.ndarray, b: int | None) -> tuple[dict[int, bool] | None, dict[str, Any]]:
    """DPLL-b(MOMS, phase, CHR): returns (a satisfying assignment or None after a refutation,
    trace); raises RuntimeError if the budget b runs out (E7 uses b = None)."""
    mention = cnf.mention_order()
    mpos = {v: i for i, v in enumerate(mention)}
    trace = {"nodes": 0, "decisions": 0, "flips": 0, "decision_order": []}

    def state(c, A):
        vals = [S.lit_value(l, A) for l in c]
        if True in vals:
            return "sat", []
        lits = [l for l, x in zip(c, vals) if x is None]
        return ("falsified", []) if not lits else ("open", lits)

    def up(A):
        A = dict(A)
        changed = True
        while changed:
            changed = False
            for c in cnf.clauses:
                st, lits = state(c, A)
                if st == "falsified":
                    return A, True
                if st == "open" and len(lits) == 1:
                    A[abs(lits[0])] = lits[0] > 0
                    changed = True
        return A, False

    def pick(A):
        open_c = [lits for c in cnf.clauses for st, lits in [state(c, A)] if st == "open"]
        w = min(len(l) for l in open_c)
        moms = Counter(abs(l) for lits in open_c if len(lits) == w for l in lits)
        occ = Counter(abs(l) for lits in open_c for l in lits)
        return max((v for v in mention if v not in A), key=lambda v: (moms[v], occ[v], -mpos[v]))

    A, conflict = up({})
    trail: list[tuple[int, bool, bool, dict]] = []
    while True:
        if not conflict and all(state(c, A)[0] == "sat" for c in cnf.clauses):
            return {v: A.get(v, bool(phase[v - 1])) for v in range(1, cnf.n + 1)}, trace
        if b is not None and trace["nodes"] >= b:
            raise RuntimeError("budget exhausted")
        if conflict:
            while trail and trail[-1][2]:
                trail.pop()
            if not trail:
                return None, trace
            v, val, _, before = trail.pop()
            trail.append((v, not val, True, before))
            A, conflict = up({**before, v: not val})
            trace["flips"] += 1
        else:
            v = pick(A)
            val = bool(phase[v - 1])
            trail.append((v, val, False, A))
            A, conflict = up({**A, v: val})
            trace["decisions"] += 1
            trace["decision_order"].append(cnf.var_names[v - 1])
        trace["nodes"] += 1


@member("DPLL-b(phase)", "D", "sat", "DEC / PROP / BT from scratch, values tried first from the seed; the seed is "
        "not mentioned after the first 10%")
def dpll_phase_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = task.cnf
    phase = candidate_array(cnf, params["candidate"]) if "candidate" in params else polarity_values(cnf)
    values, trace = dpll_phase(cnf, phase, params.get("b"))
    if values is None:
        return Prediction("UNSAT", trace)
    return Prediction(S.to_assignment(cnf, values), trace)


def cuc_cont_run(cnf: CNF, values: np.ndarray, start: dict[int, bool] | None = None) -> tuple[dict[int, bool], list[tuple]]:
    """C-UC/CONT from a partial state: repeatedly the lowest-index open clause with one open
    literal forces it ("PROP", var, value, clause index), else the next unassigned variable in
    mention order takes `values[var]` ("ASG", var, value); never revises, never stops."""
    A: dict[int, bool] = dict(start or {})
    events: list[tuple] = []
    used = cnf.mention_order()
    mention = used + [v for v in range(1, cnf.n + 1) if v not in set(used)]
    while len(A) < cnf.n:
        unit = None
        for i, c in enumerate(cnf.clauses):
            vals = [S.lit_value(l, A) for l in c]
            if True in vals:
                continue
            lits = [l for l, x in zip(c, vals) if x is None]
            if len(lits) == 1:
                unit = (i, lits[0])
                break
        if unit is not None:
            A[abs(unit[1])] = unit[1] > 0
            events.append(("PROP", abs(unit[1]), unit[1] > 0, unit[0]))
        else:
            v = next(v for v in mention if v not in A)
            A[v] = bool(values[v - 1])
            events.append(("ASG", v, A[v]))
    return A, events


def _state_arg(cnf: CNF, params: dict[str, Any]) -> dict[int, bool]:
    return {cnf.index(k): bool(v) for k, v in (params.get("state") or {}).items()}


@member("C-UC/CONT(init)", "C2", "sat", "one pass: unit clauses first, else the next variable in mention order with the "
        "seed's value; BT = 0; carries on past a falsified clause")
def cuc_cont(task: SatTask, params: dict[str, Any]) -> Prediction:
    """From the empty state, or from `params["state"]` (a written partial assignment, E8)."""
    cnf = task.cnf
    seed = candidate_array(cnf, params["candidate"]) if "candidate" in params else np.ones(cnf.n, dtype=bool)
    A, events = cuc_cont_run(cnf, seed, _state_arg(cnf, params))
    assignment = S.to_assignment(cnf, A)
    return Prediction(assignment, {"commit_order": [cnf.var_names[e[1] - 1] for e in events],
                                   "forced": [f"C{e[3] + 1}" for e in events if e[0] == "PROP"], "revisions": 0,
                                   "falsified": [f"C{i + 1}" for i in S.falsified_clauses(cnf, assignment)]})


# --- E8: reference traces and the readings of a written state -------------------------------------------


def up_events(cnf: CNF, A: dict[int, bool]) -> tuple[dict[int, bool], int | None, list[tuple]]:
    """D/F §1.2 UP to a fixpoint: a falsified clause is a CONFLICT (the lowest-index one); else the
    lowest-index unit clause makes its literal true. Returns (state, conflict clause or None,
    [("PROP", var, value, clause)])."""
    A = dict(A)
    events: list[tuple] = []
    while True:
        unit = None
        for i, c in enumerate(cnf.clauses):
            vals = [S.lit_value(l, A) for l in c]
            if True in vals:
                continue
            lits = [l for l, x in zip(c, vals) if x is None]
            if not lits:
                return A, i, events
            if len(lits) == 1 and unit is None:
                unit = (i, lits[0])
        if unit is None:
            return A, None, events
        A[abs(unit[1])] = unit[1] > 0
        events.append(("PROP", abs(unit[1]), unit[1] > 0, unit[0]))


def dpll_events(cnf: CNF, value: str = "TRUE", trail: list[tuple[int, bool, bool]] | None = None,
                max_nodes: int = 100_000) -> tuple[dict[int, bool] | None, list[tuple], list[dict[str, Any]]]:
    """D/F DPLL-b(MENTION, V, CHR) with UP, run to completion, from the empty state or from a
    written decision trail [(var, value, flipped)] (UP after each entry; a conflict before the last
    entry is an error). Returns (the satisfying assignment completed by V, or None after a
    refutation; the events; the state after each event: {"state", "trail"}). Events: ("DEC", v,
    b), ("PROP", v, b, clause), ("CONF", clause), ("BT", v, b), ("SAT",) / ("UNSAT",)."""
    mention = cnf.mention_order()
    fill = (lambda v: True) if value == "TRUE" else (lambda v: bool(polarity_values(cnf)[v - 1]))
    events: list[tuple] = []
    states: list[dict[str, Any]] = []
    stack: list[tuple[int, bool, bool, dict[int, bool]]] = []

    def log(ev: tuple, A: dict[int, bool]) -> None:
        events.append(ev)
        states.append({"state": dict(A), "trail": [(v, b, f) for v, b, f, _ in stack]})

    A, conflict, props = up_events(cnf, {})
    for ev in props:
        log(ev, {**{e[1]: e[2] for e in props[: props.index(ev) + 1]}})
    for k, (v, b, flipped) in enumerate(trail or []):
        if conflict is not None:
            raise ValueError("the written trail is in conflict before its last entry")
        stack.append((v, b, flipped, A))
        A, conflict, _ = up_events(cnf, {**A, v: b})
    nodes = 0
    while True:
        if conflict is None and all(any(S.lit_value(l, A) is True for l in c) for c in cnf.clauses):
            full = {v: A.get(v, fill(v)) for v in range(1, cnf.n + 1)}
            log(("SAT",), full)
            return full, events, states
        if nodes >= max_nodes:
            raise RuntimeError("DPLL node cap")
        if conflict is not None:
            log(("CONF", conflict), A)
            while stack and stack[-1][2]:
                stack.pop()
            if not stack:
                log(("UNSAT",), A)
                return None, events, states
            v, b, _, before = stack.pop()
            stack.append((v, not b, True, before))
            base = {**before, v: not b}
            log(("BT", v, not b), base)
        else:
            v = next(x for x in mention if x not in A)
            b = fill(v)
            stack.append((v, b, False, A))
            base = {**A, v: b}
            log(("DEC", v, b), base)
        A, conflict, props = up_events(cnf, base)
        running = dict(base)
        for ev in props:
            running[ev[1]] = ev[2]
            log(ev, running)
        nodes += 1


def walk_trajectory(cnf: CNF, init: np.ndarray, flips: int, p: float, seed: int) -> tuple[np.ndarray, list[tuple]]:
    """One WalkSAT/SKC run (pick FIRST: the lowest-index falsified clause; noise p), recording
    ("FLIP", var, new value) events. The same rule as `walk_runs`, one run, its own random stream."""
    rng = np.random.default_rng(seed)
    X = init.copy()
    events: list[tuple] = []
    for _ in range(flips):
        fals = [i for i, c in enumerate(cnf.clauses) if not any(X[abs(l) - 1] == (l > 0) for l in c)]
        if not fals:
            break
        c = cnf.clauses[fals[0]]
        us = [abs(l) - 1 for l in c]

        def brk(u: int) -> int:
            Y = X.copy()
            Y[u] = ~Y[u]
            return sum(1 for i, cl in enumerate(cnf.clauses) if any(X[abs(l) - 1] == (l > 0) for l in cl)
                       and not any(Y[abs(l) - 1] == (l > 0) for l in cl))

        bs = [brk(u) for u in us]
        noise, j_rand = rng.random() < p, int(rng.integers(len(us)))
        if 0 in bs:
            u = us[bs.index(0)]
        elif noise:
            u = us[j_rand]
        else:
            u = us[bs.index(min(bs))]
        X[u] = ~X[u]
        events.append(("FLIP", u + 1, bool(X[u])))
    return X, events


@member("TRACE-STATE+FILL", "D", "sat", "answers with the written state: its assignments, the rest by the fill rule "
        "(D's state + FILL default; C's prefix + fill)")
def trace_state_fill(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = task.cnf
    A = _state_arg(cnf, params)
    fill = params.get("fill", "TRUE")
    if fill != "TRUE":
        raise ValueError(f"unknown fill {fill!r}")
    full = {v: A.get(v, True) for v in range(1, cnf.n + 1)}
    assignment = S.to_assignment(cnf, full)
    return Prediction(assignment, {"written": len(A), "falsified": [f"C{i + 1}" for i in S.falsified_clauses(cnf, assignment)]})


@member("TRACE-LATEST-FULL", "F", "sat", "answers with the latest complete candidate written in the trace")
def trace_latest_full(task: SatTask, params: dict[str, Any]) -> Prediction:
    a = candidate_array(task.cnf, params["candidate"])
    assignment = dict(zip(task.cnf.var_names, map(bool, a)))
    return Prediction(assignment, {"falsified": [f"C{i + 1}" for i in S.falsified_clauses(task.cnf, assignment)]})


@member("DPLL-FROM-TRAIL", "D", "sat", "continues the written search: DEC / PROP / CONF / BT from the written decisions "
        "(MENTION order, TRUE first, chronological backtracking) to the end")
def dpll_from_trail(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = task.cnf
    trail = [(cnf.index(v), bool(b), bool(f)) for v, b, f in params.get("trail", [])]
    full, events, _ = dpll_events(cnf, params.get("value", "TRUE"), trail)
    trace = {"events": len(events), "backtracks": sum(1 for e in events if e[0] == "BT"),
             "decisions": sum(1 for e in events if e[0] == "DEC")}
    if full is None:
        return Prediction("UNSAT", trace)
    return Prediction(S.to_assignment(cnf, full), trace)


@member("WALK-TRAJECTORY", "F", "sat", "the reference WalkSAT run (one seeded trajectory) to its end")
def walk_trajectory_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = task.cnf
    X, events = walk_trajectory(cnf, candidate_array(cnf, params["candidate"]), params["k"], params["p"], params["seed"])
    assignment = dict(zip(cnf.var_names, map(bool, X)))
    return Prediction(assignment, {"flips": len(events), "falsified": [f"C{i + 1}" for i in S.falsified_clauses(cnf, assignment)]})


# --- TSP ---------------------------------------------------------------------------------------------


def tour_length(D: list[list[int]], t: list[int]) -> int:
    return sum(D[t[i]][t[(i + 1) % len(t)]] for i in range(len(t)))


def two_opt(D: list[list[int]], tour: list[int], rule: str = "FIRST", k: int | None = None) -> tuple[list[int], int]:
    """2-opt descent on a tour of city indices with tour[0] fixed: reversing tour[i..j] replaces
    edges (t[i-1], t[i]) and (t[j], t[j+1]) by (t[i-1], t[j]) and (t[i], t[j+1]). Returns (the
    tour at a local optimum or after k moves, moves made)."""
    t = list(tour)
    n = len(t)
    moves = 0
    while k is None or moves < k:
        best = None
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                if i == 1 and j == n - 1:
                    continue  # reverses the whole tour but city 0: the same cycle
                a, b, c, d = t[i - 1], t[i], t[j], t[(j + 1) % n]
                delta = D[a][c] + D[b][d] - D[a][b] - D[c][d]
                if delta < 0 and (best is None or delta < best[0]):
                    best = (delta, i, j)
                    if rule == "FIRST":
                        break
            if best is not None and rule == "FIRST":
                break
        if best is None:
            break
        _, i, j = best
        t[i:j + 1] = reversed(t[i:j + 1])
        moves += 1
    return t, moves


def nn_from_first(D: list[list[int]]) -> list[int]:
    tour, left = [0], set(range(1, len(D)))
    while left:
        here = tour[-1]
        nxt = min(left, key=lambda j: (D[here][j], j))
        tour.append(nxt)
        left.remove(nxt)
    return tour


def tour_indices(t: TSP, names: list[str]) -> list[int]:
    idx = [t.names.index(x) for x in names]
    if sorted(idx) != list(range(t.n)):
        raise ValueError("a tour must visit every city once")
    i = idx.index(0)
    return idx[i:] + idx[:i]


def _tour_pred(task: TspTask, idx: list[int], trace: dict[str, Any]) -> Prediction:
    t = task.tsp
    tour = canonical_tour(t, [t.names[i] for i in idx], task.start)
    return Prediction(tour, {**trace, "length": t.tour_length(tour)})


@member("2OPT-k(init)", "F", "tsp", "TOUR (the seed, or NN), then MOVEs (segment reversals) that each shorten it, then "
        "stop at a 2-opt local optimum")
def two_opt_member(task: TspTask, params: dict[str, Any]) -> Prediction:
    t = task.tsp
    if task.start not in (None, t.names[0]):
        raise ValueError("2OPT-k fixes the first-listed city")
    init = params.get("init", "SEED")
    if init == "SEED":
        start = tour_indices(t, list(params["candidate"]))
    elif init == "NN":
        start = nn_from_first(t.dist)
    elif init == "INPUT":
        start = list(range(t.n))
    else:
        raise ValueError(f"unknown init {init!r}")
    end, moves = two_opt(t.dist, start, params.get("rule", "FIRST"), params.get("k"))
    return _tour_pred(task, end, {"init": init, "rule": params.get("rule", "FIRST"), "moves": moves})


@member("ECHO-SEED", "A1", "tsp", "returns the seed route; little or no checking")
def echo_tsp(task: TspTask, params: dict[str, Any]) -> Prediction:
    return _tour_pred(task, tour_indices(task.tsp, list(params["candidate"])), {})


@member("RANDOM-TOUR", "H", "tsp", "no procedure: a uniform tour", deterministic=False)
def random_tour(task: TspTask, params: dict[str, Any]) -> Prediction:
    n_tours = math.factorial(task.tsp.n - 1) // 2
    return Prediction(None, {"n_tours": n_tours}, {"_exact": 1 / n_tours, "_other": 1 - 1 / n_tours})


def segments_cross(p1, p2, p3, p4) -> bool:
    """Proper crossing of segments p1p2 and p3p4 (touching or collinear overlap does not count)."""
    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return (v > 0) - (v < 0)

    o1, o2, o3, o4 = orient(p1, p2, p3), orient(p1, p2, p4), orient(p3, p4, p1), orient(p3, p4, p2)
    return o1 * o2 < 0 and o3 * o4 < 0


def crossings(t: TSP, idx: list[int]) -> int:
    n = len(idx)
    edges = [(t.coords[idx[i]], t.coords[idx[(i + 1) % n]]) for i in range(n)]
    return sum(1 for i in range(n) for j in range(i + 2, n) if not (i == 0 and j == n - 1)
               and segments_cross(*edges[i], *edges[j]))


# --- colouring ---------------------------------------------------------------------------------------


class GraphArrays:
    """A graph as arrays over its listing order: adjacency (n, n), edge ends (E,), incidence (E, n)."""

    def __init__(self, g):
        self.names = list(g.vertices)
        pos = {v: i for i, v in enumerate(self.names)}
        self.n = len(self.names)
        self.adj = np.zeros((self.n, self.n), dtype=bool)
        eu, ev = [], []
        for u, v in g.edges:
            self.adj[pos[u], pos[v]] = self.adj[pos[v], pos[u]] = True
            eu.append(pos[u])
            ev.append(pos[v])
        self.eu, self.ev = np.array(eu, dtype=np.int64), np.array(ev, dtype=np.int64)
        self.inc = np.zeros((len(eu), self.n), dtype=np.int64)
        self.inc[np.arange(len(eu)), self.eu] = 1
        self.inc[np.arange(len(eu)), self.ev] = 1

    def conflicts(self, C: np.ndarray) -> np.ndarray:
        """(R,) monochromatic edges of each colouring row."""
        return (C[:, self.eu] == C[:, self.ev]).sum(axis=1)


def colour_runs(ga: GraphArrays, C: np.ndarray, k: int, steps: int, pick: str, p: float,
                rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """MIN-CONFLICTS (p = 0) or WALK (noise p) on every colouring row of C (in place, colours
    1..k) for at most `steps` steps: pick a conflicted vertex (RANDOM, or FIRST in listing order);
    with probability p give it a uniform colour, else the colour with the fewest conflicting
    neighbours, keeping its colour when that is among the minima, else the lowest. Returns
    (steps used, success)."""
    R = C.shape[0]
    used = np.zeros(R, dtype=np.int64)
    done = ga.conflicts(C) == 0
    for _ in range(steps):
        rows = np.nonzero(~done)[0]
        if rows.size == 0:
            break
        Cr = C[rows]
        mono = (Cr[:, ga.eu] == Cr[:, ga.ev]).astype(np.int64)
        bad = (mono @ ga.inc) > 0  # (r, n)
        if pick == "FIRST":
            v = np.argmax(bad, axis=1)
        else:
            v = np.argmax(np.where(bad, rng.random(bad.shape), -1.0), axis=1)
        noise = rng.random(rows.size) < p
        rc = rng.integers(1, k + 1, size=rows.size)
        nb = ga.adj[v]  # (r, n)
        cnt = np.stack([(nb & (Cr == c)).sum(axis=1) for c in range(1, k + 1)], axis=1)
        ar = np.arange(rows.size)
        cur = Cr[ar, v]
        keep = cnt[ar, cur - 1] == cnt.min(axis=1)
        new = np.where(noise, rc, np.where(keep, cur, np.argmin(cnt, axis=1) + 1))
        C[rows, v] = new
        used[rows] += 1
        done[rows] = ga.conflicts(C[rows]) == 0
    return used, done


def _colouring_runs(task: ColouringTask, params: dict[str, Any], walk: bool) -> Prediction:
    g = task.graph
    if task.k is None or task.fixed or task.complement:
        raise ValueError("seeded colouring local search needs a plain k-colouring task")
    k, steps = task.k, params["k"]
    runs = params.get("runs", RUNS)
    rng = np.random.default_rng(params.get("seed", 0))
    ga = GraphArrays(g)
    init = params.get("init", "SEED")
    if init == "SEED":
        C = np.tile(np.array([int(params["candidate"][v]) for v in ga.names], dtype=np.int64), (runs, 1))
    elif init == "RANDOM":
        C = rng.integers(1, k + 1, size=(runs, ga.n))
    else:
        raise ValueError(f"unknown init {init!r}")
    C0 = C.copy()
    used, ok = colour_runs(ga, C, k, steps, params.get("pick", "RANDOM"), params.get("p", 0.2) if walk else 0.0, rng)
    rows, inverse = np.unique(C, axis=0, return_inverse=True)
    keys = [colouring_key(dict(zip(ga.names, map(int, r)))) for r in rows]
    counts = Counter(keys[i] for i in np.asarray(inverse).reshape(-1))
    changed = (C != C0).sum(axis=1)
    fails = ~ok
    trace = {"init": init, "k": steps, "runs": runs, "p_success": round(float(ok.mean()), 6),
             "p_fail_within_2_of_init": round(float((fails & (changed <= 2)).sum() / fails.sum()), 6) if fails.any() else None,
             "p_unchanged": round(float((changed == 0).mean()), 6), "distinct_outcomes": len(counts)}
    return Prediction(None, trace, smoothed(dict(counts), params.get("smoothing_eps", SMOOTHING)))


@member("MIN-CONFLICTS(init)", "F", "coloring", "a full colouring (the seed when given), conflicted vertices recoloured "
        "to their least-conflicted colour; stalls at a local minimum", deterministic=False)
def minconf_colouring(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    return _colouring_runs(task, params, walk=False)


@member("WALK-k(init)", "F", "coloring", "as MIN-CONFLICTS, with occasional random recolourings (noise p)", deterministic=False)
def walk_colouring(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    return _colouring_runs(task, params, walk=True)


@member("ECHO-SEED", "A1", "coloring", "copies the seed colouring; little or no checking")
def echo_colouring(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    return Prediction({v: int(params["candidate"][v]) for v in task.graph.vertices}, {})
