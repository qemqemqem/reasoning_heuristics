"""Message-passing members for E E4-E6 (E §1.3): BP-t, WP-t and SP-t on SAT, rounding, BP- and
SP-guided decimation, E-in-D, and the witness-channel versions of WALK, RANDOM and NOISY-EXACT.

Registry names (domain "sat"), chosen so they do not collide with the E1-E3 members:

    BP+ROUND      BP-t marginals rounded to a full assignment (R-assign; R-sat: UNSAT on a CONFLICT)
    BP-DEC        BP-guided decimation, rule MAX (most biased first) or OUT (answer order)
    SP-DEC        SP-guided decimation, handing over to BP-DEC-MAX at the trivial fixed point
    DPLL-VALUE    DPLL with a static value rule: BP-t sign (E-in-D) or first-mention sign
    WALK-ASSIGN   WalkSAT runs as a distribution over the final assignments (never UNSAT)
    RANDOM-ASSIGN a uniformly random assignment ({"SAT": 1}: "a random witness", never UNSAT)
    NOISY-EXACT-W exact with a slip: a valid solution (EXACT's set) or the opposite claim

**Determinism.** Every quantity is built from IEEE additions, multiplications and divisions in a
fixed order (elementwise numpy over edges, sequential loops over the short padded axes); there
are no reductions with an implementation-defined order and no transcendental functions, so
results are bit-identical on every machine that runs the pinned numpy.

**BP as implemented** (E §1.3 `BP-t`, synchronous flooding, uniform measure on solutions). A
message u[e] on edge e = (clause a, variable i) is μ[i→a] at the value that makes i's literal in
a false. η[a→i] = Π_{j∈∂a\\i} u[j→a]. A variable's cavity weight for value σ multiplies
(1 − η[b→i]) over its other clauses b whose literal σ falsifies. BP-t computes η t+1 times and
updates μ t times; BP-∞ iterates until the largest change is below 1e-6 (at most 200 rounds),
and if it has not converged at δ = 0 it restarts with δ = 0.5 (flagged). A normalisation of 0
(every value excluded) is a CONFLICT. Fixed variables (decimation's commitments) enter like unit
clauses: their messages start uninformative and are clamped from the first update on (u = 1 on an
edge whose literal the value falsifies, 0 where it satisfies), so a commitment at distance d
reaches BP-t's output only when d <= t, the radius E §1.2 assigns BP-t. This reproduces the E
library's computed E6 shifts (BP-DEC-OUT-1 is 0 at distance 2).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np

from reasoning_heuristics.heuristics.answers import assignment_key
from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.sat import effective_cnf
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.coloring.graph import label_key
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF

D = "sat"
TOL = 1e-6
MAX_ROUNDS = 200
TIE = 1e-9  # R-assign: |β| <= TIE is a tie


class FactorGraph:
    """Edge-indexed factor graph of a CNF, with padded clause and variable incidence tables."""

    def __init__(self, cnf: CNF):
        self.cnf = cnf
        self.n, self.m = cnf.n, cnf.m
        ea, ev, es, epos = [], [], [], []
        for a, c in enumerate(cnf.clauses):
            for p, lit in enumerate(c):
                ea.append(a)
                ev.append(abs(lit) - 1)
                es.append(1 if lit > 0 else -1)
                epos.append(p)
        self.E = len(ea)
        self.ea, self.ev, self.es = np.array(ea, int), np.array(ev, int), np.array(es, int)
        self.epos = np.array(epos, int)
        self.K = max((len(c) for c in cnf.clauses), default=1)
        self.cslot = np.full((self.m, self.K), -1, int)
        self.cslot[self.ea, np.array(epos, int)] = np.arange(self.E)
        deg = np.zeros(self.n, int)
        vpos = []
        for v in ev:
            vpos.append(deg[v])
            deg[v] += 1
        self.deg = deg
        self.D = max(int(deg.max()) if self.n else 0, 1)
        self.vslot = np.full((self.n, self.D), -1, int)
        self.vpos = np.array(vpos, int)
        if self.E:
            self.vslot[self.ev, self.vpos] = np.arange(self.E)
        self.vsign = np.zeros((self.n, self.D), int)
        mask = self.vslot >= 0
        self.vsign[mask] = self.es[self.vslot[mask]]
        self.cmask = self.cslot >= 0
        self.vmask = mask
        # gather tables with a sentinel index E (the value appended after the last edge)
        self.cidx = np.where(self.cmask, self.cslot, self.E)
        self.cflat = self.ea * self.K + self.epos
        self.vidx = {sg: np.where(mask & (self.vsign == sg), self.vslot, self.E) for sg in (1, -1)}
        self.vflat = self.ev * self.D + self.vpos
        # rows 0..n-1: the edges whose literal value True falsifies (sign -1); rows n..2n-1: sign +1
        self.vidx2 = np.vstack([self.vidx[-1], self.vidx[1]])
        self.vflat2 = self.vflat + self.n * self.D
        # clause side: the other edges of each edge's clause, in slot order (sentinel E pads)
        others = [[e2 for e2 in self.cslot[a] if e2 >= 0 and e2 != e] for e, a in enumerate(self.ea)]
        self.cother = np.full((max(self.K - 1, 1), self.E), self.E, int)
        for e, o in enumerate(others):
            self.cother[: len(o), e] = o
        # var side, BP: an edge's own group (the value falsifying its literal) and the other group
        own_row = np.where(self.es == 1, self.n, 0) + self.ev
        self.own_flat = own_row * self.D + self.vpos
        self.other_row = np.where(self.es == 1, 0, self.n) + self.ev
        # scratch buffers for the BP inner loop (the sentinel slot E stays 1.0)
        self._fbuf = np.ones(self.E + 1)
        self._G = np.empty((2 * self.n, self.D))
        self._pre = np.empty((2 * self.n, self.D))
        self._suf = np.empty((2 * self.n, self.D))
        self._pre[:, 0] = 1.0
        self._suf[:, -1] = 1.0

    # --- helpers -----------------------------------------------------------------------------
    #
    # Products "over the others" are prefix x suffix scans (np.cumprod is a sequential
    # accumulate), so every product is taken in one fixed order.

    def clause_excl(self, x: np.ndarray) -> np.ndarray:
        """For each edge e = (a, i): the product of x over the other edges of a (slot order)."""
        xe = np.append(x, 1.0)
        acc = xe.take(self.cother[0])
        for k in range(1, self.cother.shape[0]):
            acc *= xe.take(self.cother[k])
        return acc

    def bp_cavities(self, f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """BP's variable side: for each edge, (the cavity weight of the value falsifying its literal,
        the full weight of the other value)."""
        fb = self._fbuf
        fb[: self.E] = f
        G = np.take(fb, self.vidx2, out=self._G)
        pre, suf = self._pre, self._suf
        if self.D > 1:
            np.cumprod(G[:, :-1], axis=1, out=pre[:, 1:])
            np.cumprod(G[:, :0:-1], axis=1, out=suf[:, -2::-1])
        full = pre[:, -1] * G[:, -1]
        cav = (pre * suf).ravel()
        return cav.take(self.own_flat), full.take(self.other_row)

    def var_products(self, f: np.ndarray, sign: int) -> tuple[np.ndarray, np.ndarray]:
        """Products of f over each variable's edges with the given sign: (cavity per edge excluding
        that edge, full product per variable). Edges of the other sign count as 1."""
        G = np.append(f, 1.0)[self.vidx[sign]]
        pre = np.ones_like(G)
        pre[:, 1:] = np.cumprod(G[:, :-1], axis=1)
        full = pre[:, -1] * G[:, -1]
        cav = pre * _suffix(G)
        return cav.ravel()[self.vflat], full


    def var_both(self, f: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Both sign groups at once: (cavity per edge over the sign -1 edges, over the sign +1
        edges, full product per variable over sign -1, over sign +1). In BP the sign -1 group
        weighs value True (those literals are falsified by True), the sign +1 group value False."""
        G = np.append(f, 1.0)[self.vidx2]
        pre = np.ones_like(G)
        pre[:, 1:] = np.cumprod(G[:, :-1], axis=1)
        full = pre[:, -1] * G[:, -1]
        cav = (pre * _suffix(G)).ravel()
        return cav[self.vflat], cav[self.vflat2], full[: self.n], full[self.n:]


def _suffix(X: np.ndarray) -> np.ndarray:
    suf = np.ones_like(X)
    suf[:, :-1] = np.cumprod(X[:, :0:-1], axis=1)[:, ::-1]
    return suf


def _excl(X: np.ndarray) -> np.ndarray:
    pre = np.ones_like(X)
    pre[:, 1:] = np.cumprod(X[:, :-1], axis=1)
    return pre * _suffix(X)


def _clamp(fg: FactorGraph, fixed: dict[int, bool]) -> tuple[np.ndarray, np.ndarray]:
    """(mask of edges of fixed variables, their clamped u: 1 if the value falsifies the literal)."""
    is_fixed = np.zeros(fg.E, bool)
    val = np.zeros(fg.E)
    if fixed:
        fv = np.full(fg.n, -1, int)
        for v, b in fixed.items():
            fv[v - 1] = 1 if b else 0
        f_e = fv[fg.ev]
        is_fixed = f_e >= 0
        lit_true = ((f_e == 1) & (fg.es == 1)) | ((f_e == 0) & (fg.es == -1))
        val = np.where(is_fixed & ~lit_true, 1.0, 0.0)
    return is_fixed, val


@lru_cache(maxsize=64)
def factor_graph(cnf: CNF) -> FactorGraph:
    return FactorGraph(cnf)


def bp(fg: FactorGraph, t: int | None, fixed: dict[int, bool] | None = None, damping: float = 0.0) -> dict[str, Any]:
    """BP-t (t None = ∞). Returns p_true (P(True) per variable, 0-based array), beta, conflict
    (bool), rounds, converged, damped (BP-∞ restarted with δ = 0.5). Results are memoised on the
    formula, t, δ and the fixed values (decimation members revisit the same states); the arrays
    are read-only."""
    return _bp_cached(fg.cnf, t, tuple(sorted((fixed or {}).items())), damping)


@lru_cache(maxsize=20_000)
def _bp_cached(cnf: CNF, t: int | None, fixed_items: tuple, damping: float) -> dict[str, Any]:
    out = _bp(factor_graph(cnf), t, dict(fixed_items), damping)
    for k in ("p_true", "beta"):
        out[k].setflags(write=False)
    return out


def _bp(fg: FactorGraph, t: int | None, fixed: dict[int, bool], damping: float) -> dict[str, Any]:
    is_fixed, clamp = _clamp(fg, fixed)

    def run(delta: float, rounds_cap: int | None) -> dict[str, Any]:
        u = np.full(fg.E, 0.5)  # fixed values act like unit clauses: decisive from the first update on
        conflict = False
        rounds = 0
        converged = rounds_cap is not None
        while True:
            eta = fg.clause_excl(u)
            if rounds_cap is not None and rounds == rounds_cap:
                break
            own, other = fg.bp_cavities(1.0 - eta)
            z = own + other
            bad = z == 0
            if not conflict and bad.any() and (bad & ~is_fixed).any():
                conflict = True
            mu_viol = np.divide(own, z, out=np.full(fg.E, 0.5), where=~bad)  # μ at the value falsifying the literal
            if delta:
                mu_viol = (1.0 - delta) * mu_viol + delta * u
            new = np.where(is_fixed, clamp, mu_viol)
            rounds += 1
            change = float(np.abs(new - u).max()) if fg.E else 0.0
            u = new
            if rounds_cap is None and change < TOL:
                converged = True
                eta = fg.clause_excl(u)
                break
            if rounds_cap is None and rounds >= MAX_ROUNDS:
                eta = fg.clause_excl(u)
                break
        _, _, mp, mm = fg.var_both(1.0 - eta)
        z = mp + mm
        free = np.ones(fg.n, bool)
        for v in fixed:
            free[v - 1] = False
        if ((z == 0) & free).any():
            conflict = True
        zz = np.where(z == 0, 1.0, z)
        p_true = np.where(z == 0, 0.5, mp / zz)
        for v, b in fixed.items():
            p_true[v - 1] = 1.0 if b else 0.0
        beta = np.where(z == 0, 0.0, (mp - mm) / zz)
        return {"p_true": p_true, "beta": beta, "conflict": conflict, "rounds": rounds, "converged": converged}

    if t is not None:
        out = run(damping, t)
        out["damped"] = False
        return out
    out = run(damping, None)
    out["damped"] = damping > 0
    if not out["converged"] and damping == 0.0:
        out = run(0.5, None)
        out["damped"] = True
    return out


def wp(fg: FactorGraph, t: int | None = None) -> dict[str, Any]:
    """WP-t (E §1.3), integer warnings; t None = until a fixed point (at most 200 rounds).
    Returns H (net field per variable), contradiction (per variable), rounds."""
    u = np.zeros(fg.E, int)
    rounds = 0
    cap = MAX_ROUNDS if t is None else t + 1
    for r in range(cap):
        su = fg.es * u
        Gs = np.where(fg.vmask, su[np.maximum(fg.vslot, 0)], 0)
        tot = np.zeros(fg.n, int)
        for d in range(fg.D):
            tot = tot + Gs[:, d]
        h = tot[fg.ev] - su  # cavity field
        push_false = (h * fg.es < 0).astype(float)
        new = fg.clause_excl(push_false).astype(int)
        rounds = r + 1
        if t is None and np.array_equal(new, u):
            u = new
            break
        u = new
    su = fg.es * u
    Gs = np.where(fg.vmask, su[np.maximum(fg.vslot, 0)], 0)
    H = np.zeros(fg.n, int)
    pos = np.zeros(fg.n, int)
    neg = np.zeros(fg.n, int)
    for d in range(fg.D):
        H = H + Gs[:, d]
        pos = pos + (Gs[:, d] > 0)
        neg = neg + (Gs[:, d] < 0)
    return {"H": H, "contradiction": (pos > 0) & (neg > 0), "rounds": rounds}


def sp(fg: FactorGraph, rng: np.random.Generator, fixed: dict[int, bool] | None = None, eta0: np.ndarray | None = None,
       max_rounds: int = 100, tol: float = 1e-3) -> dict[str, Any]:
    """Survey propagation (E §1.3 `SP-t`) to convergence (max change < tol) or max_rounds.
    Returns eta (per edge), W+ / W- / W0 per variable, converged, trivial (all η < 1e-3)."""
    fixed = fixed or {}
    is_fixed, clamp = _clamp(fg, fixed)
    eta = eta0.copy() if eta0 is not None else rng.random(fg.E)
    converged = False
    rounds = 0
    for rounds in range(1, max_rounds + 1):
        cav_neg, cav_pos, full_neg, full_pos = fg.var_both(1.0 - eta)
        # for edge e at variable j: S = same-sign clauses (cavity), U = opposite-sign clauses (all)
        P_S = np.where(fg.es == 1, cav_pos, cav_neg)
        P_U = np.where(fg.es == 1, full_neg[fg.ev], full_pos[fg.ev])
        pu = (1.0 - P_U) * P_S
        ps = (1.0 - P_S) * P_U
        p0 = P_S * P_U
        z = pu + ps + p0
        r = np.where(z == 0, 0.0, pu / np.where(z == 0, 1.0, z))
        r = np.where(is_fixed, clamp, r)
        new = fg.clause_excl(r)
        # a clause satisfied by a fixed variable sends no warnings
        sat_by_fixed = np.zeros(fg.m, bool)
        sat_by_fixed[fg.ea[is_fixed & (clamp == 0.0)]] = True
        new = np.where(sat_by_fixed[fg.ea], 0.0, new)
        change = float(np.abs(new - eta).max()) if fg.E else 0.0
        eta = new
        if change < tol:
            converged = True
            break
    _, _, Pm, Pp = fg.var_both(1.0 - eta)
    wp_ = (1.0 - Pp) * Pm
    wm = (1.0 - Pm) * Pp
    w0 = Pp * Pm
    z = wp_ + wm + w0
    zz = np.where(z == 0, 1.0, z)
    free = np.ones(fg.n, bool)
    for v in fixed:
        free[v - 1] = False
    live = np.ones(fg.E, bool) & ~is_fixed
    trivial = bool(fg.E == 0 or not (eta[live] >= 1e-3).any())
    return {"eta": eta, "W+": wp_ / zz, "W-": wm / zz, "W0": np.where(z == 0, 1.0, w0 / zz), "converged": converged,
            "trivial": trivial, "rounds": rounds}


# --- unit propagation on a partial assignment ---------------------------------------------------


def propagate(cnf: CNF, values: dict[int, bool]) -> tuple[dict[int, bool], bool, list[int]]:
    """UP to a fixpoint. Returns (values, contradiction, variables it set, in order)."""
    values = dict(values)
    derived: list[int] = []
    changed = True
    while changed:
        changed = False
        for c in cnf.clauses:
            open_lits = []
            sat = False
            for l in c:
                v = values.get(abs(l))
                if v is None:
                    open_lits.append(l)
                elif v == (l > 0):
                    sat = True
                    break
            if sat:
                continue
            if not open_lits:
                return values, True, derived
            if len(open_lits) == 1:
                lit = open_lits[0]
                values[abs(lit)] = lit > 0
                derived.append(abs(lit))
                changed = True
    return values, False, derived


def _name_rank(cnf: CNF) -> dict[int, int]:
    order = sorted(range(1, cnf.n + 1), key=lambda v: label_key(cnf.var_names[v - 1]))
    return {v: i for i, v in enumerate(order)}


def answer_order(task: SatTask, cnf: CNF) -> list[int]:
    """The answer's variable order: the task's, else alphabetical (the prompts ask for it)."""
    if task.answer_order is not None:
        return [cnf.index(x) for x in task.answer_order]
    return sorted(range(1, cnf.n + 1), key=lambda v: label_key(cnf.var_names[v - 1]))


def profile(cnf: CNF, answer: Any, satisfiable: bool | None = None) -> dict[str, Any]:
    """E4 failure-profile readout of an answer: violated clauses and the category S / U / N / V
    (U = claims UNSAT; N = 1-3 violated clauses; V = more; S = a satisfying assignment)."""
    if isinstance(answer, str):
        return {"violated": None, "category": "U"}
    viol = len(S.falsified_clauses(cnf, answer))
    return {"violated": viol, "category": "S" if viol == 0 else ("N" if viol <= 3 else "V")}


def _start(task: SatTask, cnf: CNF) -> dict[int, bool]:
    return {cnf.index(k): v for k, v in task.fixed}


def _round(x: float) -> float:
    return round(float(x), 6)


# --- members --------------------------------------------------------------------------------------


@member("BP+ROUND", "E", D, "sweeps of tallies and second-order votes over neighbourhoods (t rounds), then every variable set by the sign of its graded belief; no backtracking; UNSAT only from a propagation clash")
def bp_round(task: SatTask, params: dict[str, Any]) -> Prediction:
    """BP-t + R-assign (ties -> False, E §1.3's pre-registered deterministic variant); R-sat: UNSAT
    iff a CONFLICT appears within the rounds. t = None is BP-∞. Fixed values are kept in the
    answer; with `condition` False (E6's one-pass reading of a committed output value) BP does not
    condition on them: it runs on the formula alone and the committed values overwrite its picks."""
    cnf = effective_cnf(task)
    fg = factor_graph(cnf)
    start = _start(task, cnf)
    res = bp(fg, params.get("t"), start if params.get("condition", True) else {})
    trace = {"t": params.get("t"), "rounds": res["rounds"], "converged": res["converged"], "damped": res["damped"],
             "conflict": res["conflict"]}
    if res["conflict"]:
        trace.update(profile(cnf, "UNSAT"))
        return Prediction("UNSAT", trace)
    tie = params.get("tie", False)
    values = {v + 1: (bool(b > TIE) if abs(b) > TIE else tie) for v, b in enumerate(res["beta"])}
    values.update(start)
    a = S.to_assignment(cnf, values)
    trace["ties"] = int((np.abs(res["beta"]) <= TIE).sum())
    trace.update(profile(cnf, a))
    return Prediction(a, trace)


def decimate(cnf: CNF, start: dict[int, bool], choose, rank: dict[int, int], up: bool = True) -> tuple[dict[int, bool] | None, dict[str, Any]]:
    """The decimation loop of E §1.3 (no backtracking). `choose(values)` returns (variable, value,
    info) for the next commitment, or raises _Fail. Returns (values, trace) or (None, trace)."""
    values = dict(start)
    trace: dict[str, Any] = {"commit_order": [], "propagated": 0, "fail": None}
    if up:
        values, bad, der = propagate(cnf, values)
        trace["propagated"] += len(der)
        if bad:
            trace["fail"] = {"step": 0, "why": "UP contradiction"}
            return None, trace
    step = 0
    while len(values) < cnf.n:
        step += 1
        try:
            v, val = choose(values)
        except _Fail as exc:
            trace["fail"] = {"step": step, "why": str(exc)}
            return None, trace
        values[v] = val
        trace["commit_order"].append(cnf.var_names[v - 1] + ("=T" if val else "=F"))
        if up:
            values, bad, der = propagate(cnf, values)
            trace["propagated"] += len(der)
        else:
            bad = any(all(values.get(abs(l)) is not None and values[abs(l)] != (l > 0) for l in c) for c in cnf.clauses)
        if bad:
            trace["fail"] = {"step": step, "why": "UP contradiction" if up else "falsified clause"}
            return None, trace
    return values, trace


class _Fail(Exception):
    pass


def _bp_chooser(cnf: CNF, fg: FactorGraph, t: int | None, rule: str, order: list[int], rank: dict[int, int], stats: dict,
                damping: float = 0.0):
    def choose(values: dict[int, bool]) -> tuple[int, bool]:
        res = bp(fg, t, values, damping if t is None else 0.0)
        stats["bp_runs"] += 1
        stats["damped"] += int(res["damped"])
        stats["unconverged"] += int(not res["converged"])
        if res["conflict"]:
            raise _Fail("BP conflict")
        beta = res["beta"]
        free = [v for v in range(1, cnf.n + 1) if v not in values]
        if rule == "MAX":
            v = min(free, key=lambda x: (-abs(float(beta[x - 1])), rank[x]))
        else:
            v = next(x for x in order if x not in values)
        b = float(beta[v - 1])
        return v, (b > 0) if abs(b) > 0 else True

    return choose


@member("BP-DEC", "E", D, "repeated tally -> fix one variable (the most biased, or the next in the answer order) -> simplify -> re-tally; no backtracking; a contradiction ends in UNSAT")
def bp_dec(task: SatTask, params: dict[str, Any]) -> Prediction:
    """E §1.3 BP-DEC-MAX / BP-DEC-OUT: rule MAX (argmax |β|, ties name order) or OUT (the next
    variable in the answer order); t = t_dec (None = ∞); UP after every fix; FAIL -> UNSAT
    (pre-registered). `damping` > 0 runs every BP-∞ damped from the start (no undamped first try):
    the fixed points are the same, and where undamped BP does not converge the §1.3 rule ends in
    a damped run anyway, so it only saves the wasted undamped rounds."""
    cnf = effective_cnf(task)
    fg = factor_graph(cnf)
    rank = _name_rank(cnf)
    order = answer_order(task, cnf)
    stats = {"bp_runs": 0, "damped": 0, "unconverged": 0}
    choose = _bp_chooser(cnf, fg, params.get("t"), params.get("rule", "MAX"), order, rank, stats, params.get("damping", 0.0))
    values, trace = decimate(cnf, _start(task, cnf), choose, rank, params.get("up", True))
    trace.update(stats)
    if values is None:
        trace.update(profile(cnf, "UNSAT"))
        return Prediction("UNSAT", trace)
    a = S.to_assignment(cnf, values)
    trace.update(profile(cnf, a))
    return Prediction(a, trace)


@member("SP-DEC", "E", D, "survey tallies over clusters, fix the most frozen variable, simplify, re-survey; hands over to belief-guided decimation once the surveys are trivial; no backtracking")
def sp_dec(task: SatTask, params: dict[str, Any]) -> Prediction:
    """E §1.3 SP-DEC: fix the variable with the largest |W+ − W−| to its sign, UP, re-run SP (warm
    start; random initial surveys from `seed`). When SP reaches the trivial fixed point (all η <
    1e-3) or fails to converge within `max_rounds`, hand over to BP-DEC-MAX (t_dec = ∞)."""
    cnf = effective_cnf(task)
    fg = factor_graph(cnf)
    rank = _name_rank(cnf)
    rng = np.random.default_rng(params.get("seed", 0))
    stats = {"sp_runs": 0, "sp_fixes": 0, "handover_step": None, "handover_why": None, "bp_runs": 0, "damped": 0,
             "unconverged": 0}
    state = {"eta": None, "handed": False}
    bp_choose = _bp_chooser(cnf, fg, None, "MAX", answer_order(task, cnf), rank, stats, params.get("damping", 0.0))

    def choose(values: dict[int, bool]) -> tuple[int, bool]:
        if not state["handed"]:
            res = sp(fg, rng, values, state["eta"], params.get("max_rounds", 100))
            stats["sp_runs"] += 1
            state["eta"] = res["eta"]
            if res["trivial"] or not res["converged"]:
                state["handed"] = True
                stats["handover_step"] = stats["sp_fixes"] + 1
                stats["handover_why"] = "trivial fixed point" if res["trivial"] else "SP did not converge"
            else:
                bias = res["W+"] - res["W-"]
                free = [v for v in range(1, cnf.n + 1) if v not in values]
                v = min(free, key=lambda x: (-abs(float(bias[x - 1])), rank[x]))
                stats["sp_fixes"] += 1
                b = float(bias[v - 1])
                return v, (b > 0) if b != 0 else True
        return bp_choose(values)

    values, trace = decimate(cnf, _start(task, cnf), choose, rank, True)
    trace.update(stats)
    if values is None:
        trace.update(profile(cnf, "UNSAT"))
        return Prediction("UNSAT", trace)
    a = S.to_assignment(cnf, values)
    trace.update(profile(cnf, a))
    return Prediction(a, trace)


def dpll_static(cnf: CNF, start: dict[int, bool], order: list[int], value: dict[int, bool],
                budget: int | None) -> tuple[dict[int, bool] | None, dict[str, Any], bool]:
    """Chronological DPLL with UP, a static variable order and a static first value per variable.
    Nodes = decisions + flips (D/F §1.2). Returns (values or None, trace, exhausted)."""
    trace = {"nodes": 0, "decisions": 0, "flips": 0, "conflicts": 0}
    A, conflict, _ = propagate(cnf, dict(start))
    best = dict(start) if conflict else A
    trail: list[tuple[int, bool, bool, dict[int, bool]]] = []

    def all_sat(vals: dict[int, bool]) -> bool:
        return all(any(vals.get(abs(l)) == (l > 0) for l in c) for c in cnf.clauses)

    while True:
        if not conflict and all_sat(A):
            return A, trace, False
        if budget is not None and trace["nodes"] >= budget:
            return best, trace, True
        if conflict:
            trace["conflicts"] += 1
            while trail and trail[-1][2]:
                trail.pop()
            if not trail:
                return None, trace, False
            var, val, _, before = trail.pop()
            trail.append((var, not val, True, before))
            A, conflict, _ = propagate(cnf, {**before, var: not val})
            trace["flips"] += 1
        else:
            v = next(x for x in order if x not in A)
            trail.append((v, value[v], False, A))
            A, conflict, _ = propagate(cnf, {**A, v: value[v]})
            trace["decisions"] += 1
        trace["nodes"] += 1
        if not conflict:
            best = A


@member("DPLL-VALUE", "E", D, "search with tentative assignments whose values are justified by a static score (neighbours' tendencies for E-in-D); propagation; backtracking on conflict")
def dpll_value(task: SatTask, params: dict[str, Any]) -> Prediction:
    """DPLL with a static value rule and variable order.

    value BP (E-in-D, E §1.3): BP-t (default t = 2) on the stated formula once; try sign(β) first
    (tie True); variables by |β| descending (ties name order). value FIRST: the sign of the
    variable's first mention; variables in first-mention order. Budget b (None = complete); when
    it runs out, the last conflict-free state completed by the value rule (a SAT claim)."""
    cnf = effective_cnf(task)
    rank = _name_rank(cnf)
    mode = params.get("value", "BP")
    if mode == "BP":
        res = bp(factor_graph(cnf), params.get("t", 2))
        beta = res["beta"]
        value = {v: (float(beta[v - 1]) > 0) if float(beta[v - 1]) != 0 else True for v in range(1, cnf.n + 1)}
        order = sorted(range(1, cnf.n + 1), key=lambda v: (-abs(float(beta[v - 1])), rank[v]))
    elif mode == "FIRST":
        first: dict[int, bool] = {}
        for c in cnf.clauses:
            for l in c:
                first.setdefault(abs(l), l > 0)
        value = {v: first.get(v, True) for v in range(1, cnf.n + 1)}
        mention = cnf.mention_order()
        order = mention + [v for v in range(1, cnf.n + 1) if v not in mention]
    else:
        raise ValueError(f"unknown value rule {mode!r}")
    values, trace, exhausted = dpll_static(cnf, _start(task, cnf), order, value, params.get("b"))
    trace["exhausted"] = exhausted
    if values is None:
        trace.update(profile(cnf, "UNSAT"))
        return Prediction("UNSAT", trace)
    full = {v: values.get(v, value[v]) for v in range(1, cnf.n + 1)}
    a = S.to_assignment(cnf, full)
    trace.update(profile(cnf, a))
    return Prediction(a, trace)


def walk_fast(cnf: CNF, values: dict[int, bool], flips: int, p: float, pick: str, rng: np.random.Generator) -> dict[int, bool]:
    """`sat.walk_run` (D/F `WALK-k`) with the falsified clauses kept incrementally: the same moves
    and the same random draws, so the same final assignment (tests check it against walk_run)."""
    vals = dict(values)
    occ: dict[int, list[tuple[int, bool]]] = {v: [] for v in range(1, cnf.n + 1)}
    for i, c in enumerate(cnf.clauses):
        for l in c:
            occ[abs(l)].append((i, l > 0))
    true_count = [sum(1 for l in c if vals[abs(l)] == (l > 0)) for c in cnf.clauses]
    falsified = {i for i, t in enumerate(true_count) if t == 0}
    vars_of = [list(dict.fromkeys(abs(l) for l in c)) for c in cnf.clauses]

    def breaks(u: int) -> int:
        mine: dict[int, int] = {}
        for i, positive in occ[u]:
            if vals[u] == positive:
                mine[i] = mine.get(i, 0) + 1
        return sum(1 for i, k in mine.items() if true_count[i] == k)

    for _ in range(flips):
        if not falsified:
            break
        order = sorted(falsified)
        ci = order[0] if pick == "FIRST" else order[int(rng.integers(len(order)))]
        c = cnf.clauses[ci]
        us = vars_of[ci]
        bs = [breaks(u) for u in us]
        if 0 in bs:
            u = us[bs.index(0)]
        elif rng.random() < p:
            u = abs(c[int(rng.integers(len(c)))])
        else:
            u = us[bs.index(min(bs))]
        for i, positive in occ[u]:
            if vals[u] == positive:
                true_count[i] -= 1
                if true_count[i] == 0:
                    falsified.add(i)
            else:
                if true_count[i] == 0:
                    falsified.discard(i)
                true_count[i] += 1
        vals[u] = not vals[u]
    return vals


@member("WALK-ASSIGN", "F", D, "a full candidate, then repeated local flips of variables in violated clauses; never certifies UNSAT", deterministic=False)
def walk_assign(task: SatTask, params: dict[str, Any]) -> Prediction:
    """WalkSAT/SKC (`sat.walk_run`'s moves, via `walk_fast`; D/F `WALK-k`) from `runs` seeded uniformly random starts, k =
    `flips`; the prediction is the distribution of the final assignments (solutions and near
    misses alike). It never answers UNSAT."""
    cnf = effective_cnf(task)
    flips, runs = params.get("flips", 200), params.get("runs", 20)
    p, pick = params.get("p", 0.5), params.get("pick", "RANDOM")
    rng = np.random.default_rng(params.get("seed", 0))
    start = _start(task, cnf)
    if start:
        raise ValueError("WALK-ASSIGN does not take fixed values")
    counts: dict[str, int] = {}
    solved = 0
    viol_total = 0
    for _ in range(runs):
        vals = {v: bool(rng.integers(2)) for v in range(1, cnf.n + 1)}
        vals = walk_fast(cnf, vals, flips, p, pick, rng)
        a = S.to_assignment(cnf, vals)
        nv = len(S.falsified_clauses(cnf, a))
        solved += nv == 0
        viol_total += nv
        k = assignment_key(a)
        counts[k] = counts.get(k, 0) + 1
    dist = {k: c / runs for k, c in sorted(counts.items())}
    trace = {"flips": flips, "runs": runs, "p": p, "pick": pick, "success_rate": solved / runs,
             "mean_violated": viol_total / runs, "distinct": len(counts)}
    return Prediction(None, trace, dist)


@member("RANDOM-ASSIGN", "H", D, "no procedure determines the answer: a uniformly random assignment, never UNSAT", deterministic=False)
def random_assign(task: SatTask, params: dict[str, Any]) -> Prediction:
    """A uniformly random assignment ("SAT" = a random witness, as RANDOM's SAT outcome is read on
    witness channels); never UNSAT."""
    return Prediction(None, {"set_valued": False}, {"SAT": 1.0})


@member("NOISY-EXACT-W", "nuisance", D, "systematic search with sporadic evaluation slips; errors symmetric", deterministic=False)
def noisy_exact_w(task: SatTask, params: dict[str, Any]) -> Prediction:
    """NOISY-EXACT on a witness channel (READ variant): with eps = (1 - (1-p)^m)/2 the decision
    slips. SAT item: a solution (EXACT's set, "_exact") w.p. 1 - eps, UNSAT w.p. eps. UNSAT item:
    UNSAT w.p. 1 - eps, a random witness ("SAT") w.p. eps."""
    cnf = effective_cnf(task)
    p = params.get("p", 0.01)
    eps = 0.5 * (1 - (1 - p) ** cnf.m)
    sat = S.solve(cnf, task.fixed_dict()) is not None
    dist = {"_exact": 1 - eps, "UNSAT": eps} if sat else {"UNSAT": 1 - eps, "SAT": eps}
    return Prediction(None, {"variant": "READ", "L": cnf.m, "eps": round(eps, 6)}, dist)
