"""D/F E9 knapsack members (docs/verticals/D_F_search.md §2.7 E9; docs/HEURISTIC_TAXONOMY.md §6 P1).

    BB(b, order, bound)        D   depth-first branch and bound, include branch first, returning the
                                   best complete packing found within b nodes
    SWAP-LS(start, moves, rule) F   exchange local search from a greedy packing to a local optimum
    SECOND-BEST                nuisance  the second-most-valuable maximal packing ("one step short")

**Branch and bound.** Items are branched on in `order` (RATIO: value per kg, descending, ties to
the earlier listed item). At each node the bound is checked first: `LP` is the Dantzig bound (the
value so far plus the fractional greedy fill of the remaining items by ratio), `NONE` never
prunes. A node whose bound is at most the incumbent's value is pruned. Otherwise the next item is
included if it fits, and the search dives on; an item that does not fit is excluded (a forced
move). A complete leaf replaces the incumbent when it is strictly more valuable. This is the
traversal of analysis/taxonomy_checks.py `bb_leaves`, so the sequence of improving leaves is the
same; with RATIO order the first leaf is RATIO-SKIP.

**What a node is.** A node is a branch the search opens: the root, and every exclusion branch it
opens after exploring the inclusion branch (a backtrack), pruned or not. The dive inside a branch
(including what fits, skipping what does not) is free, as unit propagation is free in `DPLL-b`
(D/F §1.2). A written branch and bound costs one line per branch ("without K: bound 415 > 412,
dive: ... = 410"), and the dive is one greedy pass. Counting every recursive call instead (the
taxonomy check's `nodes`) makes the first leaf cost n + 1 nodes, so at n = 16-24 a budget of 8
would never reach a packing. `b` = None runs to completion. With budget b the search stops before
opening node b + 1 and returns the incumbent; BB-1 is the first leaf.

**Swap search.** Start from a greedy packing (RATIO-SKIP, INPUT-FIT or VALUE). A move takes the
items `out` from the packing and puts the items `in_` into it; it must fit and strictly raise the
value. `moves = "SWAP"`: add one item, or exchange one packed item for one unpacked item.
`"SWAP+PAIRS"` also allows 2-for-1 and 1-for-2 exchanges. `rule = "best"` takes the move with the
largest gain; `"first"` the first improving move in scan order. Scan order (and the tie-break for
best): smaller moves first (add, 1-for-1, 2-for-1, 1-for-2), then the incoming items by ratio
rank (best first), then the outgoing items by ratio rank (worst first). Ratio ranks, not listing
positions, break ties, so with distinct ratios the member does not depend on the listing. (The
taxonomy check broke ties by listing index; it agrees with this wherever gains are distinct.)
Stops when no move improves.

**Second best.** Among the maximal packings (feasible, and no unpacked item still fits), the most
valuable one whose value is below the optimum; ties to the alphabetically first. Enumerated
exactly (n <= 22).
"""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.knapsack import greedy_take, sorted_items
from reasoning_heuristics.heuristics.tasks import KnapsackTask
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack

D = "knapsack"
STARTS = {"RATIO-SKIP": "RATIO", "INPUT-FIT": "INPUT", "VALUE": "VALUE"}
MOVE_SETS = {"SWAP": ((0, 1), (1, 1)), "SWAP+PAIRS": ((0, 1), (1, 1), (2, 1), (1, 2))}  # (|out|, |in|)


def _packing_task(task: KnapsackTask) -> Knapsack:
    if task.covering:
        raise ValueError("D/F E9 members are defined on the packing problem only")
    return task.knapsack


def ratio_rank(k: Knapsack) -> dict[int, int]:
    return {i: r for r, i in enumerate(sorted_items(k, "RATIO"))}


# --- branch and bound -------------------------------------------------------------------------------


class _Budget(Exception):
    pass


def branch_and_bound(k: Knapsack, b: int | None = None, order: str = "RATIO", bound: str = "LP") -> tuple[list[int], dict[str, Any]]:
    """The best packing found within b nodes (indices in listing order) and the trace.

    trace: nodes opened, whether the search finished (proved optimality), the improving leaves as
    [node at which each was reached, value, names], and the node at which the returned packing
    was reached."""
    if bound not in ("LP", "NONE"):
        raise ValueError(f"unknown bound {bound!r}")
    if b is not None and b < 1:
        raise ValueError("a node budget must be at least 1")
    seq = sorted_items(k, order)
    by_ratio = sorted_items(k, "RATIO")
    V, W, C, n = k.values, k.weights, k.capacity, k.n
    rest_by_ratio = [[i for i in by_ratio if i in set(seq[d:])] for d in range(n + 1)]
    best: list[Any] = [-1, None]
    leaves: list[list[Any]] = []
    nodes = [1]

    def lp(d: int, w: int, v: int) -> float:
        cap, out = C - w, float(v)
        for i in rest_by_ratio[d]:
            if W[i] <= cap:
                cap -= W[i]
                out += V[i]
            else:
                return out + V[i] * cap / W[i]
        return out

    def dfs(d: int, w: int, v: int, S: list[int]) -> None:
        if d == n:
            if v > best[0]:
                best[0], best[1] = v, sorted(S)
                leaves.append([nodes[0], v, sorted(k.names[i] for i in S)])
            return
        if bound == "LP" and lp(d, w, v) <= best[0]:
            return
        i = seq[d]
        if w + W[i] <= C:
            S.append(i)
            dfs(d + 1, w + W[i], v + V[i], S)
            S.pop()
            if b is not None and nodes[0] >= b:
                raise _Budget
            nodes[0] += 1
        dfs(d + 1, w, v, S)

    try:
        dfs(0, 0, 0, [])
        complete = True
    except _Budget:
        complete = False
    trace = {"order": [k.names[i] for i in seq], "nodes": nodes[0], "complete": complete, "improving_leaves": leaves,
             "reached_at_node": leaves[-1][0] if leaves else None}
    return best[1] if best[1] is not None else [], trace


@member("BB", "D", D, "states an upper bound per branch and prunes ('at most 412 < 415, skip'); "
                      "branches on items in value-per-kg order, include first; answers its best packing so far")
def bb_member(task: KnapsackTask, params: dict[str, Any]) -> Prediction:
    k = _packing_task(task)
    chosen, trace = branch_and_bound(k, params.get("b"), params.get("order", "RATIO"), params.get("bound", "LP"))
    return Prediction(sorted(k.names[i] for i in chosen), trace)


# --- swap local search ------------------------------------------------------------------------------


def improving_moves(k: Knapsack, S: set[int], moves: str = "SWAP") -> list[tuple[tuple, int, tuple[int, ...], tuple[int, ...]]]:
    """Every improving move from S as (scan key, gain, out, in_), unsorted."""
    rank = ratio_rank(k)
    V, W, C = k.values, k.weights, k.capacity
    w = sum(W[i] for i in S)
    packed = sorted(S, key=lambda i: -rank[i])  # worst ratio first
    unpacked = sorted((j for j in range(k.n) if j not in S), key=lambda j: rank[j])  # best ratio first
    out = []
    for size, (n_out, n_in) in enumerate(MOVE_SETS[moves]):
        for ins in combinations(unpacked, n_in):
            for outs in combinations(packed, n_out):
                if w - sum(W[i] for i in outs) + sum(W[j] for j in ins) > C:
                    continue
                gain = sum(V[j] for j in ins) - sum(V[i] for i in outs)
                if gain > 0:
                    out.append(((size, tuple(rank[j] for j in ins), tuple(-rank[i] for i in outs)), gain, outs, ins))
    return out


def swap_search(k: Knapsack, start: str = "RATIO-SKIP", moves: str = "SWAP", rule: str = "best",
                max_moves: int = 10_000) -> tuple[set[int], dict[str, Any]]:
    if start not in STARTS or moves not in MOVE_SETS or rule not in ("best", "first"):
        raise ValueError(f"unknown SWAP-LS parameters {start!r}, {moves!r}, {rule!r}")
    first, _ = greedy_take(k, sorted_items(k, STARTS[start]), False)
    S = {k.names.index(x) for x in first}
    log = []
    for _ in range(max_moves):
        cand = improving_moves(k, S, moves)
        if not cand:
            break
        key = (lambda m: (-m[1], m[0])) if rule == "best" else (lambda m: m[0])
        _, gain, outs, ins = min(cand, key=key)
        S = (S - set(outs)) | set(ins)
        log.append({"out": sorted(k.names[i] for i in outs), "in": sorted(k.names[j] for j in ins), "gain": gain})
    else:
        raise RuntimeError("swap search did not stop")
    return S, {"start": sorted(first), "moves": log, "n_moves": len(log)}


def is_swap_local_optimum(k: Knapsack, names: list[str], moves: str = "SWAP") -> bool:
    S = {k.names.index(x) for x in names}
    if k.weight_of(list(names)) > k.capacity:
        return False
    return not improving_moves(k, S, moves)


@member("SWAP-LS", "F", D, "starts from a greedy packing, then exchanges items ('swap the 40 kg item for the "
                           "two smaller ones'); stops when no exchange helps")
def swap_member(task: KnapsackTask, params: dict[str, Any]) -> Prediction:
    k = _packing_task(task)
    S, trace = swap_search(k, params.get("start", "RATIO-SKIP"), params.get("moves", "SWAP"), params.get("rule", "best"))
    return Prediction(sorted(k.names[i] for i in S), trace)


# --- the maximal packings -----------------------------------------------------------------------------


def subset_tables(k: Knapsack) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Weight, value and maximality of every subset, by mask (bit i = listed item i). n <= 22."""
    if k.n > 22:
        raise ValueError("subset tables limited to n <= 22")
    wt, val, lightest = np.zeros(1, np.int64), np.zeros(1, np.int64), np.full(1, 1 << 30, np.int64)
    for i in range(k.n):  # doubling: masks with bit i set follow those without
        wt = np.concatenate([wt, wt + k.weights[i]])
        val = np.concatenate([val, val + k.values[i]])
        lightest = np.concatenate([lightest, np.minimum(lightest, k.weights[i])])
    lightest_out = lightest[::-1]  # the complement of mask m is full - m
    maximal = (wt <= k.capacity) & (lightest_out > k.capacity - wt)
    return wt, val, maximal


def ranked_maximal(k: Knapsack, top: int = 2) -> list[tuple[int, list[list[str]]]]:
    """The `top` highest values among maximal packings, each with every packing that reaches it."""
    _, val, maximal = subset_tables(k)
    masks = np.nonzero(maximal)[0]
    values = np.unique(val[masks])[::-1][:top]
    out = []
    for v in values:
        rows = masks[val[masks] == v]
        out.append((int(v), sorted(sorted(k.names[i] for i in range(k.n) if int(r) >> i & 1) for r in rows)))
    return out


@member("SECOND-BEST", "nuisance", D, "a search that ends one improvement short: the runner-up packing, "
                                      "with no stated reason to stop there")
def second_best_member(task: KnapsackTask, params: dict[str, Any]) -> Prediction:
    k = _packing_task(task)
    ranked = ranked_maximal(k, 2)
    if len(ranked) < 2:
        raise ValueError("fewer than two maximal packing values")
    v2, sets = ranked[1]
    return Prediction(sets[0], {"value": v2, "n_tied": len(sets), "optimum": ranked[0][0]})
