"""I E7: reverse direction, a SAT-native base (cross-formalism vertical, I §2.6 E7).

Question. With a SAT-native instance, where the graph rendering is the longest, do the weights
follow the formalism or the length? In I E1-E6 (colouring bases) the clausal renderings are the
long ones; here the order is reversed, so formalism and length are crossed.

Design. Random 3-SAT, n = 8 variables, m drawn from {24, 26, 28} per base, satisfiable. One base,
three encodings with clause order and literal order kept (`xf_c_util.render_e7`):

    C        CNF over x1..x8; answer: the variables set to true, or UNSAT
    L-SW     "At least one of these is true: switch 3 is on, switch 5 is off, ..."; answer: the
             switches that are on, or IMPOSSIBLE
    G-GROUP  Karp's group graph without triangle edges (one group of three vertices per clause, an
             edge between complementary literal occurrences, three-digit labels u100-u999):
             "pick exactly one vertex from each group, no two picked vertices joined"; answer: one
             `group: vertex` line per group, or IMPOSSIBLE

Cells (by computed signature, I §2.6 E7) x encoding = 2 x 3 = 6:
- r1: the group/clause-driven members PICK-FIRST, MCG and GUC-DET dead-end; the variable-driven
  UC-DET, GREEDY-MENTION and POLARITY succeed (POLARITY's assignment satisfies the formula).
- r2: the reverse (POLARITY's assignment falsifies a clause, so POLARITY -ABORT says NO).
A set is one base: its C item is the base, L-SW and G-GROUP derive from it. The three are one
task (identical content hash and member predictions, asserted), so a change in answers across
encodings is a change of weights, not of predictions. `params.transported` lists the members
not native to the item's encoding (I §1.5: group-native members on C / L-SW; CNF-native ones on
G-GROUP); their predictions are what H-translate says a translating model produces.

Scoring channel: the decision (SAT / UNSAT), the doc's readout ("false NO by cell x encoding").
The scorer checks a positive answer's witness in the encoding's own terms and reports it as
`valid` and `witness` (on G-GROUP, picks that are joined by an edge are witness "clash").
Witness-level fingerprints are not a channel here: the three formats state different objects
(a full assignment on C and L-SW; one literal per group on G-GROUP, which leaves variables
unstated), so they cannot be compared across encodings answer for answer.

Members (labels as in I E1-E6): POLARITY (C0), GREEDY-MENTION (C1), UC-DET and GUC-DET (C2), the
group-native PICK-FIRST, PICK-MINDEG (C1) and MCG (C2) added for E7 (`heuristics/xf_c.py`), EXACT,
RANDOM (H) and the A1 give-up ALWAYS-UNSAT (the doc's ALWAYS-NO). POLARITY and GREEDY-MENTION are
read -ABORT, as everywhere in the I vertical: a falsified clause answers UNSAT.

Readings of the doc, and findings:
- Cell signature. The doc's design names six members in the signature; the library script's
  filter (and its yields, r1 172 and r2 21 per 1,000 draws) used only PICK-FIRST against UC-DET
  and GREEDY-MENTION. The default `signature="full"` is the design's: MCG and GUC-DET must agree
  with PICK-FIRST, and POLARITY's assignment must satisfy (r1) / falsify (r2). Measured here:
  about 15 r1 and 15 r2 bases per 1,000 draws (core filter: 178 and 22). `signature="core"` is
  the script's filter. The doc's coincidence "MCG = GUC-DET = PICK-FIRST on both cells" therefore
  holds by construction under "full".
- POLARITY is `XF-POLARITY`, the zoo's C0 POLARITY read -ABORT (the library's scratch POLARITY and
  I E1-E6's CNF-POLARITY): its assignment is checked and a falsified clause answers UNSAT, so it says
  NO in r2, with the other variable-driven members. (Built first with the zoo's POLARITY, which never
  aborts and so claimed SAT in both cells; aligned in the second pass, 2026-12-02. The cells are
  unchanged: "POLARITY succeeds" and "its assignment satisfies" are the same test.)
- L-SW's negative answer is IMPOSSIBLE, as the English and graph encodings of I E1-E6 say (the
  library's L-SW said NO; aligned in the second pass): only the CNF says UNSAT.
- PICK-MINDEG is not part of the signature; it succeeds on some bases of each cell and fails on
  others (`params.decisions` records it).
- Selection on members' behaviour (SCOPE §6 rule 6): both cells are defined by named members'
  success and failure, as the design asks; `params.filters` records the rule on every item.
- G-GROUP statements are 3m vertices plus the edges, so it is the longest rendering by
  statements and by proxy tokens (asserted per set; `params.prompt_tokens`, `tokens_ratio_to_C`).
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import xf_c_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, decision_channel, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "I", "E7"
LEXICON_PARTITIONED = False
CELL_TYPES = ("r1", "r2")
ENCODINGS = U.E7_ENCODINGS
SALT = "I-E7-3sat"
FORMALISM = {"C": "cnf", "L-SW": "logic", "G-GROUP": "graph"}

GROUP_DRIVEN = ("PICK-FIRST (C1)", "MCG (C2)", "GUC-DET (C2)")
VARIABLE_DRIVEN = ("UC-DET (C2)", "GREEDY-MENTION (C1)", "POLARITY (C0)")
CORE_VARIABLE_DRIVEN = ("UC-DET (C2)", "GREEDY-MENTION (C1)")  # the library script's filter
GROUP_NATIVE = ("PICK-FIRST (C1)", "PICK-MINDEG (C1)", "MCG (C2)")
CNF_NATIVE = ("POLARITY (C0)", "GREEDY-MENTION (C1)", "UC-DET (C2)", "GUC-DET (C2)")

MEMBERS: list[tuple[str, str, dict[str, Any]]] = [
    ("POLARITY (C0)", "XF-POLARITY", {}),
    ("GREEDY-MENTION (C1)", "GREEDY", {"order": "MENTION", "mode": "ABORT"}),
    ("UC-DET (C2)", "UC", {}),
    ("GUC-DET (C2)", "GUC", {}),
    ("PICK-FIRST (C1)", "PICK-FIRST", {}),
    ("PICK-MINDEG (C1)", "PICK-MINDEG", {}),
    ("MCG (C2)", "MCG", {}),
    ("EXACT", "EXACT", {}),
    ("RANDOM (H)", "RANDOM", {}),
    ("ALWAYS-UNSAT (A1 give-up)", "ALWAYS-UNSAT", {}),
]

CELL_TEXT = {
    "r1": "r1: the group-driven members (PICK-FIRST, MCG, GUC-DET) dead-end; the variable-driven ones (UC-DET, GREEDY-MENTION, "
          "POLARITY) succeed.",
    "r2": "r2: the variable-driven members (UC-DET, GREEDY-MENTION, POLARITY) fail; the group-driven ones (PICK-FIRST, MCG, "
          "GUC-DET) succeed.",
}
HYPOTHESES_NOTE = ("H-formalism: false NO in r1 higher on G-GROUP, and in r2 higher on C / L-SW, each by >= 0.10 (a cell x "
                   "encoding interaction). H-length: G-GROUP (the longest rendering) least accurate in both cells, no "
                   "interaction. H-structure: the same weights on every encoding. H-translate: G-GROUP traces rewrite groups as "
                   "clauses (TR1 'one literal per clause') and G-GROUP's pattern moves to C's, or C / L-SW traces rebuild the "
                   "group graph.")


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{r}·{e}" for r in CELL_TYPES for e in ENCODINGS]


def decision(answer: Any) -> str:
    return "UNSAT" if answer == "UNSAT" else "SAT"


def signature(cnf: S.CNF, how: str = "full") -> tuple[str | None, dict[str, Any]]:
    """The base's cell (r1, r2 or None) and every deterministic member's decision on it."""
    if how not in ("full", "core"):
        raise ValueError(f"signature {how!r}: full | core")
    task = SatTask(cnf)
    dec = {lbl: decision(run("sat", name, task, p).answer) for lbl, name, p in MEMBERS
           if lbl not in ("EXACT", "RANDOM (H)", "ALWAYS-UNSAT (A1 give-up)")}
    group = GROUP_DRIVEN if how == "full" else ("PICK-FIRST (C1)",)
    variable = VARIABLE_DRIVEN if how == "full" else CORE_VARIABLE_DRIVEN
    if all(dec[m] == "UNSAT" for m in group) and all(dec[m] == "SAT" for m in variable):
        return "r1", dec
    if all(dec[m] == "SAT" for m in group) and all(dec[m] == "UNSAT" for m in variable):
        return "r2", dec
    return None, dec


def filters_text(how: str) -> str:
    if how == "full":
        return ("r1: PICK-FIRST, MCG, GUC-DET dead-end; UC-DET, GREEDY-MENTION and POLARITY (-ABORT: its assignment "
                "satisfies) succeed. r2: the reverse. Satisfiable bases only.")
    return "r1: PICK-FIRST dead-ends; UC-DET, GREEDY-MENTION succeed. r2: the reverse. Satisfiable bases only."


def generate(tier: str, seed: int, per_cell: int | None = None, n: int = 8, ms: list[int] | None = None,
             signature_rule: str = "full", max_attempts: int = 200_000) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    ms = list(ms or [24, 26, 28])
    stats = GenStats()
    items = []
    need = {r: per_cell for r in CELL_TYPES}
    attempt = 0
    seen: set[str] = set()
    while any(need.values()):
        if attempt >= max_attempts:
            raise RuntimeError(f"I E7: cells still short {need} after {attempt} attempts; rejections {stats.rejections}")
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        rng = rng_for(bseed, SALT)
        m = int(ms[int(rng.integers(len(ms)))])
        cnf = U.draw_3sat(rng, n, m)
        if S.solve(cnf) is None:
            stats.reject("unsatisfiable")
            continue
        r, dec = signature(cnf, signature_rule)
        if r is None:
            stats.reject("no cell signature")
            continue
        if not need[r]:
            stats.reject(f"{r} already full")
            continue
        task = SatTask(cnf)
        h = content_hash(task)
        if h in seen:
            stats.reject("duplicate base")
            continue
        labels = U.group_labels(rng, m)
        set_items = build_set(task, r, dec, labels, bseed, tier, signature_rule)
        problems = check_set(set_items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        seen.add(h)
        items += set_items
        need[r] -= 1
        stats.accepted += 1
    return items, stats.to_json()


def build_set(task: SatTask, r: str, dec: dict[str, Any], labels: list[list[str]], bseed: int, tier: str,
              signature_rule: str) -> list:
    cnf = task.cnf
    gt = truth(task)
    gt["n_solutions"] = S.count_solutions(cnf)
    base_hash = content_hash(task)
    set_id = f"{set_hash(bseed, r)}-{r}"
    prompts = {e: U.render_e7(cnf, e, labels if e == "G-GROUP" else None) for e in ENCODINGS}
    toks = {e: tokens.count(p) for e, p in prompts.items()}
    out = []
    for enc in ENCODINGS:
        transported = list(CNF_NATIVE if enc == "G-GROUP" else GROUP_NATIVE)
        roles = {lbl: f"{'Transported' if lbl in transported else 'Native'} on {enc} "
                      f"(home: {'G-GROUP' if lbl in GROUP_NATIVE else 'C' if lbl in CNF_NATIVE else 'any'})."
                 for lbl, _, _ in MEMBERS}
        params = {"cell_type": r, "encoding": enc, "formalism": FORMALISM[enc], "n_vars": cnf.n, "m_clauses": cnf.m,
                  "transported": transported, "decisions": dec, "filters": filters_text(signature_rule),
                  "signature_rule": signature_rule, "n_statements": U.statements(cnf, enc),
                  "prompt_tokens": toks[enc], "tokens_ratio_to_C": round(toks[enc] / toks["C"], 2),
                  "tokenizer_proxy": tokens.PROXY_NAME}
        if enc == "G-GROUP":
            params["group_labels"] = labels  # the scorer maps picked vertices to literals with these
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"{r}·{enc}", domain="SAT-native (random 3-SAT)",
            framing={"C": "CNF", "L-SW": "logic: switch rules", "G-GROUP": "graph: one vertex per group"}[enc],
            prompt=prompts[enc], answer_format=U.E7_FORMATS[enc], task=task, ground_truth=gt, specs=MEMBERS,
            channel=decision_channel("SAT", "UNSAT"), seed=bseed, tier=tier, generator=__name__,
            base_hash=base_hash, source_hash=None if enc == "C" else base_hash, pair_id=sha({"base": base_hash})[:16],
            params=params, roles=roles,
            notes="Reverse direction: the graph rendering is the longest (statements and tokens), so length and formalism "
                  "are crossed relative to I E1-E6. The three encodings are one task: member predictions are identical.",
            cell_note=f"Cell {r}·{enc}: the ground truth is SAT ({gt['n_solutions']} models). {CELL_TEXT[r]} {HYPOTHESES_NOTE}",
        ))
    return out


def check_set(items: list) -> list[str]:
    """Designed invariants of one base: one task in three encodings with identical predictions, the
    cell signature, the G-GROUP prompt stating exactly the reduction (read back from the prompt;
    PICK-FIRST run natively on that graph agrees with its clause form), C and L-SW stating the
    clauses in order, and G-GROUP the longest rendering."""
    errs: list[str] = []
    by_enc = {it.params["encoding"]: it for it in items}
    if sorted(by_enc) != sorted(ENCODINGS) or len(items) != len(ENCODINGS):
        return [f"set has encodings {sorted(by_enc)}, expected {sorted(ENCODINGS)}"]
    if len({it.content_hash for it in items}) != 1 or any(it.predictions != items[0].predictions for it in items):
        errs.append("the encodings are not one task with identical predictions")
    task = load_task(by_enc["C"].instance)
    cnf = task.cnf
    r = by_enc["C"].params["cell_type"]
    rule = by_enc["C"].params["signature_rule"]
    if not by_enc["C"].ground_truth["satisfiable"]:
        errs.append("base is unsatisfiable")
    got, _ = signature(cnf, rule)
    if got != r or any(it.params["cell_type"] != r for it in items):
        errs.append(f"cell {r} but the signature is {got}")
    preds = items[0].predictions
    for lbl in GROUP_DRIVEN:
        want = "UNSAT" if r == "r1" else "SAT"
        if decision(preds[lbl]["answer"]) != want:
            errs.append(f"{lbl} does not {'dead-end' if r == 'r1' else 'succeed'} in {r}")
    # C and L-SW state the clauses in order
    c_lines = [ln for ln in by_enc["C"].prompt.splitlines() if ln.startswith("(")]
    if c_lines != ["(" + " ∨ ".join(("¬" if l < 0 else "") + f"x{abs(l)}" for l in c) + ")" for c in cnf.clauses]:
        errs.append("the C prompt does not state the clauses in order")
    sw = [ln.split(": ", 1)[1].rstrip(".") for ln in by_enc["L-SW"].prompt.splitlines() if "At least one of these" in ln]
    if sw != [", ".join(f"switch {abs(l)} is {'on' if l > 0 else 'off'}" for l in c) for c in cnf.clauses]:
        errs.append("the L-SW prompt does not state the clauses in order")
    # G-GROUP: read the graph back from the prompt and check it is the reduction of the clauses
    g = by_enc["G-GROUP"]
    groups, edges = U.parse_group_graph(g.prompt)
    labels = g.params["group_labels"]
    if groups != labels:
        errs.append("the G-GROUP prompt's groups differ from params.group_labels")
    else:
        lit = {labels[i][j]: c[j] for i, c in enumerate(cnf.clauses) for j in range(len(c))}
        if len(lit) != 3 * cnf.m:
            errs.append("G-GROUP vertex labels are not distinct")
        want_edges = {frozenset((a, b)) for a in lit for b in lit if a < b and lit[a] == -lit[b]}
        if {frozenset(e) for e in edges} != want_edges or len(edges) != len(want_edges):
            errs.append("the G-GROUP edges are not exactly the complementary literal pairs")
        picks = U.pick_first_on_graph(groups, edges)
        native = "UNSAT" if picks is None else {cnf.var_names[i]: (i + 1) in {lit[v] for v in picks} for i in range(cnf.n)}
        if native != preds["PICK-FIRST (C1)"]["answer"]:
            errs.append("PICK-FIRST on the rendered group graph disagrees with its clause form")
    toks = {e: it.params["prompt_tokens"] for e, it in by_enc.items()}
    stm = {e: it.params["n_statements"] for e, it in by_enc.items()}
    if not (toks["G-GROUP"] > max(toks["C"], toks["L-SW"]) and stm["G-GROUP"] > max(stm["C"], stm["L-SW"])):
        errs.append(f"G-GROUP is not the longest rendering (tokens {toks}, statements {stm})")
    return errs
