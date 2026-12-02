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
