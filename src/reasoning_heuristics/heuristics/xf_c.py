"""Group-native SAT members for I E7 (cross-formalism, reverse direction; I §1.5 "Added for E7").

I E7 renders a random 3-SAT base three ways: CNF (C), English switch rules (L-SW) and Karp's
group graph (G-GROUP: one group of three vertices per clause, an edge between every two
complementary literal occurrences, "pick exactly one vertex from each group, no two picked
vertices adjacent"). These members are the group graph's own constructive procedures, the
group-graph forms of C1 and C2. They are written here in clause terms (I §1.5: "PICK-FIRST in
clause terms: for each clause in order, make true its first literal not contradicting earlier
choices"); a vertex of group i is the i-th clause's literal at the same position, and two
vertices are adjacent exactly when their literals are complementary, so the clause form and
the graph form pick the same vertices (`generators.xf_c_util.pick_first_on_graph` runs the
graph form on the rendered graph, and I E7's set check asserts they agree).

- `PICK-FIRST` (C1): groups in listed order; pick the first vertex not adjacent to a picked one.
- `PICK-MINDEG` (C1, static score): as PICK-FIRST, but among the compatible vertices of a group
  pick the one of least degree in the group graph (= fewest complementary occurrences in the
  formula); ties: first in the group.
- `MCG` (C2, most-constrained group, DSATUR-like): repeatedly take the group with the fewest
  compatible vertices (ties: listed order) and pick its first compatible vertex.

Each aborts ("UNSAT": the format's IMPOSSIBLE / UNSAT) when a group has no compatible
vertex. A completed run's picks are consistent, so they satisfy every clause. The answer is the
assignment the picks state, in the C and L-SW answer convention: a variable is true iff one of
its positive literals is picked; every other variable is false. Definitions follow the scratch
implementation `scripts/cross_formalism/cf_other_bases.py` the vertical doc's numbers come from.

- `XF-POLARITY` (C0): the zoo's POLARITY read -ABORT, as everywhere else in the I vertical (I §1.6's
  collapse; the library's `polarity(abort=True)`): the one-shot majority-sign assignment is checked and
  a falsified clause answers UNSAT. (The zoo's C0 POLARITY returns its assignment unchecked.)
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Callable

from reasoning_heuristics.heuristics.base import Prediction, member, run
from reasoning_heuristics.heuristics.sat import effective_cnf
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.sat.cnf import CNF

D = "sat"


def picks_assignment(cnf: CNF, chosen: set[int]) -> dict[str, bool]:
    """The assignment a consistent set of picked literals states: true iff a positive literal of
    the variable is picked."""
    return {name: (i + 1) in chosen for i, name in enumerate(cnf.var_names)}


def _vertex(cnf: CNF, i: int, lit: int) -> str:
    return f"G{i + 1}:{'' if lit > 0 else '-'}{cnf.name(lit)}"


def pick_run(cnf: CNF, score: Callable[[int], Any] | None = None) -> tuple[set[int] | None, dict[str, Any]]:
    """PICK-FIRST (score None) or PICK-<score>: groups in listed order. Returns (chosen literals or
    None at a dead end, trace)."""
    chosen: set[int] = set()
    trace: dict[str, Any] = {"picks": [], "revisions": 0}
    for i, c in enumerate(cnf.clauses):
        cands = [l for l in c if -l not in chosen]
        if not cands:
            trace["dead_end"] = f"G{i + 1}"
            return None, trace
        if score is not None:
            cands = sorted(cands, key=lambda l: (score(l), c.index(l)))
        chosen.add(cands[0])
        trace["picks"].append(_vertex(cnf, i, cands[0]))
    return chosen, trace


def mcg_run(cnf: CNF) -> tuple[set[int] | None, dict[str, Any]]:
    chosen: set[int] = set()
    left = list(range(cnf.m))
    trace: dict[str, Any] = {"picks": [], "group_order": [], "revisions": 0}
    while left:
        def compatible(i: int) -> list[int]:
            return [l for l in cnf.clauses[i] if -l not in chosen]

        i = min(left, key=lambda j: (len(compatible(j)), j))
        cands = compatible(i)
        trace["group_order"].append(f"G{i + 1}")
        if not cands:
            trace["dead_end"] = f"G{i + 1}"
            return None, trace
        chosen.add(cands[0])
        trace["picks"].append(_vertex(cnf, i, cands[0]))
        left.remove(i)
    return chosen, trace


def _answer(cnf: CNF, chosen: set[int] | None, trace: dict[str, Any]) -> Prediction:
    if chosen is None:
        return Prediction("UNSAT", trace)
    return Prediction(picks_assignment(cnf, chosen), trace)


def _plain(task: SatTask) -> CNF:
    if task.fixed:
        raise ValueError("the group-native members are defined without fixed values")
    return effective_cnf(task)


@member("PICK-FIRST", "C1", D, "goes group by group (clause by clause) in the listed order, picking the first option that does not clash with an earlier pick; no revisions; IMPOSSIBLE at a group with no option left")
def pick_first(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _plain(task)
    return _answer(cnf, *pick_run(cnf))


@member("PICK-MINDEG", "C1", D, "groups in the listed order; within a group, picks the compatible option with the fewest clashes overall (static degree); no revisions")
def pick_mindeg(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _plain(task)
    occ = Counter(l for c in cnf.clauses for l in c)
    return _answer(cnf, *pick_run(cnf, score=lambda l: occ[-l]))


@member("MCG", "C2", D, "chooses next the group with the fewest options left that do not clash with the picks so far; picks its first such option; no revisions")
def mcg(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = _plain(task)
    return _answer(cnf, *mcg_run(cnf))


@member("XF-POLARITY", "C0", D, "value = static majority sign of each variable over all clauses; never refers to earlier "
        "commitments; a falsified clause is a dead end (-ABORT)")
def xf_polarity(task: SatTask, params: dict[str, Any]) -> Prediction:
    pred = run(D, "POLARITY", task, {})
    if pred.trace_features["falsified"]:
        return Prediction("UNSAT", {**pred.trace_features, "aborted": True})
    return pred
