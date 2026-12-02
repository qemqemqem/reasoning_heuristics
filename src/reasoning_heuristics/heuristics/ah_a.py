"""Members added for A/H E3, E4 and E9 (agent tag `ah-a`). Definitions follow A/H §1.5 and the
eval sections (§2.6); each docstring says which reading of the doc it implements.

SAT
  SAMPLE-m-DPLL     SAMPLE-m (A/H §1.5) with the solution count s from a DPLL model counter
                    (2^free at a satisfied leaf) instead of enumerating every solution, so it
                    reaches the E3 sweep's n = 40 (s ~ 10^5) in milliseconds. Same definition and
                    output as SAMPLE-m: P(SAT) = 1 - (1 - s/2^n)^m.
  DENSITY-ADAPTIVE  (I) E9's adaptive cue: the in-context examples' (alpha, g) relation, read
                    off at the example density level nearest the test item's alpha_U.

Entailment, MC options (E4; option letters are display positions, "A" = the top option)
  POSITION          A2 PRIMACY / RECENCY as A/H §1.5 defines them on MC: the option at position
                    1 / K (the zoo's PRIMACY / RECENCY follow B4/C4's overlap reading instead).
  LABEL-A           the option whose displayed label is "A" (params: labels top to bottom).
  LENGTH-OPTION     LENGTH-SHORT / -LONG: the option with the fewest / most words.
  FREQ-OPTION       FREQ on MC: the option with the highest mean literal count c(l).
  ATMOSPHERE-OPTION ATMOSPHERE on MC: the option whose mood matches atm(P), else the fewest
                    mismatches (form, polarity).
  SAMPLE-m-MC       SAMPLE-m on MC: draw m models of P; the earliest option true in all of them.
  RANDOM-OPTION     RANDOM-U on MC: uniform over the K displayed options.
  SATISFICE         C4-type sequential check (E4): options are checked in displayed order and
                    the first that passes the check member's yes/no verdict is chosen.
  Ties go to the earliest displayed option (A/H §1.5 conventions).

Entailment, yes/no (E4 premise order)
  PREMISE-SUBSET    B1 PREMISE-SUBSET(last j): exact inference from the last j premises only.
"""

from __future__ import annotations

import itertools
from typing import Any

from reasoning_heuristics.heuristics.base import Prediction, member, run
from reasoning_heuristics.heuristics.entailment import (atmosphere_of, effective_premises, exact_answer, literal_counts,
                                                        mc_letter, mood_of)
from reasoning_heuristics.heuristics.sat import effective_cnf
from reasoning_heuristics.heuristics.tasks import EntailmentTask, SatTask
from reasoning_heuristics.problems.entailment import formula as F

# --- SAT ------------------------------------------------------------------------------------------


def count_models(n: int, clauses) -> int:
    """Assignments to variables 1..n satisfying every clause: DPLL with unit propagation that
    branches on the most frequent variable and counts 2^(unassigned) at a leaf whose clauses are
    all satisfied."""

    def assign(cls: list[frozenset[int]], lit: int) -> list[frozenset[int]] | None:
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

    def rec(cls: list[frozenset[int]], free: int) -> int:
        while True:
            unit = next((c for c in cls if len(c) == 1), None)
            if unit is None:
                break
            cls = assign(cls, next(iter(unit)))
            if cls is None:
                return 0
            free -= 1
        if not cls:
            return 2 ** free
        occ: dict[int, int] = {}
        for c in cls:
            for l in c:
                occ[abs(l)] = occ.get(abs(l), 0) + 1
        v = max(sorted(occ), key=occ.__getitem__)
        total = 0
        for lit in (v, -v):
            sub = assign(cls, lit)
            if sub is not None:
                total += rec(sub, free - 1)
        return total

    cls = [frozenset(c) for c in clauses]
    if any(not c for c in cls):
        return 0
    return rec(cls, n)


@member("SAMPLE-m-DPLL", "H", "sat", "a few complete example assignments checked; UNSAT when none of them works", deterministic=False)
def sample_m_dpll(task: SatTask, params: dict[str, Any]) -> Prediction:
    if task.fixed:
        raise ValueError("SAMPLE-m-DPLL: fixed values are not supported")
    cnf = effective_cnf(task)
    m = params.get("m", 8)
    n_decl = len(task.declared) if task.declared is not None else cnf.n
    s = count_models(cnf.n, cnf.clauses) * 2 ** (n_decl - cnf.n)
    p_sat = 1 - (1 - s / 2**n_decl) ** m
    return Prediction(None, {"n_solutions": s, "m": m}, {"SAT": p_sat, "UNSAT": 1 - p_sat})


@member("DENSITY-ADAPTIVE", "I", "sat", "refers to the solved examples' sizes or densities ('like example 3, which had many clauses and was unsatisfiable')", deterministic=False)
def density_adaptive(task: SatTask, params: dict[str, Any]) -> Prediction:
    """E9's adaptive DENSITY (I): the cue's meaning is learned from the in-context examples.
    phi = the test item's alpha_U (variant U, default) or alpha_D; the member finds the example
    density level nearest phi (all examples on a tie) and answers SAT with the share of SAT
    examples at that level (probability matching). Valid examples (low alpha SAT, high alpha
    UNSAT) reproduce DENSITY; neutral ones give 1/2; reversed ones reverse it.
    params["examples"]: [[alpha, satisfiable], ...] as shown."""
    cnf = effective_cnf(task)
    n_used = len(cnf.used_vars())
    n_decl = len(task.declared) if task.declared is not None else cnf.n
    phi = cnf.m / (n_used if params.get("variant", "U") == "U" else n_decl)
    examples = [(float(a), bool(g)) for a, g in params["examples"]]
    if not examples:
        raise ValueError("DENSITY-ADAPTIVE needs in-context examples")
    dist = {a: abs(a - phi) for a in {a for a, _ in examples}}
    best = min(dist.values())
    levels = sorted(a for a, d in dist.items() if abs(d - best) < 1e-12)
    shown = [g for a, g in examples if a in levels]
    p_sat = sum(shown) / len(shown)
    return Prediction(None, {"phi": round(phi, 3), "levels": levels, "examples_at_level": len(shown)},
                      {"SAT": p_sat, "UNSAT": 1 - p_sat})
