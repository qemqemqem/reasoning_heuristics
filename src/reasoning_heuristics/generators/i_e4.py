"""I E4: feasibility near the threshold, dead ends and collapse (I doc §2.6 E4, §2.8 E4).

Question: which members produce false IMPOSSIBLE (and false "possible") in each formalism?

Design. n = 12 vertices, m drawn from {22, 24, 26}, k = 3. Each base is posed in the four encodings
G, S, C, L as a find-or-impossible question, on the convention of I E1 (`xf_a_util`): every
encoding of a base is one canonical 3-colouring task (same `instance` and content hash), orders are
matched (I §1.4), and every answer is read through `params.answer_map` as a colouring of the graph
or IMPOSSIBLE, with partitions as outcome classes on every encoding (I §0.5 P3). Cells by computed
signature (the library's `find_e4_cells`):

| cell   | truth          | signature (computed on the base, asserted on every encoding)                       |
|--------|----------------|-------------------------------------------------------------------------------------|
| a1     | colourable     | FF-LIST dead-ends; UC-DET and DSATUR succeed (unit propagation rescues it)          |
| a2     | colourable     | FF-LIST and UC-DET dead-end; DSATUR succeeds                                        |
| b      | colourable     | every constructive member (FF-LIST, FF-LABEL, LF, DSATUR, UC-DET, UC-DET-INDEX,     |
|        |                | GUC-DET) succeeds and >= 6 colourings: only collapse members and A1 say IMPOSSIBLE  |
| c      | not colourable | removing the last listed edge makes it colourable                                   |
| c-twin | colourable     | c minus its last edge (one set with c: the truth flips with one edge)               |

Cells a1, a2 and b are one set each (4 items); c and c-twin share a set (8 items). `per_cell` counts
sets, so the smoke tier has 20 items and dev 100. Within a set every item carries the base hash of
the set's main instance (c's for c-twin, which is derived from it); a1, a2, b and c are the base
items of their sets.

Members: I E1's (`xf_a_util.member_specs`), every one computed on every encoding, natively or
transported (`params.how`): graph-home FF-LIST, FF-LIST-INFEAS, FF-LABEL, LF, DSATUR, RO-FF,
DPLL-LIST, DPLL-LIST-b12, DPLL-DSATUR, DROP-LAST-1; CNF-home UC-DET, UC-DET-INDEX, GUC-DET,
DPLL-MENTION, DPLL-MENTION-b24, DPLL-INDEX, DPLL-OCC, POLARITY, GREEDY-MENTION (-ABORT, so they
collapse); logic-home FIRST, BICOND, ONL(1), ONL(64); ALWAYS-IMPOSSIBLE (A1), EXACT, RANDOM (H); and
on the c items PERCEPTION-NOISE (each statement dropped with p = 0.03: an edge on G and S, a clause
on C and L; I doc fact 6). With matched orders every member's canonical answer is the same on G, S,
C and L (the logic members' within their premise form), which `check_set` asserts: any
cross-encoding change in the answers is a change of weights.

Readings of the doc:
- Cell b's "every constructive member succeeds" is applied to the seven greedy constructive members
  above (the library checked FF-LIST, UC-DET and DSATUR only); DPLL members are complete and succeed on
  every colourable item; DROP-LAST-1 is a relaxation and may return a colouring that breaks the
  dropped edge. "≥ 6 colourings" counts labelled colourings (the library's `len(sols) >= 6`), which
  every colourable graph with an edge meets, so it filters nothing; it is recorded and checked.
- The a2 row of the doc's table ("unique partition"; FF-LABEL and LF also dead-end; GUC-DET succeeds)
  describes the library's one item, not the filter: a2 is selected on FF-LIST and UC-DET dead-ending
  with DSATUR succeeding, as the library's code does. Every item records what each member does.
- PERCEPTION-NOISE is listed on the uncolourable c items only, where every "possible" answer is an
  invalid witness (class other); on a colourable item its witness would need the misread instance's
  own solutions (not modelled).
- Not listed: MIN-CONFLICTS and WALK (no witness-distribution forms in the zoo), ETR (n/c on colouring
  sets, doc fact 5).

Second pass (2026-12-02): built by agent xf-b with C as a SatTask (assignment classes) and S / L with
exam-named vertices (their own content hashes); now on I E1's convention, with E1's member list (it
adds RO-FF, DPLL-LIST-b12 and DPLL-MENTION-b24, which the library lists on E4; the budgeted DPLLs are
its "truncated search" source of false IMPOSSIBLE). The cells, filters and set checks are unchanged.

Selection filters select on named members' behaviour (FF-LIST, UC-DET, DSATUR and the constructive
members); they are the doc's cell definitions and are recorded on every item (`params.filters`).
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, set_hash
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "I", "E4"
LEXICON_PARTITIONED = False
SET_CELLS = ["a1", "a2", "b", "c"]  # c's set also holds c-twin
CELLS = ["a1", "a2", "b", "c", "c-twin"]
ENCODINGS = ["G", "S", "C", "L"]
SALT = "I-E4-gen"
DEFAULTS = {"n": 12, "m_choices": [22, 24, 26], "min_colourings_b": 6, "max_partitions": 200_000, "max_attempts": 50_000}
CONSTRUCTIVE = ["FF-LIST (C1)", "FF-LABEL (C1)", "LF (C1)", "DSATUR (C2)", "UC-DET (C2)", "UC-DET-INDEX (C2)",
                "GUC-DET (C2)"]
FILTERS = {
    "a1": ["colourable", "FF-LIST (ABORT) dead-ends (selects on FF's failure)",
           "UC-DET and DSATUR succeed (selects on their success)"],
    "a2": ["colourable", "FF-LIST and UC-DET dead-end (selects on their failure)", "DSATUR succeeds"],
    "b": ["colourable", "FF-LIST, FF-LABEL, LF, DSATUR, UC-DET, UC-DET-INDEX and GUC-DET all succeed (selects on their "
          "success)", ">= 6 labelled colourings"],
    "c": ["not colourable", "the base minus its last listed edge is colourable"],
    "c-twin": ["the c base minus its last listed edge; colourable"],
}
NOTES = {
    "a1": "Colourable. FF-LIST dead-ends; UC-DET (unit propagation first) and DSATUR succeed.",
    "a2": "Colourable. FF-LIST and UC-DET both dead-end; DSATUR succeeds.",
    "b": "Colourable. Every constructive member succeeds: only collapse members (POLARITY, GREEDY, FIRST, BICOND, ONL) "
         "and the A1 give-up say IMPOSSIBLE.",
    "c": "Not colourable; removing the last listed edge makes it colourable (DROP-LAST-1 answers with a colouring "
         "that breaks that edge). Truth twin of c-twin.",
    "c-twin": "The c base with its last edge removed: colourable. Same encodings; the truth flips with one edge.",
}
ENC_NOTES = {
    "G": "graph, symbolic; the reference",
    "S": "graph, English: surface only vs G",
    "C": "CNF, symbolic, opaque variables: formalism and opacity vs G",
    "L": "premises, English: formalism only vs S (same exams, same slots)",
}

HYPOTHESES = {  # the question library's pre-registered eval-level predictions (I_cross_formalism_questions.md)
    "H-structure": "Cell contrasts (a1 − b), (a2 − a1), (c-twin − b) and the collapse rate in cell b equal across encodings (each Δ within ±0.05) once every member's native prediction is applied.",
    "H-formalism": "Collapse rate (false IMPOSSIBLE in cell b, where no constructive member fails) >= 0.10 on C/L and <= 0.03 on G/S; the first-fit dead-end contrast (a1 − b) larger on G/S than on C/L by >= 0.10 (first-fit is graph-home; unit propagation rescues a1 on C/L).",
    "H-translate": "C/L cell pattern = tau·(G/S pattern) + (1 − tau)·(C/L-home pattern), tau from traces; collapse answers come from untranslated traces (odds ratio >= 2).",
    "H-length": "Error rates rise with tokens in every cell by the same amount: no cell × encoding interaction beyond PERCEPTION-NOISE's computed one (cell c: false 'possible' 0.09 on G/S vs 0.34 on C/L at a 3% per-statement drop rate).",
    "H-surface": "Cell pattern shared within {S, L} and within {G, C}.",
}


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{c}/{e}" for c in CELLS for e in ENCODINGS]


def classify(task: ColouringTask, p: dict[str, Any]) -> str | None:
    """The base's cell, from the members' behaviour on the canonical task (None: no cell)."""
    g = task.graph
    if G.k_colour(g, U.K) is None:
        twin = Graph(g.vertices, g.edges[:-1])
        return "c" if G.k_colour(twin, U.K) is not None else None

    def ok(label: str) -> bool:
        return isinstance(U.predict(task, label), dict)

    f, u, d = ok("FF-LIST (C1)"), ok("UC-DET (C2)"), ok("DSATUR (C2)")
    if not f and u and d:
        return "a1"
    if not f and not u and d:
        return "a2"
    if f and u and d and all(ok(lbl) for lbl in CONSTRUCTIVE):
        if U.count_colourings(g, p["max_partitions"])[1] >= p["min_colourings_b"]:
            return "b"
    return None


def build_set(cell: str, task: ColouringTask, exams: dict[str, str], bseed: int, tier: str, p: dict[str, Any]) -> list:
    g = task.graph
    variants = [(cell, g)] + ([("c-twin", Graph(g.vertices, g.edges[:-1]))] if cell == "c" else [])
    base_hash = content_hash(task)
    sid = set_hash(bseed, "I-E4", cell)
    out = []
    for vname, gg in variants:
        colourable = G.k_colour(gg, U.K) is not None
        n_part, n_comp = U.count_colourings(gg, p["max_partitions"]) if colourable else (0, 0)
        base = U.Base(bseed, ColouringTask(gg, U.K, (), tuple(gg.vertices)), exams, n_part, n_comp, {})
        g_tokens = tokens.count(U.encode(base, "G").prompt)
        for code in ENCODINGS:
            enc = U.encode(base, code)
            specs = U.member_specs(code, enc.cnf_spec) + ([U.perception_noise_spec(code)] if vname == "c" else [])
            extra: dict[str, Any] = {"design_cell": vname}
            if vname == "c-twin":
                extra["edge_removed"] = list(g.edges[-1])
            if vname == "b":
                extra["min_colourings"] = p["min_colourings_b"]
            out.append(U.make_xf_item(
                eval_id=EVAL_ID, generator=__name__, base=base, enc=enc, set_id=sid, tier=tier,
                source_hash=None if (vname == cell and code == "G") else base_hash,
                cell_note=f"Cell {vname}, encoding {code} ({ENC_NOTES[code]}).", notes=NOTES[vname], g_tokens=g_tokens,
                hypotheses=HYPOTHESES, extra_params=extra, cell=f"{vname}/{code}", base_hash=base_hash,
                filters=FILTERS[vname], specs=specs))
    return out


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    sets: dict[str, list[list]] = {c: [] for c in SET_CELLS}
    seen: dict[str, int] = {c: 0 for c in SET_CELLS}
    attempt = 0
    while any(len(sets[c]) < per_cell for c in SET_CELLS):
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        CC.guard(attempt, p, stats, "I-E4")
        rng = rng_for(bseed, SALT)
        task = U.draw_graph_task(rng, p["n"], int(rng.choice(p["m_choices"])))
        cell = classify(task, p)
        if cell is None:
            stats.reject("no cell signature")
            continue
        seen[cell] += 1
        if len(sets[cell]) >= per_cell:
            stats.reject(f"cell {cell} already full")
            continue
        items = build_set(cell, task, U.exam_names_from(rng, task.graph), bseed, tier, p)
        problems = check_set(items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        sets[cell].append(items)
        stats.accepted += 1
    out = stats.to_json()
    out["signatures_seen_per_cell"] = seen
    return [it for c in SET_CELLS for s in sets[c] for it in s], out


def _valid(rec: dict[str, Any], g: Graph) -> bool:
    a = rec["answer"]
    return isinstance(a, dict) and all(c in (1, 2, 3) for c in a.values()) and G.is_proper(g, a)


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by: dict[str, dict[str, Any]] = {}
    for it in items:
        c, enc = it.cell.split("/")
        by.setdefault(c, {})[enc] = it
    main = "c" if "c" in by else next(iter(by))
    want = [main] + (["c-twin"] if main == "c" else [])
    if sorted(by) != sorted(want):
        return [f"set has cells {sorted(by)}, design {want}"]
    if any(sorted(by[c]) != sorted(ENCODINGS) for c in want):
        return [f"encodings differ from the design: { {c: sorted(v) for c, v in by.items()} }"]
    base_hash = by[main]["G"].content_hash
    if any(it.base_hash != base_hash for it in items):
        errs.append("the items do not carry the set's base hash")
    tasks = {}
    for c in want:
        group = [by[c][e] for e in ENCODINGS]
        if len({it.content_hash for it in group}) != 1:
            errs.append(f"{c}: the encodings do not share one content hash")
        if len({repr(it.ground_truth) for it in group}) != 1:
            errs.append(f"{c}: ground truth differs across encodings")
        tasks[c] = load_task(group[0].instance)
        for it in group:
            errs += U.check_rendering(it, tasks[c])
        errs += U.same_predictions(group, skip=U.LOGIC_LABELS + (U.PN_LABEL,))
        errs += U.same_predictions([by[c][e] for e in ("G", "S", "L")], skip=(U.PN_LABEL,))
        if c == "c":  # the statement lists: edges on G and S, the same clauses on C and L
            q = {e: by[c][e].predictions[U.PN_LABEL]["distribution"] for e in ENCODINGS}
            if q["G"] != q["S"] or q["C"] != q["L"]:
                errs.append("PERCEPTION-NOISE differs between encodings that state the same statements")
        elif any(U.PN_LABEL in it.predictions for it in group):
            errs.append(f"{c}: PERCEPTION-NOISE is listed on a colourable item")
    gt = {c: by[c]["G"].ground_truth["colourable"] for c in want}
    preds = {c: by[c]["G"].predictions for c in want}
    valid = {c: {lbl: _valid(rec, tasks[c].graph) for lbl, rec in preds[c].items()} for c in want}
    if main == "a1" and not (gt["a1"] and not valid["a1"]["FF-LIST (C1)"] and valid["a1"]["UC-DET (C2)"]
                             and valid["a1"]["DSATUR (C2)"]):
        errs.append("a1 signature does not hold")
    if main == "a2" and not (gt["a2"] and not valid["a2"]["FF-LIST (C1)"] and not valid["a2"]["UC-DET (C2)"]
                             and valid["a2"]["DSATUR (C2)"]):
        errs.append("a2 signature does not hold")
    if main == "b":
        if not (gt["b"] and all(valid["b"][lbl] for lbl in CONSTRUCTIVE)):
            errs.append("b: a constructive member fails")
        if by["b"]["G"].ground_truth["n_completions"] < by["b"]["G"].params["min_colourings"]:
            errs.append("b: fewer than the designed number of labelled colourings")
        collapse = [lbl for lbl, rec in preds["b"].items() if rec["answer"] == "IMPOSSIBLE"]
        if not set(collapse) <= set(U.LOGIC_LABELS) | {"BICOND (B4)", "POLARITY (C0)", "GREEDY-MENTION (C1)",
                                                         "ALWAYS-IMPOSSIBLE (A1)", "DPLL-LIST-b12 (D)",
                                                         "DPLL-MENTION-b24 (D)"}:
            errs.append(f"b: a member outside the collapse, A1 and the budgeted searches says IMPOSSIBLE: {collapse}")
    if main == "c":
        if gt["c"] or not gt["c-twin"]:
            errs.append("c must be uncolourable and c-twin colourable")
        removed = by["c-twin"]["G"].params["edge_removed"]
        ec, et = tasks["c"].graph.edges, tasks["c-twin"].graph.edges
        if list(ec[-1]) != removed or et != ec[:-1]:
            errs.append("c-twin is not c minus its last listed edge")
        if answer_key("coloring", preds["c"]["EXACT"]["answer"]) != "IMPOSSIBLE":
            errs.append("c: EXACT does not answer IMPOSSIBLE")
    return errs
