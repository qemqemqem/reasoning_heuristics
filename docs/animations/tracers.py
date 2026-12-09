"""Step tracers for the search-strategy animations in this folder (make_gifs.py draws them).

Each tracer re-runs one zoo member's logic one step at a time and records what a frame needs: the vertex visited, the
colours its neighbours hold, the alternatives kept and dropped, and so on. Nothing here draws or needs matplotlib, so
tests/test_animations.py can check, for every animation, that the tracer ends on exactly the answer the member itself
gives on the same instance (and, where the member reports them, the same trace counts).

The instances are committed items, read from data/items (no API calls):

    COLOURING  C E2 item C-E2-08d1ed0571-COL_FF-vs-LF_BASE, one of the pre-registered rerun's items: 16 vertices,
               35 edges, 3-colourable and, like every C eval graph, not planar (not a map). First fit in the listed
               order needs a 4th colour; DSATUR does not (a GAP graph in C E7's terms). Its own question is C E2's,
               as few colours as possible; the give-up, backtracking and local-search animations put the 3-colour
               question that C E5 and I E4 ask (colours 1-3, or IMPOSSIBLE) to the same graph.
    KNAPSACK   A/H E10 dev item AH-E10-240d05a7f3-KNAP-KT-KNAP_original_anonymous_standard: 5 items, 11 kg.
    ETR        B4/C4 E1 dev item B4C4-E1-10eea22d0b-V-V2·DC: two "either ... or" statements, "does it follow that the
               sock is blue?"

Members mirrored (the code each tracer follows):

    first_fit_steps       FF (heuristics/coloring.py: first_fit, _assign), with no colour limit
    dsatur_steps          DSATUR (heuristics/coloring.py: dsatur, tie LIST)
    search_steps          SEARCH (heuristics/search.py: search_colouring, chronological backtracking with forward
                          checking; the default IMPOSSIBLE when the node budget runs out)
    min_conflicts_steps   dfb:MIN-CONFLICTS (heuristics/df_b.py: minconflicts_colour_member), one run
    ratio_skip_steps      RATIO-SKIP (heuristics/knapsack.py: sorted_items "RATIO", greedy_take)
    etr_steps             ETR-default (heuristics/etr.py, PyETR 1.0.0's default_procedure_does_it_follow) for
                          supposition-free "either ... or" and categorical statements: Update = the atomic answer
                          (keep the alternatives sharing the most literals with the statement) then Merge
"""

from __future__ import annotations

import gzip
import itertools
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack

REPO = Path(__file__).resolve().parents[2]

COLOURING_ITEM = ("data/items/prereg-2026-12-02/C_E2-COL_dev_s20261202.jsonl.gz", "C-E2-08d1ed0571-COL_FF-vs-LF_BASE")
KNAPSACK_ITEM = ("data/items/dev/AH_E10_dev_s1.jsonl.gz", "AH-E10-240d05a7f3-KNAP-KT-KNAP_original_anonymous_standard")
ETR_ITEM = ("data/items/dev/B4C4_E1_dev_s1.jsonl.gz", "B4C4-E1-10eea22d0b-V-V2·DC")

# Parameters the animations choose, kept here so the tests run the members with the same values.
K3 = 3  # the 3-colour question of C E5 and I E4, put to the colouring item's graph
# Giving up: SEARCH's node budget b, as the I E1-I E4 items list the member (DPLL-LIST-b12). At b = 12 this search gives
# up; without a budget it finds a colouring at node 15. A/H items list b = 20, which this search does not exhaust here.
SEARCH_BUDGET = 12
BUDGET_SOURCE = ("data/items/dev/I_E4_dev_s1.jsonl.gz", "I-E4-4bdf25aa61-a2_G", "DPLL-LIST-b12 (D)")
# Local search: D/F E6's random-start settings for dfb:MIN-CONFLICTS (k = moves); the animation draws its first run.
MIN_CONFLICTS = {"init": "RANDOM", "pick": "RANDOM", "k": 20, "seed": 0}


def load_item(path_and_id: tuple[str, str]) -> dict[str, Any]:
    path, item_id = path_and_id
    with gzip.open(REPO / path, "rt", encoding="utf-8") as fh:
        for line in fh:
            item = json.loads(line)
            if item["item_id"] == item_id:
                return item
    raise KeyError(f"{item_id} not in {path}")


def item_task(path_and_id: tuple[str, str]):
    return load_task(load_item(path_and_id)["instance"])


def colouring_tasks() -> tuple[ColouringTask, ColouringTask]:
    """The colouring item's own task (C E2's question, as few colours as possible) and the same graph with the
    3-colour question (colours 1-3, or IMPOSSIBLE)."""
    task = item_task(COLOURING_ITEM)
    return task, ColouringTask(task.graph, K3, (), task.answer_order)


def smallest_free(used) -> int:
    c = 1
    while c in used:
        c += 1
    return c


# --- first fit (C1) ---------------------------------------------------------------------------------------------------


@dataclass
class FFStep:
    vertex: str
    neighbour_colours: dict[str, int]  # the vertex's already-coloured neighbours (listing order) -> colour
    colour: int
    colouring: dict[str, int]  # after this step


def first_fit_steps(g: Graph, sequence: list[str]) -> list[FFStep]:
    """FF with no colour limit (k = None, "as few colours as possible"): each vertex of `sequence` in turn takes the
    smallest colour that none of its already-coloured neighbours holds, and is never revisited."""
    col: dict[str, int] = {}
    steps = []
    for v in sequence:
        nb = {u: col[u] for u in g.neighbours_listed(v) if u in col}
        col[v] = smallest_free(set(nb.values()))
        steps.append(FFStep(v, nb, col[v], dict(col)))
    return steps


# --- DSATUR (C2) ------------------------------------------------------------------------------------------------------


@dataclass
class DsaturStep:
    saturation: dict[str, int]  # every uncoloured vertex before the choice: distinct colours among its neighbours
    uncoloured_degree: dict[str, int]  # ... and its number of uncoloured neighbours (the first tie-break)
    vertex: str
    decided_by: str  # "saturation", "uncoloured neighbours" or "listing order": the rule that singled it out
    neighbour_colours: dict[str, int]
    colour: int
    colouring: dict[str, int]


def dsatur_steps(g: Graph) -> list[DsaturStep]:
    """DSATUR with the zoo's tie-breaks: the uncoloured vertex whose neighbours hold the most distinct colours, ties to
    the most uncoloured neighbours, then to the earliest in the listing; it takes the first colour that fits."""
    col: dict[str, int] = {}
    steps = []
    while len(col) < g.n:
        free = [v for v in g.vertices if v not in col]
        sat = {v: len({col[u] for u in g.adj[v] if u in col}) for v in free}
        deg = {v: sum(1 for u in g.adj[v] if u not in col) for v in free}
        v = min(free, key=lambda x: (-sat[x], -deg[x], g.position[x]))
        top = [x for x in free if sat[x] == sat[v]]
        if len(top) == 1:
            decided_by = "saturation"
        elif len([x for x in top if deg[x] == deg[v]]) == 1:
            decided_by = "uncoloured neighbours"
        else:
            decided_by = "listing order"
        nb = {u: col[u] for u in g.neighbours_listed(v) if u in col}
        col[v] = smallest_free(set(nb.values()))
        steps.append(DsaturStep(sat, deg, v, decided_by, nb, col[v], dict(col)))
    return steps


# --- truncated search (D): backtracking with forward checking ---------------------------------------------------------


@dataclass
class SearchNode:
    """One node of SEARCH: a decision (the next vertex in the order takes its smallest remaining colour) or a flip (the
    latest decision with an untried colour takes the next one, after a conflict)."""
    kind: str  # "decide" or "flip"
    vertex: str
    colour: int
    forced: list[tuple[str, int]]  # forward checking: vertices left with one colour, assigned in propagation order
    stuck: str | None  # forward checking emptied this vertex's domain: a conflict
    colouring: dict[str, int]  # after the node (at the conflict, the partial state reached)
    domains: dict[str, list[int]]  # remaining colours of every uncoloured vertex after the node
    trail: list[tuple[str, int, list[int]]]  # the decisions on the path after the node: (vertex, colour, untried)
    nodes: int  # nodes used so far, this one included


@dataclass
class SearchRun:
    nodes: list[SearchNode]
    outcome: str  # "found", "budget" (the default answer IMPOSSIBLE) or "refuted"
    colouring: dict[str, int] | None  # found: the colouring; budget: A*, the last conflict-free state
    counts: dict[str, Any] = field(default_factory=dict)  # as search.py's trace: nodes, decisions, flips, ...

    @property
    def answer(self):
        return self.colouring if self.outcome == "found" else "IMPOSSIBLE"


def search_steps(g: Graph, k: int, order: list[str], b: int | None = None) -> SearchRun:
    """search.search_colouring for a plain k-colouring task with a static vertex order (no fixed vertices). Each vertex
    keeps a domain; colouring a vertex removes its colour from its uncoloured neighbours' domains (neighbours in
    listing order, queued, popped last-in first-out); a singleton domain assigns its vertex for free; an empty domain
    is a conflict, and the search flips the latest decision that has an untried colour. Every decision and every flip
    is a node; when the nodes reach the budget b the search stops and answers IMPOSSIBLE, its default."""
    counts = {"nodes": 0, "decisions": 0, "flips": 0, "conflicts": 0, "propagations": 0, "decision_order": []}
    constrained = [v for v in g.vertices if g.degree(v) > 0]
    static = [v for v in order if g.degree(v) > 0]
    listed = {v: g.neighbours_listed(v) for v in g.vertices}
    events: dict[str, Any] = {}

    def colour(col, dom, v, c, queue):
        col[v] = c
        del dom[v]
        for u in listed[v]:
            if u in dom and c in dom[u]:
                dom[u].discard(c)
                queue.append(u)

    def propagate(col, dom, queue):
        while queue:
            v = queue.pop()
            if v not in dom:
                continue
            if not dom[v]:
                events["stuck"] = v
                return col, dom, True
            if len(dom[v]) == 1:
                (c,) = dom[v]
                colour(col, dom, v, c, queue)
                counts["propagations"] += 1
                events["forced"].append((v, c))
        return col, dom, False

    def assign(state, v, c):
        col, dom = dict(state[0]), {x: set(d) for x, d in state[1].items()}
        queue: list[str] = []
        colour(col, dom, v, c, queue)
        return propagate(col, dom, queue)

    col: dict[str, int] = {}
    dom: dict[str, set[int]] = {v: set(range(1, k + 1)) for v in g.vertices}
    events.update(forced=[], stuck=None)
    col, dom, conflict = propagate(col, dom, list(reversed(g.vertices)))
    if events["forced"] or conflict:
        raise NotImplementedError("the animation assumes nothing is forced before the first decision")
    best = col
    trail: list[tuple[str, list[int], tuple]] = []  # (vertex, colours still to try, state before), as search.py
    colour_of: dict[str, int] = {}  # the colour each trail entry currently holds (for the drawing)
    nodes: list[SearchNode] = []
    while True:
        if not conflict and all(v in col for v in constrained):
            return SearchRun(nodes, "found", {v: col.get(v, 1) for v in g.vertices}, counts)
        if b is not None and counts["nodes"] >= b:
            return SearchRun(nodes, "budget", dict(best), counts)
        events.update(forced=[], stuck=None)
        if conflict:
            counts["conflicts"] += 1
            while trail and not trail[-1][1]:
                trail.pop()
            if not trail:
                return SearchRun(nodes, "refuted", None, counts)
            v, rest, before = trail[-1]
            c = rest.pop(0)
            colour_of[v] = c
            col, dom, conflict = assign(before, v, c)
            counts["flips"] += 1
            kind = "flip"
        else:
            v = next(x for x in static if x not in col)
            colours = sorted(dom[v])
            trail.append((v, colours[1:], (col, dom)))
            c = colours[0]
            kind = "decide"
            colour_of[v] = c
            col, dom, conflict = assign((col, dom), v, c)
            counts["decisions"] += 1
            counts["decision_order"].append(v)
        counts["nodes"] += 1
        if not conflict:
            best = col
        nodes.append(SearchNode(kind, v, c, list(events["forced"]), events["stuck"], dict(col),
                                {x: sorted(d) for x, d in dom.items()},
                                [(x, colour_of[x], list(r)) for x, r, _ in trail], counts["nodes"]))


# --- local search (F): MIN-CONFLICTS ----------------------------------------------------------------------------------


@dataclass
class MinConflictsMove:
    conflicts: list[tuple[str, str]]  # edges whose ends share a colour, before the move (edge-list order)
    candidates: list[str]  # the vertices on those edges, in listing order
    vertex: str  # the one picked
    clashes: dict[int, int]  # colour -> how many of the vertex's neighbours hold it
    old: int
    new: int  # its colour after the move (kept when the old colour is among the least-clashing)
    colouring: dict[str, int]


def min_conflicts_steps(g: Graph, k: int, seed: int, moves: int, init: str = "RANDOM",
                        pick: str = "RANDOM") -> tuple[dict[str, int], list[MinConflictsMove]]:
    """One run of dfb:MIN-CONFLICTS (the member's first Monte Carlo run with the same seed): a full colouring (uniform
    random colours, or first fit with each stuck vertex taking its least-clashing colour), then up to `moves` moves.
    Each move picks a vertex on a conflicting edge (uniformly, or the first in the listing) and gives it the colour
    held by the fewest of its neighbours, keeping its colour when that is among the least, else the lowest. Stops when
    no edge conflicts. Returns the initial colouring and the moves."""
    rng = np.random.default_rng(seed)
    col: dict[str, int] = {}
    if init == "FIRST-FIT":
        for v in g.vertices:
            used = Counter(col[u] for u in g.adj[v] if u in col)
            col[v] = min(range(1, k + 1), key=lambda c: (used[c], c))
    elif init == "RANDOM":
        col = {v: int(rng.integers(1, k + 1)) for v in g.vertices}
    else:
        raise ValueError(init)
    start = dict(col)
    steps = []
    for _ in range(moves):
        bad = [(u, v) for u, v in g.edges if col[u] == col[v]]
        if not bad:
            break
        cands = sorted({x for e in bad for x in e}, key=lambda v: g.position[v])
        v = cands[0] if pick == "FIRST" else cands[int(rng.integers(len(cands)))]
        used = Counter(col[u] for u in g.adj[v])
        low = min(used[c] for c in range(1, k + 1))
        old = col[v]
        if used[old] != low:
            col[v] = min(c for c in range(1, k + 1) if used[c] == low)
        steps.append(MinConflictsMove(bad, cands, v, {c: used[c] for c in range(1, k + 1)}, old, col[v], dict(col)))
    return start, steps


def conflicting_edges(g: Graph, col: dict[str, int]) -> list[tuple[str, str]]:
    return [(u, v) for u, v in g.edges if col[u] == col[v]]


# --- knapsack greedy (C1): RATIO-SKIP ---------------------------------------------------------------------------------


@dataclass
class KnapsackStep:
    item: str
    weight: int
    value: int
    load_before: int
    fits: bool
    load_after: int
    chosen: list[str]  # after this step, in the order taken


def ratio_order(k: Knapsack) -> list[int]:
    """Items by value per kilogram, highest first, ties to the earlier listed item."""
    return sorted(range(k.n), key=lambda i: (-k.values[i] / k.weights[i], i))


def ratio_skip_steps(k: Knapsack) -> list[KnapsackStep]:
    """RATIO-SKIP: go down the ratio order and take every item that still fits; never stop early, never go back."""
    load, chosen, steps = 0, [], []
    for i in ratio_order(k):
        fits = load + k.weights[i] <= k.capacity
        before = load
        if fits:
            chosen.append(k.names[i])
            load += k.weights[i]
        steps.append(KnapsackStep(k.names[i], k.weights[i], k.values[i], before, fits, load, list(chosen)))
    return steps


def packings_by_value(k: Knapsack) -> list[tuple[int, int, tuple[str, ...]]]:
    """Every packing that fits, as (value, weight, names), best first (for the runner-up check)."""
    out = []
    for r in range(k.n + 1):
        for combo in itertools.combinations(range(k.n), r):
            w = sum(k.weights[i] for i in combo)
            if w <= k.capacity:
                out.append((sum(k.values[i] for i in combo), w, tuple(k.names[i] for i in combo)))
    return sorted(out, key=lambda t: (-t[0], t[1], t[2]))


# --- ETR (B4e): dropping alternatives ---------------------------------------------------------------------------------

Lit = tuple[str, bool]


def premise_states(f: F.Formula) -> list[frozenset[Lit]]:
    """A statement's alternatives, as etr.view_text writes its view: one state per disjunct of an "either ... or", one
    state for a categorical statement. Other forms (conditionals, ...) are not needed here and fail loudly."""
    if f[0] == "lit":
        return [frozenset([(f[1], f[2])])]
    if f[0] == "and" and all(g[0] == "lit" for g in f[1]):
        return [frozenset((g[1], g[2]) for g in f[1])]
    if f[0] == "or":
        return [premise_states(d)[0] for d in f[1]]
    raise NotImplementedError(f"no tracer for statements of the form {f[0]!r}")


def contradictory(state: frozenset[Lit]) -> bool:
    return any((a, not p) in state for a, p in state)


@dataclass
class EtrUpdate:
    statement: int  # 0-based index into the statements as read in this pass
    before: list[frozenset[Lit]]  # the alternatives held before the statement
    incoming: list[frozenset[Lit]]  # the statement's own alternatives
    overlap: dict[frozenset[Lit], int]  # literals each held alternative shares with the statement
    kept: list[frozenset[Lit]]  # the answer step: the alternatives with the largest overlap
    dropped: list[frozenset[Lit]]
    after: list[frozenset[Lit]]  # Merge: each kept alternative joined with each of the statement's alternatives


@dataclass
class EtrPass:
    order: list[int]  # statement indices in reading order
    updates: list[EtrUpdate]
    final: list[frozenset[Lit]]  # after the final step removes contradictory alternatives
    verdict: str  # "YES" if the probe holds in every final alternative, else "NO"


def _canonical(states) -> list[frozenset[Lit]]:
    return sorted(set(states), key=lambda s: sorted((a, not p) for a, p in s))


def etr_pass(premises: list[F.Formula], probe: Lit, order: list[int]) -> EtrPass:
    """One pass of PyETR's basic step over supposition-free statements, then the yes/no query for a literal probe."""
    held = [frozenset()]
    updates = []
    for i in order:
        incoming = premise_states(premises[i])
        mentioned = frozenset().union(*incoming)
        overlap = {s: len(s & mentioned) for s in held}
        top = max(overlap.values())
        kept = [s for s in held if overlap[s] == top]
        dropped = [s for s in held if overlap[s] != top]
        after = _canonical(s | d for s in kept for d in incoming)
        updates.append(EtrUpdate(i, held, incoming, overlap, kept, dropped, after))
        held = after
    final = [s for s in held if not contradictory(s)]
    verdict = "YES" if final and all(probe in s for s in final) else "NO"
    return EtrPass(order, updates, final, verdict)


def etr_steps(premises: list[F.Formula], probe: F.Formula) -> list[EtrPass]:
    """ETR-default's yes/no procedure: a pass in the listed order; if it does not answer YES, a second pass with the
    statements reversed, whose verdict is final."""
    if probe[0] != "lit":
        raise NotImplementedError("the tracer handles a single-literal probe")
    lit = (probe[1], probe[2])
    first = etr_pass(premises, lit, list(range(len(premises))))
    if first.verdict == "YES":
        return [first]
    return [first, etr_pass(premises, lit, list(reversed(range(len(premises)))))]


def all_alternatives(premises: list[F.Formula]) -> list[frozenset[Lit]]:
    """The contrast: every statement's alternatives joined with no answer step (nothing dropped), contradictory joins
    removed. For a literal probe, it follows exactly when it is in every one of these."""
    held = [frozenset()]
    for p in premises:
        held = _canonical(s | d for s in held for d in premise_states(p))
    return [s for s in held if not contradictory(s)]
