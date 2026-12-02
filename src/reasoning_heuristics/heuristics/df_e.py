"""D/F members for the thrashing-ladder and obstruction-certificate evals (D/F E10, E11; tag df-e).

Registry names carry the prefix `dfe:` so that they cannot collide with `dfb:*` (D/F E4-E6),
`DFA-*` (E1-E3) or df-c's names (E7, E8). The SAT conventions (clause states, UP, the orders H
and values V, the POLARITY fill) are `heuristics.df_b`'s, imported, so node counts agree with
`dfb:DPLL-b` wherever the two members overlap (checked in tests/test_gen_df_e.py).

SAT, D/F E10 (HEURISTIC_TAXONOMY §6 P3):

- `dfe:DPLL-b` (D): DPLL-b(H, V, Δ, bt) with bt ∈ {CHR, CBJ, LEARN}, a node budget b (decisions +
  flipped re-assignments) and Δ ∈ {UNSAT, FILL}. One recursive engine (`search`) runs all three:
  - CHR: on a conflict, undo the latest unflipped decision (D/F §1.3). Node counts equal
    `dfb:DPLL-b`'s.
  - CBJ: conflict-directed backjumping. A conflict's *conflict set* is the decisions in its
    implication graph (the conflict clause and the reasons of its propagated literals,
    traced back to decisions). When a branch of decision v is refuted with a conflict set
    that does not contain v, v's other value is never tried: the refutation is passed up (a
    backjump over v). When both branches are refuted, the node's conflict set is the union
    minus v. This is `dfb:`'s `refutation_core` with a budget; node counts agree.
  - LEARN: CBJ plus nogood learning (Dechter 1990's graph-based learning). After every leaf
    conflict and every dead end (a decision both of whose values are refuted) the conflict
    set is recorded as a nogood clause (the negations of those decisions' current values) and
    kept for the rest of the search. Learned clauses take part in unit propagation after the
    stated clauses (lowest-numbered first, then in the order learned); a literal they force
    has the learned clause as its reason, so later conflict sets trace through it. They do not
    change the branching order or the value rule, which read the stated formula only.
  - UNSAT is answered only when the root is refuted with fewer than b nodes, as in `dfb:`'s
    loop (the budget is checked before a conflict is resolved).
  - `core=True` (the E5 / E10 answer format): an UNSAT answer lists the stated clauses its
    refutation used (the conflict clauses, the reasons in their implication graphs, and, for a
    learned clause, the clauses of the refutation that derived it), scored as
    "UNSAT/valid-core" or "UNSAT/invalid-core" by `df_b.core_valid`. The budget default Δ =
    UNSAT gives "UNSAT" with no core.
  - Trace: nodes, work (clause visits, D/F §1.2), decisions, flips, conflicts, backjumps,
    learned clauses, and how often a learned clause propagated or conflicted.

Colouring and SAT, D/F E11 (HEURISTIC_TAXONOMY §6 P2):

- `dfe:CERT` (graph theory; counting): CERT(obstructions, fallback). Answer "impossible" only on
  finding an obstruction, else fall back.
  - colouring obstructions: `clique` (a (k+1)-clique, any k); `odd-cycle` (k = 2). The clique is
    found by brute force over vertex subsets in listing order (lexicographically first).
  - SAT obstruction: `counting` (more pigeons than holes): a set of pairwise variable-disjoint
    all-positive clauses (the pigeons: each needs a true variable), and a cover of their
    variables by fewer "holes" than pigeons, a hole being a clique of the at-most-one graph
    (u and v are adjacent when the formula has the clause (NOT u OR NOT v)). Pigeons are taken
    greedily in clause order (longest first), holes greedily (a variable joins the first hole
    whose members all conflict with it, variables in order of first mention).
  - fallback `FF` (colouring): "possible" with the first-fit witness in listing order with
    colours 1..k (a stuck vertex takes colour 1: the witness can be improper).
  - fallback `SEARCH` (colouring): the zoo's colouring SEARCH (backtracking with forward
    checking) with order and budget b. An exhaustive refutation answers "impossible" (it is a
    certificate too); a search that runs out of budget answers "possible" with its first-fit
    completion (SEARCH's Δ = FF-INFEAS), since CERT never says "impossible" without one.
  - fallback `FILL` (SAT): "satisfiable" with the POLARITY fill (a SAT claim, unchecked).
  - fallback `DPLL` (SAT): `dfe:DPLL-b` with the given H, V, b and Δ (Δ = FILL by default, for the
    same reason).
"""

from __future__ import annotations

import itertools
from typing import Any

from reasoning_heuristics.heuristics import df_b as B
from reasoning_heuristics.heuristics.base import Prediction, member, run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF

BACKTRACKING = ("CHR", "CBJ", "LEARN")


# --- SAT: one engine for CHR, CBJ and LEARN ----------------------------------------------------------


class FastRules(B.Rules):
    """`df_b.Rules` with the clause scans inlined: the same orders, values and tie-breaks (checked
    against `dfb:DPLL-b` node for node in tests/test_gen_df_e.py), about five times faster."""

    def open_clauses(self, values: dict[int, bool]) -> list[list[int]]:
        get = values.get
        out = []
        for c in self.cnf.clauses:
            free = []
            for l in c:
                x = get(l if l > 0 else -l)
                if x is None:
                    free.append(l)
                elif x == (l > 0):
                    break
            else:
                if free:
                    out.append(free)
        return out

    def pick(self, values: dict[int, bool]) -> int:
        open_c = self.open_clauses(values)
        live = {abs(l) for f in open_c for l in f}
        if self.order == "INDEX":
            return next(v for v in self.index if v in live)
        free = [v for v in self.mention if v in live]
        if self.order == "MENTION":
            return free[0]
        occ: dict[int, int] = {}
        for f in open_c:
            for l in f:
                occ[abs(l)] = occ.get(abs(l), 0) + 1
        if self.order == "OCC":
            return max(free, key=lambda v: (occ.get(v, 0), -self.mpos[v]))
        w = min(len(f) for f in open_c)
        moms: dict[int, int] = {}
        for f in open_c:
            if len(f) == w:
                for l in f:
                    moms[abs(l)] = moms.get(abs(l), 0) + 1
        return max(free, key=lambda v: (moms.get(v, 0), occ.get(v, 0), -self.mpos[v]))

    def val(self, values: dict[int, bool], v: int) -> bool:
        if self.value != "MAJ":
            return super().val(values, v)
        get = values.get
        pos = neg = 0
        for c in self.cnf.clauses:
            for l in c:
                x = get(l if l > 0 else -l)
                if x is not None and x == (l > 0):
                    break
            else:
                for l in c:
                    if l == v:
                        pos += 1
                    elif l == -v:
                        neg += 1
        return pos >= neg

    def satisfied(self, values: dict[int, bool]) -> bool:
        get = values.get
        for c in self.cnf.clauses:
            for l in c:
                x = get(l if l > 0 else -l)
                if x is not None and x == (l > 0):
                    break
            else:
                return False
        return True


class _Budget(Exception):
    """The node budget ran out."""


class _Sat(Exception):
    """A satisfying (partial) assignment was reached. args = (values,)."""


def search(cnf: CNF, order: str = "MOMS", value: str = "MAJ", bt: str = "CHR", b: int | None = None,
           node_cap: int | None = 1_000_000) -> tuple[str, dict[int, bool] | None, dict[str, Any]]:
    """DPLL-b(H, V, ·, bt). Returns (status, values, trace): status SAT (values = the filled
    assignment), UNSAT (the root refuted with fewer than b nodes; trace["core"] = the stated
    clauses the refutation used, 0-based), or BUDGET (values = A*, the last conflict-free state).
    `node_cap` guards the generator against runaway searches (it raises, never answers)."""
    if bt not in BACKTRACKING:
        raise ValueError(f"unknown backtracking {bt!r}")
    R = FastRules(cnf, order, value)
    m = cnf.m
    learned: list[tuple[tuple[int, ...], frozenset[int]]] = []  # (literals, the stated clauses behind it)
    seen_learned: set[frozenset[int]] = set()
    tr: dict[str, Any] = {"nodes": 0, "decisions": 0, "flips": 0, "conflicts": 0, "backjumps": 0, "learned": 0,
                          "learned_used": 0, "work": 0}
    state = {"best": {}}

    stated = list(cnf.clauses)
    allc: list[tuple[int, ...]] = list(stated)  # stated clauses, then learned ones (same numbering as refs)

    def clause(ref: tuple[str, int]) -> tuple[int, ...]:
        return stated[ref[1]] if ref[0] == "c" else learned[ref[1]][0]

    def ref_of(i: int) -> tuple[str, int]:
        return ("c", i) if i < m else ("l", i - m)

    def up(values: dict[int, bool], reasons: dict[int, tuple[str, int] | None]):
        """D/F §1.2 UP over the stated clauses, then the learned ones: one assignment per pass,
        from the lowest-numbered unit clause; the lowest-numbered falsified clause is the conflict
        (`df_b.up`'s rule, inlined for speed)."""
        values, reasons = dict(values), dict(reasons)
        get = values.get
        while True:
            tr["work"] += len(allc)
            unit = None
            for i, c in enumerate(allc):
                nfree, free = 0, 0
                for l in c:
                    x = get(l if l > 0 else -l)
                    if x is None:
                        nfree += 1
                        free = l
                    elif x == (l > 0):
                        break
                else:
                    if nfree == 0:
                        if i >= m:
                            tr["learned_used"] += 1
                        return values, reasons, ref_of(i)
                    if nfree == 1 and unit is None:
                        unit = (i, free)
            if unit is None:
                return values, reasons, None
            i, l = unit
            if i >= m:
                tr["learned_used"] += 1
            values[abs(l)] = l > 0
            reasons[abs(l)] = ref_of(i)

    def analyse(conf: tuple[str, int], reasons: dict[int, tuple[str, int] | None]) -> tuple[frozenset[int], frozenset[int]]:
        """(the stated clauses, the decision variables) in the implication graph of a conflict."""
        used: set[int] = set()
        decisions: set[int] = set()
        done: set[int] = set()

        def add(ref: tuple[str, int]) -> list[int]:
            if ref[0] == "c":
                used.add(ref[1])
            else:
                used.update(learned[ref[1]][1])
            return [abs(l) for l in clause(ref)]

        stack = add(conf)
        while stack:
            v = stack.pop()
            if v in done:
                continue
            done.add(v)
            r = reasons.get(v)
            if r is None:
                decisions.add(v)
            else:
                stack += [u for u in add(r) if u != v]
        return frozenset(used), frozenset(decisions)

    def learn(values: dict[int, bool], decisions: frozenset[int], used: frozenset[int]) -> None:
        if not decisions:
            return
        lits = tuple(sorted(((-v if values[v] else v) for v in decisions), key=lambda l: (abs(l), l)))
        key = frozenset(lits)
        if key in seen_learned:
            return
        seen_learned.add(key)
        learned.append((lits, used))
        allc.append(lits)
        tr["learned"] += 1

    def node() -> None:
        if b is not None and tr["nodes"] >= b:
            raise _Budget
        if node_cap is not None and tr["nodes"] >= node_cap:
            raise RuntimeError(f"dfe search: node cap {node_cap} reached")
        tr["nodes"] += 1

    def rec(A: dict[int, bool], reasons: dict[int, tuple[str, int] | None]) -> tuple[frozenset[int], frozenset[int]]:
        if R.satisfied(A):
            raise _Sat(A)
        v = R.pick(A)
        first = R.val(A, v)
        parts = []
        for k, val in enumerate((first, not first)):
            node()
            tr["decisions" if k == 0 else "flips"] += 1
            A2, R2, conf = up({**A, v: val}, {**reasons, v: None})
            if conf is not None:
                tr["conflicts"] += 1
                res = analyse(conf, R2)
                if bt == "LEARN":
                    learn(A2, res[1], res[0])
            else:
                state["best"] = A2
                res = rec(A2, R2)
            if bt != "CHR" and v not in res[1]:
                if k == 0:
                    tr["backjumps"] += 1
                return res
            parts.append(res)
        out = (parts[0][0] | parts[1][0], (parts[0][1] | parts[1][1]) - {v})
        if bt == "LEARN" and out[1]:
            learn(A, out[1], out[0])
        return out

    try:
        A, reasons, conf = up({}, {})
        if conf is not None:
            res = analyse(conf, reasons)
        else:
            state["best"] = A
            res = rec(A, reasons)
        if res[1]:
            raise AssertionError("dfe search: the root refutation depends on a decision")
        if b is not None and tr["nodes"] >= b:  # dfb's loop checks the budget before resolving the last conflict
            return "BUDGET", dict(state["best"]), tr
        tr["core"] = sorted(res[0])
        return "UNSAT", None, tr
    except _Sat as sat:
        return "SAT", R.fill(sat.args[0]), tr
    except _Budget:
        return "BUDGET", dict(state["best"]), tr


def _cnf(task: SatTask) -> CNF:
    from reasoning_heuristics.heuristics.sat import effective_cnf

    if task.fixed:
        raise ValueError("dfe SAT members take tasks without fixed values")
    return effective_cnf(task)


def _trace(tr: dict[str, Any], status: str) -> dict[str, Any]:
    return {k: tr[k] for k in ("nodes", "work", "decisions", "flips", "conflicts", "backjumps", "learned",
                                "learned_used")} | {"exhausted": status == "BUDGET"}


def dpll_answer(cnf: CNF, params: dict[str, Any]) -> Prediction:
    order, value, bt = params.get("order", "MOMS"), params.get("value", "MAJ"), params.get("bt", "CHR")
    status, vals, tr = search(cnf, order, value, bt, params.get("b"))
    trace = _trace(tr, status)
    if status == "SAT":
        return Prediction(S.to_assignment(cnf, vals), trace)
    if status == "UNSAT":
        if params.get("core"):
            trace["core"] = B.cids(tr["core"])
            return Prediction(B.core_answer(cnf, tr["core"]), trace)
        return Prediction("UNSAT", trace)
    default = params.get("default", "UNSAT")
    if default == "UNSAT":
        return Prediction("UNSAT", trace)
    if default == "FILL":
        filled = B.Rules(cnf, order, value).fill(vals)
        trace["falsified"] = B.cids(B.falsified(cnf, filled))
        return Prediction(S.to_assignment(cnf, filled), trace)
    raise ValueError(f"unknown default {default!r}")


@member("dfe:DPLL-b", "D", "sat", "DEC / PROP / CONF events in order H with values V; CHR: BT to the latest decision, "
        "re-trying irrelevant decisions; CBJ: 'this conflict only involves x3 and x7', jumping back over the rest; "
        "LEARN: a derived constraint stated after a conflict and cited later; UNSAT only after every branch closes")
def dpll_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    return dpll_answer(_cnf(task), params)


@member("dfe:NOISY-EXACT", "nuisance", "sat", "completes the search (no cap, no GIVEUP); errors show as a false VERIFY "
        "or an unsound PROP", deterministic=False)
def noisy_exact_member(task: SatTask, params: dict[str, Any]) -> Prediction:
    """`dfb:NOISY-EXACT` on this engine: the exact answer survives the W clause visits of the complete
    DPLL[MOMS, MAJ, CHR] with probability (1 - p)^W (the same W as dfb's). A slip on a satisfiable
    formula is a false UNSAT or an infeasible SAT claim, half each; on an unsatisfiable one it is an
    infeasible SAT claim. With `core`, the exact UNSAT answer is UNSAT with a valid core."""
    cnf = _cnf(task)
    p = params.get("p", 1e-4)
    status, _, tr = search(cnf, "MOMS", "MAJ", "CHR")
    q = (1 - p) ** tr["work"]
    trace = {"p": p, "work": tr["work"], "P(exact)": round(q, 6)}
    if status == "SAT":
        return Prediction(None, trace, {"_exact": q, "UNSAT": (1 - q) / 2, "_other": (1 - q) / 2})
    if params.get("core"):
        return Prediction(None, trace, {B.VALID: q, "_other": 1 - q})
    return Prediction(None, trace, {"_exact": q, "_other": 1 - q})


# --- E11: obstruction certificates --------------------------------------------------------------------


def find_clique(g: Graph, size: int) -> list[str] | None:
    """The lexicographically first `size`-clique in listing order, or None."""
    for combo in itertools.combinations(g.vertices, size):
        if all(g.has_edge(u, v) for u, v in itertools.combinations(combo, 2)):
            return list(combo)
    return None


def find_odd_cycle(g: Graph) -> list[str] | None:
    """An odd cycle found by breadth-first 2-colouring in listing order, or None (bipartite)."""
    side: dict[str, int] = {}
    parent: dict[str, str | None] = {}
    for s in g.vertices:
        if s in side:
            continue
        side[s], parent[s] = 0, None
        queue = [s]
        while queue:
            u = queue.pop(0)
            for w in g.neighbours_listed(u):
                if w not in side:
                    side[w], parent[w] = 1 - side[u], u
                    queue.append(w)
                elif side[w] == side[u]:
                    pu, pw = [u], [w]
                    while parent[pu[-1]] is not None:
                        pu.append(parent[pu[-1]])
                    while parent[pw[-1]] is not None:
                        pw.append(parent[pw[-1]])
                    common = next(x for x in pu if x in pw)
                    return pu[:pu.index(common) + 1] + pw[:pw.index(common)][::-1]
    return None


def counting_certificate(cnf: CNF) -> dict[str, Any] | None:
    """A pigeonhole certificate (see the module docstring), or None."""
    pos = [i for i, c in enumerate(cnf.clauses) if all(l > 0 for l in c)]
    pos.sort(key=lambda i: (-len(cnf.clauses[i]), i))
    pigeons, used = [], set()
    for i in pos:
        vs = {abs(l) for l in cnf.clauses[i]}
        if not vs & used:
            pigeons.append(i)
            used |= vs
    conflict = {frozenset(abs(l) for l in c) for c in cnf.clauses if len(c) == 2 and all(l < 0 for l in c)}
    holes: list[list[int]] = []
    for v in [v for v in cnf.mention_order() if v in used]:
        for h in holes:
            if all(frozenset((v, u)) in conflict for u in h):
                h.append(v)
                break
        else:
            holes.append([v])
    if len(holes) < len(pigeons):
        return {"pigeons": len(pigeons), "holes": len(holes), "pigeon_clauses": B.cids(pigeons)}
    return None


def first_fit_k(g: Graph, k: int, fixed: dict[str, int] | None = None) -> dict[str, int]:
    """First fit in listing order with colours 1..k around the pre-placed vertices; a vertex with no
    free colour takes colour 1."""
    col: dict[str, int] = dict(fixed or {})
    for v in g.vertices:
        if v in col:
            continue
        used = {col[u] for u in g.adj[v] if u in col}
        col[v] = next((c for c in range(1, k + 1) if c not in used), 1)
    return col


@member("dfe:CERT", "graph", "coloring", "'impossible' only with a named obstruction: 'these four people all conflict, "
        "so three rooms cannot work' (or an odd cycle for two rooms); otherwise 'possible' with a quick assignment, "
        "or a search")
def cert_colouring(task: ColouringTask, params: dict[str, Any]) -> Prediction:
    from reasoning_heuristics.heuristics.coloring import effective_graph

    g = effective_graph(task)
    if task.k is None or task.complement:
        raise ValueError("dfe:CERT takes a k-colouring decision task")
    k = task.k
    for obs in params.get("obstructions", ["clique"]):
        if obs == "clique":
            found = find_clique(g, k + 1)
        elif obs == "odd-cycle":
            if k != 2:
                raise ValueError("the odd-cycle obstruction certifies 2-colouring only")
            found = find_odd_cycle(g)
        else:
            raise ValueError(f"unknown colouring obstruction {obs!r}")
        if found is not None:
            return Prediction("IMPOSSIBLE", {"obstruction": obs, "witness": found})
    fallback = params.get("fallback", "FF")
    if fallback == "FF":
        col = first_fit_k(g, k, task.fixed_dict())
        proper = all(col[u] != col[v] for u, v in g.edges)
        return Prediction({v: col[v] for v in g.vertices}, {"obstruction": None, "fallback": "FF", "proper": proper})
    if fallback == "SEARCH":
        # the zoo's SEARCH (forward checking); an exhaustive refutation is itself a certificate, and a search
        # that runs out of budget falls back to "possible" with its first-fit completion (Δ = FF-INFEAS)
        pred = run("coloring", "SEARCH", task, {"order": params.get("order", "DSATUR"), "b": params.get("b"),
                                                "default": "FF-INFEAS"})
        return Prediction(pred.answer, {**pred.trace_features, "obstruction": None, "fallback": "SEARCH"})
    raise ValueError(f"unknown fallback {fallback!r}")


@member("dfe:CERT", "graph", "sat", "'unsatisfiable' only with a counting argument ('seven people, six rooms'); otherwise "
        "a quick assignment, or a search")
def cert_sat(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _cnf(task)
    for obs in params.get("obstructions", ["counting"]):
        if obs != "counting":
            raise ValueError(f"unknown SAT obstruction {obs!r}")
        found = counting_certificate(cnf)
        if found is not None:
            return Prediction("UNSAT", {"obstruction": obs, **found})
    fallback = params.get("fallback", "FILL")
    if fallback == "FILL":
        vals = B.Rules(cnf, "MENTION", "TRUE").fill({})
        return Prediction(S.to_assignment(cnf, vals), {"obstruction": None, "fallback": "FILL",
                                                         "falsified": len(B.falsified(cnf, vals))})
    if fallback == "DPLL":
        pred = dpll_answer(cnf, {"default": "FILL", **{k: params[k] for k in ("order", "value", "bt", "b", "default") if k in params}})
        return Prediction(pred.answer, {**pred.trace_features, "obstruction": None, "fallback": "DPLL"})
    raise ValueError(f"unknown fallback {fallback!r}")
