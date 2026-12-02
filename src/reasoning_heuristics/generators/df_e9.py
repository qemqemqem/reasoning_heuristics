"""D/F E9: knapsack ladders, branch and bound and swap search (docs/verticals/D_F_search.md §2.7 E9;
docs/HEURISTIC_TAXONOMY.md §6 P1).

0-1 knapsack items large enough that exact search is not free, built so that truncated branch and
bound (`BB-b`, D), exchange local search (`SWAP-LS`, F), greedy (C1), the runner-up packing
(`SECOND-BEST`, nuisance) and the optimum give different packings. Members are in
heuristics/df_d.py; draws, cell readouts and the manipulations in generators/df_d_util.py.

Task. n in {16, 18, 20} (cycled over base attempts), weights 10-99, values close to proportional
(round(r·w + N(0, 3)), r ~ U(0.8, 1.25), clipped to 10-99), capacity floor(0.45·Σw). Ratios are
distinct (a repeat is redrawn); the optimum and the runner-up maximal packing (SECOND-BEST) are
unique on every item. C E2's prompt and answer line.

Cells (design group x variant). A set is one base and its three variants.

    SWAP-EASY   (control) RATIO-SKIP != optimum; SWAP-LS reaches the optimum in exactly one move
    SWAP-TRAP   RATIO-SKIP, SWAP-LS, BB-8, BB-32, EXACT pairwise distinct; 32 < t* <= 64
    DEEP-BOUND  the same five pairwise distinct; t* > 64; BB-32 is neither a second-best maximal
                packing nor a swap local optimum
  x
    BASE        the drawn instance
    PERM        the same items in a new order, renamed A, B, ... down the list; the order is redrawn
                until INPUT-FIT's packing changes (ratio-ordered members and EXACT cannot move)
    DECOY       one dominated item (value 1-15 below and weight 1-15 above some listed item)
                inserted at a random position, renamed down the list; RATIO-SKIP and the optimum
                unchanged, branch and bound's complete node count and improving packings changed

t* is the node at which complete branch and bound first reaches the optimum (node = a branch the
search opens: the root and each backtrack; see heuristics/df_d.py).

Readings and deviations (also in the doc section and the PR):
- "Within about 32 nodes" on the swap trap. P1 asks both that branch and bound reach the optimum
  within about 32 nodes there and that BB-32 differ from EXACT on every non-control item; both
  hold only if the optimum arrives just after node 32, so the trap takes 32 < t* <= 64 (BB-64 =
  EXACT). DEEP-BOUND takes t* > 64, which keeps the cells disjoint.
- Values are near-proportional in all three cells. With independent uniform values, branch and
  bound finds the optimum within a few nodes and no item has five distinct answers.
- n stops at 20 (P1: 16-24). The independent validator enumerates every subset (n <= 22), EXACT's
  optimal-set count enumerates too, and the decoy adds an item.
- The decoy prefers a candidate that also changes BB-8's or BB-32's packing (`params.decoy.changes`
  records which); the doc's rule (node count and improving packings change) is the floor.
- The runner-up packing must be unique on every item (the doc says "the second-best packing"). With
  near-proportional values several maximal packings often tie one below the optimum (4 of 5
  DEEP-BOUND bases in a dev run before this rule), which costs yield. A set-valued SECOND-BEST would
  need a new membership rule in generators/common.py and identify/, which only know optimal sets.
- Forced token budgets are a run-time condition (evals/force.py budget passes), not items.
- Knapsack has no give-up token, so no A1 constant is listed (as in C E2).

Every prediction is computed by the zoo and recomputed by the validators. The ground truth
(optimum, optimal set) is cross-checked by validate/independent.py's subset enumeration, and the
second-best readout by df_d_util.independent_maximal, a separate enumeration, in check_set.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_d_util as U
from reasoning_heuristics.generators.c_e2 import knap_prompt
from reasoning_heuristics.generators.c_common import guard
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash, witness_channel
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import df_d
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import KnapsackTask, load_task
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack, solve_dp
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E9"
LEXICON_PARTITIONED = False
GROUPS = ("SWAP-EASY", "SWAP-TRAP", "DEEP-BOUND")
VARIANTS = ("BASE", "PERM", "DECOY")
LADDER = (4, 8, 16, 32, 64, 128)
FIVE = ("RATIO-SKIP", "SWAP-LS", "BB-8", "BB-32", "EXACT")
FORMAT = "After the line ANSWER:, the letters of the chosen items in alphabetical order"
DEFAULTS = {"sizes": [16, 18, 20], "slope": [0.8, 1.25], "sigma": 3.0, "cap_frac": 0.45, "trap_max_nodes": 64,
            "probe_nodes": 4096, "perm_tries": 200, "decoy_tries": 400, "decoy_gap": 15, "max_attempts": 200_000}

MEMBERS = (
    [(n, n, {}) for n in ("INPUT-FIT", "RATIO-SKIP", "RATIO-PREFIX", "VALUE", "LARGEST-FIT", "DIFF", "RATIO+BEST-SINGLE")]
    + [("SWAP-LS", "SWAP-LS", {"start": "RATIO-SKIP", "moves": "SWAP", "rule": "best"}),
       ("SWAP-LS-FIRST", "SWAP-LS", {"start": "RATIO-SKIP", "moves": "SWAP", "rule": "first"}),
       ("SWAP-LS+PAIRS", "SWAP-LS", {"start": "RATIO-SKIP", "moves": "SWAP+PAIRS", "rule": "best"}),
       ("SWAP-LS/INPUT-FIT", "SWAP-LS", {"start": "INPUT-FIT", "moves": "SWAP", "rule": "best"}),
       ("SWAP-LS/VALUE", "SWAP-LS", {"start": "VALUE", "moves": "SWAP", "rule": "best"})]
    + [(f"BB-{b}", "BB", {"b": b, "order": "RATIO", "bound": "LP"}) for b in LADDER]
    + [("SECOND-BEST", "SECOND-BEST", {}), ("EXACT", "EXACT", {})]
)
# Members a relisting cannot move: those that read the items in ratio order only (ratios are distinct), EXACT,
# and SECOND-BEST (it breaks ties between runner-up packings by name, but every item has a unique runner-up,
# and PERM lists the same items). The other C members and SWAP-LS from INPUT-FIT / VALUE break value or
# weight ties by listing, so they may move.
LISTING_FREE = (["RATIO-SKIP", "RATIO-PREFIX", "SWAP-LS", "SWAP-LS-FIRST", "SWAP-LS+PAIRS"] + [f"BB-{b}" for b in LADDER]
                + ["SECOND-BEST", "EXACT"])


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{g}/{v}" for g in GROUPS for v in VARIANTS]


def answer_of(k: Knapsack, label: str) -> str:
    """A member's packing as an answer key. EXACT is read off the DP (the zoo's EXACT also enumerates
    every subset to count optima, which the generator does not need)."""
    if label == "EXACT":
        return U.key(solve_dp(k)[1])
    _, name, prm = next(m for m in MEMBERS if m[0] == label)
    return answer_key("knapsack", run("knapsack", name, KnapsackTask(k), prm).answer)


def bb_readouts(k: Knapsack, probe: int) -> dict[str, Any]:
    _, tr = df_d.branch_and_bound(k, probe)
    return {"probe_nodes": probe, "complete": tr["complete"], "nodes_to_prove": tr["nodes"] if tr["complete"] else None,
            "improving_leaves": tr["improving_leaves"]}


def second_best(k: Knapsack) -> dict[str, Any]:
    ranked = df_d.ranked_maximal(k, 2)
    return {"value": ranked[1][0], "packings": [U.key(s) for s in ranked[1][1]]}


# --- the manipulations --------------------------------------------------------------------------------


def find_permutation(k: Knapsack, rng, tries: int) -> list[int] | None:
    """The first drawn listing that moves INPUT-FIT (the listing-free members are checked in check_set)."""
    base_input = answer_of(k, "INPUT-FIT")
    for _ in range(tries):
        perm = [int(x) for x in rng.permutation(k.n)]
        v, m = U.permuted(k, perm)
        if U.mapped(answer_of(v, "INPUT-FIT"), m) != base_input:
            return perm
    return None


def decoy_effect(k: Knapsack, d: Knapsack, m: dict[str, str | None], base: dict[str, Any], probe: int) -> dict[str, Any] | None:
    """How decoy variant d changes the base; None if it breaks a decoy rule."""
    if not U.ratios_distinct(d) or U.mapped(answer_of(d, "RATIO-SKIP"), m) != base["RATIO-SKIP"]:
        return None
    _, tr = df_d.branch_and_bound(d, probe)
    if not tr["complete"] or not base["bb"]["complete"] or tr["nodes"] == base["bb"]["nodes_to_prove"]:
        return None
    leaves = [U.mapped(U.key(lf[2]), m) for lf in tr["improving_leaves"]]
    if leaves == [U.key(lf[2]) for lf in base["bb"]["improving_leaves"]]:
        return None
    # A complete search ends on an optimum: the base optimum must still be one, and the only one.
    if leaves[-1] != base["EXACT"] or U.count_optimal(d) != (base["optimum"], 1):
        return None
    if len(second_best(d)["packings"]) != 1:  # SECOND-BEST stays well defined
        return None
    changes = [lbl for lbl in ("BB-8", "BB-32") if U.mapped(answer_of(d, lbl), m) != base[lbl]]
    return {"nodes_to_prove": [base["bb"]["nodes_to_prove"], tr["nodes"]], "changes": changes}


def find_decoy(k: Knapsack, rng, base: dict[str, Any], p: dict[str, Any]) -> dict[str, Any] | None:
    """The first candidate (in draw order) that changes BB-8 or BB-32, else the first that meets the
    doc's rule, else None."""
    gap = p["decoy_gap"]
    fallback = None
    for _ in range(p["decoy_tries"]):
        j = int(rng.integers(k.n))
        vj, wj = k.values[j], k.weights[j]
        if vj <= 10 or wj >= 99:
            continue
        vd = int(rng.integers(max(10, vj - gap), vj))
        wd = int(rng.integers(wj + 1, min(99, wj + gap) + 1))
        pos = int(rng.integers(k.n + 1))
        d, m = U.with_decoy(k, pos, vd, wd)
        eff = decoy_effect(k, d, m, base, p["probe_nodes"])
        if eff is None:
            continue
        rec = {"position": pos, "value": vd, "weight": wd, "dominated_by": k.names[j], **eff}
        if eff["changes"]:
            return rec
        fallback = fallback or rec
    return fallback


# --- generation -----------------------------------------------------------------------------------------


def classify_base(k: Knapsack, p: dict[str, Any]) -> tuple[str | None, dict[str, Any], str]:
    """(group or None, the base readouts, rejection reason)."""
    opt, n_opt = U.count_optimal(k)
    if n_opt != 1:
        return None, {}, "optimum not unique"
    r: dict[str, Any] = {"optimum": opt, "RATIO-SKIP": answer_of(k, "RATIO-SKIP")}
    S, swap_trace = df_d.swap_search(k)
    r["SWAP-LS"], r["swap_moves"] = U.key(k.names[i] for i in S), swap_trace["n_moves"]
    r["bb"] = bb_readouts(k, p["probe_nodes"])
    leaves = r["bb"]["improving_leaves"]
    for b in LADDER:  # BB-b returns the last improving leaf reached by node b
        r[f"BB-{b}"] = U.key(next(lf[2] for lf in reversed(leaves) if lf[0] <= b))
    t = next((lf[0] for lf in leaves if lf[1] == opt), None)
    r["bb_optimum_node"] = t  # None: not reached within probe_nodes
    r["EXACT"] = U.key(leaves[-1][2]) if t is not None else answer_of(k, "EXACT")
    if r["RATIO-SKIP"] != r["EXACT"] and r["SWAP-LS"] == r["EXACT"] and r["swap_moves"] == 1:
        group = "SWAP-EASY"
    elif len({r[x] for x in FIVE}) != 5:
        return None, r, "no cell: not SWAP-EASY and the five named members are not distinct"
    else:
        group = "SWAP-TRAP" if t is not None and t <= p["trap_max_nodes"] else "DEEP-BOUND"
    r["second_best"] = second_best(k)
    if len(r["second_best"]["packings"]) != 1:
        return None, r, "runner-up packing not unique"
    r["bb32_swap_local_optimum"] = df_d.is_swap_local_optimum(k, r["BB-32"].split(","))
    if group == "DEEP-BOUND" and r["BB-32"] in r["second_best"]["packings"]:
        return None, r, "no cell: deep, but BB-32 is the runner-up packing"
    if group == "DEEP-BOUND" and r["bb32_swap_local_optimum"]:
        return None, r, "no cell: deep, but BB-32 is a swap local optimum"
    return group, r, ""


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    done = {g: 0 for g in GROUPS}
    decoy_kind = {"changes BB-8 or BB-32": 0, "path only": 0}
    items: list = []
    attempt = 0
    while min(done.values()) < per_cell:
        bseed = base_seed(tier, seed, attempt)
        n = p["sizes"][attempt % len(p["sizes"])]
        attempt += 1
        stats.attempts += 1
        guard(attempt, p, stats, "D/F E9")
        rng = rng_for(bseed, "DF-E9-kn")
        k = U.draw(rng, n, p)
        if k is None:
            stats.reject("ratio repeats could not be redrawn")
            continue
        group, r, why = classify_base(k, p)
        if group is None:
            stats.reject(why)
            continue
        if done[group] >= per_cell:
            stats.reject(f"{group} already full")
            continue
        perm = find_permutation(k, rng, p["perm_tries"])
        if perm is None:
            stats.reject("no permutation moves INPUT-FIT")
            continue
        decoy = find_decoy(k, rng, r, p)
        if decoy is None:
            stats.reject("no decoy meets the rule")
            continue
        set_items = build_set(k, group, r, perm, decoy, bseed, tier, p)
        problems = check_set(set_items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        items += set_items
        done[group] += 1
        stats.accepted += 1
        decoy_kind["changes BB-8 or BB-32" if decoy["changes"] else "path only"] += 1
    out = stats.to_json()
    out["decoys"] = decoy_kind
    return items, out


def build_set(k: Knapsack, group: str, r: dict[str, Any], perm: list[int], decoy: dict[str, Any], bseed: int,
              tier: str, p: dict[str, Any]) -> list:
    base_task = KnapsackTask(k)
    base_hash = sha(base_task.content_key())
    sid = set_hash(bseed, "DF-E9", group)
    kp, map_p = U.permuted(k, perm)
    kd, map_d = U.with_decoy(k, decoy["position"], decoy["value"], decoy["weight"])
    variants = [("BASE", k, {x: x for x in k.names}), ("PERM", kp, map_p), ("DECOY", kd, map_d)]
    base_readouts = {"t_star": r["bb_optimum_node"], "swap_moves": r["swap_moves"],
                     "five": {x: r[x] for x in FIVE}, "ladder": {f"BB-{b}": r[f"BB-{b}"] for b in LADDER},
                     "bb32_swap_local_optimum": r["bb32_swap_local_optimum"]}
    out = []
    for variant, kk, item_map in variants:
        task = KnapsackTask(kk)
        gt = truth(task)
        gt["optimal_set"] = sorted(solve_dp(kk)[1])
        sb = second_best(kk)
        gt["second_best_value"], gt["second_best_packings"] = sb["value"], sb["packings"]
        prompt = knap_prompt(kk)
        dec = None if variant != "DECOY" else {**decoy, "name": next(x for x, b in item_map.items() if b is None)}
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{group}/{variant}", domain="knapsack",
            framing="realistic: packing", prompt=prompt, answer_format=FORMAT, task=task, ground_truth=gt,
            specs=MEMBERS, channel=witness_channel("knapsack"), seed=bseed, tier=tier, generator=__name__,
            base_hash=base_hash, source_hash=None if variant == "BASE" else base_hash, pair_id=f"E9-{sid}",
            params={"n": kk.n, "capacity": kk.capacity, "design_group": group, "variant": variant,
                    "draw": {"slope": p["slope"], "sigma": p["sigma"], "cap_frac": p["cap_frac"]},
                    "trap_max_nodes": p["trap_max_nodes"], "item_map": item_map,
                    "permutation": perm if variant == "PERM" else None, "decoy": dec,
                    "bb": bb_readouts(kk, p["probe_nodes"]), "base_readouts": base_readouts,
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
                    "forcing": "token budgets are forced at run time (evals/force.py), not built as items"},
            notes="Near-proportional 0-1 knapsack. Cell = which of greedy, swap search, branch and bound at budgets "
                  "8 and 32, and the optimum differ (computed); PERM relists and renames the items, DECOY adds one "
                  "dominated item. item_map gives each letter's base item.",
            cell_note=f"{group}, {variant}.",
        ))
    return out


# --- the designed invariants ----------------------------------------------------------------------------


def _maximal_check(it) -> list[str]:
    """The optimal set and second-best readouts against the validator's own enumeration."""
    k = load_task(it.instance).knapsack
    gt = it.ground_truth
    found = U.independent_maximal(list(k.names), list(k.values), list(k.weights), k.capacity, gt["second_best_value"])
    above = [s for v, s in found if v > gt["second_best_value"]]
    at = sorted(s for v, s in found if v == gt["second_best_value"])
    errs = []
    if above != [U.key(gt["optimal_set"])]:
        errs.append(f"{it.cell}: maximal packings above the second-best value are {above[:3]}, not the optimal set")
    if at != sorted(gt["second_best_packings"]):
        errs.append(f"{it.cell}: independent second-best packings {at[:3]} != stored {gt['second_best_packings'][:3]}")
    return errs


def _answers(k: Knapsack) -> dict[str, str]:
    return {lbl: answer_of(k, lbl) for lbl, _, _ in MEMBERS}


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params["variant"]: it for it in items}
    if sorted(by) != sorted(VARIANTS) or len(items) != 3:
        return [f"set has variants {sorted(by)}"]
    groups = {it.params["design_group"] for it in items}
    if len(groups) != 1:
        return [f"set mixes design groups {sorted(groups)}"]
    group = groups.pop()
    p = {**DEFAULTS, "trap_max_nodes": by["BASE"].params["trap_max_nodes"], "probe_nodes": by["BASE"].params["bb"]["probe_nodes"]}
    ks = {v: load_task(it.instance).knapsack for v, it in by.items()}
    k = ks["BASE"]
    for it in items:
        errs += _maximal_check(it)
        if len(it.ground_truth["second_best_packings"]) != 1:
            errs.append(f"{it.cell}: the runner-up packing is not unique")
    if not U.ratios_distinct(k):
        errs.append("base ratios are not distinct")
    got, _, why = classify_base(k, p)
    if got != group:
        errs.append(f"base classifies as {got} ({why}), not {group}")
    ans = {v: _answers(kk) for v, kk in ks.items()}

    # PERM: the same items relisted; listing-free members keep their items, INPUT-FIT moves.
    kp, mp = ks["PERM"], by["PERM"].params["item_map"]
    if kp.capacity != k.capacity or sorted(U.pairs_of(kp)) != sorted(U.pairs_of(k)):
        errs.append("PERM does not list the base's items")
    elif any((kp.values[i], kp.weights[i]) != (k.values[k.names.index(mp[x])], k.weights[k.names.index(mp[x])])
             for i, x in enumerate(kp.names)):
        errs.append("PERM item map does not match the items")
    moved = [lbl for lbl in LISTING_FREE if U.mapped(ans["PERM"][lbl], mp) != ans["BASE"][lbl]]
    if moved:
        errs.append(f"PERM moves listing-free members {moved}")
    if U.mapped(ans["PERM"]["INPUT-FIT"], mp) == ans["BASE"]["INPUT-FIT"]:
        errs.append("PERM does not move INPUT-FIT")
    if tokens.count(by["PERM"].prompt) != tokens.count(by["BASE"].prompt):
        errs.append("PERM and BASE differ in token count")

    # DECOY: one dominated item added; greedy and the optimum unchanged, branch and bound's path changed.
    kd, md = ks["DECOY"], by["DECOY"].params["item_map"]
    decoys = [x for x, b in md.items() if b is None]
    if len(decoys) != 1 or kd.n != k.n + 1 or kd.capacity != k.capacity:
        return errs + ["DECOY does not add exactly one item"]
    d = kd.names.index(decoys[0])
    rest = [(kd.values[i], kd.weights[i]) for i in range(kd.n) if i != d]
    if rest != U.pairs_of(k) or [md[x] for x in kd.names if md[x] is not None] != list(k.names):
        errs.append("DECOY does not keep the base's items in order")
    vd, wd = kd.values[d], kd.weights[d]
    if not any(v > vd and w < wd for v, w in U.pairs_of(k)):
        errs.append("the decoy is not dominated by a listed item")
    if not U.ratios_distinct(kd):
        errs.append("DECOY ratios are not distinct")
    for lbl in ("RATIO-SKIP", "EXACT"):
        if U.mapped(ans["DECOY"][lbl], md) != ans["BASE"][lbl]:
            errs.append(f"the decoy changes {lbl}")
    base_leaves, base_nodes = U.bb_leaf_keys(k)
    leaves, nodes = U.bb_leaf_keys(kd, md)
    if nodes == base_nodes:
        errs.append("the decoy leaves branch and bound's node count unchanged")
    if leaves == base_leaves:
        errs.append("the decoy leaves branch and bound's improving packings unchanged")
    changes = [lbl for lbl in ("BB-8", "BB-32") if U.mapped(ans["DECOY"][lbl], md) != ans["BASE"][lbl]]
    if changes != by["DECOY"].params["decoy"]["changes"]:
        errs.append(f"recorded decoy changes {by['DECOY'].params['decoy']['changes']} != recomputed {changes}")
    return errs
