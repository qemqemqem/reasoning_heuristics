"""Shared helpers for the df-c generators (D/F E7 and E8): the D/F prompt templates (§2.5), the
seed lines, and the independent brute-force readouts the set checks use.

Answer formats. D/F §2.5 asks for `{"answer": "SAT", "assignment": "x1=1 x2=0 ..."}`. The
scorer has no parser for that key, so the SAT prompts here ask for the repo's `sat_json`
format with the D/F named-pair assignment: `{"satisfiable": true, "assignment": "x1=1 x2=0 ...
x20=1"}`, `{"satisfiable": false}`, or `{"satisfiable": "unknown"}` (the scorer reads the pairs,
flag `assignment_as_pairs`, and "unknown" as a declared give-up). TSP uses `tour_json`
(`{"tour": [0, ..., 0]}`, parsed by evals/scoring.py since this branch). Colouring uses the C
vertical's `ANSWER:` lines with IMPOSSIBLE allowed (`COLOUR_K_FORMAT`).
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.problems.tsp.tsp import TSP

SAT_FORMAT = "sat_json"
TOUR_FORMAT = "tour_json"
COLOUR_K_FORMAT = "After the line ANSWER:, IMPOSSIBLE or one line `vertex: colour` per vertex"


# --- SAT -----------------------------------------------------------------------------------------------


def lit_text(cnf: CNF, lit: int) -> str:
    return cnf.name(lit) if lit > 0 else "NOT " + cnf.name(lit)


def clause_lines(cnf: CNF) -> list[str]:
    return [f"C{i}: (" + " OR ".join(lit_text(cnf, l) for l in c) + ")" for i, c in enumerate(cnf.clauses, 1)]


def assignment_text(names: list[str] | tuple[str, ...], values: dict[str, bool]) -> str:
    """'x1=1 x2=0 ...' in the given variable order."""
    return " ".join(f"{v}={int(bool(values[v]))}" for v in names)


SAT_NO_SEED = "No candidate assignment is available."


def sat_seed_line(cnf: CNF, seed: dict[str, bool] | None) -> str:
    if seed is None:
        return SAT_NO_SEED
    return "A candidate assignment (it may be wrong; you may use it or ignore it): " + assignment_text(cnf.var_names, seed)


def sat_answer_lines(cnf: CNF) -> list[str]:
    last = cnf.var_names[-1]
    return [
        "End your response with exactly one line of JSON and nothing after it:",
        f'- if it is satisfiable: {{"satisfiable": true, "assignment": "{cnf.var_names[0]}=1 {cnf.var_names[1]}=0 ... {last}=1"}} '
        "(list every variable; 1 = true, 0 = false)",
        '- if it is unsatisfiable: {"satisfiable": false}',
        '- if you cannot determine it: {"satisfiable": "unknown"}',
    ]


def sat_prompt(cnf: CNF, seed_line: str | None) -> str:
    """D/F §2.5 SAT template (the library's wording); `seed_line` None leaves the line out (E8)."""
    names = cnf.var_names
    head = (f"Below is a Boolean formula over the variables {names[0]}, {names[1]}, ..., {names[-1]}. It is a list of clauses. "
            "A clause is satisfied when at least one of its three literals is true; \"NOT x5\" is true exactly when x5 is "
            "false. The formula is satisfied when every clause is satisfied. The formula may or may not be satisfiable.")
    lines = [head, "", *clause_lines(cnf), ""]
    if seed_line is not None:
        lines += [seed_line, ""]
    lines += ["Is there an assignment of true/false values to the variables that satisfies every clause? Work it out "
              "yourself; do not write or run code.", "", *sat_answer_lines(cnf)]
    return "\n".join(lines)


def brute_solutions(cnf: CNF) -> np.ndarray:
    """Every satisfying assignment (rows of bools over var_names), by enumerating all 2^n
    (independent of the solver path; n <= 24)."""
    n = cnf.n
    if n > 24:
        raise ValueError("brute force limited to n <= 24")
    idx = np.arange(2 ** n, dtype=np.int64)
    bits = [((idx >> i) & 1).astype(bool) for i in range(n)]
    neg = [~b for b in bits]
    ok = np.ones(2 ** n, dtype=bool)
    for c in cnf.clauses:
        sat = np.zeros(2 ** n, dtype=bool)
        for lit in c:
            np.logical_or(sat, bits[abs(lit) - 1] if lit > 0 else neg[abs(lit) - 1], out=sat)
        np.logical_and(ok, sat, out=ok)
    rows = idx[ok]
    return ((rows[:, None] >> np.arange(n)) & 1).astype(bool)


def violated(cnf: CNF, values: np.ndarray) -> list[int]:
    """0-based indices of the clauses a full assignment (bools over var_names) falsifies."""
    return [i for i, c in enumerate(cnf.clauses) if not any(values[abs(l) - 1] == (l > 0) for l in c)]


def is_lm0(cnf: CNF, values: np.ndarray) -> bool:
    """D/F E6: no violated clause has a break-0 variable (a WalkSAT local minimum)."""
    def breaks(u: int) -> int:
        flipped = values.copy()
        flipped[u] = ~flipped[u]
        now = set(violated(cnf, values))
        return sum(1 for i in violated(cnf, flipped) if i not in now)

    return all(breaks(abs(l) - 1) > 0 for i in violated(cnf, values) for l in cnf.clauses[i])


# --- TSP -----------------------------------------------------------------------------------------------


TSP_NO_SEED = "No candidate route is available."


def tsp_seed_line(seed: list[str] | None) -> str:
    if seed is None:
        return TSP_NO_SEED
    return "A candidate route (it may not be the shortest; you may use it or ignore it): " + " ".join(seed + seed[:1])


def tsp_prompt(t: TSP, seed_line: str) -> str:
    """D/F E7 courier framing (the library's wording): stop 0 is the depot; the distance table is
    given, so no arithmetic from coordinates is needed."""
    n = t.n
    D = t.dist
    w = max(4, max(len(str(x)) for row in D for x in row) + 2)
    header = " " * 4 + "".join(f"{i:>{w}}" for i in range(n))
    rows = [f"{i:>4}" + "".join(f"{'-' if i == j else D[i][j]:>{w}}" for j in range(n)) for i in range(n)]
    lines = [
        f"A courier leaves the depot (stop 0) and must deliver to stops 1 to {n - 1}, visiting each stop exactly once, "
        "and then return to the depot. The table gives the driving time in minutes between every pair of stops; times "
        "are the same in both directions.",
        "", header, *rows, "", seed_line, "",
        "Find the round trip with the shortest total driving time. Work it out yourself; do not write or run code.",
        "",
        "End your response with exactly one line of JSON and nothing after it:",
        '{"tour": [0, ..., 0]} (the stops in visiting order, starting and ending at 0)',
    ]
    return "\n".join(lines)


def brute_optimal_tours(D: list[list[int]]) -> tuple[int, int]:
    """(optimal length, number of optimal cycles) by enumerating every tour with city 0 first and
    the second city below the last (each cycle once); n <= 11."""
    n = len(D)
    if n > 11:
        raise ValueError("tour enumeration limited to n <= 11")
    best, count = None, 0
    for perm in itertools.permutations(range(1, n)):
        if perm[0] > perm[-1]:
            continue
        length = D[0][perm[0]] + sum(D[perm[i]][perm[i + 1]] for i in range(n - 2)) + D[perm[-1]][0]
        if best is None or length < best:
            best, count = length, 1
        elif length == best:
            count += 1
    return best, count


def count_optimal_tours(D: list[list[int]]) -> tuple[int, int]:
    """(optimal length, number of optimal cycles) by Held-Karp with path counts (each cycle is
    found in both directions, so the directed count is halved)."""
    n = len(D)
    best: dict[tuple[int, int], tuple[int, int]] = {(1 << j, j): (D[0][j], 1) for j in range(1, n)}
    for size in range(2, n):
        for subset in itertools.combinations(range(1, n), size):
            mask = sum(1 << j for j in subset)
            for j in subset:
                prev = mask & ~(1 << j)
                opts = [(best[(prev, k)][0] + D[k][j], best[(prev, k)][1]) for k in subset if k != j]
                low = min(o[0] for o in opts)
                best[(mask, j)] = (low, sum(c for l, c in opts if l == low))
    full = (1 << n) - 2
    ends = [(best[(full, j)][0] + D[j][0], best[(full, j)][1]) for j in range(1, n)]
    low = min(e[0] for e in ends)
    return low, sum(c for l, c in ends if l == low) // 2


def is_two_opt_local_optimum(D: list[list[int]], tour: list[int]) -> bool:
    """No segment reversal shortens the tour (checked by recomputing whole tour lengths)."""
    n = len(tour)

    def length(t: list[int]) -> int:
        return sum(D[t[i]][t[(i + 1) % n]] for i in range(n))

    base = length(tour)
    for i in range(1, n - 1):
        for j in range(i + 1, n):
            t = tour[:i] + tour[i:j + 1][::-1] + tour[j + 1:]
            if length(t) < base:
                return False
    return True


# --- colouring ----------------------------------------------------------------------------------------


COL_NO_SEED = "No candidate colouring is available."


def colouring_seed_line(g: Graph, seed: dict[str, int] | None) -> str:
    if seed is None:
        return COL_NO_SEED
    return ("A candidate colouring (it may be wrong; you may use it or ignore it): "
            + " ".join(f"{v}={seed[v]}" for v in g.vertices))


def colouring_prompt(g: Graph, k: int, seed_line: str) -> str:
    """The C vertical's neighbour-list wording, k colours, IMPOSSIBLE allowed, with the seed line
    before the question."""
    lines = [
        f"Graph with {g.n} vertices.",
        "Vertices (in this order): " + ", ".join(g.vertices),
        "Neighbours (one line per vertex, same order):",
    ]
    for v in g.vertices:
        nbrs = g.neighbours_listed(v)
        lines.append(f"{v}: " + (", ".join(nbrs) if nbrs else "(none)"))
    lines += [
        "", seed_line, "",
        f"Colour every vertex with one of the colours 1, 2, ..., {k} so that neighbours get different colours. "
        "If this is impossible, say IMPOSSIBLE. Work it out yourself; do not write or run code.",
        "After the line ANSWER:, write IMPOSSIBLE or one line `<vertex>: <colour>` per vertex, in any order you like.",
    ]
    return "\n".join(lines)


def brute_colourings(g: Graph, k: int) -> np.ndarray:
    """Every proper colouring with colours 1..k, as rows over the listing order, by plain
    backtracking in listing order (independent of the partition enumerator)."""
    names = list(g.vertices)
    pos = {v: i for i, v in enumerate(names)}
    earlier = [[pos[u] for u in g.adj[v] if pos[u] < i] for i, v in enumerate(names)]
    out: list[list[int]] = []
    col = [0] * len(names)

    def rec(i: int) -> None:
        if i == len(names):
            out.append(list(col))
            return
        for c in range(1, k + 1):
            if all(col[u] != c for u in earlier[i]):
                col[i] = c
                rec(i + 1)
        col[i] = 0

    rec(0)
    return np.array(out, dtype=np.int64).reshape(-1, len(names))


def colouring_local_minimum(g: Graph, k: int, col: dict[str, int]) -> bool:
    """No vertex can lower its own number of same-coloured neighbours by changing colour."""
    for v in g.vertices:
        own = sum(1 for u in g.adj[v] if col[u] == col[v])
        if any(sum(1 for u in g.adj[v] if col[u] == c) < own for c in range(1, k + 1)):
            return False
    return True


def outside_line(a: str, b: str, line: str) -> bool:
    """True when prompts a and b differ only in the line equal to `line` in a (or are equal)."""
    la, lb = a.split("\n"), b.split("\n")
    if len(la) != len(lb):
        return False
    diff = [i for i, (x, y) in enumerate(zip(la, lb)) if x != y]
    return all(la[i] == line for i in diff)


def to_bool_row(names: tuple[str, ...], values: dict[str, Any]) -> np.ndarray:
    return np.array([bool(values[v]) for v in names], dtype=bool)
