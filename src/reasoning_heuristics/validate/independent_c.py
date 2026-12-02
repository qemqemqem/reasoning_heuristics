"""The validator's own colouring counts for C E4 (no code shared with the generator path).

C E4's colouring items store `n_partitions_at_most_k`, the size of EXACT's solution set (proper
colourings with at most k colours, up to renaming). It reaches ~10^10 at n = 50 and mean degree
3, beyond `independent._count_partitions` (an enumerator), so it is not one of the READOUTS that
`check_item` recomputes; C E4's `check_set` calls `recount_partitions` instead:

- at most SMALL partitions (by the stored value): `independent._count_partitions`, the
  validator's enumerator;
- more: the chromatic polynomial P(j), j = 1..k, by this module's variable elimination (exact
  Python integers, min-fill order, explicit broadcasting rather than einsum), converted to
  partitions by inclusion-exclusion over the colours used.

Whichever route runs, a wrong stored value is caught: each route computes the true count.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from reasoning_heuristics.validate.independent import _count_partitions, _graph, _neighbours

SMALL = 100_000


def _min_fill(remaining: set[str], nb: dict[str, set[str]]) -> str:
    def fill(v: str) -> tuple[int, int, str]:
        around = sorted(nb[v] & remaining)
        missing = sum(1 for i, a in enumerate(around) for b in around[i + 1:] if b not in nb[a])
        return (missing, len(around), v)

    return min(remaining, key=fill)


def chromatic_value(vertices: list[str], edges: set[frozenset[str]], colours: int) -> int:
    """P(colours): proper colourings of the graph with `colours` labelled colours."""
    if not vertices:
        return 1
    if colours == 0:
        return 0
    nb = _neighbours(vertices, edges)
    differ = np.ones((colours, colours), dtype=object) - np.eye(colours, dtype=int).astype(object)
    factors: list[tuple[tuple[str, ...], np.ndarray]] = [(tuple(sorted(e)), differ) for e in edges]
    remaining = set(vertices)
    product = 1
    while remaining:
        x = _min_fill(remaining, nb)
        remaining.discard(x)
        mine = [f for f in factors if x in f[0]]
        factors = [f for f in factors if x not in f[0]]
        if not mine:
            product *= colours
            continue
        scope = sorted(set().union(*(set(s) for s, _ in mine)) - {x})
        joint = [x] + scope
        acc = np.ones((colours,) * len(joint), dtype=object)
        for s, arr in mine:  # broadcast each factor onto the joint scope, then multiply
            perm = sorted(range(len(s)), key=lambda i: joint.index(s[i]))
            moved = np.transpose(arr, perm)
            shape = [colours if v in s else 1 for v in joint]
            acc = acc * moved.reshape(shape)
        summed = acc.sum(axis=0)
        if not scope:
            product *= int(summed)
            continue
        factors.append((tuple(scope), summed))
        for a in scope:
            nb[a] |= set(scope) - {a}
    for _, arr in factors:
        product *= int(arr)
    return product


def count_partitions_at_most(vertices: list[str], edges: set[frozenset[str]], k: int) -> int:
    P = [chromatic_value(vertices, edges, j) for j in range(k + 1)]
    total = 0
    for j in range(1, k + 1):
        onto = sum((-1) ** i * math.comb(j, i) * P[j - i] for i in range(j + 1))
        assert onto % math.factorial(j) == 0, (j, onto)
        total += onto // math.factorial(j)
    return total


def recount_partitions(instance: dict[str, Any], stored: int) -> int:
    """The number of partitions of the stated graph into at most k independent sets."""
    vertices, edges = _graph(instance)
    k = instance["k"]
    if stored <= SMALL:
        return _count_partitions(vertices, edges, k)
    return count_partitions_at_most(vertices, edges, k)
