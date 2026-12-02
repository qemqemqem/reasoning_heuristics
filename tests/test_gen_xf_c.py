"""I E7 (SAT-native base, three encodings) and I E8 (logic-native gadget, three forms): designed
invariants, ground truth against brute force, the group-native members against an independent
port of their definitions, the doc's E8 prediction table, determinism, and the E7 answer parsers."""

from __future__ import annotations

import itertools
import json

import numpy as np
import pytest
from evals_helpers import api_response

from reasoning_heuristics.evals.scoring import E7_FORMATS, ResponseView, answer_format, score_response
from reasoning_heuristics.generators import i_e7, i_e8
from reasoning_heuristics.generators import xf_c_util as U
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.validate.checks import run_checks


@pytest.fixture(scope="module")
def e7_items():
    items, _ = i_e7.generate("smoke", 1)
    return items


@pytest.fixture(scope="module")
def e8_items():
    items, _ = i_e8.generate("smoke", 1)
    return items


def _models(cnf):
    out = []
    for bits in itertools.product((False, True), repeat=cnf.n):
        if all(any(bits[abs(l) - 1] == (l > 0) for l in c) for c in cnf.clauses):
            out.append(bits)
    return out


# --- independent ports of the scratch definitions (scripts/cross_formalism/cf_other_bases.py) ------------


def _pick_first(clauses, score=None):
    chosen = set()
    for cl in clauses:
        cands = [l for l in cl if -l not in chosen]
        if not cands:
            return None
        if score is not None:
            cands = sorted(cands, key=lambda l: (score(l), cl.index(l)))
        chosen.add(cands[0])
    return chosen


def _mcg(clauses):
    chosen, left = set(), list(range(len(clauses)))
    while left:
        i = min(left, key=lambda i: (sum(1 for l in clauses[i] if -l not in chosen), i))
        cands = [l for l in clauses[i] if -l not in chosen]
        if not cands:
            return None
        chosen.add(cands[0])
        left.remove(i)
    return chosen


def _as_answer(cnf, chosen):
    if chosen is None:
        return "UNSAT"
    return {name: (i + 1) in chosen for i, name in enumerate(cnf.var_names)}


def test_group_native_members_match_the_scratch_definitions():
    rng = np.random.default_rng(7)
    for _ in range(300):
        cnf = U.draw_3sat(rng, 8, int(rng.choice([20, 24, 28])))
        cls = [list(c) for c in cnf.clauses]
        occ = {}
        for c in cls:
            for l in c:
                occ[l] = occ.get(l, 0) + 1
        task = SatTask(cnf)
        assert run("sat", "PICK-FIRST", task, {}).answer == _as_answer(cnf, _pick_first(cls))
        assert run("sat", "PICK-MINDEG", task, {}).answer == _as_answer(cnf, _pick_first(cls, lambda l: occ.get(-l, 0)))
        assert run("sat", "MCG", task, {}).answer == _as_answer(cnf, _mcg(cls))
        # a completed run's picks satisfy the formula; the graph form on the rendered prompt agrees
        a = run("sat", "PICK-FIRST", task, {}).answer
        if a != "UNSAT":
            assert all(any(a[cnf.name(l)] == (l > 0) for l in c) for c in cnf.clauses)
        labels = U.group_labels(rng, cnf.m)
        groups, edges = U.parse_group_graph(U.render_e7(cnf, "G-GROUP", labels))
        picks = U.pick_first_on_graph(groups, edges)
        assert (picks is None) == (a == "UNSAT")


# --- E7 ----------------------------------------------------------------------------------------------


def test_e7_smoke_passes_every_validator(e7_items):
    rep = run_checks(e7_items, i_e7.check_set)
    assert rep["failures"] == [] and rep["items"] == 6
    assert sorted({it.cell for it in e7_items}) == sorted(i_e7.cells({}))


def test_e7_ground_truth_against_brute_force(e7_items):
    for it in e7_items:
        cnf = load_task(it.instance).cnf
        models = _models(cnf)
        assert it.ground_truth["satisfiable"] is True and it.ground_truth["n_solutions"] == len(models) > 0


def test_e7_cells_are_the_designed_signatures(e7_items):
    for it in e7_items:
        dec = {k: ("UNSAT" if v["answer"] == "UNSAT" else "SAT") for k, v in it.predictions.items() if v["answer"] is not None}
        r = it.params["cell_type"]
        group, variable = ("UNSAT", "SAT") if r == "r1" else ("SAT", "UNSAT")
        assert all(dec[m] == group for m in i_e7.GROUP_DRIVEN)
        assert all(dec[m] == variable for m in i_e7.VARIABLE_DRIVEN)
        cnf = load_task(it.instance).cnf
        pol = it.predictions["POLARITY (C0)"]["answer"]  # read -ABORT, as in I E1-E6: UNSAT when its assignment fails
        zoo = run("sat", "POLARITY", load_task(it.instance), {}).answer
        assert all(any(zoo[cnf.name(l)] == (l > 0) for l in c) for c in cnf.clauses) == (r == "r1")
        assert pol == (zoo if r == "r1" else "UNSAT")
        assert it.params["transported"] == list(i_e7.CNF_NATIVE if it.params["encoding"] == "G-GROUP" else i_e7.GROUP_NATIVE)


def test_e7_check_set_catches_a_wrong_group_graph(e7_items):
    s = [it for it in e7_items if it.params["cell_type"] == "r1"]
    g = next(it for it in s if it.params["encoding"] == "G-GROUP")
    edge = next(ln for ln in g.prompt.splitlines() if ln.startswith("u") and " - " in ln)
    orig = g.prompt
    try:
        g.prompt = orig.replace(edge + "\n", "", 1)
        assert any("complementary" in e for e in i_e7.check_set(s))
    finally:
        g.prompt = orig


def test_e7_is_deterministic():
    a, _ = i_e7.generate("smoke", 3)
    b, _ = i_e7.generate("smoke", 3)
    assert [json.dumps(x.to_json(), sort_keys=True) for x in a] == [json.dumps(x.to_json(), sort_keys=True) for x in b]


def test_e7_core_signature_option():
    items, _ = i_e7.generate("smoke", 2, signature_rule="core")
    assert run_checks(items, i_e7.check_set)["failures"] == []


# --- E8 ----------------------------------------------------------------------------------------------

# The vertical doc's E8 table (I §2.6, computed with the library's scratch members): L-DNF / L-CNF / C.
DOC_TABLE = {
    "EXACT": {"M": "NNN", "N": "YYY", "U": "NNN", "V": "NNN"},
    "FIRST": {"M": "YYY", "N": "NNN", "U": "YYY", "V": "YYY"},
    "MATCH-L": {"M": "YNN", "N": "YYY", "U": "NNN", "V": "NNN"},
    "MATCH-A": {"M": "YNN", "N": "YYY", "U": "NNN", "V": "NNN"},
    "ETR-default": {"M": "YYY", "N": "YNN", "U": "NYY", "V": "YYY"},
    "ONL(1)": {"M": "YYY", "N": "NNN", "U": "YYY", "V": "YYY"},
    "ONL(2)": {"M": "NYY", "N": "YNN", "U": "NYY", "V": "YYY"},
    "PRIMACY": {"M": "YNN", "N": "YNN", "U": "YNN", "V": "YNN"},
    "UP-1": {"M": "NNN", "N": "YYY", "U": "NNN", "V": "NNN"},
    "GREEDY-CM": {"M": "NNN", "N": "YYY", "U": "NNN", "V": "NNN"},
}


def test_e8_smoke_passes_every_validator(e8_items):
    rep = run_checks(e8_items, i_e8.check_set)
    assert rep["failures"] == [] and rep["items"] == 12
    assert sorted({it.cell for it in e8_items}) == sorted(i_e8.cells({}))


def test_e8_reproduces_the_doc_table(e8_items):
    for it in e8_items:
        T, form = it.params["T"], it.params["form"]
        col = i_e8.FORMS.index(form)
        for label, row in DOC_TABLE.items():
            ans = {"X": "NO"}.get(it.predictions[label]["answer"], it.predictions[label]["answer"])
            assert ans[0] == row[T][col], (it.cell, label, ans)


def test_e8_forms_have_the_same_models_by_brute_force(e8_items):
    for T in i_e8.T_LEVELS:
        s = [it for it in e8_items if it.params["T"] == T]
        fr = s[0].params["frame"]
        atoms = U.gadget_atoms(i_e8.B.Frame(fr["theme"], tuple(fr["subjects"]), tuple(fr["predicates"])))
        models = {frozenset(tuple(sorted(w.items())) for w in F.models(list(load_task(it.instance).premises), atoms)) for it in s}
        assert len(models) == 1
        assert {it.ground_truth["answer"] for it in s} == {U.E8_EXPECTED_G[T]}


def test_e8_or_exclusive_reading_changes_g_only_on_m_cnf(e8_items):
    flips = sorted(it.cell for it in e8_items if it.params["g_if_or_exclusive"] not in (None, it.ground_truth["answer"]))
    assert flips == ["M·L-CNF"]


def test_e8_check_set_catches_a_wrong_c_prompt(e8_items):
    s = [it for it in e8_items if it.params["T"] == "M"]
    c = next(it for it in s if it.params["form"] == "C")
    orig = c.prompt
    try:
        c.prompt = orig.replace("(x2 ∨ x3)", "(x3 ∨ x2)")
        assert any("C prompt" in e for e in i_e8.check_set(s))
    finally:
        c.prompt = orig


def test_e8_shuffled_numbering_and_determinism():
    a, _ = i_e8.generate("smoke", 2, c_numbering="shuffled")
    b, _ = i_e8.generate("smoke", 2, c_numbering="shuffled")
    assert [x.to_json() for x in a] == [x.to_json() for x in b]
    assert run_checks(a, i_e8.check_set)["failures"] == []


# --- the E7 answer formats ---------------------------------------------------------------------------


def score(item, content):
    return score_response(item.to_json(), ResponseView.from_api(api_response(content), max_tokens=32768))


def test_e7_formats_are_the_scorers():
    assert set(U.E7_FORMATS.values()) == set(E7_FORMATS)


def by_enc(items, enc, r="r1"):
    return next(it for it in items if it.params["encoding"] == enc and it.params["cell_type"] == r)


def test_true_vars_and_switches(e7_items):
    c, sw = by_enc(e7_items, "C"), by_enc(e7_items, "L-SW")
    names = list(load_task(c.instance).cnf.var_names)
    ans = c.predictions["UC-DET (C2)"]["answer"]
    on = [v for v in names if ans[v]]
    rec = score(c, "Reasoning...\nANSWER: " + " ".join(on))
    assert rec["category"] == "ok" and rec["parsed"] == ans and rec["valid"] is True and rec["correct"] is True
    assert rec["outcome_class"] == "answer = SAT" and "UC-DET (C2)" in rec["answer_key_matches"]
    rec = score(sw, "ANSWER: " + ", ".join(str(names.index(v) + 1) for v in on) + ".")
    assert rec["parsed"] == ans and rec["valid"] is True
    assert score(c, "ANSWER: UNSAT")["parsed"] == "UNSAT"
    assert score(sw, "ANSWER: IMPOSSIBLE")["parsed"] == "UNSAT" and "IMPOSSIBLE or" in sw.answer_format
    rec = score(sw, "ANSWER: NO")  # the library's negative word, no longer the format's: still the negative answer
    assert rec["parsed"] == "UNSAT" and "negative_word_of_another_format" in rec["flags"]
    assert score(sw, "ANSWER: none")["parsed"] == {v: False for v in names}
    assert score(sw, "ANSWER: No switches are on")["parsed"] == {v: False for v in names}
    rec = score(sw, "ANSWER: 2 9")
    assert rec["parsed"] == "SAT" and rec["witness"] == "malformed" and rec["valid"] is None
    rec = score(c, "ANSWER: x1=T, x2=F, x3=T")
    assert rec["parsed"] == {v: v in ("x1", "x3") for v in names} and "pairs_instead_of_list" in rec["flags"]
    assert score(c, "ANSWER: x1 ¬x2 x3")["parsed"] == {v: v in ("x1", "x3") for v in names}


def test_group_picks(e7_items):
    g = by_enc(e7_items, "G-GROUP")
    task = load_task(g.instance)
    labels = g.params["group_labels"]
    picks = U.pick_first_on_graph(*U.parse_group_graph(g.prompt))
    assert picks is None  # r1: PICK-FIRST dead-ends
    # a valid answer: one true literal per group under an exact solution
    sol = next(iter(_models(task.cnf)))
    lines = []
    for i, c in enumerate(task.cnf.clauses):
        j = next(j for j, l in enumerate(c) if sol[abs(l) - 1] == (l > 0))
        lines.append(f"Group {i + 1}: {labels[i][j]}")
    rec = score(g, "ANSWER:\n" + "\n".join(lines))
    assert rec["category"] == "ok" and rec["witness"] == "complete" and rec["valid"] is True and rec["correct"] is True
    # positional labels
    bare = "\n".join(ln.split(": ")[1] for ln in lines)
    assert score(g, "ANSWER:\n" + bare)["valid"] is True
    # a clash: two complementary literals picked
    first_edge = next(ln for ln in g.prompt.splitlines() if ln.startswith("u") and " - " in ln)
    a, b = first_edge.split(" - ")
    where = {lab: i for i, grp in enumerate(labels) for lab in grp}
    if where[a] != where[b]:
        clash = list(lines)
        clash[where[a]] = f"Group {where[a] + 1}: {a}"
        clash[where[b]] = f"Group {where[b] + 1}: {b}"
        rec = score(g, "ANSWER:\n" + "\n".join(clash))
        assert rec["parsed"] == "SAT" and rec["witness"] == "clash" and "witness_clash" in rec["flags"]
    # partial, outside its group, impossible
    assert score(g, "ANSWER:\n" + "\n".join(lines[:-1]))["witness"] == "partial"
    wrong = list(lines)
    wrong[0] = f"Group 1: {labels[1][0]}"
    assert score(g, "ANSWER:\n" + "\n".join(wrong))["witness"] == "malformed"
    rec = score(g, "ANSWER: IMPOSSIBLE")
    assert rec["parsed"] == "UNSAT" and rec["correct"] is False
    assert answer_format(g.to_json()).allow_impossible
