"""D/F E9 (gen-df-d): the knapsack members against independent implementations and brute force, the
generator's designed invariants, determinism, and scoring of its answer format."""

from __future__ import annotations

import copy
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from reasoning_heuristics.evals.scoring import ItemContext, parse
from reasoning_heuristics.generators import df_d_util as U
from reasoning_heuristics.generators import df_e9
from reasoning_heuristics.heuristics import df_d
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.knapsack import greedy_take, sorted_items
from reasoning_heuristics.heuristics.tasks import KnapsackTask
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack, solve_brute
from reasoning_heuristics.schema.item import Item
from reasoning_heuristics.validate.checks import check_leakage, run_checks

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "analysis"))
import taxonomy_checks as TX  # noqa: E402  (the taxonomy review's reference swap_ls and bb_leaves)

P = {**df_e9.DEFAULTS}


def random_knapsacks(n: int, count: int, seed: int, proportional: bool = True):
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < count:
        if proportional:
            k = U.draw(rng, n, P)
            if k is None:
                continue
        else:
            w = [int(x) for x in rng.integers(10, 100, size=n)]
            v = [int(x) for x in rng.integers(10, 100, size=n)]
            k = U.build(list(zip(v, w)), int(0.45 * sum(w)))
        out.append(k)
    return out


def brute_maximal(k: Knapsack) -> list[tuple[int, str]]:
    out = []
    for mask in range(1 << k.n):
        S = [i for i in range(k.n) if mask >> i & 1]
        w = sum(k.weights[i] for i in S)
        if w <= k.capacity and all(w + k.weights[j] > k.capacity for j in range(k.n) if j not in S):
            out.append((sum(k.values[i] for i in S), U.key(k.names[i] for i in S)))
    return sorted(out, reverse=True)


# --- members ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("proportional", [True, False])
def test_bb_leaves_match_taxonomy_reference(proportional):
    for k in random_knapsacks(12, 60, 1, proportional):
        V, W, C = list(k.values), list(k.weights), k.capacity
        ref, _ = TX.bb_leaves(V, W, C)
        _, tr = df_d.branch_and_bound(k)
        assert [U.key(lf[2]) for lf in tr["improving_leaves"]] == [U.key(k.names[i] for i in S) for S in ref]
        assert tr["complete"]


def test_bb_budget_semantics():
    for k in random_knapsacks(14, 60, 2):
        opt, subsets = solve_brute(k)
        full, tr = df_d.branch_and_bound(k)
        assert sum(k.values[i] for i in full) == opt
        rs = U.key(greedy_take(k, sorted_items(k, "RATIO"), False)[0])
        assert U.key(k.names[i] for i in df_d.branch_and_bound(k, 1)[0]) == rs  # the first leaf is RATIO-SKIP
        last = -1
        for b in (1, 2, 4, 8, 16, 32, 64, 128):
            S, t = df_d.branch_and_bound(k, b)
            v = sum(k.values[i] for i in S)
            assert v >= last and t["nodes"] <= b
            last = v
            want = next(lf[2] for lf in reversed(tr["improving_leaves"]) if lf[0] <= b)
            assert U.key(k.names[i] for i in S) == U.key(want)
        assert df_d.branch_and_bound(k, tr["nodes"])[1]["complete"]


def _ties_on_path(V, W, C, start):
    """True if the taxonomy's best-improvement path from start meets a tie in the best gain."""
    S = set(start)
    while True:
        w = sum(W[i] for i in S)
        gains = [V[j] for j in range(len(V)) if j not in S and w + W[j] <= C]
        gains += [V[j] - V[i] for i in S for j in range(len(V)) if j not in S and V[j] > V[i] and w - W[i] + W[j] <= C]
        if not gains:
            return False
        if gains.count(max(gains)) > 1:
            return True
        # take the taxonomy's own single step
        moves = [(V[j], -j, frozenset(), j) for j in range(len(V)) if j not in S and w + W[j] <= C]
        moves += [(V[j] - V[i], -j, frozenset([i]), j) for i in sorted(S) for j in range(len(V))
                  if j not in S and V[j] > V[i] and w - W[i] + W[j] <= C]
        _, _, out, j = max(moves, key=lambda m: (m[0], m[1]))
        S = (S - out) | {j}


@pytest.mark.parametrize("proportional", [True, False])
def test_swap_ls_matches_taxonomy_reference_without_ties(proportional):
    agree = 0
    for k in random_knapsacks(12, 80, 3, proportional):
        V, W, C = list(k.values), list(k.weights), k.capacity
        start = TX.ratio_skip(V, W, C)
        ref = U.key(k.names[i] for i in TX.swap_ls(V, W, C, start))
        ours = U.key(run("knapsack", "SWAP-LS", KnapsackTask(k), {}).answer)
        if ref == ours:
            agree += 1
        else:
            assert _ties_on_path(V, W, C, start), "the two differ only where the best gain is tied"
    assert agree >= 60


def test_swap_ls_variants_end_at_local_optima():
    for k in random_knapsacks(12, 40, 4):
        for start in df_d.STARTS:
            for moves in df_d.MOVE_SETS:
                for rule in ("best", "first"):
                    S, tr = df_d.swap_search(k, start, moves, rule)
                    names = [k.names[i] for i in S]
                    assert k.weight_of(names) <= k.capacity
                    assert k.value_of(names) >= k.value_of(tr["start"])
                    assert df_d.is_swap_local_optimum(k, names, moves)
                    assert sum(m["gain"] for m in tr["moves"]) == k.value_of(names) - k.value_of(tr["start"])


def test_swap_local_optimum_against_brute_force():
    for k in random_knapsacks(9, 30, 5):
        for mask in range(0, 1 << k.n, 7):
            S = {i for i in range(k.n) if mask >> i & 1}
            names = [k.names[i] for i in S]
            if k.weight_of(names) > k.capacity:
                continue
            w, v = k.weight_of(names), k.value_of(names)
            improvable = any(w - sum(k.weights[i] for i in out) + sum(k.weights[j] for j in ins) <= k.capacity
                             and sum(k.values[j] for j in ins) > sum(k.values[i] for i in out)
                             for n_out, n_in in ((0, 1), (1, 1))
                             for out in combinations(sorted(S), n_out)
                             for ins in combinations([j for j in range(k.n) if j not in S], n_in))
            assert df_d.is_swap_local_optimum(k, names) == (not improvable)
            assert v >= 0


def test_counting_and_ranking_against_brute_force():
    for k in random_knapsacks(11, 40, 6):
        opt, subsets = solve_brute(k)
        assert U.count_optimal(k) == (opt, len(subsets))
        bm = brute_maximal(k)
        values = sorted({v for v, _ in bm}, reverse=True)
        ranked = df_d.ranked_maximal(k, 2)
        assert [v for v, _ in ranked] == values[:2]
        assert ranked[1][1] == sorted(sorted(s.split(",")) for v, s in bm if v == values[1])
        floor = values[1]
        assert U.independent_maximal(list(k.names), list(k.values), list(k.weights), k.capacity, floor) == \
            [(v, s) for v, s in bm if v >= floor]


def test_draw_has_distinct_ratios_and_bounds():
    for k in random_knapsacks(20, 50, 7):
        assert U.ratios_distinct(k)
        assert all(10 <= x <= 99 for x in k.values + k.weights)
        assert k.capacity == int(0.45 * sum(k.weights))


# --- the generator --------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def smoke():
    return df_e9.generate("smoke", 3)


def test_smoke_validates_and_covers_every_cell(smoke):
    items, stats = smoke
    assert sorted({it.cell for it in items}) == sorted(df_e9.cells({}))
    assert len(items) == 9 and stats["accepted"] == 3
    report = run_checks(items, df_e9.check_set)
    assert report["failures"] == [], report["failures"][:3]
    assert all(0 <= it.seed < 100_000 and it.split == "dev" for it in items)


def test_cells_have_their_defining_predictions(smoke):
    items, _ = smoke
    for it in items:
        if it.params["variant"] != "BASE":
            continue
        a = {lbl: ",".join(r["answer"]) for lbl, r in it.predictions.items()}
        g = it.params["design_group"]
        t = it.params["base_readouts"]["t_star"]
        if g == "SWAP-EASY":
            assert a["RATIO-SKIP"] != a["EXACT"] == a["SWAP-LS"]
        else:
            assert len({a[x] for x in df_e9.FIVE}) == 5
            assert a["BB-64"] == a["EXACT"] if g == "SWAP-TRAP" else a["BB-64"] != a["EXACT"]
            assert (32 < t <= 64) if g == "SWAP-TRAP" else (t is None or t > 64)
        if g == "DEEP-BOUND":
            assert a["BB-32"] != a["SECOND-BEST"]
            assert a["BB-32"] not in it.ground_truth["second_best_packings"]


def test_perm_and_decoy_manipulations(smoke):
    items, _ = smoke
    by_set: dict[str, dict[str, Item]] = {}
    for it in items:
        by_set.setdefault(it.set_id, {})[it.params["variant"]] = it
    for s in by_set.values():
        base, perm, dec = s["BASE"], s["PERM"], s["DECOY"]
        assert perm.source_hash == dec.source_hash == base.content_hash == base.base_hash
        mp, md = perm.params["item_map"], dec.params["item_map"]
        for lbl in df_e9.LISTING_FREE:
            assert U.mapped(",".join(perm.predictions[lbl]["answer"]), mp) == ",".join(base.predictions[lbl]["answer"])
        assert U.mapped(",".join(perm.predictions["INPUT-FIT"]["answer"]), mp) != ",".join(base.predictions["INPUT-FIT"]["answer"])
        for lbl in ("RATIO-SKIP", "EXACT"):
            assert U.mapped(",".join(dec.predictions[lbl]["answer"]), md) == ",".join(base.predictions[lbl]["answer"])
        assert dec.params["bb"]["nodes_to_prove"] != base.params["bb"]["nodes_to_prove"]


def test_check_set_catches_tampering(smoke):
    items, _ = smoke
    one = [it for it in items if it.set_id == items[0].set_id]
    assert df_e9.check_set(one) == []
    bad = copy.deepcopy(one)
    perm = next(it for it in bad if it.params["variant"] == "PERM")
    names = list(perm.params["item_map"])
    perm.params["item_map"][names[0]], perm.params["item_map"][names[1]] = perm.params["item_map"][names[1]], perm.params["item_map"][names[0]]
    assert any("item map" in e or "PERM" in e for e in df_e9.check_set(bad))
    bad = copy.deepcopy(one)
    base = next(it for it in bad if it.params["variant"] == "BASE")
    base.ground_truth["second_best_packings"] = ["A"]
    assert any("second-best" in e for e in df_e9.check_set(bad))
    assert df_e9.check_set(one[:2])


def test_deterministic():
    a, _ = df_e9.generate("smoke", 11)
    b, _ = df_e9.generate("smoke", 11)
    assert [(it.item_id, it.content_hash, it.presentation_hash) for it in a] == \
        [(it.item_id, it.content_hash, it.presentation_hash) for it in b]


def test_test_tier_no_leakage(smoke):
    items, _ = smoke
    test_items, _ = df_e9.generate("test", 3, per_cell=1)
    assert all(1_000_000 <= it.seed < 2_000_000 and it.split == "test" for it in test_items)
    assert check_leakage(items + test_items) == []


def test_answer_format_is_scored(smoke):
    items, _ = smoke
    it = items[0].to_json()
    opt = it["ground_truth"]["optimal_set"]
    res = parse(ItemContext(it), "Some reasoning.\nANSWER: " + ", ".join(opt))
    assert res is not None and res.status == "ok" and sorted(res.answer) == opt
