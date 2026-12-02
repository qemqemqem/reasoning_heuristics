"""I E5: backbone entailment, omission vs commission (I doc §2.6 E5, §2.8 E5).

Question: "In every valid colouring that keeps the fixed colours, does w have colour c?" (G); the same
for a timetable (S); "Is x23 true in every assignment that makes every clause true?" (C); "Does it
follow that the Botany exam is in slot 3?" (L). Does the split between propagation-only reasoning
(omission) and one-model reading (commission) depend on the formalism? Is propagation depth counted
in graph hops or in statement rounds?

Design. n = 10 vertices, m drawn from {14, 15, 16}, k = 3, two random vertices precoloured 1 and 2
(stated before the constraints in every encoding), at least 4 colourings, query (w, c) on an
uncoloured vertex. Each item is an `EntailmentTask`: the direct encoding's clauses as premises
("if a then not b" over atoms v37.2 on G, S and L; clauses over x01..x30 on C) and the queried atom
as the probe, so the validators recompute the answer with their own Tseitin encoding and CaDiCaL.
Cells (the library's `find_e5_cells`):

| cell         | truth | definition                                                                       |
|--------------|-------|----------------------------------------------------------------------------------|
| F-UP         | YES   | forced and derived by unit propagation; WP-2 (two graph hops) derives it, WP-1 not |
| F-CASE       | YES   | forced, but unit propagation to a fixpoint does not derive it (case analysis)    |
| F-CASE-twin  | NO    | F-CASE minus the first listed edge whose removal unforces the query (c possible)  |
| NF-READ      | NO    | not forced, c possible; FF-LIST's colouring has w = c, DSATUR's does not          |

F-CASE and its twin are one set (8 items); F-UP and NF-READ one set each (4 items); `per_cell`
counts sets. Each base fills one cell: the needed cell met first in the order F-CASE, F-UP, NF-READ,
with the query drawn uniformly among that cell's candidates.

Members (I doc §2.6 E5 table and the library's `must_predictions`): EXACT; WP-1, WP-2, WP-inf (graph
singleton propagation); UP-2, UP-3, UP-4, UP-inf (the zoo's entailment UP-k on the premises);
FF-LIST-READ, DSATUR-READ, FF-CM (graph READ / counter-model); UC-READ, UC-CM, GREEDY-CM (the zoo's,
premise order, not-C last); FIRST, BICOND (B4, read on the surface form; a contradictory state is X,
NO on this channel); ONL(1), ONL(8) (the zoo's ONL, reset, on the surface form: representation-bound,
so they may differ between C and the premise form); SAMPLE-3 (H, (1 - rho)^3); ALWAYS-YES and
ALWAYS-NO (A1). `check_set` asserts that every member's answer is the same in all four encodings
except the form-bound FIRST and ONL, and that WP-t answers as UP-2t does (doc fact 3).

Readings of the doc:
- The precolouring is stated before the edges in G and S (§2.8: "precolouring stated before the
  constraints in every encoding"; the library's G and S put it after the edge list).
- PERCEPTION-NOISE and ETR are not in the E5 member table (ETR is n/c on colouring sets, fact 5).
- GREEDY-CM is the zoo's (CNF of the premises with not-C last, GREEDY in mention order); the doc
  notes it answers YES on every E5 item.
- Selection filters (F-UP's WP-2 but not WP-1, F-CASE's UP omission, NF-READ's FF-LIST-READ /
  DSATUR-READ split) are the doc's cell definitions; they select on named members' behaviour and are
  recorded on every item (`params.filters`).
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import xf_b_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, decision_channel, make_item, set_hash
from reasoning_heuristics.heuristics import xf_b as X
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "I", "E5"
LEXICON_PARTITIONED = False
SET_CELLS = ["F-UP", "F-CASE", "NF-READ"]  # F-CASE's set also holds F-CASE-twin
CELLS = ["F-UP", "F-CASE", "F-CASE-twin", "NF-READ"]
PRIORITY = ["F-CASE", "F-UP", "NF-READ"]
DEFAULTS = {"n": 10, "m_choices": [14, 15, 16], "encodings": list(U.ENCODINGS), "min_colourings": 4,
            "max_attempts": 50_000}
FILTERS = {
    "F-UP": [">= 4 colourings", "forced", "unit propagation to a fixpoint derives it", "WP-2 derives it, WP-1 does not"],
    "F-CASE": [">= 4 colourings", "forced", "unit propagation to a fixpoint does not derive it (selects on B1's omission)",
               "a twin exists: removing one edge unforces the query"],
    "F-CASE-twin": ["the F-CASE base minus the first listed edge whose removal unforces the query, query still possible"],
    "NF-READ": [">= 4 colourings", "not forced, query colour possible",
                "FF-LIST-READ's colouring has the query, DSATUR-READ's does not (selects on their answers)"],
}
NOTES = {
    "F-UP": "Forced and derivable by propagation: WP-2 (two graph hops) = UP-4 derive it; WP-1 = UP-2 do not.",
    "F-CASE": "Forced only by case analysis: unit propagation to a fixpoint (= WP to a fixpoint) does not derive it "
              "(B1 omission).",
    "F-CASE-twin": "Twin of F-CASE with one edge removed: the query is no longer forced (the truth flips, the encodings "
                   "stay fixed).",
    "NF-READ": "Not forced; the first-fit colouring has the query true (single-model commission), DSATUR's does not.",
}


def cells(params: dict[str, Any]) -> list[str]:
    encs = params.get("encodings", DEFAULTS["encodings"])
    return [f"{c}/{e}" for c in CELLS for e in encs]


def candidates(g: Graph, fixed: tuple[tuple[str, int], ...], p: dict[str, Any]) -> dict[str, list] | None:
    """Queries per cell on one precoloured base: {cell: [(w, c, twin edge or None), ...]}."""
    st = X.struct_of_graph(g, fixed)
    sols = X.colourings(st)
    if len(sols) < p["min_colourings"]:
        return None
    enc = X.Encoded(st)
    up, ok = X.unit_propagate_seq(enc.clauses, {})
    if not ok:
        raise AssertionError("unit propagation refutes a colourable instance")
    dom1, _ = X.wp_domains(st, 1)
    dom2, _ = X.wp_domains(st, 2)
    ct = ColouringTask(st.graph, U.K, st.fixed)
    ff = run("coloring", "FF", ct, {"order": "LIST", "k": U.K, "mode": "INFEAS"}).answer
    ds = run("coloring", "DSATUR", ct, {"k": U.K, "mode": "INFEAS"}).answer
    out: dict[str, list] = {c: [] for c in SET_CELLS}
    fixed_v = dict(fixed)
    for w in g.vertices:
        if w in fixed_v:
            continue
        vals = {s[w] for s in sols}
        for c in range(1, U.K + 1):
            forced = vals == {c}
            derived = up.get(enc.var_of[(w, c)]) is True
            if forced and derived and dom1[w] != {c} and dom2[w] == {c}:
                out["F-UP"].append((w, c, None))
            elif forced and not derived:
                twin = first_unforcing_edge(g, fixed, w, c)
                if twin is not None:
                    out["F-CASE"].append((w, c, twin))
            elif not forced and c in vals and ff[w] == c and ds[w] != c:
                out["NF-READ"].append((w, c, None))
    return out


def first_unforcing_edge(g: Graph, fixed, w: str, c: int) -> tuple[str, str] | None:
    """The first listed edge whose removal leaves the query possible but no longer forced."""
    for e in g.edges:
        tw = Graph(g.vertices, tuple(x for x in g.edges if x != e))
        vals = {s[w] for s in X.colourings(X.struct_of_graph(tw, fixed))}
        if vals and vals != {c} and c in vals:
            return e
    return None


def ground_truth(task) -> dict[str, Any]:
    """The answer by a SAT solver (premises plus the negated probe) and the model counts by
    enumerating colourings, asserted equal."""
    vw = X.view(task)
    w, c = vw.query
    q = vw.var_of[(w, c)]
    follows = X.solve_clauses(vw.clauses, [-q]) is None
    sols = X.colourings(vw.st)
    if not sols or X.solve_clauses(vw.clauses) is None:
        raise AssertionError("inconsistent premises")
    if follows != all(s[w] == c for s in sols):
        raise AssertionError("SAT solver and enumeration disagree on the backbone answer")
    share = sum(1 for s in sols if s[w] == c) / len(sols)
    return {"answer": "YES" if follows else "NO", "follows": follows, "countermodels": sum(1 for s in sols if s[w] != c),
            "n_models": len(sols), "share_of_models_with_query": round(share, 4)}


def build_set(cell: str, g: Graph, fixed, query, twin_edge, exam, bseed: int, tier: str, p: dict[str, Any]) -> list:
    encs = p["encodings"]
    variants = [(cell, g)]
    if cell == "F-CASE":
        variants.append(("F-CASE-twin", Graph(g.vertices, tuple(x for x in g.edges if x != twin_edge))))
    base_hash = content_hash(U.must_task("G", g, fixed, query))
    sid = set_hash(bseed, "I-E5", cell)
    out = []
    for cname, gg in variants:
        for enc in encs:
            task = U.must_task(enc, gg, fixed, query)
            prompt = U.render_must(enc, task, exam)
            gt = ground_truth(task)
            homes = dict(U.MUST_HOME)
            extra = {"design_cell": cname, "set_encodings": list(encs), "filters": FILTERS[cname], "exam_names": exam, "order": "matched (pi_L, lambda)",
                     "query": {"vertex": query[0], "colour": query[1]}, "precolouring": [list(x) for x in fixed]}
            if cname == "F-CASE-twin":
                extra["edge_removed"] = list(twin_edge)
            params = U.item_params(enc, task, prompt, gg, exam, homes, extra)
            roles = {lbl: f"Home formalism: {homes[lbl]}; on this encoding: {params['member_how'][lbl]}." for lbl in homes}
            out.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{cname}/{enc}",
                domain="colouring backbone (k=3, precoloured)", framing=U.FRAMING[enc], prompt=prompt,
                answer_format=U.YN_FORMAT, task=task, ground_truth=gt, specs=U.must_members(),
                channel=decision_channel("YES", "NO"), seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
                source_hash=None if (cname == cell and enc == "G") else base_hash, pair_id=f"I-E5-{sid}", params=params,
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
    attempt = 0
    while any(len(sets[c]) < per_cell for c in SET_CELLS):
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        CC.guard(attempt, p, stats, "I-E5")
        rng = rng_for(bseed, "I-E5-gen")
        g = U.draw_graph(rng, p["n"], int(rng.choice(p["m_choices"])))
        a, b = (g.vertices[int(i)] for i in rng.choice(g.n, size=2, replace=False))
        fixed = tuple(sorted(((a, 1), (b, 2)), key=lambda vc: g.position[vc[0]]))
        cand = candidates(g, fixed, p)
        if cand is None:
            stats.reject("fewer than 4 colourings")
            continue
        cell = next((c for c in PRIORITY if cand[c] and len(sets[c]) < per_cell), None)
        if cell is None:
            stats.reject("no needed cell has a query")
            continue
        w, c, twin = cand[cell][int(rng.integers(len(cand[cell])))]
        items = build_set(cell, g, fixed, (w, c), twin, U.exam_names(g, rng), bseed, tier, p)
        problems = check_set(items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        sets[cell].append(items)
        stats.accepted += 1
    return [it for c in SET_CELLS for s in sets[c] for it in s], stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by: dict[str, dict[str, Any]] = {}
    for it in items:
        c, enc = it.cell.split("/")
        by.setdefault(c, {})[enc] = it
    main = "F-CASE" if "F-CASE" in by else next(iter(by))
    want = [main] + (["F-CASE-twin"] if main == "F-CASE" else [])
    if sorted(by) != sorted(want):
        return [f"set has cells {sorted(by)}, design {want}"]
    encs = sorted(by[main])
    designed = sorted(next(iter(by[main].values())).params["set_encodings"])
    if any(sorted(by[c]) != designed for c in want) or "G" not in encs:
        return ["encodings differ between cells or G is missing"]
    ans: dict[str, dict[str, dict[str, Any]]] = {}
    for c in want:
        U.ensure_same({e: U.mapped_instance(it) for e, it in by[c].items()}, f"{c}: the instance", errs)
        U.ensure_same({e: (it.params["query"]["vertex"], it.params["query"]["colour"]) for e, it in by[c].items()},
                      f"{c}: the query", errs)
        U.ensure_same({e: it.ground_truth["answer"] for e, it in by[c].items()}, f"{c}: the answer", errs)
        for e, it in by[c].items():  # the query atom names the queried (vertex, colour) on every surface
            vw = X.view(load_task(it.instance))
            w, col = vw.query
            if (it.params["structure"][w], col) != (it.params["query"]["vertex"], it.params["query"]["colour"]):
                errs.append(f"{c}/{e}: the probe is not the recorded query")
        ans[c] = {e: {lbl: r["answer"] for lbl, r in it.predictions.items()} for e, it in by[c].items()}
        for lbl in ans[c]["G"]:
            if ans[c]["G"][lbl] is None:
                continue
            vals = {e: ans[c][e][lbl] for e in encs if lbl not in U.FORM_BOUND or e != "C"}
            U.ensure_same(vals, f"{c}: {lbl}", errs)
        for e in encs:
            a = ans[c][e]
            for t, k in ((1, 2), (2, 4), ("inf", "inf")):
                if a[f"WP-{t} (E/B1)"] != a[f"UP-{k} (B1)"]:
                    errs.append(f"{c}/{e}: WP-{t} and UP-{k} differ (doc fact 3)")
        if c != "F-CASE-twin" and by[c]["G"].ground_truth["n_models"] < 4:
            errs.append(f"{c}: fewer than 4 colourings")
    a = {c: ans[c]["G"] for c in want}
    truth_ = {c: by[c]["G"].ground_truth["answer"] for c in want}
    if main == "F-UP" and not (truth_["F-UP"] == "YES" and a["F-UP"]["WP-2 (E/B1)"] == "YES"
                               and a["F-UP"]["WP-1 (E/B1)"] == "NO" and a["F-UP"]["UP-inf (B1)"] == "YES"):
        errs.append("F-UP signature does not hold")
    if main == "NF-READ" and not (truth_["NF-READ"] == "NO" and by["NF-READ"]["G"].ground_truth["share_of_models_with_query"] > 0
                                  and a["NF-READ"]["FF-LIST-READ (C1)"] == "YES" and a["NF-READ"]["DSATUR-READ (C2)"] == "NO"):
        errs.append("NF-READ signature does not hold")
    if main == "F-CASE":
        if not (truth_["F-CASE"] == "YES" and a["F-CASE"]["UP-inf (B1)"] == "NO"):
            errs.append("F-CASE signature does not hold")
        if truth_["F-CASE-twin"] != "NO" or by["F-CASE-twin"]["G"].ground_truth["share_of_models_with_query"] == 0:
            errs.append("F-CASE-twin: the query must be possible but not forced")
        e0, e1 = (U.mapped_instance(by[c]["G"]) for c in want)
        removed = frozenset(by["F-CASE-twin"]["G"].params["edge_removed"])
        if e0[0] - e1[0] != {removed} or not e1[0] <= e0[0] or e0[1] != e1[1]:
            errs.append("F-CASE-twin is not F-CASE minus one edge")
        else:
            g = X.view(load_task(by["F-CASE"]["G"].instance)).st
            q = by["F-CASE"]["G"].params["query"]
            first = first_unforcing_edge(g.graph, g.fixed, q["vertex"], q["colour"])
            if first is None or frozenset(first) != removed:
                errs.append("the twin's edge is not the first listed edge that unforces the query")
    return errs
