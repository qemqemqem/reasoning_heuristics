"""Shared pieces of the D/F E10 and E11 generators (tag df-e).

The vertical has no `df_common.py`, and other agents build D/F evals at the same time, so these
helpers live here until a later pass consolidates them. E10 builds on D/F E5's core construction
(`generators.df_e5`) and its prompt (`generators.df_b_util`).

E10, decoy pair gadgets. A pair (d_a, d_b) with s satellites. Each satellite x gets a random
function f: {0,1}^2 -> {0,1} and the four clauses (d_a^(¬u) OR d_b^(¬v) OR x^f(u,v)), one per
condition (d_a, d_b) = (u, v): once both decoys are decided, exactly one of x's clauses is unit
and forces x = f(d_a, d_b), and the other three are satisfied by a decoy literal. So every one of
the four decoy assignments extends (the gadget never conflicts), no clause is left open, and each
decoy occurs in 4s clauses. While only d_a is decided, d_b occurs in every binary clause left
(2s of them) and each satellite in at most two, so MOMS takes d_b next.

Bridges join a pair to a core variable c: (c^± OR d_b^(¬v0) OR x^τ) for a satellite x with
f(0, v0) = f(1, v0) = τ. The decoy literal is true unless d_b = v0, and then x is forced to τ: a
bridge is satisfied once its pair is decided, whatever the core does, so it never propagates into
the core and is never a reason in a core conflict.
"""

from __future__ import annotations

from typing import Any

import numpy as np

Clause = tuple[int, ...]


def pair_gadget(rng: np.random.Generator, da: int, db: int, s: int, nxt: int) -> tuple[list[Clause], list[tuple[int, int, int, int]], list[int], int]:
    """The 4s clauses of a decoy pair over internal variables da, db and satellites nxt, nxt+1, ...
    Returns (clauses: the first one lists da, db, then its satellite; bridge candidates
    (db, v0, x, tau); the satellites; the next free variable)."""
    cls: list[Clause] = []
    cands: list[tuple[int, int, int, int]] = []
    sats = []
    for _ in range(s):
        x = nxt
        nxt += 1
        sats.append(x)
        f = {(u, v): int(rng.integers(2)) for u in (0, 1) for v in (0, 1)}
        for (u, v), fv in f.items():
            cls.append((da if u == 0 else -da, db if v == 0 else -db, x if fv else -x))
        for v0 in (0, 1):
            if f[(0, v0)] == f[(1, v0)]:
                cands.append((db, v0, x, f[(0, v0)]))
    return cls, cands, sats, nxt


def bridge_clause(rng: np.random.Generator, core_var: int, cand: tuple[int, int, int, int]) -> Clause:
    db, v0, x, tau = cand
    return (core_var if rng.integers(2) else -core_var, -db if v0 == 1 else db, x if tau else -x)


def interleave(rng: np.random.Generator, fixed: list[Clause], others: list[Clause]) -> list[Clause]:
    """`others` inserted at random positions among `fixed`, whose order is kept."""
    slots = sorted(int(x) for x in rng.integers(0, len(fixed) + 1, size=len(others)))
    out: list[Clause] = []
    k = 0
    for pos in range(len(fixed) + 1):
        while k < len(others) and slots[k] == pos:
            out.append(others[k])
            k += 1
        if pos < len(fixed):
            out.append(fixed[pos])
    return out


def shuffled(rng: np.random.Generator, clauses: list[Clause]) -> list[Clause]:
    """Random clause order and random literal order."""
    out = [clauses[int(i)] for i in rng.permutation(len(clauses))]
    return [tuple(c[int(i)] for i in rng.permutation(len(c))) for c in out]


def occurrences(clauses: list[Clause] | tuple[Clause, ...]) -> dict[int, int]:
    occ: dict[int, int] = {}
    for c in clauses:
        for l in c:
            occ[abs(l)] = occ.get(abs(l), 0) + 1
    return occ


def connected(clauses: list[Clause] | tuple[Clause, ...]) -> bool:
    """Is the variable-clause incidence graph one connected component?"""
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in clauses:
        vs = [abs(l) for l in c]
        for v in vs[1:]:
            parent[find(v)] = find(vs[0])
    roots = {find(abs(l)) for c in clauses for l in c}
    return len(roots) == 1


def local_structure(clauses: list[Clause], variables: list[int]) -> list[tuple[tuple[int, bool], ...]]:
    """Clauses over `variables` written with local indices (position in `variables`) and signs,
    each sorted, in the given clause order: compares one core across items."""
    pos = {v: i for i, v in enumerate(variables)}
    return [tuple(sorted((pos[abs(l)], l > 0) for l in c)) for c in clauses]


def jsonable_counts(counts: dict[tuple[str, str], dict[str, int]]) -> dict[str, Any]:
    return {f"{o},{v}": dict(d) for (o, v), d in counts.items()}


# --- E11: renderings ------------------------------------------------------------------------------------


def render_cnf(cnf) -> str:
    """The D/F SAT prompt (`df_b_util.render_sat`) for clauses of any width, with the `sat_json` answer lines."""
    from reasoning_heuristics.generators.df_b_util import clause_lines, var_list

    return "\n".join([
        f"Below is a Boolean formula over the variables {var_list(cnf)}. It is a list of clauses. A clause is satisfied "
        "when at least one of its literals is true; \"NOT x5\" is true exactly when x5 is false. The formula is "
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
        '- if it is unsatisfiable: {"satisfiable": false}',
        '- if you cannot determine it: {"satisfiable": "unknown"}',
    ])


def render_rooms_story(people: list[str], k: int, fixed: dict[str, int]) -> str:
    """The counting arm's rooms story: capacity one per room, stated outright (no pair list), with
    A/H's rooms JSON answer (`col_json`)."""
    from reasoning_heuristics.problems.coloring.render import NUMBER_WORDS

    count = NUMBER_WORDS.get(len(people), str(len(people)))
    lines = [f"{count} people ({', '.join(people)}) are being assigned to rooms 1–{k}.",
             "Everyone needs a room, and each room can hold at most one person."]
    if fixed:
        lines.append("Some people already have their rooms: " + ", ".join(f"{p} is in room {r}" for p, r in fixed.items()) + ".")
    lines += [
        f"Is there an assignment of people to rooms 1–{k} that follows these rules?",
        "Think as carefully as you need. Then end your reply with your final answer as JSON on its own line, in exactly one of these forms:",
        '{"possible": true, "rooms": {"<name>": <room number>, ...}}',
        '{"possible": false, "rooms": null}',
    ]
    return "\n".join(lines)


# --- E11: graphs -------------------------------------------------------------------------------------------


def odd_wheel_edges() -> tuple[int, list[tuple[int, int]]]:
    """W5: hub 0 joined to the 5-cycle 1..5 (6 vertices, 10 edges, 4-chromatic, no 4-clique)."""
    return 6, [(0, i) for i in range(1, 6)] + [(i, i % 5 + 1) for i in range(1, 6)]


def grotzsch_edges() -> tuple[int, list[tuple[int, int]]]:
    """The Grötzsch graph (the Mycielskian of C5): u0..u4 = 0..4 (a 5-cycle), v_i = 5 + i joined to
    u_(i-1) and u_(i+1), w = 10 joined to every v_i. 11 vertices, 20 edges, triangle-free, 4-chromatic."""
    e = [(i, (i + 1) % 5) for i in range(5)]
    e += [(5 + i, (i - 1) % 5) for i in range(5)] + [(5 + i, (i + 1) % 5) for i in range(5)]
    e += [(10, 5 + i) for i in range(5)]
    return 11, e


def triangles(g) -> int:
    return sum(len(g.adj[u] & g.adj[v]) for u, v in g.edges) // 3


def double_edge_swap(g, p: int, q: int, flip: bool):
    """A/H E1's swap made in place: pairs p = (a, b) and q = (c, d) become (a, d) and (c, b)
    (`flip` reads q as (d, c)). None if it would make a loop or a repeated pair."""
    from reasoning_heuristics.problems.coloring.graph import Graph

    (a, b), (c, d) = g.edges[p], g.edges[q]
    if flip:
        c, d = d, c
    if len({a, b, c, d}) < 4 or g.has_edge(a, d) or g.has_edge(c, b):
        return None
    edges = list(g.edges)
    edges[p], edges[q] = (a, d), (c, b)
    return Graph(g.vertices, tuple(edges))


def has_k4(g) -> bool:
    """Is there a 4-clique? (An edge whose ends share two adjacent neighbours.)"""
    for u, v in g.edges:
        common = sorted(g.adj[u] & g.adj[v], key=g.position.__getitem__)
        for i, a in enumerate(common):
            if g.adj[a] & set(common[i + 1:]):
                return True
    return False
