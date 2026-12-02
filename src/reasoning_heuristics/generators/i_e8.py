"""I E8: a logic-native gadget in three logical forms (cross-formalism vertical, I §2.6 E8).

Question. Does B4 weight fall outside logic, beyond what representation-bound members already
predict? The B4/C4 E1 disjunction gadget (matched disjunct first, order DC), cells M, N, U, V,
is posed in three forms with the same models:

    L-DNF  "Either the box is red and the box is heavy, or the jar is blue and the jar is cold."
           (B4/C4 E1's own YN rendering: the gadget's home form)
    L-CNF  the same premise as its four clauses in English ("The box is red or the jar is blue.")
    C      the same five clauses as symbolic CNF over x1..x5: "Is x2 true in every assignment that
           makes every clause true?"

Cells: T x form = 4 x 3 = 12 (`M·L-DNF`, ..., `V·C`). A set is one frame (a B4 lexicon draw,
themes abstract / people alternating) x one T level; its base is the L-DNF item, and L-CNF and C
derive from it. Every member is recomputed on every form from the structured task; the scoring
channel is the YES / NO decision.

Two contrasts (the doc's):
- L-CNF -> C: the same clauses in English and in symbols. They are one task (identical content
  hash, identical member predictions, asserted), so any change in answers between them is a pure
  weight shift.
- L-DNF -> L-CNF: same surface, different logical form. Representation-bound members change
  their answers (computed per set and stored as `params.representation_bound`): MATCH-L / MATCH-A
  and MM-elim on M; ETR (both procedures) on N and U; ONL(2) on M, N and U; ONL(4) on N and V;
  PRIMACY on every cell. FIRST does not change in any cell (asserted: the "form-bound" variant of
  H-formalism is read off the FIRST pattern).

Members: the B4/C4 YN rows (`b4_common.members`) plus GREEDY-CM, which the vertical lists for
E8 (the B4 rows carry C1 GREEDY-MODEL instead). The repo's members reproduce the doc's E8
prediction table cell for cell (FIRST's X on N reads as NO on the decision channel).

Readings of the doc, and findings:
- Second premise. L-DNF renders it as B4/C4 E1 does ("Either the box is red, or the cup is
  green." on V); L-CNF repeats that sentence word for word, so the forms differ only in the
  gadget premise. The library wrote V's second premise without "either" in both forms.
- L-CNF clauses use plain "or" (the library's wording; "either ... or" would invite an exclusive
  reading). An exclusive reading of English "or" still changes the ground truth on one cell:
  M·L-CNF (box red -> jar neither blue nor cold -> box heavy) would become YES; L-DNF and the
  other cells keep g. Every L item records `params.g_if_or_exclusive`. Symbolic "∨" (C) is
  inclusive by convention, so on M the L-CNF -> C contrast is confounded with this reading;
  the doc does not discuss it.
- C numbering. x1..x5 follow the atoms' order in the gadget (a is A, a is B, b is C, b is D,
  c is E), as in the library. The C prompt names no lexicon words, so with this numbering every
  frame's C item of a cell shows the same prompt (four distinct C prompts in all); frames
  replicate the C cells rather than vary them. `c_numbering="shuffled"` draws a numbering per
  frame instead (5! = 120 per cell).
- Hypothesis-level predictions (H-structure, H-formalism, ...) are not item fields in this
  schema; each item's cell note states what the hypotheses predict for its contrast.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import b4_common as B
from reasoning_heuristics.generators import xf_c_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "I", "E8"
LEXICON_PARTITIONED = True
T_LEVELS = "MNUV"
FORMS = U.E8_FORMS
SALT = "I-E8-gadget"

CELL_NOTES = {
    "L-DNF": ("L-DNF is the gadget's home form (B4/C4 E1's rendering). H-structure and H-formalism both hold the weights "
              "fixed between L-DNF and L-CNF (both English logic), so the answer change between them is the computed "
              "Σ_h π_h·Δ_h of the representation-bound members; a form-bound variant predicts the FIRST pattern "
              "(YES on M, U, V; NO on N) falls by >= 0.10 from L-DNF to L-CNF."),
    "L-CNF": ("L-CNF and C are one task (identical member predictions). H-structure: L-CNF = C within ±0.05 per cell. "
              "H-formalism / H-surface: π_FIRST + π_MATCH + π_ETR + π_ONL lower on C than on L-CNF by >= 0.10."),
    "C": ("C and L-CNF are one task (identical member predictions), so any answer change is a weight shift. "
          "H-formalism / H-surface: B4 weights (FIRST, MATCH, ETR, ONL) lower here than on L-CNF by >= 0.10; "
          "H-translate: C traces re-express the clauses as cases or English statements, then follow L-CNF."),
}


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{T}·{form}" for T in T_LEVELS for form in FORMS]


def members() -> list[tuple[str, str, dict[str, Any]]]:
    return B.members("YN", with_conditionals=False) + [("GREEDY-CM", "GREEDY-CM", {})]


def numbering(frame: B.Frame, how: str, rng) -> list[str]:
    atoms = U.gadget_atoms(frame)
    if how == "natural":
        return atoms
    if how == "shuffled":
        return [atoms[int(i)] for i in rng.permutation(len(atoms))]
    raise ValueError(f"c_numbering {how!r}: natural | shuffled")


def generate(tier: str, seed: int, per_cell: int | None = None, themes: list[str] | None = None,
             c_numbering: str = "natural") -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    themes = themes or list(B.THEMES)
    stats = GenStats()
    items = []
    attempt = 0
    used_bases: set[str] = set()
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        rng = rng_for(bseed, SALT)
        theme = themes[stats.accepted % len(themes)]
        frame = B.draw_frame(rng, split, theme, 3, 5, [(0, 1), (2, 3)])
        if frame is None:
            stats.reject("antonym pair on one subject")
            continue
        atoms = numbering(frame, c_numbering, rng)
        frame_items = []
        for T in T_LEVELS:
            tasks = {form: U.gadget_task(frame, T, form) for form in FORMS}
            base_hash = content_hash(tasks["L-DNF"])
            set_id = f"{set_hash(bseed, T)}-{T}"
            pair = sha({"frame": frame.to_json(), "T": T})[:16]
            preds_by_form = {}
            for form in FORMS:
                task = tasks[form]
                prompt = U.render_e8(task, form, atoms)
                gt = truth(task)
                gt["countermodels"] = len(F.countermodels(list(task.premises), task.probe))
                it = make_item(
                    vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"{T}·{form}", domain="entailment",
                    framing={"L-DNF": "logic: disjunction of conjunctions (home form)",
                             "L-CNF": "logic: the gadget as four English clauses", "C": "symbolic CNF"}[form],
                    prompt=prompt, answer_format=B.YN_ANSWER, task=task, ground_truth=gt, specs=members(),
                    channel=B.channel("YN"), seed=bseed, tier=tier, generator=__name__,
                    base_hash=base_hash, source_hash=None if form == "L-DNF" else base_hash, pair_id=pair,
                    params={"T": T, "form": form, "P": 1, "O": "DC", "theme": theme, "frame": frame.to_json(),
                            "c_numbering": c_numbering, "c_variables": {f"x{i + 1}": a for i, a in enumerate(atoms)},
                            # English "or" read as exclusive (n/a on C, whose "∨" is inclusive by convention)
                            "g_if_or_exclusive": None if form == "C" else U.exclusive_or_answer(task, U.gadget_atoms(frame)),
                            "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
                    notes="B4/C4 E1 disjunction gadget in three logical forms with the same models. Every member "
                          "recomputed on this form from the structured task; L-CNF and C are one task.",
                    cell_note=f"Cell {T}·{form}: the ground truth is {gt['answer']}. {CELL_NOTES[form]}",
                )
                preds_by_form[form] = it
                frame_items.append(it)
            # deterministic members whose answer changes with the logical form (the distributional rows
            # change too, through the statement count, but that is not representation-binding)
            bound = sorted(lbl for lbl, rec in preds_by_form["L-DNF"].predictions.items()
                           if rec["answer"] is not None and rec["answer"] != preds_by_form["L-CNF"].predictions[lbl]["answer"])
            for it in preds_by_form.values():
                it.params["representation_bound"] = bound
        problems = [m for sid in sorted({it.set_id for it in frame_items})
                    for m in check_set([it for it in frame_items if it.set_id == sid])]
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        bases = {it.base_hash for it in frame_items}
        if bases & used_bases:
            stats.reject("duplicate frame (a base already drawn)")
            continue
        used_bases |= bases
        items += frame_items
        stats.accepted += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    """Designed invariants of one frame x T set: the three forms have the same models (own truth
    table), the designed ground truth in every form, L-CNF and C one task with identical
    predictions, FIRST unchanged across the forms, and the C prompt's numbering as recorded."""
    errs: list[str] = []
    by_form = {it.params["form"]: it for it in items}
    if sorted(by_form) != sorted(FORMS) or len(items) != len(FORMS):
        return [f"set has forms {sorted(by_form)}, expected {sorted(FORMS)}"]
    T = items[0].params["T"]
    frame = B.Frame(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in items[0].params["frame"].items()})
    atoms = U.gadget_atoms(frame)
    tasks = {f: load_task(it.instance) for f, it in by_form.items()}
    models = {f: U.model_set(t.premises, atoms) for f, t in tasks.items()}
    if len(set(models.values())) != 1:
        errs.append("the three forms do not have the same models")
    for f, it in by_form.items():
        if it.ground_truth["answer"] != U.E8_EXPECTED_G[T]:
            errs.append(f"{it.cell}: ground truth {it.ground_truth['answer']} differs from the design ({U.E8_EXPECTED_G[T]})")
        probe = tasks[f].probe
        holds = all(dict(zip(atoms, bits))[probe[1]] == probe[2] for bits in models[f])
        if ("YES" if holds else "NO") != it.ground_truth["answer"]:
            errs.append(f"{it.cell}: the own truth table disagrees with the stored ground truth")
    lc, c = by_form["L-CNF"], by_form["C"]
    if lc.content_hash != c.content_hash or lc.predictions != c.predictions:
        errs.append("L-CNF and C are not one task with identical predictions")
    first = {f: it.predictions["FIRST"]["answer"] for f, it in by_form.items()}
    if len(set(first.values())) != 1:
        errs.append(f"FIRST changes across the forms: {first}")
    numbering_ = c.params["c_variables"]
    index = {a: x for x, a in numbering_.items()}
    want = [" ∨ ".join(("¬" if not pos else "") + index[a] for a, pos in U.clause_literals(p)) for p in tasks["C"].premises]
    got = [ln.strip("()") for ln in c.prompt.splitlines() if ln.startswith("(")]
    if got != want:
        errs.append("the C prompt's clauses do not match the task under the recorded numbering")
    if sorted(numbering_.values()) != sorted(atoms):
        errs.append("the C numbering is not a bijection onto the gadget's atoms")
    return errs
