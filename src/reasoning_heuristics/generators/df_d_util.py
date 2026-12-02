"""Helpers for D/F E9 (gen-df-d): knapsack draws, the cell readouts, the two listing manipulations,
and the validator's own enumeration of maximal packings.

`independent_maximal` shares no code with the generator path (heuristics/df_d.py, the DP solvers):
it walks the subsets in listing order with its own bound and its own maximality test, so the
second-best readout is checked by a different method from the one that produced it.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from reasoning_heuristics.heuristics import df_d
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def build(pairs: list[tuple[int, int]], capacity: int) -> Knapsack:
    """A knapsack from (value, weight) pairs in listing order, named A, B, ... in that order."""
    if len(pairs) > len(LETTERS):
        raise ValueError("at most 26 items")
    return Knapsack(tuple(LETTERS[:len(pairs)]), tuple(v for v, _ in pairs), tuple(w for _, w in pairs), capacity)


def pairs_of(k: Knapsack) -> list[tuple[int, int]]:
    return list(zip(k.values, k.weights))


def _ratio(v: int, w: int) -> tuple[int, int]:
    g = int(np.gcd(v, w))
    return v // g, w // g


def draw(rng: np.random.Generator, n: int, p: dict[str, Any]) -> Knapsack | None:
    """Weights uniform on 10..99; values close to proportional: round(r·w + N(0, sigma)), clipped to
    10..99, with one slope r per instance; capacity = floor(cap_frac · total weight). An item whose
    value per weight equals an earlier item's is redrawn (up to 50 times; None if that fails), so
    the ratio order is strict and does not depend on the listing."""
    r = float(rng.uniform(*p["slope"]))
    pairs: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for _ in range(n):
        for _ in range(50):
            w = int(rng.integers(10, 100))
            v = int(np.clip(round(w * r + rng.normal(0.0, p["sigma"])), 10, 99))
            if _ratio(v, w) not in seen:
                break
        else:
            return None
        seen.add(_ratio(v, w))
        pairs.append((v, w))
    return build(pairs, int(p["cap_frac"] * sum(w for _, w in pairs)))


def ratios_distinct(k: Knapsack) -> bool:
    """No two items share value/weight exactly (so the ratio order is strict and listing-free)."""
    return len({_ratio(v, w) for v, w in zip(k.values, k.weights)}) == k.n


def count_optimal(k: Knapsack) -> tuple[int, int]:
    """(optimum, number of optimal subsets), by DP over exact total weights (generator path)."""
    C = k.capacity
    best = np.full(C + 1, -1, np.int64)  # exact weight -> max value (-1: unreachable)
    cnt = np.zeros(C + 1, np.int64)  # ... and how many subsets reach it
    best[0], cnt[0] = 0, 1
    for v, w in zip(k.values, k.weights):
        if w > C:
            continue
        src_b, src_c = best[:C + 1 - w].copy(), cnt[:C + 1 - w].copy()
        cand = np.where(src_b >= 0, src_b + v, -1)
        dst_b, dst_c = best[w:], cnt[w:]
        better = cand > dst_b
        equal = (cand == dst_b) & (cand >= 0)
        dst_c[equal] += src_c[equal]
        dst_b[better], dst_c[better] = cand[better], src_c[better]
    opt = int(best.max())
    return opt, int(cnt[best == opt].sum())


def key(names) -> str:
    return ",".join(sorted(names))


# --- manipulations ------------------------------------------------------------------------------------


def permuted(k: Knapsack, perm: list[int]) -> tuple[Knapsack, dict[str, str]]:
    """The items listed in order perm (base indices), renamed A, B, ...; map variant -> base name."""
    pairs = pairs_of(k)
    v = build([pairs[i] for i in perm], k.capacity)
    return v, {v.names[j]: k.names[i] for j, i in enumerate(perm)}


def with_decoy(k: Knapsack, pos: int, value: int, weight: int) -> tuple[Knapsack, dict[str, str | None]]:
    """The base with one item (value, weight) inserted at listing position pos, renamed A, B, ...;
    map variant -> base name (None for the decoy)."""
    pairs = pairs_of(k)
    v = build(pairs[:pos] + [(value, weight)] + pairs[pos:], k.capacity)
    names: list[str | None] = list(k.names[:pos]) + [None] + list(k.names[pos:])
    return v, dict(zip(v.names, names))


def mapped(answer_key: str, item_map: dict[str, str | None]) -> str:
    """A variant's answer key in base names (a decoy maps to '*')."""
    return key(item_map[x] or "*" for x in answer_key.split(",") if x)


def bb_leaf_keys(k: Knapsack, item_map: dict[str, str | None] | None = None) -> tuple[list[str], int | None]:
    """The improving leaves of complete branch and bound (in base names when a map is given) and its
    node count."""
    _, tr = df_d.branch_and_bound(k)
    leaves = [key(lf[2]) for lf in tr["improving_leaves"]]
    if item_map is not None:
        leaves = [mapped(x, item_map) for x in leaves]
    return leaves, tr["nodes"]


# --- the validator's own enumeration ------------------------------------------------------------------


def independent_maximal(names: list[str], values: list[int], weights: list[int], cap: int, floor: int) -> list[tuple[int, str]]:
    """Every maximal packing (feasible; no left-out item fits in the room left) with value >= floor,
    as (value, sorted comma-joined names), by depth-first enumeration in listing order. Prunes a
    branch when its value plus the fractional fill of the room left (items not yet decided, best
    value per weight first) cannot reach floor. Validator path: imports nothing from the zoo or
    the solvers."""
    n = len(names)
    out: list[tuple[int, str]] = []
    chosen = [False] * n
    by_ratio = sorted(range(n), key=lambda j: (values[j] * 1.0 / weights[j], -j), reverse=True)

    def fill(i: int, room: int) -> float:
        got = 0.0
        for j in by_ratio:
            if j < i:
                continue
            if weights[j] <= room:
                room -= weights[j]
                got += values[j]
            else:
                return got + values[j] * room / weights[j]
        return got

    def walk(i: int, w: int, v: int) -> None:
        room = cap - w
        if v + fill(i, room) < floor - 1e-9:
            return
        if i == n:
            if v >= floor and all(chosen[j] or weights[j] > room for j in range(n)):
                out.append((v, ",".join(sorted(names[j] for j in range(n) if chosen[j]))))
            return
        if weights[i] <= room:
            chosen[i] = True
            walk(i + 1, w + weights[i], v + values[i])
            chosen[i] = False
        walk(i + 1, w, v)

    walk(0, 0, 0)
    return sorted(out, reverse=True)
