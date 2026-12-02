"""Cross-formalism members for I E4 and I E5 (written by agent xf-b for E4-E6; trimmed in the
second pass, 2026-12-02, when E4-E6 moved onto the convention of E1-E3: every encoding of a base is
one canonical task, so the find members are xf_a.py's and the transport wrappers are gone).

What is left:

- the direct encoding read back from a clause or premise list (`Struct`, `Encoded`, `decode`,
  `View`): variable index = rank of the vertex in label order x 3 + colour; clause order UNIT
  (precolouring), ALO (at least one colour), AMO (at most one), CONF (one per edge and colour, the
  earlier-listed endpoint first). Decoding fails loudly if the clauses are not a direct encoding;
- I E4's statement-drop perception noise (`XF-PERCEPTION-NOISE`, I doc fact 6);
- I E5's backbone members on the entailment task "does vertex w have colour c in every colouring
  that keeps the fixed colours?": EXACT, WP-t singleton propagation, the READ / counter-model (CM)
  members, the B4 restrictions FIRST and BICOND and the C4 ONL on the encoding's premise form, and
  SAMPLE-m.

Readings:
- I E5 poses one task in every encoding: the direct encoding's clauses as premises ("if a then not
  b" over atoms `v37.2`). FIRST and ONL read the encoding's surface form, given as `params["form"]`:
  "L" (premise form, G, S and L: only the at-least-one premises are disjunctions, a conditional's
  alternatives are {a, not b} and {not a}) or "C" (clause form, C: every clause is a disjunction of
  its literals). BICOND reads every binary negative clause as "if a then not b" and adds the
  converse (a or b), whatever the surface (C has no direction, so it is transported via L).
- Backbone READ / CM members: READ builds one colouring (-INFEAS, so it always completes) and reads
  the query off it; CM tries to build a counter-example (query colour forbidden) and answers YES when
  that construction dead-ends.
"""

from __future__ import annotations

import itertools
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from pysat.solvers import Solver

from reasoning_heuristics.heuristics import coloring, entailment  # noqa: F401  (registers the inner members)
from reasoning_heuristics.heuristics.base import Prediction, member, run
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask
from reasoning_heuristics.problems.coloring.graph import Graph, label_key
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.sat.cnf import CNF

K = 3
SOLVER = "g4"  # Glucose 4 on the generator path (the validators use CaDiCaL)
COL, ENT = "coloring", "entailment"

# --- the direct encoding ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Struct:
    """The colouring instance behind an encoding, in that encoding's own orders."""

    vertices: tuple[str, ...]  # listing order = first-mention order of the clauses
    edges: tuple[tuple[str, str], ...]  # edge order; each edge's earlier-listed endpoint first
    fixed: tuple[tuple[str, int], ...]  # precolouring, in listing order
    lam: tuple[str, ...]  # label order λ (= variable-index order)
    k: int = K

    @property
    def graph(self) -> Graph:
        return Graph(self.vertices, self.edges)


class Encoded:
    """A direct encoding: clauses over variables 1..n·k with their kinds and the (vertex, colour) map."""

    def __init__(self, st: Struct, names: tuple[str, ...] | None = None):
        k = st.k
        rank = {v: i for i, v in enumerate(st.lam)}
        self.st = st
        self.var_of = {(v, c): rank[v] * k + c for v in st.vertices for c in range(1, k + 1)}
        self.vc_of = {i: vc for vc, i in self.var_of.items()}
        n_vars = len(st.vertices) * k
        width = 2 if n_vars < 100 else 3
        self.names = names or tuple(f"x{i:0{width}d}" for i in range(1, n_vars + 1))
        clauses: list[tuple[int, ...]] = []
        kinds: list[str] = []
        for v, c in st.fixed:
            clauses.append((self.var_of[(v, c)],))
            kinds.append("UNIT")
        for v in st.vertices:
            clauses.append(tuple(self.var_of[(v, c)] for c in range(1, k + 1)))
            kinds.append("ALO")
        for v in st.vertices:
            for c1, c2 in itertools.combinations(range(1, k + 1), 2):
                clauses.append((-self.var_of[(v, c1)], -self.var_of[(v, c2)]))
                kinds.append("AMO")
        for u, v in st.edges:
            for c in range(1, k + 1):
                clauses.append((-self.var_of[(u, c)], -self.var_of[(v, c)]))
                kinds.append("CONF")
        self.clauses = tuple(clauses)
        self.kinds = tuple(kinds)

    @property
    def cnf(self) -> CNF:
        return CNF(self.names, self.clauses)


def struct_of_graph(g: Graph, fixed: tuple[tuple[str, int], ...] = (), k: int = K) -> Struct:
    pos = g.position
    edges = tuple((u, v) if pos[u] < pos[v] else (v, u) for u, v in g.edges)
    fx = tuple(sorted(fixed, key=lambda vc: pos[vc[0]]))
    return Struct(tuple(g.vertices), edges, fx, tuple(g.label_order()), k)


Lit = tuple[str, bool]  # (atom name, sign)


def decode(clauses: list[tuple[Lit, ...]], k: int = K) -> tuple[Struct, dict[str, tuple[str, int]]]:
    """Read a direct encoding back: (the structure in the clauses' own orders, atom -> (vertex,
    colour)). Atoms named `<vertex>.<colour>` keep their vertex name; other atoms (x01, ...) give
    vertices w01, w02, ... in label order (the order of their smallest atom). Raises ValueError when
    the clauses are not exactly the direct encoding of a k-colouring instance."""
    groups = [[a for a, _ in c] for c in clauses if len(c) == k and all(s for _, s in c)]
    atoms = [a for g in groups for a in g]
    if len(set(atoms)) != len(atoms):
        raise ValueError("an atom occurs in two at-least-one clauses")
    dotted = all(a.rsplit(".", 1)[-1] == str(i + 1) and "." in a for g in groups for i, a in enumerate(g)) and \
        all(len({a.rsplit(".", 1)[0] for a in g}) == 1 for g in groups)
    if dotted:
        names = [g[0].rsplit(".", 1)[0] for g in groups]
        lam = sorted(names, key=label_key)
    else:
        order = sorted(range(len(groups)), key=lambda i: min(label_key(a) for a in groups[i]))
        width = 2 if len(groups) < 100 else 3
        names = [""] * len(groups)
        for r, i in enumerate(order):
            names[i] = f"w{r + 1:0{width}d}"
        lam = [names[i] for i in order]
    vc = {a: (names[i], c + 1) for i, g in enumerate(groups) for c, a in enumerate(g)}
    fixed: list[tuple[str, int]] = []
    edges: list[tuple[str, str]] = []
    seen: set[frozenset] = set()
    for c in clauses:
        if any(a not in vc for a, _ in c):
            raise ValueError(f"clause {c} mentions an atom outside every at-least-one clause")
        if len(c) == 1 and c[0][1]:
            fixed.append(vc[c[0][0]])
        elif len(c) == 2 and not c[0][1] and not c[1][1]:
            (u, cu), (v, cv) = vc[c[0][0]], vc[c[1][0]]
            if u != v:
                if cu != cv:
                    raise ValueError(f"conflict clause {c} joins different colours")
                if frozenset((u, v)) not in seen:
                    seen.add(frozenset((u, v)))
                    edges.append((u, v))
    st = Struct(tuple(names), tuple(edges), tuple(fixed), tuple(lam), k)
    enc = Encoded(st)
    want = Counter(frozenset((enc.vc_of[abs(l)], l > 0) for l in cl) for cl in enc.clauses)
    got = Counter(frozenset((vc[a], s) for a, s in cl) for cl in clauses)
    if want != got:
        raise ValueError("the clauses are not the direct encoding of a colouring instance")
    pos = {v: i for i, v in enumerate(st.vertices)}
    if any(pos[u] > pos[v] for u, v in st.edges):
        raise ValueError("a conflict clause names its later-mentioned vertex first")
    return st, vc


def premise_clause(p: tuple) -> tuple[Lit, ...]:
    """A premise of an I-vertical instance as a clause: a literal, a disjunction of literals, or
    `if a then (not) b`."""
    if p[0] == "lit":
        return ((p[1], p[2]),)
    if p[0] == "or" and all(d[0] == "lit" for d in p[1]):
        return tuple((d[1], d[2]) for d in p[1])
    if p[0] == "if" and p[1][0] == "lit" and p[2][0] == "lit":
        return ((p[1][1], not p[1][2]), (p[2][1], p[2][2]))
    raise ValueError(f"not a clause-shaped premise: {p}")


def clause_form(task: EntailmentTask) -> EntailmentTask:
    """The task with every premise written as the clause it states (`if a then not b` -> `not a or not
    b`, literal order kept): the clause-form surface of the C encoding."""
    def clause(p: tuple) -> tuple:
        lits = premise_clause(p)
        return F.lit(*lits[0]) if len(lits) == 1 else ("or", tuple(F.lit(a, s) for a, s in lits))

    return EntailmentTask(tuple(clause(p) for p in task.premises), task.probe, task.fmt, task.options, task.reading)


@lru_cache(maxsize=512)
def view(task: Any) -> "View":
    return View(task)


class View:
    """Both readings of one task: the colouring structure and the clause list (in the task's clause
    order, variables numbered 1..N with `names`)."""

    def __init__(self, task: Any):
        self.task = task
        if isinstance(task, ColouringTask):
            if task.k != K or task.complement or task.target is not None:
                raise ValueError("I-vertical tasks are plain 3-colouring tasks")
            self.st = struct_of_graph(task.graph, task.fixed)
            self.enc = Encoded(self.st)
            self.names = self.enc.names
            self.clauses = self.enc.clauses
            self.vc = {self.names[i - 1]: vc for i, vc in self.enc.vc_of.items()}
            self.form = "L"
        elif isinstance(task, EntailmentTask):
            if task.fmt != "YN" or task.reading != "standard" or task.probe is None or task.probe[0] != "lit":
                raise ValueError("I-vertical entailment tasks ask whether one atom follows")
            lits = [premise_clause(p) for p in task.premises]
            self.names = tuple(dict.fromkeys(a for c in lits for a, _ in c))
            index = {a: i + 1 for i, a in enumerate(self.names)}
            self.clauses = tuple(tuple(index[a] if s else -index[a] for a, s in c) for c in lits)
            self.st, self.vc = decode(lits)
            forms = {p[0] for p in task.premises if p[0] != "lit" and len(premise_clause(p)) == 2}
            if forms not in ({"if"}, {"or"}):
                raise ValueError(f"binary premises mix forms {forms}")
            self.form = "L" if forms == {"if"} else "C"
            if not task.probe[2] or task.probe[1] not in self.vc:
                raise ValueError("the probe must be a positive atom of the encoding")
            self.query = self.vc[task.probe[1]]
        else:
            raise TypeError(type(task))
        self.var_of = {vc: i + 1 for i, name in enumerate(self.names) for vc in [self.vc[name]]}

    @property
    def cnf(self) -> CNF:
        return CNF(tuple(self.names), tuple(self.clauses))

    def colouring_task(self) -> ColouringTask:
        return ColouringTask(self.st.graph, K, self.st.fixed)


# --- clause helpers ---------------------------------------------------------------------------------


def _status(c: tuple[int, ...], values: dict[int, bool]) -> tuple[str, list[int]]:
    open_lits = []
    for l in c:
        v = values.get(abs(l))
        if v is None:
            open_lits.append(l)
        elif v == (l > 0):
            return "sat", []
    return ("falsified", []) if not open_lits else ("open", open_lits)


def uc_run(clauses: tuple[tuple[int, ...], ...], n: int, free: list[int], abort: bool,
           start: dict[int, bool] | None = None) -> tuple[dict[int, bool] | None, dict[str, Any]]:
    """C §1.3 UC-DET: the first unit clause in clause order sets its literal; with no unit clause the
    first free variable in `free` is set true. -ABORT: None at a falsified clause; otherwise a
    falsified clause is passed over (the READ variant always completes)."""
    values = dict(start or {})
    trace: dict[str, Any] = {"commit_order": [], "forced": 0, "dead_end": None}
    while True:
        unit = None
        for i, c in enumerate(clauses):
            state, lits = _status(c, values)
            if state == "falsified":
                if trace["dead_end"] is None:
                    trace["dead_end"] = f"C{i + 1}"
                if abort:
                    return None, trace
                continue
            if state == "open" and len(lits) == 1:
                unit = lits[0]
                break
        if unit is not None:
            values[abs(unit)] = unit > 0
            trace["forced"] += 1
            trace["commit_order"].append(abs(unit))
            continue
        rest = [v for v in free if v not in values]
        if not rest:
            return {v: values.get(v, False) for v in range(1, n + 1)}, trace
        values[rest[0]] = True
        trace["commit_order"].append(rest[0])


def unit_propagate_seq(clauses, values: dict[int, bool]) -> tuple[dict[int, bool], bool]:
    """Sequential UP to a fixpoint, the first unit clause in clause order first. (values, ok)."""
    values = dict(values)
    while True:
        unit = None
        for c in clauses:
            state, lits = _status(c, values)
            if state == "falsified":
                return values, False
            if state == "open" and len(lits) == 1:
                unit = lits[0]
                break
        if unit is None:
            return values, True
        values[abs(unit)] = unit > 0


def _kinds(vw: View) -> list[str]:
    out = []
    for c in vw.clauses:
        if len(c) == 1:
            out.append("UNIT")
        elif all(l > 0 for l in c):
            out.append("ALO")
        else:
            u, v = (vw.vc[vw.names[abs(l) - 1]][0] for l in c)
            out.append("AMO" if u == v else "CONF")
    return out


def first_clauses(vw: View, form: str) -> list[tuple[int, ...]]:
    """B4 FIRST: every disjunctive premise read as its first disjunct. Premise form: only the
    at-least-one premises are disjunctions; clause form: every clause is."""
    kinds = _kinds(vw)
    return [(c[0],) if (form == "C" or kind == "ALO") else tuple(c) for c, kind in zip(vw.clauses, kinds)]


def bicond_clauses(vw: View) -> list[tuple[int, ...]]:
    """B4 BICOND: 'if a then not b' read as 'a iff not b', i.e. the converse clause (a or b) added
    for every binary negative clause."""
    out = [tuple(c) for c in vw.clauses]
    out += [(abs(c[0]), abs(c[1])) for c in vw.clauses if len(c) == 2 and c[0] < 0 and c[1] < 0]
    return out


def solve_clauses(clauses, assumptions: list[int] = ()) -> list[int] | None:
    with Solver(name=SOLVER, bootstrap_with=[list(c) for c in clauses]) as s:
        if not s.solve(assumptions=list(assumptions)):
            return None
        return s.get_model()


def _form(params: dict[str, Any], vw: View) -> str:
    form = params.get("form", vw.form)
    if form not in ("C", "L"):
        raise ValueError(f"unknown surface form {form!r}")
    return form


# --- perception noise: each statement dropped ---------------------------------------------------------


def _statements(vw: View, which: str) -> list[list[tuple[int, ...]]]:
    """The encoding's statements as groups of clauses: one per edge (with the at-least-one and
    at-most-one clauses always kept) or one per clause."""
    if which == "clauses":
        return [[c] for c in vw.clauses]
    if which == "edges":
        kinds = _kinds(vw)
        keep = [c for c, kd in zip(vw.clauses, kinds) if kd != "CONF"]
        by_edge: dict[frozenset, list] = {}
        for c, kd in zip(vw.clauses, kinds):
            if kd == "CONF":
                key = frozenset(vw.vc[vw.names[abs(l) - 1]][0] for l in c)
                by_edge.setdefault(key, []).append(c)
        return [keep] + [g for g in by_edge.values()]  # the first group is never dropped (see below)
    raise ValueError(which)


def perception_noise(vw: View, params: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    """I doc fact 6: each statement (an edge on a graph surface, a clause on a clausal one) is
    dropped with probability p, then the misread instance is solved exactly. Returns P(the misread
    instance has a solution), by `runs` Monte Carlo runs with a fixed seed."""
    if solve_clauses(vw.clauses) is not None:
        raise ValueError("statement-drop perception noise is modelled on instances with no solution only "
                         "(on a solvable one its witness would need the misread instance's solutions)")
    p, runs = params.get("p", 0.03), params.get("runs", 1000)
    which = params["statements"]
    groups = _statements(vw, which)
    always = groups[0] if which == "edges" else []
    droppable = groups[1:] if which == "edges" else groups
    rng = np.random.default_rng(params.get("seed", 0))
    drops = rng.random((runs, len(droppable))) < p
    sat = 0
    cache: dict[bytes, bool] = {}
    for row in drops:
        key = np.packbits(row).tobytes()
        if key not in cache:
            kept = always + [c for g, d in zip(droppable, row) if not d for c in g]
            cache[key] = solve_clauses(kept) is not None
        sat += cache[key]
    return sat / runs, {"p": p, "runs": runs, "statements": which, "n_statements": len(droppable)}


@member("XF-PERCEPTION-NOISE", "nuisance", COL, "a dropped statement (an edge, or one clause of the statement list) "
        "predicts where the answer goes wrong", deterministic=False)
def xf_pn_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    q, trace = perception_noise(view(task), params)
    return Prediction(None, trace, {"IMPOSSIBLE": 1 - q, "_other": q})


# --- backbone (E5) members: does the query (w, c) hold in every colouring? ------------------------------


def colourings(st: Struct, forbid: dict[str, set[int]] | None = None) -> list[dict[str, int]]:
    """Every proper k-colouring extending the precolouring (labelled), by backtracking in listing order."""
    g = st.graph
    fixed = dict(st.fixed)
    forbid = forbid or {}
    col: dict[str, int] = {}
    out: list[dict[str, int]] = []

    def rec(i: int) -> None:
        if i == len(st.vertices):
            out.append(dict(col))
            return
        v = st.vertices[i]
        for c in ([fixed[v]] if v in fixed else range(1, st.k + 1)):
            if c in forbid.get(v, ()) or any(col.get(u) == c for u in g.adj[v]):
                continue
            col[v] = c
            rec(i + 1)
            del col[v]

    rec(0)
    return out


def wp_domains(st: Struct, t: int) -> tuple[dict[str, set[int]], bool]:
    """E/B1 WP-t on a colouring: singleton propagation for t synchronous rounds (a vertex whose
    domain is one colour removes it from its neighbours' domains). (domains, conflict?)."""
    g = st.graph
    fixed = dict(st.fixed)
    dom = {v: ({fixed[v]} if v in fixed else set(range(1, st.k + 1))) for v in st.vertices}
    for _ in range(t):
        new = {v: set(s) for v, s in dom.items()}
        for v in st.vertices:
            for u in g.adj[v]:
                if len(dom[u]) == 1:
                    new[v] -= dom[u]
        if new == dom:
            break
        dom = new
        if any(not s for s in dom.values()):
            return dom, True
    return dom, any(not s for s in dom.values())


def _yes(b: bool) -> str:
    return "YES" if b else "NO"


@member("XF-EXACT", "null", ENT, "case analysis that covers every colouring of the relevant vertices, or a refutation of the "
        "negated query")
def xf_exact(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    q = vw.var_of[vw.query]
    consistent = solve_clauses(vw.clauses) is not None
    follows = solve_clauses(vw.clauses, [-q]) is None
    return Prediction(_yes(follows), {"consistent": consistent})


@member("XF-WP", "E/B1", ENT, "forward propagation from the fixed colours ('v12 is 1, so its neighbours are not 1'), t rounds; "
        "NO when the query was not derived (omission)")
def xf_wp(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    w, c = vw.query
    dom, conflict = wp_domains(vw.st, params["t"])
    return Prediction(_yes(dom[w] == {c}), {"domain_of_query_vertex": sorted(dom[w]), "conflict": conflict})


def _colour_with(vw: View, builder: str, forbid: dict[str, set[int]] | None, mode: str) -> dict[str, int] | str:
    task = vw.colouring_task()
    g = task.graph
    if builder == "FF" and not forbid:
        return run(COL, "FF", task, {"order": "LIST", "k": K, "mode": mode}).answer
    if builder == "DSATUR" and not forbid:
        return run(COL, "DSATUR", task, {"k": K, "mode": mode}).answer
    if builder == "FF":  # first-fit in listing order with forbidden colours (the counter-model attempt)
        col = dict(vw.st.fixed)
        for v in g.vertices:
            if v in col:
                continue
            free = [x for x in range(1, K + 1) if x not in forbid.get(v, ()) and all(col.get(u) != x for u in g.adj[v])]
            if not free:
                return "IMPOSSIBLE"
            col[v] = free[0]
        return col
    raise ValueError(builder)


def _read(task: EntailmentTask, builder: str) -> Prediction:
    vw = view(task)
    w, c = vw.query
    col = _colour_with(vw, builder, None, "INFEAS")
    return Prediction(_yes(col[w] == c), {"model_colour_of_query_vertex": col[w], "builder": builder})


@member("XF-FF-READ", "C1", ENT, "builds one colouring by first-fit in listing order and reads the query off it; no check that "
        "another colouring exists (commission)")
def xf_ff_read(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    return _read(task, "FF")


@member("XF-DSATUR-READ", "C2", ENT, "builds one colouring most-constrained-first (DSATUR) and reads the query off it")
def xf_dsatur_read(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    return _read(task, "DSATUR")


@member("XF-FF-CM", "C1", ENT, "tries to build a counter-example (query colour forbidden) by first-fit; YES when that "
        "construction dead-ends (commission)")
def xf_ff_cm(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    w, c = vw.query
    col = _colour_with(vw, "FF", {w: {c}}, "ABORT")
    return Prediction(_yes(col == "IMPOSSIBLE"), {"counter_example_found": col != "IMPOSSIBLE"})


def _mention(vw: View) -> list[int]:
    return list(range(1, len(vw.names) + 1))  # entailment views number atoms by first mention


@member("XF-UC-READ", "C2", ENT, "builds one scenario by unit propagation plus guesses (UC-DET) and reads the query off it")
def xf_uc_read(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    q = vw.var_of[vw.query]
    values, trace = uc_run(vw.clauses, len(vw.names), _mention(vw), abort=False)
    return Prediction(_yes(values[q]), {"dead_end": trace["dead_end"], "forced": trace["forced"]})


@member("XF-UC-CM", "C2", ENT, "tries to build a counter-example (query false) by UC-DET; YES when that construction "
        "dead-ends")
def xf_uc_cm(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    q = vw.var_of[vw.query]
    values, trace = uc_run(((-q,),) + tuple(vw.clauses), len(vw.names), _mention(vw), abort=True)
    return Prediction(_yes(values is None), {"dead_end": trace["dead_end"], "forced": trace["forced"]})


def _restricted_follows(clauses, q: int) -> str:
    if solve_clauses(clauses) is None:
        return "X"  # the member's own state is contradictory (B4/C4 §1.1); NO on a yes/no channel
    return _yes(solve_clauses(clauses, [-q]) is None)


@member("XF-FIRST", "B4", ENT, "K3 COMMIT to the first listed slot / disjunct of each disjunctive statement; a contradictory "
        "state -> X (NO)")
def xf_first_ent(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    form = _form(params, vw)
    return Prediction(_restricted_follows(first_clauses(vw, form), vw.var_of[vw.query]), {"form": form})


@member("XF-BICOND", "B4", ENT, "K5 CONVERSE of each conditional 'if A in slot c then B not in slot c'; a contradictory "
        "state -> X (NO)")
def xf_bicond_ent(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    return Prediction(_restricted_follows(bicond_clauses(vw), vw.var_of[vw.query]), {})


@member("XF-ONL", "C4", ENT, "statement by statement in order, at most k cases kept, RESET when a statement contradicts every "
        "kept case; the alternatives are the surface's (a clause's literals, or a conditional's two cases)")
def xf_onl_ent(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """The B4/C4 zoo's ONL (primacy truncation, reset) on the encoding's surface form: the task's premise
    form ("L") or the clauses it states ("C", `clause_form`)."""
    form = _form(params, view(task))
    inner = {k: v for k, v in params.items() if k != "form"}
    pred = run(ENT, "ONL", clause_form(task) if form == "C" else task, inner)
    return Prediction(pred.answer, {**pred.trace_features, "form": form}, pred.distribution)


@member("XF-SAMPLE", "H", ENT, "checks two or three example colourings / scenarios, no exhaustiveness claim; YES when all "
        "of them have the query", deterministic=False)
def xf_sample(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """H SAMPLE-m: m models drawn uniformly (with replacement); YES iff the query holds in all of
    them, so P(YES) = (1 - rho)^m with rho the share of models where it fails."""
    vw = view(task)
    w, c = vw.query
    sols = colourings(vw.st)
    if not sols:
        raise ValueError("SAMPLE-m on inconsistent premises")
    rho = sum(1 for s in sols if s[w] != c) / len(sols)
    p_yes = round((1 - rho) ** params.get("m", 3), 6)
    return Prediction(None, {"rho": round(rho, 6), "models": len(sols)}, {"YES": p_yes, "NO": round(1 - p_yes, 6)})
