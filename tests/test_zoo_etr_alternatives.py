"""The erotetic-theory extensions of 2026-12-02 (docs/HEURISTIC_TAXONOMY.md §3.3): ETR-default / ETR-1p in the open
format and under A/H E5's redefined "either ... or", and ETR-CNF, the theory's basic step on clause lists.

ETR-CNF reimplements PyETR's algebra for supposition-free propositional views, so it is checked state for state
against PyETR's own `basic_step` on small random formulas."""

from __future__ import annotations

import random

import numpy as np
import pytest
from pyetr import View
from pyetr.inference import basic_step

from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.entailment import effective_premises
from reasoning_heuristics.heuristics.etr import etr_clause_pass, etr_view_pass, view_text
from reasoning_heuristics.heuristics.tasks import EntailmentTask, SatTask
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF

L = F.lit
A, B, C, D = "sock:full", "sock:blue", "bat:narrow", "bat:wet"


def _pyetr_states(views: list[list[tuple[int, ...]]]) -> set[frozenset]:
    """PyETR's basic step on supposition-free views (lists of states of DIMACS literals, written {x1()~x2(), ...}),
    read back as sets of DIMACS literals."""
    def state(st):
        return "".join(("" if l > 0 else "~") + f"x{abs(l)}()" for l in st)

    out = basic_step([View.from_str("{" + ",".join(state(st) for st in v) + "}") for v in views])
    if out.is_falsum:
        return set()
    return {frozenset((1 if a.predicate.verifier else -1) * int(a.predicate.name[1:]) for a in s) for s in out.stage}


def test_etr_clause_pass_matches_pyetr_basic_step():
    rng = random.Random(20261202)
    for _ in range(150):
        n = rng.randint(2, 5)
        clauses = [tuple(rng.choice((1, -1)) * v for v in rng.sample(range(1, n + 1), rng.randint(1, min(3, n))))
                   for _ in range(rng.randint(1, 7))]
        mine, _ = etr_clause_pass(clauses, "etr")
        assert mine == _pyetr_states([[(l,) for l in c] for c in clauses]), clauses


def test_etr_view_pass_matches_pyetr_on_conjunctive_states():
    """Views whose states hold several literals: given values (one categorical state) and 'either A and B, or C'."""
    rng = random.Random(7)
    for _ in range(120):
        n = rng.randint(2, 5)

        def st():
            return tuple(rng.choice((1, -1)) * v for v in rng.sample(range(1, n + 1), rng.randint(1, min(3, n))))

        views = [[st() for _ in range(rng.randint(1, 3))] for _ in range(rng.randint(1, 5))]
        mine, _ = etr_view_pass(views, "etr")
        assert mine == _pyetr_states(views), views


def test_illusory_inference_on_clauses_and_the_falsum_rule():
    # "x1 or x2; x1 or x3": the answer step keeps {x1} only, so ETR never considers x2 & x3 (x1 false).
    states, _ = etr_clause_pass([(1, 2), (1, 3)], "etr")
    assert states == {frozenset({1}), frozenset({1, 3})}
    # A satisfiable formula ETR calls unsatisfiable: x2 is dropped at clause 2, and x1 is refuted at the end.
    clauses = [(1, 2), (1, 3), (-1,)]
    assert etr_clause_pass(clauses, "etr")[0] == set()
    assert etr_clause_pass(clauses, "filter")[0] == set()
    assert S.solve(CNF(("a", "b", "c"), tuple(clauses))) is not None


def test_etr_cnf_member_answers():
    cnf = CNF(("a", "b", "c"), ((1, 2), (1, 3), (-1,)))
    assert run("sat", "ETR-CNF", SatTask(cnf), {"procedure": "1p"}).answer == "UNSAT"
    # Reversed, "not a" comes first, but the kept contradictory case {not a, a} matches "a or b" best, so the theory's
    # own bookkeeping still ends in falsum ...
    assert run("sat", "ETR-CNF", SatTask(cnf), {}).answer == "UNSAT"
    # ... while a reasoner who drops contradictions as it goes finds the model on the reversed pass (not on the first).
    assert run("sat", "ETR-CNF", SatTask(cnf), {"mode": "filter", "procedure": "1p"}).answer == "UNSAT"
    assert run("sat", "ETR-CNF", SatTask(cnf), {"mode": "filter"}).answer == {"a": False, "b": True, "c": True}
    # Given values are one categorical premise (all of them hold), not a disjunction: "a; b" given, "not a or c".
    given = CNF(("a", "b", "c"), ((-1, 3),))
    assert run("sat", "ETR-CNF", SatTask(given, fixed=(("a", True), ("b", True))), {"procedure": "1p"}).answer \
        == {"a": True, "b": True, "c": True}
    # Any answer that is not UNSAT satisfies the formula; given values are kept.
    rng = np.random.default_rng(7)
    for _ in range(40):
        f = S.random_ksat(6, int(rng.integers(4, 15)), 3, rng, tuple(f"v{i}" for i in range(6)))
        for params in ({}, {"procedure": "1p"}, {"mode": "filter"}, {"mode": "absorb"}):
            a = run("sat", "ETR-CNF", SatTask(f, fixed=(("v0", True),)), params).answer
            assert a == "UNSAT" or (S.satisfies(f, a) and a["v0"] is True)


def test_etr_cnf_cap_is_not_computed():
    clauses = [(1, 2, 3)] * 1 + [(4, 5, 6), (7, 8, 9), (10, 11, 12)]
    states, peak = etr_clause_pass(clauses, "etr", cap=20)
    assert states is None and peak > 20


def test_open_format_is_the_yes_no_procedure_per_literal():
    # Illusory: "Either A and B, or C and D. B." ETR keeps the A-and-B case, so A "follows" in the open format too.
    prem = (F.disj(F.conj(L(A), L(B)), F.conj(L(C), L(D))), L(B))
    open_task = EntailmentTask(prem, None, "OPEN")
    for name in ("ETR-default", "ETR-1p"):
        lits = run("entailment", name, open_task, {}).answer
        yes = sorted(F.render_lit(a, pol) for a in F.atoms_of(prem) for pol in (True, False)
                     if run("entailment", name, EntailmentTask(prem, L(a, pol), "YN"), {}).answer == "YES")
        assert lits == yes
        assert F.render_lit(A, True) in lits  # the illusory conclusion
    assert run("entailment", "EXACT", open_task, {}).answer == [F.render_lit(B, True)]


@pytest.mark.parametrize("disjuncts", [((A,), (B,)), ((A, B), (C,)), ((A, B), (C, D)), ((A,), (B, C), (D,))])
def test_nor_reading_is_the_negated_or_view(disjuncts):
    """A/H E5's "either ..., or ..." redefined as "not even one of them holds": PyETR's negation of the "or" view."""
    f = F.disj(*[F.conj(*[L(a) for a in d]) if len(d) > 1 else L(d[0]) for d in disjuncts])
    task = EntailmentTask((f,), None, "OPEN", reading="nor")
    (nor,) = effective_premises(task)
    assert View.from_str(view_text(nor, "R1")).stage == View.from_str(view_text(f, "R1")).negation().stage


def test_readings_stated_and_textbook():
    prem = (F.disj(L(A), L(B)), F.disj(L(A), L(C)))
    stated = EntailmentTask(prem, None, "OPEN", reading="nor")
    # Stated (nor): not A, not B, not C, all categorical, so ETR is exact here.
    assert run("entailment", "ETR-default", stated, {}).answer == run("entailment", "EXACT", stated, {}).answer
    # Textbook reading: "A or B; A or C". ETR's answer step keeps the A case, an illusory "A".
    tb = run("entailment", "ETR-default", stated, {"reading": "textbook"})
    assert tb.answer == [F.render_lit(A, True)] and tb.trace_features["reading"] == "textbook"
    assert run("entailment", "EXACT", EntailmentTask(prem, None, "OPEN"), {}).answer == "NOTHING"


def _first_item(path: str, pred) -> dict:
    import gzip
    import json
    from pathlib import Path

    with gzip.open(Path(__file__).resolve().parent.parent / path, "rt", encoding="utf-8") as fh:
        for line in fh:
            it = json.loads(line)
            if pred(it):
                return it
    raise AssertionError(f"no matching item in {path}")


def test_overlay_records_and_preds_on_committed_items():
    """identify/etr_overlay.py: the members each unit gets, one answer each on the item's channel."""
    from reasoning_heuristics.identify.etr_overlay import etr_preds, etr_records
    from reasoning_heuristics.identify.spaces import space_for

    cases = [
        ("data/items/smoke/AH_E5_smoke_s1.jsonl.gz", "entailment_task",
         {"B4 ETR (ETR overlay)", "B4 ETR-1p (ETR overlay)", "B4 ETR (textbook reading) (ETR overlay)"}),
        ("data/items/smoke/AH_E7_smoke_s1.jsonl.gz", "entailment_task", {"B4 ETR (ETR overlay)", "B4 ETR-1p (ETR overlay)"}),
        ("data/items/smoke/B1G_E1_smoke_s1.jsonl.gz", "entailment_task", {"ETR (PyETR) (ETR overlay)", "ETR-1p (PyETR) (ETR overlay)"}),
        ("data/items/smoke/C_E2_smoke_s1.jsonl.gz", "sat_task", {"ETR-CNF (ETR overlay)"}),
        ("data/items/smoke/B4C4_E1_smoke_s1.jsonl.gz", "entailment_task", set()),  # ETR is listed there already
    ]
    for path, kind, labels in cases:
        it = _first_item(path, lambda i: i["instance"]["kind"] == kind)
        recs = etr_records(it)
        assert set(recs) == labels, (path, set(recs))
        assert not set(recs) & set(it["predictions"])
        if labels:
            preds = etr_preds(it, space_for(it))
            assert set(preds) == labels and all(p.kind == "det" for p in preds.values())


PREREG_AH_E5 = "data/items/prereg-2026-12-02/AH_E5-ENT_dev_s20261202.jsonl.gz"


def test_overlay_runs_read_only_on_the_prereg_ah_e5_set():
    """The pre-registration (2026-12-02) names the overlay as an exploratory analysis on its frozen A/H E5 set: it must
    run on that file and never change it (checked on the first 16 items to keep the suite fast; all 160 take ~50 s)."""
    import gzip
    import hashlib
    import json
    from pathlib import Path

    from reasoning_heuristics.identify.etr_overlay import etr_preds, etr_records
    from reasoning_heuristics.identify.spaces import space_for

    path = Path(__file__).resolve().parent.parent / PREREG_AH_E5
    if not path.exists():
        pytest.skip(f"{PREREG_AH_E5} is not on this branch yet (PR #91)")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    want = {"B4 ETR (ETR overlay)", "B4 ETR-1p (ETR overlay)", "B4 ETR (textbook reading) (ETR overlay)"}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        items = [json.loads(line) for _, line in zip(range(16), fh)]
    for it in items:
        before = json.dumps(it, sort_keys=True)
        assert set(etr_records(it)) == want
        assert {lbl for lbl, p in etr_preds(it, space_for(it)).items() if p.kind == "det"} == want
        assert json.dumps(it, sort_keys=True) == before
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest


def test_overlay_as_extra_members_of_a_unit_model():
    from reasoning_heuristics.identify.etr_overlay import etr_preds
    from reasoning_heuristics.identify.likelihood import UnitModel
    from reasoning_heuristics.identify.noise import NoiseModel
    from reasoning_heuristics.identify.templates import template_preds
    from reasoning_heuristics.identify.units import load_items, make_units
    from pathlib import Path

    units = make_units(load_items(Path(__file__).resolve().parent.parent / "data/items/smoke/AH_E5_smoke_s1.jsonl.gz"))
    um = UnitModel(units["AH_E5/ENT"], noise=NoiseModel.parse("KEQ-r"), extra_members=etr_preds)
    assert um.extra_labels == ["B4 ETR (ETR overlay)", "B4 ETR-1p (ETR overlay)", "B4 ETR (textbook reading) (ETR overlay)"]
    assert set(um.extra_labels) <= set(um.labels)
    both = UnitModel(units["AH_E5/SAT"], noise=NoiseModel.parse("KEQ-r"),
                     extra_members=lambda it, sp: {**template_preds(it, sp), **etr_preds(it, sp)})
    assert "ETR-CNF (ETR overlay)" in both.extra_labels and "ALL-TRUE (A1 template)" in both.extra_labels
    plain = UnitModel(units["AH_E5/ENT"], noise=NoiseModel.parse("KEQ-r"))
    assert plain.extra_labels == [] and not any("ETR overlay" in lbl for lbl in plain.labels)
