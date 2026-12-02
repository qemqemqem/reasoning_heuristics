"""ETR members, wrapping PyETR 1.0.0 (pinned in pyproject.toml).

    ETR-default  dif for yes/no: pyetr.inference.default_procedure_does_it_follow
                 dip for MC: pyetr.inference.default_inference_procedure, mapped to the
              MC option that is logically equivalent to PyETR's output ("None of these"
              if no option is)
    ETR-1p    one pass only: yes/no = step (1) of dif with no reversed retry; MC = step (1)
              of dip with no retry

Open format ("which single facts must be true?", A/H E5 and E7; added 2026-12-02): every
literal over the premises' atoms whose yes/no verdict, by the member's own procedure, is YES
("does it follow that the motor is running?"), sorted; "NOTHING" if none. So the open answer is
the yes/no member asked once per literal, and the two formats cannot disagree.

Views (B4/C4 §1.1): atoms "subject:predicate" become unary predicates over constants,
`predicate(subject())`; other atoms become nullary predicates. No issue marks (nothing
in the English marks issue). Conditionals use rendering R1 `{B}^{A}` or R2 `{A B}^{A}`
(params["rendering"]); "iff" is `{A B, ~A ~B}`. A/H E5's redefined "either ... or" (the task's
"nor" reading: "not even one of A and B is true") is the negation of the "or" view, PyETR's
[Γ]ⁿ: one state per choice of a negated literal from each disjunct. The premises are read as
the prompt defines them (`effective_premises`), like FIRST and EXACT; params["reading"] =
"textbook" reads "either ... or" as the usual inclusive "or" whatever the prompt says (ETR plus
A3 textbook transfer).

These members are the zoo's erotetic theory (Koralus & Mascarenhas 2013; Koralus 2022), the
theory Richardson et al. (ICLR 2026, arXiv 2506.11128) tested on LLMs. Its characteristic error is
alternative dropping: Update's answer step keeps only the alternatives of the current view that
share the most atoms with the incoming premise (PyETR's atomic answer, Def. 5.12), so a
disjunction's question is treated as settled by any premise that matches one alternative
("either A and B, or C and D; B; so A?": yes). docs/HEURISTIC_TAXONOMY.md §3.3 maps the family (B4e) across domains.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from pyetr import View
from pyetr.inference import basic_step, default_inference_procedure, default_procedure_does_it_follow
from pyetr.stateset import SetOfStates, State

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.entailment import cat_lits, effective_premises, is_categorical, mc_letter
from reasoning_heuristics.heuristics.tasks import EntailmentTask
from reasoning_heuristics.problems.entailment import formula as F

D = "entailment"
_IDENT = re.compile(r"^[a-z][a-z0-9]*$")


def pred_subj(atom: str) -> tuple[str, str | None]:
    """PyETR predicate and constant names for one of our atoms."""
    if "@" in atom:
        name, phrase = atom.split("@", 1)
        pred, subj = re.sub(r"[^a-z0-9]", "", phrase.lower()), re.sub(r"[^a-z0-9]", "", name.lower())
    elif ":" in atom:
        subj, pred = atom.split(":", 1)
    else:
        return f"p{atom}", None
    assert _IDENT.match(subj) and _IDENT.match(pred), atom
    return pred, subj


def atom_text(atom: str, positive: bool) -> str:
    pred, subj = pred_subj(atom)
    core = f"{pred}({subj}())" if subj else f"{pred}()"
    return core if positive else "~" + core


def _state(lits) -> str:
    return "".join(atom_text(a, s) for a, s in lits)


def view_text(f: F.Formula, rendering: str) -> str:
    if is_categorical(f):
        return "{" + _state(cat_lits(f)) + "}"
    op = f[0]
    if op == "or":
        return "{" + ",".join(_state(cat_lits(d)) for d in f[1]) + "}"
    if op == "if":
        a = cat_lits(f[1])
        # A disjunctive consequent ("E only if A or B", B4/C4 E5's closure) gives one state per disjunct.
        heads = [cat_lits(d) for d in f[2][1]] if f[2][0] == "or" else [cat_lits(f[2])]
        if rendering == "R1":
            return "{" + ",".join(_state(b) for b in heads) + "}^{" + _state(a) + "}"
        if rendering == "R2":
            return "{" + ",".join(_state(a + b) for b in heads) + "}^{" + _state(a) + "}"
        raise ValueError(rendering)
    if op == "iff":
        a, b = cat_lits(f[1]), cat_lits(f[2])
        return "{" + _state(a + b) + "," + _state([(x, not s) for x, s in a + b]) + "}"
    if op == "nand":
        return "{" + ",".join(_state([(x, not s)]) for d in f[1] for x, s in cat_lits(d)) + "}"
    if op == "nor":
        return "{" + ",".join(_state(s) for s in _nor_states(f)) + "}"
    raise ValueError(f"no ETR view for {op}")


def _nor_states(f: F.Formula) -> list[list[tuple[str, bool]]]:
    """The states of [Γ]ⁿ for Γ the "or" view of f's disjuncts (PyETR's SetOfStates.negation): one
    state per choice of one negated literal from each disjunct, contradictory states kept (Update
    leaves them to the final falsum factor), duplicates merged, in canonical order."""
    states: set[frozenset] = {frozenset()}
    for d in f[1]:
        states = {s | {(a, not pos)} for s in states for a, pos in cat_lits(d)}
    return sorted((sorted(s, key=lambda l: (l[0], not l[1])) for s in states), key=lambda s: [(a, not p) for a, p in s])


def reading_premises(task: EntailmentTask, params: dict[str, Any]) -> list[F.Formula]:
    """The premises as the member reads them: as the prompt defines them, or (params["reading"] =
    "textbook") with "either ... or" in its usual inclusive meaning."""
    reading = params.get("reading", "stated")
    if reading == "stated":
        return effective_premises(task)
    if reading == "textbook":
        return list(task.premises)
    raise ValueError(f"reading {reading!r}")


def views(task: EntailmentTask, rendering: str, params: dict[str, Any] | None = None) -> list[View]:
    return [View.from_str(view_text(p, rendering)) for p in reading_premises(task, params or {})]


def view_to_formula(v: View, atom_names: dict[str, str]) -> F.Formula | None:
    """A view's stage as a DNF formula over our atoms (None for verum/falsum).

    PyETR keeps states and atoms in frozensets, whose iteration order depends on the hash seed,
    so the literals of each state and the states themselves are put in canonical order (by atom
    label, positive first; states by their sorted literals)."""
    if v.is_verum or v.is_falsum:
        return None
    states = []
    for state in v.stage:
        lits = []
        for a in state:
            key = f"{a.predicate.name}({','.join(str(t) for t in a.terms)})"
            lits.append((atom_names[key], bool(a.predicate.verifier)))
        states.append(sorted(lits, key=lambda l: (l[0], not l[1])))
    if any(not s for s in states):
        return None
    states.sort(key=lambda s: [(a, not p) for a, p in s])
    disjuncts = [F.conj(*[F.lit(a, p) for a, p in s]) for s in states]
    return disjuncts[0] if len(disjuncts) == 1 else F.disj(*disjuncts)


def _atom_names(task: EntailmentTask) -> dict[str, str]:
    names = {}
    for a in F.atoms_of(list(task.premises) + ([task.probe] if task.probe else []) + list(task.options)):
        pred, subj = pred_subj(a)
        key = f"{pred}({subj})" if subj else f"{pred}()"
        if key in names and names[key] != a:
            raise ValueError(f"two atoms map to the same PyETR atom {key}")
        names[key] = a
    return names


def _one_pass_yn(vs: list[View], target: View) -> bool:
    g = basic_step(vs)
    out = g.suppose(
        View.with_restriction(stage=target.supposition, supposition=SetOfStates({State({})}),
                              dependency_relation=target.dependency_relation,
                              issue_structure=target.issue_structure, weights=None)
    ).query(target)
    return out == target


_CALLED = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?=\()")  # a predicate or constant name in view text


def _canonical_names(texts: tuple[str, ...]) -> tuple[str, ...]:
    """Rename predicates and constants bijectively, in order of first appearance across the texts."""
    names: dict[str, str] = {}
    return tuple(_CALLED.sub(lambda m: names.setdefault(m.group(0), f"n{len(names)}"), t) for t in texts)


def yn_verdict(procedure: str, premises: tuple[str, ...], probe: str) -> bool:
    """A yes/no verdict from view texts: "default" = default_procedure_does_it_follow, "1p" = one
    pass. Memoised on the problem up to renaming, so isomorphic items (B4/C4 E3's chains in every
    frame) run PyETR once; the verdicts do not depend on names."""
    return _yn_cached(procedure, _canonical_names(premises + (probe,)))


@lru_cache(maxsize=4096)
def _yn_cached(procedure: str, texts: tuple[str, ...]) -> bool:
    vs, target = [View.from_str(t) for t in texts[:-1]], View.from_str(texts[-1])
    if procedure == "default":
        return bool(default_procedure_does_it_follow(vs, target))
    if procedure == "1p":
        return bool(_one_pass_yn(vs, target))
    raise ValueError(procedure)


def _one_pass_dip(vs: list[View]) -> View:
    g = basic_step(vs)
    for i, v in enumerate(vs):
        g = g.factor(v.depose() if i == 0 else v)
    return View.get_verum() if (g.is_verum or g.is_falsum) else g


def _mc_from_view(task: EntailmentTask, out: View) -> tuple[str, str]:
    f = view_to_formula(out, _atom_names(task))
    if f is None:
        return mc_letter(task, None), "verum"
    for i, o in enumerate(task.options):
        if F.entails([f], o) and F.entails([o], f):
            return mc_letter(task, i), F.render(f)
    return mc_letter(task, None), F.render(f)


def _open_answer(procedure: str, task: EntailmentTask, prem: list[F.Formula], rendering: str) -> list[str] | str:
    """The open format: the literals over the premises' atoms that the yes/no procedure endorses."""
    texts = tuple(view_text(p, rendering) for p in prem)
    lits = sorted(F.render_lit(a, pol) for a in F.atoms_of(task.premises) for pol in (True, False)
                  if yn_verdict(procedure, texts, view_text(F.lit(a, pol), rendering)))
    return lits or "NOTHING"


@member("ETR-default", "B4/C4", D, "premise-by-premise processing; keeps the cases sharing most literals with each premise; contradicted cases kept until the end; a second pass from the other end if the first is inconclusive")
def etr_default(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """The default PyETR procedure for the task's format (dif for YN and, literal by literal, for
    OPEN; dip for MC)."""
    rendering = params.get("rendering", "R1")
    prem = reading_premises(task, params)
    extra = {"reading": params["reading"]} if "reading" in params else {}
    if task.fmt == "YN":
        ok = yn_verdict("default", tuple(view_text(p, rendering) for p in prem), view_text(task.probe, rendering))
        return Prediction("YES" if ok else "NO", {"procedure": "default_procedure_does_it_follow", "rendering": rendering, **extra})
    if task.fmt == "MC":
        letter, text = _mc_from_view(task, default_inference_procedure(views(task, rendering, params)))
        return Prediction(letter, {"procedure": "default_inference_procedure", "output": text, "rendering": rendering, **extra})
    if task.fmt == "OPEN":
        return Prediction(_open_answer("default", task, prem, rendering),
                          {"procedure": "default_procedure_does_it_follow, per literal", "rendering": rendering, **extra})
    raise ValueError(task.fmt)


@member("ETR-1p", "B4/C4", D, "premise-by-premise processing in a single pass; no second pass")
def etr_one_pass(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    rendering = params.get("rendering", "R1")
    prem = reading_premises(task, params)
    extra = {"reading": params["reading"]} if "reading" in params else {}
    if task.fmt == "YN":
        ok = yn_verdict("1p", tuple(view_text(p, rendering) for p in prem), view_text(task.probe, rendering))
        return Prediction("YES" if ok else "NO", {"procedure": "one pass", "rendering": rendering, **extra})
    if task.fmt == "MC":
        letter, text = _mc_from_view(task, _one_pass_dip(views(task, rendering, params)))
        return Prediction(letter, {"procedure": "one pass", "output": text, "rendering": rendering, **extra})
    if task.fmt == "OPEN":
        return Prediction(_open_answer("1p", task, prem, rendering), {"procedure": "one pass, per literal", "rendering": rendering, **extra})
    raise ValueError(task.fmt)


# --- ETR on clause lists (SAT), added 2026-12-02 ---------------------------------------------------------------
#
# The search-domain form of the erotetic theory (docs/HEURISTIC_TAXONOMY.md §3.3). A clause "x or not y or z" is the
# disjunctive view {x, ~y, z}, as B4/C4 §1.1 reads "either ... or" and as I E8 renders clausal logic, and a SAT question
# is answered from PyETR's basic step over the clauses in their listed order (Def. 4.47): T[P1]ᴰ[P2]^↻...[Pn]^↻[⊥]ꟳ.
# For these supposition-free propositional views, Update (Def. 4.34) is the answer step followed by Merge: the answer
# keeps the states of the current view that share the most atoms with the clause (atomic answer, Def. 5.12; the
# equilibrium answer is idle without weights), and Merge replaces each kept state γ by γ ∪ {l} for each literal l of
# the clause (Def. 5.26 with Ψ = verum). The first premise's depose (Def. 5.23) adds nothing to a supposition-free
# view, and contradictory states stay until the final falsum factor (Def. 5.17). The procedure here is that algebra
# on sets of literals (bitsets), checked state for state against PyETR on small formulas
# (tests/test_zoo_etr_alternatives.py). PyETR itself does not finish at the zoo's sizes (I §0.2 fact 5: 18 s for 40
# premises, over 120 s beyond).
#
# The answer: UNSAT if the final view is falsum (every state contradictory); otherwise the canonically first
# surviving state with every variable it leaves open set true. Every surviving state holds a literal of every clause,
# so that answer satisfies the formula whatever the open variables are set to. Given values (C E5) come first, as one
# categorical view. params:
#   procedure  "default": if the pass in listed order ends in falsum, a second pass with the premises reversed (the
#              retry of the default procedures, Def. 4.47 step 2); UNSAT only if both end in falsum. "1p": one pass.
#   mode       "etr" (the theory as PyETR states it), or two sensitivity variants that keep the answer step but repair
#              the bookkeeping: "filter" drops contradictory states after every update (a reasoner who checks
#              consistency as it goes), and "absorb" also leaves a kept state unchanged when it already holds one of
#              the view's states (a clause it satisfies), so dropping alternatives is the procedure's only departure
#              from breadth-first search.
#   cap        the largest number of states held at once (default 50,000); above it the member is not computed
#              (answer None, trace "n/c"), a rule by size, never by time.

ETR_CNF_CAP = 50_000


def etr_view_pass(views: list[list[tuple[int, ...]]], mode: str = "etr", cap: int = ETR_CNF_CAP) -> tuple[set[frozenset] | None, int]:
    """The final view's consistent states after one pass over supposition-free views (each a list of states, each
    state a tuple of DIMACS literals: a clause is one state per literal, given values one state), None above `cap`,
    and the peak count.

    States are bitsets (bit 2(v-1) for v, bit 2(v-1)+1 for not-v). States only grow along a pass, so a contradictory
    state stays contradictory: once every state is contradictory the final falsum factor leaves nothing, and the pass
    stops there with the same result (contradictory states still compete in the answer step until then)."""
    if mode not in ("etr", "filter", "absorb"):
        raise ValueError(f"mode {mode!r}")
    bit = {lit: 1 << (2 * (abs(lit) - 1) + (lit < 0)) for view in views for st in view for lit in st}
    n_vars = max((abs(lit) for lit in bit), default=0)
    pos_mask = sum(1 << (2 * i) for i in range(n_vars))

    def contradictory(st: int) -> bool:
        return bool(st & pos_mask & (st >> 1))

    states: set[int] = {0}
    peak = 1
    for view in views:
        deltas = [sum(bit[lit] for lit in set(st)) for st in view]
        mask = 0
        for d in deltas:
            mask |= d
        overlap = {st: (st & mask).bit_count() for st in states}
        best = max(overlap.values())
        kept = [st for st, o in overlap.items() if o == best]
        if mode == "absorb":  # a kept state that already holds one of the view's states is left as it is
            states = {st for st in kept if any(st & d == d for d in deltas)}
            states |= {st | d for st in kept if not any(st & d == d for d in deltas) for d in deltas}
        else:
            states = {st | d for st in kept for d in deltas}
        if mode != "etr":
            states = {st for st in states if not contradictory(st)}
        if not states or all(contradictory(st) for st in states):
            return set(), max(peak, len(states))
        peak = max(peak, len(states))
        if peak > cap:
            return None, peak
    return {frozenset(lit for lit, b in bit.items() if st & b) for st in states if not contradictory(st)}, peak


def etr_clause_pass(clauses: list[tuple[int, ...]], mode: str = "etr", cap: int = ETR_CNF_CAP) -> tuple[set[frozenset] | None, int]:
    """`etr_view_pass` over clauses, each read as the disjunctive view {l1, l2, ...}."""
    return etr_view_pass([[(lit,) for lit in c] for c in clauses], mode, cap)


def _canonical_state(states: set[frozenset]) -> frozenset:
    return min(states, key=lambda s: sorted((abs(lit), lit < 0) for lit in s))


@member("ETR-CNF", "B4/C4", "sat", "takes the clauses one at a time as 'either ... or' alternatives; keeps only the cases "
        "that share the most literals with the next clause (a clause matched by a kept case counts as answered); "
        "contradicted cases kept until the end; 'unsatisfiable' when every case it kept is contradictory")
def etr_cnf(task, params: dict[str, Any]) -> Prediction:
    from reasoning_heuristics.heuristics.sat import effective_cnf
    from reasoning_heuristics.problems.sat import cnf as S

    procedure, mode, cap = params.get("procedure", "default"), params.get("mode", "etr"), params.get("cap", ETR_CNF_CAP)
    if procedure not in ("default", "1p"):
        raise ValueError(f"procedure {procedure!r}")
    if task.target is not None:
        raise ValueError("ETR-CNF answers assignments and SAT/UNSAT, not single-variable questions")
    cnf = effective_cnf(task)
    # given values: one categorical view (a single state), listed before the clauses as the prompts list them
    given = [[tuple(cnf.index(v) * (1 if b else -1) for v, b in task.fixed)]] if task.fixed else []
    premises = given + [[(lit,) for lit in c] for c in cnf.clauses]
    passes = [premises] + ([premises[::-1]] if procedure == "default" else [])
    trace: dict[str, Any] = {"procedure": procedure, "mode": mode, "passes": 0, "peak_states": 0}
    for views in passes:
        states, peak = etr_view_pass(views, mode, cap)
        trace["passes"] += 1
        trace["peak_states"] = max(trace["peak_states"], peak)
        if states is None:
            return Prediction(None, {**trace, "n/c": f"more than {cap} states"})
        if states:
            values = {abs(lit): lit > 0 for lit in _canonical_state(states)}
            for v in range(1, cnf.n + 1):
                values.setdefault(v, True)
            assignment = S.to_assignment(cnf, values)
            if task.declared:
                assignment = {v: assignment.get(v, True) for v in task.declared}
            return Prediction(assignment, {**trace, "surviving_states": len(states)})
    return Prediction("UNSAT", {**trace, "surviving_states": 0})
