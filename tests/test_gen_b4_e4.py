"""B4/C4 E4 (issue-structure minimal pairs): library reproduction, the grounding against a brute
force over monadic structures, the monadic members, the set invariants and determinism."""

import itertools

import pytest

from libparse import library
from reasoning_heuristics.generators import b4_a_util as U
from reasoning_heuristics.generators import b4_e4 as G
from reasoning_heuristics.generators.common import predict_all
from reasoning_heuristics.heuristics.b4_a import monadic_sentences, monadic_views
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.validate.checks import check_leakage, run_checks

LIB = ("Mara", "w", ("painter", "painters"), ("sculptor", "sculptors"))
SAME = ["ETR-default", "ETR-1p", "ETR-noissue", "MATCH-A", "CW-MIN", "PRIMACY", "RECENCY", "AFFIRM", "ALWAYS-YES",
        "NONE", "EXACT"]
LIB_CELL = {"SomePS": "SomeAB", "SomeSP": "SomeBA", "Ctrl": "Ctrl", "catP": "catA", "catS": "catB"}


def _lib():
    return [r for r in library("B4_C4_restrict_online") if r["eval_id"] == "E4"]


@pytest.mark.parametrize("rec", _lib(), ids=lambda r: r["cell"])
def test_reproduces_library(rec):
    form, cat, order = rec["cell"].split("·")
    task, statements, question = G.build(*LIB, LIB_CELL[form], LIB_CELL[cat][-1], order)
    assert U.render_prompt(statements, question) == rec["prompt"]
    preds = predict_all(task, G.SPECS)
    for name in SAME:
        assert preds[name]["answer"] == rec["predictions"][name], (rec["cell"], name)


def _holds(sentence, ext, person):
    """A quantified sentence in a monadic structure: ext[noun] = the set of individuals."""
    kind, a, b = sentence
    if kind == "cat":
        return a in ext[b]
    if kind == "some":
        return bool(ext[a] & ext[b])
    return bool(ext[a]) and bool(ext[b])


def _entails_by_structures(sentences, probe, nouns, person, max_domain=4):
    """Brute force over every monadic structure with 1..max_domain individuals (the person is one)."""
    for n in range(1, max_domain + 1):
        domain = [person] + [f"o{i}" for i in range(n - 1)]
        subsets = [frozenset(c) for r in range(len(domain) + 1) for c in itertools.combinations(domain, r)]
        for exts in itertools.product(subsets, repeat=len(nouns)):
            ext = dict(zip(nouns, exts))
            if all(_holds(s, ext, person) for s in sentences) and not _holds(probe, ext, person):
                return False
    return True


@pytest.mark.parametrize("cell", G.cells({}))
def test_grounding_matches_monadic_semantics(cell):
    form, cat, order = cell.split("·")
    task = G.build(*LIB, form, cat[-1], order)[0]
    sentences = monadic_sentences(task)
    probe_noun = task.probe[1].split("@")[1]
    follows = _entails_by_structures(sentences, ("cat", "Mara", probe_noun), ["painter", "sculptor"], "Mara")
    from reasoning_heuristics.validate.truth import truth
    assert truth(task)["answer"] == ("YES" if follows else "NO") == "NO"


def test_monadic_views_follow_the_issue_map():
    task = G.build(*LIB, "SomeBA", "A", "cf")[0]
    texts, probe = monadic_views(task, "mapped")
    assert texts == ("{painter(mara()*)}", "∃x {sculptor(x*)painter(x)}") and probe == "{sculptor(mara())}"
    assert monadic_views(task, "none")[0] == ("{painter(mara())}", "∃x {sculptor(x)painter(x)}")
    ctrl = G.build(*LIB, "Ctrl", "B", "Qf")[0]
    assert monadic_views(ctrl, "mapped")[0][0] == "∃x ∃y {painter(x)sculptor(y)}"


def test_smoke_validates_and_splits_do_not_leak():
    items, stats = G.generate("smoke", 3)
    assert stats["accepted"] == 1 and len(items) == len(G.cells({})) == 12
    assert run_checks(items, G.check_set)["failures"] == []
    dev, _ = G.generate("dev", 3, per_cell=2)
    test, _ = G.generate("test", 3, per_cell=1)
    assert run_checks(dev, G.check_set)["failures"] == []
    assert check_leakage(items + dev + test, lexicon_partitioned=True) == []


def test_deterministic():
    a, _ = G.generate("smoke", 9)
    b, _ = G.generate("smoke", 9)
    assert [it.to_json() for it in a] == [it.to_json() for it in b]
    assert all(load_task(it.instance).fmt == "YN" for it in a)
