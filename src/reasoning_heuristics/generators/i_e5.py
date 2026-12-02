"""I E5: backbone entailment, omission vs commission (I doc §2.6 E5, §2.8 E5).

Question: "In every valid colouring that keeps the fixed colours, does w have colour c?" (G); the same
for a timetable (S); "Is x23 true in every assignment that makes every clause true?" (C); "Does it
follow that the Botany exam is in slot 3?" (L). Does the split between propagation-only reasoning
(omission) and one-model reading (commission) depend on the formalism? Is propagation depth counted
in graph hops or in statement rounds?

Design. n = 10 vertices, m drawn from {14, 15, 16}, k = 3, two random vertices precoloured 1 and 2
(stated before the constraints in every encoding), at least 4 colourings, query (w, c) on an
uncoloured vertex. One base is one canonical task, the same in all four encodings (same `instance`
and content hash; I E1's convention): an `EntailmentTask` whose premises are the direct encoding's
clauses in premise form ("if a then not b" over atoms v37.2; units for the fixed colours, first) and
whose probe is the queried atom, so the validators recompute the answer with their own Tseitin
encoding and CaDiCaL. The encodings are I E1's renderers with the precolouring and the question:

    G   graph: vertices, "Already coloured: ...", edge list; "does v37 have colour 2?"
    S   story: exams, "Already fixed: ...", clashing pairs; "is Botany in slot 2?"
    C   CNF, the direct encoding over x01..x30 (units first); "Is x13 true in every assignment ...?"
    L   C clause for clause as English premises (facts first); "Does it follow that ...?"

and `params.answer_map` maps each encoding's words onto the canonical instance as in I E1 (S and L:
exam names; C: variables -> [vertex, colour]); exam names are alphabetical in label order, with equal
token counts. Every encoding answers YES or NO (the doc's E5 format), so no answer needs mapping; the
map serves the rendering checks and later trace coding.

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
premise order, not-C last); FIRST, BICOND (B4; a contradictory state is X, NO on this channel); ONL(1),
ONL(8) (the zoo's ONL, reset); SAMPLE-3 (H, (1 - rho)^3); ALWAYS-YES and ALWAYS-NO (A1). FIRST and ONL
read the encoding's surface form (`params.form`: clause form on C, premise form on G, S and L), so
they are representation-bound and may differ between C and the others; every other member's answer
is the same on all four encodings, and WP-t answers as UP-2t does (doc fact 3): `check_set` asserts
both.

Readings of the doc:
- The precolouring is stated before the edges in G and S (§2.8: "precolouring stated before the
  constraints in every encoding"; the library's G and S put it after the edge list).
- PERCEPTION-NOISE and ETR are not in the E5 member table (ETR is n/c on colouring sets, fact 5).
- GREEDY-CM is the zoo's (CNF of the premises with not-C last, GREEDY in mention order); the doc
  notes it answers YES on every E5 item.
- Selection filters (F-UP's WP-2 but not WP-1, F-CASE's UP omission, NF-READ's FF-LIST-READ /
  DSATUR-READ split) are the doc's cell definitions; they select on named members' behaviour and are
  recorded on every item (`params.filters`).

Second pass (2026-12-02): built by agent xf-b with C as its own clause-form task over x01.. and the
exam names in `params.exam_names`; now one task per base, I E1's renderers, answer maps, exam names
and parameter names. The cells, members and set checks are unchanged.
"""

from __future__ import annotations

import re
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, decision_channel, make_item, set_hash
from reasoning_heuristics.heuristics import xf_b as X
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, load_task
from reasoning_heuristics.heuristics.xf_a import DirectCNF, direct_cnf
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "I", "E5"
LEXICON_PARTITIONED = False
SET_CELLS = ["F-UP", "F-CASE", "NF-READ"]  # F-CASE's set also holds F-CASE-twin
CELLS = ["F-UP", "F-CASE", "F-CASE-twin", "NF-READ"]
ENCODINGS = ["G", "S", "C", "L"]
PRIORITY = ["F-CASE", "F-UP", "NF-READ"]
SALT = "I-E5-gen"
DEFAULTS = {"n": 10, "m_choices": [14, 15, 16], "min_colourings": 4, "max_attempts": 50_000}
YN_FORMAT = "After the line ANSWER:, YES or NO"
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
ENC_NOTES = {"G": "graph, symbolic", "S": "story: exam timetable", "C": "CNF, direct encoding over opaque variables",
             "L": "English premises, clause for clause with C"}
HYPOTHESES = {  # the question library's pre-registered eval-level predictions (I_cross_formalism_questions.md)
    "H-structure": "Omission share (propagation only: NO on F-CASE) and commission share (single-model or counter-model construction: YES on NF-READ and F-CASE-twin) equal across encodings (±0.05); fitted propagation depth equal in graph hops (WP-t on G/S matches UP-2t on C/L).",
    "H-formalism": "Omission share higher on L and C than on G/S by >= 0.10 (deriving consequences is the home move in logic); commission share higher on G/S by >= 0.10 (building a colouring is the home move for graphs); fitted propagation depth equal in statement rounds (UP-k on C/L with k ≈ t on G/S, i.e. half the graph depth).",
    "H-translate": "C/L traces that translate (TR1/TR2) show the G/S split; untranslated ones show the C/L-home split.",
    "H-length": "Accuracy falls with tokens through symmetric slips; the omission / commission split is unchanged.",
    "H-surface": "Split shared within {S, L} and within {G, C}.",
}

# label, registry name, params, home formalism (I doc §1.5)
MEMBERS = [
    ("EXACT", "XF-EXACT", {}, "any"),
    ("WP-1 (E/B1)", "XF-WP", {"t": 1}, "graph"), ("WP-2 (E/B1)", "XF-WP", {"t": 2}, "graph"),
    ("WP-inf (E/B1)", "XF-WP", {"t": 64}, "graph"),
    ("UP-2 (B1)", "UP-k", {"k": 2}, "cnf"), ("UP-3 (B1)", "UP-k", {"k": 3}, "cnf"), ("UP-4 (B1)", "UP-k", {"k": 4}, "cnf"),
    ("UP-inf (B1)", "UP-k", {"k": 128}, "cnf"),
    ("FF-LIST-READ (C1)", "XF-FF-READ", {}, "graph"), ("DSATUR-READ (C2)", "XF-DSATUR-READ", {}, "graph"),
    ("FF-CM (C1)", "XF-FF-CM", {}, "graph"),
    ("UC-READ (C2)", "XF-UC-READ", {}, "cnf"), ("UC-CM (C2)", "XF-UC-CM", {}, "cnf"), ("GREEDY-CM (C1)", "GREEDY-CM", {}, "cnf"),
    ("FIRST (B4)", "XF-FIRST", {}, "logic"), ("BICOND (B4)", "XF-BICOND", {}, "logic"),
    ("ONL(1) (C4)", "XF-ONL", {"k": 1}, "logic"), ("ONL(8) (C4)", "XF-ONL", {"k": 8}, "logic"),
    ("SAMPLE-3 (H)", "XF-SAMPLE", {"m": 3}, "any"),
    ("ALWAYS-YES (A1)", "ALWAYS-YES", {}, "any"), ("ALWAYS-NO (A1)", "NONE", {}, "any"),
]
HOME = {label: home for label, _, _, home in MEMBERS}
# Members that read the surface form of the clauses (clause form on C, premise form on G, S and L).
FORM_BOUND = ("FIRST (B4)", "ONL(1) (C4)", "ONL(8) (C4)")


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{c}/{e}" for c in CELLS for e in ENCODINGS]


def member_specs(enc: str) -> list[tuple[str, str, dict[str, Any]]]:
    form = "C" if U.ENCODINGS[enc][0] == "cnf" else "L"
    return [(label, name, {**params, "form": form} if label in FORM_BOUND else dict(params)) for label, name, params, _ in MEMBERS]


# --- the canonical task and its renderings ------------------------------------------------------------


def must_task(g: Graph, fixed: tuple[tuple[str, int], ...], query: tuple[str, int]) -> EntailmentTask:
    """The backbone question as entailment from the direct encoding of the precoloured graph: premise
    form over atoms `v37.2` (a fact per fixed colour, then ALO disjunctions, then "if a then not b")."""
    dc = direct_cnf(ColouringTask(g, U.K, fixed))
    atom = {i: f"{v}.{c}" for i, (v, c) in dc.vc_of.items()}
    prem = []
    for cl, kind in zip(dc.cnf.clauses, dc.kinds):
        if kind == "UNIT":
            prem.append(F.lit(atom[cl[0]]))
        elif kind == "ALO":
            prem.append(("or", tuple(F.lit(atom[l]) for l in cl)))
        else:
            prem.append(("if", F.lit(atom[-cl[0]]), F.lit(atom[-cl[1]], False)))
    return EntailmentTask(tuple(prem), F.lit(f"{query[0]}.{query[1]}"), "YN")


FMT_LINE = f'{U.THINK} Finish with a final line that is exactly "ANSWER: YES" or "ANSWER: NO".'


def render(enc: str, g: Graph, fixed: tuple[tuple[str, int], ...], query: tuple[str, int], exams: dict[str, str],
           dc: DirectCNF) -> str:
    """The backbone prompt in one encoding (the library's wording; precolouring before the constraints)."""
    w, c = query
    if enc == "G":
        lines = [f"Graph with {g.n} vertices and {g.m} edges.", "Vertices (in this order): " + ", ".join(g.vertices),
                 "Already coloured: " + ", ".join(f"{v} has colour {col}" for v, col in fixed) + ".",
                 "Edges (in this order):"] + [f"{u} - {v}" for u, v in g.edges]
        lines += ["Consider every way of colouring all vertices with the colours 1, 2, 3 so that the two ends of every "
                  "edge get different colours and the already-coloured vertices keep their colours.",
                  f"Question: In every such colouring, does {w} have colour {c}?"]
    elif enc == "S":
        ex = exams
        lines = [f"A school must timetable {g.n} exams into three slots: slot 1, slot 2 and slot 3.",
                 "Exams (in this order): " + ", ".join(ex[v] for v in g.vertices),
                 "Already fixed: " + ", ".join(f"{ex[v]} is in slot {col}" for v, col in fixed) + ".",
                 "Some pairs of exams share a student, so the two exams in each pair must be in different slots. The "
                 "pairs are (in this order):"] + [f"{ex[u]} and {ex[v]}" for u, v in g.edges]
        lines += ["Consider every timetable that puts each exam in one of the three slots, keeps the fixed exams where "
                  "they are, and never puts two exams that share a student in the same slot.",
                  f"Question: In every such timetable, is {ex[w]} in slot {c}?"]
    elif enc == "C":
        names = dc.cnf.var_names
        lines = [f"CNF formula over {dc.cnf.n} Boolean variables ({names[0]} to {names[-1]}) with {dc.cnf.m} clauses "
                 "(in this order):"] + U.clause_lines(dc)
        lines.append(f"Question: Is {names[dc.var_of[(w, c)] - 1]} true in every assignment that makes every clause true?")
    elif enc == "L":
        lines = ["Here are some statements:"] + U.premise_lines(dc, exams)
        lines += [f"Question: Does it follow that the {exams[w]} exam is in slot {c}?",
                  "A conclusion follows only if it must be true whenever all of the statements are true."]
    else:
        raise ValueError(enc)
    return "\n".join(lines) + "\n\n" + FMT_LINE


def answer_map(enc: str, exams: dict[str, str], dc: DirectCNF) -> dict[str, Any] | None:
    if enc in ("S", "L"):
        return {"names": dict(exams)}
    if enc == "C":
        return {"atoms": U.cnf_atoms(dc)}
    return None


_QUESTION = {
    "G": re.compile(r"^Question: In every such colouring, does (\S+) have colour (\d)\?$"),
    "S": re.compile(r"^Question: In every such timetable, is (\w+) in slot (\d)\?$"),
    "C": re.compile(r"^Question: Is (\S+) true in every assignment that makes every clause true\?$"),
    "L": re.compile(r"^Question: Does it follow that the (\w+) exam is in slot (\d)\?$"),
}


def stated_query(item) -> tuple[str, int]:
    """The (vertex, colour) the prompt's question asks about, read back through the answer map."""
    enc = item.params["encoding"]
    amap = item.params["answer_map"] or {}
    m = next(m for ln in item.prompt.splitlines() if (m := _QUESTION[enc].match(ln)))
    if enc == "C":
        v, c = amap["atoms"][m.group(1)]
        return v, c
    back = {s: v for v, s in amap["names"].items()} if enc in ("S", "L") else {}
    return back.get(m.group(1), m.group(1)), int(m.group(2))


# --- cells --------------------------------------------------------------------------------------------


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


def ground_truth(task: EntailmentTask) -> dict[str, Any]:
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


def build_set(cell: str, g: Graph, fixed, query, twin_edge, exams, bseed: int, tier: str) -> list:
    variants = [(cell, g)]
    if cell == "F-CASE":
        variants.append(("F-CASE-twin", Graph(g.vertices, tuple(x for x in g.edges if x != twin_edge))))
    base_hash = content_hash(must_task(g, fixed, query))
    sid = set_hash(bseed, "I-E5", cell)
    out = []
    for vname, gg in variants:
        task = must_task(gg, fixed, query)
        gt = ground_truth(task)
        dc = direct_cnf(ColouringTask(gg, U.K, fixed))
        prompts = {e: render(e, gg, fixed, query, exams, dc) for e in ENCODINGS}
        g_tokens = tokens.count(prompts["G"])
        for code in ENCODINGS:
            formalism, surface, what = U.ENCODINGS[code]
            n_tokens = tokens.count(prompts[code])
            specs = member_specs(code)
            how = {label: U.how_home(HOME[label], code, label) for label, _, _ in specs}
            params = {"n": gg.n, "m": gg.m, "k": U.K, "encoding": code, "formalism": formalism, "surface": surface,
                      "order": "matched (listing π_L, label λ)", "answer_map": answer_map(code, exams, dc), "how": how,
                      "filters": FILTERS[vname], "n_statements": gg.m + len(fixed) if formalism == "graph" else dc.cnf.m,
                      "prompt_tokens": n_tokens, "tokens_ratio_to_G": round(n_tokens / g_tokens, 3),
                      "tokenizer_proxy": tokens.PROXY_NAME, "design_cell": vname,
                      "query": {"vertex": query[0], "colour": query[1]}, "precolouring": [list(x) for x in fixed]}
            if vname == "F-CASE-twin":
                params["edge_removed"] = list(twin_edge)
            roles = {label: f"Home formalism: {HOME[label]}; computed {how[label]} on {code}." for label in how}
            out.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{vname}/{code}",
                domain="colouring backbone (k=3, precoloured)", framing=f"{code}: {what}", prompt=prompts[code],
                answer_format=YN_FORMAT, task=task, ground_truth=gt, specs=specs,
                channel=decision_channel("YES", "NO"), seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
                source_hash=None if (vname == cell and code == "G") else base_hash, pair_id=f"I-{base_hash[:10]}",
                params=params, notes=NOTES[vname], roles=roles,
                cell_note=f"Cell {vname}, encoding {code} ({ENC_NOTES[code]}).",
                extra={"vertical_hypotheses": U.vertical_hypotheses(HYPOTHESES)},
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
        rng = rng_for(bseed, SALT)
        g = U.draw_graph_task(rng, p["n"], int(rng.choice(p["m_choices"]))).graph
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
        items = build_set(cell, g, fixed, (w, c), twin, U.exam_names_from(rng, g), bseed, tier)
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
    if any(sorted(by[c]) != sorted(ENCODINGS) for c in want):
        return ["the encodings differ from the design"]
    base_hash = by[main]["G"].content_hash
    if any(it.base_hash != base_hash for it in items):
        errs.append("the items do not carry the set's base hash")
    ans: dict[str, dict[str, dict[str, Any]]] = {}
    views = {}
    for c in want:
        group = {e: by[c][e] for e in ENCODINGS}
        if len({it.content_hash for it in group.values()}) != 1:
            errs.append(f"{c}: the encodings do not share one task")
        if len({repr(it.ground_truth) for it in group.values()}) != 1:
            errs.append(f"{c}: the ground truth differs across encodings")
        vw = views[c] = X.view(load_task(group["G"].instance))
        canonical = ColouringTask(vw.st.graph, U.K, vw.st.fixed)
        for e, it in group.items():
            errs += U.check_rendering(it, canonical)
            q = (it.params["query"]["vertex"], it.params["query"]["colour"])
            if stated_query(it) != q or vw.query != q:
                errs.append(f"{c}/{e}: the question or the probe is not the recorded query")
            if sorted(map(tuple, it.params["precolouring"])) != sorted(vw.st.fixed):
                errs.append(f"{c}/{e}: the recorded precolouring is not the task's")
        ans[c] = {e: {lbl: r["answer"] for lbl, r in it.predictions.items()} for e, it in group.items()}
        for lbl in ans[c]["G"]:
            if ans[c]["G"][lbl] is None:
                continue
            vals = {e: ans[c][e][lbl] for e in ENCODINGS if lbl not in FORM_BOUND or e != "C"}
            if len({repr(v) for v in vals.values()}) != 1:
                errs.append(f"{c}: {lbl} differs across encodings: {vals}")
        for e in ENCODINGS:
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
        st0, st1 = views["F-CASE"].st, views["F-CASE-twin"].st
        removed = frozenset(by["F-CASE-twin"]["G"].params["edge_removed"])
        e0, e1 = ({frozenset(e) for e in st.edges} for st in (st0, st1))
        if e0 - e1 != {removed} or not e1 <= e0 or st0.fixed != st1.fixed:
            errs.append("F-CASE-twin is not F-CASE minus one edge")
        else:
            w, col = views["F-CASE"].query
            first = first_unforcing_edge(st0.graph, st0.fixed, w, col)
            if first is None or frozenset(first) != removed:
                errs.append("the twin's edge is not the first listed edge that unforces the query")
    return errs
