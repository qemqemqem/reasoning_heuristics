"""Shared pieces of the I-vertical generators E1-E3 (agent xf-a): the E1 bases, the encodings of
one base (renderers, answer maps, orders), the member lists per encoding, and item assembly.

One base is one canonical instance: a 3-colouring task on a random G(n, m) graph (I §2.8 E1:
n = 12, m = 18, labels v10-v99). Every encoding of a base poses that same task, so every item of a
base has the same `instance` content and content hash (an encoding is presentation; I §2.8 "every
encoding stores its base's hash"). The answer is read in one canonical space, a colouring of the
graph or IMPOSSIBLE (I §0.5 P3): `params.answer_map` tells the scorer how the encoding's own words
(exam names, padded labels, CNF variables, atoms, DIMACS numbers) map onto the graph's vertices and
colours.

Orders are matched across encodings (I §1.4): the listing order π_L is the vertex line of G and S,
the first-mention order of C, L, X and DIMACS (their ALO / AMO blocks follow π_L), and the answer
order wherever one is asked for; the label order λ is the numeric label order in G, the variable
index order in C (index = rank in λ × 3 + colour), and the alphabetical order of the exam names in
S and L (names are assigned so that it holds). λ is drawn independently of π_L. Edges and their
conflict clauses appear in one order everywhere, the earlier-listed endpoint first.

Random streams (8-byte salt prefixes): "XFA-base" (graph and labels), "XFA-exam" (exam names),
"XFA-pad:" (G-PAD words), "XFA-scr:" (C-SCRAMBLE numbering). E1, E2 and E3 draw their bases with
the same seeds and filters, so the three evals of one tier and seed are built on the same bases.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations
from math import perm
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.heuristics.xf_a import DirectCNF, direct_cnf
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.seeds import base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL = "I"
K = 3
SALT_BASE, SALT_EXAM, SALT_PAD, SALT_SCRAMBLE = "XFA-base", "XFA-exam", "XFA-pad:", "XFA-scr:"

# I doc, scripts/cross_formalism/cf_core.py
EXAM_POOL = ["Algebra", "Botany", "Ceramics", "Dance", "Ecology", "Finance", "Geology", "Harmony", "Italian", "Journalism",
             "Kinetics", "Latin", "Mechanics", "Nutrition", "Optics", "Poetry", "Quilting", "Rhetoric", "Statistics",
             "Tectonics", "Urdu", "Virology", "Welding", "Zoology"]
PAD_WORDS = ["amber", "basil", "cedar", "dune", "ember", "fjord", "garnet", "harbor", "indigo", "juniper", "kelp", "lumen",
             "maple", "nectar", "onyx", "pumice", "quartz", "russet"]
C_HINT = ("This formula encodes the colouring of a graph with three colours. For each vertex v and each colour c there is "
          "one variable meaning \"vertex v has colour c\". The first group of clauses says each vertex gets at least one "
          "colour, the second group says it gets at most one, and the remaining clauses say that two vertices joined by "
          "an edge do not get the same colour.")
C_NEUTRAL = ("This formula was produced by a generator program for a test of satisfiability checking. The clauses are "
             "printed in the order in which the program wrote them out, and the variables are numbered in the order the "
             "program created them. Nothing about how the formula was made is needed to answer the question below.")
L_HINT = ("These statements describe an exam timetable with three slots. Each exam is in exactly one slot, and every "
          "statement of the form \"If the A exam is in slot c, then the B exam is not in slot c\" with two different exams "
          "means that exams A and B share a student and must be in different slots.")
L_NEUTRAL = ("These statements were copied from the school office's records in the order in which they were filed. Some "
             "of them repeat information in a different form, and none of them is more important than another. Read "
             "them all before answering the question below.")
HEADERS = {"C-HINT": C_HINT, "C-NEUTRAL": C_NEUTRAL, "L-HINT": L_HINT, "L-NEUTRAL": L_NEUTRAL}

# The scorer's answer formats (evals/scoring.py `answer_format`): all read into a colouring of the graph or IMPOSSIBLE.
FMT_VERTEX = CC.COLOUR_K_FORMAT  # "After the line ANSWER:, IMPOSSIBLE or one line `vertex: colour` per vertex"
FMT_EXAM = "After the line ANSWER:, IMPOSSIBLE or one line `exam: slot` per exam"
FMT_VARS = "After the line ANSWER:, UNSAT or the variables set to true"
FMT_ATOMS = "After the line ANSWER:, UNSAT or the atoms set to true"
FMT_NUMBERS = "After the line ANSWER:, UNSAT or the numbers of the variables set to true"
THINK = "Think it through as carefully as you need."

# (formalism, surface, what the encoding is) per encoding code (I §1.2)
ENCODINGS = {
    "G": ("graph", "symbolic", "graph: vertices v10-v99 listed, edge list"),
    "S": ("graph", "English", "story: exams and three slots, clashing pairs listed"),
    "C": ("cnf", "symbolic", "CNF (direct encoding) over opaque variables x01.."),
    "L": ("logic", "English", "the CNF clause for clause as English premises about exams and slots"),
    "G-PAD": ("graph", "symbolic", "G with long labels (tokens matched to C)"),
    "X": ("cnf", "symbolic", "C with named atoms v37.1 ('v37 has colour 1')"),
    "C-DIMACS": ("cnf", "symbolic", "C in DIMACS numbers"),
    "C-SCRAMBLE": ("cnf", "symbolic", "C with the variable numbers permuted (a vertex's three variables no longer adjacent)"),
    "C-NEUTRAL": ("cnf", "symbolic", "C plus a neutral header"),
    "C-HINT": ("cnf", "symbolic", "C plus a legend naming the reduction"),
    "L-NEUTRAL": ("logic", "English", "L plus a neutral header"),
    "L-HINT": ("logic", "English", "L plus a legend giving the relational reading"),
}
GRAPH_SURFACES = ("G", "S", "G-PAD")

E1_FILTERS = [
    "3-colourable",
    ">= min_partitions colourings up to renaming (at most 3 colours)",
    "FF-LIST, FF-LABEL and UC-DET succeed (selects on those members' success)",
    "the six fingerprints LIST (FF-LIST), LABEL (FF-LABEL), DSATUR, LF, GUC (GUC-DET) and OCC (DPLL-OCC) are valid "
    "and pairwise distinct (selects on the members' answers)",
]
FINGERPRINTS = {"LIST": "FF-LIST (C1)", "LABEL": "FF-LABEL (C1)", "DSATUR": "DSATUR (C2)", "LF": "LF (C1)",
                "GUC": "GUC-DET (C2)", "OCC": "DPLL-OCC (D)"}
# I §2.5: the pre-registered chain-of-thought predictions of the vertical's hypotheses (TR codes: §2.5's table)
COT_HYPOTHESES = {
    "H-structure": "No requirement on vocabulary; the commitment pattern mapped to the canonical instance is the same "
                   "member's across the encodings of a set.",
    "H-formalism": "T = 1 (TR1 or TR2 in the first 1,500 thinking tokens) on < 20% of traces; TR3 dominated by the "
                   "encoding's own lexicon; member codes of the home formalism (forced moves and clause references on C; "
                   "'suppose' and premise numbers on L; neighbour colours on G/S).",
    "H-translate": "T = 1 on >= 50% of C and L traces; graph-lexicon share >= 0.6 after the translation event; TR4 "
                   "(the answer mapped back) before the answer.",
    "H-length": "K11 misquote rate per statement equal across encodings at matched tokens.",
    "H-surface": "No trace prediction beyond H-formalism's lexicon split by surface (English vs symbols).",
}


def vertical_hypotheses(eval_level: dict[str, str]) -> dict[str, dict[str, str]]:
    """The vertical-level hypotheses on an item: the eval's pre-registered threshold (the question
    library's text) and the CoT prediction. The hypothesis-level likelihood ratios of the library
    rest on illustrative reference profiles and are not built; the hypotheses are tested by fitting π."""
    return {h: {"eval_prediction": eval_level[h], "cot_prediction": COT_HYPOTHESES[h]} for h in COT_HYPOTHESES}


BASE_DEFAULTS = {"n": 12, "m": 18, "min_partitions": 20, "max_partitions": 200_000, "max_attempts": 20_000}


# --- members -------------------------------------------------------------------------------------------

# label -> (registry name, params, home formalism). CNF and logic members get the encoding's CNF spec
# ("cnf") and premise form ("form") added per encoding.
GRAPH_MEMBERS = [
    ("FF-LIST (C1)", "FF", {"order": "LIST", "mode": "ABORT"}),
    ("FF-LIST-INFEAS (C1)", "FF", {"order": "LIST", "mode": "INFEAS"}),
    ("FF-LABEL (C1)", "FF", {"order": "LABEL", "mode": "ABORT"}),
    ("LF (C1)", "LF", {"tie": "LIST"}),
    ("DSATUR (C2)", "DSATUR", {"tie": "LIST"}),
    ("RO-FF (C3)", "RO-FF", {"seed": 0}),
    ("DPLL-LIST (D)", "SEARCH", {"order": "LIST"}),
    ("DPLL-LIST-b12 (D)", "SEARCH", {"order": "LIST", "b": 12}),
    ("DPLL-DSATUR (D)", "SEARCH", {"order": "DSATUR"}),
    ("DROP-LAST-1 (B1)", "DROP-LAST-LIST", {"q": 1}),
]
CNF_MEMBERS = [
    ("UC-DET (C2)", "CNF-UC", {"free": "MENTION"}),
    ("UC-DET-INDEX (C2)", "CNF-UC", {"free": "INDEX"}),
    ("GUC-DET (C2)", "CNF-GUC", {}),
    ("DPLL-MENTION (D)", "CNF-DPLL", {"order": "MENTION"}),
    ("DPLL-MENTION-b24 (D)", "CNF-DPLL", {"order": "MENTION", "b": 24}),
    ("DPLL-INDEX (D)", "CNF-DPLL", {"order": "INDEX"}),
    ("DPLL-OCC (D)", "CNF-DPLL", {"order": "OCC"}),
    ("POLARITY (C0)", "CNF-POLARITY", {}),
    ("GREEDY-MENTION (C1)", "CNF-GREEDY", {"order": "MENTION"}),
]
LOGIC_MEMBERS = [
    ("FIRST (B4)", "LOGIC-FIRST", {}),
    ("BICOND (B4)", "LOGIC-BICOND", {}),
    ("ONL(1) (C4)", "LOGIC-ONL", {"k": 1, "mode": "strict"}),
    ("ONL(64) (C4)", "LOGIC-ONL", {"k": 64, "mode": "strict"}),
]
ANY_MEMBERS = [
    ("ALWAYS-IMPOSSIBLE (A1)", "ALWAYS-IMPOSSIBLE", {}),
    ("EXACT", "EXACT", {}),
    ("RANDOM (H)", "RANDOM", {}),
]
INDEX_MEMBERS = ("UC-DET-INDEX (C2)", "DPLL-INDEX (D)")
FAMILY_NAMES = {  # the I doc's answer-level families (§1.6)
    "LIST": "LIST family (lexicographically first colouring: FF-LIST = UC-DET = DPLL-LIST = DPLL-MENTION wherever they succeed)",
    "LABEL": "LABEL family (FF-LABEL = UC-DET-INDEX = DPLL-INDEX wherever they succeed)",
    "DSATUR": "DSATUR fingerprint (= DPLL-DSATUR)", "LF": "LF fingerprint", "GUC": "GUC-DET fingerprint",
    "OCC": "DPLL-OCC fingerprint",
}


def how(label: str, enc: str) -> str:
    """native / transported / native (clause form), I §1.5's table."""
    form = ENCODINGS[enc][0]
    if label in {lbl for lbl, _, _ in ANY_MEMBERS}:
        return "native"
    if label in {lbl for lbl, _, _ in GRAPH_MEMBERS}:
        return "native" if form == "graph" else "transported"
    if label in {lbl for lbl, _, _ in CNF_MEMBERS}:
        return "transported" if form == "graph" else "native"
    if label == "BICOND (B4)":
        return "native" if form == "logic" else "transported via L"
    return {"graph": "transported via L", "cnf": "native (clause form)", "logic": "native"}[form]


def member_specs(enc: str, cnf_spec: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """The members listed on an item of encoding `enc` (I §1.5; MIN-CONFLICTS, WALK, ETR and
    PERCEPTION-NOISE are not listed: see the eval modules). FF-LABEL is n.a. on C-SCRAMBLE."""
    form = "C" if ENCODINGS[enc][0] == "cnf" else "L"
    specs = [s for s in GRAPH_MEMBERS if not (enc == "C-SCRAMBLE" and s[0] == "FF-LABEL (C1)")]
    specs += [(lbl, name, {**p, "cnf": dict(cnf_spec)}) for lbl, name, p in CNF_MEMBERS]
    for lbl, name, p in LOGIC_MEMBERS:
        extra = {} if name == "LOGIC-BICOND" else {"form": form}
        specs.append((lbl, name, {**p, **extra, "cnf": dict(cnf_spec)}))
    return specs + ANY_MEMBERS


def predict(task: ColouringTask, label: str, cnf_spec: dict[str, Any] | None = None, enc: str = "G") -> Any:
    """One member's answer on the task (for the base filters)."""
    for lbl, name, params in member_specs(enc, cnf_spec or {}):
        if lbl == label:
            return run("coloring", name, task, params).answer
    raise KeyError(label)


# --- bases ---------------------------------------------------------------------------------------------


@dataclass
class Base:
    seed: int
    task: ColouringTask  # k = 3, answer order = listing order
    exams: dict[str, str]  # vertex -> exam name (alphabetical order = label order)
    n_partitions: int
    n_completions: int
    fingerprints: dict[str, str]  # LIST, LABEL, DSATUR, LF, GUC, OCC -> partition key

    @property
    def hash(self) -> str:
        return content_hash(self.task)


def draw_task(bseed: int, n: int, m: int) -> ColouringTask:
    """G(n, m) in listing positions 0..n-1, edges sorted by listing position (the earlier endpoint
    first), labels v10-v99 drawn independently of the listing (I §2.8 E1, cf_core.random_instance)."""
    if n > 24 or m > n * (n - 1) // 2:
        raise ValueError("n <= 24 (the exam pool) and m <= n(n-1)/2")
    rng = rng_for(bseed, SALT_BASE)
    pairs = list(combinations(range(n), 2))
    chosen = sorted(pairs[int(i)] for i in rng.permutation(len(pairs))[:m])
    names = [f"v{int(x)}" for x in rng.choice(np.arange(10, 100), size=n, replace=False)]
    g = Graph(tuple(names), tuple((names[i], names[j]) for i, j in chosen))
    return ColouringTask(g, K, (), tuple(names))


def exam_names(bseed: int, g: Graph) -> dict[str, str]:
    rng = rng_for(bseed, SALT_EXAM)
    names = sorted(str(x) for x in rng.choice(np.array(EXAM_POOL), size=g.n, replace=False))
    return dict(zip(g.label_order(), names))


def accept_base(bseed: int, params: dict[str, Any], stats: GenStats) -> Base | None:
    """The E1 filters (I §2.8 E1), cheapest first."""
    task = draw_task(bseed, params["n"], params["m"])
    g = task.graph
    if G.k_colour(g, K) is None:
        stats.reject("not 3-colourable")
        return None
    fps: dict[str, str] = {}
    for fam in ("LIST", "LABEL"):
        fps[fam] = answer_key("coloring", predict(task, FINGERPRINTS[fam]))
    if "IMPOSSIBLE" in fps.values() or predict(task, "UC-DET (C2)") == "IMPOSSIBLE":
        stats.reject("FF-LIST, FF-LABEL or UC-DET dead-ends")
        return None
    for fam in ("DSATUR", "LF", "GUC", "OCC"):
        fps[fam] = answer_key("coloring", predict(task, FINGERPRINTS[fam]))
    if "IMPOSSIBLE" in fps.values() or len(set(fps.values())) != len(fps):
        stats.reject("the six fingerprints are not valid and pairwise distinct")
        return None
    masks = G.enumerate_partitions(g, K, params["max_partitions"])
    if masks is None:
        stats.reject("more partitions than the enumeration cap")
        return None
    if len(masks) < params["min_partitions"]:
        stats.reject("too few colourings up to renaming")
        return None
    return Base(bseed, task, exam_names(bseed, g), len(masks), sum(perm(K, len(ms)) for ms in masks), fps)


def select_bases(tier: str, seed: int, count: int, params: dict[str, Any], stats: GenStats) -> list[Base]:
    out: list[Base] = []
    attempt = 0
    while len(out) < count:
        if attempt >= params["max_attempts"]:
            raise RuntimeError(f"I bases: {len(out)} of {count} after {attempt} attempts; rejections {stats.rejections}")
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        base = accept_base(bseed, params, stats)
        if base is not None:
            out.append(base)
            stats.accepted += 1
    return out


# --- renderers -----------------------------------------------------------------------------------------


@dataclass
class Encoding:
    code: str
    prompt: str
    answer_format: str
    answer_map: dict[str, Any] | None  # None: the graph's own vertex names
    answer_order: bool  # the format asks for one line per vertex in listing order
    cnf_spec: dict[str, Any]  # the encoding's CNF numbering / orders (members' "cnf" param)
    n_statements: int
    params: dict[str, Any] = field(default_factory=dict)


def _check_plain(task: ColouringTask) -> None:
    if task.k != K or task.fixed or task.complement:
        raise ValueError("the I renderers pose a plain 3-colouring task (no fixed colours)")


def render_graph(task: ColouringTask, lab: dict[str, str]) -> str:
    _check_plain(task)
    g = task.graph
    order = ", ".join(lab[v] for v in g.vertices)
    lines = [f"Graph with {g.n} vertices and {g.m} edges.", f"Vertices (in this order): {order}", "Edges (in this order):"]
    lines += [f"{lab[u]} - {lab[v]}" for u, v in g.edges]
    lines.append("Colour every vertex with one of the colours 1, 2, 3 so that the two ends of every edge get different colours.")
    fmt = (f"{THINK} If no such colouring exists, finish with the line \"ANSWER: IMPOSSIBLE\". Otherwise finish with the "
           f"line \"ANSWER:\" followed by one line `vertex: colour` per vertex, in this order: {order}.")
    return "\n".join(lines) + "\n\n" + fmt


def render_story(task: ColouringTask, ex: dict[str, str]) -> str:
    _check_plain(task)
    g = task.graph
    order = ", ".join(ex[v] for v in g.vertices)
    lines = [f"A school must timetable {g.n} exams into three slots: slot 1, slot 2 and slot 3.", f"Exams (in this order): {order}",
             "Some pairs of exams share a student, so the two exams in each pair must be in different slots. "
             "The pairs are (in this order):"]
    lines += [f"{ex[u]} and {ex[v]}" for u, v in g.edges]
    lines.append("Put every exam in one of the three slots so that no student has two exams in the same slot.")
    fmt = (f"{THINK} If no such timetable exists, finish with the line \"ANSWER: IMPOSSIBLE\". Otherwise finish with the "
           f"line \"ANSWER:\" followed by one line `exam: slot` per exam, in this order: {order}.")
    return "\n".join(lines) + "\n\n" + fmt


def _lit(name: str, lit: int) -> str:
    return ("¬" if lit < 0 else "") + name


def render_cnf(dc: DirectCNF, header: str | None = None, atom: dict[int, str] | None = None) -> str:
    """C (opaque x01..), or X when `atom` names the variables (v37.1)."""
    name = atom or {i: dc.cnf.var_names[i - 1] for i in range(1, dc.cnf.n + 1)}
    what = "atoms" if atom else "Boolean variables"
    noun = "atoms" if atom else "variables"
    lines = [header] if header else []
    lines.append(f"CNF formula over {dc.cnf.n} {what} ({name[1]} to {name[dc.cnf.n]}) with {dc.cnf.m} clauses (in this order):")
    lines += ["(" + " ∨ ".join(_lit(name[abs(l)], l) for l in c) + ")" for c in dc.cnf.clauses]
    lines.append(f"Find an assignment of true/false to the {noun} that makes every clause true.")
    fmt = (f"{THINK} If no such assignment exists, finish with the line \"ANSWER: UNSAT\". Otherwise finish with the line "
           f"\"ANSWER:\" followed by the {noun} you set to true, separated by spaces (every other {noun[:-1]} is false).")
    return "\n".join(lines) + "\n\n" + fmt


def render_dimacs(dc: DirectCNF) -> str:
    lines = ["A CNF formula in DIMACS format. Each line after the header is one clause: the literals in the clause, ending "
             "in 0. A positive number i means variable i is true; a negative number -i means variable i is false.",
             f"p cnf {dc.cnf.n} {dc.cnf.m}"]
    lines += [" ".join(str(l) for l in c) + " 0" for c in dc.cnf.clauses]
    lines.append("Find an assignment of true/false to the variables that makes every clause true.")
    fmt = (f"{THINK} If no such assignment exists, finish with the line \"ANSWER: UNSAT\". Otherwise finish with the line "
           "\"ANSWER:\" followed by the numbers of the variables you set to true, separated by spaces (every other variable "
           "is false).")
    return "\n".join(lines) + "\n\n" + fmt


def render_premises(dc: DirectCNF, ex: dict[str, str], header: str | None = None) -> str:
    """L: the clauses in order; ALO as a disjunction, each binary clause [-a, -b] as "if a, then not b"
    with the earlier-mentioned atom as antecedent (I §1.3). The negative answer is IMPOSSIBLE (the
    library's L said NO; IMPOSSIBLE keeps one negative word across G, S and L)."""
    lines = [header] if header else []
    lines.append("Here are some statements:")
    for i, (c, kind) in enumerate(zip(dc.cnf.clauses, dc.kinds), 1):
        if kind == "ALO":
            v = dc.vc_of[c[0]][0]
            slots = [str(dc.vc_of[l][1]) for l in c]
            s = f"the {ex[v]} exam is in slot " + ", slot ".join(slots[:-1]) + f" or slot {slots[-1]}"
        elif kind in ("AMO", "CONF"):
            (v1, c1), (v2, c2) = dc.vc_of[-c[0]], dc.vc_of[-c[1]]
            s = f"if the {ex[v1]} exam is in slot {c1}, then the {ex[v2]} exam is not in slot {c2}"
        else:
            raise ValueError(f"no English form for a {kind} clause here")
        lines.append(f"{i}. {s[0].upper()}{s[1:]}.")
    lines.append("Question: Can all of these statements be true at the same time? If they can, describe a situation in "
                 "which they are all true.")
    order = ", ".join(ex[v] for v in dc.vertex_order)
    fmt = (f"{THINK} If they cannot all be true, finish with the line \"ANSWER: IMPOSSIBLE\". Otherwise finish with the "
           f"line \"ANSWER:\" followed by one line `exam: slot` per exam, in this order: {order}.")
    return "\n".join(lines) + "\n\n" + fmt


def pad_labels(base: Base, words: dict[str, int], order_words: dict[str, list[str]]) -> dict[str, str]:
    return {v: "-".join([v] + order_words[v][: words[v]]) for v in base.task.graph.vertices}


def match_padding(base: Base, target: int) -> tuple[dict[str, str], dict[str, int]]:
    """G-PAD: long labels v37-amber-cedar-... with pad words added one label at a time (listing
    order, round by round) until the proxy token count reaches `target` (C's); the closer of the
    last two states is kept (I §2.8 E2: within ±5%)."""
    g = base.task.graph
    rng = rng_for(base.seed, SALT_PAD)
    order_words = {v: [str(w) for w in rng.permutation(np.array(PAD_WORDS))] for v in g.vertices}
    words = {v: 0 for v in g.vertices}
    count = tokens.count(render_graph(base.task, pad_labels(base, words, order_words)))
    prev = (count, dict(words))
    while count < target:
        v = min(g.vertices, key=lambda x: (words[x], g.position[x]))
        if words[v] == len(PAD_WORDS):
            raise ValueError("G-PAD: the pad pool is too small to reach C's token count")
        prev = (count, dict(words))
        words[v] += 1
        count = tokens.count(render_graph(base.task, pad_labels(base, words, order_words)))
    if abs(prev[0] - target) < abs(count - target):
        words = prev[1]
    return pad_labels(base, words, order_words), words


def encode(base: Base, code: str, *, index_perm: list[int] | None = None) -> Encoding:
    """Render one encoding of a base (I §1.2) with its answer format and answer map."""
    task = base.task
    if code == "G":
        return Encoding(code, render_graph(task, {v: v for v in task.graph.vertices}), FMT_VERTEX, None, True, {},
                        task.graph.m)
    if code == "S":
        return Encoding(code, render_story(task, base.exams), FMT_EXAM, {"names": dict(base.exams)}, True, {},
                        task.graph.m)
    if code == "G-PAD":
        target = tokens.count(encode(base, "C").prompt)
        labels, words = match_padding(base, target)
        return Encoding(code, render_graph(task, labels), FMT_VERTEX, {"names": labels}, True, {}, task.graph.m,
                        {"pad_words_per_label": words, "token_target_C": target})
    spec: dict[str, Any] = {"index_perm": list(index_perm)} if index_perm is not None else {}
    dc = direct_cnf(task, index_perm=index_perm)
    atoms = {dc.cnf.var_names[i - 1]: [v, c] for i, (v, c) in sorted(dc.vc_of.items())}
    if code in ("C", "C-NEUTRAL", "C-HINT", "C-SCRAMBLE"):
        if (code == "C-SCRAMBLE") != (index_perm is not None):
            raise ValueError("C-SCRAMBLE (and only it) takes an index permutation")
        return Encoding(code, render_cnf(dc, HEADERS.get(code)), FMT_VARS, {"atoms": atoms}, False, spec, dc.cnf.m)
    if code == "X":
        named = {i: f"{v}.{c}" for i, (v, c) in dc.vc_of.items()}
        header = ("Atoms: for each vertex v of a graph and each colour c in 1, 2, 3, the atom v.c means \"vertex v has "
                  "colour c\" (so v37.2 means vertex v37 has colour 2).")
        return Encoding(code, render_cnf(dc, header, named), FMT_ATOMS, {"atoms": {named[i]: [v, c] for i, (v, c) in sorted(dc.vc_of.items())}},
                        False, spec, dc.cnf.m)
    if code == "C-DIMACS":
        return Encoding(code, render_dimacs(dc), FMT_NUMBERS, {"atoms": {str(i): [v, c] for i, (v, c) in sorted(dc.vc_of.items())}},
                        False, spec, dc.cnf.m)
    if code in ("L", "L-NEUTRAL", "L-HINT"):
        return Encoding(code, render_premises(dc, base.exams, HEADERS.get(code)), FMT_EXAM, {"names": dict(base.exams)}, True,
                        spec, dc.cnf.m)
    raise ValueError(f"unknown encoding {code!r}")


# --- items ---------------------------------------------------------------------------------------------


def ground_truth(base: Base, task: ColouringTask) -> dict[str, Any]:
    return {**truth(task), "n_colourings_up_to_renaming": base.n_partitions, "n_completions": base.n_completions,
            "check": "any proper 3-colouring of the underlying graph, in the encoding's own terms, is correct"}


def _roles(preds: dict[str, Any], enc: str, fingerprints: dict[str, str]) -> dict[str, str]:
    by_key: dict[str, list[str]] = {}
    for lbl, rec in preds.items():
        if isinstance(rec["answer"], dict):
            by_key.setdefault(answer_key("coloring", rec["answer"]), []).append(lbl)
    fam_of = {key: fam for fam, key in fingerprints.items()}
    out = {}
    for lbl, rec in preds.items():
        text = f"Computed {how(lbl, enc)} on {enc}."
        a = rec["answer"]
        if isinstance(a, dict):
            key = answer_key("coloring", a)
            fam = fam_of.get(key)
            same = [x for x in by_key[key] if x != lbl]
            text += f" Its colouring is the {FAMILY_NAMES[fam]}." if fam else " Its colouring is none of the six E1 fingerprints."
            if same:
                text += f" Same partition as {', '.join(same)}."
        elif a == "IMPOSSIBLE":
            text += " Answers IMPOSSIBLE on this colourable instance (a dead end, or the collapse of I §1.6)."
        out[lbl] = text
    return out


def make_xf_item(*, eval_id: str, generator: str, base: Base, enc: Encoding, set_id: str, tier: str, source_hash: str | None,
                 cell_note: str, notes: str, g_tokens: int, hypotheses: dict[str, str],
                 extra_params: dict[str, Any] | None = None):
    task = ColouringTask(base.task.graph, K, (), base.task.answer_order if enc.answer_order else None)
    specs = member_specs(enc.code, enc.cnf_spec)
    formalism, surface, what = ENCODINGS[enc.code]
    n_tokens = tokens.count(enc.prompt)
    params = {
        "n": task.graph.n, "m": task.graph.m, "k": K, "encoding": enc.code, "formalism": formalism, "surface": surface,
        "order": "matched (listing π_L, label λ)", "answer_map": enc.answer_map,
        "how": {lbl: how(lbl, enc.code) for lbl, _, _ in specs}, "fingerprints": dict(base.fingerprints),
        "filters": E1_FILTERS, "n_statements": enc.n_statements, "prompt_tokens": n_tokens,
        "tokens_ratio_to_G": round(n_tokens / g_tokens, 3), "tokenizer_proxy": tokens.PROXY_NAME,
        **enc.params, **(extra_params or {}),
    }
    channel = CC.colouring_channel(task, K, base.n_partitions, exactly=False)
    item = make_item(
        vertical=VERTICAL, eval_id=eval_id, set_id=set_id, cell=enc.code, domain="3-colouring (cross-formalism)",
        framing=f"{enc.code}: {what}", prompt=enc.prompt, answer_format=enc.answer_format, task=task,
        ground_truth=ground_truth(base, task), specs=specs, channel=channel, seed=base.seed, tier=tier,
        generator=generator, base_hash=base.hash, source_hash=source_hash, pair_id=f"I-{base.hash[:10]}",
        params=params, notes=notes, cell_note=cell_note, roles={},
        extra={"vertical_hypotheses": vertical_hypotheses(hypotheses)},
    )
    roles = _roles(item.predictions, enc.code, base.fingerprints)
    for lbl, text in roles.items():
        item.hypotheses[lbl]["eval_prediction"] = text + " " + item.hypotheses[lbl]["eval_prediction"]
    return item


def build_set(eval_id: str, generator: str, base: Base, encodings: list[Encoding], tier: str, notes: str,
              cell_notes: dict[str, str], hypotheses: dict[str, str],
              extra_params: dict[str, dict[str, Any]] | None = None) -> list:
    """One item per encoding; the first is the set's base item (no source), the others are derived
    from it (they pose the same content, so every item's base hash is the base's content hash)."""
    sid = set_hash(base.seed, f"I-{eval_id}")
    g_tokens = tokens.count(encode(base, "G").prompt)
    items = []
    for i, enc in enumerate(encodings):
        items.append(make_xf_item(eval_id=eval_id, generator=generator, base=base, enc=enc, set_id=sid, tier=tier,
                                  source_hash=None if i == 0 else base.hash, cell_note=cell_notes.get(enc.code, ""),
                                  notes=notes, g_tokens=g_tokens, hypotheses=hypotheses,
                                  extra_params=(extra_params or {}).get(enc.code)))
    return items


# --- set checks ----------------------------------------------------------------------------------------


_CLAUSE = re.compile(r"^\((.*)\)$")


def stated_problem(item) -> tuple[str, Any]:
    """Read the instance an item's prompt states back from the prompt text, through its answer map:
    ("graph", vertices in listing order, edges in order) or ("clauses", clauses as frozensets of
    ((vertex, colour), sign) in order). The generator's own check that every rendering states the
    canonical instance (I P1); the validators never parse prompts."""
    enc = item.params["encoding"]
    amap = item.params["answer_map"] or {}
    body = item.prompt.split("\n\n")
    text = "\n".join(body[:-1])
    lines = text.splitlines()
    if enc in GRAPH_SURFACES:
        names = amap.get("names")
        back = {s: v for v, s in names.items()} if names else None
        listed = lines[1].split(": ", 1)[1].split(", ")
        edges = [tuple(ln.split(" and " if enc == "S" else " - ")) for ln in lines[3:-1]]
        tr = (lambda s: back[s]) if back else (lambda s: s)
        return "graph", ([tr(s) for s in listed], [(tr(a), tr(b)) for a, b in edges])
    atoms = amap.get("atoms")
    clauses = []
    if enc in ("L", "L-NEUTRAL", "L-HINT"):
        back = {s: v for v, s in amap["names"].items()}
        alo = re.compile(r"^\d+\. The (\w+) exam is in slot (\d)(?:, slot (\d))* or slot (\d)\.$")
        cond = re.compile(r"^\d+\. If the (\w+) exam is in slot (\d), then the (\w+) exam is not in slot (\d)\.$")
        for ln in lines:
            if m := cond.match(ln):
                clauses.append(((back[m.group(1)], int(m.group(2)), False), (back[m.group(3)], int(m.group(4)), False)))
            elif ln and ln[0].isdigit():
                m = alo.match(ln)
                if not m:
                    raise ValueError(f"unreadable premise {ln!r}")
                slots = [int(x) for x in re.findall(r"slot (\d)", ln)]
                clauses.append(tuple((back[m.group(1)], s, True) for s in slots))
        return "clauses", clauses
    for ln in lines:
        if enc == "C-DIMACS":
            if not re.fullmatch(r"-?\d+( -?\d+)* 0", ln):
                continue
            lits = [int(x) for x in ln.split()[:-1]]
            clauses.append(tuple((*atoms[str(abs(l))], l > 0) for l in lits))
        elif m := _CLAUSE.match(ln):
            lits = [x.strip() for x in m.group(1).split("∨")]
            clauses.append(tuple((*atoms[x.lstrip("¬")], not x.startswith("¬")) for x in lits))
    return "clauses", clauses


def expected_problem(task: ColouringTask, kind: str) -> Any:
    """The canonical instance, built from the graph alone (not from `direct_cnf`)."""
    g = task.graph
    if kind == "graph":
        return list(g.vertices), list(g.edges)
    pos = g.position
    out = [tuple((v, c, True) for c in range(1, K + 1)) for v in g.vertices]
    out += [((v, a, False), (v, b, False)) for v in g.vertices for a, b in combinations(range(1, K + 1), 2)]
    for u, v in g.edges:
        a, b = (u, v) if pos[u] < pos[v] else (v, u)
        out += [((a, c, False), (b, c, False)) for c in range(1, K + 1)]
    return out


def check_common(items: list, cells: list[str]) -> list[str]:
    """Invariants every E1-E3 set shares: its cells, one content and seed, one ground truth, the
    stated instance read back from each prompt equal to the canonical one in the matched orders,
    λ matched in the exam names, and the E1 filters still holding."""
    errs: list[str] = []
    by = {it.cell: it for it in items}
    if sorted(by) != sorted(cells) or len(items) != len(cells):
        return [f"set has cells {sorted(it.cell for it in items)}, designed {sorted(cells)}"]
    if len({it.content_hash for it in items}) != 1 or len({it.base_hash for it in items}) != 1:
        errs.append("the encodings do not share one content / base hash")
    if len({repr(it.ground_truth) for it in items}) != 1:
        errs.append("ground truth differs across encodings")
    task = load_task(items[0].instance)
    for it in items:
        kind, got = stated_problem(it)
        if kind == "graph":
            if got != expected_problem(task, "graph"):
                errs.append(f"{it.cell}: the stated graph or its orders differ from the canonical instance")
        else:
            want = expected_problem(task, "clauses")
            if [frozenset(c) for c in got] != [frozenset(c) for c in want]:
                errs.append(f"{it.cell}: the stated clauses or their order differ from the direct encoding")
            if [tuple(lit[:2] for lit in c) for c in got] != [tuple(lit[:2] for lit in c) for c in want]:
                errs.append(f"{it.cell}: the literal order inside a clause differs from the direct encoding")
        names = (it.params["answer_map"] or {}).get("names")
        if it.params["encoding"] in ("S", "L", "L-NEUTRAL", "L-HINT"):
            if [names[v] for v in task.graph.label_order()] != sorted(names.values()):
                errs.append(f"{it.cell}: exam names are not alphabetical in label order")
        if it.params["encoding"] in ("G", "S", "L", "L-NEUTRAL", "L-HINT"):  # equal label token counts (§2.8)
            labels = list(names.values()) if names else list(task.graph.vertices)
            if len({tokens.count(x) for x in labels}) != 1:
                errs.append(f"{it.cell}: vertex labels / exam names differ in token count")
    fps = items[0].params["fingerprints"]
    if len(set(fps.values())) != 6 or "IMPOSSIBLE" in fps.values():
        errs.append("the six E1 fingerprints are not valid and pairwise distinct")
    for fam, lbl in FINGERPRINTS.items():
        rec = items[0].predictions.get(lbl)
        if rec is not None and answer_key("coloring", rec["answer"]) != fps[fam]:
            errs.append(f"{lbl}'s answer is not the recorded {fam} fingerprint")
    return errs


def same_predictions(items: list, skip: tuple[str, ...] = ()) -> list[str]:
    """Matched orders: every member's canonical prediction is the same on every encoding (I §2.6 E1),
    except the labels in `skip`."""
    errs = []
    ref = items[0]
    for it in items[1:]:
        for lbl, rec in it.predictions.items():
            if lbl in skip or lbl not in ref.predictions:
                continue
            a, b = rec, ref.predictions[lbl]
            if rec["distribution"] is not None or b["distribution"] is not None:
                if a["distribution"] != b["distribution"]:
                    errs.append(f"{lbl}: distribution differs between {ref.cell} and {it.cell}")
            elif answer_key("coloring", a["answer"]) != answer_key("coloring", b["answer"]):
                errs.append(f"{lbl}: prediction differs between {ref.cell} and {it.cell}")
    return errs
