"""Shared pieces of the I-vertical generators E4, E5 and E6 (agent tag xf-b; the I vertical has no
`i_common.py` yet, and the agents building E1-E3 and E7-E8 work beside this one, so a later pass
consolidates the duplicates).

One canonical instance, several formalisms (I doc §1.2):

    G  graph, symbolic: vertices v10-v99, edge list, "colour with 1, 2, 3"
    S  story: exam timetabling, three slots, clashing pairs (exam names, single words)
    C  CNF in the direct encoding over opaque variables x01..x3n
    L  English premises, clause for clause with C (exam / slot atoms)

Orders are matched (§1.4): listing order = first-mention order of C and L; label order λ = numeric
label order on G = variable-index order on C = alphabetical order of the exam names (names are
assigned so that this holds); λ is drawn independently of the listing order; edges and their
conflict clauses come in the same order. The crossed-order variants (E6) list the vertices of C and
L in another order π′.

Task types, chosen so the existing scorer and validators read every item:
- G, S and L items of a find / decide question are `ColouringTask`s (G with its v-labels, S and L
  with the exam names as vertex names): their answers are colourings, read as partitions. The
  CNF-home and logic-home members are computed on the direct encoding of that graph in the
  encoding's orders (native on L, which states those clauses; transported on G and S).
- C items are `SatTask`s over x01..x3n: their answers are assignments. The graph-home members are
  computed on the graph the clauses encode and mapped back.
- Backbone questions (E5) are `EntailmentTask`s in every encoding: the premises are the direct
  encoding's clauses, as "if a then not b" conditionals over atoms `v37.2` on G, S and L (the
  premise form L states) and as clauses over x01..x3n on C; the probe is the queried atom. The
  validators recompute the answer with their own Tseitin encoding and CaDiCaL.

Deviations from the I doc's wording, made so the existing scorer parses every answer:
- C asks for one `<variable>=T` / `<variable>=F` per variable (the repo's SAT answer line), not the
  list of true variables (the doc's §2.5a: "C requests the set of true variables").
- L's find / decide question asks for ANSWER: IMPOSSIBLE when the statements cannot all be true
  (the library wrote NO), and S and L ask for `<exam>: <slot>` lines read as `vertex: colour`.
So C's answer space is assignments (labelled colourings), while G, S and L are read as partitions
(colour names free): a colour-renamed copy of a member's colouring is that member's answer on G, S
and L and an unlisted valid answer on C. The doc's P3 canonical space (partitions everywhere) needs
a C parser that decodes assignments; `canonical()` below is that decoding, used by the set checks.
"""

from __future__ import annotations

import itertools
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.heuristics import xf_b as X
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph, label_key
from reasoning_heuristics.problems.entailment import formula as F

K = 3
ENCODINGS = ("G", "S", "C", "L")
FORMALISM = {"G": "graph", "S": "graph", "C": "cnf", "L": "logic", "C-XORD": "cnf", "L-XORD": "logic"}
SURFACE = {"G": "symbolic", "S": "English", "C": "symbolic", "L": "English", "C-XORD": "symbolic", "L-XORD": "English"}
FRAMING = {"G": "textbook graph", "S": "story: exam timetable", "C": "CNF (direct encoding)",
           "L": "logic: English premises (exam / slot atoms)", "C-XORD": "CNF (direct encoding), crossed vertex order",
           "L-XORD": "logic: English premises, crossed vertex order"}
EXAM_POOL = ["Algebra", "Botany", "Ceramics", "Dance", "Ecology", "Finance", "Geology", "Harmony", "Italian", "Journalism",
             "Kinetics", "Latin", "Mechanics", "Nutrition", "Optics", "Poetry", "Quilting", "Rhetoric", "Statistics",
             "Tectonics", "Urdu", "Virology", "Welding", "Zoology"]
THINK = "Think it through as carefully as you need."
YN_FORMAT = "After the line ANSWER:, YES or NO"

# The I doc's hypotheses (§0.3), quoted on every item so a reader of one item sees what it is for.
VERTICAL_HYPOTHESES = {
    "H-structure": "pi_{h,e} = pi_h for every member and encoding: the mix follows the canonical instance.",
    "H-formalism": "pi_{h,e} depends on the input formalism: members gain weight in their home formalism; no translation.",
    "H-translate": "the model re-encodes the input into a working representation (graph, for colouring bases) with "
                   "probability tau_e, then uses that representation's mix.",
    "H-length": "encodings differ in accuracy only because longer inputs are executed less reliably; pi is invariant.",
    "H-surface": "pi depends on natural language vs symbols, not on the formalism.",
}


# --- instances ----------------------------------------------------------------------------------------


def draw_graph(rng, n: int, m: int) -> Graph:
    """G(n, m) with two-digit labels v10-v99 in a random listing order (λ decorrelated from π_L) and
    the edge list in lexicographic order of listing positions (the library's convention)."""
    labels = CC.labels_for(n, "v", rng)
    listing = [labels[int(i)] for i in rng.permutation(n)]
    return G.random_gnm(listing, m, rng)


def exam_names(g: Graph, rng) -> dict[str, str]:
    """Exam names whose alphabetical order is the label order λ (matched orders, §1.4)."""
    if g.n > len(EXAM_POOL):
        raise ValueError(f"{g.n} vertices, but only {len(EXAM_POOL)} exam names")
    pool = sorted(str(x) for x in rng.choice(EXAM_POOL, size=g.n, replace=False))
    return {v: pool[r] for r, v in enumerate(g.label_order())}


def relist(g: Graph, order: list[str]) -> Graph:
    """The same graph listed in `order`, edges re-sorted lexicographically in the new positions
    (the crossed-order encodings' conflict blocks, as the library builds them)."""
    pos = {v: i for i, v in enumerate(order)}
    edges = sorted((tuple(sorted(e, key=pos.__getitem__)) for e in g.edges), key=lambda e: (pos[e[0]], pos[e[1]]))
    return Graph(tuple(order), tuple(edges))


def find_task(enc: str, g: Graph, exam: dict[str, str], answer_order: list[str] | None = None) -> Any:
    """The task of a find / decide item. `g` carries the encoding's listing and edge order (π′ for
    the crossed encodings); `answer_order` (G labels) defaults to that listing."""
    order = answer_order or list(g.vertices)
    if enc == "G":
        return ColouringTask(g, K, (), tuple(order))
    if enc in ("S", "L", "L-XORD"):
        return ColouringTask(g.renamed(exam), K, (), tuple(exam[v] for v in order))
    if enc in ("C", "C-XORD"):
        e = X.Encoded(X.struct_of_graph(g))
        return SatTask(e.cnf, (), e.names)
    raise ValueError(enc)


def must_task(enc: str, g: Graph, fixed: tuple[tuple[str, int], ...], query: tuple[str, int]) -> EntailmentTask:
    """The backbone question as entailment from the direct encoding: premise form over atoms
    `v37.2` (G, S, L) or clause form over x01.. (C)."""
    e = X.Encoded(X.struct_of_graph(g, fixed))
    clausal = enc == "C"

    def atom(i: int) -> str:
        v, c = e.vc_of[i]
        return e.names[i - 1] if clausal else f"{v}.{c}"

    prem = []
    for cl, kind in zip(e.clauses, e.kinds):
        if kind == "UNIT":
            prem.append(F.lit(atom(cl[0])))
        elif kind == "ALO":
            prem.append(("or", tuple(F.lit(atom(l)) for l in cl)))
        elif clausal:
            prem.append(("or", (F.lit(atom(-cl[0]), False), F.lit(atom(-cl[1]), False))))
        else:
            prem.append(("if", F.lit(atom(-cl[0])), F.lit(atom(-cl[1]), False)))
    return EntailmentTask(tuple(prem), F.lit(atom(e.var_of[query])), "YN")


# --- renderers (the library's wording, cf_core.render_*; answer lines as the repo's scorer reads them) ---


def _slot_line(order: list[str], what: str) -> str:
    return f"one line `<{what[0]}>: <{what[1]}>` per {what[0]}, in this order: " + ", ".join(order) + "."


def render_find(enc: str, task: Any) -> str:
    """Find / decide prompt: a witness or IMPOSSIBLE (UNSAT on C)."""
    if enc == "G":
        g = task.graph
        lines = [f"Graph with {g.n} vertices and {g.m} edges.", "Vertices (in this order): " + ", ".join(g.vertices),
                 "Edges (in this order):"] + [f"{u} - {v}" for u, v in g.edges]
        lines.append("Colour every vertex with one of the colours 1, 2, 3 so that the two ends of every edge get "
                     "different colours.")
        fmt = (f'{THINK} If no such colouring exists, finish with the line "ANSWER: IMPOSSIBLE". Otherwise finish with the '
               'line "ANSWER:" followed by ' + _slot_line(list(task.answer_order), ("vertex", "colour")))
        return "\n".join(lines) + "\n\n" + fmt
    if enc == "S":
        g = task.graph
        lines = [f"A school must timetable {g.n} exams into three slots: slot 1, slot 2 and slot 3.",
                 "Exams (in this order): " + ", ".join(g.vertices),
                 "Some pairs of exams share a student, so the two exams in each pair must be in different slots. The "
                 "pairs are (in this order):"] + [f"{u} and {v}" for u, v in g.edges]
        lines.append("Put every exam in one of the three slots so that no student has two exams in the same slot.")
        fmt = (f'{THINK} If no such timetable exists, finish with the line "ANSWER: IMPOSSIBLE". Otherwise finish with the '
               'line "ANSWER:" followed by ' + _slot_line(list(task.answer_order), ("exam", "slot")))
        return "\n".join(lines) + "\n\n" + fmt
    if enc in ("C", "C-XORD"):
        cnf = task.cnf
        lines = [f"CNF formula over {cnf.n} Boolean variables ({cnf.var_names[0]} to {cnf.var_names[-1]}) with {cnf.m} "
                 "clauses (in this order):"]
        lines += ["(" + " ∨ ".join(("¬" if l < 0 else "") + cnf.name(l) for l in c) + ")" for c in cnf.clauses]
        lines.append("Find an assignment of true/false to the variables that makes every clause true.")
        fmt = (f'{THINK} If no such assignment exists, finish with the line "ANSWER: UNSAT". Otherwise finish with the line '
               '"ANSWER:" followed by one `<variable>=T` or `<variable>=F` per variable, comma-separated, in this order: '
               + ", ".join(task.answer_order) + ".")
        return "\n".join(lines) + "\n\n" + fmt
    if enc in ("L", "L-XORD"):
        vw = X.view(task)
        lines = ["Here are some statements:"] + _statements_L(vw, lambda v: v)
        lines.append("Question: Can all of these statements be true at the same time? If they can, describe a situation "
                     "in which they are all true.")
        fmt = (f'{THINK} If they cannot all be true, finish with the line "ANSWER: IMPOSSIBLE". Otherwise finish with the '
               'line "ANSWER:" followed by ' + _slot_line(list(task.answer_order), ("exam", "slot")))
        return "\n".join(lines) + "\n\n" + fmt
    raise ValueError(enc)


def _statements_L(vw: X.View, name) -> list[str]:
    """The clause list in English (library wording): facts, 'slot 1, slot 2 or slot 3', and
    'if A in slot c then B not in slot c' with the earlier-mentioned atom as antecedent."""
    out = []
    for i, c in enumerate(vw.clauses, 1):
        vcs = [vw.vc[vw.names[abs(l) - 1]] for l in c]
        if len(c) == 1:
            v, col = vcs[0]
            s = f"the {name(v)} exam is in slot {col}"
        elif all(l > 0 for l in c):
            v = vcs[0][0]
            s = f"the {name(v)} exam is in slot " + ", slot ".join(str(col) for _, col in vcs[:-1]) + f" or slot {vcs[-1][1]}"
        else:
            (v1, c1), (v2, c2) = vcs
            s = f"if the {name(v1)} exam is in slot {c1}, then the {name(v2)} exam is not in slot {c2}"
        out.append(f"{i}. {s[0].upper()}{s[1:]}.")
    return out


def render_must(enc: str, task: EntailmentTask, exam: dict[str, str]) -> str:
    """Backbone question: does the query hold in every colouring that keeps the fixed colours?"""
    vw = X.view(task)
    st = vw.st
    w, c = vw.query
    fmt = f'{THINK} Finish with a final line that is exactly "ANSWER: YES" or "ANSWER: NO".'
    if enc in ("G", "S"):
        name = (lambda v: v) if enc == "G" else exam.__getitem__
        g = st.graph
        if enc == "G":
            lines = [f"Graph with {g.n} vertices and {g.m} edges.", "Vertices (in this order): " + ", ".join(g.vertices),
                     "Already coloured: " + ", ".join(f"{v} has colour {col}" for v, col in st.fixed) + ".",
                     "Edges (in this order):"] + [f"{u} - {v}" for u, v in g.edges]
            lines += ["Consider every way of colouring all vertices with the colours 1, 2, 3 so that the two ends of every "
                      "edge get different colours and the already-coloured vertices keep their colours.",
                      f"Question: In every such colouring, does {w} have colour {c}?"]
        else:
            lines = [f"A school must timetable {g.n} exams into three slots: slot 1, slot 2 and slot 3.",
                     "Exams (in this order): " + ", ".join(name(v) for v in g.vertices),
                     "Already fixed: " + ", ".join(f"{name(v)} is in slot {col}" for v, col in st.fixed) + ".",
                     "Some pairs of exams share a student, so the two exams in each pair must be in different slots. The "
                     "pairs are (in this order):"] + [f"{name(u)} and {name(v)}" for u, v in g.edges]
            lines += ["Consider every timetable that puts each exam in one of the three slots, keeps the fixed exams where "
                      "they are, and never puts two exams that share a student in the same slot.",
                      f"Question: In every such timetable, is {name(w)} in slot {c}?"]
        return "\n".join(lines) + "\n\n" + fmt
    if enc == "C":
        names = vw.names
        lines = [f"CNF formula over {len(names)} Boolean variables ({min(names)} to {max(names)}) with {len(vw.clauses)} "
                 "clauses (in this order):"]
        lines += ["(" + " ∨ ".join(("¬" if l < 0 else "") + names[abs(l) - 1] for l in cl) + ")" for cl in vw.clauses]
        lines.append(f"Question: Is {task.probe[1]} true in every assignment that makes every clause true?")
        return "\n".join(lines) + "\n\n" + fmt
    if enc == "L":
        lines = ["Here are some statements:"] + _statements_L(vw, exam.__getitem__)
        lines += [f"Question: Does it follow that the {exam[w]} exam is in slot {c}?",
                  "A conclusion follows only if it must be true whenever all of the statements are true."]
        return "\n".join(lines) + "\n\n" + fmt
    raise ValueError(enc)


# --- members ------------------------------------------------------------------------------------------

# label -> (home formalism, colouring-domain spec, sat-domain spec)
_FIND = [
    ("FF-LIST (C1)", "graph", ("FF", {"order": "LIST", "k": K, "mode": "ABORT"})),
    ("FF-LIST-INFEAS (C1)", "graph", ("FF", {"order": "LIST", "k": K, "mode": "INFEAS"})),
    ("FF-LABEL (C1)", "graph", ("FF", {"order": "LABEL", "k": K, "mode": "ABORT"})),
    ("LF (C1)", "graph", ("LF", {"k": K, "mode": "ABORT"})),
    ("DSATUR (C2)", "graph", ("DSATUR", {"k": K, "mode": "ABORT"})),
    ("DPLL-LIST (D)", "graph", ("SEARCH", {"order": "LIST"})),
    ("DPLL-DSATUR (D)", "graph", ("SEARCH", {"order": "DSATUR"})),
    ("DROP-LAST-1 (B1)", "graph", ("DROP-LAST", {"q": 1, "k": K})),
    ("UC-DET (C2)", "cnf", ("UC", {})),
    ("UC-DET-INDEX (C2)", "cnf", ("XF-UC", {"free": "INDEX"})),
    ("GUC-DET (C2)", "cnf", ("GUC", {})),
    ("POLARITY (C0)", "cnf", ("XF-POLARITY", {})),
    ("GREEDY-MENTION (C1)", "cnf", ("GREEDY", {"order": "MENTION", "mode": "ABORT"})),
    ("DPLL-MENTION (D)", "cnf", ("SEARCH", {"order": "MENTION", "value": "TRUE"})),
    ("DPLL-INDEX (D)", "cnf", ("SEARCH", {"order": "INDEX", "value": "TRUE"})),
    ("DPLL-OCC (D)", "cnf", ("XF-DPLL-OCC", {})),
    ("FIRST (B4)", "logic", ("XF-FIRST", {})),
    ("BICOND (B4)", "logic", ("XF-BICOND", {})),
    ("ONL(1) (C4)", "logic", ("XF-ONL", {"k": 1})),
    ("ONL(64) (C4)", "logic", ("XF-ONL", {"k": 64})),
]
CONSTANT = {"coloring": [("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM", {}), ("ALWAYS-NO (A1)", "ALWAYS-IMPOSSIBLE", {})],
            "sat": [("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM", {}), ("ALWAYS-NO (A1)", "ALWAYS-UNSAT", {})]}
PN_LABEL = "PERCEPTION-NOISE (3% per statement)"
HOME = {label: home for label, home, _ in _FIND} | {"EXACT": "any", "RANDOM (H)": "any", "ALWAYS-NO (A1)": "any",
                                                    PN_LABEL: "any"}
# The LIST, LABEL and collapse families (§1.6): answer-identical wherever they succeed / on every colourable item.
LIST_FAMILY = ["FF-LIST (C1)", "UC-DET (C2)", "DPLL-LIST (D)", "DPLL-MENTION (D)"]
LABEL_FAMILY = ["FF-LABEL (C1)", "UC-DET-INDEX (C2)", "DPLL-INDEX (D)"]
COLLAPSE = ["POLARITY (C0)", "GREEDY-MENTION (C1)", "FIRST (B4)", "BICOND (B4)", "ONL(1) (C4)", "ONL(64) (C4)"]
CONSTRUCTIVE = ["FF-LIST (C1)", "FF-LABEL (C1)", "LF (C1)", "DSATUR (C2)", "UC-DET (C2)", "UC-DET-INDEX (C2)", "GUC-DET (C2)"]


def find_members(domain: str, perception_noise: str | None = None) -> list:
    """Every find / decide member, native or transported for the item's task type. `perception_noise`
    ("edges" or "clauses") adds the statement-drop nuisance member (modelled on uncolourable items)."""
    out = []
    for label, home, (name, params) in _FIND:
        if domain == "coloring":
            out.append((label, f"VIA-CNF:{name}" if home == "cnf" else name, params))
        else:
            out.append((label, f"VIA-GRAPH:{name}" if home == "graph" else name, params))
    out += CONSTANT[domain]
    if perception_noise:
        out.append((PN_LABEL, "XF-PERCEPTION-NOISE", {"p": 0.03, "runs": 1000, "seed": 0, "statements": perception_noise}))
    return out


MUST_MEMBERS = [
    ("EXACT", "XF-EXACT", {}, "any"),
    ("WP-1 (E/B1)", "XF-WP", {"t": 1}, "graph"), ("WP-2 (E/B1)", "XF-WP", {"t": 2}, "graph"),
    ("WP-inf (E/B1)", "XF-WP", {"t": 64}, "graph"),
    ("UP-2 (B1)", "UP-k", {"k": 2}, "cnf"), ("UP-3 (B1)", "UP-k", {"k": 3}, "cnf"), ("UP-4 (B1)", "UP-k", {"k": 4}, "cnf"),
    ("UP-inf (B1)", "UP-k", {"k": 128}, "cnf"),
    ("FF-LIST-READ (C1)", "XF-FF-READ", {}, "graph"), ("DSATUR-READ (C2)", "XF-DSATUR-READ", {}, "graph"),
    ("FF-CM (C1)", "XF-FF-CM", {}, "graph"),
    ("UC-READ (C2)", "XF-UC-READ", {}, "cnf"), ("UC-CM (C2)", "XF-UC-CM", {}, "cnf"), ("GREEDY-CM (C1)", "GREEDY-CM", {}, "cnf"),
    ("FIRST (B4)", "XF-FIRST", {}, "logic"), ("BICOND (B4)", "XF-BICOND", {}, "logic"),
    ("ONL(1) (C4)", "ONL", {"k": 1}, "logic"), ("ONL(8) (C4)", "ONL", {"k": 8}, "logic"),
    ("SAMPLE-3 (H)", "XF-SAMPLE", {"m": 3}, "any"),
    ("ALWAYS-YES (A1)", "ALWAYS-YES", {}, "any"), ("ALWAYS-NO (A1)", "NONE", {}, "any"),
]
MUST_HOME = {label: home for label, _, _, home in MUST_MEMBERS}
# Members whose prediction depends on the surface form (premise form on G, S, L; clause form on C).
FORM_BOUND = ["FIRST (B4)", "ONL(1) (C4)", "ONL(8) (C4)"]


def must_members() -> list:
    return [(label, name, params) for label, name, params, _ in MUST_MEMBERS]


def how(home: str, enc: str, label: str = "") -> str:
    """Native or transported (I doc §1.5)."""
    f = FORMALISM[enc]
    if home == "any" or home == f:
        return "native"
    if home == "cnf" and f == "logic":
        return "native (L states the clauses in English)"
    if home == "logic" and f == "cnf":
        return "transported via L (clauses have no direction)" if label.startswith("BICOND") else "native (clause form)"
    return {"graph": "transported via the graph", "cnf": "transported via the direct CNF", "logic": "transported via L"}[home]


# --- canonical answers (the doc's P3 space: partitions of the base vertices) ----------------------------


def structure_map(enc: str, task: Any, base: Graph, exam: dict[str, str]) -> dict[str, Any]:
    """Each surface name -> its base vertex (G label); on C each variable -> [base vertex, colour]."""
    lam = base.label_order()
    if isinstance(task, SatTask):
        vw = X.view(task)
        # decoded vertices are named w01.. in label order, which is the base graph's label order
        w_to_base = dict(zip(vw.st.lam, lam))
        return {name: [w_to_base[v], c] for name, (v, c) in vw.vc.items()}
    if isinstance(task, EntailmentTask):
        vw = X.view(task)
        return dict(zip(vw.st.lam, lam))  # atoms v37.2 keep the G labels; x-atoms give w01.. in label order
    if enc == "G":
        return {v: v for v in base.vertices}
    return {exam[v]: v for v in base.vertices}


def canonical(answer: Any, task: Any, structure: dict[str, Any]) -> Any:
    """A member's answer in the canonical space: a partition of the base vertices (sorted tuples), IMPOSSIBLE,
    or INVALID (an assignment with no colouring reading); None for a distributional member."""
    if answer is None:
        return None
    if isinstance(answer, str):  # a decision (EXACT's POSSIBLE / SAT is set-valued: the decision is its reading)
        return {"UNSAT": "IMPOSSIBLE", "SAT": "POSSIBLE"}.get(answer, answer)
    if isinstance(task, SatTask):
        col: dict[str, int] = {}
        for name, b in answer.items():
            if b:
                v, c = structure[name]
                if v in col:
                    return "INVALID"
                col[v] = c
        if len(col) != len(set(v for v, _ in structure.values())):
            return "INVALID"
    else:
        col = {structure[v]: c for v, c in answer.items()}
    return tuple(sorted(tuple(sorted((v for v in col if col[v] == c), key=label_key)) for c in set(col.values())))


def is_valid(part: Any, base: Graph) -> bool:
    if not isinstance(part, tuple):
        return False
    return len(part) <= K and not any(base.has_edge(u, v) for cls in part for u, v in itertools.combinations(cls, 2))


def count_partitions(g: Graph) -> int:
    parts = G.enumerate_partitions(g, K, 2_000_000)
    if parts is None:
        raise RuntimeError("partition enumeration cap reached")
    return len(parts)


def item_params(enc: str, task: Any, prompt: str, base: Graph, exam: dict[str, str], homes: dict[str, str],
                extra: dict[str, Any]) -> dict[str, Any]:
    vw = X.view(task)
    statements = base.m + len(vw.st.fixed) if FORMALISM[enc] == "graph" else len(vw.clauses)
    return {"encoding": enc, "formalism": FORMALISM[enc], "surface": SURFACE[enc], "n": base.n, "m": base.m, "k": K,
            "n_statements": statements, "n_atoms": base.n if FORMALISM[enc] == "graph" else len(vw.names),
            "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
            "structure": structure_map(enc, task, base, exam),
            "member_how": {label: how(home, enc, label) for label, home in homes.items()}, **extra}


def ensure_same(values: dict[str, Any], what: str, errs: list[str]) -> None:
    first = next(iter(values.values()))
    if any(v != first for v in values.values()):
        errs.append(f"{what} differs across encodings: {values}")


def mapped_instance(item) -> tuple[frozenset, frozenset]:
    """(edges, precolouring) of an item's instance in base vertex names, via its structure map."""
    task = load_task(item.instance)
    vw = X.view(task)
    smap = item.params["structure"]
    rename = {vw.vc[name][0]: v for name, (v, _) in smap.items()} if isinstance(task, SatTask) else smap
    return (frozenset(frozenset((rename[u], rename[v])) for u, v in vw.st.edges),
            frozenset((rename[v], c) for v, c in vw.st.fixed))
