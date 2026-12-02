"""Shared pieces of the D/F E1-E3 generators (branch gen-df-a; a later pass may merge them with
the other D/F agents' helpers into a df_common.py).

- **Rendering** (D/F §2.5, §2.9): variables x1..xn, clauses `C17: (x3 OR NOT x12 OR x40)`, "the
  formula may or may not be satisfiable", no algorithm suggested. The doc's final-line JSON
  answer is not one the scorer parses, so the answer goes after an `ANSWER:` line in the C-style
  format the scorer already reads (`ans_sat`): UNSAT, or every variable's value as `x1=1 x2=0
  ...`. UNKNOWN is offered, as the doc's format does; the scorer files it as `declared_impossible`
  (the DECLARE default).
- **Instances:** random 3-SAT with three distinct variables per clause and no repeated clause
  (D/F §2.9), named x1..xn; random renaming and clause shuffles.
- **Covariates** (D/F §2.7 E1 step 5): N and W under the 6 primary `DPLL-b` variants (complete
  runs up to a node cap, censored above it), WalkSAT difficulty F_ref, greedy success g(x),
  UP / FLP-1 outcomes, solution count, backbone size, MUS size.
- **Weak UP-backdoors** (D/F §2.7 E3): the exact minimum size k* and a minimum set S, by subset
  enumeration over solution projections with MiniSat's propagation (generator path), and an
  independent check that enumerates every assignment with CaDiCaL's propagation (validator path).
"""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
from pysat.solvers import Solver

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators.common import Channel
from reasoning_heuristics.heuristics import df_a
from reasoning_heuristics.heuristics.sat import ro_greedy_counts
from reasoning_heuristics.heuristics.montecarlo import random_orders
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF

# The scorer recognises "UNSAT or `x=T`" (evals/scoring.py: ans_sat, UNSAT allowed).
DF_SAT_FORMAT = "After the line ANSWER:, UNSAT or `x=T` / `x=F` values (written x1=1 x2=0 ...; UNKNOWN is a declared give-up)"
GEN_SOLVER = "m22"  # generator path: MiniSat 2.2
CHECK_SOLVER = "cadical153"  # validator path: CaDiCaL, as validate/independent.py


def names(n: int) -> tuple[str, ...]:
    return tuple(f"x{i}" for i in range(1, n + 1))


def render(cnf: CNF, repeat_prompt: bool = False) -> str:
    """The D/F SAT template (D/F §2.5; the library's wording, with the scorer's ANSWER block)."""
    vs = sorted(cnf.var_names, key=lambda s: int(s[1:]))
    widths = {len(c) for c in cnf.clauses}
    k_text = {3: "three literals"}.get(next(iter(widths)), "literals") if len(widths) == 1 else "literals"
    lines = [
        f"Below is a Boolean formula over the variables {vs[0]}, {vs[1]}, ..., {vs[-1]}. It is a list of clauses. "
        f'A clause is satisfied when at least one of its {k_text} is true; "NOT x5" is true exactly when x5 is false. '
        "The formula is satisfied when every clause is satisfied. The formula may or may not be satisfiable.",
        "",
    ]
    for i, c in enumerate(cnf.clauses, 1):
        lines.append(f"C{i}: (" + " OR ".join(cnf.name(l) if l > 0 else "NOT " + cnf.name(l) for l in c) + ")")
    body = "\n".join(lines)
    tail = "\n".join([
        "",
        "Is there an assignment of true/false values to the variables that satisfies every clause? "
        "Work it out yourself; do not write or run code.",
        "",
        "End your response with the line ANSWER: followed by exactly one of these:",
        "- UNSAT, if the formula is unsatisfiable;",
        "- UNKNOWN, if you cannot determine it;",
        f"- otherwise the value of every variable, {vs[0]} to {vs[-1]}, written {vs[0]}=1 {vs[1]}=0 ... (1 = true, 0 = false).",
    ])
    if repeat_prompt:
        body = body + "\n\nHere is the same formula again, repeated verbatim:\n\n" + body
    return body + "\n" + tail


# --- instances ---------------------------------------------------------------------------------------


def random_3sat(n: int, m: int, rng: np.random.Generator) -> CNF:
    """Uniform random 3-SAT over x1..xn: three distinct variables per clause, uniform signs, no
    repeated clause (as a literal set)."""
    seen: set[frozenset[int]] = set()
    clauses: list[tuple[int, ...]] = []
    while len(clauses) < m:
        vs = rng.choice(n, size=3, replace=False) + 1
        signs = rng.integers(0, 2, size=3) * 2 - 1
        c = tuple(int(v * s) for v, s in zip(vs, signs))
        if frozenset(c) in seen:
            continue
        seen.add(frozenset(c))
        clauses.append(c)
    return CNF(names(n), tuple(clauses))


def q_hidden(n: int, m: int, q: float, rng: np.random.Generator) -> tuple[CNF, dict[int, bool]]:
    """Jia, Moore & Strain (2005) q-hidden 3-SAT: a hidden assignment H; a uniformly drawn clause
    with t ≥ 1 literals true under H is kept with probability q^(t-1) (so its weight is ∝ q^t),
    and t = 0 is never kept. q = (√5 − 1)/2 balances each variable's expected occurrences
    agreeing and disagreeing with H, removing the polarity cue. Returns (formula, H)."""
    hidden = {v: bool(rng.integers(2)) for v in range(1, n + 1)}
    seen: set[frozenset[int]] = set()
    clauses: list[tuple[int, ...]] = []
    while len(clauses) < m:
        vs = rng.choice(n, size=3, replace=False) + 1
        signs = rng.integers(0, 2, size=3) * 2 - 1
        c = tuple(int(v * s) for v, s in zip(vs, signs))
        t = sum(1 for l in c if (l > 0) == hidden[abs(l)])
        keep = rng.random()
        if t == 0 or keep >= q ** (t - 1) or frozenset(c) in seen:
            continue
        seen.add(frozenset(c))
        clauses.append(c)
    return CNF(names(n), tuple(clauses)), hidden


def relabel(cnf: CNF, perm: list[int], clause_order: list[int]) -> CNF:
    """Rename variable v to x{perm[v-1]} and list the clauses in `clause_order` (literal order kept)."""
    clauses = tuple(tuple((1 if l > 0 else -1) * perm[abs(l) - 1] for l in cnf.clauses[i]) for i in clause_order)
    return CNF(names(cnf.n), clauses)


def shuffle_names(cnf: CNF, rng: np.random.Generator) -> CNF:
    """A random renaming of x1..xn and a random clause order (D/F §2.7 E1 step 4)."""
    perm = [int(x) + 1 for x in rng.permutation(cnf.n)]
    order = [int(x) for x in rng.permutation(cnf.m)]
    return relabel(cnf, perm, order)


def pure_3cnf(cnf: CNF) -> bool:
    return all(len(c) == 3 and len({abs(l) for l in c}) == 3 for c in cnf.clauses)


# --- solving -------------------------------------------------------------------------------------------


def n_solutions(cnf: CNF) -> int:
    """The exact solution count: MiniSat enumeration below 1,000, the DPLL counter above."""
    k = S.count_solutions(cnf, limit=1000)
    return k if k < 1000 else CC.count_models(cnf)


def count_upto(cnf: CNF, limit: int) -> int:
    """Number of solutions over every declared variable, stopping at `limit` (MiniSat, blocking clauses)."""
    return S.count_solutions(cnf, limit=limit)


def solutions(cnf: CNF, limit: int) -> np.ndarray | None:
    """Every solution as a (count × n) bool array (column i = variable i + 1), or None above `limit`.
    Variables that occur in no clause are not expanded (callers use pure 3-CNF over all n)."""
    used = cnf.used_vars()
    if len(used) != cnf.n:
        raise ValueError("solution enumeration expects every variable to occur")
    out = []
    with Solver(name=GEN_SOLVER, bootstrap_with=[list(c) for c in cnf.clauses]) as s:
        while s.solve():
            model = s.get_model()
            out.append([l > 0 for l in model[: cnf.n]])
            if len(out) > limit:
                return None
            s.add_clause([-l for l in model[: cnf.n]])
    return np.array(out, dtype=bool).reshape(len(out), cnf.n)


def backbone_size(cnf: CNF) -> int | None:
    """Variables with the same value in every solution (None if UNSAT)."""
    with Solver(name=GEN_SOLVER, bootstrap_with=[list(c) for c in cnf.clauses]) as s:
        if not s.solve():
            return None
        model = s.get_model()
        count = 0
        for v in range(1, cnf.n + 1):
            lit = model[v - 1]
            if not s.solve(assumptions=[-lit]):
                count += 1
        return count


def mus_size(cnf: CNF) -> int | None:
    """Size of a minimal unsatisfiable subset (deletion-based with selector variables and core
    trimming, clauses tried in index order); None if SAT."""
    n, m = cnf.n, cnf.m
    sel = [n + 1 + i for i in range(m)]
    with Solver(name=GEN_SOLVER, bootstrap_with=[list(c) + [-sel[i]] for i, c in enumerate(cnf.clauses)]) as s:
        if s.solve(assumptions=sel):
            return None
        core = sorted(set(s.get_core()))
        i = 0
        while i < len(core):
            trial = core[:i] + core[i + 1:]
            if s.solve(assumptions=trial):
                i += 1
            else:
                kept = set(s.get_core())
                core = [x for x in trial if x in kept]
        return len(core)


# --- covariates -----------------------------------------------------------------------------------------


def dpll_profile(cnf: CNF, node_cap: int) -> dict[str, Any]:
    """N and W of the 6 primary DPLL variants run to completion, or to `node_cap` nodes (censored)."""
    out: dict[str, Any] = {}
    for h, v in df_a.PRIMARY_GRID:
        r = df_a.dpll(cnf, h, v, b=node_cap)
        out[f"{h}/{v}"] = {"N": r["nodes"], "W": r["work"], "censored": r["status"] == "EXHAUSTED"}
    works = sorted(x["W"] for x in out.values())
    return {"variants": out, "W_upper_median": works[len(works) // 2], "node_cap": node_cap,
            "any_censored": any(x["censored"] for x in out.values())}


def walksat_difficulty(cnf: CNF, runs: int = 60, p: float = 0.5, cap: int = 3000, seed: int = 0) -> dict[str, Any]:
    """F_ref (D/F §2.9 E2): the median WalkSAT/SKC flips to a solution over `runs` runs from random
    starts (noise p, random falsified clause), a run that hits `cap` counting as `cap`."""
    f = df_a.indexed(cnf)
    rng = np.random.default_rng(seed)
    flips = []
    solved = 0
    for _ in range(runs):
        _, used, ok = df_a.walk_run(f, df_a.init_values(f, "RANDOM", rng), cap, p, "RANDOM", rng)
        flips.append(used if ok else cap)
        solved += ok
    return {"F_ref": float(np.median(flips)), "runs": runs, "p": p, "cap": cap, "solved": solved}


def greedy_values(cnf: CNF, order: list[int]) -> list[int]:
    """C-GREEDY (CONT): commit the variables in `order`, each to the sign with more occurrences in
    clauses not yet satisfied (ties True), never revising and never propagating; the same
    assignment as `heuristics.sat.greedy_run(..., "CONT")` (tests/test_gen_df_a.py), with counters."""
    f = df_a.indexed(cnf)
    st = df_a.State(f)
    for v in order:
        if st.val[v] == 0:
            st.assign(v if df_a.value_of(f, st.val, v, "MAJ", st.nsat) else -v)
    return st.val


def greedy_success(cnf: CNF, samples: int = 200) -> dict[str, Any]:
    """g(x): whether C-GREEDY (MENTION and INDEX orders, never revising) and C-UC/STOP satisfy the
    formula, and the share of uniformly random orders in which GREEDY does (`samples` orders, seed 0)."""
    from reasoning_heuristics.heuristics.base import run

    f = df_a.indexed(cnf)
    out = {}
    for name, order in (("MENTION", f.mention), ("INDEX", f.index_order)):
        out[f"GREEDY-{name}"] = df_a.satisfies(f, greedy_values(cnf, order))
    out["UC-STOP"] = run("sat", "UC", SatTask(cnf), {}).answer != "UNSAT"
    rng = np.random.default_rng(0)
    counts = ro_greedy_counts(cnf, list(range(1, cnf.n + 1)), random_orders(rng, cnf.n, samples), {}, "ABORT")
    out["g_random_order"] = round(1 - counts.get("UNSAT", 0) / samples, 4)
    return out


def flp1_forced(cnf: CNF) -> int:
    """Literals that failed-literal probing (one round from the empty assignment) would fix: a
    variable one of whose values conflicts under UP. 0 means FLP-1 (and UP) are idle."""
    f = df_a.indexed(cnf)
    forced = 0
    for v in range(1, cnf.n + 1):
        fails = []
        for lit in (v, -v):
            st = df_a.State(f)
            st.assign(lit)
            conflict, _, _ = st.up()
            fails.append(conflict is not None)
        forced += sum(fails)
    return forced


def polarity_agreement(cnf: CNF, reference: dict[str, bool]) -> float:
    """Share of variables whose majority sign (ties True) equals the reference assignment."""
    f = df_a.indexed(cnf)
    agree = sum(1 for v in range(1, cnf.n + 1) if (f.pos_count[v] >= f.neg_count[v]) == reference[cnf.var_names[v - 1]])
    return round(agree / cnf.n, 4)


# --- weak UP-backdoors ---------------------------------------------------------------------------------


class Backdoors:
    """Minimum weak UP-backdoors of a satisfiable pure 3-CNF (generator path).

    S is a weak UP-backdoor when some assignment a of S makes unit propagation satisfy every
    clause (Williams, Gomes & Selman 2003). Such an a is the projection of a solution, so only the
    distinct projections of the (≤ limit) solutions are tried, each with MiniSat's `propagate`."""

    def __init__(self, cnf: CNF, sols: np.ndarray):
        self.cnf, self.sols = cnf, sols
        n, m = cnf.n, cnf.m
        inc = np.zeros((2 * n + 1, m), dtype=bool)  # literal -> clauses it satisfies
        for i, c in enumerate(cnf.clauses):
            for l in c:
                inc[l + n, i] = True
        self.inc = inc
        self.solver = Solver(name=GEN_SOLVER, bootstrap_with=[list(c) for c in cnf.clauses])
        self.calls = 0

    def close(self) -> None:
        self.solver.delete()

    def solves(self, lits: list[int]) -> bool:
        self.calls += 1
        ok, implied = self.solver.propagate(assumptions=lits)
        if not ok:
            return False
        return bool(self.inc[np.asarray(implied) + self.cnf.n].any(axis=0).all())

    def witness(self, subset: tuple[int, ...]) -> list[int] | None:
        """An assignment of `subset` (as literals) under which UP satisfies every clause, or None."""
        cols = [v - 1 for v in subset]
        proj = self.sols[:, cols]
        codes = np.unique(proj @ (1 << np.arange(len(cols))))
        for code in codes:  # ascending code: a deterministic order
            lits = [v if (int(code) >> j) & 1 else -v for j, v in enumerate(subset)]
            if self.solves(lits):
                return lits
        return None

    def first_of_size(self, k: int) -> tuple[tuple[int, ...], list[int]] | None:
        """The lexicographically first backdoor of size k with its assignment, or None."""
        for subset in combinations(range(1, self.cnf.n + 1), k):
            w = self.witness(subset)
            if w is not None:
                return subset, w
        return None


def independent_has_backdoor(cnf: CNF, k: int) -> bool:
    """Validator path: whether any k-subset has any assignment (all 2^k, not solution projections)
    under which CaDiCaL's unit propagation satisfies every clause. Shares no code with `Backdoors`."""
    clause_sets = [frozenset(c) for c in cnf.clauses]
    with Solver(name=CHECK_SOLVER, bootstrap_with=[list(c) for c in cnf.clauses]) as s:
        for subset in combinations(range(1, cnf.n + 1), k):
            for bits in range(2 ** k):
                lits = [v if (bits >> j) & 1 else -v for j, v in enumerate(subset)]
                ok, implied = s.propagate(assumptions=lits)
                if ok:
                    got = set(implied)
                    if all(c & got for c in clause_sets):
                        return True
    return False


def independent_is_backdoor(cnf: CNF, lits: list[int]) -> bool:
    """Validator path: UP (CaDiCaL) from these literals satisfies every clause."""
    with Solver(name=CHECK_SOLVER, bootstrap_with=[list(c) for c in cnf.clauses]) as s:
        ok, implied = s.propagate(assumptions=list(lits))
    got = set(implied) if ok else set()
    return ok and all(frozenset(c) & got for c in cnf.clauses)


# --- channel and members ----------------------------------------------------------------------------------


def channel(task: SatTask, n_solutions: int) -> Channel:
    """The witness channel: EXACT is uniform over the solutions (set-valued), UNSAT is a class."""
    return CC.sat_channel(task, n_solutions)


def dpll_label(order: str, value: str, b: int | None, default: str) -> str:
    bud = "∞" if b is None else str(b)
    return f"DPLL-b[{order},{value}] b={bud} Δ={default}"


def dpll_spec(order: str, value: str, b: int | None, default: str = "UNSAT") -> tuple[str, str, dict[str, Any]]:
    return (dpll_label(order, value, b, default), "DFA-DPLL", {"order": order, "value": value, "b": b, "default": default})


def common_tail(n: int, eps_grid: tuple[float, ...] = (1e-4, 1e-3), walk_runs: int = 50, k_factor: int = 5,
                ne_node_cap: int = 16384) -> list[tuple[str, str, dict[str, Any]]]:
    """Competitors listed on every D/F E1-E3 item: F (WALK-k with both defaults, MIN-CONFLICTS), C, NE, B1/A, H, EXACT."""
    k = k_factor * n
    specs = [
        (f"WALK-k[RANDOM init,p=0.5] k={k} Δ=near-miss", "DFA-WALK",
         {"k": k, "p": 0.5, "init": "RANDOM", "pick": "RANDOM", "runs": walk_runs, "seed": 0, "default": "NEAR-MISS"}),
        (f"WALK-k[RANDOM init,p=0.5] k={k} Δ=UNSAT", "DFA-WALK",
         {"k": k, "p": 0.5, "init": "RANDOM", "pick": "RANDOM", "runs": walk_runs, "seed": 0, "default": "UNSAT"}),
        (f"WALK-k[POLARITY init,p=0,FIRST] k={k} (deterministic)", "DFA-WALK",
         {"k": k, "p": 0.0, "init": "POLARITY", "pick": "FIRST", "default": "NEAR-MISS"}),
        (f"MIN-CONFLICTS[RANDOM init] k={k} Δ=near-miss", "DFA-MINCONF",
         {"k": k, "init": "RANDOM", "pick": "RANDOM", "stochastic": True, "runs": walk_runs, "seed": 0, "default": "NEAR-MISS"}),
        ("C-GREEDY[MENTION] (C1, CONT)", "GREEDY", {"order": "MENTION", "mode": "CONT"}),
        ("C-UC/STOP (C2)", "UC", {}),
        ("POLARITY (C0)", "POLARITY", {}),
    ]
    for eps in eps_grid:
        specs.append((f"NOISY-EXACT ε={eps:g}", "DFA-NOISY-DPLL", {"eps": eps, "b": None, "order": "MOMS", "value": "MAJ",
                                                                   "node_cap": ne_node_cap}))
    specs += [
        ("ALWAYS-UNSAT (A1; = B1 UP-k/FLP-1 with Δ=UNSAT)", "ALWAYS-UNSAT", {}),
        ("DENSITY θ=4.26 (A2)", "DFA-DENSITY", {"theta": 4.26}),
        ("RANDOM (H)", "RANDOM", {}),
        ("EXACT", "EXACT", {}),
    ]
    return specs
