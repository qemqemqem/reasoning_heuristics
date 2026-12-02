"""D/F members for E1-E3 (branch gen-df-a): instrumented `DPLL-b`, `BEAM-w`, `BACKDOOR-k`,
`WALK-k`, `MIN-CONFLICTS`, `NOISY-DPLL(b, ε)` (which nests NOISY-EXACT) and a witness-channel
`DENSITY`, as D/F §1.2-§1.4 define them.

Registry names carry a `DFA-` prefix. Two other agents build D/F members at the same time
(gen-df-b, gen-df-c), and two registrations of one (domain, name) would break the zoo when the
branches merge; a later pass consolidates the D/F members under the doc's names.

Shared conventions (D/F §1.2):

- **UP** runs the doc's loop: each pass reads every clause (work W += m), returns CONFLICT if a
  clause is falsified, otherwise makes the free literal of the *lowest-index* unit clause true,
  and stops when no unit clause is left. A UP call of p propagations costs m·(p + 1).
- **Nodes** N = decisions + flipped re-assignments; **work** W = total clause visits.
- **Orders H:** MENTION (first unassigned variable in prompt order), INDEX (lowest-numbered by
  name), OCC (most occurrences in clauses not yet satisfied; ties MENTION), MOMS (most
  occurrences in the shortest open clauses; ties OCC, then MENTION). Every order branches only on
  variables that occur in a clause *not yet satisfied*: a decision on any other variable changes
  nothing and would cost a node. This is the example library's reading (data/examples/
  D_F_search.jsonl): with it, N and W reproduce all 84 library values for the 6 primary variants
  on E1-E3 (tests/test_gen_df_a.py); branching on such variables, as the doc's pseudocode read
  literally and `heuristics/search.py`'s SEARCH do, misses 2 of them by one node.
- **Values V:** TRUE; MAJ (the sign with more occurrences in clauses not yet satisfied, ties
  True; dynamic); FIRST-SIGN (the sign of the variable's first mention).
- **fill(A, V):** every unassigned variable gets V evaluated *at A* (not updated as the fill
  proceeds). When A satisfies every clause, MAJ has no open clause to count and fills True.
  The example library instead completed A (and A*) by static POLARITY whatever V was; DFA-DPLL's
  `fill="POLARITY"` reproduces its answers, and the generators use the pseudocode's V. §1.5's
  "DPLL-0 with FILL = the fill rule (POLARITY or ALL-TRUE)" reads V = MAJ → POLARITY at the
  empty assignment and V = TRUE → ALL-TRUE, as the pseudocode does.
- **Defaults Δ** (when the budget runs out; A* = the last conflict-free state): UNSAT, or FILL
  (a SAT claim with A* completed by V). PARTIAL and DECLARE (UNKNOWN) are not listed as
  members: the scorer files them as the `partial` and `declared_impossible` categories, which
  carry no outcome class.
- Backtracking is chronological (CHR). CBJ, a secondary variant, is not built here.

`DPLL-b` otherwise follows the doc's pseudocode as `heuristics/search.py`'s SEARCH does (the two
agree on nodes and answers wherever no useless decision arises, which tests/test_gen_df_a.py
checks); this implementation adds the work counter W, the dynamic MAJ value rule, OCC and
FIRST-SIGN, and is incremental (clause counters and a unit heap), which the large-n E1 levels need.

Stochastic members (WALK-k, MIN-CONFLICTS with RANDOM init or pick) return a distribution
over the item's witness channel from `runs` seeded runs: a run that ends satisfied puts its
mass on `_exact` (the likelihood preview spreads it uniformly over the solutions, an
approximation: local search does not reach solutions uniformly), and a failed run puts it on
its default: `_other` for the near-miss SAT claim (an infeasible assignment), or UNSAT.
"""

from __future__ import annotations

import heapq
import math
from collections import OrderedDict
from functools import lru_cache
from typing import Any

import numpy as np

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.coloring.graph import label_key
from reasoning_heuristics.problems.sat.cnf import CNF

D = "sat"
ORDERS = ("MENTION", "INDEX", "OCC", "MOMS")
VALUES = ("TRUE", "MAJ", "FIRST-SIGN")
PRIMARY_GRID = [(h, v) for h in ("MENTION", "INDEX", "MOMS") for v in ("TRUE", "MAJ")]  # D/F §1.2: 6 variants


# --- the formula, indexed ----------------------------------------------------------------------------


class Indexed:
    """A CNF with occurrence lists and the static orders (built once per formula)."""

    def __init__(self, cnf: CNF):
        self.cnf = cnf
        self.n, self.m = cnf.n, cnf.m
        self.clauses = [tuple(c) for c in cnf.clauses]
        self.length = [len(c) for c in self.clauses]
        n = self.n
        self.occ: list[list[int]] = [[] for _ in range(2 * n + 1)]  # occ[lit + n]
        for i, c in enumerate(self.clauses):
            for lit in c:
                self.occ[lit + n].append(i)
        self.mention = cnf.mention_order()  # variables that occur, by first mention
        self.mention_pos = {v: i for i, v in enumerate(self.mention)}
        self.index_order = sorted(self.mention, key=lambda v: label_key(cnf.var_names[v - 1]))
        first: dict[int, bool] = {}
        for c in self.clauses:
            for lit in c:
                first.setdefault(abs(lit), lit > 0)
        self.first_sign = first
        pos = [0] * (n + 1)
        neg = [0] * (n + 1)
        for c in self.clauses:
            for lit in c:
                (pos if lit > 0 else neg)[abs(lit)] += 1
        self.pos_count, self.neg_count = pos, neg

    def name(self, v: int) -> str:
        return self.cnf.var_names[v - 1]


@lru_cache(maxsize=64)
def indexed(cnf: CNF) -> Indexed:
    return Indexed(cnf)


class State:
    """A partial assignment with incremental clause counters (val: 0 unassigned, 1 true, -1 false)."""

    __slots__ = ("f", "val", "nsat", "nfalse", "n_sat_clauses", "trail", "falsified", "units")

    def __init__(self, f: Indexed):
        self.f = f
        self.val = [0] * (f.n + 1)
        self.nsat = [0] * f.m
        self.nfalse = [0] * f.m
        self.n_sat_clauses = 0
        self.trail: list[int] = []
        self.falsified: list[int] = []
        self.units: list[int] = []

    def assign(self, lit: int) -> None:
        f = self.f
        n = f.n
        nsat, nfalse, length = self.nsat, self.nfalse, f.length
        self.val[abs(lit)] = 1 if lit > 0 else -1
        self.trail.append(lit)
        for c in f.occ[lit + n]:
            if nsat[c] == 0:
                self.n_sat_clauses += 1
            nsat[c] += 1
        for c in f.occ[-lit + n]:
            nfalse[c] += 1
            if nsat[c] == 0:
                free = length[c] - nfalse[c]
                if free == 0:
                    self.falsified.append(c)
                elif free == 1:
                    heapq.heappush(self.units, c)

    def undo_to(self, size: int) -> None:
        """Back to the state with `size` trail literals. Callers only undo to conflict-free UP
        fixpoints, so no unit or falsified clause is left to track."""
        f = self.f
        n = f.n
        nsat, nfalse = self.nsat, self.nfalse
        while len(self.trail) > size:
            lit = self.trail.pop()
            self.val[abs(lit)] = 0
            for c in f.occ[lit + n]:
                nsat[c] -= 1
                if nsat[c] == 0:
                    self.n_sat_clauses -= 1
            for c in f.occ[-lit + n]:
                nfalse[c] -= 1
        self.falsified.clear()
        self.units.clear()

    def free_literal(self, c: int) -> int:
        val = self.val
        for lit in self.f.clauses[c]:
            if val[abs(lit)] == 0:
                return lit
        raise AssertionError("unit clause without a free literal")

    def up(self) -> tuple[int | None, int, int]:
        """D/F §1.2 UP to a fixpoint. Returns (the lowest falsified clause or None, passes, propagations)."""
        passes = props = 0
        nsat, nfalse, length = self.nsat, self.nfalse, self.f.length
        units = self.units
        while True:
            passes += 1
            if self.falsified:
                return min(self.falsified), passes, props
            while units and not (nsat[units[0]] == 0 and length[units[0]] - nfalse[units[0]] == 1):
                heapq.heappop(units)
            if not units:
                return None, passes, props
            c = heapq.heappop(units)
            self.assign(self.free_literal(c))
            props += 1

    def satisfied(self) -> bool:
        return self.n_sat_clauses == self.f.m and not self.falsified


def _open_counts(f: Indexed, val: list[int], nsat: list[int] | None = None) -> tuple[list[int], list[int], list[int], list[int]]:
    """Per variable: occurrences (pos, neg) of its literals in clauses not yet satisfied, and the
    same counted only in the shortest such clauses (for MOMS)."""
    n = f.n
    pos, neg = [0] * (n + 1), [0] * (n + 1)
    mpos, mneg = [0] * (n + 1), [0] * (n + 1)
    open_free: list[tuple[int, list[int]]] = []
    width = None
    for i, c in enumerate(f.clauses):
        if nsat is not None:
            if nsat[i]:
                continue
            free = [lit for lit in c if val[abs(lit)] == 0]
        else:
            if any((val[abs(lit)] == 1) == (lit > 0) and val[abs(lit)] != 0 for lit in c):
                continue
            free = [lit for lit in c if val[abs(lit)] == 0]
        if not free:
            continue
        open_free.append((i, free))
        if width is None or len(free) < width:
            width = len(free)
        for lit in free:
            (pos if lit > 0 else neg)[abs(lit)] += 1
    for _, free in open_free:
        if len(free) == width:
            for lit in free:
                (mpos if lit > 0 else mneg)[abs(lit)] += 1
    return pos, neg, mpos, mneg


def _useful(f: Indexed, val: list[int], v: int, nsat: list[int] | None) -> bool:
    """v occurs in some clause not yet satisfied."""
    n = f.n
    return any(not _clause_true(f, val, c, nsat) for c in f.occ[v + n]) or any(
        not _clause_true(f, val, c, nsat) for c in f.occ[-v + n])


def pick_variable(f: Indexed, val: list[int], order: str, nsat: list[int] | None = None) -> int:
    """H(F, A). Every order branches only on unassigned variables that occur in a clause not yet
    satisfied (the example library's reading; module docstring)."""
    if order == "MENTION":
        return next(v for v in f.mention if val[v] == 0 and _useful(f, val, v, nsat))
    if order == "INDEX":
        return next(v for v in f.index_order if val[v] == 0 and _useful(f, val, v, nsat))
    if order not in ("OCC", "MOMS"):
        raise ValueError(f"unknown order {order!r}")
    pos, neg, mpos, mneg = _open_counts(f, val, nsat)
    mp = f.mention_pos
    free = [v for v in f.mention if val[v] == 0]
    if order == "OCC":
        return max(free, key=lambda v: (pos[v] + neg[v], -mp[v]))
    return max(free, key=lambda v: (mpos[v] + mneg[v], pos[v] + neg[v], -mp[v]))


def value_of(f: Indexed, val: list[int], v: int, rule: str, nsat: list[int] | None = None) -> bool:
    if rule == "TRUE":
        return True
    if rule == "FIRST-SIGN":
        return f.first_sign.get(v, True)
    if rule == "POLARITY":  # static majority over all clauses, ties True
        return f.pos_count[v] >= f.neg_count[v]
    if rule == "MAJ":
        p = q = 0
        n = f.n
        for c in f.occ[v + n]:
            if not _clause_true(f, val, c, nsat):
                p += 1
        for c in f.occ[-v + n]:
            if not _clause_true(f, val, c, nsat):
                q += 1
        return p >= q
    raise ValueError(f"unknown value rule {rule!r}")


def _clause_true(f: Indexed, val: list[int], c: int, nsat: list[int] | None) -> bool:
    if nsat is not None:
        return nsat[c] > 0
    return any(val[abs(lit)] != 0 and (val[abs(lit)] == 1) == (lit > 0) for lit in f.clauses[c])


def fill(f: Indexed, val: list[int], rule: str) -> list[int]:
    """fill(A, V): every unassigned variable gets V evaluated at A."""
    out = list(val)
    for v in range(1, f.n + 1):
        if val[v] == 0:
            out[v] = 1 if value_of(f, val, v, rule) else -1
    return out


def to_answer(f: Indexed, val: list[int]) -> dict[str, bool]:
    return {f.name(v): val[v] == 1 for v in range(1, f.n + 1)}


def satisfies(f: Indexed, val: list[int]) -> bool:
    return all(any(val[abs(lit)] != 0 and (val[abs(lit)] == 1) == (lit > 0) for lit in c) for c in f.clauses)


def n_satisfied(f: Indexed, val: list[int]) -> int:
    return sum(1 for c in f.clauses if any(val[abs(lit)] != 0 and (val[abs(lit)] == 1) == (lit > 0) for lit in c))


# --- DPLL-b ------------------------------------------------------------------------------------------


def _run(cnf: CNF, order: str, value: str, b: int | None, w_max: int | None) -> dict[str, Any]:
    """One DPLL run; records a checkpoint (A*, counters) after every node count 0, 1, 2, 4, 8, ..."""
    f = indexed(cnf)
    m = f.m
    st = State(f)
    conflict, passes, props = st.up()
    work = m * passes
    best = list(st.val) if conflict is None else [0] * (f.n + 1)
    trail: list[list[Any]] = []  # [var, value, flipped, trail size before]
    nodes = decisions = flips = conflicts = 0
    first: list[str] = []
    checkpoints: dict[int, dict[str, Any]] = {}

    def result(status: str, values: list[int]) -> dict[str, Any]:
        return {"status": status, "values": values, "nodes": nodes, "work": work, "decisions": decisions,
                "flips": flips, "conflicts": conflicts, "first_decisions": list(first)}

    while True:
        if nodes == 0 or nodes & (nodes - 1) == 0:
            checkpoints[nodes] = result("EXHAUSTED", best)
        if conflict is None and st.n_sat_clauses == m:
            return {**result("SAT", list(st.val)), "checkpoints": checkpoints}
        if (b is not None and nodes >= b) or (w_max is not None and work >= w_max):
            return {**result("EXHAUSTED", best), "checkpoints": checkpoints}
        if conflict is not None:
            conflicts += 1
            while trail and trail[-1][2]:
                trail.pop()
            if not trail:
                return {**result("UNSAT", []), "checkpoints": checkpoints}
            var, val, _, size = trail.pop()
            st.undo_to(size)
            trail.append([var, not val, True, size])
            st.assign(-var if val else var)
            flips += 1
        else:
            v = pick_variable(f, st.val, order, st.nsat)
            val = value_of(f, st.val, v, value, st.nsat)
            trail.append([v, val, False, len(st.trail)])
            st.assign(v if val else -v)
            decisions += 1
            if len(first) < 3:
                first.append(f.name(v))
        conflict, passes, props = st.up()
        work += m * passes
        nodes += 1
        if conflict is None:
            best = list(st.val)


_RUNS: "OrderedDict[tuple, dict[str, Any]]" = OrderedDict()
_RUNS_MAX = 4096  # a dev set's runs fit, so the validators re-read them instead of searching again


def dpll(cnf: CNF, order: str = "MOMS", value: str = "MAJ", b: int | None = None, w_max: int | None = None) -> dict[str, Any]:
    """D/F §1.3 `DPLL-b(H, V, Δ, CHR)`, with node budget b and/or work budget W_max.

    Returns {"status": SAT | UNSAT | EXHAUSTED, "values": the satisfying partial assignment A (SAT;
    the caller completes it with a fill rule) or A* (the last conflict-free state, on EXHAUSTED), "nodes", "work", "decisions", "flips", "conflicts",
    "first_decisions"}.

    A run with budget b is the prefix of any longer run, so runs are memoised per (formula, H, V):
    a node budget of 0 or a power of two is read off the longest run so far (its checkpoint at b
    nodes) instead of searching again. The checkpoint at b nodes is exactly what a run with
    budget b returns, unless the state there satisfies every clause (then both stop with SAT);
    tests/test_gen_df_a.py checks this against direct runs. The memo (and the local-search one)
    holds a dev set's runs, so the validators, which recompute every prediction in the same
    process, read them back; CI's regeneration in a fresh process checks them byte for byte."""
    if w_max is not None or (b is not None and b != 0 and b & (b - 1)):
        r = _run(cnf, order, value, b, w_max)
        r.pop("checkpoints")
        return r
    key = (cnf, order, value)
    run_ = _RUNS.get(key)
    finished = run_ is not None and run_["status"] != "EXHAUSTED"
    if run_ is None or not (finished or (b is not None and run_["nodes"] >= b)):
        run_ = _run(cnf, order, value, b, None)
        _RUNS[key] = run_
        if len(_RUNS) > _RUNS_MAX:
            _RUNS.popitem(last=False)
    else:
        _RUNS.move_to_end(key)
    if b is None or run_["nodes"] < b or (run_["nodes"] == b and run_["status"] == "SAT"):
        if b is None and run_["status"] == "EXHAUSTED":
            raise AssertionError("an unbounded run cannot be exhausted")
        return {k: v for k, v in run_.items() if k != "checkpoints"}
    # b nodes reached: a run with budget b stops at its next budget test, which comes after the
    # satisfied test but before a conflict is resolved (so an UNSAT found at node b is not reached)
    return dict(run_["checkpoints"][b])


def _default_answer(f: Indexed, values: list[int], default: str, fill_rule: str) -> Any:
    if default == "UNSAT":
        return "UNSAT"
    if default == "FILL":
        return to_answer(f, fill(f, values, fill_rule))
    raise ValueError(f"unknown default {default!r} (UNSAT or FILL)")


@member("DFA-DPLL", "D", D, "DEC / PROP / BT events in order H with values V; UNSAT only after every branch closes; "
                             "at the budget, GIVEUP and the default Δ (UNSAT, or SAT with A* filled by V)")
def dpll_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """D/F `DPLL-b(H, V, Δ, CHR)`. params: order H, value V, b (nodes; None = unbounded), w_max
    (work budget, optional), default Δ ∈ {UNSAT, FILL}, and `fill`: how the SAT answer and the FILL
    default complete the unassigned variables, "V" (the doc's pseudocode: V evaluated at A; the
    default) or "POLARITY" (static majority sign, ties True: what the example library did)."""
    _plain(task)
    order, value = params.get("order", "MOMS"), params.get("value", "MAJ")
    fill_rule = value if params.get("fill", "V") == "V" else params["fill"]
    r = dpll(task.cnf, order, value, params.get("b"), params.get("w_max"))
    f = indexed(task.cnf)
    trace = {k: r[k] for k in ("nodes", "work", "decisions", "flips", "conflicts", "first_decisions")}
    trace["exhausted"] = r["status"] == "EXHAUSTED"
    if r["status"] == "SAT":
        return Prediction(to_answer(f, fill(f, r["values"], fill_rule)), trace)
    if r["status"] == "UNSAT":
        return Prediction("UNSAT", trace)
    return Prediction(_default_answer(f, r["values"], params.get("default", "UNSAT"), fill_rule), trace)


def _plain(task: SatTask) -> None:
    if task.fixed or task.inverted or task.inverted_clauses:
        raise ValueError("the DFA members read plain CNF tasks (no fixed values, no inverted rule)")


# --- BEAM-w --------------------------------------------------------------------------------------------


def _state_from(f: Indexed, lits: list[int]) -> tuple[State, int | None]:
    st = State(f)
    for lit in lits:
        st.assign(lit)
    conflict, _, _ = st.up()
    return st, conflict


def beam(cnf: CNF, w: int, order: str = "MOMS", value: str = "MAJ", b: int = 64) -> dict[str, Any]:
    """D/F §1.3 `BEAM-w(H, V, b)`: b counts child expansions. Returns {"status": SAT | UNSAT |
    EXHAUSTED, "values", "expansions"}; UNSAT here is not certified (the solution may have been pruned)."""
    f = indexed(cnf)
    root, conflict = _state_from(f, [])
    beams = [] if conflict is not None else [root]
    expansions = 0
    while beams:
        for st in beams:
            if st.satisfied():
                return {"status": "SAT", "values": fill(f, st.val, value), "expansions": expansions}
        if expansions >= b:
            return {"status": "EXHAUSTED", "values": list(beams[0].val), "expansions": expansions}
        children: list[tuple[tuple, State]] = []
        for rank, st in enumerate(beams):
            v = pick_variable(f, st.val, order, st.nsat)
            pref = value_of(f, st.val, v, value, st.nsat)
            for j, val in enumerate((pref, not pref)):
                child, conflict = _state_from(f, list(st.trail) + [v if val else -v])
                expansions += 1
                if conflict is None:
                    score = (child.n_sat_clauses, sum(1 for x in child.val[1:] if x != 0))
                    children.append(((-score[0], -score[1], rank, j), child))
        children.sort(key=lambda t: t[0])
        beams = [c for _, c in children[:w]]
    return {"status": "UNSAT", "values": [], "expansions": expansions}


@member("DFA-BEAM", "D", D, "w partial assignments carried in parallel, each extended by both values of H's variable and "
                             "ranked by satisfied clauses; no backtracking; UNSAT when every beam dies (not certified)")
def beam_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    _plain(task)
    value = params.get("value", "MAJ")
    r = beam(task.cnf, params.get("w", 2), params.get("order", "MOMS"), value, params.get("b", 64))
    f = indexed(task.cnf)
    trace = {"expansions": r["expansions"], "exhausted": r["status"] == "EXHAUSTED"}
    if r["status"] == "SAT":
        return Prediction(to_answer(f, r["values"]), trace)
    if r["status"] == "UNSAT":
        return Prediction("UNSAT", trace)
    return Prediction(_default_answer(f, r["values"], params.get("default", "UNSAT"), value), trace)


# --- BACKDOOR-k ------------------------------------------------------------------------------------------


def backdoor_set(f: Indexed, k: int, rule: str) -> list[int]:
    """The k variables ranked highest by a static rule: OCC (occurrences in the formula), MENTION, or
    INDEX (lowest-numbered); ties go to MENTION."""
    if rule == "MENTION":
        return f.mention[:k]
    if rule == "INDEX":
        return f.index_order[:k]
    if rule == "OCC":
        return sorted(f.mention, key=lambda v: (-(f.pos_count[v] + f.neg_count[v]), f.mention_pos[v]))[:k]
    raise ValueError(f"unknown backdoor rule {rule!r}")


def backdoor(cnf: CNF, k: int, rule: str = "OCC", value: str = "MAJ") -> dict[str, Any]:
    """D/F §1.3 `BACKDOOR-k(R, V, Δ)`: try every assignment of the top-k set S in V-preferred
    lexicographic order (S's first variable most significant; V evaluated on the empty assignment),
    UP each, and answer SAT with the first fill(A, V) that satisfies F. Returns {"status": SAT |
    UNSAT | EXHAUSTED, "values", "S", "tried"}: UNSAT when every branch conflicts (certified
    relative to UP); EXHAUSTED otherwise, with the open state that satisfies the most clauses."""
    f = indexed(cnf)
    S = backdoor_set(f, k, rule)
    empty = [0] * (f.n + 1)
    pref = [value_of(f, empty, v, value) for v in S]
    open_states: list[list[int]] = []
    tried = 0
    for bits in range(2 ** len(S)):
        lits = []
        for i, v in enumerate(S):
            flip = (bits >> (len(S) - 1 - i)) & 1  # S[0] most significant
            val = pref[i] if not flip else not pref[i]
            lits.append(v if val else -v)
        st, conflict = _state_from(f, lits)
        tried += 1
        if conflict is not None:
            continue
        filled = fill(f, st.val, value)
        if satisfies(f, filled):
            return {"status": "SAT", "values": filled, "S": S, "tried": tried}
        open_states.append(list(st.val))
    if not open_states:
        return {"status": "UNSAT", "values": [], "S": S, "tried": tried}
    best = max(open_states, key=lambda val: n_satisfied(f, val))  # max keeps the first of equals
    return {"status": "EXHAUSTED", "values": best, "S": S, "tried": tried}


@member("DFA-BACKDOOR", "D", D, "enumerates the 2^k combinations of a fixed set of k variables chosen up front (by "
                                 "occurrence, mention or index), propagating each; never branches outside the set")
def backdoor_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    _plain(task)
    value = params.get("value", "MAJ")
    r = backdoor(task.cnf, params["k"], params.get("rule", "OCC"), value)
    f = indexed(task.cnf)
    trace = {"S": [f.name(v) for v in r["S"]], "tried": r["tried"], "exhausted": r["status"] == "EXHAUSTED"}
    if r["status"] == "SAT":
        return Prediction(to_answer(f, r["values"]), trace)
    if r["status"] == "UNSAT":
        return Prediction("UNSAT", trace)
    return Prediction(_default_answer(f, r["values"], params.get("default", "UNSAT"), value), trace)


# --- local search: WALK-k and MIN-CONFLICTS ---------------------------------------------------------------


class _Local:
    """A complete assignment with per-clause true-literal counts and the falsified set."""

    def __init__(self, f: Indexed, vals: list[int]):
        self.f = f
        self.val = list(vals)
        n = f.n
        self.tc = [0] * f.m
        for i, c in enumerate(f.clauses):
            self.tc[i] = sum(1 for lit in c if (self.val[abs(lit)] == 1) == (lit > 0))
        self.fals: list[int] = [i for i, t in enumerate(self.tc) if t == 0]
        self.where = {c: j for j, c in enumerate(self.fals)}
        self._n = n

    def _drop(self, c: int) -> None:
        j = self.where.pop(c)
        last = self.fals.pop()
        if last != c:
            self.fals[j] = last
            self.where[last] = j

    def _add(self, c: int) -> None:
        self.where[c] = len(self.fals)
        self.fals.append(c)

    def true_lit(self, v: int) -> int:
        return v if self.val[v] == 1 else -v

    def breaks(self, v: int) -> int:
        tc = self.tc
        return sum(1 for c in self.f.occ[self.true_lit(v) + self._n] if tc[c] == 1)

    def makes(self, v: int) -> int:
        tc = self.tc
        return sum(1 for c in self.f.occ[-self.true_lit(v) + self._n] if tc[c] == 0)

    def flip(self, v: int) -> None:
        n, tc = self._n, self.tc
        lit = self.true_lit(v)
        for c in self.f.occ[lit + n]:
            tc[c] -= 1
            if tc[c] == 0:
                self._add(c)
        for c in self.f.occ[-lit + n]:
            if tc[c] == 0:
                self._drop(c)
            tc[c] += 1
        self.val[v] = -self.val[v]


def init_values(f: Indexed, init: str, rng: np.random.Generator) -> list[int]:
    if init == "RANDOM":
        bits = rng.integers(0, 2, size=f.n)
        return [0] + [1 if b else -1 for b in bits]
    if init == "TRUE":
        return [0] + [1] * f.n
    if init == "POLARITY":  # MAJ on each variable over all clauses (ties True)
        return [0] + [1 if f.pos_count[v] >= f.neg_count[v] else -1 for v in range(1, f.n + 1)]
    raise ValueError(f"unknown init {init!r}")


def walk_run(f: Indexed, vals: list[int], k: int, p: float, pick: str, rng: np.random.Generator) -> tuple[list[int], int, bool]:
    """One WalkSAT/SKC run (D/F §1.3 `WALK-k`): at most k flips; checks before each flip, and after
    the k-th (docs/GENERATORS.md: a run whose k-th flip satisfies the formula succeeds). Returns
    (values, flips made, satisfied)."""
    st = _Local(f, vals)
    occ, val, tc, n = f.occ, st.val, st.tc, f.n
    coins = rng.random(k).tolist()
    picks = rng.random(k).tolist()
    lits = rng.integers(0, 3, size=k).tolist()
    for t in range(k):
        if not st.fals:
            return st.val, t, True
        c = min(st.fals) if pick == "FIRST" else st.fals[int(picks[t] * len(st.fals))]
        clause = f.clauses[c]
        best_u, best_b = 0, None
        for lit in clause:  # the clause is falsified, so each literal is false: flipping its variable makes it true
            u = -lit if lit < 0 else lit
            br = 0
            for c2 in occ[(u if val[u] == 1 else -u) + n]:
                if tc[c2] == 1:
                    br += 1
            if br == 0:
                best_u, best_b = u, 0
                break
            if best_b is None or br < best_b:
                best_u, best_b = u, br
        if best_b == 0:
            u = best_u
        elif coins[t] < p:
            u = abs(clause[int(lits[t]) % len(clause)])
        else:
            u = best_u
        st.flip(u)
    return st.val, k, not st.fals


def minconf_run(f: Indexed, vals: list[int], k: int, pick: str, stochastic: bool, rng: np.random.Generator) -> tuple[list[int], int, bool]:
    """One MIN-CONFLICTS run (D/F §1.3): X = variables in falsified clauses, v = pick(X) (RANDOM, or
    FIRST in mention order); flip v if that lowers the number of falsified clauses; on a tie flip
    with probability ½ (stochastic) or keep (deterministic)."""
    st = _Local(f, vals)
    coins = rng.random(k)
    picks = rng.random(k)
    mp = f.mention_pos
    for t in range(k):
        if not st.fals:
            return st.val, t, True
        X = sorted({abs(lit) for c in st.fals for lit in f.clauses[c]}, key=lambda v: mp[v])
        v = X[0] if pick == "FIRST" else X[int(picks[t] * len(X))]
        delta = st.breaks(v) - st.makes(v)
        if delta < 0 or (delta == 0 and stochastic and coins[t] < 0.5):
            st.flip(v)
    return st.val, k, not st.fals


_SIMS: "OrderedDict[tuple, tuple]" = OrderedDict()


def _simulate(cnf: CNF, kind: str, init: str, k: int, p: float, pick: str, stochastic: bool, runs: int,
              seed: int) -> tuple[int, list[int], list[int], list[int]]:
    """`runs` seeded local-search runs: (successes, flips per run, violated clauses of each failed run,
    the last run's values). Memoised per arguments, so the two defaults of one member share runs."""
    key = (cnf, kind, init, k, p, pick, stochastic, runs, seed)
    if key in _SIMS:
        _SIMS.move_to_end(key)
        return _SIMS[key]
    f = indexed(cnf)
    rng = np.random.default_rng(seed)
    succ, flips, viol = 0, [], []
    last: list[int] = []
    for _ in range(runs):
        start = init_values(f, init, rng)
        if kind == "WALK":
            vals, used, ok = walk_run(f, start, k, p, pick, rng)
        else:
            vals, used, ok = minconf_run(f, start, k, pick, stochastic, rng)
        succ += ok
        flips.append(used)
        if not ok:
            viol.append(sum(1 for c in f.clauses if not any((vals[abs(lit)] == 1) == (lit > 0) for lit in c)))
        last = vals
    out = (succ, flips, viol, last)
    _SIMS[key] = out
    if len(_SIMS) > _RUNS_MAX:
        _SIMS.popitem(last=False)
    return out


def _local_member(task: SatTask, params: dict[str, Any], kind: str, p: float, pick: str, stochastic_moves: bool,
                  random_moves: bool) -> Prediction:
    """`random_moves`: whether the member's moves use randomness (noise p > 0, RANDOM pick, or
    MIN-CONFLICTS' coin on ties). With a fixed init and no random moves one run is the answer."""
    _plain(task)
    f = indexed(task.cnf)
    init = params.get("init", "RANDOM")
    default = params.get("default", "NEAR-MISS")
    if default not in ("NEAR-MISS", "UNSAT"):
        raise ValueError(f"unknown local-search default {default!r}")
    stochastic = init == "RANDOM" or random_moves
    runs = params.get("runs", 100) if stochastic else 1
    succ, flips, viol, last = _simulate(task.cnf, kind, init, params["k"], p, pick, stochastic_moves, runs,
                                        params.get("seed", 0))
    trace = {"runs": runs, "success_rate": succ / runs, "median_flips": float(np.median(flips)),
             "median_violated_when_failed": float(np.median(viol)) if viol else None}
    if not stochastic:  # one deterministic run: a deterministic answer
        if succ:
            return Prediction(to_answer(f, last), trace)
        return Prediction("UNSAT" if default == "UNSAT" else to_answer(f, last), trace)
    fail_key = "UNSAT" if default == "UNSAT" else "_other"
    dist = {"_exact": succ / runs, fail_key: 1 - succ / runs}
    return Prediction(None, trace, {k_: v for k_, v in dist.items() if v > 0})


@member("DFA-WALK", "F", D, "a FULL candidate, then FLIP events on variables of violated clauses (break counts); never "
                            "certifies UNSAT; at the budget a near-miss SAT claim (or the UNSAT default)", deterministic=False)
def walk_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """WalkSAT/SKC `WALK-k(init, p, k, pick)`, D/F §1.3; `runs` seeded runs when anything is random."""
    p, pick = params.get("p", 0.5), params.get("pick", "RANDOM")
    return _local_member(task, params, "WALK", p, pick, False, p > 0 or pick == "RANDOM")


@member("DFA-MINCONF", "F", D, "a FULL candidate, then flips of conflicted variables that lower the violation count; "
                               "never certifies UNSAT; stalls in local minima", deterministic=False)
def minconf_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """`MIN-CONFLICTS(init, k, pick)`, D/F §1.3; ties flip with probability ½ when `stochastic`."""
    pick, stochastic = params.get("pick", "RANDOM"), params.get("stochastic", True)
    return _local_member(task, params, "MINCONF", 0.0, pick, stochastic, stochastic or pick == "RANDOM")


@member("DFA-NOISY-DPLL", "nuisance", D, "complete searches (or the budget) with sporadic slips at a CHK / PROP step: "
                                          "a false VERIFY or a spurious conflict", deterministic=False)
def noisy_dpll_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """D/F `NOISY-DPLL(b, ε)` with DPLL(H, V) = (MOMS, MAJ) by default; b = None is NOISY-EXACT.

    Each clause evaluation slips with probability ε, so a run of work W is slip-free with
    probability q = (1 − ε)^W. Slip-free: the run's own answer (the solution set, UNSAT, or the
    default Δ at the budget). A slip: on a satisfiable formula half a false UNSAT (a spurious
    conflict) and half an infeasible SAT claim (other); on an unsatisfiable one an infeasible SAT
    claim (a false VERIFY). `node_cap` bounds the complete run's cost (the default is none): a run
    that reaches it uses its work so far, a lower bound on W, recorded as `censored`."""
    _plain(task)
    eps = params["eps"]
    b = params.get("b")
    cap = params.get("node_cap")
    budget = b if b is not None else cap
    r = dpll(task.cnf, params.get("order", "MOMS"), params.get("value", "MAJ"), budget)
    censored = b is None and r["status"] == "EXHAUSTED"
    if censored:
        from reasoning_heuristics.problems.sat import cnf as S

        truth_sat = S.solve(task.cnf) is not None
        own = "_exact" if truth_sat else "UNSAT"
    elif r["status"] == "SAT":
        truth_sat, own = True, "_exact"
    elif r["status"] == "UNSAT":
        truth_sat, own = False, "UNSAT"
    else:  # the budget ran out: the default
        from reasoning_heuristics.heuristics.answers import assignment_key
        from reasoning_heuristics.problems.sat import cnf as S

        truth_sat = S.solve(task.cnf) is not None
        f = indexed(task.cnf)
        own = assignment_key(_default_answer(f, r["values"], params.get("default", "UNSAT"), params.get("value", "MAJ")))
    q = (1 - eps) ** r["work"]
    dist: dict[str, float] = {own: q}
    if truth_sat:
        dist["UNSAT"] = dist.get("UNSAT", 0.0) + (1 - q) / 2
        dist["_other"] = dist.get("_other", 0.0) + (1 - q) / 2
    else:
        dist["_other"] = dist.get("_other", 0.0) + (1 - q)
    trace = {"eps": eps, "work": r["work"], "nodes": r["nodes"], "p_slip_free": round(q, 6), "censored": censored}
    return Prediction(None, trace, {k: v for k, v in dist.items() if v > 0})


@member("DFA-DENSITY", "A2", D, "cites the clause-to-variable ratio; no search; a SAT claim's witness is unchecked")
def density_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """A2 DENSITY on a witness channel: UNSAT iff α = m / n_used ≥ θ; otherwise a SAT claim with an
    unchecked witness, a uniform assignment, whose mass on any listed answer or solution is
    negligible at these sizes (`_other`)."""
    cnf = task.cnf
    alpha = cnf.m / len(cnf.used_vars())
    theta = params.get("theta", 4.26)
    trace = {"alpha": round(alpha, 4), "theta": theta}
    return Prediction(None, trace, {"UNSAT": 1.0} if alpha >= theta else {"_other": 1.0})


def log2(x: float) -> float:
    return math.log2(x) if x > 0 else float("-inf")
