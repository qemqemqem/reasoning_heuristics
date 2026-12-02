"""I E2: the length ladder (I §2.6 E2, §2.8 E2). Is a G -> C difference tokens, statement count, or
formalism?

On the E1 bases (the same tier and seed give the same bases as I E1, so G and C come from E1):

    G-PAD     G with long labels v37-amber-cedar-...: G's 18 statements, C's tokens
    X         C's 102 clauses over named atoms v37.1 ("v37 has colour 1"): C's statements, G's labels
    C-DIMACS  C in DIMACS numbers: C's clauses in fewer tokens

The three items of a base share one task with E1's items (same content and base hash), so the ladder
G -> G-PAD -> X -> C-DIMACS -> C is joined on `base_hash`. G-PAD is the set's base item; X and
C-DIMACS are derived from it. Answers: `vertex: colour` lines with the long labels (G-PAD), the
true atoms (X), the numbers of the true variables (C-DIMACS), each mapped to a colouring of the graph
(`params.answer_map`).

G-PAD's padding (§2.8: "padding words chosen to match C's tokens, ±5%"): pad words from the doc's
pool are appended one label at a time, round-robin in listing order, until the prompt reaches C's
token count; the closer of the last two states is kept (`params.pad_words_per_label`). Tokens are
the repo's proxy (`tokens.PROXY_NAME`), so the match is exact to about one label's increment under
the proxy, not under o200k: the proxy splits digits, so C counts relatively more tokens than under
o200k and G-PAD gets more padding than the doc's 6 words per label.

Members and their computation are I E1's (see i_e1); every member's canonical prediction is
identical on G-PAD, X and C-DIMACS (checked) and equal to E1's on the same base: the ladder moves
only length, statement count and notation (§2.6 E2). The logic members read X and C-DIMACS in clause
form and G-PAD through L, so FIRST and ONL are compared within those groups. Not listed (as in E1):
MIN-CONFLICTS, WALK, ETR, PERCEPTION-NOISE.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.common import GenStats
from reasoning_heuristics.seeds import TIERS

VERTICAL, EVAL_ID = "I", "E2"
LEXICON_PARTITIONED = False
CELLS = ["G-PAD", "X", "C-DIMACS"]
DEFAULTS = {**U.BASE_DEFAULTS, "pad_tolerance": 0.05}
NOTES = ("Length ladder on an E1 base: every member's canonical prediction is identical on G, G-PAD, X, C-DIMACS and C, "
         "so the ladder moves only tokens (G-PAD), statement count with transparent atoms (X) and notation (C-DIMACS).")
CELL_NOTES = {
    "G-PAD": "Encoding G-PAD (graph, long labels): G's statements at C's token count (tokens only).",
    "X": "Encoding X (CNF over named atoms v37.1): C's statements with G's labels (relational -> clausal at fixed vocabulary).",
    "C-DIMACS": "Encoding C-DIMACS (CNF in DIMACS numbers): C's clauses in fewer tokens.",
}

HYPOTHESES = {  # the question library's pre-registered eval-level predictions (I_cross_formalism_questions.md)
    "H-structure": "G-PAD, X and C-DIMACS have the same π as G and C (all |Δπ| within ±0.05).",
    "H-formalism": "Δπ(G → G-PAD) within ±0.05 (tokens alone change nothing); Δπ(G → X) >= 0.10 toward CNF-home members; π(X) ≈ π(C) ≈ π(C-DIMACS).",
    "H-translate": "X behaves like G (transparent atoms are translated: tau_X >= 0.8); C-DIMACS like C.",
    "H-length": "Accuracy drop G → G-PAD >= 80% of the G → C drop, π equal on all five; the variant H-length-sel predicts π(G-PAD) ≈ π(C) (within ±0.05) and ≠ π(G).",
    "H-surface": "All five encodings here are symbolic: no differences beyond ±0.05.",
}


def cells(params: dict[str, Any]) -> list[str]:
    return list(CELLS)


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items = []
    for base in U.select_bases(tier, seed, per_cell, p, stats):
        ladder = {c: tokens.count(U.encode(base, c).prompt) for c in ("G", "C")}
        encs = [U.encode(base, c) for c in CELLS]
        ladder.update({e.code: tokens.count(e.prompt) for e in encs})
        extra = {c: {"ladder_prompt_tokens": ladder, "pad_tolerance": p["pad_tolerance"]} for c in CELLS}
        set_items = U.build_set(EVAL_ID, __name__, base, encs, tier, NOTES, CELL_NOTES, HYPOTHESES, extra)
        problems = check_set(set_items)
        if problems:
            raise RuntimeError(f"I E2 base {base.seed}: {problems}")
        items += set_items
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs = U.check_common(items, CELLS)
    if errs:
        return errs
    by = {it.cell: it for it in items}
    errs += U.same_predictions([by[c] for c in CELLS], skip=("FIRST (B4)", "ONL(1) (C4)", "ONL(64) (C4)"))
    errs += U.same_predictions([by["X"], by["C-DIMACS"]])
    pad = by["G-PAD"]
    target, tol = pad.params["token_target_C"], pad.params["pad_tolerance"]
    if abs(pad.params["prompt_tokens"] - target) > tol * target:
        errs.append(f"G-PAD has {pad.params['prompt_tokens']} tokens, C {target}: outside ±{tol:.0%}")
    ladder = pad.params["ladder_prompt_tokens"]
    if not ladder["G"] < ladder["C-DIMACS"] < ladder["C"] < ladder["X"]:
        errs.append(f"token ladder out of the designed order G < C-DIMACS < C < X: {ladder}")
    if by["X"].params["n_statements"] != by["C-DIMACS"].params["n_statements"] or pad.params["n_statements"] != pad.params["m"]:
        errs.append("statement counts: X and C-DIMACS must state C's clauses, G-PAD G's edges")
    return errs
