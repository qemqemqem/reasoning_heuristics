"""Cross-formalism members (I vertical; I §1.5): CNF- and logic-native members run on the direct
CNF encoding of a colouring task, with their answers decoded to colourings.

The I vertical poses one canonical instance (a k-colouring task) in several formalisms: a graph,
a story, a CNF over opaque variables, English premises. Every response is read in one canonical
answer space, a colouring of the underlying graph or IMPOSSIBLE (I §0.5 P3). So every member is a
`coloring` member here. Graph-native members (FF, LF, DSATUR, SEARCH, RO-FF, ...) run on the task
as they are. The members below are native to the clausal and logical formalisms: each builds the
encoding's direct CNF (`direct_cnf`), runs its procedure there, and maps the answer back.

The direct encoding (I §1.3), for k colours: one variable per (vertex, colour); variable index =
rank of the vertex in label order × k + colour (1-based), optionally renamed by a permutation
(C-SCRAMBLE); clauses in the order fixed-colour units, at-least-one (ALO) per vertex, at-most-one
(AMO) pairs per vertex, conflict clauses per edge and colour. The ALO and AMO blocks follow the
encoding's vertex order (default: the listing order π_L) and the conflict block its edge order
(default: the edge-list order), with the earlier-mentioned endpoint first. With the at-most-one
clauses, satisfying assignments and colourings correspond one to one.

Members (registry name, family; the I doc's names in brackets):

- CNF-UC (C2) [UC-DET, UC-DET-INDEX]: unit clause first, else the first free variable in `free`
  order (MENTION: first mention; INDEX: variable index) set true; UNSAT at the first falsified
  clause. With `free` = MENTION it is the C vertical's `UC` member (heuristics/sat.py) itself;
  INDEX runs the same loop (`unit_style`) with the index order.
- CNF-GUC (C2) [GUC-DET]: the C vertical's `GUC` (a literal of the first shortest open clause).
- CNF-DPLL (D) [DPLL-MENTION, DPLL-INDEX, DPLL-OCC, DPLL-MENTION-b24]: MENTION / INDEX are D/F's
  `SEARCH` (sat; value TRUE first, budget b, default UNSAT). OCC branches on the unassigned
  variable with the most occurrences in open clauses (ties: first mention); it is the I doc's
  `DPLL-OCC` (scripts/cross_formalism/cf_members.py), which D/F's zoo does not have.
- CNF-POLARITY (C0), CNF-GREEDY (C1) [POLARITY, GREEDY-MENTION]: the C vertical's members, read
  in the -ABORT form the I doc uses (§1.5, §1.6): an assignment that falsifies a clause is
  checked and answered UNSAT. On colouring CNFs both set almost every variable false, so both
  "collapse" to IMPOSSIBLE on colourable instances (I §0.2 fact 2).
- LOGIC-FIRST, LOGIC-BICOND (B4), LOGIC-ONL (C4) [FIRST, BICOND, ONL(k)]: the B4/C4 restrictions
  on the clause list read as premises. `form` C (the CNF surface: every clause is a disjunction
  of its literals) or L (the English premises: an ALO clause is a disjunction, a binary clause
  [-a, -b] is "if a then not b", a unit is a fact). FIRST keeps the first disjunct of every
  disjunction, BICOND adds the converse of every conditional, ONL(k) reads premise by premise
  keeping at most k consistent alternatives (strict: X on an empty state); FIRST and BICOND are
  then solved exactly. X maps to IMPOSSIBLE. On colouring CNFs all three collapse (fact 2).
- DROP-LAST-LIST (B1) [DROP-LAST-1]: drop the last q edges, solve exactly with the lexicographic
  search (D/F `SEARCH` in listing order), read the colouring on the full graph (it may be
  improper there). I §1.5: on the canonical instance, dropping the last statement of C or L
  removes one colour of the last edge, which with no precolouring gives the same answer. It is in
  the LIST family only when that colouring gives the dropped edge's ends different colours (it is
  then the lexicographically first colouring of the full graph too); otherwise it is improper.
- IN-ORDER:<member> (the member's own family) [graph members on a crossed-order encoding, I E6]:
  FF, LF, DSATUR, SEARCH and DROP-LAST-LIST run on the task's graph listed in the encoding's own
  orders (`params["cnf"]`: the vertex order its clauses first mention and its conflict-block edge
  order), the graph a translation of that encoding rebuilds (I §1.5, "transported"). Labels,
  colours and the requested answer order are unchanged, so the answer colours the same vertices.

Answers are colourings in listing order or "IMPOSSIBLE". A satisfying assignment always decodes to
a proper colouring; a member answer that decodes to no colouring is an error (fail fast), except
ONL's undetermined state, which is reported with colour 0 on the vertices it leaves open.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from reasoning_heuristics.heuristics import search  # noqa: F401  (registers SEARCH, wrapped by IN-ORDER below)
from reasoning_heuristics.heuristics.base import REGISTRY, Prediction, member, run
from reasoning_heuristics.heuristics.coloring import effective_graph
from reasoning_heuristics.heuristics.sat import clause_state
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF

D = "coloring"


@dataclass(frozen=True)
class DirectCNF:
    """A colouring task's direct CNF in one encoding's orders and naming."""

    cnf: CNF  # variables named x01.. by index (x001.. when there are 100 or more)
    kinds: tuple[str, ...]  # per clause: UNIT | ALO | AMO | CONF
    var_of: dict[tuple[str, int], int]  # (vertex, colour) -> variable index
    vc_of: dict[int, tuple[str, int]]  # variable index -> (vertex, colour)
    vertex_order: tuple[str, ...]


def var_name(i: int, nvars: int) -> str:
    return f"x{i:0{2 if nvars < 100 else 3}d}"


def direct_cnf(task: ColouringTask, vertex_order: list[str] | None = None, edge_order: list[list[str]] | None = None,
               index_perm: list[int] | None = None) -> DirectCNF:
    """The direct encoding (module docstring). `index_perm[i - 1]` is the new index of variable i."""
    if task.k is None or task.complement or task.target is not None:
        raise ValueError("the direct encoding needs a plain k-colouring task")
    g = task.graph
    k = task.k
    vo = list(vertex_order) if vertex_order is not None else list(g.vertices)
    eo = [tuple(e) for e in edge_order] if edge_order is not None else list(g.edges)
    if sorted(vo) != sorted(g.vertices) or {frozenset(e) for e in eo} != {frozenset(e) for e in g.edges} or len(eo) != g.m:
        raise ValueError("the vertex / edge order is not a permutation of the task's")
    nvars = g.n * k
    if index_perm is not None and sorted(index_perm) != list(range(1, nvars + 1)):
        raise ValueError("index_perm is not a permutation of 1..n·k")
    rank = {v: r for r, v in enumerate(g.label_order())}
    var_of = {}
    for v in g.vertices:
        for c in range(1, k + 1):
            i = rank[v] * k + c
            var_of[(v, c)] = index_perm[i - 1] if index_perm is not None else i
    clauses: list[tuple[int, ...]] = []
    kinds: list[str] = []
    fixed = task.fixed_dict()
    for v in vo:
        if v in fixed:
            clauses.append((var_of[(v, fixed[v])],))
            kinds.append("UNIT")
    for v in vo:
        clauses.append(tuple(var_of[(v, c)] for c in range(1, k + 1)))
        kinds.append("ALO")
    for v in vo:
        for c1, c2 in combinations(range(1, k + 1), 2):
            clauses.append((-var_of[(v, c1)], -var_of[(v, c2)]))
            kinds.append("AMO")
    pos = {v: i for i, v in enumerate(vo)}
    for u, v in eo:
        a, b = (u, v) if pos[u] < pos[v] else (v, u)  # the earlier-mentioned endpoint first
        for c in range(1, k + 1):
            clauses.append((-var_of[(a, c)], -var_of[(b, c)]))
            kinds.append("CONF")
    cnf = CNF(tuple(var_name(i, nvars) for i in range(1, nvars + 1)), tuple(clauses))
    return DirectCNF(cnf, tuple(kinds), var_of, {i: vc for vc, i in var_of.items()}, tuple(vo))


def cnf_of(task: ColouringTask, params: dict[str, Any]) -> DirectCNF:
    spec = params.get("cnf") or {}
    return direct_cnf(task, spec.get("vertex_order"), spec.get("edge_order"), spec.get("index_perm"))


def decode(dc: DirectCNF, task: ColouringTask, true_vars: set[int]) -> dict[str, int] | None:
    """The colouring a set of true variables states, or None if some vertex has no colour or several."""
    col = {}
    for v in task.graph.vertices:
        cs = [c for c in range(1, task.k + 1) if dc.var_of[(v, c)] in true_vars]
        if len(cs) != 1:
            return None
        col[v] = cs[0]
    return col


def _true_vars(dc: DirectCNF, assignment: dict[str, bool]) -> set[int]:
    return {dc.cnf.index(name) for name, val in assignment.items() if val}


def _answer(dc: DirectCNF, task: ColouringTask, answer: Any, trace: dict[str, Any]) -> Prediction:
    """A SAT member's answer (an assignment or UNSAT) as a colouring or IMPOSSIBLE (fail fast on an
    assignment that is not a model: these members answer UNSAT when theirs falsifies a clause)."""
    if answer == "UNSAT":
        return Prediction("IMPOSSIBLE", trace)
    if S.falsified_clauses(dc.cnf, answer):
        raise ValueError("a CNF member returned an assignment that falsifies a clause; read it as -ABORT")
    col = decode(dc, task, _true_vars(dc, answer))
    if col is None:
        raise ValueError("a satisfying assignment of the direct encoding that is not a colouring")
    return Prediction(col, trace)


def _sat_task(dc: DirectCNF) -> SatTask:
    return SatTask(dc.cnf)


# --- C2: unit / shortest clause ------------------------------------------------------------------


def unit_style(cnf: CNF, free_order: list[int]) -> tuple[dict[int, bool] | None, dict[str, Any]]:
    """C §1.3's UC loop (heuristics/sat.py `_unit_style`, rule UC) with the free-variable order as a
    parameter: a falsified clause -> UNSAT; else the first open unit clause's literal; else the
    first free variable in `free_order` set true."""
    values: dict[int, bool] = {}
    trace: dict[str, Any] = {"commit_order": [], "forced": [], "revisions": 0}
    while True:
        states = [clause_state(c, values) for c in cnf.clauses]
        dead = next((i for i, (s, _) in enumerate(states) if s == "falsified"), None)
        if dead is not None:
            trace["dead_end"] = f"C{dead + 1}"
            return None, trace
        if len(values) == cnf.n:
            return values, trace
        unit = next(((i, lits) for i, (s, lits) in enumerate(states) if s == "open" and len(lits) == 1), None)
        if unit is not None:
            lit = unit[1][0]
            values[abs(lit)] = lit > 0
            trace["forced"].append(f"C{unit[0] + 1}")
            trace["commit_order"].append(cnf.var_names[abs(lit) - 1])
        else:
            v = next(v for v in free_order if v not in values)
            values[v] = True
            trace["commit_order"].append(cnf.var_names[v - 1])


def index_order(cnf: CNF) -> list[int]:
    return sorted(range(1, cnf.n + 1), key=lambda v: int(cnf.var_names[v - 1][1:]))


def mention_order(cnf: CNF) -> list[int]:
    mo = cnf.mention_order()
    return mo + [v for v in range(1, cnf.n + 1) if v not in mo]


@member("CNF-UC", "C2", D, "forced moves first ('x07 must be false because of clause 31', 'Botany can only be slot 3'); "
                           "else the next variable in mention (or index) order set true; UNSAT at the first falsified clause")
def cnf_uc(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    free = params.get("free", "MENTION")
    if free == "MENTION":
        pred = run("sat", "UC", _sat_task(dc), {})
        return _answer(dc, task, pred.answer, {**pred.trace_features, "free": free})
    if free == "INDEX":
        values, trace = unit_style(dc.cnf, index_order(dc.cnf))
        answer = "UNSAT" if values is None else S.to_assignment(dc.cnf, values)
        return _answer(dc, task, answer, {**trace, "free": free})
    raise ValueError(f"unknown free-variable order {free!r}")


@member("CNF-GUC", "C2", D, "always satisfies a literal of a shortest open clause ('shortest clause' choices)")
def cnf_guc(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    pred = run("sat", "GUC", _sat_task(dc), {})
    return _answer(dc, task, pred.answer, dict(pred.trace_features))


# --- D: DPLL on the CNF ------------------------------------------------------------------------------


def dpll_occ(cnf: CNF) -> tuple[dict[int, bool] | None, dict[str, Any]]:
    """DPLL with unit propagation (lowest-index unit clause first, to a fixpoint) and chronological
    backtracking, value TRUE first; branch on the unassigned variable with the most occurrences
    in open clauses, ties by first mention (I doc, cf_members.dpll_cnf with branch OCC)."""
    mo = mention_order(cnf)
    trace: dict[str, Any] = {"nodes": 0, "decision_order": []}

    def propagate(values: dict[int, bool]) -> dict[int, bool] | None:
        values = dict(values)
        while True:
            unit = None
            for c in cnf.clauses:
                state, lits = clause_state(c, values)
                if state == "falsified":
                    return None
                if state == "open" and len(lits) == 1:
                    unit = lits[0]
                    break
            if unit is None:
                return values
            values[abs(unit)] = unit > 0

    def pick(values: dict[int, bool]) -> int | None:
        occ: Counter[int] = Counter()
        for c in cnf.clauses:
            state, lits = clause_state(c, values)
            if state == "open":
                occ.update(abs(l) for l in lits)
        free = [v for v in mo if v not in values]
        if not free:
            return None
        return max(free, key=lambda v: (occ[v], -mo.index(v)))

    def rec(values: dict[int, bool]) -> dict[int, bool] | None:
        values = propagate(values)
        if values is None:
            return None
        v = pick(values)
        if v is None:
            return values
        for val in (True, False):
            trace["nodes"] += 1
            if val:
                trace["decision_order"].append(cnf.var_names[v - 1])
            out = rec({**values, v: val})
            if out is not None:
                return out
        return None

    return rec({}), trace


@member("CNF-DPLL", "D", D, "case splits on variables in order σ (mention, index or most occurrences), forced moves after "
                            "each choice, chronological backtracking; UNSAT only after exhausting the cases (or the budget)")
def cnf_dpll(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    order = params.get("order", "MENTION")
    if order in ("MENTION", "INDEX"):
        inner = {"order": order, "value": "TRUE", "b": params.get("b"), "default": "UNSAT"}
        pred = run("sat", "SEARCH", _sat_task(dc), inner)
        return _answer(dc, task, pred.answer, {**pred.trace_features, "order": order})
    if order == "OCC":
        if params.get("b") is not None:
            raise ValueError("DPLL-OCC is unbudgeted here")
        values, trace = dpll_occ(dc.cnf)
        answer = "UNSAT" if values is None else S.to_assignment(dc.cnf, values)
        return _answer(dc, task, answer, {**trace, "order": order})
    raise ValueError(f"unknown branching order {order!r}")


# --- C0 / C1 one-pass members, read -ABORT ---------------------------------------------------------------


def _abort(dc: DirectCNF, task: ColouringTask, pred: Prediction) -> Prediction:
    trace = dict(pred.trace_features)
    if isinstance(pred.answer, dict):
        bad = S.falsified_clauses(dc.cnf, pred.answer)
        if bad:
            trace["abort_at"] = f"C{bad[0] + 1}"
            return Prediction("IMPOSSIBLE", trace)
    return _answer(dc, task, pred.answer, trace)


@member("CNF-POLARITY", "C0", D, "value = static majority sign of each variable over all clauses; the assignment is "
                                 "checked and a falsified clause gives UNSAT")
def cnf_polarity(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    return _abort(dc, task, run("sat", "POLARITY", _sat_task(dc), {}))


@member("CNF-GREEDY", "C1", D, "commits variables in mention order, value = the sign with more open clauses; UNSAT at the "
                               "first falsified clause")
def cnf_greedy(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    return _abort(dc, task, run("sat", "GREEDY", _sat_task(dc), {"order": params.get("order", "MENTION"), "mode": "ABORT"}))


# --- B4 / C4 restrictions on the clause list read as premises ----------------------------------------------


def _form(params: dict[str, Any]) -> str:
    form = params.get("form", "L")
    if form not in ("C", "L"):
        raise ValueError(f"unknown premise form {form!r}")
    return form


def _solve_answer(dc: DirectCNF, task: ColouringTask, clauses: list[tuple[int, ...]], trace: dict[str, Any]) -> Prediction:
    sol = S.solve(dc.cnf.with_clauses(clauses))
    if sol is None:
        return Prediction("IMPOSSIBLE", {**trace, "state": "X"})
    col = decode(dc, task, _true_vars(dc, sol))
    if col is None:
        raise ValueError("the restricted premises have a model that is not a colouring")
    return Prediction(col, {**trace, "state": "model"})


@member("LOGIC-FIRST", "B4", D, "commits to the first-listed disjunct of each disjunction ('slot 1' / the first literal); "
                                "the others are never developed")
def logic_first(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    form = _form(params)
    clauses = [(c[0],) if (form == "C" or kind == "ALO") else c for c, kind in zip(dc.cnf.clauses, dc.kinds)]
    return _solve_answer(dc, task, clauses, {"form": form})


@member("LOGIC-BICOND", "B4", D, "CONVERSE used: 'if A is in slot c then B is not' read as 'iff' ('so if B is not, A is')")
def logic_bicond(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    extra = [(-c[0], -c[1]) for c, kind in zip(dc.cnf.clauses, dc.kinds) if kind in ("AMO", "CONF")]
    return _solve_answer(dc, task, list(dc.cnf.clauses) + extra, {"form": "L", "converses_added": len(extra)})


def premise_alts(clause: tuple[int, ...], kind: str, form: str) -> list[frozenset[int]]:
    """alts(P) in surface order (B4/C4 §1.1): a disjunction gives its disjuncts; 'if a then not b'
    (clause [-a, -b] in form L) gives [{a, ¬b}, {¬a}]; a fact gives itself."""
    if form == "C" or kind == "ALO":
        return [frozenset([lit]) for lit in clause]
    if kind == "UNIT":
        return [frozenset(clause)]
    a, not_b = -clause[0], clause[1]
    return [frozenset([a, not_b]), frozenset([-a])]


@member("LOGIC-ONL", "C4", D, "strict presentation order, no back-references; at most k cases kept; a premise that "
                              "contradicts every kept case ends in 'contradictory' (strict) or a RESET")
def logic_onl(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    dc = cnf_of(task, params)
    form, k, mode = _form(params), params["k"], params.get("mode", "strict")
    states: list[frozenset[int]] = [frozenset()]
    resets = 0
    for i, (clause, kind) in enumerate(zip(dc.cnf.clauses, dc.kinds)):
        alts = premise_alts(clause, kind, form)
        nxt: list[frozenset[int]] = []
        for s in states:
            for a in alts:
                u = s | a
                if any(-lit in u for lit in u) or u in nxt:
                    continue
                nxt.append(u)
                if len(nxt) >= k:
                    break
            if len(nxt) >= k:
                break
        if not nxt:
            if mode == "strict":
                return Prediction("IMPOSSIBLE", {"form": form, "state": "X", "contradiction_at": f"P{i + 1}", "resets": resets})
            if mode != "reset":
                raise ValueError(f"unknown ONL mode {mode!r}")
            resets += 1
            nxt = alts[:k]
        states = nxt
    true_vars = {lit for lit in states[0] if lit > 0}  # the first kept case, read as a timetable
    col = {}
    for v in task.graph.vertices:
        cs = [c for c in range(1, task.k + 1) if dc.var_of[(v, c)] in true_vars]
        col[v] = cs[0] if len(cs) == 1 else 0  # 0: the case leaves v's colour open (an invalid answer)
    return Prediction(col, {"form": form, "state": "kept", "cases_kept": len(states), "resets": resets,
                            "undetermined": [v for v, c in col.items() if c == 0]})


# --- B1 -----------------------------------------------------------------------------------------------------


@member("DROP-LAST-LIST", "B1", D, "neighbourhoods quoted without the last-listed constraint; the rest solved in listing "
                                   "order; a conflict on the dropped edge goes unnoticed")
def drop_last_list(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    g = effective_graph(task)
    q = params["q"]
    kept = g.edges[: max(0, g.m - q)]
    relaxed = ColouringTask(Graph(g.vertices, kept), task.k, task.fixed)
    pred = run(D, "SEARCH", relaxed, {"order": "LIST"})
    conflicts = [] if isinstance(pred.answer, str) else [f"{u}-{v}" for u, v in g.edges if pred.answer[u] == pred.answer[v]]
    return Prediction(pred.answer, {"dropped": [f"{u}-{v}" for u, v in g.edges[len(kept):]], "conflicts": conflicts,
                                    "nodes": pred.trace_features.get("nodes")})


# --- an encoding's own vertex order (crossed-order encodings, I E6) -----------------------------------------


def xord_edges(g: Graph, order: list[str]) -> list[list[str]]:
    """The edge list of an encoding that lists the vertices in `order`: each edge's earlier-listed endpoint
    first, sorted by the endpoints' positions in `order` (the library's crossed-order conflict block)."""
    pos = {v: i for i, v in enumerate(order)}
    oriented = [(u, v) if pos[u] < pos[v] else (v, u) for u, v in g.edges]
    return [list(e) for e in sorted(oriented, key=lambda e: (pos[e[0]], pos[e[1]]))]


def relisted(task: ColouringTask, spec: dict[str, Any]) -> ColouringTask:
    """The task's graph listed in an encoding's orders: `spec["vertex_order"]` and `spec["edge_order"]`
    (default: `xord_edges`), each edge's earlier-listed endpoint first. Labels, k, fixed colours and the
    requested answer order are the task's."""
    if task.complement or task.target is not None:
        raise ValueError("relisting is defined for plain k-colouring tasks")
    g = task.graph
    vo = list(spec["vertex_order"])
    eo = spec.get("edge_order") or xord_edges(g, vo)
    if sorted(vo) != sorted(g.vertices) or {frozenset(e) for e in eo} != {frozenset(e) for e in g.edges} or len(eo) != g.m:
        raise ValueError("the encoding's vertex / edge order is not a permutation of the task's")
    pos = {v: i for i, v in enumerate(vo)}
    edges = tuple((a, b) if pos[a] < pos[b] else (b, a) for a, b in eo)
    return ColouringTask(Graph(tuple(vo), edges), task.k, task.fixed, task.answer_order)


IN_ORDER_INNER = {"FF": "C1", "LF": "C1", "DSATUR": "C2", "SEARCH": "D", "DROP-LAST-LIST": "B1"}


def _in_order(inner: str):
    def fn(task: ColouringTask, params: dict[str, Any]) -> Prediction:
        spec = params.get("cnf") or {}
        if "vertex_order" not in spec:
            raise ValueError(f"IN-ORDER:{inner} needs the encoding's vertex order (params['cnf']['vertex_order'])")
        pred = run(D, inner, relisted(task, spec), {k: v for k, v in params.items() if k != "cnf"})
        return Prediction(pred.answer, dict(pred.trace_features), pred.distribution)

    return fn


for _name, _family in IN_ORDER_INNER.items():
    member(f"IN-ORDER:{_name}", _family, D, REGISTRY[(D, _name)].cot + " [transported: run on the graph the encoding "
           "states, listed in its own first-mention order]")(_in_order(_name))
