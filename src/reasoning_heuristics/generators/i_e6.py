"""I E6: crossed order (I doc §2.6 E6, §2.8 E6).

Question: is E1's agreement across encodings an artefact of matched orders? And, since the C vertical's
traces (docs/TRACES.md: in C E1 the order the answer is requested in, not the listing order, drives
first fit, clearly for gpt-oss-120b): which of the two orders does an order-dependent procedure follow?

Design. On I E1's bases (`xf_a_util.select_bases`, E1's filters and seeds: the same tier and seed give
the same bases as I E1, whose G, S, C and L items are this eval's matched-order references, joined on
`base_hash`). Each base's vertices are listed in a crossed order π′, in three cells:

    C-XORD      C with the ALO block, AMO block and conflict groups in π′ (edges re-sorted by their π′
                positions, the library's encoding_cnf); the answer is the set of true variables, so no
                answer order is asked
    L-XORD      L with its statements in π′; the answer line asks for the exams in the base order π_L,
                as the library's render_L does: listing order π′, answer order π_L
    L-XORD-OUT  L with its statements in π′ and the answer line in π′ too: listing and answer order agree

With E1's L (listing π_L, answer π_L), L-XORD and L-XORD-OUT give three of the four listing × answer
order combinations on each base, so the answer-order effect (L-XORD vs L-XORD-OUT, same statements) and
the listing-order effect (E1's L vs L-XORD, same answer line) are each one contrast. A procedure that
follows the answer order gives the base's LIST fingerprint on L-XORD and π′'s on L-XORD-OUT; one that
follows the listing order gives π′'s on both. C-XORD asks for no order, so it isolates the listing order.

π′: shuffles from the base seed's stream "XFA-xord" until DPLL-LIST in π′ (the LIST family's colouring
under π′; the complete search always finds one) differs from the base's LIST fingerprint (§2.8 E6;
`params.xord_shuffles` records how many draws it took, at most `max_shuffles`, else the generator fails
rather than leave E1's bases). Labels, variable indices and exam names are E1's, so λ is unchanged. All
three items pose E1's canonical task (the content hash of E1's items of the base), with E1's answer
formats and answer maps.

Members: I E1's (`xf_a_util.member_specs`), plus FF-OUT (C1: first fit in the requested answer order, the
C vertical's answer-order member) on the two L cells. The graph members are transported in π′
(IN-ORDER: run on the graph the encoding states, listed in its first-mention order, edges in its
conflict order); the CNF and logic members read the clauses in π′; RO-FF is order-free. `check_set`
asserts that the three cells predict the same canonical answer for every member except the logic
members (clause form on C) and FF-OUT (π_L on L-XORD, π′ on L-XORD-OUT), that the LIST fingerprint
moves, that FF-OUT on L-XORD is the base's LIST fingerprint and on L-XORD-OUT first fit in π′, that the
prompts state π′ and the designed answer orders, and that E1's filter holds.

Every item records the members whose canonical answer differs from their answer on the base's
matched-order items (`params.changed_vs_G`; E1 asserts that G, S, C and L agree, the logic members
within their premise form, so the comparison is with E1's C for C-XORD and E1's L for the L cells, and
FF-OUT on the matched L is first fit in π_L). With a_h = 0 for those members and 1 for the rest, the
expected agreement drop under fixed weights is Σ_h π_h·(1 − a_h) (§2.6 E6).

Readings of the doc:
- "LABEL, DSATUR, LF, OCC unchanged" holds on the library's bases; in general DSATUR and LF break ties
  by listing position and DPLL-OCC by mention order, so they can change too, and GUC-DET follows the
  clause order. DROP-LAST-1 under π′ drops the last edge of π′'s conflict order, which can be a
  different edge from the matched order's, so it may leave the LIST family (or rejoin it). The items
  record what changes; nothing is filtered on it.
- Not listed (as in E1): MIN-CONFLICTS, WALK, ETR, PERCEPTION-NOISE.

Second pass (2026-12-02): built by agent xf-b on its own bases, with a matched G reference per base, C as
a SatTask and S / L with exam-named vertices; now on E1's bases and E1's convention. The matched
references are E1's items (G, S, C, L), so the G cell and the `matched_arms` option are gone, and
L-XORD-OUT is new (the answer order as a manipulation).
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.common import GenStats
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.heuristics.xf_a import xord_edges
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.seeds import TIERS, rng_for

VERTICAL, EVAL_ID = "I", "E6"
LEXICON_PARTITIONED = False
CELLS = ["C-XORD", "L-XORD", "L-XORD-OUT"]
DEFAULTS = {**U.BASE_DEFAULTS, "max_shuffles": 200}
FILTERS = U.E1_FILTERS + ["π′: DPLL-LIST's colouring in π′ differs from the base's LIST fingerprint (the first such shuffle)"]
NOTES = ("Crossed order on an E1 base: the vertices are listed in π′ instead of π_L; E1's items of the base are the "
         "matched references. Order-dependent members predict a different canonical answer from E1's, order-free ones do "
         "not (`params.changed_vs_G`). L-XORD and L-XORD-OUT differ only in the order the answer line asks for.")
CELL_NOTES = {
    "C-XORD": "Encoding C-XORD: C with its blocks in π′; the answer (true variables) has no order. Listing order only.",
    "L-XORD": "Encoding L-XORD (the library's cell): statements in π′, answer line in the base order π_L, so the listing "
              "and answer orders disagree. Answer-order members (FF-OUT) predict E1's LIST fingerprint here.",
    "L-XORD-OUT": "Encoding L-XORD-OUT: statements and answer line both in π′. Against L-XORD only the answer order moves: "
                  "FF-OUT follows it, every other member predicts as on L-XORD.",
}
ORDER_TEXT = {
    "C-XORD": "crossed: vertices listed in π′ (label λ as in E1); no answer order",
    "L-XORD": "crossed: statements in π′, answer line in the base order π_L (label λ as in E1)",
    "L-XORD-OUT": "crossed: statements and answer line in π′ (label λ as in E1)",
}

HYPOTHESES = {  # the question library's pre-registered eval-level predictions (I_cross_formalism_questions.md)
    "H-structure": "Cross-encoding agreement drops from E1's matched-order level by exactly the predicted amount Σ_h π_h·(1 − agreement of h across the two orders) (95% interval of observed − predicted includes 0).",
    "H-formalism": "As H-structure for order-dependent members (order is read from each encoding's own surface); a larger drop indicates more weight moving between members.",
    "H-translate": "Translated traces rebuild the graph in the encoding's own first-mention order (π'); fingerprints follow π', not G's π_L.",
    "H-length": "Same as matched order: crossing order changes no length feature.",
    "H-surface": "No specific prediction.",
}


def cells(params: dict[str, Any]) -> list[str]:
    return list(CELLS)


def draw_xord(base: U.Base, max_shuffles: int) -> tuple[list[str], int]:
    """π′: the first shuffle under which DPLL-LIST's colouring differs from the base's LIST fingerprint."""
    rng = rng_for(base.seed, U.SALT_XORD)
    g = base.task.graph
    for shuffle in range(1, max_shuffles + 1):
        order = [g.vertices[int(i)] for i in rng.permutation(g.n)]
        if order == list(g.vertices):
            continue
        spec = {"vertex_order": order, "edge_order": xord_edges(g, order)}
        key = answer_key("coloring", U.predict(base.task, "DPLL-LIST (D)", spec, "C-XORD"))
        if key != "IMPOSSIBLE" and key != base.fingerprints["LIST"]:
            return order, shuffle
    raise RuntimeError(f"I E6 base {base.seed}: no crossed order in {max_shuffles} shuffles moves the LIST fingerprint")


def matched_answers(g: Graph, code: str) -> dict[str, Any]:
    """Each member's answer on the base's matched-order encoding of the same formalism (E1's C for C-XORD,
    E1's L for the L cells; FF-OUT on the matched L is first fit in π_L)."""
    matched = "C" if code == "C-XORD" else "L"
    task = ColouringTask(g, U.K, (), None if matched == "C" else tuple(g.vertices))
    specs = U.member_specs(matched, {}) + ([U.FF_OUT] if matched == "L" else [])
    return {lbl: run("coloring", name, task, params).answer for lbl, name, params in specs}


def changed_vs_matched(item, matched: dict[str, Any]) -> list[str]:
    return sorted(lbl for lbl, rec in item.predictions.items()
                  if rec["answer"] is not None and answer_key("coloring", rec["answer"]) != answer_key("coloring", matched[lbl]))


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items = []
    for base in U.select_bases(tier, seed, per_cell, p, stats):
        xord, shuffles = draw_xord(base, p["max_shuffles"])
        encs = [U.encode(base, c, xord=xord) for c in CELLS]
        specs = {e.code: U.member_specs(e.code, e.cnf_spec) + ([U.FF_OUT] if e.code != "C-XORD" else []) for e in encs}
        extra = {c: {"order": ORDER_TEXT[c], "xord": list(xord), "listing": list(base.task.graph.vertices),
                     "xord_shuffles": shuffles, "min_partitions": p["min_partitions"]} for c in CELLS}
        set_items = U.build_set(EVAL_ID, __name__, base, encs, tier, NOTES, CELL_NOTES, HYPOTHESES, extra, FILTERS, specs)
        for it in set_items:
            it.params["changed_vs_G"] = changed_vs_matched(it, matched_answers(base.task.graph, it.cell))
        problems = check_set(set_items)
        if problems:
            raise RuntimeError(f"I E6 base {base.seed}: {problems}")
        items += set_items
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs = U.check_common(items, CELLS)
    if errs:
        return errs
    by = {it.cell: it for it in items}
    g = load_task(by["C-XORD"].instance).graph
    listing = list(g.vertices)
    xord = by["C-XORD"].params["xord"]
    if any(it.params["xord"] != xord or it.params["listing"] != listing for it in items):
        errs.append("the cells do not share π′ and the base listing")
    if sorted(xord) != sorted(listing) or xord == listing:
        errs.append("π′ is not a reordering of the base listing")
    orders = {c: load_task(by[c].instance).answer_order for c in CELLS}
    if orders["C-XORD"] is not None or list(orders["L-XORD"] or ()) != listing or list(orders["L-XORD-OUT"] or ()) != xord:
        errs.append("the answer orders are not the design's: none on C-XORD, π_L on L-XORD, π′ on L-XORD-OUT")
    gt = by["C-XORD"].ground_truth
    if not gt["colourable"] or gt["n_colourings_up_to_renaming"] < by["C-XORD"].params["min_partitions"]:
        errs.append("the base is not colourable with the designed number of partitions")
    errs += U.same_predictions([by[c] for c in CELLS], skip=U.LOGIC_LABELS + (U.FF_OUT[0],))
    errs += U.same_predictions([by["L-XORD"], by["L-XORD-OUT"]], skip=(U.FF_OUT[0],))
    fps = by["C-XORD"].params["fingerprints"]
    if answer_key("coloring", by["C-XORD"].predictions["DPLL-LIST (D)"]["answer"]) in ("IMPOSSIBLE", fps["LIST"]):
        errs.append("the LIST fingerprint under π′ (DPLL-LIST) is invalid or equals the base's")
    if U.FF_OUT[0] in by["C-XORD"].predictions:
        errs.append("FF-OUT is listed on C-XORD, which asks for no answer order")
    ff_out = {c: answer_key("coloring", by[c].predictions[U.FF_OUT[0]]["answer"]) for c in ("L-XORD", "L-XORD-OUT")}
    if ff_out["L-XORD"] != fps["LIST"]:
        errs.append("FF-OUT on L-XORD (first fit in π_L) is not the base's LIST fingerprint")
    if ff_out["L-XORD-OUT"] != answer_key("coloring", by["L-XORD-OUT"].predictions["FF-LIST (C1)"]["answer"]):
        errs.append("FF-OUT on L-XORD-OUT is not first fit in π′")
    for c in CELLS:
        matched = matched_answers(g, c)
        if c != "C-XORD" and not all(isinstance(matched[lbl], dict) for lbl in ("FF-LIST (C1)", "FF-LABEL (C1)", "UC-DET (C2)")):
            errs.append("FF-LIST, FF-LABEL or UC-DET dead-ends in the matched order (the E1 filter requires success)")
        if by[c].params["changed_vs_G"] != changed_vs_matched(by[c], matched):
            errs.append(f"{c}: changed_vs_G is stale")
    return errs
