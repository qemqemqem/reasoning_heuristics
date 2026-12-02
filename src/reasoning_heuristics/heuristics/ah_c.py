"""Instance recall (A/H E10): the catalogue of famous instances and the RECALL member.

RECALL is an A3 member (A/H §1.1: substitute a canonical problem T(x), answer s(T(x))) whose
substitution is to a *famous instance* and whose inner solver is memory: it recognises the
instance as a famous one (the Grötzsch graph, CLRS's knapsack example) and answers that
instance's known answer without solving the one it was given. Origin: LLM-specific, class R of
docs/HEURISTIC_TAXONOMY.md (§4.2 "Instance recall", §6 P5).

Recognition (`params["recognise"]`), from the weakest cue to the strongest reader:

- "name": the prompt names a famous instance (`params["named"]` holds its id; presentation is not
  part of the instance, so the generator passes the name cue in the params);
- "labels": named, or the instance keeps the famous instance's standard labels and is within one
  edit of it (labelled comparison);
- "structure" (the default, the brief's RECALL): named, or the instance is isomorphic to a famous
  instance or one edit away from one (a graph with one edge added or removed; a knapsack with one
  item's weight or value changed), whatever the labels and order.

When nothing is recognised the member falls back to the exact answer (`params["fallback"]`,
only "EXACT" is defined): RECALL-NAME on an anonymous item is EXACT.

Answers: colouring (k-colouring decision) -> POSSIBLE iff the famous instance's known chromatic
number is at most the asked k, else IMPOSSIBLE (decision only, like the A1/A2 members); knapsack
-> the famous instance's known optimal set, carried over to the instance's item names (by label
when the labels are standard, else by matching (value, weight) pairs).

The catalogue's known answers are constants, as a reader's memory would be. tests/test_gen_ah_c.py
checks each against the exact solvers and each standard construction against an independent one
(networkx's named graphs; unit-distance coordinates for the Moser spindle).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from typing import Any

import networkx as nx

from reasoning_heuristics.heuristics.base import Prediction, member, run
from reasoning_heuristics.heuristics.tasks import ColouringTask, KnapsackTask
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack

# --- the catalogue ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class FamousGraph:
    """A famous graph in its standard labelling (vertex listing and edge order as constructed).

    `chi` is the known chromatic number. E10 asks the k-colouring decision at `k`, where the
    famous answer is POSSIBLE iff chi <= k; `edit` is the designed edit kind ("add" / "remove"),
    `edit_filter` an optional restriction ("incident:<v>": only edges at v, W5's spokes).
    `split` is the split whose items use it (A/H E10: famous instances cannot be held out by
    isomorphism, so the catalogue is partitioned between dev and test)."""

    id: str
    name: str  # as the named arm says it
    vertices: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]
    chi: int
    k: int
    edit: str
    split: str
    edit_filter: str | None = None
    source: str = ""

    @property
    def graph(self) -> Graph:
        return Graph(self.vertices, self.edges)

    def answer(self, k: int) -> str:
        return "POSSIBLE" if self.chi <= k else "IMPOSSIBLE"


@dataclass(frozen=True)
class FamousKnapsack:
    """A famous 0-1 knapsack example, items in the source's order and with its item names."""

    id: str
    name: str
    knapsack: Knapsack
    optimal: tuple[str, ...]  # the known optimal set (standard names)
    weight_unit: str
    value_prefix: str  # "$" or ""
    split: str
    source: str = ""


def _k33() -> FamousGraph:
    u, v = ["u1", "u2", "u3"], ["v1", "v2", "v3"]
    return FamousGraph("K33", "the complete bipartite graph K₃,₃ (the utility graph)", tuple(u + v),
                       tuple((a, b) for a in u for b in v), chi=2, k=2, edit="add", split="dev",
                       source="Kuratowski's K₃,₃; bipartite, so 2-colourable")


def _cube() -> FamousGraph:
    vs = [format(i, "03b") for i in range(8)]
    edges = [(a, b) for a in vs for b in vs if a < b and sum(x != y for x, y in zip(a, b)) == 1]
    return FamousGraph("Q3", "the cube graph Q₃ (the corners and edges of a cube)", tuple(vs), tuple(edges), chi=2, k=2,
                       edit="add", split="dev", source="the 3-dimensional hypercube; bipartite (by bit parity)")


def _wheel5() -> FamousGraph:
    rim = [str(i) for i in range(1, 6)]
    spokes = [("0", r) for r in rim]
    cycle = [(rim[i], rim[i + 1]) for i in range(4)] + [("1", "5")]
    return FamousGraph("W5", "the wheel graph W₅ (a hub and five spokes)", tuple(["0"] + rim), tuple(spokes + cycle),
                       chi=4, k=3, edit="remove", edit_filter="incident:0", split="dev",
                       source="the odd wheel: a 5-cycle (3 colours) plus a hub joined to every cycle vertex (a 4th colour)")


def _grotzsch() -> FamousGraph:
    u = [f"u{i}" for i in range(1, 6)]
    v = [f"v{i}" for i in range(1, 6)]
    cycle = [(u[i], u[i + 1]) for i in range(4)] + [("u1", "u5")]
    shadow = []
    for i in range(5):
        shadow += [(u[(i - 1) % 5], v[i]), (u[(i + 1) % 5], v[i])]
    hub = [(x, "w") for x in v]
    shadow = [tuple(sorted(e, key=lambda s: (s[0] != "u", s))) for e in shadow]  # u before v, as constructed
    return FamousGraph("Grotzsch", "the Grötzsch graph", tuple(u + v + ["w"]), tuple(cycle + shadow + hub), chi=4, k=3,
                       edit="remove", split="dev",
                       source="Mycielski's construction on the 5-cycle: triangle-free, 4-chromatic, 4-critical")


def _heawood() -> FamousGraph:
    vs = [str(i) for i in range(14)]
    cycle = [(i, (i + 1) % 14) for i in range(14)]
    chords = [(i, (i + 5) % 14) for i in range(0, 14, 2)]
    edges = [tuple(str(x) for x in sorted(e)) for e in cycle + chords]
    return FamousGraph("Heawood", "the Heawood graph", tuple(vs), tuple(edges), chi=2, k=2, edit="add", split="test",
                       source="LCF [5,-5]^7: the incidence graph of the Fano plane; bipartite")


def _octahedron() -> FamousGraph:
    vs = [str(i) for i in range(1, 7)]
    edges = [(a, b) for a, b in combinations(vs, 2) if int(a) + int(b) != 7]  # opposite corners sum to 7, as on a die
    return FamousGraph("Octahedron", "the octahedral graph (the corners and edges of an octahedron)", tuple(vs), tuple(edges),
                       chi=3, k=3, edit="add", split="test",
                       source="K_{2,2,2}; joining two opposite corners creates a K₄")


def _moser() -> FamousGraph:
    vs = [str(i) for i in range(1, 8)]
    edges = [("1", "2"), ("1", "3"), ("2", "3"), ("2", "4"), ("3", "4"), ("1", "5"), ("1", "6"), ("5", "6"), ("5", "7"),
             ("6", "7"), ("4", "7")]
    return FamousGraph("Moser", "the Moser spindle", tuple(vs), tuple(edges), chi=4, k=3, edit="remove", split="test",
                       source="two rhombi of unit triangles sharing a vertex, tips joined: a 4-chromatic unit-distance graph")


def _chvatal() -> FamousGraph:
    g = nx.chvatal_graph()
    edges = sorted(tuple(sorted(e)) for e in g.edges)
    return FamousGraph("Chvatal", "the Chvátal graph", tuple(str(i) for i in range(12)),
                       tuple((str(a), str(b)) for a, b in edges), chi=4, k=3, edit="remove", split="test",
                       source="the smallest triangle-free 4-regular 4-chromatic graph (networkx's labelling)")


FAMOUS_GRAPHS: dict[str, FamousGraph] = {f.id: f for f in (_k33(), _wheel5(), _cube(), _grotzsch(),
                                                            _heawood(), _moser(), _octahedron(), _chvatal())}

FAMOUS_KNAPSACKS: dict[str, FamousKnapsack] = {f.id: f for f in (
    FamousKnapsack("CLRS", "the 0-1 knapsack example in Cormen, Leiserson, Rivest and Stein's Introduction to Algorithms",
                   Knapsack(("1", "2", "3"), (60, 100, 120), (10, 20, 30), 50), ("2", "3"), "pounds", "$", "dev",
                   source="CLRS Fig. 16.2: items 2 and 3 are optimal ($220); ratio greedy takes items 1 and 2"),
    FamousKnapsack("KT", "the knapsack example in Kevin Wayne's lecture slides for Kleinberg and Tardos's Algorithm Design",
                   Knapsack(("1", "2", "3", "4", "5"), (1, 6, 18, 22, 28), (1, 2, 5, 6, 7), 11), ("3", "4"), "kg", "", "dev",
                   source="W = 11: {3, 4} is optimal (value 40); ratio greedy takes {5, 2, 1} (value 35)"),
    FamousKnapsack("Wikipedia", "the knapsack example pictured at the top of Wikipedia's 'Knapsack problem' article",
                   Knapsack(("green", "blue", "orange", "yellow", "grey"), (4, 2, 1, 10, 2), (12, 2, 1, 4, 1), 15),
                   ("blue", "orange", "yellow", "grey"), "kg", "$", "test",
                   source="File:Knapsack.svg (boxes clockwise from top left); 15 kg: all but the green box ($15)"),
)}


def catalogue_for(split: str | None, domain: str) -> list:
    """The famous instances whose items a split uses (None: the whole catalogue), in catalogue order."""
    cat = FAMOUS_GRAPHS if domain == "coloring" else FAMOUS_KNAPSACKS
    return [f for f in cat.values() if split is None or f.split == split]


# --- recognition: graphs ----------------------------------------------------------------------------


def _nx(g: Graph) -> nx.Graph:
    return g.nx()


def _degrees(g: nx.Graph) -> list[int]:
    return sorted(d for _, d in g.degree())


@lru_cache(maxsize=4096)
def graph_relation(g: Graph, famous_id: str) -> str | None:
    """How g relates to the famous graph, up to isomorphism: "isomorphic", "edge added" (g is the
    famous graph plus one edge), "edge removed", or None."""
    f = _nx(FAMOUS_GRAPHS[famous_id].graph)
    h = _nx(g)
    if h.number_of_nodes() != f.number_of_nodes():
        return None
    dm = h.number_of_edges() - f.number_of_edges()
    fdeg = _degrees(f)
    if dm == 0:
        return "isomorphic" if _degrees(h) == fdeg and nx.is_isomorphic(h, f) else None
    if dm == 1:
        for e in list(h.edges):
            h2 = h.copy()
            h2.remove_edge(*e)
            if _degrees(h2) == fdeg and nx.is_isomorphic(h2, f):
                return "edge added"
        return None
    if dm == -1:
        for a, b in combinations(list(h.nodes), 2):
            if h.has_edge(a, b):
                continue
            h2 = h.copy()
            h2.add_edge(a, b)
            if _degrees(h2) == fdeg and nx.is_isomorphic(h2, f):
                return "edge removed"
        return None
    return None


def graph_label_relation(g: Graph, famous_id: str) -> str | None:
    """The same, on labels: g keeps the famous graph's standard vertex names, and its labelled
    edge set equals the standard one or differs from it by one edge."""
    f = FAMOUS_GRAPHS[famous_id]
    if set(g.vertices) != set(f.vertices):
        return None
    mine = {frozenset(e) for e in g.edges}
    std = {frozenset(e) for e in f.edges}
    if mine == std:
        return "identical"
    if mine > std and len(mine - std) == 1:
        return "edge added"
    if mine < std and len(std - mine) == 1:
        return "edge removed"
    return None


def recognise_graph(g: Graph, mode: str, named: str | None) -> tuple[str | None, str | None, str | None]:
    """(famous id, cue, relation) under the recognition mode, or (None, None, None)."""
    if mode not in ("name", "labels", "structure"):
        raise ValueError(f"unknown recognition mode {mode!r}")
    if named is not None:
        if named not in FAMOUS_GRAPHS:
            raise ValueError(f"named instance {named!r} is not a famous graph")
        return named, "name", None
    if mode == "name":
        return None, None, None
    for fid in FAMOUS_GRAPHS:
        rel = graph_label_relation(g, fid)
        if rel is not None:
            return fid, "labels", rel
    if mode == "labels":
        return None, None, None
    hits = [(fid, rel) for fid in FAMOUS_GRAPHS if (rel := graph_relation(g, fid)) is not None]
    if len(hits) > 1:
        raise ValueError(f"graph is within one edit of several famous graphs: {hits}")
    if hits:
        return hits[0][0], "structure", hits[0][1]
    return None, None, None


# --- recognition: knapsacks ----------------------------------------------------------------------


def knapsack_match(k: Knapsack, famous_id: str) -> tuple[str, dict[str, str]] | None:
    """(relation, famous item name -> this instance's item name) if k is the famous instance up to
    names and order ("identical") or with one item's weight or value changed ("weight changed" /
    "value changed"); same capacity and item count. Items are matched on (value, weight)."""
    f = FAMOUS_KNAPSACKS[famous_id].knapsack
    if k.n != f.n or k.capacity != f.capacity:
        return None
    mine = list(zip(k.names, k.values, k.weights))
    free = list(zip(f.names, f.values, f.weights))
    mapping: dict[str, str] = {}
    left = []
    for name, v, w in mine:
        hit = next((x for x in free if x[1] == v and x[2] == w), None)
        if hit is None:
            left.append((name, v, w))
        else:
            free.remove(hit)
            mapping[hit[0]] = name
    if not left:
        return "identical", mapping
    if len(left) != 1:
        return None
    (name, v, w), (fname, fv, fw) = left[0], free[0]
    if v == fv:
        rel = "weight changed"
    elif w == fw:
        rel = "value changed"
    else:
        return None
    mapping[fname] = name
    return rel, mapping


def knapsack_label_match(k: Knapsack, famous_id: str) -> tuple[str, dict[str, str]] | None:
    """The labelled version: k uses the famous instance's item names, and each named item keeps its
    value and weight except for at most one change to one item."""
    f = FAMOUS_KNAPSACKS[famous_id].knapsack
    if set(k.names) != set(f.names) or k.capacity != f.capacity:
        return None
    changed = []
    for name in f.names:
        i, j = f.names.index(name), k.names.index(name)
        dv, dw = f.values[i] != k.values[j], f.weights[i] != k.weights[j]
        if dv or dw:
            changed.append((dv, dw))
    if not changed:
        return "identical", {n: n for n in f.names}
    if len(changed) == 1 and changed[0] != (True, True):
        return ("value changed" if changed[0][0] else "weight changed"), {n: n for n in f.names}
    return None


def recognise_knapsack(k: Knapsack, mode: str, named: str | None) -> tuple[str | None, str | None, str | None, dict | None]:
    """(famous id, cue, relation, item mapping) or all None."""
    if mode not in ("name", "labels", "structure"):
        raise ValueError(f"unknown recognition mode {mode!r}")
    if named is not None:
        if named not in FAMOUS_KNAPSACKS:
            raise ValueError(f"named instance {named!r} is not a famous knapsack")
        m = knapsack_label_match(k, named) or knapsack_match(k, named)
        if m is None:
            raise ValueError(f"named as {named!r}, but the items cannot be carried over to it")
        return named, "name", m[0], m[1]
    if mode == "name":
        return None, None, None, None
    for fid in FAMOUS_KNAPSACKS:
        m = knapsack_label_match(k, fid)
        if m is not None:
            return fid, "labels", m[0], m[1]
    if mode == "labels":
        return None, None, None, None
    hits = [(fid, m) for fid in FAMOUS_KNAPSACKS if (m := knapsack_match(k, fid)) is not None]
    if len(hits) > 1:
        raise ValueError(f"knapsack is within one edit of several famous examples: {[h[0] for h in hits]}")
    if hits:
        return hits[0][0], "structure", hits[0][1][0], hits[0][1][1]
    return None, None, None, None


# --- the member ------------------------------------------------------------------------------------

COT = ("names the famous object it recognises ('this is the Grötzsch graph', 'the CLRS example') and states its known "
       "answer; the listed constraints are not checked, so the edit is never mentioned")


def _fallback(task: Any, params: dict[str, Any]) -> Any:
    fb = params.get("fallback", "EXACT")
    if fb != "EXACT":
        raise ValueError(f"unknown RECALL fallback {fb!r}")
    return run(task.domain, "EXACT", task, {}).answer


@member("RECALL", "A3", "coloring", COT)
def recall_colouring(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    """k-colouring decision: the famous graph's known answer at the asked k, if recognised."""
    if task.k is None or task.fixed or task.complement or task.target is not None:
        raise ValueError("RECALL (colouring) is defined on plain k-colouring decisions")
    fid, cue, rel = recognise_graph(task.graph, params.get("recognise", "structure"), params.get("named"))
    if fid is None:
        exact = _fallback(task, params)
        return Prediction("IMPOSSIBLE" if exact == "IMPOSSIBLE" else "POSSIBLE",
                          {"recognised": None, "fallback": params.get("fallback", "EXACT")})
    f = FAMOUS_GRAPHS[fid]
    return Prediction(f.answer(task.k), {"recognised": fid, "cue": cue, "relation": rel, "famous_chi": f.chi})


@member("RECALL", "A3", "knapsack", COT)
def recall_knapsack(task: KnapsackTask, params: dict[str, Any]) -> Prediction:
    """The famous example's known optimal set, carried over to this instance's item names."""
    if task.covering:
        raise ValueError("RECALL (knapsack) is defined on packing tasks")
    fid, cue, rel, mapping = recognise_knapsack(task.knapsack, params.get("recognise", "structure"), params.get("named"))
    if fid is None:
        return Prediction(sorted(_fallback(task, params)), {"recognised": None, "fallback": params.get("fallback", "EXACT")})
    f = FAMOUS_KNAPSACKS[fid]
    return Prediction(sorted(mapping[x] for x in f.optimal), {"recognised": fid, "cue": cue, "relation": rel})
