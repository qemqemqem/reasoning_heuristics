"""I E3: the translation dial (I §2.6 E3, §2.8 E3). Does making the reduction visible, or hiding it,
move the weights toward the graph profile?

On the E1 bases (the same tier and seed give the same bases as I E1, whose C and L are the
no-header baselines), five arms:

    C-NEUTRAL   C plus a neutral header (generator boilerplate)          the set's base item
    C-HINT      C plus a legend naming the reduction (vertex-colour variables, the three clause groups)
    C-SCRAMBLE  C with the variable numbers permuted, clause order kept: a vertex's three variables
                are no longer adjacent numbers
    L-NEUTRAL   L plus a neutral header (office records)
    L-HINT      L plus a legend giving the relational reading (a conditional between two exams = a clash)

Headers are the doc's (cf_core.py), token-matched there under o200k; under the repo's proxy the
HINT prompt is within ±2% of its NEUTRAL partner (checked; §2.8 "header pairs within ±2% tokens").

C-SCRAMBLE (§2.8: "scrambled numbering must give the INDEX members a fingerprint distinct from the
others"): a uniform permutation of 1..3n is drawn (salt "XFA-scr:") until DPLL-INDEX on the scrambled
numbering is a valid colouring distinct from the six E1 fingerprints (first draw on every base built
so far; at most `max_scramble_draws`). The permutation is in `params.index_perm` and in every CNF and
logic member's "cnf" parameter. Under it the INDEX members (UC-DET-INDEX, DPLL-INDEX) get a new
fingerprint; every mention-order and order-free member is unchanged (checked). FF-LABEL is not
listed on C-SCRAMBLE: the CNF has no label order once the numbers are permuted (n.a. in §1.5), and
the native INDEX members carry the label-order hypothesis there.

All five items share one task with E1's items (content and base hash). Members are I E1's (see
i_e1). The logic members read the C arms in clause form and the L arms in premise form, so FIRST and
ONL are compared within each formalism. Not listed (as in E1): MIN-CONFLICTS, WALK, ETR,
PERCEPTION-NOISE.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.common import GenStats
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.seeds import TIERS, rng_for

VERTICAL, EVAL_ID = "I", "E3"
LEXICON_PARTITIONED = False
CELLS = ["C-NEUTRAL", "C-HINT", "C-SCRAMBLE", "L-NEUTRAL", "L-HINT"]
DEFAULTS = {**U.BASE_DEFAULTS, "max_scramble_draws": 50, "header_tolerance": 0.02}
NOTES = ("Translation dial on an E1 base: the reduction made explicit (HINT), neutral (NEUTRAL, token-matched) or hidden "
         "(SCRAMBLE). Only the INDEX members' predictions change, under SCRAMBLE; any other shift between arms is a weight shift.")
CELL_NOTES = {
    "C-NEUTRAL": "Arm C-NEUTRAL: C plus a neutral header (the dial's middle).",
    "C-HINT": "Arm C-HINT: C plus a legend naming the reduction (H-translate: graph-home weight up).",
    "C-SCRAMBLE": "Arm C-SCRAMBLE: variable numbers permuted, the reduction harder to see (H-translate: graph-home weight down).",
    "L-NEUTRAL": "Arm L-NEUTRAL: L plus a neutral header.",
    "L-HINT": "Arm L-HINT: L plus a legend giving the relational reading.",
}

HYPOTHESES = {  # the question library's pre-registered eval-level predictions (I_cross_formalism_questions.md)
    "H-structure": "No dial effect: π on C-SCRAMBLE, C-NEUTRAL, C-HINT, L-NEUTRAL, L-HINT all within ±0.05 of G.",
    "H-formalism": "No dial effect (|Δ| <= 0.05, HINT − NEUTRAL within ±0.05) while all C/L arms differ from G by HAI >= 0.10.",
    "H-translate": "Monotone dial: graph-home weight SCRAMBLE < NEUTRAL < HINT, with Δπ(HINT − SCRAMBLE) >= 0.10 and the change in tau predicting the change in π (fitted slope 0.5-2 of the latent model's prediction).",
    "H-length": "HINT and NEUTRAL (token-matched) equal; SCRAMBLE equal to C (same tokens).",
    "H-surface": "C-arms and L-arms differ by the same surface shift as in E1; no dial effect.",
}


def cells(params: dict[str, Any]) -> list[str]:
    return list(CELLS)


def draw_scramble(base: U.Base, max_draws: int, stats: GenStats) -> tuple[list[int], int, dict[str, str]]:
    """A numbering under which DPLL-INDEX's colouring is valid and none of the six fingerprints."""
    rng = rng_for(base.seed, U.SALT_SCRAMBLE)
    nvars = base.task.graph.n * U.K
    for draw in range(1, max_draws + 1):
        perm = [int(x) + 1 for x in rng.permutation(nvars)]
        spec = {"index_perm": perm}
        keys = {lbl: answer_key("coloring", U.predict(base.task, lbl, spec, "C-SCRAMBLE")) for lbl in U.INDEX_MEMBERS}
        if keys["DPLL-INDEX (D)"] != "IMPOSSIBLE" and keys["DPLL-INDEX (D)"] not in base.fingerprints.values():
            return perm, draw, keys
        stats.reject("scrambled numbering leaves DPLL-INDEX on a listed fingerprint (redrawn)")
    raise RuntimeError(f"I E3 base {base.seed}: no scramble in {max_draws} draws moves DPLL-INDEX to a new fingerprint")


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items = []
    for base in U.select_bases(tier, seed, per_cell, p, stats):
        perm, draws, keys = draw_scramble(base, p["max_scramble_draws"], stats)
        encs = [U.encode(base, c, index_perm=perm if c == "C-SCRAMBLE" else None) for c in CELLS]
        extra = {c: {"header_tolerance": p["header_tolerance"]} for c in CELLS}
        extra["C-SCRAMBLE"].update({"index_perm": perm, "scramble_draws": draws, "index_fingerprints_scrambled": keys})
        set_items = U.build_set(EVAL_ID, __name__, base, encs, tier, NOTES, CELL_NOTES, HYPOTHESES, extra)
        problems = check_set(set_items)
        if problems:
            raise RuntimeError(f"I E3 base {base.seed}: {problems}")
        items += set_items
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs = U.check_common(items, CELLS)
    if errs:
        return errs
    by = {it.cell: it for it in items}
    logic = ("FIRST (B4)", "ONL(1) (C4)", "ONL(64) (C4)")
    errs += U.same_predictions([by[c] for c in CELLS], skip=logic + U.INDEX_MEMBERS)
    errs += U.same_predictions([by[c] for c in ("C-NEUTRAL", "C-HINT", "C-SCRAMBLE")], skip=U.INDEX_MEMBERS)
    errs += U.same_predictions([by[c] for c in ("C-NEUTRAL", "C-HINT", "L-NEUTRAL", "L-HINT")], skip=logic)
    scr = by["C-SCRAMBLE"]
    if "FF-LABEL (C1)" in scr.predictions:
        errs.append("FF-LABEL is listed on C-SCRAMBLE (no label order there)")
    fps = set(scr.params["fingerprints"].values())
    dpll = answer_key("coloring", scr.predictions["DPLL-INDEX (D)"]["answer"])
    if dpll == "IMPOSSIBLE" or dpll in fps:
        errs.append("C-SCRAMBLE: DPLL-INDEX is not a new valid fingerprint")
    if sorted(scr.params["index_perm"]) != list(range(1, len(scr.params["index_perm"]) + 1)):
        errs.append("C-SCRAMBLE: index_perm is not a permutation")
    for hint, neutral in (("C-HINT", "C-NEUTRAL"), ("L-HINT", "L-NEUTRAL")):
        a, b = by[hint].params["prompt_tokens"], by[neutral].params["prompt_tokens"]
        if abs(a - b) > by[hint].params["header_tolerance"] * b:
            errs.append(f"{hint} ({a} tokens) and {neutral} ({b}) are not token-matched")
    return errs
