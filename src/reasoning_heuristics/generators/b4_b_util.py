"""Shared pieces of the B4/C4 E6 and E7 generators (tag b4-b): name pools, the CSP prompt
renderers, the solution-set channels, and the independent design checks.

Prompts follow the example library's E6 wording (B4/C4 question library, E6a-E6c), with one
change: the final JSON line uses the repo's existing formats so the scorer parses it unchanged.
Exams go to numbered days ("col_json": {"possible": ..., "assignment": {exam: day number}}),
switch panels answer "sat_json" ({"satisfiable": ..., "assignment": {switch: true/false}}). The
library's {"schedule": {exam: "Monday"}} and {"on": [...]} formats would need new scorer parsers.

SAT rendering convention (the zoo's BICOND-SAT and ONLINE-CLAUSE read it from the clause shape):
- (-x, y): "If the X switch is on, then the Y switch is on." (one negative, one positive literal)
- (a, b, c), all positive: "At least one of the A, B and C switches is on."
- (-x, -y): "The X and Y switches are not both on." (symmetric, so BICOND-SAT adds no converse)
- (-x,): "The X switch is off."
Literals are stored in wording order.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics.generators.common import Channel, SetSpec, uniform_fill, witness_channel
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.coloring.render import NUMBER_WORDS
from reasoning_heuristics.problems.sat.cnf import CNF

COL_FORMAT = "col_json"
SAT_FORMAT = "sat_json"

# School subjects (one word each; the regex-digit-split proxy counts each as one token).
EXAMS = tuple("""Algebra Anatomy Art Astronomy Biology Botany Calculus Chemistry Dance Drama Economics Ethics French
Geography Geology German Greek History Italian Latin Law Logic Music Physics Poetry Politics Russian Spanish
Statistics Zoology""".split())
# Switch names (one word each).
SWITCHES = tuple("""Amber Ash Birch Brass Cedar Cobalt Copper Coral Dune Ember Fern Flint Frost Garnet Granite Hazel
Ivory Jade Lime Maple Moss Oak Onyx Opal Pearl Pine Quartz Ruby Rust Sage Slate Steel Topaz Umber Willow""".split())
TEACHER = "Dr. Okafor"


def draw_names(rng, pool: tuple[str, ...], n: int) -> list[str]:
    """n distinct names from the pool, in alphabetical order (the list order of the prompt)."""
    if n > len(pool):
        raise ValueError(f"the name pool has {len(pool)} names, {n} needed")
    return sorted(pool[i] for i in rng.choice(len(pool), n, replace=False))


def count_word(n: int) -> str:
    return NUMBER_WORDS[n].lower() if n in NUMBER_WORDS else str(n)


def _and_list(xs: list[str]) -> str:
    return ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else xs[0]


# --- colouring prompts (E6a, E6b) --------------------------------------------------------------------


def comention_sentence(framing: str, pair: tuple[str, str]) -> str:
    a, b = pair
    if framing == "exams":
        return f"{a} and {b} were both written by {TEACHER}."
    if framing == "graph":
        return f"Note: {a} and {b} were both added to the graph on the same day."
    raise ValueError(framing)


def render_colouring(g: Graph, k: int, framing: str = "exams", sentence: str | None = None,
                     position: str | None = None) -> str:
    """The exam-scheduling (or plain graph) prompt; `sentence` is placed right after the opening
    lines ("early") or right after the conflict list ("late")."""
    if (sentence is None) != (position is None) or position not in (None, "early", "late"):
        raise ValueError(f"sentence/position mismatch: {sentence!r} at {position!r}")
    if framing == "exams":
        days = _and_list([f"day {i}" for i in range(1, k + 1)])
        head = [f"A school must schedule {count_word(g.n)} exams ({', '.join(g.vertices)}) into {count_word(k)} days: "
                f"{days}. Two exams that share a student cannot be on the same day."]
        listing = ["These pairs of exams share a student:"] + [f"- {u} and {v}" for u, v in g.edges]
        tail = ["Assign each exam to a day so that no two exams sharing a student are on the same day, or say that it "
                "is impossible.",
                "Think it through as carefully as you need. Finish with one line of JSON: either "
                '{"possible": true, "assignment": {"<exam>": <day number>, ...}} with every exam, or '
                '{"possible": false, "assignment": null} if it is impossible.']
    elif framing == "graph":
        head = [f"Colour the vertices {', '.join(g.vertices)} of a graph with at most {k} colours (1-{k}) so that the "
                "two ends of every edge get different colours."]
        listing = ["Edges:"] + [f"- {u} – {v}" for u, v in g.edges]
        tail = ["Colour every vertex, or say that it is impossible.",
                "Think it through as carefully as you need. Finish with one line of JSON: either "
                '{"possible": true, "colouring": {"<vertex>": <colour>, ...}} with every vertex, or '
                '{"possible": false, "colouring": null} if it is impossible.']
    else:
        raise ValueError(framing)
    lines = head + ([sentence] if position == "early" else []) + listing + ([sentence] if position == "late" else [])
    return "\n".join(lines) + "\n\n" + "\n".join(tail)


def closing_edges(g: Graph) -> list[tuple[str, str]]:
    """Edges, in list order, both of whose ends appeared in an earlier edge (ONLINE-FIRST-FIT can
    only violate these)."""
    seen: set[str] = set()
    out = []
    for u, v in g.edges:
        if u in seen and v in seen:
            out.append((u, v))
        seen.update((u, v))
    return out


def colouring_set(g: Graph, k: int, extra: list[tuple[str, str]], label: str, limit: int) -> SetSpec | None:
    """Proper colourings with at most k colours of g plus the `extra` pairs (as partitions), or
    None when there are none (the member then answers IMPOSSIBLE deterministically)."""
    gg = Graph(g.vertices, g.edges + tuple(e for e in extra if not g.has_edge(*e)))
    parts = G.enumerate_partitions(gg, k, limit)
    if parts is None:
        raise OverflowError(f"more than {limit} partitions")
    if not parts:
        return None
    params: dict[str, Any] = {"graph": "stated", "colours": k, "exactly": False}
    desc = f"proper colouring with at most {k} colours"
    if extra:
        params["extra_edges"] = [list(e) for e in extra]
        desc += " that also separates " + ", ".join(f"{u} and {v}" for u, v in extra) + f" ({label})"
    solution = answer_key("coloring", G.masks_to_colouring(gg, parts[0])) if len(parts) == 1 else None
    return SetSpec("colouring", params, len(parts), desc, solution)


def random_fill_mass(g: Graph, k: int, limit: int) -> float:
    """The share of the k^n colourings with colours 1..k that are proper: RANDOM's mass on valid
    answers, which its uniform fill files under other (common.FILL_MAX bounds it)."""
    import math

    parts = G.enumerate_partitions(g, k, limit)
    if parts is None:
        raise OverflowError(f"more than {limit} partitions")
    return sum(math.perm(k, len(p)) for p in parts) / k ** g.n


def colouring_channel(task, exact: SetSpec, add: SetSpec | None) -> Channel:
    """EXACT and ADD-CONSTRAINT set-valued (ADD's set lies inside EXACT's), RANDOM a uniform fill,
    IMPOSSIBLE always a class."""
    g = task.graph
    sv = {"EXACT": exact, "RANDOM": uniform_fill(f"uniform over the {task.k}^{g.n} colourings with colours 1..{task.k}",
                                                 task.k, g.n)}
    overlaps = {}
    if add is not None:
        sv["ADD-CONSTRAINT"] = add
        overlaps[("ADD-CONSTRAINT", "EXACT")] = add.size
    return witness_channel("coloring", sv, task, values=("IMPOSSIBLE",), overlaps=overlaps)


# --- SAT prompts (E6c) -----------------------------------------------------------------------------


def rule_text(cnf: CNF, clause: tuple[int, ...]) -> str:
    names = [cnf.name(l) for l in clause]
    if len(clause) == 1 and clause[0] < 0:
        return f"The {names[0]} switch is off."
    if len(clause) == 2 and clause[0] < 0 < clause[1]:
        return f"If the {names[0]} switch is on, then the {names[1]} switch is on."
    if len(clause) == 2 and clause[0] < 0 and clause[1] < 0:
        return f"The {names[0]} and {names[1]} switches are not both on."
    if all(l > 0 for l in clause) and len(clause) >= 2:
        return f"At least one of the {_and_list(names)} switches is on."
    raise ValueError(f"clause {clause} has no rendering in the switch-panel convention")


def render_panel(cnf: CNF) -> str:
    rules = "\n".join(f"{i}. {rule_text(cnf, c)}" for i, c in enumerate(cnf.clauses, 1))
    return (f"A control panel has {count_word(cnf.n)} switches: {', '.join(cnf.var_names)}. These rules must all hold:\n"
            f"{rules}\n\n"
            "Find a setting of the switches (each on or off) that satisfies every rule, or say that it is impossible.\n"
            "Think it through as carefully as you need. Finish with one line of JSON: either "
            '{"satisfiable": true, "assignment": {"<switch>": true, ...}} giving every switch (true = on, false = off), '
            'or {"satisfiable": false, "assignment": null} if it is impossible.')


def converse_clauses_json(cnf: CNF) -> list[list[list[Any]]]:
    """The converses BICOND-SAT adds, as rule_assignment's `extra_clauses` ([[name, value], ...])."""
    from reasoning_heuristics.heuristics.b4_b import implications

    return [[[cnf.var_names[y - 1], False], [cnf.var_names[x - 1], True]] for x, y in implications(cnf)]


def sat_channel(task, n_exact: int, n_bicond: int) -> Channel:
    """EXACT uniform over the models; BICOND-SAT uniform over the models of the converse closure
    (a subset) when it is satisfiable; UNSAT always a class."""
    from reasoning_heuristics.heuristics.b4_b import converse_closure
    from reasoning_heuristics.problems.sat import cnf as S

    def unique(cnf: CNF) -> str:
        return answer_key("sat", S.solve(cnf))

    sv = {"EXACT": SetSpec("assignment", {"cnf": "stated"}, n_exact, "satisfying assignment",
                           unique(task.cnf) if n_exact == 1 else None)}
    overlaps = {}
    if n_bicond:
        closed = converse_closure(task.cnf)
        sv["BICOND-SAT"] = SetSpec("assignment", {"cnf": "stated", "extra_clauses": converse_clauses_json(task.cnf)},
                                   n_bicond, "satisfying assignment that also satisfies every converse rule",
                                   unique(closed) if n_bicond == 1 else None)
        overlaps[("BICOND-SAT", "EXACT")] = n_bicond
    return witness_channel("sat", sv, task, values=("UNSAT",), overlaps=overlaps)


# --- Schaefer's tractable classes (E6c) --------------------------------------------------------------
#
# Schaefer (1978): satisfiability over a set of constraint types is decidable in polynomial time if
# every constraint is 0-valid, or every one is 1-valid, Horn, dual-Horn, bijunctive (2-CNF) or
# affine, and NP-complete otherwise. For a clause read as a relation over its own switches these
# are syntactic (the tests check them against the closure properties that define the classes).

SCHAEFER_CLASSES = {
    "0-valid": lambda c: any(l < 0 for l in c),          # all switches off satisfies it
    "1-valid": lambda c: any(l > 0 for l in c),          # all switches on satisfies it
    "Horn": lambda c: sum(l > 0 for l in c) <= 1,
    "dual-Horn": lambda c: sum(l < 0 for l in c) <= 1,
    "2-CNF": lambda c: len(c) <= 2,
    "affine": lambda c: len(c) == 1,                     # a clause of 2+ literals is not an affine relation
}


def schaefer_classes(clauses) -> list[str]:
    """The tractable classes that contain every clause (all of them for no clauses)."""
    return [name for name, ok in SCHAEFER_CLASSES.items() if all(ok(c) for c in clauses)]


def propagated_groups(clauses) -> list[list[tuple[int, ...]]]:
    """The clauses that unit propagation (to a fixpoint) leaves open, without their false literals,
    in connected groups (clauses linked through shared switches), in clause order. Raises on a
    propagation conflict."""
    values: dict[int, bool] = {}
    changed = True
    while changed:
        changed = False
        for c in clauses:
            if any(values.get(abs(l)) == (l > 0) for l in c):
                continue
            open_lits = [l for l in c if abs(l) not in values]
            if not open_lits:
                raise ValueError(f"unit propagation falsifies {c}")
            if len(open_lits) == 1:
                values[abs(open_lits[0])] = open_lits[0] > 0
                changed = True
    rest = [tuple(l for l in c if abs(l) not in values) for c in clauses
            if not any(values.get(abs(l)) == (l > 0) for l in c)]
    parent: dict[int, int] = {}

    def root(x: int) -> int:
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x

    for c in rest:
        for l in c[1:]:
            parent[root(abs(l))] = root(abs(c[0]))
    groups: dict[int, list[tuple[int, ...]]] = {}
    for c in rest:
        groups.setdefault(root(abs(c[0])), []).append(c)
    return list(groups.values())


def outside_tractable_classes(clauses) -> bool:
    """The panel is in none of Schaefer's tractable classes, and after unit propagation some
    connected group of the remaining rules still is in none (so no class's algorithm solves it
    directly, even after propagation and splitting into independent parts)."""
    return not schaefer_classes(clauses) and any(not schaefer_classes(g) for g in propagated_groups(clauses))


# --- the validator path's design checks -------------------------------------------------------------
#
# These use validate.independent's own readers and CaDiCaL (no generator or zoo code), so the
# designed properties (forced pair, free pair, converse closure) are confirmed by a second path.


def independent_colourable(instance: dict[str, Any], k: int, extra: list[tuple[str, str]] = ()) -> bool:
    from reasoning_heuristics.validate import independent as I

    vertices, edges = I._graph(instance)
    return I._colourable(vertices, edges | {frozenset(e) for e in extra}, k, {})


def independent_partitions(instance: dict[str, Any], k: int, extra: list[tuple[str, str]] = ()) -> int:
    from reasoning_heuristics.validate import independent as I

    vertices, edges = I._graph(instance)
    return I._count_partitions(vertices, edges | {frozenset(e) for e in extra}, k)


def independent_closure(instance: dict[str, Any]) -> tuple[bool, int]:
    """(satisfiable, model count) of the stated formula plus the converse of every clause with one
    negative and one positive literal, read from the raw instance by the validator's code."""
    from reasoning_heuristics.validate import independent as I

    n, _, stated, fixed = I._cnf(instance)
    extra = []
    for c in stated:
        if len(c) == 2 and (c[0] < 0) != (c[1] < 0):
            neg, pos = (c[0], c[1]) if c[0] < 0 else (c[1], c[0])
            extra.append([-pos, -neg])
    clauses = stated + extra
    return I._solve(clauses, fixed), I._count_models(n, clauses, fixed)


def independent_polytime_classes(instance: dict[str, Any]) -> dict[str, list]:
    """Schaefer's tractable classes of the stated panel, and of each connected group of rules left
    after unit propagation, on the clauses as validate.independent reads them from the raw instance."""
    from reasoning_heuristics.validate import independent as I

    _, _, stated, fixed = I._cnf(instance)
    if fixed:
        raise ValueError("a switch panel with fixed switches")
    return {"panel": schaefer_classes(stated), "after_propagation": [schaefer_classes(g) for g in propagated_groups(stated)]}
