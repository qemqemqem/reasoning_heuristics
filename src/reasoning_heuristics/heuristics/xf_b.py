"""Cross-formalism members for the I vertical's E4-E6 (agent tag xf-b; a later pass consolidates the
I vertical's helpers).

One colouring instance (k = 3, optional precolouring) is posed as a graph (G), a story (S), a CNF
in the direct encoding (C) or English premises clause for clause with C (L). The I doc (§1.5)
computes every member on every encoding: natively where the member is defined on that surface,
otherwise *transported* (translate the input to the member's home formalism with the encoding's own
orders, run the member there, map the answer back). This module holds

- the direct encoding and its inverse (`encode`, `struct_of`): variable index = rank of the vertex
  in label order x 3 + colour; clause order UNIT (precolouring), ALO (at least one colour), AMO (at
  most one), CONF (one per edge and colour, the earlier-listed endpoint first), every block in the
  encoding's vertex / edge order. Decoding reads that structure back from any CNF or premise list
  and fails loudly if the clauses are not a direct encoding;
- transport wrappers, registered per inner member so the family stays the member's own:
  `VIA-CNF:<sat member>` (domain coloring: G, S and L items, whose task is the graph) and
  `VIA-GRAPH:<colouring member>` (domain sat: C items);
- members the zoo lacks: UC-DET with the index free order, POLARITY with the -ABORT reading, DPLL
  branching on open occurrences, the logic-native FIRST / BICOND / ONL on colouring-derived clauses
  (FIND and backbone forms), WP-t singleton propagation, the backbone READ / CM members, SAMPLE-m
  and statement-drop perception noise.

Readings (also in the generator docstrings):
- POLARITY has no dead end in the zoo (C0 always returns its assignment). Here it is read -ABORT, as
  the I doc's "collapse" requires (the library's `polarity(abort=True)`): a falsified clause after
  the one-shot assignment answers UNSAT / IMPOSSIBLE.
- FIRST and ONL read the surface form of the clauses: in premise form (G, S, L; "if a then not b")
  only the at-least-one premises are disjunctions; in clause form (C) every clause is. BICOND reads
  every binary negative clause as "if a then not b" (C has no direction, so it is transported via L)
  and adds the converse (a or b).
- Backbone READ / CM members (E5): READ builds one colouring (-INFEAS, so it always completes) and
  reads the query off it; CM tries to build a counter-example (query colour forbidden) and answers
  YES when that construction dead-ends.
"""

from __future__ import annotations

import itertools
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from pysat.solvers import Solver

from reasoning_heuristics.heuristics import coloring, sat, search  # noqa: F401  (registers the inner members)
from reasoning_heuristics.heuristics.base import REGISTRY, Prediction, member, run
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, SatTask
from reasoning_heuristics.problems.coloring.graph import Graph, label_key
from reasoning_heuristics.problems.sat.cnf import CNF

K = 3
SOLVER = "g4"  # Glucose 4 on the generator path (the validators use CaDiCaL)
COL, SAT, ENT = "coloring", "sat", "entailment"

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

    def to_assignment(self, col: dict[str, int]) -> dict[str, bool]:
        return {self.names[i - 1]: col[v] == c for i, (v, c) in sorted(self.vc_of.items())}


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


@lru_cache(maxsize=512)
def view(task: Any) -> "View":
    return View(task)


class View:
    """Both readings of one task: the colouring structure and the clause list (in the encoding's
    clause order, variables numbered 1..N with `names`)."""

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
        elif isinstance(task, SatTask):
            if task.fixed or task.inverted or task.inverted_clauses:
                raise ValueError("I-vertical SAT tasks state no fixed values and no inverted rule")
            cnf = task.cnf
            self.names = cnf.var_names
            self.clauses = cnf.clauses
            self.st, self.vc = decode([tuple((cnf.name(l), l > 0) for l in c) for c in cnf.clauses])
            self.form = "C"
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

    def colouring_of(self, values: dict[int, bool]) -> dict[str, int] | None:
        """The colouring an assignment (variable index -> value) names, or None if some vertex
        gets no colour or two."""
        col: dict[str, int] = {}
        for i, b in values.items():
            if b:
                v, c = self.vc[self.names[i - 1]]
                if v in col:
                    return None
                col[v] = c
        return col if len(col) == len(self.st.vertices) else None

    def assignment_of(self, col: dict[str, int]) -> dict[str, bool]:
        return {name: col[self.vc[name][0]] == self.vc[name][1] for name in self.names}


# --- transport ---------------------------------------------------------------------------------------

# Families of the inner members (fixed here so registration does not depend on import order).
CNF_HOME = {"UC": "C2", "GUC": "C2", "GREEDY": "C1", "SEARCH": "D", "XF-UC": "C2", "XF-POLARITY": "C0",
            "XF-DPLL-OCC": "D"}
GRAPH_HOME = {"FF": "C1", "LF": "C1", "DSATUR": "C2", "SEARCH": "D", "DROP-LAST": "B1"}


def _via_cnf(inner: str):
    def fn(task: ColouringTask, params: dict[str, Any]) -> Prediction:
        vw = view(task)
        pred = run(SAT, inner, SatTask(vw.cnf), params)
        trace = {"transported": "graph -> direct CNF -> graph", **pred.trace_features}
        if pred.answer == "UNSAT":
            return Prediction("IMPOSSIBLE", trace)
        if not isinstance(pred.answer, dict):
            raise ValueError(f"VIA-CNF:{inner}: answer {pred.answer!r} has no colouring reading")
        col = vw.colouring_of({vw.cnf.index(k): b for k, b in pred.answer.items()})
        if col is None:
            raise ValueError(f"VIA-CNF:{inner}: its assignment gives some vertex no colour or two")
        return Prediction(col, trace)

    return fn


def _via_graph(inner: str):
    def fn(task: SatTask, params: dict[str, Any]) -> Prediction:
        vw = view(task)
        pred = run(COL, inner, vw.colouring_task(), params)
        trace = {"transported": "CNF -> graph -> CNF", **pred.trace_features}
        if pred.answer == "IMPOSSIBLE":
            return Prediction("UNSAT", trace)
        if not isinstance(pred.answer, dict):
            raise ValueError(f"VIA-GRAPH:{inner}: answer {pred.answer!r} has no assignment reading")
        return Prediction(vw.assignment_of(pred.answer), trace)

    return fn




# --- CNF-native members the zoo lacks ----------------------------------------------------------------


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


def _free_order(cnf: CNF, which: str) -> list[int]:
    if which == "MENTION":
        mo = cnf.mention_order()
        return mo + [v for v in range(1, cnf.n + 1) if v not in mo]
    if which == "INDEX":
        return sorted(range(1, cnf.n + 1), key=lambda v: label_key(cnf.var_names[v - 1]))
    raise ValueError(which)


@member("XF-UC", "C2", SAT, "next commitment from the first unit clause ('forced'); else the first free variable in the "
        "free order set true; UNSAT at the first falsified clause")
def xf_uc(task: SatTask, params: dict[str, Any]) -> Prediction:
    """UC-DET with a choice of free order (MENTION = the zoo's UC; INDEX = the I doc's UC-DET-INDEX)."""
    cnf = task.cnf
    values, trace = uc_run(cnf.clauses, cnf.n, _free_order(cnf, params.get("free", "MENTION")), True)
    trace["commit_order"] = [cnf.var_names[v - 1] for v in trace["commit_order"]]
    if values is None:
        return Prediction("UNSAT", trace)
    return Prediction({cnf.var_names[v - 1]: b for v, b in sorted(values.items())}, trace)


@member("XF-POLARITY", "C0", SAT, "value = static majority sign of each variable over all clauses; never refers to earlier "
        "commitments; a falsified clause is a dead end (-ABORT)")
def xf_polarity(task: SatTask, params: dict[str, Any]) -> Prediction:
    pred = run(SAT, "POLARITY", task, {})
    if pred.trace_features["falsified"]:
        return Prediction("UNSAT", {**pred.trace_features, "aborted": True})
    return pred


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


@member("XF-DPLL-OCC", "D", SAT, "branch / contradiction / backtrack events; branches on the variable with the most "
        "occurrences in open clauses, true first; IMPOSSIBLE only after an exhaustive refutation")
def xf_dpll_occ(task: SatTask, params: dict[str, Any]) -> Prediction:
    """D DPLL-OCC (I doc §1.5, the library's `dpll_cnf(branch='OCC')`): unit propagation to a fixpoint,
    branch on the free variable with the most occurrences in clauses not yet satisfied (ties: mention
    order), value true first, chronological backtracking, no budget. Nodes = values tried."""
    cnf = task.cnf
    clauses = cnf.clauses
    free_order = _free_order(cnf, "MENTION")
    nodes = [0]

    def pick(values: dict[int, bool]) -> int | None:
        free = [v for v in free_order if v not in values]
        if not free:
            return None
        occ = Counter(abs(l) for c in clauses if _status(c, values)[0] != "sat" for l in c)
        return max(free, key=lambda v: (occ[v], -free.index(v)))

    def rec(values: dict[int, bool]) -> dict[int, bool] | None:
        values, ok = unit_propagate_seq(clauses, values)
        if not ok:
            return None
        v = pick(values)
        if v is None:
            return values
        for b in (True, False):
            nodes[0] += 1
            r = rec({**values, v: b})
            if r is not None:
                return r
        return None

    sol = rec({})
    trace = {"nodes": nodes[0]}
    if sol is None:
        return Prediction("UNSAT", trace)
    return Prediction({cnf.var_names[v - 1]: sol[v] for v in range(1, cnf.n + 1)}, trace)


# --- logic-native members on colouring-derived clauses (FIND form) --------------------------------------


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


def first_model(clauses, n: int) -> dict[int, bool] | None:
    """A deterministic model: DPLL in mention order, true first (the zoo's SEARCH), or None."""
    from reasoning_heuristics.heuristics.search import search_sat

    names = tuple(f"a{i}" for i in range(1, n + 1))
    sol, _ = search_sat(CNF(names, tuple(tuple(c) for c in clauses)), {}, {"order": "MENTION", "value": "TRUE"})
    return sol


def alternatives(c: tuple[int, ...], kind: str, form: str) -> list[frozenset[int]]:
    """B4/C4 §1.1 alts(P) in surface order: a fact -> {l}; a disjunction -> its disjuncts; 'if a then
    not b' -> {a, not b}, {not a}. In clause form every clause is a disjunction."""
    if form == "C" or kind in ("UNIT", "ALO"):
        return [frozenset([l]) for l in c]
    a, b = -c[0], c[1]
    return [frozenset([a, b]), frozenset([-a])]


def onl_states(vw: View, k: int, form: str, strict: bool) -> tuple[list[frozenset[int]] | None, int]:
    """C4 ONLINE-STATE(k): premise at a time, the first k consistent alternatives kept; on an empty
    state X (strict) or a reset to the premise's own alternatives. (states or None for X, resets)."""
    states = [frozenset()]
    resets = 0
    for c, kind in zip(vw.clauses, _kinds(vw)):
        alts = alternatives(c, kind, form)
        nxt: list[frozenset[int]] = []
        for s in states:
            for a in alts:
                u = s | a
                if not any(-l in u for l in u) and u not in nxt:
                    nxt.append(u)
        if not nxt:
            if strict:
                return None, resets
            nxt = list(alts)
            resets += 1
        states = nxt[:k]
    return states, resets


def _logic_find(vw: View, params: dict[str, Any]) -> tuple[dict[int, bool] | None, dict[str, Any]]:
    rule = params["rule"]
    form = params.get("form", vw.form)
    n = len(vw.names)
    if rule == "FIRST":
        return first_model(first_clauses(vw, form), n), {"rule": "FIRST", "form": form}
    if rule == "BICOND":
        return first_model(bicond_clauses(vw), n), {"rule": "BICOND"}
    if rule == "ONL":
        states, resets = onl_states(vw, params["k"], form, strict=True)
        trace = {"rule": f"ONL({params['k']})", "form": form, "strict": True}
        if states is None:
            return None, trace
        return {v: (v in states[0]) for v in range(1, n + 1)}, {**trace, "kept": len(states)}
    raise ValueError(rule)


@member("XF-FIRST", "B4", COL, "commits to the first-listed slot / disjunct of each disjunctive statement; contradiction -> "
        "'cannot all be true'")
def xf_first_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    return _logic_col(task, {**params, "rule": "FIRST"})


@member("XF-BICOND", "B4", COL, "K5 CONVERSE: 'if A in slot c then B not in slot c' also read backwards; contradiction -> "
        "'cannot all be true'")
def xf_bicond_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    return _logic_col(task, {**params, "rule": "BICOND"})


@member("XF-ONL", "C4", COL, "statement by statement in order, at most k cases kept; contradiction at the first conflict "
        "rule that empties the state (strict)")
def xf_onl_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    return _logic_col(task, {**params, "rule": "ONL"})


def _logic_col(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    values, trace = _logic_find(vw, params)
    if values is None:
        return Prediction("IMPOSSIBLE", trace)
    col = vw.colouring_of(values)
    if col is None:
        raise ValueError(f"XF-{params['rule']}: its model has no colouring reading")
    return Prediction(col, trace)


def _logic_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    values, trace = _logic_find(vw, params)
    if values is None:
        return Prediction("UNSAT", trace)
    return Prediction({vw.names[v - 1]: b for v, b in sorted(values.items())}, trace)


member("XF-FIRST", "B4", SAT, "commits to the first literal of each clause (clause form: every clause is a disjunction); "
       "contradiction -> UNSAT")(lambda task, params: _logic_sat(task, {**params, "rule": "FIRST"}))
member("XF-BICOND", "B4", SAT, "K5 CONVERSE: each binary clause (not a or not b) read as 'a iff not b'; contradiction -> "
       "UNSAT")(lambda task, params: _logic_sat(task, {**params, "rule": "BICOND"}))
member("XF-ONL", "C4", SAT, "clause by clause in order, at most k cases kept, alternatives = the clause's literals; "
       "contradiction when the state empties (strict)")(lambda task, params: _logic_sat(task, {**params, "rule": "ONL"}))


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


@member("XF-PERCEPTION-NOISE", "nuisance", SAT, "a dropped clause predicts where the answer goes wrong", deterministic=False)
def xf_pn_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    q, trace = perception_noise(view(task), params)
    return Prediction(None, trace, {"UNSAT": 1 - q, "_other": q})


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
    return Prediction(_restricted_follows(first_clauses(vw, vw.form), vw.var_of[vw.query]), {"form": vw.form})


@member("XF-BICOND", "B4", ENT, "K5 CONVERSE of each conditional 'if A in slot c then B not in slot c'; a contradictory "
        "state -> X (NO)")
def xf_bicond_ent(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    vw = view(task)
    return Prediction(_restricted_follows(bicond_clauses(vw), vw.var_of[vw.query]), {})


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


# --- transport registration (after the XF members, so every inner member is registered) ---------------

for _name, _fam in CNF_HOME.items():
    member(f"VIA-CNF:{_name}", _fam, COL, REGISTRY[(SAT, _name)].cot + " [transported: run on the direct encoding of "
           "the graph, one variable per vertex-colour pair]")(_via_cnf(_name))
for _name, _fam in GRAPH_HOME.items():
    member(f"VIA-GRAPH:{_name}", _fam, SAT, REGISTRY[(COL, _name)].cot + " [transported: run on the graph the clauses "
           "encode, at-least-one clauses = vertices, conflict clauses = edges]")(_via_graph(_name))
