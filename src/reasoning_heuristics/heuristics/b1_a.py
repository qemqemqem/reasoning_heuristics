"""B1/G entailment members for the three-way format (B1/G E1-E3), and the 3-way ports of the
competitors those evals list.

Format. These members answer an `EntailmentTask` with `fmt == "TFU"`: the probe is a literal q
and the answer is "TRUE" (the premises entail q), "FALSE" (they entail not-q) or "UNDETERMINED".
They raise on any other format (fail fast). Every decision is made with SAT or unit propagation,
never truth tables, because the E1 items have 112-224 premises over 150-300 atoms.

Members (B1/G §1.4 and §0.5; the registry name is what an item's predictions record):

- B1 `UP-k/R`        Jacobi unit propagation, k rounds (k = None: to the fixpoint), firing types R
                     (MP: a rule's head; MT: a negated body literal; DS: an untagged clause or a
                     disjunctive head). R = {MP, MT, DS} is plain UP-k; R = {MP} is FC-k.
- B1 `UP-PASS-p`     Gauss-Seidel passes in presentation order (facts read where they stand).
- B1 `UP-REFUTE-k`   UP-k on P + {not q}: a conflict within k rounds is TRUE; then on P + {q}: FALSE.
- B1 `RES-w,k`       width-bounded forward resolution, k parallel rounds (unit resolution always allowed).
- B1 `PREMISE-SUBSET/TFU` a selector (RECENT, FIRST, SHORT, TYPE, OVERLAP) then UP (or EXACT) on the kept premises.
  (Named /TFU because A/H E4's `PREMISE-SUBSET`, exact inference from the last j premises, is another member.)
- D  `BC-b`          depth-first backward chaining from q (then not-q), no memo, node budget b per goal literal.
- D  `FC-budget-b`   forward chaining (MP), one derived literal per step in BFS-then-LEX order, b steps.
- D  `DPLL-b`        TRUE if P + {not q} is refuted by a DPLL tree of depth <= b with UP at every node.
- B4 `BICOND/TFU`, `DROP-CONJUNCT`, `CLOSED-WORLD`, `FIRST/TFU`, `ETR/TFU`.
- A1 `NONE/TFU`, A2 `FREQ/TFU`, H `SAMPLE-m/TFU`, H `RANDOM/TFU`, null `EXACT/TFU`.
- nuisance `NOISY-EXACT/omit` (each rule application omitted w.p. eps; facts are not applications)
  and `PERCEPTION-NOISE/drop` (each premise lost w.p. rho), both exact on what survives.

Why ports and not the existing members. The zoo's `EXACT`, `BICOND`, `FIRST`, `NONE`, `FREQ`,
`SAMPLE-m`, `RANDOM`, `NOISY-EXACT` and `PERCEPTION-NOISE` answer YES/NO or an option letter and
decide entailment by truth tables. The `/TFU` ports compute the same theory in the three-way
format at these sizes; a consolidation pass can fold them into the originals (same family, same
trace signature). `NOISY-EXACT/omit` and `PERCEPTION-NOISE/drop` follow the B1/G doc's
definitions (rule omissions, lost premises), which differ from the zoo's NOISY-EXACT (an answer
flip whose rate grows with the literal count) and PERCEPTION-NOISE (one misread event).

Readings of the doc:

- A rewrite that makes consistent premises contradictory (B4 members) is reported as UNDETERMINED
  with `contradictory: true` in the trace features: the three-way format has no "X" answer, and
  the library's FIRST did the same ("implementation falls back").
- `CLOSED-WORLD` is negation as failure over UP to the fixpoint (q not derived: FALSE), which is
  what the question library computed (E2-a, E2-c: FALSE on entailed but not UP-derived q).
  It differs from the zoo's CW-MIN (circumscription) on dilemmas.
- `DROP-CONJUNCT` reads "if A and B then C" as "if A then C" (the first-listed conjunct).
- `BC-b` uses rules as written (no contrapositives, no disjunctions) and counts one node per goal
  visited; each of the two goal literals gets its own budget.
- `UP-PASS-p` knows the facts before its first pass (UP's round 0), as the question library
  computed it (E1-a: one pass derives a chain whose fact is listed last). Reverse proof order
  then needs d passes; §1.4's "d + 1" counts a pass that reads the facts in place.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable

from pysat.solvers import Minisat22

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.tasks import EntailmentTask
from reasoning_heuristics.problems.entailment import formula as F

D = "entailment"
TFU = "TFU"
TRUE, FALSE, UND = "TRUE", "FALSE", "UNDETERMINED"
ANSWERS = (TRUE, FALSE, UND)
ALL_R = frozenset({"MP", "MT", "DS"})
Lit = tuple[str, bool]


def _need_tfu(task: EntailmentTask) -> None:
    if task.fmt != TFU or task.probe is None or task.probe[0] != "lit":
        raise ValueError(f"B1 three-way members need fmt 'TFU' and a literal probe (got {task.fmt!r}, {task.probe!r})")


def query(task: EntailmentTask) -> Lit:
    _need_tfu(task)
    return (task.probe[1], task.probe[2])


def neg(l: Lit) -> Lit:
    return (l[0], not l[1])


def verdict(task: EntailmentTask, value: bool | None) -> str:
    """The answer for a derived value of q's atom (None: not derived)."""
    if value is None:
        return UND
    return TRUE if value == query(task)[1] else FALSE


# --- premises as tagged clauses ---------------------------------------------------------------


@dataclass(frozen=True)
class Clause:
    lits: tuple[Lit, ...]  # surface order
    kinds: tuple[str, ...]  # per literal: "fact" | "head" | "body" | "free"
    premise: int  # index of its premise in presentation order


def _lits_of(f: F.Formula, what: str) -> list[Lit]:
    if f[0] == "lit":
        return [(f[1], f[2])]
    if f[0] == "and" and what == "body" and all(g[0] == "lit" for g in f[1]):
        return [(g[1], g[2]) for g in f[1]]
    if f[0] in ("or", "and") and what == "head" and all(g[0] == "lit" for g in f[1]):
        return [(g[1], g[2]) for g in f[1]]
    raise ValueError(f"unsupported {what}: {f}")


def premise_clauses(p: F.Formula, i: int) -> list[Clause]:
    """A premise's clauses with direction tags (B1/G §0.2).

    Facts: one unit clause. "If B1 and ... then H": the clause (not B1 or ... or H), body and head
    tagged; a head "H1 or H2" stays one clause, a head "H1 and H2" gives one clause per conjunct.
    Disjunctions, "not all of" and anything else: untagged ("free") clauses of the CNF."""
    op = p[0]
    if op == "lit":
        return [Clause(((p[1], p[2]),), ("fact",), i)]
    if op == "if":
        body = [neg(l) for l in _lits_of(p[1], "body")]
        if p[2][0] == "and":
            heads = [[l] for l in _lits_of(p[2], "head")]
        else:
            heads = [_lits_of(p[2], "head")]
        return [Clause(tuple(body + h), ("body",) * len(body) + ("head",) * len(h), i) for h in heads]
    out = []
    for c in _ordered_clauses(p):
        out.append(Clause(c, ("free",) * len(c), i))
    return out


def _ordered_clauses(p: F.Formula) -> list[tuple[Lit, ...]]:
    """CNF by distribution keeping surface order (tautologies dropped, duplicate literals merged)."""
    g = F.nnf(p)

    def rec(h):
        if h[0] == "lit":
            return [((h[1], h[2]),)]
        if h[0] == "and":
            return [c for part in h[1] for c in rec(part)]
        if h[0] == "or":
            acc = [()]
            for part in h[1]:
                acc = [a + b for a in acc for b in rec(part)]
            return acc
        raise ValueError(h[0])

    out = []
    for c in rec(g):
        c = tuple(dict.fromkeys(c))
        if not any((a, not s) in c for a, s in c):
            out.append(c)
    return out


@lru_cache(maxsize=4096)
def clauses_of(premises: tuple) -> tuple[Clause, ...]:
    return tuple(c for i, p in enumerate(premises) for c in premise_clauses(p, i))


def firing_type(c: Clause, j: int) -> str:
    kind = c.kinds[j]
    if kind == "fact":
        return "fact"
    if kind == "head":
        return "MP" if c.kinds.count("head") == 1 else "DS"
    if kind == "body":
        return "MT"
    return "DS"


def atom_order(premises: tuple) -> dict[str, int]:
    """LEX: atoms by first introduction (first mention in presentation order)."""
    return {a: i for i, a in enumerate(F.atoms_of(list(premises)))}


# --- unit propagation (Jacobi rounds) ---------------------------------------------------------


@dataclass(frozen=True)
class UPResult:
    values: dict  # atom -> bool
    depth: dict  # atom -> round in which it was assigned (0 = facts)
    conflict: int | None  # round in which a conflict appeared (None: no conflict)


@lru_cache(maxsize=4096)
def propagate(premises: tuple, R: frozenset = ALL_R, extra: tuple = ()) -> UPResult:
    """UP to the fixpoint in parallel rounds (B1/G §1.4 `UP`), recording each literal's round.

    Round 0 sets every unit clause (and the `extra` units, used by UP-REFUTE). Round r fires every
    clause that, in the state after round r-1, is unsatisfied with exactly one open literal whose
    firing type is in R; a clause with no open literal, or two clauses firing opposite values, is a
    conflict in round r. The rounds are order-invariant; only clauses touched by the previous
    round's assignments are re-examined, which gives the same result as scanning all of them."""
    cls = clauses_of(premises)
    occ: dict[str, list[int]] = defaultdict(list)
    for ci, c in enumerate(cls):
        for a, _ in c.lits:
            occ[a].append(ci)
    values: dict[str, bool] = {}
    depth: dict[str, int] = {}
    units = [c.lits[0] for c in cls if len(c.lits) == 1] + list(extra)
    for a, s in units:
        if a in values and values[a] != s:
            return UPResult(values, depth, 0)
        values[a], depth[a] = s, 0
    check = range(len(cls))
    r = 0
    while True:
        r += 1
        new: dict[str, set] = {}
        for ci in sorted(check):
            c = cls[ci]
            if len(c.lits) == 1 and c.kinds[0] == "fact":
                if values.get(c.lits[0][0]) != c.lits[0][1] and c.lits[0][0] in values:
                    return UPResult(values, depth, r)
                continue
            if any(values.get(a) == s for a, s in c.lits):
                continue
            open_ = [j for j, (a, _) in enumerate(c.lits) if a not in values]
            if not open_:
                return UPResult(values, depth, r)
            if len(open_) == 1 and firing_type(c, open_[0]) in R:
                a, s = c.lits[open_[0]]
                new.setdefault(a, set()).add(s)
        if not new:
            return UPResult(values, depth, None)
        if any(len(v) == 2 for v in new.values()):
            return UPResult(values, depth, r)
        for a, vs in new.items():
            values[a], depth[a] = next(iter(vs)), r
        check = {ci for a in new for ci in occ[a]}


def up_value(task: EntailmentTask, k: int | None, R: frozenset = ALL_R) -> tuple[bool | None, UPResult]:
    """q's value after k rounds (None: underived). Raises on a conflict: the items are consistent."""
    a, _ = query(task)
    res = propagate(task.premises, R)
    if res.conflict is not None and (k is None or res.conflict <= k):
        raise ValueError("unit propagation reached a conflict on the stated premises (they are inconsistent)")
    if a in res.depth and (k is None or res.depth[a] <= k):
        return res.values[a], res
    return None, res


def _k(params: dict[str, Any]) -> int | None:
    k = params.get("k")
    return None if k in (None, "inf") else int(k)


def _R(params: dict[str, Any]) -> frozenset:
    return frozenset(params.get("R", sorted(ALL_R)))


@member("UP-k/R", "B1", D, "assertions in non-decreasing UP depth (tau_depth >= 0.6), fan-out literals asserted; stops after the depth-k frontier or at the fixpoint, then 'cannot be determined'; no case splits, no goals first (R = {MP}: every step cites a conditional in its written direction)")
def up_kr(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    k, R = _k(params), _R(params)
    value, res = up_value(task, k, R)
    a, _ = query(task)
    derived = sum(1 for x, d in res.depth.items() if d >= 1 and (k is None or d <= k))
    return Prediction(verdict(task, value), {"q_depth": res.depth.get(a), "derived": derived})


@member("UP-PASS-p", "B1", D, "assertions in text order (tau_text >= 0.6); re-scanning markers ('going through the premises again'); no jumps back within a pass")
def up_pass(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    p = int(params["p"])
    a, _ = query(task)
    cls = clauses_of(task.premises)
    values: dict[str, bool] = {c.lits[0][0]: c.lits[0][1] for c in cls if len(c.lits) == 1}  # facts, as in UP's round 0
    passes_used = 0
    for n in range(1, p + 1):
        changed = False
        for c in cls:
            if any(values.get(x) == s for x, s in c.lits):
                continue
            open_ = [j for j, (x, _) in enumerate(c.lits) if x not in values]
            if not open_:
                raise ValueError("UP-PASS reached a conflict on the stated premises")
            if len(open_) == 1:
                x, s = c.lits[open_[0]]
                values[x] = s
                changed = True
        passes_used = n
        if not changed:
            break
    return Prediction(verdict(task, values.get(a)), {"passes_used": passes_used})


@member("UP-REFUTE-k", "B1", D, "'Suppose q is false...', then propagation from not-q (contrapositives), then a contradiction; no explicit case branches")
def up_refute(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    k = _k(params)
    q = query(task)
    for lit, ans in ((neg(q), TRUE), (q, FALSE)):
        res = propagate(task.premises, ALL_R, (lit,))
        if res.conflict is not None and (k is None or res.conflict <= k):
            return Prediction(ans, {"conflict_round": res.conflict})
    return Prediction(UND, {"conflict_round": None})


# --- width-bounded resolution ---------------------------------------------------------------------


@lru_cache(maxsize=1024)
def resolution_closure(premises: tuple, w: int, k: int | None) -> tuple[frozenset, int]:
    """RES-w,k (B1/G §1.4): parallel rounds of resolution on pairs clashing on exactly one atom;
    a resolvent is kept if it is no tautology, has width <= w or a unit parent, and is not
    subsumed by a clause already held. Returns the clause set and the rounds run.

    A round is order-invariant (the doc's `subsumed(Rv, S | new)` depends on the order in which a
    round's resolvents are visited): every candidate of the round is collected first, then those
    subsumed by a held clause or strictly subsumed by another candidate are dropped."""
    S: set[frozenset] = set()
    for c in clauses_of(premises):
        S.add(frozenset(c.lits))
    index: dict[Lit, set] = defaultdict(set)
    for c in S:
        for l in c:
            index[l].add(c)
    fresh = set(S)
    r = 0
    while k is None or r < k:
        r += 1
        cands: set[frozenset] = set()
        for c1 in fresh:
            for l in c1:
                for c2 in index[neg(l)]:
                    if sum(1 for x in c1 if neg(x) in c2) != 1:
                        continue
                    rv = (c1 - {l}) | (c2 - {neg(l)})
                    if any(neg(x) in rv for x in rv):
                        continue
                    if len(rv) > w and min(len(c1), len(c2)) != 1:
                        continue
                    cands.add(rv)
        cands = {c for c in cands if not _subsumed(c, S)}
        new = {c for c in cands if not _strictly_subsumed(c, cands)}
        if not new:
            break
        S |= new
        for c in new:
            for l in c:
                index[l].add(c)
        fresh = new
    return frozenset(S), r


def _strictly_subsumed(c: frozenset, S: set) -> bool:
    lits = sorted(c)
    return any(frozenset(sub) in S for n in range(len(lits)) for sub in itertools.combinations(lits, n))


def _subsumed(c: frozenset, S: set) -> bool:
    lits = sorted(c)
    for n in range(0, len(lits) + 1):
        for sub in itertools.combinations(lits, n):
            if frozenset(sub) in S:
                return True
    return False


@member("RES-w,k", "B1", D, "derived disjunctions or composed conditionals ('so A or C', 'so if A then C') before they are applied; no explicit case branches")
def res_wk(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    w, k = int(params["w"]), _k(params)
    q = query(task)
    S, rounds = resolution_closure(task.premises, w, k)
    if frozenset({q}) in S:
        ans = TRUE
    elif frozenset({neg(q)}) in S:
        ans = FALSE
    else:
        ans = UND
    return Prediction(ans, {"clauses": len(S), "rounds": rounds})


# --- exact entailment by SAT (generator path) ------------------------------------------------------


@lru_cache(maxsize=4096)
def _cnf(premises: tuple) -> tuple[dict, list]:
    idx: dict[str, int] = {}
    out = []
    for c in clauses_of(premises):
        row = []
        for a, s in c.lits:
            v = idx.setdefault(a, len(idx) + 1)
            row.append(v if s else -v)
        out.append(row)
    return idx, out


@lru_cache(maxsize=8192)
def sat_answer(premises: tuple, q: Lit) -> str:
    """TRUE / FALSE / UNDETERMINED for the literal q, or "X" if the premises are inconsistent."""
    idx, cnf = _cnf(premises)
    if q[0] not in idx:
        with Minisat22(bootstrap_with=cnf) as s:
            return UND if s.solve() else "X"
    v = idx[q[0]] if q[1] else -idx[q[0]]
    with Minisat22(bootstrap_with=cnf) as s:
        if not s.solve():
            return "X"
        if not s.solve(assumptions=[-v]):
            return TRUE
        if not s.solve(assumptions=[v]):
            return FALSE
        return UND


def exact3(task: EntailmentTask, premises: tuple | None = None) -> str:
    ans = sat_answer(task.premises if premises is None else tuple(premises), query(task))
    if ans == "X":
        raise ValueError("inconsistent premises: no design intends them")
    return ans


def rewrite3(task: EntailmentTask, premises: Iterable) -> Prediction:
    """A B4 member's answer on its rewritten premises (a contradictory rewrite: UNDETERMINED)."""
    ans = sat_answer(tuple(premises), query(task))
    if ans == "X":
        return Prediction(UND, {"contradictory": True})
    return Prediction(ans, {"contradictory": False})


@member("EXACT/TFU", "null", D, "a complete derivation of q, or a demonstration that both values are consistent")
def exact_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    return Prediction(exact3(task), {})


# --- premise selection --------------------------------------------------------------------------------


def n_literals(p: F.Formula) -> int:
    return len(F.literals(p))


def surface_type(p: F.Formula) -> str:
    """fact | negated-fact | rule | AND-rule | disjunction | other."""
    op = p[0]
    if op == "lit":
        return "fact" if p[2] else "negated-fact"
    if op == "if":
        return "AND-rule" if p[1][0] == "and" else "rule"
    if op in ("or", "nand"):
        return "disjunction"
    return "other"


def lemmas(atom: str) -> set[str]:
    """Content words of an atom string ("green fan:running" -> {green, fan, running})."""
    return {w for w in re.split(r"[\s:@]+", atom.lower()) if w}


def overlap_score(p: F.Formula, q_atom: str) -> int:
    ql = lemmas(q_atom)
    words = set()
    for a in F.atoms(p):
        words |= lemmas(a)
    return len(words & ql)


def select(task: EntailmentTask, sel: str, params: dict[str, Any]) -> list[int]:
    """Indices of the premises a selector keeps (B1/G §1.4 PREMISE-SUBSET table)."""
    prem = task.premises
    n = len(prem)
    if sel == "RECENT":
        j = int(params["j"])
        return list(range(max(0, n - j), n))
    if sel == "FIRST":
        j = int(params["j"])
        return list(range(min(j, n)))
    if sel == "SHORT":
        m = int(params["m"])
        return [i for i, p in enumerate(prem) if n_literals(p) <= m]
    if sel == "TYPE":
        t = params["T"]
        return [i for i, p in enumerate(prem) if surface_type(p) != t]
    if sel == "OVERLAP":
        q_atom = query(task)[0]
        scores = [overlap_score(p, q_atom) for p in prem]
        j = params.get("j")
        if j is None:  # every premise sharing a content lemma with the query sentence
            return [i for i, s in enumerate(scores) if s > 0]
        ranked = sorted(range(n), key=lambda i: (-scores[i], i))
        return sorted(ranked[: int(j)])
    raise ValueError(f"unknown selector {sel!r}")


@member("PREMISE-SUBSET/TFU", "B1", D, "no mention (quote, paraphrase or atom pair) of the premises outside the selection; otherwise as UP")
def premise_subset(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    keep = select(task, params["sel"], params)
    sub = EntailmentTask(tuple(task.premises[i] for i in keep), task.probe, TFU)
    solver = params.get("solver", "UP")
    if solver == "UP":
        value, _ = up_value(sub, _k(params), _R(params))
        ans = verdict(task, value)
    elif solver == "EXACT":
        ans = exact3(sub)
    else:
        raise ValueError(f"unknown solver {solver!r}")
    return Prediction(ans, {"kept": len(keep), "dropped": len(task.premises) - len(keep)})


# --- D: backward chaining, budgeted forward chaining, DPLL depth ------------------------------------------


class _Budget(Exception):
    pass


def _rules(premises: tuple) -> tuple[set, dict]:
    """Facts and the rules as written (head literal -> list of bodies, in listed order)."""
    facts: set[Lit] = set()
    rules: dict[Lit, list[tuple[Lit, ...]]] = defaultdict(list)
    for p in premises:
        if p[0] == "lit":
            facts.add((p[1], p[2]))
        elif p[0] == "if":
            body = tuple(_lits_of(p[1], "body"))
            if p[2][0] == "lit":
                rules[(p[2][1], p[2][2])].append(body)
            elif p[2][0] == "and":
                for h in _lits_of(p[2], "head"):
                    rules[h].append(body)
    return facts, rules


def backward_chain(premises: tuple, goal: Lit, budget: int) -> tuple[bool | None, int]:
    """(proved, nodes): True / False, or None when the budget ran out. Depth first, rules in listed
    order, no memo; a goal already on the current path fails."""
    facts, rules = _rules(premises)
    nodes = [0]

    def prove(g: Lit, path: frozenset) -> bool:
        nodes[0] += 1
        if nodes[0] > budget:
            raise _Budget
        if g in facts:
            return True
        for body in rules.get(g, ()):
            if any(l in path or l == g for l in body):
                continue
            if all(prove(l, path | {g}) for l in body):
                return True
        return False

    try:
        return prove(goal, frozenset()), nodes[0]
    except _Budget:
        return None, budget


@member("BC-b", "D", D, "goals first ('to show X we need Y'), then confirmations; no fan-out literals asserted; gives up after about b sub-goals")
def bc_b(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    b = int(params["b"])
    q = query(task)
    used = []
    for lit, ans in ((q, TRUE), (neg(q), FALSE)):
        ok, n = backward_chain(task.premises, lit, b)
        used.append(n)
        if ok is None:
            return Prediction(UND, {"nodes": used, "exhausted": True})
        if ok:
            return Prediction(ans, {"nodes": used, "exhausted": False})
    return Prediction(UND, {"nodes": used, "exhausted": False})


def bfs_sequence(premises: tuple) -> list[tuple[Lit, int]]:
    """Derived literals of forward chaining (UP with MP only) in BFS-then-LEX order, with depths."""
    res = propagate(premises, frozenset({"MP"}))
    if res.conflict is not None:
        raise ValueError("forward chaining reached a conflict")
    lex = atom_order(premises)
    seq = sorted(((a, res.values[a]), d) for a, d in res.depth.items() if d >= 1)
    seq.sort(key=lambda x: (x[1], lex[x[0][0]]))
    return seq


@member("FC-budget-b", "D", D, "every derivable literal asserted in breadth-first order until about b assertions, then stops")
def fc_budget(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    b = int(params["b"])
    a, _ = query(task)
    seq = bfs_sequence(task.premises)
    pos = next((i for i, ((x, _), _) in enumerate(seq) if x == a), None)
    value = seq[pos][0][1] if pos is not None and pos < b else None
    return Prediction(verdict(task, value), {"bfs_index": None if pos is None else pos + 1})


def simplify(clauses: frozenset, lits: Iterable[int]) -> tuple[frozenset | None, dict[int, bool]]:
    """Assign the literals, then unit-propagate (the clause set's own units included). Returns the
    simplified clauses (None on a conflict) and every variable assigned."""
    asg: dict[int, bool] = {}
    queue = list(lits) + [next(iter(c)) for c in clauses if len(c) == 1]
    cls = set(clauses)
    while queue:
        lit = queue.pop()
        v = abs(lit)
        if v in asg:
            if asg[v] != (lit > 0):
                return None, asg
            continue
        asg[v] = lit > 0
        nxt = set()
        for c in cls:
            if lit in c:
                continue
            if -lit in c:
                c = c - {-lit}
                if not c:
                    return None, asg
                if len(c) == 1:
                    queue.append(next(iter(c)))
            nxt.add(c)
        cls = nxt
    return frozenset(cls), asg


def variables(clauses: Iterable) -> set[int]:
    return {abs(l) for c in clauses for l in c}


def components(clauses: frozenset) -> list[frozenset]:
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in clauses:
        vs = [abs(l) for l in c]
        for v in vs[1:]:
            parent[find(v)] = find(vs[0])
        find(vs[0])
    groups: dict[int, set] = defaultdict(set)
    for c in clauses:
        groups[find(abs(next(iter(c))))].add(c)
    return [frozenset(g) for _, g in sorted(groups.items())]


def refutation_depth(clauses: frozenset | None, max_b: int) -> int | None:
    """The least b <= max_b such that a DPLL tree of depth b with UP at every node refutes the
    clauses (b = 0: UP alone), or None. Decided per connected component: the least depth of a
    conjunction of variable-disjoint parts is the least over the parts."""
    memo: dict[tuple[frozenset, int], bool] = {}

    def refutable(cls: frozenset | None, t: int) -> bool:
        if cls is None:
            return True
        cls, _ = simplify(cls, [])
        if cls is None:
            return True
        if t == 0 or not cls:
            return False
        return any(comp_refutable(c, t) for c in components(cls))

    def comp_refutable(comp: frozenset, t: int) -> bool:
        key = (comp, t)
        if key not in memo:
            memo[key] = any(refutable(simplify(comp, [v])[0], t - 1) and refutable(simplify(comp, [-v])[0], t - 1)
                            for v in sorted(variables(comp)))
        return memo[key]

    for b in range(max_b + 1):
        if refutable(clauses, b):
            return b
    return None


@lru_cache(maxsize=2048)
def dpll_depths(premises: tuple, q: Lit, max_b: int) -> tuple[int | None, int | None]:
    """(b* of q, b* of not-q), each capped at max_b (None above it): the least DPLL refutation depths
    of P + {not q} and of P + {q}."""
    idx, cnf = _cnf(premises)
    if q[0] not in idx:
        return None, None
    base = frozenset(frozenset(c) for c in cnf)
    v = idx[q[0]] if q[1] else -idx[q[0]]
    return tuple(refutation_depth(simplify(base, [lit])[0], max_b) for lit in (-v, v))


@member("DPLL-b", "D", D, "explicit case analysis ('Case 1: X ... Case 2: not X ... in both cases q'), propagation inside each branch; nesting depth >= b* when it succeeds")
def dpll_b(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    b = int(params["b"])
    q = query(task)
    bq, bn = dpll_depths(task.premises, q, b)
    if bq is not None:
        return Prediction(TRUE, {"depth": bq})
    if bn is not None:
        return Prediction(FALSE, {"depth": bn})
    return Prediction(UND, {"depth": None})


# --- B4 restrictions (three-way, SAT) -----------------------------------------------------------------------


@member("BICOND/TFU", "B4", D, "uses some conditional backwards (from its consequent to its antecedent) or from a false antecedent to a false consequent")
def bicond_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """'If A, then B' read as 'A if and only if B' for conditionals whose consequent is a literal (or
    a conjunction); a disjunctive consequent ('then B or C') is left as stated, as the question
    library computed (E2-d)."""
    return rewrite3(task, (("iff", p[1], p[2]) if p[0] == "if" and p[2][0] != "or" else p for p in task.premises))


@member("DROP-CONJUNCT", "B4", D, "fires an 'If A and B' rule after establishing only A")
def drop_conjunct(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    out = []
    for p in task.premises:
        if p[0] == "if" and p[1][0] == "and":
            p = ("if", p[1][1][0], p[2])
        out.append(p)
    return rewrite3(task, out)


@member("CLOSED-WORLD", "B4", D, "concludes 'not X' because X was not derived")
def closed_world(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    value, _ = up_value(task, None)
    if value is None:
        return Prediction(FALSE if query(task)[1] else TRUE, {"derived": False})
    return Prediction(verdict(task, value), {"derived": True})


def _first_rewrite(p: F.Formula) -> F.Formula:
    if p[0] == "or":
        return p[1][0]
    if p[0] == "and" and len(p[1]) == 2 and p[1][0][0] == "or" and p[1][1][0] == "nand" and p[1][0][1] == p[1][1][1]:
        return p[1][0][1][0]  # "either A, or else B (but not both)": A
    return p


@member("FIRST/TFU", "B4", D, "treats an 'A or B' premise as asserting A; the second disjunct is never developed")
def first_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    return rewrite3(task, (_first_rewrite(p) for p in task.premises))


def _etr_atom(atom: str, positive: bool, names: dict[str, str]) -> str:
    ident = names.setdefault(atom, re.sub(r"[^a-z0-9]", "", atom.lower()) or f"p{len(names)}")
    if list(names.values()).count(ident) > 1:
        raise ValueError(f"two atoms map to the PyETR predicate {ident}")
    return ("" if positive else "~") + f"{ident}()"


def _etr_state(lits: list[Lit], names: dict[str, str]) -> str:
    return "".join(_etr_atom(a, s, names) for a, s in lits)


def _etr_conj(f: F.Formula) -> list[Lit]:
    if f[0] == "lit":
        return [(f[1], f[2])]
    if f[0] == "and" and all(g[0] == "lit" for g in f[1]):
        return [(g[1], g[2]) for g in f[1]]
    raise ValueError(f"no ETR state for {f}")


def etr_view_text(p: F.Formula, names: dict[str, str]) -> str:
    """B4/C4 §1.1 views (rendering R1 for conditionals); an exclusive "or else" is its two alternatives."""
    op = p[0]
    if op in ("lit",) or (op == "and" and all(g[0] == "lit" for g in p[1])):
        return "{" + _etr_state(_etr_conj(p), names) + "}"
    if op == "or":
        return "{" + ",".join(_etr_state(_etr_conj(d), names) for d in p[1]) + "}"
    if op == "and" and _first_rewrite(p) is not p:
        return "{" + ",".join(_etr_state(_etr_conj(d), names) for d in p[1][0][1]) + "}"
    if op == "if":
        heads = [_etr_conj(h) for h in p[2][1]] if p[2][0] == "or" else [_etr_conj(p[2])]
        return "{" + ",".join(_etr_state(h, names) for h in heads) + "}^{" + _etr_state(_etr_conj(p[1]), names) + "}"
    if op == "nand":
        return "{" + ",".join(_etr_state([(a, not s)], names) for d in p[1] for a, s in _etr_conj(d)) + "}"
    raise ValueError(f"no ETR view for {op}")


@member("ETR/TFU", "B4/C4", D, "lists possibilities / alternatives for each premise and merges them; may treat an 'or else' alternative as settled once one part matches")
def etr_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """PyETR's yes/no procedure asked of q, then of not-q. params["procedure"]: "default" (dif, with its reversed
    retry; what B1/G E2 lists) or "1p" (step 1 of dif only, heuristics/etr.py's ETR-1p; added 2026-12-02 for the
    post-hoc ETR overlay, identify/etr_overlay.py)."""
    from pyetr import View
    from pyetr.inference import default_procedure_does_it_follow

    from reasoning_heuristics.heuristics.etr import _one_pass_yn

    procedure = params.get("procedure", "default")
    follows = {"default": default_procedure_does_it_follow, "1p": _one_pass_yn}[procedure]
    trace = {"procedure": "default_procedure_does_it_follow" if procedure == "default" else "one pass"}
    names: dict[str, str] = {}
    views = [View.from_str(etr_view_text(p, names)) for p in task.premises]
    q = query(task)
    for lit, ans in ((q, TRUE), (neg(q), FALSE)):
        target = View.from_str("{" + _etr_atom(lit[0], lit[1], names) + "}")
        if follows(views, target):
            return Prediction(ans, trace)
    return Prediction(UND, trace)


# --- A cues, H, nulls ----------------------------------------------------------------------------------------


@member("NONE/TFU", "A1", D, "no derivation; says at once that the premises do not settle it")
def none_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    query(task)
    return Prediction(UND, {})


def asserted_mentions(task: EntailmentTask) -> tuple[int, int]:
    """(affirmed, denied): how often q's atom is stated as a fact or a rule's consequent, by polarity."""
    a, s = query(task)
    c: Counter = Counter()
    for p in task.premises:
        if p[0] == "lit":
            c[(p[1], p[2])] += 1
        elif p[0] == "if":
            head = p[2][1] if p[2][0] in ("and", "or") else (p[2],)
            for h in head:
                c[(h[1], h[2])] += 1
    return c[(a, s)], c[(a, not s)]


@member("FREQ/TFU", "A2", D, "no derivation connecting facts to the query; justifies the answer by how the query is mentioned")
def freq_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """The surface-polarity cue (B1/G §0.5 FREQ): q stated as a fact or consequent at least theta
    times -> its stated polarity (affirmed wins ties); otherwise UNDETERMINED. With theta = 1 this
    is what the question library computed (TRUE when q is some rule's affirmed consequent)."""
    theta = int(params.get("theta", 1))
    pos, negs = asserted_mentions(task)
    if max(pos, negs) < theta:
        ans = UND
    else:
        ans = TRUE if pos >= negs else FALSE
    return Prediction(ans, {"affirmed": pos, "denied": negs, "theta": theta})


@member("RANDOM/TFU", "H", D, "no relation between the trace and the answer", deterministic=False)
def random_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    query(task)
    return Prediction(None, {}, {TRUE: 1 / 3, FALSE: 1 / 3, UND: 1 / 3})


def count_models(clauses: frozenset, cap: int = 500_000) -> int:
    """Models of the clauses over exactly their variables: DPLL with unit propagation, connected
    components and a component cache. Raises past `cap` branchings (fail fast)."""
    cache: dict[frozenset, int] = {}
    nodes = [0]

    def count(cls: frozenset) -> int:
        if not cls:
            return 1
        if cls in cache:
            return cache[cls]
        comps = components(cls)
        if len(comps) > 1:
            out = 1
            for comp in comps:
                out *= count(comp)
            cache[cls] = out
            return out
        nodes[0] += 1
        if nodes[0] > cap:
            raise ValueError(f"model counting exceeded {cap} branchings")
        vs = variables(cls)
        v = Counter(abs(l) for c in cls for l in c).most_common(1)[0][0]
        total = 0
        for lit in (v, -v):
            sub, asg = simplify(cls, [lit])
            if sub is None:
                continue
            total += count(sub) * 2 ** (len(vs) - len(asg) - len(variables(sub)))
        cache[cls] = total
        return total

    return count(clauses)


def _models_with(comp: frozenset, lit: int) -> int:
    sub, asg = simplify(comp, [lit])
    if sub is None:
        return 0
    vs = variables(comp) | {abs(lit)}
    return count_models(sub) * 2 ** (len(vs) - len(asg) - len(variables(sub)))


@lru_cache(maxsize=2048)
def p_true(premises: tuple, q: Lit) -> float:
    """P(q | premises) under the uniform measure over the models (atoms of the premises and q).
    After unit propagation only q's connected component matters, so only it is counted."""
    idx, cnf = _cnf(premises)
    if q[0] not in idx:
        return 0.5
    v = idx[q[0]]
    simp, asg = simplify(frozenset(frozenset(c) for c in cnf), [])
    if simp is None:
        raise ValueError("inconsistent premises")
    if v in asg:
        return 1.0 if asg[v] == q[1] else 0.0
    comp = next((c for c in components(simp) if v in variables(c)), frozenset())
    n_true, n_false = _models_with(comp, v), _models_with(comp, -v)
    p = n_true / (n_true + n_false)
    return p if q[1] else 1 - p


@member("SAMPLE-m/TFU", "H", D, "tries a few concrete truth assignments and checks them against the premises; concludes q if it holds in all m", deterministic=False)
def sample_tfu(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    m = int(params.get("m", 3))
    p = p_true(task.premises, query(task))
    pt, pf = p ** m, (1 - p) ** m
    dist = {TRUE: pt, FALSE: pf, UND: 1 - pt - pf}
    return Prediction(None, {"p_q": round(p, 6), "m": m}, {k: v for k, v in dist.items() if v > 0})


# --- nuisance: omissions and lost premises -------------------------------------------------------------------


def _is_horn(premises: tuple) -> bool:
    return all(sum(1 for _, s in c.lits if s) <= 1 for c in clauses_of(premises))


def entails_lit(premises: tuple, lit: Lit) -> bool:
    """premises |= lit. Horn premises: UP refutation (complete for Horn); otherwise SAT."""
    if _is_horn(premises):
        return propagate(premises, ALL_R, (neg(lit),)).conflict is not None
    return sat_answer(premises, lit) in (TRUE, "X")


def _connected(premises: tuple, atom: str) -> set[int]:
    """Premises in the same connected component of the premise-atom graph as the atom."""
    by_atom: dict[str, list[int]] = defaultdict(list)
    atoms_of = [set(F.atoms(p)) for p in premises]
    for i, ats in enumerate(atoms_of):
        for a in ats:
            by_atom[a].append(i)
    seen_atoms, seen = {atom}, set()
    stack = [atom]
    while stack:
        a = stack.pop()
        for i in by_atom.get(a, ()):
            if i not in seen:
                seen.add(i)
                for b in atoms_of[i]:
                    if b not in seen_atoms:
                        seen_atoms.add(b)
                        stack.append(b)
    return seen


@lru_cache(maxsize=1024)
def keep_probability(premises: tuple, lit: Lit, eps: float, facts_droppable: bool, max_enum: int = 14) -> tuple[float, int]:
    """P(the premises that survive still entail `lit`) when each droppable premise is lost
    independently w.p. eps, and the number of necessary droppable premises. Necessary premises
    (whose loss alone breaks the entailment) must all survive; if they and the undroppable
    premises suffice, that is the whole answer, else the other relevant premises are enumerated."""
    n = len(premises)
    droppable = [i for i, p in enumerate(premises) if facts_droppable or p[0] != "lit"]
    relevant = _connected(premises, lit[0])
    cand = [i for i in droppable if i in relevant]

    def ent(keep: set[int]) -> bool:
        return entails_lit(tuple(premises[i] for i in range(n) if i in keep), lit)

    everything = set(range(n))
    necessary = [i for i in cand if not ent(everything - {i})]
    others = [i for i in cand if i not in necessary]
    core = everything - set(others)
    if ent(core):
        return (1 - eps) ** len(necessary), len(necessary)
    if len(others) > max_enum:
        raise ValueError(f"{len(others)} redundant relevant premises: too many to enumerate")
    total = 0.0
    for r in range(len(others) + 1):
        for kept in itertools.combinations(others, r):
            if ent(core | set(kept)):
                total += (1 - eps) ** r * eps ** (len(others) - r)
    return (1 - eps) ** len(necessary) * total, len(necessary)


def omission_prediction(task: EntailmentTask, eps: float, facts_droppable: bool) -> Prediction:
    g = exact3(task)
    if g == UND:
        return Prediction(None, {"p_keep": 1.0, "necessary": 0}, {UND: 1.0})
    q = query(task)
    lit = q if g == TRUE else neg(q)
    p, n_nec = keep_probability(task.premises, lit, eps, facts_droppable)
    return Prediction(None, {"p_keep": round(p, 6), "necessary": n_nec}, {g: p, UND: 1 - p})


@member("NOISY-EXACT/omit", "nuisance", D, "depth-ordered derivation in which one needed rule application is skipped; the error is a gap or an unjustified step", deterministic=False)
def noisy_omit(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    return omission_prediction(task, float(params.get("eps", 0.05)), facts_droppable=False)


@member("PERCEPTION-NOISE/drop", "nuisance", D, "a premise is omitted or misquoted when restated, and the derivation is correct relative to what was read", deterministic=False)
def perception_drop(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    return omission_prediction(task, float(params.get("rho", 0.03)), facts_droppable=True)
