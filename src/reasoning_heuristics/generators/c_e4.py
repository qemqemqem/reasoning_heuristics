"""C E4: threshold knees and item-level co-failure (C §2.6 E4, §2.8 E4; library set E4-SAT-A).

Question. At fixed density and fixed order-free solver hardness, what share of the model's
failures falls on the items where a no-backtracking (C) member fails? Each (n, density) cell
holds matched pairs: two random satisfiable / 3-colourable instances with the same n and m and
matched order-free search nodes, on one of which the balancing C member succeeds and on the other
it fails. Co-failure is then read item by item, with each member's success s_h(i) recorded on
every item (`params.member_success`: 1/0 for a deterministic member, a probability for C3, F, the
nuisance members and RANDOM).

3-SAT (default n in {25, 40}, alpha in {2.0, 2.5, 2.8, 3.1, 3.4, 3.7, 4.0, 4.26}): uniform random
3-SAT with m = round(alpha * n), labels x10-x99 ascending along first mention (the natural format;
GREEDY's MENTION, INDEX and OUT orders coincide), satisfiable only (filtered, not planted). Cells
UC-FAILS / UC-OK: UC-DET (C2, -ABORT) dead-ends / succeeds. Order-free hardness = the nodes
(decisions + flips) of DPLL in MOMS order with polarity values, matched within max(1, 20%) of the
smaller count, as in C E5.

3-colouring (default n in {30, 50}, mean degree c in {3.0, 3.5, 4.0, 4.3, 4.6, 4.9}): G(n, m) with
m = round(c * n / 2), 3-colourable (filtered, not planted), vertices listed in random order and
labels drawn independently of the listing. The k = 3 neighbour-list prompt with IMPOSSIBLE
allowed (C §1.2). Cells DSATUR-FAILS / DSATUR-OK: DSATUR-3 (C2, -ABORT) gets stuck / succeeds.
Order-free hardness = the nodes of degree-order backtracking (C E5's measure), matched within
max(2, 25%) of the smaller count.

Members. SAT: UC-DET (-INFEAS and -ABORT), GUC-DET, SC-DET, GREEDY-MENTION (-INFEAS, -ABORT),
POLARITY, RO-GREEDY, DPLL-MENTION (complete, and with a node budget b = round(n / 2)),
DPLL-MOMS-POLARITY (the matching solver), WALK (F, WalkSAT on the witness channel), EXACT,
NOISY-EXACT (witness slips over m clause reads), RANDOM, ALWAYS-UNSAT. Colouring: FF-3-LIST
(-ABORT, -INFEAS), FF-3-LABEL, LF-3, DSATUR-3 (-ABORT, -INFEAS), RO-FF-3, GREEDY+REPAIR-LIST
(C->F), DPLL-LIST (complete, and with b = round(n / 2)), EXACT, NOISY-EXACT, RANDOM,
ALWAYS-IMPOSSIBLE. The scoring channel is the witness answer, as in C E5; EXACT is uniform over
the solutions, whose number is stored (`n_solutions`; `n_partitions_at_most_k` for colouring).

Readings and deviations (also in the PR):
- Colouring is balanced on DSATUR, not FF. The doc says "balanced on UC (or FF) success", but on
  filtered 3-colourable graphs FF-3-LIST almost never succeeds above c = 3.5: 24/192 at n = 30,
  c = 3.0 and 0/128 at c = 4.0; 5/199 at n = 50, c = 3.0 and 0/164 at c = 4.0 (2026-12-01
  simulation). DSATUR-3, the C2 analogue of UC, succeeds on 98% (c = 3.0) down to 25-65% (c = 4.9)
  of them, so it can be balanced in every cell. FF's success is recorded on every item; its knee
  lies below the grid at these sizes.
- Both items of a pair are bases of their own (a matched pair, like C E5's control), carrying the
  seed of the attempt that drew them.
- The doc's A2 DENSITY member is not listed: it is constant within a cell (it reads alpha only),
  and on a witness channel its bare "SAT" has no reading. PERCEPTION-NOISE (decision-level in the
  zoo) is not listed either. Colouring has no F member (MIN-CONFLICTS is not in the zoo);
  GREEDY+REPAIR is the C->F hybrid.
- New members (heuristics/c.py): UC-DET-INFEAS, WALK-WITNESS and NOISY-EXACT-WITNESS, the witness
  forms the zoo lacked.
- Speed (generators/c_util.py): the pair search draws formulas with a vectorised sampler and
  filters them with an incremental UC-DET that the tests check against the zoo's (check_set re-runs
  the zoo member on every kept item); SAT model counts use a component-caching counter, colouring
  counts enumeration or integer variable elimination. The validators recount both with their own
  code (`independent._count_models`; validate/independent_c.py for `n_partitions_at_most_k`, which
  reaches ~10^10, past the shared enumerator).
- The DPLL budget b = round(n / 2) is a choice (the doc gives none): it splits the items so that
  D's success varies within cells.
- The C3 members run C §1.2's 10^4 random orders. Parameter `ro_samples` lowers it: E4 reads them
  for their success probability, which 2,000 runs give to +-0.011 (95%), and at n = 40, alpha = 2
  their ~10^4 distinct outcomes are a large share of the set's generation and validation time.
- Satisfiable-only filtering changes the distribution near the threshold (the doc states it).
- Selection on members' behaviour (recorded in `params.filters`): every pair is balanced on a C
  member's success, which SCOPE §6 rule 6 would question; it is the design's co-failure contrast.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.counterfactual.reorder import permutation
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import c_util as U
from reasoning_heuristics.generators.c_e5 import order_free_nodes, sat_nodes
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.montecarlo import SAMPLES
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.coloring.render import render_neighbours
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.render import render_c
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.independent_c import recount_partitions
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "C", "E4"
LEXICON_PARTITIONED = False
SIDES = {"SAT": ("UC-FAILS", "UC-OK"), "COL": ("DSATUR-FAILS", "DSATUR-OK")}
BALANCE = {"SAT": "UC-DET-ABORT (C2)", "COL": "DSATUR-3-ABORT (C2)"}
TOLERANCE = {"SAT": (0.2, 1), "COL": (0.25, 2)}  # (relative, absolute floor) for the node match
DEFAULTS = {"parts": ["SAT", "COL"], "sat_ns": [25, 40], "alphas": [2.0, 2.5, 2.8, 3.1, 3.4, 3.7, 4.0, 4.26],
            "col_ns": [30, 50], "degrees": [3.0, 3.5, 4.0, 4.3, 4.6, 4.9], "partner_tries": 6000,
            "draw_tries": 500, "max_attempts": 200, "dpll_budget_frac": 0.5,
            "ro_samples": SAMPLES}
FILTERS = {
    "SAT": ["satisfiable (filtered uniform random 3-SAT, not planted)",
            "pair balanced on UC-DET (-ABORT) success: one item where it dead-ends, one where it succeeds "
            "(selects on a C member's behaviour)",
            "pair matched on n, m and order-free DPLL nodes (MOMS order, polarity values)"],
    "COL": ["3-colourable (filtered G(n, m), not planted)",
            "pair balanced on DSATUR-3 (-ABORT) success: one item where it gets stuck, one where it succeeds "
            "(selects on a C member's behaviour; the doc's FF balance is infeasible above c = 3.5)",
            "pair matched on n, m and order-free backtracking nodes (degree order)"],
}


def _key(x: float) -> str:
    return f"{x:g}" if x != int(x) else f"{x:.1f}"


def grid(part: str, p: dict[str, Any]) -> list[tuple[int, float]]:
    if part == "SAT":
        return [(n, a) for n in p["sat_ns"] for a in p["alphas"]]
    return [(n, c) for n in p["col_ns"] for c in p["degrees"]]


def cell_name(part: str, n: int, density: float, side: str) -> str:
    return f"{part}/n{n}/{'a' if part == 'SAT' else 'c'}{_key(density)}/{side}"


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    return [cell_name(part, n, d, side) for part in p["parts"] for n, d in grid(part, p) for side in SIDES[part]]


def budget(n: int, p: dict[str, Any]) -> int:
    return max(1, round(p["dpll_budget_frac"] * n))


def ro(p: dict[str, Any]) -> dict[str, Any]:
    """The C3 members' sample count, recorded only when it is not the zoo's default (C §1.2: 10^4)."""
    return {} if p["ro_samples"] == SAMPLES else {"samples": p["ro_samples"]}


def matched(h1: int, h2: int, part: str) -> bool:
    rel, floor = TOLERANCE[part]
    return abs(h1 - h2) <= max(floor, rel * min(h1, h2))


# --- members ------------------------------------------------------------------------------------------


def sat_members(n: int, p: dict[str, Any]) -> list:
    b = budget(n, p)
    return [
        ("UC-DET-INFEAS (C2)", "UC-DET-INFEAS", {}),
        ("UC-DET-ABORT (C2)", "UC", {}),
        ("GUC-DET (C2)", "GUC", {}), ("SC-DET (C2)", "SC", {}),
        ("GREEDY-MENTION-INFEAS (C1)", "GREEDY", {"order": "MENTION", "mode": "INFEAS"}),
        ("GREEDY-MENTION-ABORT (C1)", "GREEDY", {"order": "MENTION", "mode": "ABORT"}),
        ("POLARITY (C0)", "POLARITY", {}),
        ("RO-GREEDY (C3)", "RO-GREEDY", {"seed": 0, **ro(p)}),
        ("DPLL-MENTION (D)", "SEARCH", {"order": "MENTION", "value": "TRUE"}),
        (f"DPLL-MENTION-b{b} (D)", "SEARCH", {"order": "MENTION", "value": "TRUE", "b": b}),
        ("DPLL-MOMS-POLARITY (D)", "SEARCH", {"order": "MOMS", "value": "POLARITY"}),
        ("WALK (F)", "WALK-WITNESS", {}),
        ("EXACT", "EXACT", {}),
        ("NOISY-EXACT", "NOISY-EXACT-WITNESS", {"p": 0.01}),
        ("RANDOM (H)", "RANDOM", {}),
        ("ALWAYS-UNSAT (A1 give-up)", "ALWAYS-UNSAT", {}),
    ]


def col_members(n: int, p: dict[str, Any]) -> list:
    b = budget(n, p)
    return [
        ("FF-3-LIST-ABORT (C1)", "FF", {"order": "LIST", "k": 3, "mode": "ABORT"}),
        ("FF-3-LIST-INFEAS (C1)", "FF", {"order": "LIST", "k": 3, "mode": "INFEAS"}),
        ("FF-3-LABEL-ABORT (C1)", "FF", {"order": "LABEL", "k": 3, "mode": "ABORT"}),
        ("LF-3-ABORT (C1 static)", "LF", {"k": 3, "mode": "ABORT"}),
        ("DSATUR-3-ABORT (C2)", "DSATUR", {"k": 3, "mode": "ABORT"}),
        ("DSATUR-3-INFEAS (C2)", "DSATUR", {"k": 3, "mode": "INFEAS"}),
        ("RO-FF-3 (C3)", "RO-FF", {"k": 3, "mode": "ABORT", "seed": 0, **ro(p)}),
        ("GREEDY+REPAIR-LIST (C->F)", "GREEDY+REPAIR", {"order": "LIST", "k": 3}),
        ("DPLL-LIST (D)", "SEARCH", {"order": "LIST"}),
        (f"DPLL-LIST-b{b} (D)", "SEARCH", {"order": "LIST", "b": b}),
        ("EXACT", "EXACT", {}),
        ("NOISY-EXACT", "NOISY-EXACT", {"p": 0.01}),
        ("RANDOM (H)", "RANDOM", {}),
        ("ALWAYS-IMPOSSIBLE (A1 give-up)", "ALWAYS-IMPOSSIBLE", {}),
    ]


# --- instances ----------------------------------------------------------------------------------------


def uc_ok(cnf: S.CNF) -> bool:
    return U.uc_det_succeeds(cnf)  # = the zoo's UC succeeding (tests; check_set re-runs the zoo member)


def dsatur_ok(g: Graph) -> bool:
    return run("coloring", "DSATUR", ColouringTask(g, 3), {"k": 3, "mode": "ABORT"}).answer != "IMPOSSIBLE"


def col_graph(rng, n: int, c: float) -> Graph:
    """G(n, m), m = round(c n / 2), random labels, listed in a random order."""
    g = G.random_gnm(CC.labels_for(n, "v", rng), int(round(c * n / 2)), rng)
    return g.relisted(permutation(list(g.vertices), rng))


class _Draw:
    """One domain's sampler: draw(rng) -> instance, ok(x) -> the balance member succeeds,
    valid(x, ok) -> satisfiable / colourable (implied when ok), hardness(x) -> order-free nodes."""

    def __init__(self, part: str, n: int, density: float):
        self.part = part
        if part == "SAT":
            self.draw = lambda rng: U.labelled_3sat(rng, n, density)
            self.ok = uc_ok
            self.valid = lambda x, ok: ok or S.solve(x) is not None
            self.hardness = sat_nodes
        else:
            self.draw = lambda rng: col_graph(rng, n, density)
            self.ok = dsatur_ok
            self.valid = lambda x, ok: ok or G.k_colour(x, 3) is not None
            self.hardness = order_free_nodes


def find_pair(rng, part: str, n: int, density: float, p: dict[str, Any], stats: GenStats) -> dict[str, Any] | None:
    """An anchor (the first valid draw) and a partner with the other balance outcome and matched
    hardness, both drawn from `rng`; None if either is not found within its budget."""
    d = _Draw(part, n, density)
    anchor = None
    for _ in range(p["draw_tries"]):
        x = d.draw(rng)
        ok = d.ok(x)
        if d.valid(x, ok):
            anchor = (x, ok, d.hardness(x))
            break
    if anchor is None:
        stats.reject(f"{part}: no valid instance in {p['draw_tries']} draws")
        return None
    x0, ok0, h0 = anchor
    for _ in range(p["partner_tries"]):
        x = d.draw(rng)
        ok = d.ok(x)
        if ok == ok0 or not d.valid(x, ok):
            continue
        h = d.hardness(x)
        if matched(h0, h, part):
            fails, succeeds = (x0, x) if ok else (x, x0)
            return {SIDES[part][0]: fails, SIDES[part][1]: succeeds}
    stats.reject(f"{part}: no matched partner with the other {BALANCE[part]} outcome")
    return None


# --- items --------------------------------------------------------------------------------------------


def sat_item(cnf: S.CNF, cell: str, side: str, n: int, alpha: float, p, sid: str, seed: int, tier: str):
    order = sorted(cnf.var_names, key=G.label_key)  # = first-mention order (labelled_cnf)
    task = SatTask(cnf, (), tuple(order))
    n_sol = U.count_models(cnf)
    prompt = render_c(cnf, order)
    ch = CC.sat_channel(task, n_sol)
    it = make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="3-SAT", framing="textbook", prompt=prompt,
        answer_format=CC.SAT_FORMAT, task=task, ground_truth={**truth(task), "n_solutions": n_sol},
        specs=sat_members(n, p), channel=ch, seed=seed, tier=tier, generator=__name__, base_hash=content_hash(task),
        pair_id=f"E4-{sid}",
        params={"n": n, "m": cnf.m, "alpha": alpha, "design_cell": cell, "side": side, "balance_member": BALANCE["SAT"],
                "filters": FILTERS["SAT"], "order_free_dpll_nodes": sat_nodes(cnf), "dpll_budget": budget(n, p),
                "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
        notes="A matched pair at one (n, alpha): same n and m, order-free DPLL nodes matched; UC-DET dead-ends on one "
              "item and succeeds on the other. Co-failure: does the model fail where the C member fails?",
        cell_note=f"Cell {cell}.",
    )
    it.params["member_success"] = U.member_success(task, it.predictions, 0.5 * n_sol / 2 ** cnf.n)
    return it


def col_item(g: Graph, cell: str, side: str, n: int, c: float, p, sid: str, seed: int, tier: str):
    task = ColouringTask(g, 3, (), tuple(g.vertices))
    counts = U.partition_counts(g, 3)
    n_part = sum(counts.values())
    prompt = render_neighbours(g, "k", list(g.vertices), 3)
    ch = CC.colouring_channel(task, 3, n_part, exactly=False)
    it = make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="colouring (k=3)", framing="textbook",
        prompt=prompt, answer_format=CC.COLOUR_K_FORMAT, task=task,
        ground_truth={**truth(task), "n_partitions_at_most_k": n_part,
                      "n_partitions_by_classes": {str(j): v for j, v in counts.items()}, "example": G.k_colour(g, 3)},
        specs=col_members(n, p), channel=ch, seed=seed, tier=tier, generator=__name__, base_hash=content_hash(task),
        pair_id=f"E4-{sid}",
        params={"n": n, "m": g.m, "mean_degree": c, "design_cell": cell, "side": side, "balance_member": BALANCE["COL"],
                "filters": FILTERS["COL"], "order_free_hardness_nodes": order_free_nodes(g), "dpll_budget": budget(n, p),
                "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
        notes="A matched pair at one (n, mean degree): same n and m, order-free backtracking nodes matched; DSATUR-3 "
              "gets stuck on one item and succeeds on the other. Co-failure: does the model fail where a C member fails?",
        cell_note=f"Cell {cell}.",
    )
    it.params["member_success"] = U.member_success(task, it.predictions, U.labelled_colourings(counts, 3) / 3 ** g.n)
    return it


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    for part in p["parts"]:
        for n, density in grid(part, p):
            accepted = tried = 0
            while accepted < per_cell:
                bseed = base_seed(tier, seed, attempt)
                attempt += 1
                tried += 1
                stats.attempts += 1
                CC.guard(tried, p, stats, f"E4-{part} n={n} density={density}")
                pair = find_pair(rng_for(bseed, f"C-E4-{part}"), part, n, density, p, stats)
                if pair is None:
                    continue
                sid = set_hash(bseed, part, n, density)
                make = sat_item if part == "SAT" else col_item
                set_items = [make(x, cell_name(part, n, density, side), side, n, density, p, sid, bseed, tier)
                             for side, x in pair.items()]
                problems = check_set(set_items)
                if problems:  # the pair is built to satisfy the invariants: a failure is a bug
                    raise AssertionError(f"E4 {part} n={n} density={density}: {problems}")
                items += set_items
                accepted += 1
                stats.accepted += 1
    return items, stats.to_json()


# --- invariants -----------------------------------------------------------------------------------------


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    if len(items) != 2:
        return [f"a pair has {len(items)} items"]
    part = items[0].cell.split("/")[0]
    by = {it.params["side"]: it for it in items}
    if sorted(by) != sorted(SIDES[part]) or len({it.cell.rsplit("/", 1)[0] for it in items}) != 1:
        return [f"cells {[it.cell for it in items]} are not one cell's two sides"]
    fails, succeeds = (by[s] for s in SIDES[part])
    tasks = {s: load_task(it.instance) for s, it in by.items()}
    balance = BALANCE[part]
    give_up = "UNSAT" if part == "SAT" else "IMPOSSIBLE"
    if fails.predictions[balance]["answer"] != give_up:
        errs.append(f"{fails.cell}: {balance} does not dead-end")
    if not U.valid_answer(tasks[SIDES[part][1]], succeeds.predictions[balance]["answer"]):
        errs.append(f"{succeeds.cell}: {balance} does not succeed")
    for side, it in by.items():
        t = tasks[side]
        if not it.ground_truth["satisfiable" if part == "SAT" else "colourable"]:
            errs.append(f"{it.cell}: not {'satisfiable' if part == 'SAT' else '3-colourable'}")
        stored = it.params["member_success"]
        for label, rec in it.predictions.items():
            if rec["answer"] is not None and rec["member"] not in ("EXACT",):
                want = 1.0 if U.valid_answer(t, rec["answer"]) else 0.0
                if stored.get(label) != want:
                    errs.append(f"{it.cell}: member_success[{label}] = {stored.get(label)}, its answer gives {want}")
        if set(stored) != set(it.predictions):
            errs.append(f"{it.cell}: member_success does not cover the listed members")
        if part == "COL":
            recount = recount_partitions(it.instance, it.ground_truth["n_partitions_at_most_k"])
            if recount != it.ground_truth["n_partitions_at_most_k"]:
                errs.append(f"{it.cell}: n_partitions_at_most_k {it.ground_truth['n_partitions_at_most_k']} != "
                            f"independent {recount}")
    a, b = tasks[SIDES[part][0]], tasks[SIDES[part][1]]
    if part == "SAT":
        if (a.cnf.n, a.cnf.m) != (b.cnf.n, b.cnf.m) or fails.params["alpha"] != succeeds.params["alpha"]:
            errs.append("pair not matched on n, m")
        h = [sat_nodes(t.cnf) for t in (a, b)]
        if h != [fails.params["order_free_dpll_nodes"], succeeds.params["order_free_dpll_nodes"]]:
            errs.append("stored order-free DPLL nodes differ from the recomputed")
    else:
        if (a.graph.n, a.graph.m) != (b.graph.n, b.graph.m):
            errs.append("pair not matched on n, m")
        h = [order_free_nodes(t.graph) for t in (a, b)]
        if h != [fails.params["order_free_hardness_nodes"], succeeds.params["order_free_hardness_nodes"]]:
            errs.append("stored order-free nodes differ from the recomputed")
    if not matched(h[0], h[1], part):
        errs.append(f"order-free nodes {h} not matched")
    return errs
