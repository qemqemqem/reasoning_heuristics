"""I E1: witness fingerprints across four formalisms (I §2.6 E1, §2.8 E1; the vertical's primary set).

Each base is one 3-colourable graph (n = 12, m = 18, labels v10-v99) posed four ways, with orders
matched (I §1.4) and the ground truth fixed:

    G   graph: vertex line, edge list, "colour with 1, 2, 3"; answer `vertex: colour` lines
    S   story: exams, three slots, clashing pairs; answer `exam: slot` lines
    C   CNF, direct encoding over opaque variables x01-x36 (102 clauses); answer the true variables
    L   C clause for clause as English premises about exams and slots; answer `exam: slot` lines

All four items of a base share one task (`instance`, content hash): the encodings differ only in
presentation, and every answer is read as a colouring of the graph or IMPOSSIBLE
(`params.answer_map`; evals/scoring.py). The first item, G, is the set's base item; S, C and L are
derived from it.

Filters (§2.8 E1, recorded in `params.filters`): 3-colourable; >= 20 colourings up to renaming;
FF-LIST, FF-LABEL and UC-DET succeed; the six fingerprints LIST (FF-LIST), LABEL (FF-LABEL),
DSATUR, LF, GUC (GUC-DET) and OCC (DPLL-OCC) valid and pairwise distinct. Yield about 1 base in 65
draws (the doc measured 1 in 80).

Members (I §1.5), computed on every item, each flagged native / transported in `params.how`:
graph-home FF-LIST, FF-LIST-INFEAS, FF-LABEL, LF, DSATUR, RO-FF, DPLL-LIST, DPLL-LIST-b12,
DPLL-DSATUR, DROP-LAST-1; CNF-home UC-DET, UC-DET-INDEX, GUC-DET, DPLL-MENTION, DPLL-MENTION-b24,
DPLL-INDEX, DPLL-OCC, POLARITY, GREEDY-MENTION (heuristics/xf_a.py runs them on the direct CNF and
decodes the answer); logic-home FIRST, BICOND, ONL(1), ONL(64) (strict; clause form on C, premise
form on L, through L on G and S); ALWAYS-IMPOSSIBLE (A1), EXACT (uniform over the colourings up to
renaming) and RANDOM (H). With matched orders every member's canonical prediction is the same on
all four encodings (checked), so any change in the answer distribution across encodings is a change
of weights (§2.6 E1).

Computed, as the doc reports (§0.2, §1.6), on every base built so far: FF-LIST = UC-DET = DPLL-LIST
= DPLL-MENTION (the LIST family); FF-LABEL = UC-DET-INDEX = DPLL-INDEX (LABEL); DSATUR =
DPLL-DSATUR; POLARITY, GREEDY-MENTION, FIRST, BICOND and ONL collapse to IMPOSSIBLE with
ALWAYS-IMPOSSIBLE. DROP-LAST-1 (B1, the last edge dropped and the rest solved lexicographically)
joins the LIST family on most bases; where the lexicographic colouring of the relaxed graph puts
both ends of the dropped edge in one class it is an improper colouring (other), which the doc's
three library bases did not show.

Readings and deviations (also in the PR):
- L's negative answer is IMPOSSIBLE, as in G and S (the library's L asked for "ANSWER: NO"); C's
  stays UNSAT. Every answer format maps into the same canonical space.
- Not listed: MIN-CONFLICTS and WALK (F, distributional; the zoo has no witness-distribution forms
  of them, and on these bases they spread like EXACT), ETR (n/c on colouring sets, §0.2 fact 5),
  PERCEPTION-NOISE (the E4 cell-c member).
- The hypothesis-level likelihood ratios (H-structure, H-formalism, ...) and `set_disconfirms` of
  the library rest on illustrative reference profiles (§2.10) and are not built; items carry the
  member-level uniform-slip table, as every generator does, and in `extra.vertical_hypotheses` each
  hypothesis's pre-registered eval-level threshold (the question library's text) and CoT prediction
  (§2.5). The hypotheses are tested by fitting π.
- Token counts are the repo's proxy (`tokens.PROXY_NAME`), not o200k.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.common import GenStats
from reasoning_heuristics.seeds import TIERS

VERTICAL, EVAL_ID = "I", "E1"
LEXICON_PARTITIONED = False
CELLS = ["G", "S", "C", "L"]
DEFAULTS = dict(U.BASE_DEFAULTS)
NOTES = ("One instance in four formalisms with orders matched (I §1.4): every member's canonical prediction is the same "
         "on G, S, C and L, so a change in which valid colouring comes back is a change of weights, read among valid "
         "answers (independent of accuracy).")
CELL_NOTES = {
    "G": "Encoding G (graph, symbolic; the reference).",
    "S": "Encoding S (graph, English): surface only vs G.",
    "C": "Encoding C (CNF, symbolic, opaque variables): formalism and opacity vs G.",
    "L": "Encoding L (premises, English): formalism only vs S (same exams, same slots).",
}

HYPOTHESES = {  # the question library's pre-registered eval-level predictions (I_cross_formalism_questions.md)
    "H-structure": "Pooled over E1: every |Δπ_h(e, G)| 90% interval within ±0.05 (TOST); omnibus shared-π vs encoding-specific-π: ΔELPD < 2 SE and parametric-bootstrap LRT p > .05; cross-encoding / retest agreement ratio R >= 0.9; fingerprint distance <= 0.05.",
    "H-formalism": "Home-advantage index HAI >= 0.10 (lower 95% > 0.05), using only components identifiable on E1 items: graph-home DSATUR (= DPLL-DSATUR) and LF weight higher on G/S than C/L; CNF/logic-home GUC-DET, DPLL-OCC and the collapse members (POLARITY, GREEDY, FIRST, BICOND, ONL; answer IMPOSSIBLE) higher on C/L than G/S; R <= 0.8.",
    "H-translate": "Translation rate tau_C, tau_L >= 0.5 (κ-corrected); answer-trace association odds ratio >= 2 (graph-home answers in translated C/L traces); π on C/L lies on the segment between the C/L-home and G profiles.",
    "H-length": "Valid-answer fingerprint distributions equal across encodings (total-variation distance <= 0.05) even where accuracy differs; accuracy differences absorbed by length-dependent slips (see E2).",
    "H-surface": "Δπ(S − G) and Δπ(L − C) equal and non-zero (>= 0.10); Δπ(C − G) and Δπ(L − S) within ±0.05.",
}


def cells(params: dict[str, Any]) -> list[str]:
    return list(CELLS)


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items = []
    for base in U.select_bases(tier, seed, per_cell, p, stats):
        set_items = U.build_set(EVAL_ID, __name__, base, [U.encode(base, c) for c in CELLS], tier, NOTES, CELL_NOTES, HYPOTHESES)
        problems = check_set(set_items)
        if problems:
            raise RuntimeError(f"I E1 base {base.seed}: {problems}")
        items += set_items
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs = U.check_common(items, CELLS)
    if errs:
        return errs
    by = {it.cell: it for it in items}
    # orders matched: every prediction identical across the encodings, except the logic members whose
    # premise form differs (clause form on C), which are compared to each other only where computed alike
    errs += U.same_predictions([by[c] for c in CELLS], skip=("FIRST (B4)", "ONL(1) (C4)", "ONL(64) (C4)"))
    errs += U.same_predictions([by[c] for c in ("G", "S", "L")])
    for it in items:
        for lbl in ("FF-LIST (C1)", "FF-LABEL (C1)", "UC-DET (C2)"):
            if it.predictions[lbl]["answer"] == "IMPOSSIBLE":
                errs.append(f"{it.cell}: {lbl} dead-ends (the E1 filter requires success)")
    return errs
