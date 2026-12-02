"""I E4: feasibility near the threshold, dead ends and collapse (I doc §2.6 E4, §2.8 E4).

Question: which members produce false IMPOSSIBLE (and false "possible") in each formalism?

Design. n = 12 vertices, m drawn from {22, 24, 26}, k = 3. Each base is posed in the four encodings
G, S, C, L with matched orders (`xf_b_util`), as a find-or-impossible question. Cells by computed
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
sets, so the smoke tier has 20 items and dev 100.

Members (every one computed on every encoding, natively or transported, `params.member_how`):
graph-home FF-LIST, FF-LIST-INFEAS, FF-LABEL, LF, DSATUR, DPLL-LIST, DPLL-DSATUR, DROP-LAST-1;
CNF-home UC-DET, UC-DET-INDEX, GUC-DET, POLARITY, GREEDY-MENTION, DPLL-MENTION, DPLL-INDEX, DPLL-OCC;
logic-home FIRST, BICOND, ONL(1), ONL(64); EXACT (set-valued), RANDOM (H), ALWAYS-NO (A1); and on the
c items PERCEPTION-NOISE (each statement dropped with p = 0.03: an edge on G and S, a clause on C and
L; I doc fact 6). With matched orders every deterministic member's canonical answer is the same in all
four encodings, which `check_set` asserts: any cross-encoding change in the answers is a change of
weights.

Readings of the doc:
- Cell b's "every constructive member succeeds" is applied to the seven greedy constructive members
  above (the library checked FF-LIST, UC-DET and DSATUR only); DPLL members are complete and succeed on
  every colourable item; DROP-LAST-1 is a relaxation and may return a colouring that breaks the
  dropped edge. "≥ 6 colourings" counts labelled colourings (the library's `len(sols) >= 6`).
- The a2 row of the doc's table ("unique partition"; FF-LABEL and LF also dead-end; GUC-DET succeeds)
  describes the library's one item, not the filter: a2 is selected on FF-LIST and UC-DET dead-ending
  with DSATUR succeeding, as the library's code does. Every item records what each member does.
- POLARITY is read -ABORT (an assignment that falsifies a clause is a dead end), so on these CNFs it
  joins the collapse members, as the doc computes; the zoo's C0 POLARITY has no dead end.
- PERCEPTION-NOISE is listed on the uncolourable c items only, where every "possible" answer is an
  invalid witness (class other); on a colourable item its witness would need the misread instance's
  own solutions (not modelled).
- The distributional members RO-FF, MIN-CONFLICTS and WALK are not listed (an optional arm), nor the
  budgeted DPLL-LIST-b12 / DPLL-MENTION-b24 (no reference profile uses them). ETR is n/c on colouring
  sets (doc fact 5).
- Answer formats: see `xf_b_util` (C answers `<variable>=T/F`; S and L `<exam>: <slot>`; L says
  IMPOSSIBLE when the statements cannot all be true).

Selection filters select on named members' behaviour (FF-LIST, UC-DET, DSATUR); they are the doc's
cell definitions and are recorded on every item (`params.filters`).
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

VERTICAL, EVAL_ID = "I", "E4"
LEXICON_PARTITIONED = False
SET_CELLS = ["a1", "a2", "b", "c"]  # c's set also holds c-twin
CELLS = ["a1", "a2", "b", "c", "c-twin"]
DEFAULTS = {"n": 12, "m_choices": [22, 24, 26], "encodings": list(U.ENCODINGS), "min_colourings_b": 6,
            "max_attempts": 50_000}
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


def cells(params: dict[str, Any]) -> list[str]:
    encs = params.get("encodings", DEFAULTS["encodings"])
    return [f"{c}/{e}" for c in CELLS for e in encs]


def _ok(answer: Any) -> bool:
    return isinstance(answer, dict)


def classify(g: Graph, p: dict[str, Any]) -> str | None:
    """The base's cell, from the members' behaviour on its G encoding (None: no cell)."""
    if G.k_colour(g, U.K) is None:
        twin = Graph(g.vertices, g.edges[:-1])
        return "c" if G.k_colour(twin, U.K) is not None else None
    t = ColouringTask(g, U.K, (), tuple(g.vertices))
    specs = {label: (name, params) for label, name, params in U.find_members("coloring")}

    def ok(label: str) -> bool:
        name, params = specs[label]
        return _ok(run("coloring", name, t, params).answer)

    f, u, d = ok("FF-LIST (C1)"), ok("UC-DET (C2)"), ok("DSATUR (C2)")
    if not f and u and d:
        return "a1"
    if not f and not u and d:
        return "a2"
    if f and u and d and all(ok(lbl) for lbl in U.CONSTRUCTIVE):
        if len(X.colourings(X.struct_of_graph(g))) >= p["min_colourings_b"]:
            return "b"
    return None


def build_set(cell: str, g: Graph, exam: dict[str, str], bseed: int, tier: str, p: dict[str, Any]) -> list:
    encs = p["encodings"]
    variants = [(cell, g)] + ([("c-twin", Graph(g.vertices, g.edges[:-1]))] if cell == "c" else [])
    base_task = U.find_task("G", g, exam)
    base_hash = content_hash(base_task)
    sid = set_hash(bseed, "I-E4", cell)
    out = []
    for cname, gg in variants:
        n_part = U.count_partitions(gg)
        for enc in encs:
            task = U.find_task(enc, gg, exam)
            prompt = U.render_find(enc, task)
            sat = isinstance(task, SatTask)
            domain = "sat" if sat else "coloring"
            pn = ("edges" if enc in ("G", "S") else "clauses") if cname == "c" else None
            specs = U.find_members(domain, pn)
            if sat:
                n_sol = CC.count_models(task.cnf)
                gt = {**truth(task), "n_solutions": n_sol, "colourable": n_part > 0, "n_partitions": n_part}
                ch = CC.sat_channel(task, n_sol)
            else:
                gt = {**truth(task), "n_colourings_up_to_renaming": n_part, "example": G.k_colour(task.graph, U.K)}
                ch = CC.colouring_channel(task, U.K, n_part, exactly=False)
            homes = {label: U.HOME[label] for label, _, _ in specs}
            extra = {"design_cell": cname, "set_encodings": list(encs), "filters": FILTERS[cname], "exam_names": exam, "order": "matched (pi_L, lambda)"}
            if cname == "c-twin":
                extra["edge_removed"] = list(g.edges[-1])
            params = U.item_params(enc, task, prompt, gg, exam, homes, extra)
            roles = {lbl: f"Home formalism: {homes[lbl]}; on this encoding: {params['member_how'][lbl]}." for lbl in homes}
            out.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{cname}/{enc}",
                domain="3-SAT (direct encoding of 3-colouring)" if sat else "colouring (k=3)", framing=U.FRAMING[enc],
                prompt=prompt, answer_format=CC.SAT_FORMAT if sat else CC.COLOUR_K_FORMAT, task=task, ground_truth=gt,
                specs=specs, channel=ch, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
                source_hash=None if (cname == cell and enc == "G") else base_hash, pair_id=f"I-E4-{sid}", params=params,
                notes=NOTES[cname], roles=roles,
                cell_note=f"Cell {cname}, encoding {enc} ({U.FORMALISM[enc]}, {U.SURFACE[enc]}).",
                extra={"vertical_hypotheses": U.VERTICAL_HYPOTHESES},
            ))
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
        rng = rng_for(bseed, "I-E4-gen")
        g = U.draw_graph(rng, p["n"], int(rng.choice(p["m_choices"])))
        cell = classify(g, p)
        if cell is None:
            stats.reject("no cell signature")
            continue
        seen[cell] += 1
        if len(sets[cell]) >= per_cell:
            stats.reject(f"cell {cell} already full")
            continue
        items = build_set(cell, g, U.exam_names(g, rng), bseed, tier, p)
        problems = check_set(items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        sets[cell].append(items)
        stats.accepted += 1
    out = stats.to_json()
    out["signatures_seen_per_cell"] = seen
    return [it for c in SET_CELLS for s in sets[c] for it in s], out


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
    encs = sorted(by[main])
    designed = sorted(next(iter(by[main].values())).params["set_encodings"])
    if any(sorted(by[c]) != designed for c in want) or "G" not in encs:
        return [f"encodings differ between cells or G is missing: { {c: sorted(v) for c, v in by.items()} }"]
    canon: dict[str, dict[str, dict[str, Any]]] = {}
    for c in want:
        inst = {e: U.mapped_instance(it) for e, it in by[c].items()}
        U.ensure_same(inst, f"{c}: the instance", errs)
        truth_ = {e: it.ground_truth.get("colourable") for e, it in by[c].items()}
        U.ensure_same(truth_, f"{c}: colourability", errs)
        canon[c] = {}
        for e, it in by[c].items():
            task = load_task(it.instance)
            canon[c][e] = {lbl: U.canonical(r["answer"], task, it.params["structure"]) for lbl, r in it.predictions.items()}
        for lbl in canon[c]["G"]:
            vals = {e: canon[c][e].get(lbl) for e in encs}
            if vals["G"] is not None:
                U.ensure_same(vals, f"{c}: {lbl}'s canonical answer", errs)
    edges = {c: U.mapped_instance(by[c]["G"])[0] for c in want}
    base = {c: by[c]["G"] for c in want}
    gt = {c: base[c].ground_truth["colourable"] for c in want}
    P = canon
    valid = {c: {lbl: U.is_valid(v, load_task(base[c].instance).graph) for lbl, v in P[c]["G"].items()} for c in want}
    if main == "a1" and not (gt["a1"] and not valid["a1"]["FF-LIST (C1)"] and valid["a1"]["UC-DET (C2)"]
                             and valid["a1"]["DSATUR (C2)"]):
        errs.append("a1 signature does not hold")
    if main == "a2" and not (gt["a2"] and not valid["a2"]["FF-LIST (C1)"] and not valid["a2"]["UC-DET (C2)"]
                             and valid["a2"]["DSATUR (C2)"]):
        errs.append("a2 signature does not hold")
    if main == "b" and not (gt["b"] and all(valid["b"][lbl] for lbl in U.CONSTRUCTIVE)):
        errs.append("b: a constructive member fails")
    if main == "c":
        if gt["c"] or not gt["c-twin"]:
            errs.append("c must be uncolourable and c-twin colourable")
        last = frozenset(base["c-twin"].params["edge_removed"])
        if edges["c"] - edges["c-twin"] != {last} or not edges["c-twin"] <= edges["c"]:
            errs.append("c-twin is not c minus one edge")
        if frozenset(load_task(base["c"].instance).graph.edges[-1]) != last:
            errs.append("the removed edge is not c's last listed edge")
    return errs
