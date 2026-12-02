"""B4/C4 E5 (abduction / diagnosis): library reproduction, ground truth against brute force, the
closure-premise extensions of the zoo, the set invariants and determinism."""

import itertools

import pytest

from libparse import library
from reasoning_heuristics.generators import b4_a_util as U
from reasoning_heuristics.generators import b4_e5 as G
from reasoning_heuristics.generators.common import predict_all
from reasoning_heuristics.heuristics.entailment import alts, mm_initial
from reasoning_heuristics.heuristics.etr import view_text
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.validate.checks import check_leakage, run_checks
from reasoning_heuristics.validate.truth import truth

LIB = ("the blue lever@pulled", "the red lever@pulled", "the bell@ringing")
# Library columns computed the same way here. Not compared: MM-S1 / MM-G / MM-elim (the zoo's port
# gives no suppression, see the module docstring), PRIMACY / RECENCY on "A or B" (the zoo needs every
# probe literal in the first / last premise), FIRST (the zoo does not cut the closure's disjunction)
# and the rate members.
SAME = ["MATCH-L", "MATCH-A", "BICOND", "CW-MIN", "CW-COMP", "ONL(1)", "ONL(2)", "ONL(4)", "AFFIRM",
        "ALWAYS-YES", "NONE", "UP-1", "C1-GREEDY", "EXACT", "ETR-default", "ETR-1p", "ETR-default-R2", "ETR-1p-R2"]


def _lib():
    return [r for r in library("B4_C4_restrict_online") if r["eval_id"] == "E5" and r["params"]["framing"] == "abstract"]


def _args(p):
    order = p["rule_order"] if p["rules"] == 2 else "AB"
    return p["rules"], order, p["obs"], p["closure"], p["probe"]


@pytest.mark.parametrize("rec", _lib(), ids=lambda r: r["cell"])
def test_reproduces_library(rec):
    p = rec["params"]
    task, statements, question = G.build(*LIB, *_args(p))
    prompt = U.render_prompt(statements, question)
    if p["closure"] and p.get("rule_order") == "BA":  # the closure lists the causes in rule order here
        prompt = prompt.replace("only if the red lever is pulled or the blue lever is pulled",
                                "only if the blue lever is pulled or the red lever is pulled")
    assert prompt == rec["prompt"]
    preds = predict_all(task, G.B.members("YN", True))
    for name in SAME + (["PRIMACY", "RECENCY"] if p["probe"] != "AorB" else []):
        assert preds[name]["answer"] == rec["predictions"][name], (rec["cell"], name)


@pytest.mark.parametrize("cell", G.cells({}))
def test_ground_truth_against_brute_force(cell):
    parts = cell.split("·")
    rules, order = int(parts[0][0]), parts[1] if parts[0] == "2r" else "AB"
    task = G.build(*LIB, rules, order, parts[2][4:], parts[3] == "closure", parts[4])[0]
    atoms = list(LIB)
    worlds = [dict(zip(atoms, bits)) for bits in itertools.product((False, True), repeat=3)]
    models = [w for w in worlds if all(F.evaluate(p, w) for p in task.premises)]
    follows = all(F.evaluate(task.probe, w) for w in models)
    assert truth(task)["answer"] == ("YES" if follows else "NO") == G.expected(rules, parts[3] == "closure", parts[4])


def test_closure_cases_in_the_zoo():
    """"E only if A or B" gives one case per disjunct (ONL, MM, ETR); one-literal consequents are unchanged."""
    A, B, E = (F.lit(x) for x in LIB)
    a, b, e = ((x, True) for x in LIB)
    closure = F.cond(E, F.disj(A, B))
    assert alts(closure) == [frozenset({e, a}), frozenset({e, b}), frozenset({(LIB[2], False)})]
    assert mm_initial(closure) == ([frozenset({e, a}), frozenset({e, b}), frozenset({e, a, b})], True)
    assert view_text(closure, "R1") == "{pulled(thebluelever()),pulled(theredlever())}^{ringing(thebell())}"
    assert view_text(closure, "R2") == ("{ringing(thebell())pulled(thebluelever()),ringing(thebell())pulled(theredlever())}"
                                        "^{ringing(thebell())}")
    assert alts(F.cond(A, E)) == [frozenset({a, e}), frozenset({(LIB[0], False)})]
    assert mm_initial(F.cond(A, E)) == ([frozenset({a, e})], True)
    assert view_text(F.cond(A, E), "R1") == "{ringing(thebell())}^{pulled(thebluelever())}"


def test_smoke_validates_and_splits_do_not_leak():
    items, stats = G.generate("smoke", 3)
    assert stats["accepted"] == 1 and len(items) == len(G.cells({})) == 36
    assert run_checks(items, G.check_set)["failures"] == []
    dev, _ = G.generate("dev", 3, per_cell=2)
    test, _ = G.generate("test", 3, per_cell=1)
    assert run_checks(dev, G.check_set)["failures"] == []
    assert check_leakage(items + dev + test, lexicon_partitioned=True) == []


def test_deterministic():
    a, _ = G.generate("smoke", 11)
    b, _ = G.generate("smoke", 11)
    assert [it.to_json() for it in a] == [it.to_json() for it in b]
