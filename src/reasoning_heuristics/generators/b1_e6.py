"""B1/G E6: process measures and DP cost, the knapsack reachable-sum dial (B1_G_relax_decompose.md
§2.11 design (b)).

Does reasoning cost scale with the DP state count |L| (G `DP-LIST`) rather than with 2^n
(enumeration) or n (greedy)? Answers cannot separate DP from any exact method, so the evidence is
process cost (the runner's thinking tokens, the trace's DP-table events); every item records
its process predictions.

Cells: n ∈ {16, 24} × {LOW, HIGH}. A set is one matched pair at one n.

- LOW (low-R): weights take 3 distinct values (multiples of 10 in 20..90), each used at least
  twice, so few weight sums are reachable.
- HIGH (high-R): generic two-digit weights (uniform 10..99, nudged so that the capacity lands
  within ±3 of LOW's).
- Both: values = weight + a uniform offset in [-9, 9] (clipped to 10..99, all distinct);
  capacity W = round(0.4 · total weight).
- Matched within the pair (asserted in `check_set`): n, W (±3), digit lengths, the
  optimal-vs-RATIO gap (±1, and at least 1 in both, so RATIO is never optimal), the size of the
  optimal subset (unique in both). The DP-LIST cost Σ_i |L after item i| must be at least
  `min_cost_ratio` (2) times higher on HIGH; the ratio is recorded on both items.

Members (witness channel: the chosen set): EXACT, DP-LIST (G; answer = the optimum, trace = its
cost, final |L| and reachable sums R), DP-ROUND(10) (B1 relaxation: can overshoot W),
RATIO-SKIP, VALUE, LARGEST-FIT (C). The process readouts are in `params` (`dp_list_cost`,
`reachable_sums`, `final_states`, the partner's cost and the pair's cost ratio).

Readings and deviations (worth a reviewer's attention):

- §2.11 also asks to match "the ratio order" and "the answers and values of RATIO, VALUE and
  LARGEST-FIT". A twin that keeps those (same items and values, LOW's weights perturbed) was
  found in about 1% of draws and then moved the DP cost by only ~1.5×, so this generator follows
  the library's worked pair (E6-a / E6-b: n, digit lengths, W ± 3 and the optimal-vs-RATIO gap
  controlled), adding the optimal-subset size. The pair is two independent bases (a matched
  control, like C E5's), not an edit of one another.
- Values track weights (v = w + noise). With independent random values the Pareto-pruned list
  stays small for any weights (measured median high/low cost ratio ~1.5); with v ≈ w dominance
  prunes little and |L| follows the reachable sums (median ratio ~2.4 at n = 16, ~3.3 at
  n = 24). |L| itself is smaller than the doc's estimates (LOW averages ~20-35 states per item,
  HIGH ~50-115; the doc quotes 20-80 vs 500-5,000).
- n = 24 needs the validator's knapsack enumeration beyond 22 items: `validate/independent.py`
  gained a meet-in-the-middle enumeration for packing instances of 23-40 items.
- Design (a), the trace re-analysis of E1 / E2 under the budget factor, uses no new items.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash, witness_channel
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.b1_b import dp_list
from reasoning_heuristics.heuristics.knapsack import greedy_take, sorted_items
from reasoning_heuristics.heuristics.tasks import KnapsackTask, load_task
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "B1/G", "E6"
LEXICON_PARTITIONED = False
DIALS = ("LOW", "HIGH")
DEFAULTS = {"sizes": [16, 24], "capacity_share": 0.4, "noise": 9, "min_cost_ratio": 2.0, "partners": 80,
            "max_attempts": 4000}
FORMAT = "After the line ANSWER:, the letters of the chosen items in alphabetical order"
GREEDY = {"RATIO": "RATIO", "VALUE": "VALUE", "LARGEST-FIT": "WEIGHT"}


def cells(params: dict[str, Any]) -> list[str]:
    return [f"N{n}/{d}" for n in params.get("sizes", DEFAULTS["sizes"]) for d in DIALS]


def prompt_of(k: Knapsack) -> str:
    lines = [f"You are packing a bag that can hold at most {k.capacity} kg. The items are:"]
    lines += [f"{nm}: weight {w} kg, value {v}" for nm, w, v in zip(k.names, k.weights, k.values)]
    lines += ["", f"Choose items so that the total weight is at most {k.capacity} kg and the total value is as large as "
              "possible. Think as carefully as you need to. After the line ANSWER:, write the letters of the chosen "
              "items in alphabetical order, separated by commas."]
    return "\n".join(lines)


def optimum_count(k: Knapsack) -> tuple[int, int]:
    """(optimum, number of optimal subsets): a DP over exact total weight with subset counts."""
    W = k.capacity
    best = np.full(W + 1, -1, dtype=np.int64)
    count = np.zeros(W + 1, dtype=object)
    best[0], count[0] = 0, 1
    for v, w in zip(k.values, k.weights):
        if w > W:
            continue
        nb, nc = best.copy(), count.copy()
        shifted = np.full(W + 1, -1, dtype=np.int64)
        shifted[w:] = np.where(best[:W + 1 - w] >= 0, best[:W + 1 - w] + v, -1)
        for c in np.nonzero(shifted >= 0)[0]:
            if shifted[c] > nb[c]:
                nb[c], nc[c] = shifted[c], count[c - w]
            elif shifted[c] == nb[c]:
                nc[c] = nc[c] + count[c - w]
        best, count = nb, nc
    opt = int(best.max())
    return opt, int(sum(count[c] for c in range(W + 1) if best[c] == opt))


def greedy_answers(k: Knapsack) -> dict[str, list[str]]:
    return {lbl: sorted(greedy_take(k, sorted_items(k, score), False)[0]) for lbl, score in GREEDY.items()}


def profile(k: Knapsack) -> dict[str, Any]:
    from reasoning_heuristics.problems.knapsack.knapsack import solve_dp

    opt, chosen = solve_dp(k)
    greedy = greedy_answers(k)
    out = {"optimum": opt, "optimal_set": sorted(chosen), "greedy": greedy, "gap": opt - k.value_of(greedy["RATIO"])}
    return out


def complete(k: Knapsack, prof: dict[str, Any]) -> dict[str, Any]:
    """Add the expensive readouts: the number of optimal subsets and the DP-LIST trace."""
    _, n_opt = optimum_count(k)
    _, trace = dp_list(k)
    return {**prof, "n_optimal": n_opt, "cost": trace["cost"], "final_states": trace["final_states"],
            "reachable_sums": trace["reachable_sums"]}


def _values(weights: list[int], rng: np.random.Generator, noise: int) -> tuple[int, ...] | None:
    for _ in range(100):
        v = [min(99, max(10, w + int(rng.integers(-noise, noise + 1)))) for w in weights]
        if len(set(v)) == len(v):
            return tuple(v)
    return None


def low_instance(n: int, rng: np.random.Generator, p: dict[str, Any]) -> Knapsack | None:
    base = sorted(int(x) for x in rng.choice(np.arange(20, 91, 10), size=3, replace=False))
    group = [int(x) for x in rng.integers(0, 3, size=n)]
    if min(group.count(g) for g in range(3)) < 2:
        return None
    weights = [base[g] for g in group]
    values = _values(weights, rng, p["noise"])
    if values is None:
        return None
    names = tuple(chr(ord("A") + i) for i in range(n))
    return Knapsack(names, values, tuple(weights), int(round(p["capacity_share"] * sum(weights))))


def high_partner(low: Knapsack, rng: np.random.Generator, p: dict[str, Any]) -> Knapsack | None:
    """Generic two-digit weights, nudged until the capacity is within 3 of LOW's."""
    n, share = low.n, p["capacity_share"]
    w = [int(x) for x in rng.integers(10, 100, size=n)]
    for _ in range(10_000):
        need = low.capacity / share - sum(w)
        if abs(round(share * sum(w)) - low.capacity) <= 3:
            break
        i = int(rng.integers(n))
        step = int(np.sign(need)) * int(rng.integers(1, 2 + min(20, int(abs(need)))))
        w[i] = min(99, max(10, w[i] + step))
    else:
        return None
    values = _values(w, rng, p["noise"])
    if values is None:
        return None
    return Knapsack(low.names, values, tuple(w), int(round(share * sum(w))))


def matched(lo: dict[str, Any], hi: dict[str, Any], p: dict[str, Any]) -> str | None:
    """None if the pair is matched as designed, else the first reason it is not (cheap checks
    first; the expensive readouts are only consulted when present)."""
    if lo["gap"] < 1 or hi["gap"] < 1:
        return "RATIO optimal"
    if abs(lo["gap"] - hi["gap"]) > 1:
        return "optimal-vs-RATIO gaps differ by more than 1"
    if len(lo["optimal_set"]) != len(hi["optimal_set"]):
        return "optimal subsets differ in size"
    if "n_optimal" in hi:
        if lo["n_optimal"] != 1 or hi["n_optimal"] != 1:
            return "optimum not unique"
        if hi["cost"] < p["min_cost_ratio"] * lo["cost"]:
            return "DP-LIST cost ratio below the minimum"
    return None


def members() -> list:
    return [("EXACT", "EXACT", {}), ("DP-LIST (G)", "DP-LIST", {}), ("DP-ROUND(10) (B1)", "DP-ROUND", {"delta": 10}),
            ("RATIO (C)", "RATIO-SKIP", {}), ("VALUE (C)", "VALUE", {}), ("LARGEST-FIT (C)", "LARGEST-FIT", {})]


def build_set(n: int, bseed: int, tier: str, p: dict[str, Any], stats: GenStats) -> list | None:
    rng = rng_for(bseed, "B1E6knap")
    low = low_instance(n, rng, p)
    if low is None:
        stats.reject("LOW: weight groups or values out of range")
        return None
    lo = profile(low)
    if lo["gap"] < 1:
        stats.reject("LOW: RATIO optimal")
        return None
    lo = complete(low, lo)
    if lo["n_optimal"] != 1:
        stats.reject("LOW: optimum not unique")
        return None
    reason = "no partner"
    for _ in range(p["partners"]):
        high = high_partner(low, rng, p)
        if high is None:
            continue
        hi = profile(high)
        reason = matched(lo, hi, p)
        if reason is not None:
            continue
        hi = complete(high, hi)
        reason = matched(lo, hi, p)
        if reason is None:
            break
    else:
        stats.reject("HIGH: " + reason)
        return None
    sid = set_hash(bseed, n)
    profiles = {"LOW": lo, "HIGH": hi}
    out = []
    for dial, k in (("LOW", low), ("HIGH", high)):
        task = KnapsackTask(k)
        gt = truth(task)
        gt["optimal_set"] = profiles[dial]["optimal_set"]
        me, other = profiles[dial], profiles["HIGH" if dial == "LOW" else "LOW"]
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"N{n}/{dial}", domain="knapsack",
            framing="realistic: packing", prompt=prompt_of(k), answer_format=FORMAT, task=task, ground_truth=gt,
            specs=members(), channel=witness_channel("knapsack"), seed=bseed, tier=tier, generator=__name__,
            base_hash=sha(task.content_key()), source_hash=None, pair_id=f"E6-N{n}-{sid}",
            params={"design_cell": dial, "n": n, "capacity": k.capacity, "distinct_weights": len(set(k.weights)),
                    "dp_list_cost": me["cost"], "final_states": me["final_states"], "reachable_sums": me["reachable_sums"],
                    "partner_dp_list_cost": other["cost"], "pair_cost_ratio": round(hi["cost"] / lo["cost"], 3),
                    "opt_minus_ratio": me["gap"], "greedy_answers": me["greedy"], "optimal_size": len(me["optimal_set"]),
                    "noise": p["noise"], "min_cost_ratio": p["min_cost_ratio"]},
            notes="A low-R / high-R pair matched on n, capacity (±3), digit lengths, the optimal-vs-RATIO gap and the "
                  "optimal-subset size; the number of reachable (weight, value) states differs. The evidence is process cost.",
            cell_note=f"E6 n = {n}, {dial}-R.",
        ))
    return out


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    ratios = []
    for n in p["sizes"]:
        done = 0
        while done < per_cell:
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            CC.guard(attempt, p, stats, f"E6-N{n}")
            set_items = build_set(n, bseed, tier, p, stats)
            if set_items is None:
                continue
            problems = check_set(set_items)
            if problems:
                stats.reject("set invariant failed: " + problems[0][:60])
                continue
            items += set_items
            ratios.append(set_items[0].params["pair_cost_ratio"])
            done += 1
            stats.accepted += 1
    out = stats.to_json()
    out["pair_cost_ratio"] = {"min": min(ratios), "median": float(np.median(ratios)), "max": max(ratios)} if ratios else None
    return items, out


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params["design_cell"]: it for it in items}
    if sorted(by) != sorted(DIALS):
        return [f"set has cells {sorted(by)}"]
    lo_k, hi_k = (load_task(by[d].instance).knapsack for d in DIALS)
    if lo_k.n != hi_k.n or abs(lo_k.capacity - hi_k.capacity) > 3 or lo_k.names != hi_k.names:
        errs.append("the pair differs in n or names, or in capacity by more than 3")
    if any(not 10 <= x <= 99 for x in lo_k.weights + hi_k.weights + lo_k.values + hi_k.values):
        errs.append("a weight or value is not two-digit")
    if len(set(lo_k.weights)) != 3 or min(lo_k.weights.count(w) for w in set(lo_k.weights)) < 2:
        errs.append("LOW does not have 3 distinct weights, each repeated")
    lo, hi = complete(lo_k, profile(lo_k)), complete(hi_k, profile(hi_k))
    reason = matched(lo, hi, {"min_cost_ratio": by["LOW"].params["min_cost_ratio"]})
    if reason is not None:
        errs.append("pair not matched: " + reason)
    for d, prof in (("LOW", lo), ("HIGH", hi)):
        it = by[d]
        if it.predictions["DP-LIST (G)"]["answer"] != it.predictions["EXACT"]["answer"]:
            errs.append(f"{d}: DP-LIST's answer is not the optimum")
        if it.params["dp_list_cost"] != prof["cost"] or it.predictions["DP-LIST (G)"]["trace_features"]["cost"] != prof["cost"]:
            errs.append(f"{d}: the recorded DP-LIST cost differs from the member's")
    return errs
