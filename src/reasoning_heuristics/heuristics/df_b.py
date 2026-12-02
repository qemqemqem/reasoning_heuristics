"""D/F members for the trap, certificate and violation-profile evals (D/F E4, E5, E6; tag df-b).

Every member follows D/F §1.2-§1.4 pseudocode. Registry names carry the prefix `dfb:` so that they
cannot collide with members other agents add for the same vertical at the same time (a later
pass consolidates them).

SAT (D/F §1.2): clauses C1..Cm in prompt order; a clause is satisfied if some literal is true,
falsified if every literal is false, open otherwise.

- `UP` is the doc's unit propagation: each pass reads every clause (work W += m), stops at the
  lowest-index falsified clause (CONFLICT), else makes the free literal of the lowest-index
  unit clause true and records that clause as the variable's reason.
- Orders H: MENTION (first unassigned variable in prompt order), INDEX (lowest-numbered),
  OCC (most occurrences in clauses not yet satisfied; ties MENTION), MOMS (most occurrences in
  the shortest clauses not yet satisfied, shortest by open literals; ties OCC, then MENTION).
  Variables that occur in no clause are never branched on; `fill` gives them their value.
- Values V: TRUE; MAJ (the sign with more occurrences in clauses not yet satisfied; ties True);
  FIRST-SIGN (the sign of the variable's first mention).
- H only branches on unassigned variables that occur in a clause not yet satisfied.
- fill(A): every unassigned variable gets its POLARITY sign (majority over all clauses, ties
  True), whatever V is: D/F §1.5 says DPLL-0 with FILL is the fill rule, and the example library
  computes every fill (SAT completions, FILL defaults, BACKDOOR, C-UC/CONT) this way.

Members:

- `dfb:DPLL-b` (D): DPLL-b(H, V, Δ, CHR) with a node budget b (decisions + flipped
  re-assignments) and an optional work budget W_max. Δ ∈ {UNSAT, FILL}. Trace: nodes, work,
  the flipped variables (BT events), the decision order.
- `dfb:BEAM-w` (D): beam search over partial assignments, child score (#satisfied clauses,
  #assigned variables), ties by parent rank then V's preferred value; UNSAT when every beam
  dies (not certified).
- `dfb:BACKDOOR-k` (D3): every assignment of the k variables ranked highest by a static rule
  (OCC or MENTION), UP, then fill; Δ = UNSAT.
- `dfb:C-UC` (C2): unit clause first, else the next variable by MENTION or MOMS with V; STOP
  answers UNSAT at the first falsified clause, CONT carries on and outputs the assignment.
- `dfb:UP-DEFAULT` (B1): UP to a fixpoint and failed-literal probing (FLP-1) from the empty
  assignment, then Δ = UNSAT when neither refutes nor satisfies (idle on pure 3-CNF).
- `dfb:WALK-k`, `dfb:MIN-CONFLICTS` (F): Monte Carlo over runs from a random (or POLARITY)
  start; a failed run answers Δ_F: SAT with its final assignment (a near-miss) or, for E5,
  UNSAT with the clauses of its "stubborn cluster" as the core.
- `dfb:NOISY-EXACT` (nuisance): the exact answer survives W clause visits with probability
  (1 - p)^W (W of the complete DPLL[MOMS, MAJ]); a slip is a false UNSAT or an infeasible SAT
  claim, half each (on an UNSAT item a slip is an infeasible SAT claim).
- `dfb:UNIFORM` (H): a uniform random assignment: mass n_sol / 2^n spread like EXACT.
- E5 only (`core=True` answers): `dfb:EXACT-CORE`, `dfb:A-CORE`, and the `core` option of
  `dfb:DPLL-b`, `dfb:C-UC` and the F members. An UNSAT answer that lists a core is written
  "UNSAT/valid-core" or "UNSAT/invalid-core" (`core_valid`); one without a core is "UNSAT".
- E6 verification probes (an assignment under test, fixed on the task): `dfb:VERIFY` (the
  clauses it falsifies, exactly), `dfb:VERIFY-MISREAD` (a persistent misreading: the source
  read the formula so that its answer satisfies it, and reports none), `dfb:VERIFY-GUESS`
  (names one clause uniformly at random).

Colouring (D/F §1.3): `dfb:MIN-CONFLICTS` (from FIRST-FIT or a random start, recolour a random
conflicted vertex to its least-conflicted colour; ties keep the current colour, else the lowest).
"""

from __future__ import annotations

import itertools
from collections import Counter
from typing import Any, Callable

import numpy as np

from reasoning_heuristics.heuristics.answers import assignment_key, colouring_key
from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.montecarlo import SMOOTHING_EPS, smoothed
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import label_key
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF

D = "sat"
MAX_CORE = 24  # E5: an UNSAT answer may list at most this many clauses
VALID, INVALID, NO_CORE = "UNSAT/valid-core", "UNSAT/invalid-core", "UNSAT"


# --- clause states, UP, orders and values ----------------------------------------------------------


def lit_true(l: int, values: dict[int, bool]) -> bool | None:
    v = values.get(abs(l))
    return None if v is None else (v if l > 0 else not v)


def state(c: tuple[int, ...], values: dict[int, bool]) -> tuple[str, list[int]]:
    vals = [lit_true(l, values) for l in c]
    if True in vals:
        return "sat", []
    free = [l for l, v in zip(c, vals) if v is None]
    return ("falsified", []) if not free else ("open", free)


def all_satisfied(cnf: CNF, values: dict[int, bool]) -> bool:
    return all(any(lit_true(l, values) is True for l in c) for c in cnf.clauses)


def n_satisfied(cnf: CNF, values: dict[int, bool]) -> int:
    return sum(1 for c in cnf.clauses if any(lit_true(l, values) is True for l in c))


def falsified(cnf: CNF, values: dict[int, bool]) -> list[int]:
    """0-based indices of the falsified clauses."""
    return [i for i, c in enumerate(cnf.clauses) if all(lit_true(l, values) is False for l in c)]


def up(cnf: CNF, values: dict[int, bool], reasons: dict[int, int | None], work: list[int]) -> tuple[dict[int, bool], dict[int, int | None], int | None]:
    """D/F §1.2 UP to a fixpoint. Returns (values, reasons, the conflict clause index or None);
    `work[0]` grows by m per pass."""
    values, reasons = dict(values), dict(reasons)
    while True:
        work[0] += cnf.m
        unit = None
        for i, c in enumerate(cnf.clauses):
            st, free = state(c, values)
            if st == "falsified":
                return values, reasons, i
            if unit is None and st == "open" and len(free) == 1:
                unit = (i, free[0])
        if unit is None:
            return values, reasons, None
        i, l = unit
        values[abs(l)] = l > 0
        reasons[abs(l)] = i


class Rules:
    """The branching order H and value rule V of one formula."""

    def __init__(self, cnf: CNF, order: str, value: str):
        self.cnf, self.order, self.value = cnf, order, value
        self.mention = cnf.mention_order()
        self.mpos = {v: i for i, v in enumerate(self.mention)}
        self.index = sorted(self.mention, key=lambda v: label_key(cnf.var_names[v - 1]))
        self.first_sign: dict[int, bool] = {}
        for c in cnf.clauses:
            for l in c:
                self.first_sign.setdefault(abs(l), l > 0)
        self.unused = [v for v in range(1, cnf.n + 1) if v not in self.mpos]
        pos, neg = Counter(), Counter()
        for c in cnf.clauses:
            for l in c:
                (pos if l > 0 else neg)[abs(l)] += 1
        self.polarity = {v: pos[v] >= neg[v] for v in range(1, cnf.n + 1)}
        if order not in ("MENTION", "INDEX", "OCC", "MOMS"):
            raise ValueError(f"unknown order {order!r}")
        if value not in ("TRUE", "MAJ", "FIRST-SIGN"):
            raise ValueError(f"unknown value rule {value!r}")

    def _open(self, values: dict[int, bool]) -> list[list[int]]:
        return [free for c in self.cnf.clauses for st, free in [state(c, values)] if st == "open"]

    def pick(self, values: dict[int, bool]) -> int:
        """The next branching variable: an unassigned variable of some clause not yet satisfied
        (a variable that only occurs in satisfied clauses constrains nothing)."""
        open_c = self._open(values)
        live = {abs(l) for f in open_c for l in f}
        free = [v for v in self.mention if v in live]
        if self.order == "MENTION":
            return free[0]
        if self.order == "INDEX":
            return next(v for v in self.index if v in live)
        occ = Counter(abs(l) for f in open_c for l in f)
        if self.order == "OCC":
            return max(free, key=lambda v: (occ[v], -self.mpos[v]))
        w = min(len(f) for f in open_c)
        moms = Counter(abs(l) for f in open_c if len(f) == w for l in f)
        return max(free, key=lambda v: (moms[v], occ[v], -self.mpos[v]))

    def val(self, values: dict[int, bool], v: int) -> bool:
        if self.value == "TRUE":
            return True
        if self.value == "FIRST-SIGN":
            return self.first_sign.get(v, True)
        pos = neg = 0
        for c in self.cnf.clauses:
            if any(lit_true(l, values) is True for l in c):
                continue
            for l in c:
                if l == v:
                    pos += 1
                elif l == -v:
                    neg += 1
        return pos >= neg

    def fill(self, values: dict[int, bool]) -> dict[int, bool]:
        """fill(A): every unassigned variable gets the fill rule's value. The fill rule is POLARITY
        (each variable's majority sign over all clauses, ties True) for every V: D/F §1.5 says
        DPLL-0 with FILL is the fill rule, and the example library computes every fill this way."""
        return {**{v: self.polarity[v] for v in self.mention + self.unused if v not in values}, **values}


def names(cnf: CNF, vs) -> list[str]:
    return [cnf.var_names[v - 1] for v in vs]


# --- D: DPLL-b ------------------------------------------------------------------------------------------


def dpll(cnf: CNF, order: str = "MOMS", value: str = "MAJ", b: int | None = None, w_max: int | None = None) -> tuple[str, dict[int, bool] | None, dict[str, Any]]:
    """D/F §1.3 DPLL-b(H, V, Δ, CHR). Returns (status, values, trace): status SAT (values = the
    filled assignment), UNSAT (an exhaustive refutation), or BUDGET (values = A*, the last
    conflict-free state)."""
    R = Rules(cnf, order, value)
    work = [0]
    tr: dict[str, Any] = {"nodes": 0, "decisions": 0, "flips": 0, "conflicts": 0, "flipped": [], "decided": []}
    A, reasons, conf = up(cnf, {}, {}, work)
    best = A if conf is None else {}
    trail: list[tuple[int, bool, bool, dict[int, bool], dict[int, int | None]]] = []

    def done(status: str, vals: dict[int, bool] | None):
        tr["work"] = work[0]
        return status, vals, tr

    while True:
        if conf is None and all_satisfied(cnf, A):
            return done("SAT", R.fill(A))
        if (b is not None and tr["nodes"] >= b) or (w_max is not None and work[0] >= w_max):
            return done("BUDGET", dict(best))
        if conf is not None:
            tr["conflicts"] += 1
            while trail and trail[-1][2]:
                trail.pop()
            if not trail:
                return done("UNSAT", None)
            v, val, _, before, rs = trail.pop()
            trail.append((v, not val, True, before, rs))
            A, reasons, conf = up(cnf, {**before, v: not val}, {**rs, v: None}, work)
            tr["flips"] += 1
            tr["flipped"].append(cnf.var_names[v - 1])
        else:
            v = R.pick(A)
            val = R.val(A, v)
            trail.append((v, val, False, A, reasons))
            A, reasons, conf = up(cnf, {**A, v: val}, {**reasons, v: None}, work)
            tr["decisions"] += 1
            tr["decided"].append(f"{cnf.var_names[v - 1]}={int(val)}")
        tr["nodes"] += 1
        if conf is None:
            best = A


def _implication(cnf: CNF, conflict: int, values: dict[int, bool], reasons: dict[int, int | None]) -> tuple[set[int], set[int]]:
    """The clauses and the decision variables in the implication graph of a conflict clause."""
    clauses, decisions, seen = {conflict}, set(), set()
    stack = [abs(l) for l in cnf.clauses[conflict]]
    while stack:
        v = stack.pop()
        if v in seen:
            continue
        seen.add(v)
        r = reasons.get(v)
        if r is None:
            decisions.add(v)
            continue
        clauses.add(r)
        stack += [abs(l) for l in cnf.clauses[r] if abs(l) != v]
    return clauses, decisions


def refutation_core(cnf: CNF, order: str = "MOMS", value: str = "MAJ", node_cap: int = 200_000) -> tuple[list[int] | None, int]:
    """The clause set of the tree-resolution refutation that DPLL(H, V) with conflict-directed
    backjumping finds: each conflict contributes its clause and the reasons in its implication
    graph; a decision whose branch refutation does not use it is skipped (the other branch is
    never explored). Returns (sorted 0-based clause indices, or None if the formula is SAT;
    nodes = decisions + flips, the CBJ node count)."""
    R = Rules(cnf, order, value)
    work = [0]
    nodes = [0]

    def rec(A: dict[int, bool], reasons: dict[int, int | None]) -> tuple[set[int], set[int]] | None:
        if all_satisfied(cnf, A):
            return None
        if nodes[0] > node_cap:
            raise RuntimeError("refutation_core: node cap reached")
        v = R.pick(A)
        first = R.val(A, v)
        parts = []
        for val in (first, not first):
            nodes[0] += 1
            A2, R2, conf = up(cnf, {**A, v: val}, {**reasons, v: None}, work)
            if conf is not None:
                res = _implication(cnf, conf, A2, R2)
            else:
                res = rec(A2, R2)
                if res is None:
                    return None
            if v not in res[1]:
                return res
            parts.append(res)
        return parts[0][0] | parts[1][0], (parts[0][1] | parts[1][1]) - {v}

    A, reasons, conf = up(cnf, {}, {}, work)
    res = _implication(cnf, conf, A, reasons) if conf is not None else rec(A, reasons)
    if res is None:
        return None, nodes[0]
    if res[1]:
        raise AssertionError("refutation_core: the root refutation depends on a decision")
    return sorted(res[0]), nodes[0]


def core_valid(cnf: CNF, clause_ids: list[int]) -> bool:
    """E5 rule: a core is valid when it names distinct clauses of the formula, at most MAX_CORE
    of them, that cannot all be satisfied together (0-based indices)."""
    if not clause_ids or len(set(clause_ids)) != len(clause_ids) or len(clause_ids) > MAX_CORE:
        return False
    if any(not 0 <= i < cnf.m for i in clause_ids):
        return False
    return S.solve(cnf.with_clauses([cnf.clauses[i] for i in clause_ids])) is None


def core_answer(cnf: CNF, clause_ids: list[int] | None) -> str:
    if clause_ids is None:
        return NO_CORE
    return VALID if core_valid(cnf, clause_ids) else INVALID


def cids(ids) -> list[str]:
    return [f"C{i + 1}" for i in sorted(ids)]


def _cnf(task: SatTask) -> CNF:
    from reasoning_heuristics.heuristics.sat import effective_cnf

    if task.fixed:
        raise ValueError("dfb SAT members take tasks without fixed values")
    return effective_cnf(task)


@member("dfb:DPLL-b", "D", D, "DEC / PROP / CONF / BT events in order H with values V; UNSAT only after every branch closes, else the default Δ after the budget")
def dpll_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    order, value = params.get("order", "MOMS"), params.get("value", "MAJ")
    status, vals, tr = dpll(cnf, order, value, params.get("b"), params.get("w_max"))
    trace = {"nodes": tr["nodes"], "work": tr["work"], "decisions": tr["decisions"], "flips": tr["flips"],
             "conflicts": tr["conflicts"], "flipped": tr["flipped"], "decided": tr["decided"][:12],
             "exhausted": status == "BUDGET"}
    if status == "SAT":
        return Prediction(S.to_assignment(cnf, vals), trace)
    if status == "UNSAT":
        if params.get("core"):
            core, cbj_nodes = refutation_core(cnf, order, value)
            trace.update({"core": cids(core), "cbj_nodes": cbj_nodes})
            return Prediction(core_answer(cnf, core), trace)
        return Prediction("UNSAT", trace)
    default = params.get("default", "UNSAT")
    if default == "UNSAT":
        return Prediction("UNSAT", trace)
    if default == "FILL":
        filled = Rules(cnf, order, value).fill(vals)
        trace["falsified"] = cids(falsified(cnf, filled))
        return Prediction(S.to_assignment(cnf, filled), trace)
    raise ValueError(f"unknown default {default!r}")


# --- D: BEAM-w ------------------------------------------------------------------------------------------


@member("dfb:BEAM-w", "D", D, "CASES carried in parallel (w partial assignments ranked by satisfied clauses); BT = 0; UNSAT when every case dies")
def beam_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    w, b = params["w"], params.get("b")
    R = Rules(cnf, params.get("order", "MOMS"), params.get("value", "MAJ"))
    work = [0]
    A, _, conf = up(cnf, {}, {}, work)
    beams = [] if conf is not None else [A]
    expansions, depth = 0, 0
    while beams:
        for B in beams:
            if all_satisfied(cnf, B):
                return Prediction(S.to_assignment(cnf, R.fill(B)), {"expansions": expansions, "depth": depth})
        if b is not None and expansions >= b:
            return Prediction("UNSAT", {"expansions": expansions, "depth": depth, "exhausted": True})
        children = []
        for rank, B in enumerate(beams):
            v = R.pick(B)
            pref = R.val(B, v)
            for k, val in enumerate((pref, not pref)):
                C, _, conf = up(cnf, {**B, v: val}, {}, work)
                expansions += 1
                if conf is None:
                    children.append(((-n_satisfied(cnf, C), -len(C), rank, k), C))
        children.sort(key=lambda x: x[0])
        beams = [C for _, C in children[:w]]
        depth += 1
    return Prediction("UNSAT", {"expansions": expansions, "depth": depth, "exhausted": False})


# --- D3: BACKDOOR-k -----------------------------------------------------------------------------------


@member("dfb:BACKDOOR-k", "D", D, "enumerates all 2^k combinations of one variable set chosen up front by a surface statistic, propagating each")
def backdoor_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    k, rule = params["k"], params.get("rule", "OCC")
    R = Rules(cnf, "MENTION", params.get("value", "MAJ"))
    occ = Counter(abs(l) for c in cnf.clauses for l in c)
    if rule == "OCC":
        ranked = sorted(R.mention, key=lambda v: (-occ[v], R.mpos[v]))
    elif rule == "MENTION":
        ranked = list(R.mention)
    else:
        raise ValueError(rule)
    Sv = ranked[:k]
    prefs = [R.val({}, v) for v in Sv]
    opened = []
    work = [0]
    for combo in itertools.product((0, 1), repeat=k):
        a = {v: (p if bit == 0 else not p) for v, p, bit in zip(Sv, prefs, combo)}
        A, _, conf = up(cnf, a, {}, work)
        if conf is not None:
            continue
        filled = R.fill(A)
        if all_satisfied(cnf, filled):
            return Prediction(S.to_assignment(cnf, filled), {"S": names(cnf, Sv), "certified": False})
        opened.append(A)
    trace = {"S": names(cnf, Sv), "open_branches": len(opened)}
    if not opened:
        return Prediction("UNSAT", {**trace, "certified": True})
    return Prediction("UNSAT", {**trace, "certified": False, "default": True})


# --- C2: C-UC -------------------------------------------------------------------------------------------


@member("dfb:C-UC", "C2", D, "one pass: a unit clause when there is one ('forced'), else the next variable by H with V; never revises; STOP: 'contradiction' then UNSAT; CONT: carries on")
def c_uc_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    mode = params.get("mode", "STOP")
    R = Rules(cnf, params.get("order", "MENTION"), params.get("value", "TRUE"))
    values: dict[int, bool] = {}
    trace: dict[str, Any] = {"forced": 0, "chosen": 0}
    while True:
        states = [state(c, values) for c in cnf.clauses]
        dead = [i for i, (s, _) in enumerate(states) if s == "falsified"]
        if dead and "dead_end" not in trace:
            trace["dead_end"] = f"C{dead[0] + 1}"
            if mode == "STOP":
                if params.get("core"):
                    trace["core"] = [trace["dead_end"]]
                    return Prediction(core_answer(cnf, [dead[0]]), trace)
                return Prediction("UNSAT", trace)
        if all(v in values for v in R.mention) or not any(s == "open" for s, _ in states):
            break
        unit = next((free[0] for s, free in states if s == "open" and len(free) == 1), None)
        if unit is not None:
            values[abs(unit)] = unit > 0
            trace["forced"] += 1
        else:
            v = R.pick(values)
            values[v] = R.val(values, v)
            trace["chosen"] += 1
    full = R.fill(values)
    trace["falsified"] = cids(falsified(cnf, full))
    return Prediction(S.to_assignment(cnf, full), trace)


# --- B1: UP and failed-literal probing, then the default ----------------------------------------------


@member("dfb:UP-DEFAULT", "B1", D, "PROP only (unit propagation, failed-literal probes); stalls on unit-free 3-CNF and gives the default")
def up_default_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    work = [0]
    A, _, conf = up(cnf, {}, {}, work)
    probes = 0
    changed = conf is None
    while changed and conf is None:  # FLP-1: a value whose propagation conflicts fixes the other
        changed = False
        for v in cnf.mention_order():
            if v in A:
                continue
            bad = [val for val in (True, False) if up(cnf, {**A, v: val}, {}, work)[2] is not None]
            probes += 1
            if len(bad) == 2:
                conf = -1
                break
            if len(bad) == 1:
                A, _, conf = up(cnf, {**A, v: not bad[0]}, {}, work)
                changed = True
                break
    trace = {"assigned": len(A), "probes": probes, "idle": len(A) == 0 and conf is None}
    if conf is not None:
        return Prediction("UNSAT", {**trace, "refuted": True})
    if all_satisfied(cnf, A):
        return Prediction(S.to_assignment(cnf, Rules(cnf, "MENTION", "TRUE").fill(A)), trace)
    return Prediction(params.get("default", "UNSAT"), {**trace, "default": True})


# --- F: WALK-k and MIN-CONFLICTS -------------------------------------------------------------------


def _init(cnf: CNF, init: str, rng: np.random.Generator) -> dict[int, bool]:
    if init == "RANDOM":
        return {v: bool(rng.integers(2)) for v in range(1, cnf.n + 1)}
    if init == "POLARITY":
        pos, neg = Counter(), Counter()
        for c in cnf.clauses:
            for l in c:
                (pos if l > 0 else neg)[abs(l)] += 1
        return {v: pos[v] >= neg[v] for v in range(1, cnf.n + 1)}
    if init == "TRUE":
        return {v: True for v in range(1, cnf.n + 1)}
    raise ValueError(init)


def minconflicts_run(cnf: CNF, values: dict[int, bool], k: int, pick: str, rng: np.random.Generator,
                     track: bool = False) -> tuple[dict[int, bool], list[int]]:
    """One D/F §1.3 MIN-CONFLICTS run (stochastic sideways moves): pick a variable of a falsified
    clause (RANDOM, or FIRST in mention order), flip it if that lowers the number of falsified
    clauses, keep the flip with probability 1/2 if it leaves it unchanged. Returns (final values,
    the falsified clause indices seen at each step, concatenated, when `track`)."""
    vals = dict(values)
    mpos = {v: i for i, v in enumerate(cnf.mention_order())}
    occ: dict[int, list[tuple[int, bool]]] = {v: [] for v in range(1, cnf.n + 1)}
    for i, c in enumerate(cnf.clauses):
        for l in c:
            occ[abs(l)].append((i, l > 0))
    tc = [sum(1 for l in c if lit_true(l, vals)) for c in cnf.clauses]
    seen: list[int] = []
    for _ in range(k):
        bad = [i for i, t in enumerate(tc) if t == 0]
        if not bad:
            break
        if track:
            seen += bad
        X = sorted({abs(l) for i in bad for l in cnf.clauses[i]}, key=mpos.__getitem__)
        v = X[0] if pick == "FIRST" else X[int(rng.integers(len(X)))]
        delta = 0
        for i, positive in occ[v]:
            if vals[v] == positive:  # this literal turns false
                delta += tc[i] == 1
            else:
                delta -= tc[i] == 0
        if delta > 0 or (delta == 0 and rng.random() >= 0.5):
            continue
        for i, positive in occ[v]:
            tc[i] += -1 if vals[v] == positive else 1
        vals[v] = not vals[v]
    return vals, seen


def walk_run_seen(cnf: CNF, values: dict[int, bool], k: int, p: float, pick: str, rng: np.random.Generator) -> tuple[dict[int, bool], list[int]]:
    """The zoo's WalkSAT/SKC run (`sat.walk_run`), replayed to list the falsified clauses at each step."""
    from reasoning_heuristics.heuristics.sat import walk_run

    final, tr = walk_run(cnf, values, k, p, pick, rng)
    vals, seen = dict(values), []
    for name in tr["flipped"]:
        seen += falsified(cnf, vals)
        v = cnf.index(name)
        vals[v] = not vals[v]
    return final, seen


def _stubborn(cnf: CNF, seen: list[int], clusters: list[list[str]]) -> list[int]:
    """The clauses of the designed cluster (a set of variable names) whose clauses were falsified
    most often during the run (ties: the earlier cluster in the list)."""
    groups = []
    for cl in clusters:
        vs = {cnf.index(x) for x in cl}
        groups.append([i for i, c in enumerate(cnf.clauses) if {abs(l) for l in c} <= vs])
    hits = Counter(seen)
    best = max(range(len(groups)), key=lambda g: (sum(hits[i] for i in groups[g]), -g))
    return groups[best]


def _local_member(task: SatTask, params: dict[str, Any], kind: str) -> Prediction:
    from reasoning_heuristics.heuristics.sat import walk_run

    cnf = _cnf(task)
    rng = np.random.default_rng(params.get("seed", 0))
    runs = params.get("runs", 100)
    k = params.get("k", cnf.n)
    init, pick = params.get("init", "RANDOM"), params.get("pick", "RANDOM")
    fail = params.get("fail", "NEAR-MISS")
    counts: Counter[str] = Counter()
    successes, v_sum = 0, 0
    for _ in range(runs):
        start = _init(cnf, init, rng)
        if kind == "WALK":
            if fail == "UNSAT-CORE":
                vals, seen = walk_run_seen(cnf, start, k, params.get("p", 0.5), pick, rng)
            else:
                vals, seen = walk_run(cnf, start, k, params.get("p", 0.5), pick, rng)[0], []
        else:
            vals, seen = minconflicts_run(cnf, start, k, pick, rng, track=fail == "UNSAT-CORE")
        bad = falsified(cnf, vals)
        if not bad:
            successes += 1
            counts[assignment_key(S.to_assignment(cnf, vals))] += 1
            continue
        v_sum += len(bad)
        if fail == "NEAR-MISS":
            counts[assignment_key(S.to_assignment(cnf, vals))] += 1
        elif fail == "UNSAT-CORE":
            counts[core_answer(cnf, _stubborn(cnf, seen + bad, params["clusters"]))] += 1
        else:
            raise ValueError(fail)
    trace = {"runs": runs, "k": k, "success_rate": successes / runs,
             "mean_violated_on_failure": round(v_sum / max(1, runs - successes), 3)}
    return Prediction(None, trace, smoothed(dict(counts), params.get("smoothing_eps", SMOOTHING_EPS)))


@member("dfb:WALK-k", "F", D, "FULL candidate, then VIOL / FLIP of a variable in a violated clause; never BT; UNSAT is never certified", deterministic=False)
def walk_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    return _local_member(task, params, "WALK")


@member("dfb:MIN-CONFLICTS", "F", D, "FULL candidate, then VIOL / FLIP of a conflicted variable when it lowers the violations; never BT", deterministic=False)
def minconflicts_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    return _local_member(task, params, "MINCONF")


# --- nuisance and H ------------------------------------------------------------------------------------


@member("dfb:NOISY-EXACT", "nuisance", D, "completes the search (no cap, no GIVEUP); errors show as a false VERIFY or an unsound PROP", deterministic=False)
def noisy_exact_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    p = params.get("p", 1e-4)
    status, _, tr = dpll(cnf, "MOMS", "MAJ")
    q = (1 - p) ** tr["work"]
    trace = {"p": p, "work": tr["work"], "P(exact)": round(q, 6)}
    if status == "SAT":
        return Prediction(None, trace, {"_exact": q, "UNSAT": (1 - q) / 2, "_other": (1 - q) / 2})
    if params.get("core"):  # E5: the exact answer is UNSAT with a valid core; a slip is an infeasible SAT claim
        return Prediction(None, trace, {VALID: q, "_other": 1 - q})
    return Prediction(None, trace, {"_exact": q, "_other": 1 - q})


@member("dfb:UNIFORM", "H", D, "no search: a uniform random assignment", deterministic=False)
def uniform_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    from reasoning_heuristics.generators.c_common import count_models

    share = count_models(cnf) / 2 ** cnf.n
    dist = {"_exact": share, "_other": 1 - share} if share > 0 else {"_other": 1.0}
    return Prediction(None, {"P(satisfying)": share}, dist)


# --- E5: certificates ---------------------------------------------------------------------------------


@member("dfb:EXACT-CORE", "null", D, "a witness checked against every clause, or a closed refutation that cites its clauses")
def exact_core_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """EXACT with a certificate: SAT (set-valued over the solutions) or UNSAT with the clauses of
    its refutation (a minimal unsatisfiable subset by deletion) as the core."""
    cnf = _cnf(task)
    if S.solve(cnf) is not None:
        return Prediction("SAT", {"set_valued": True})
    keep = list(range(cnf.m))
    for i in range(cnf.m):
        trial = [j for j in keep if j != i]
        if S.solve(cnf.with_clauses([cnf.clauses[j] for j in trial])) is None:
            keep = trial
    return Prediction(core_answer(cnf, keep), {"set_valued": False, "core": cids(keep)})


@member("dfb:A-CORE", "A2", D, "names the densest cluster of clauses as the core without a refutation")
def a_core_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """UNSAT with the clauses of the densest cluster (the variable groups in params['clusters'];
    most clauses inside the group; ties go to the group mentioned first)."""
    cnf = _cnf(task)
    mention = cnf.mention_order()
    groups = []
    for cl in params["clusters"]:
        vs = {cnf.index(x) for x in cl}
        groups.append(([i for i, c in enumerate(cnf.clauses) if {abs(l) for l in c} <= vs], min(mention.index(v) for v in vs)))
    ids = max(groups, key=lambda g: (len(g[0]), -g[1]))[0]
    return Prediction(core_answer(cnf, ids), {"core": cids(ids)})


# --- E6: verification probes --------------------------------------------------------------------------


def _probe(task: SatTask) -> tuple[CNF, dict[int, bool]]:
    from reasoning_heuristics.heuristics.sat import effective_cnf

    cnf = effective_cnf(task)
    vals = {cnf.index(k): v for k, v in task.fixed}
    if len(vals) != cnf.n:
        raise ValueError("a verification probe fixes every variable (the assignment under test)")
    return cnf, vals


def violated_key(ids) -> str:
    """The answer of a probe: the violated clauses, 'C3,C17' (sorted), or 'NONE'."""
    return ",".join(cids(ids)) if ids else "NONE"


@member("dfb:VERIFY", "null", D, "checks every clause in turn against the assignment")
def verify_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf, vals = _probe(task)
    bad = falsified(cnf, vals)
    return Prediction(violated_key(bad), {"violated": len(bad)})


@member("dfb:VERIFY-MISREAD", "nuisance", D, "re-reads the formula with the same misreading as the source answer: reports no violated clause")
def verify_misread_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """PERCEPTION-NOISE as the source of the answer under test: the source solved a misread
    formula exactly, so under its persistent reading the assignment violates nothing."""
    _probe(task)
    return Prediction("NONE", {"persistent_misreading": True})


@member("dfb:VERIFY-GUESS", "H", D, "names a clause without checking", deterministic=False)
def verify_guess_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf, _ = _probe(task)
    return Prediction(None, {"m": cnf.m}, {f"C{i + 1}": 1 / cnf.m for i in range(cnf.m)})


# --- colouring: MIN-CONFLICTS ------------------------------------------------------------------------


def colour_conflicts(g, col: dict[str, int]) -> list[tuple[str, str]]:
    return [(u, v) for u, v in g.edges if col[u] == col[v]]


@member("dfb:MIN-CONFLICTS", "F", "coloring", "FULL colouring, then VIOL / RECOLOUR of a conflicted vertex to its least-conflicted colour; never BT", deterministic=False)
def minconflicts_colour_member(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    """D/F §1.3 colouring MIN-CONFLICTS: init FIRST-FIT (listing order; a stuck vertex takes its
    least-conflicted colour) or RANDOM; k moves; each move picks a conflicted vertex (RANDOM or
    FIRST in listing order) and gives it the colour with the fewest conflicting neighbours,
    keeping its colour when that is among the minima, else the lowest. Failed runs answer with
    their final colouring (a near-miss); `runs` Monte Carlo runs, add-ε smoothing."""
    g = task.graph
    if task.k is None or task.fixed or task.complement:
        raise ValueError("dfb:MIN-CONFLICTS takes a plain k-colouring task")
    kc = task.k
    rng = np.random.default_rng(params.get("seed", 0))
    runs, moves = params.get("runs", 100), params.get("k", g.n)
    init, pick = params.get("init", "FIRST-FIT"), params.get("pick", "RANDOM")
    counts: Counter[str] = Counter()
    ok = 0
    for _ in range(runs):
        col: dict[str, int] = {}
        if init == "FIRST-FIT":
            for v in g.vertices:
                used = Counter(col[u] for u in g.adj[v] if u in col)
                col[v] = min(range(1, kc + 1), key=lambda c: (used[c], c))
        elif init == "RANDOM":
            col = {v: int(rng.integers(1, kc + 1)) for v in g.vertices}
        else:
            raise ValueError(init)
        for _ in range(moves):
            bad = colour_conflicts(g, col)
            if not bad:
                break
            X = sorted({x for e in bad for x in e}, key=lambda v: g.position[v])
            v = X[0] if pick == "FIRST" else X[int(rng.integers(len(X)))]
            used = Counter(col[u] for u in g.adj[v])
            low = min(used[c] for c in range(1, kc + 1))
            if used[col[v]] != low:
                col[v] = min(c for c in range(1, kc + 1) if used[c] == low)
        if not colour_conflicts(g, col):
            ok += 1
        counts[colouring_key(col)] += 1
    trace = {"runs": runs, "k": moves, "success_rate": ok / runs}
    return Prediction(None, trace, smoothed(dict(counts), params.get("smoothing_eps", SMOOTHING_EPS)))
