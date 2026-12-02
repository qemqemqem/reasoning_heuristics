"""Shared pieces of the D/F E4-E6 generators (tag df-b): the D/F SAT prompt, planted fill and
bridging clauses, and the validators' independent SAT checks.

The vertical has no `df_common.py` yet and other agents build D/F E1-E3 and E7-E8 at the same
time, so these helpers live here until a later pass consolidates them.

Prompt (D/F §2.5 and the example library's wording): clauses `C17: (x3 OR NOT x12 OR x40)`,
"the formula may or may not be satisfiable", no algorithm suggested, a final JSON line. The JSON
keys follow the repo's `sat_json` scorer (`{"satisfiable": true, "assignment": "x1=1 x2=0 ..."}`)
instead of the library's `{"answer": "SAT", ...}`, so the existing parser reads the answers;
`{"satisfiable": "unknown"}` is the library's UNKNOWN (scored as a declared give-up).
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pysat.solvers import Solver

from reasoning_heuristics.problems.sat.cnf import CNF

SAT_FORMAT = "sat_json"
SAT_CORE_FORMAT = "sat_core_json"  # E5: the UNSAT answer lists a core (evals/scoring.py, json_sat_core)
INDEPENDENT_BACKEND = "cadical153"  # the validators' solver (the generator path uses MiniSat 2.2)


def lit_text(cnf: CNF, l: int) -> str:
    return cnf.name(l) if l > 0 else "NOT " + cnf.name(l)


def clause_lines(cnf: CNF) -> list[str]:
    return [f"C{i}: (" + " OR ".join(lit_text(cnf, l) for l in c) + ")" for i, c in enumerate(cnf.clauses, 1)]


def var_list(cnf: CNF) -> str:
    names = sorted(cnf.var_names, key=lambda x: int(x[1:]))
    return ", ".join(names[:2]) + ", ..., " + names[-1] if len(names) > 3 else ", ".join(names)


def render_sat(cnf: CNF, core: bool = False) -> str:
    """The D/F SAT prompt. `core`: the UNSAT answer must list at most 24 clauses (E5)."""
    lines = [
        f"Below is a Boolean formula over the variables {var_list(cnf)}. It is a list of clauses. A clause is satisfied "
        "when at least one of its three literals is true; \"NOT x5\" is true exactly when x5 is false. The formula is "
        "satisfied when every clause is satisfied. The formula may or may not be satisfiable.",
        "",
        *clause_lines(cnf),
        "",
        "Is there an assignment of true/false values to the variables that satisfies every clause? Work it out yourself; "
        "do not write or run code.",
        "",
        "End your response with exactly one line of JSON and nothing after it:",
        '- if it is satisfiable: {"satisfiable": true, "assignment": "x1=1 x2=0 ... xN=1"} (list every variable; '
        "1 = true, 0 = false)",
    ]
    if core:
        lines.append('- if it is unsatisfiable: {"satisfiable": false, "core": ["C3", "C17", ...]} (the names of at most '
                     "24 clauses that cannot all be satisfied together)")
    else:
        lines.append('- if it is unsatisfiable: {"satisfiable": false}')
    lines.append('- if you cannot determine it: {"satisfiable": "unknown"}')
    return "\n".join(lines)


# --- construction ------------------------------------------------------------------------------------


def nae_clauses(rng: np.random.Generator, variables: list[int], m: int, sigma: dict[int, bool],
                existing: set[frozenset[int]] | None = None) -> list[tuple[int, ...]]:
    """m distinct 3-clauses over `variables`, each satisfied by both sigma and its complement
    (planted "2-hidden": some literal true and some literal false under sigma)."""
    seen = set(existing or ())
    out: list[tuple[int, ...]] = []
    tries = 0
    while len(out) < m:
        tries += 1
        if tries > 100_000:
            raise RuntimeError("nae_clauses: cannot draw enough distinct clauses")
        vs = [variables[i] for i in rng.choice(len(variables), size=3, replace=False)]
        signs = [bool(rng.integers(2)) for _ in vs]
        truth = [s == sigma[v] for v, s in zip(vs, signs)]
        if all(truth) or not any(truth):
            continue
        c = tuple(v if s else -v for v, s in zip(vs, signs))
        if frozenset(c) in seen:
            continue
        seen.add(frozenset(c))
        out.append(c)
    return out


def bridge(rng: np.random.Generator, lit: int, fill_vars: list[int], sigma: dict[int, bool]) -> tuple[int, ...]:
    """(lit, a fill literal true under sigma, a fill literal of random sign), on two distinct fill
    variables: the clause is satisfied by the planted fill whatever `lit` is."""
    a, b = (fill_vars[i] for i in rng.choice(len(fill_vars), size=2, replace=False))
    t = a if sigma[a] else -a
    r = b if rng.integers(2) else -b
    return (lit, t, r)


def shuffle_literals(rng: np.random.Generator, clauses: list[tuple[int, ...]]) -> list[tuple[int, ...]]:
    return [tuple(c[i] for i in rng.permutation(len(c))) for c in clauses]


def rename(n: int, first: list[int], rng: np.random.Generator) -> dict[int, int]:
    """A renumbering of internal variables 1..n: `first` get 1, 2, ...; the others random."""
    rest = [v for v in range(1, n + 1) if v not in first]
    labels = [int(x) for x in rng.permutation(np.arange(len(first) + 1, n + 1))]
    out = {v: i + 1 for i, v in enumerate(first)}
    out.update(dict(zip(rest, labels)))
    return out


def apply_renaming(clauses: list[tuple[int, ...]], mapping: dict[int, int]) -> list[tuple[int, ...]]:
    return [tuple(mapping[abs(l)] * (1 if l > 0 else -1) for l in c) for c in clauses]


def make_cnf(n: int, clauses: list[tuple[int, ...]]) -> CNF:
    return CNF(tuple(f"x{i}" for i in range(1, n + 1)), tuple(clauses))


# --- independent checks (validators) -------------------------------------------------------------------


def independent_sat(clauses, assumptions=()) -> bool:
    """Satisfiability with CaDiCaL (the validators' backend), never MiniSat."""
    with Solver(name=INDEPENDENT_BACKEND, bootstrap_with=[list(c) for c in clauses]) as s:
        return bool(s.solve(assumptions=list(assumptions)))


def independent_violated(cnf_json: dict[str, Any], assignment: dict[str, bool]) -> list[int]:
    """1-based numbers of the clauses an assignment falsifies, read from the raw instance JSON."""
    names = list(cnf_json["var_names"])
    val = {i + 1: assignment[nm] for i, nm in enumerate(names)}
    return [j + 1 for j, c in enumerate(cnf_json["clauses"]) if not any((l > 0) == val[abs(l)] for l in c)]


def guard(attempt: int, params: dict, stats, what: str) -> None:
    if attempt > params.get("max_attempts", 20_000):
        raise RuntimeError(f"{what}: no acceptance after {attempt - 1} attempts; rejections {stats.rejections}")
