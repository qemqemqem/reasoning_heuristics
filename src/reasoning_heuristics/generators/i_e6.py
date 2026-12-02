"""I E6: crossed order (I doc §2.6 E6, §2.8 E6).

Question: is E1's agreement across encodings an artefact of matched orders?

Design. E1-type bases: 3-colourable G(n = 12, m = 18), at least 20 colour partitions, the six
fingerprints LIST (DPLL-LIST), LABEL (DPLL-INDEX), DSATUR, LF, GUC (GUC-DET) and OCC (DPLL-OCC) valid
and pairwise distinct, and FF-LIST, FF-LABEL and UC-DET succeed (the E1 filter, §2.8). C-XORD and
L-XORD list the vertices (at-least-one block, at-most-one block, conflict groups) in another order π′,
drawn by shuffling until the LIST fingerprint under π′ is valid and differs from the base's. The
conflict block is the edge list re-sorted lexicographically in π′ positions (the library's
`encoding_cnf`). Labels, variable indices and exam names are unchanged, so the label order λ is the
same as on G.

Cells per set: G (the base, matched orders), C-XORD, L-XORD. The doc takes G from E1 on the same
bases; this generator draws its own bases with E1's filter (the E1 generator is a sibling module), so
each set carries its matched G item as the reference the crossed items are compared with. The
parameter `matched_arms=True` adds the matched C and L items as well (cells C, L), which gives a set
everything the agreement drop needs on its own; it is off by default to keep the doc's two crossed
items per base.

Members are E4's find members (native or transported, `params.member_how`). Every item records the
members whose canonical answer differs from G's (`params.changed_vs_G`): with a_h = 0 for those
members and 1 for the rest, the expected agreement drop under fixed weights is Σ_h π_h·(1 − a_h)
(§2.6 E6). `check_set` asserts that C-XORD and L-XORD predict the same canonical answer for every
member (same π′, same clause order), that the LIST fingerprint moves, and that the E1 filter holds.

Readings of the doc:
- The answer order of L-XORD stays the base listing π_L, as in the library (`render_L` lists the exams
  in vertex order); C-XORD's answer order is the variable order x01.., as on C. Only the statement
  order crosses.
- "LABEL, DSATUR, LF, OCC unchanged" holds on the library's bases; in general DSATUR and LF break
  ties by listing position and DPLL-OCC by mention order, so they can change too. The items record
  what changes; nothing is filtered on it.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import xf_b_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics import xf_b as X
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "I", "E6"
LEXICON_PARTITIONED = False
DEFAULTS = {"n": 12, "m": 18, "min_partitions": 20, "matched_arms": False, "max_shuffles": 200, "max_attempts": 50_000}
FINGERPRINTS = {"LIST": "DPLL-LIST (D)", "LABEL": "DPLL-INDEX (D)", "DSATUR": "DSATUR (C2)", "LF": "LF (C1)",
                "GUC": "GUC-DET (C2)", "OCC": "DPLL-OCC (D)"}
MUST_SUCCEED = ["FF-LIST (C1)", "FF-LABEL (C1)", "UC-DET (C2)"]
FILTERS = ["3-colourable, >= 20 colour partitions",
           "the six fingerprints LIST, LABEL, DSATUR, LF, GUC, OCC valid and pairwise distinct (selects on six members' answers)",
           "FF-LIST, FF-LABEL and UC-DET succeed (selects on their success)",
           "pi': the LIST fingerprint under pi' is valid and differs from the base's (first such shuffle)"]


def encodings(params: dict[str, Any]) -> list[str]:
    return ["G"] + (["C", "L"] if params.get("matched_arms", DEFAULTS["matched_arms"]) else []) + ["C-XORD", "L-XORD"]


def cells(params: dict[str, Any]) -> list[str]:
    return encodings(params)


def _canon_G(g: Graph, labels: list[str]) -> dict[str, Any]:
    t = ColouringTask(g, U.K, (), tuple(g.vertices))
    specs = {label: (name, params) for label, name, params in U.find_members("coloring")}
    smap = {v: v for v in g.vertices}
    return {lbl: U.canonical(run("coloring", specs[lbl][0], t, specs[lbl][1]).answer, t, smap) for lbl in labels}


def e1_filter(g: Graph, p: dict[str, Any]) -> str | None:
    """None if the base passes E1's filter, else the reason it fails."""
    if G.k_colour(g, U.K) is None:
        return "not colourable"
    c = _canon_G(g, MUST_SUCCEED + list(FINGERPRINTS.values()))
    if not all(U.is_valid(c[lbl], g) for lbl in MUST_SUCCEED):
        return "FF-LIST, FF-LABEL or UC-DET fails"
    fps = [c[lbl] for lbl in FINGERPRINTS.values()]
    if not all(U.is_valid(f, g) for f in fps) or len(set(fps)) != len(fps):
        return "fingerprints not valid and distinct"
    if U.count_partitions(g) < p["min_partitions"]:
        return "fewer than 20 partitions"
    return None


def draw_xord(g: Graph, rng, p: dict[str, Any]) -> list[str] | None:
    base = _canon_G(g, [FINGERPRINTS["LIST"]])[FINGERPRINTS["LIST"]]
    for _ in range(p["max_shuffles"]):
        order = [g.vertices[int(i)] for i in rng.permutation(g.n)]
        gx = U.relist(g, order)
        lst = _canon_G(gx, [FINGERPRINTS["LIST"]])[FINGERPRINTS["LIST"]]
        if U.is_valid(lst, g) and lst != base:
            return order
    return None


def build_set(g: Graph, xord: list[str], exam: dict[str, str], bseed: int, tier: str, p: dict[str, Any]) -> list:
    gx = U.relist(g, xord)
    base_hash = content_hash(U.find_task("G", g, exam))
    sid = set_hash(bseed, "I-E6")
    n_part = U.count_partitions(g)
    out, canon_G = [], None
    for enc in encodings(p):
        crossed = enc.endswith("XORD")
        task = U.find_task(enc, gx if crossed else g, exam, answer_order=list(g.vertices))
        prompt = U.render_find(enc, task)
        sat = isinstance(task, SatTask)
        specs = U.find_members("sat" if sat else "coloring")
        if sat:
            n_sol = CC.count_models(task.cnf)
            gt = {**truth(task), "n_solutions": n_sol, "colourable": n_part > 0, "n_partitions": n_part}
            ch = CC.sat_channel(task, n_sol)
        else:
            gt = {**truth(task), "n_colourings_up_to_renaming": n_part, "example": G.k_colour(task.graph, U.K)}
            ch = CC.colouring_channel(task, U.K, n_part, exactly=False)
        homes = {label: U.HOME[label] for label, _, _ in specs}
        extra = {"design_cell": enc, "filters": FILTERS, "exam_names": exam,
                 "order": "crossed (pi')" if crossed else "matched (pi_L, lambda)", "xord": xord, "listing": list(g.vertices)}
        params = U.item_params(enc, task, prompt, g, exam, homes, extra)
        roles = {lbl: f"Home formalism: {homes[lbl]}; on this encoding: {params['member_how'][lbl]}." for lbl in homes}
        it = make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=enc,
            domain="3-SAT (direct encoding of 3-colouring)" if sat else "colouring (k=3)", framing=U.FRAMING[enc],
            prompt=prompt, answer_format=CC.SAT_FORMAT if sat else CC.COLOUR_K_FORMAT, task=task, ground_truth=gt,
            specs=specs, channel=ch, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if enc == "G" else base_hash, pair_id=f"I-E6-{sid}", params=params,
            notes="Crossed order: C-XORD and L-XORD list the vertices in pi' (statement order only); G is the matched "
                  "reference on the same base.",
            roles=roles, cell_note=f"Encoding {enc} ({U.FORMALISM[enc]}, {U.SURFACE[enc]}), {extra['order']}.",
            extra={"vertical_hypotheses": U.VERTICAL_HYPOTHESES},
        )
        canon = _canonical_preds(it)
        if enc == "G":
            canon_G = canon
        it.params["fingerprints"] = {fp: _show(canon[lbl]) for fp, lbl in FINGERPRINTS.items()}
        it.params["changed_vs_G"] = sorted(lbl for lbl, v in canon.items() if v is not None and v != canon_G[lbl])
        out.append(it)
    return out


def _show(part: Any) -> Any:
    return [list(c) for c in part] if isinstance(part, tuple) else part


def _canonical_preds(it) -> dict[str, Any]:
    task = load_task(it.instance)
    return {lbl: U.canonical(r["answer"], task, it.params["structure"]) for lbl, r in it.predictions.items()}


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    sets: list[list] = []
    attempt = 0
    while len(sets) < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        CC.guard(attempt, p, stats, "I-E6")
        rng = rng_for(bseed, "I-E6-gen")
        g = U.draw_graph(rng, p["n"], p["m"])
        why = e1_filter(g, p)
        if why is not None:
            stats.reject(why)
            continue
        xord = draw_xord(g, rng, p)
        if xord is None:
            stats.reject("no shuffle moves the LIST fingerprint")
            continue
        items = build_set(g, xord, U.exam_names(g, rng), bseed, tier, p)
        problems = check_set(items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        sets.append(items)
        stats.accepted += 1
    return [it for s in sets for it in s], stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.cell: it for it in items}
    want = encodings({"matched_arms": "C" in by})
    if sorted(by) != sorted(want):
        return [f"set has cells {sorted(by)}, design {want}"]
    U.ensure_same({e: U.mapped_instance(it) for e, it in by.items()}, "the instance", errs)
    U.ensure_same({e: it.ground_truth.get("colourable") for e, it in by.items()}, "colourability", errs)
    canon = {e: _canonical_preds(it) for e, it in by.items()}
    g = load_task(by["G"].instance).graph
    if not by["G"].ground_truth["colourable"] or by["G"].ground_truth["n_colourings_up_to_renaming"] < 20:
        errs.append("the base is not colourable with >= 20 partitions")
    fps = [canon["G"][lbl] for lbl in FINGERPRINTS.values()]
    if not all(U.is_valid(f, g) for f in fps) or len(set(fps)) != len(fps):
        errs.append("the six fingerprints are not valid and pairwise distinct on G")
    if not all(U.is_valid(canon["G"][lbl], g) for lbl in MUST_SUCCEED):
        errs.append("FF-LIST, FF-LABEL or UC-DET fails on G")
    for lbl in canon["G"]:
        if canon["G"][lbl] is None:
            continue
        U.ensure_same({e: canon[e][lbl] for e in ("C-XORD", "L-XORD")}, f"{lbl} (crossed encodings)", errs)
        if "C" in by:
            U.ensure_same({e: canon[e][lbl] for e in ("G", "C", "L")}, f"{lbl} (matched encodings)", errs)
    lst = FINGERPRINTS["LIST"]
    if not U.is_valid(canon["C-XORD"][lst], g) or canon["C-XORD"][lst] == canon["G"][lst]:
        errs.append("the LIST fingerprint under pi' is invalid or equals the base's")
    xord = by["G"].params["xord"]
    gx = load_task(by["L-XORD"].instance).graph
    smap = by["L-XORD"].params["structure"]
    if [smap[v] for v in gx.vertices] != xord or xord == list(g.vertices):
        errs.append("L-XORD is not listed in pi', or pi' is the base listing")
    cx = X.view(load_task(by["C-XORD"].instance)).st
    first_mention = [_w_to_base(by["C-XORD"], v) for v in cx.vertices]
    if first_mention != xord:
        errs.append("C-XORD's first-mention order is not pi'")
    for e, it in by.items():
        changed = sorted(lbl for lbl, v in canon[e].items() if v is not None and v != canon["G"][lbl])
        if it.params["changed_vs_G"] != changed:
            errs.append(f"{e}: changed_vs_G is stale")
    return errs


def _w_to_base(item, w: str) -> str:
    """The base vertex of a decoded C vertex (w01..), via any of its variables in the structure map."""
    vw = X.view(load_task(item.instance))
    name = next(n for n, (v, _) in vw.vc.items() if v == w)
    return item.params["structure"][name][0]
