"""I-vertical generators E1-E3 (xf-a): the direct encoding and the CNF / logic members against brute
force and the I library, the renderers against the library's prompts, generated sets, and the scorer's
reading of every encoding's answer format."""

from __future__ import annotations

import itertools
import json
import re

import numpy as np
import pytest
from evals_helpers import api_response, render
from libparse import library

from reasoning_heuristics.evals.scoring import ResponseView, answer_format, score_response
from reasoning_heuristics.generators import i_e1, i_e2, i_e3
from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.c_common import count_models
from reasoning_heuristics.generators.common import GenStats
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.heuristics.xf_a import decode, direct_cnf, mention_order, unit_style
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.validate.checks import check_leakage, run_checks

I_LIB = library("I_cross_formalism")


def random_task(rng, n, m) -> ColouringTask:
    pairs = list(itertools.combinations(range(n), 2))
    chosen = sorted(pairs[int(i)] for i in rng.permutation(len(pairs))[:m])
    names = [f"v{int(x)}" for x in rng.choice(np.arange(10, 100), size=n, replace=False)]
    return ColouringTask(Graph(tuple(names), tuple((names[i], names[j]) for i, j in chosen)), 3, (), tuple(names))


def brute_colourings(task: ColouringTask) -> list[dict[str, int]]:
    g = task.graph
    out = []
    for cols in itertools.product(range(1, 4), repeat=g.n):
        col = dict(zip(g.vertices, cols))
        if G.is_proper(g, col):
            out.append(col)
    return out


SMALL = [random_task(np.random.default_rng(s), int(n), int(m)) for s, (n, m) in
         enumerate([(5, 6), (6, 8), (6, 10), (7, 9), (7, 12), (7, 14), (6, 12), (5, 9)] * 3)]


# --- the direct encoding and the members, against brute force -------------------------------------------------


@pytest.mark.parametrize("task", SMALL[:8], ids=lambda t: f"n{t.graph.n}m{t.graph.m}")
def test_direct_encoding_models_are_the_colourings(task):
    dc = direct_cnf(task)
    cols = brute_colourings(task)
    assert count_models(dc.cnf) == len(cols)
    for col in cols[:20]:
        a = {dc.cnf.var_names[i - 1]: (dc.vc_of[i][1] == col[dc.vc_of[i][0]]) for i in range(1, dc.cnf.n + 1)}
        assert S.satisfies(dc.cnf, a)
        assert decode(dc, task, {i for i in range(1, dc.cnf.n + 1) if a[dc.cnf.var_names[i - 1]]}) == col
    perm = [int(x) + 1 for x in np.random.default_rng(0).permutation(dc.cnf.n)]
    assert count_models(direct_cnf(task, index_perm=perm).cnf) == len(cols)


@pytest.mark.parametrize("task", SMALL, ids=lambda t: f"n{t.graph.n}m{t.graph.m}")
def test_members_answer_a_proper_colouring_or_impossible(task):
    colourable = bool(brute_colourings(task))
    for lbl, name, params in U.member_specs("C", {}):
        if name in ("EXACT", "RANDOM", "RO-FF"):
            continue
        a = run("coloring", name, task, params).answer
        if lbl == "DROP-LAST-1 (B1)":
            assert a == "IMPOSSIBLE" or G.is_proper(Graph(task.graph.vertices, task.graph.edges[:-1]), a)
            continue
        if lbl == "FF-LIST-INFEAS (C1)":  # a stuck vertex takes its least-conflict colour: improper by design
            assert isinstance(a, dict) and (G.is_proper(task.graph, a) or a != run("coloring", "FF", task, {}).answer)
            continue
        assert a == "IMPOSSIBLE" or G.is_proper(task.graph, a), lbl
        if name in ("CNF-DPLL", "SEARCH") and params.get("b") is None:
            assert (a != "IMPOSSIBLE") == colourable, lbl  # complete searches decide colourability


@pytest.mark.parametrize("task", SMALL, ids=lambda t: f"n{t.graph.n}m{t.graph.m}")
def test_design_coincidences_where_members_succeed(task):
    """I §1.6: the LIST, LABEL and DSATUR families are answer-identical wherever they succeed, and the
    one-pass CNF members and the logic restrictions collapse on colourable instances (§0.2 fact 2)."""
    P = {lbl: answer_key("coloring", run("coloring", name, task, p).answer) for lbl, name, p in U.member_specs("C", {})
         if name not in ("EXACT", "RANDOM", "RO-FF")}
    for head, family in (("FF-LIST (C1)", ("UC-DET (C2)", "DPLL-LIST (D)", "DPLL-MENTION (D)")),
                         ("FF-LABEL (C1)", ("UC-DET-INDEX (C2)", "DPLL-INDEX (D)")), ("DSATUR (C2)", ("DPLL-DSATUR (D)",))):
        for lbl in family:
            if P[head] != "IMPOSSIBLE" and P[lbl] != "IMPOSSIBLE":
                assert P[lbl] == P[head], (head, lbl)
    if brute_colourings(task):  # ONL(64) keeps a consistent case on graphs this small; at E1 sizes it collapses too
        for lbl in ("POLARITY (C0)", "GREEDY-MENTION (C1)", "FIRST (B4)", "BICOND (B4)", "ONL(1) (C4)"):
            assert P[lbl] == "IMPOSSIBLE", lbl
        onl = run("coloring", "LOGIC-ONL", task, {"k": 64, "mode": "strict", "form": "L"}).answer
        assert onl == "IMPOSSIBLE" or all(c in (0, 1, 2, 3) for c in onl.values())


def test_index_order_unit_loop_is_the_c_verticals_uc_in_mention_order():
    for task in SMALL:
        dc = direct_cnf(task)
        values, _ = unit_style(dc.cnf, mention_order(dc.cnf))
        ours = "UNSAT" if values is None else S.to_assignment(dc.cnf, values)
        assert ours == run("sat", "UC", SatTask(dc.cnf), {}).answer


# --- the I library: members and prompts --------------------------------------------------------------------------


def lib_task(rec) -> ColouringTask:
    names = [f"v{x}" for x in rec["params"]["labels"]]
    g = Graph(tuple(names), tuple((names[i], names[j]) for i, j in rec["params"]["edges"]))
    return ColouringTask(g, 3, (), tuple(names))


def lib_perm(rec, task) -> list[int] | None:
    """C-SCRAMBLE's numbering, read off the library prompt against the canonical clause list."""
    if rec["encoding"] != "C-SCRAMBLE":
        return None
    canon = direct_cnf(task).cnf.clauses
    got = [[int(x) for x in re.findall(r"x(\d+)", ln)] for ln in rec["prompt"].splitlines() if ln.startswith("(")]
    perm = {}
    for c, g in zip(canon, got):
        for lit, new in zip(c, g):
            assert perm.setdefault(abs(lit), new) == new
    return [perm[i] for i in range(1, len(perm) + 1)]


def lib_partition(task, colouring: list[int]) -> str:
    return answer_key("coloring", dict(zip(task.graph.vertices, colouring)))


LIB_FIND = [r for r in I_LIB if r["eval_id"] in ("E1", "E2", "E3")]


@pytest.mark.parametrize("rec", LIB_FIND, ids=lambda r: f"{r['eval_id']}-{r['set_id']}-{r['encoding']}")
def test_members_reproduce_the_library(rec):
    task = lib_task(rec)
    perm = lib_perm(rec, task)
    spec = {"index_perm": perm} if perm else {}
    checked = 0
    for lbl, name, params in U.member_specs(rec["encoding"], spec):
        lib_name = lbl.rsplit(" (", 1)[0].replace("ALWAYS-IMPOSSIBLE", "ALWAYS-NO")
        lib = rec["predictions"].get(lib_name)
        if not lib or not isinstance(lib.get("canonical"), (dict, str)):
            continue
        ours = run("coloring", name, task, params).answer
        canon = lib["canonical"]
        if canon == "IMPOSSIBLE" or (isinstance(canon, dict) and canon.get("kind") == "IMPOSSIBLE"):
            assert ours == "IMPOSSIBLE", lbl
        elif isinstance(canon, dict) and canon.get("kind") in ("VALID", "INVALID"):
            assert answer_key("coloring", ours) == lib_partition(task, canon["colouring"]), lbl
        else:
            continue
        checked += 1
    assert checked >= 15


def lib_rec(eval_id, enc, set_id="I-E1-B1"):
    return next(r for r in I_LIB if r["eval_id"] == eval_id and r["encoding"] == enc and r["set_id"] == set_id)


@pytest.mark.parametrize("enc", ["G", "S", "C", "L", "X", "C-DIMACS", "C-NEUTRAL", "C-HINT", "C-SCRAMBLE", "L-NEUTRAL", "L-HINT"])
def test_renderers_reproduce_the_library_prompts(enc):
    eval_id = "E1" if enc in ("G", "S", "C", "L") else "E2" if enc in ("X", "C-DIMACS") else "E3"
    rec = lib_rec(eval_id, enc)
    task = lib_task(rec)
    exams = lib_rec("E1", "S")["prompt"].splitlines()[1].split(": ", 1)[1].split(", ")
    base = U.Base(0, task, dict(zip(task.graph.vertices, exams)), 0, 0, {})
    ours = U.encode(base, enc, index_perm=lib_perm(rec, task)).prompt
    want = rec["prompt"]
    if enc.startswith("L"):  # the one deliberate change: L's negative answer is IMPOSSIBLE (i_e1 docstring)
        want = want.replace('finish with the line "ANSWER: NO"', 'finish with the line "ANSWER: IMPOSSIBLE"')
    assert ours == want


# --- generated sets ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def smoke_sets():
    return {mod.EVAL_ID: mod.generate("smoke", 1)[0] for mod in (i_e1, i_e2, i_e3)}


def test_generated_sets_validate(smoke_sets):
    for eval_id, items in smoke_sets.items():
        mod = {"E1": i_e1, "E2": i_e2, "E3": i_e3}[eval_id]
        rep = run_checks(items, mod.check_set)
        assert rep["failures"] == [], (eval_id, rep["failures"][:3])
        assert sorted(it.cell for it in items) == sorted(mod.cells({}))
        assert all(0 <= it.seed < 100_000 and it.split == "dev" for it in items)


def test_e1_e2_e3_share_their_bases_and_content(smoke_sets):
    hashes = {e: {it.base_hash for it in items} for e, items in smoke_sets.items()}
    assert hashes["E1"] == hashes["E2"] == hashes["E3"] and len(hashes["E1"]) == 1
    assert len({it.content_hash for items in smoke_sets.values() for it in items}) == 1


def test_generation_is_deterministic(smoke_sets):
    again = i_e3.generate("smoke", 1)[0]
    assert [json.dumps(it.to_json(), sort_keys=True) for it in again] == \
           [json.dumps(it.to_json(), sort_keys=True) for it in smoke_sets["E3"]]


def test_ground_truth_counts_against_brute_force(smoke_sets):
    it = smoke_sets["E1"][0]
    task = load_task(it.instance)
    cols = brute_colourings(task)
    parts = {answer_key("coloring", c) for c in cols}
    assert it.ground_truth["colourable"] is True
    assert it.ground_truth["n_completions"] == len(cols)
    assert it.ground_truth["n_colourings_up_to_renaming"] == len(parts)


def test_set_checks_catch_tampering(smoke_sets):
    items = [type(it).from_json(it.to_json()) for it in smoke_sets["E1"]]
    c = next(it for it in items if it.cell == "C")
    lines = c.prompt.split("\n")
    i = next(k for k, ln in enumerate(lines) if ln.startswith("(¬"))
    lines[i], lines[i + 5] = lines[i + 5], lines[i]  # two conflict clauses swapped: the order is no longer matched
    c.prompt = "\n".join(lines)
    assert any("order differ" in e for e in i_e1.check_set(items))
    items = [type(it).from_json(it.to_json()) for it in smoke_sets["E1"]]
    s = next(it for it in items if it.cell == "S")
    names = s.params["answer_map"]["names"]
    a, b = list(names)[:2]
    names[a], names[b] = names[b], names[a]  # λ no longer alphabetical (and the stated graph is wrong)
    assert i_e1.check_set(items)
    items = [type(it).from_json(it.to_json()) for it in smoke_sets["E3"]]
    scr = next(it for it in items if it.cell == "C-SCRAMBLE")
    scr.predictions["DPLL-INDEX (D)"]["answer"] = next(it for it in items if it.cell == "C-NEUTRAL").predictions["DPLL-INDEX (D)"]["answer"]
    assert any("DPLL-INDEX" in e for e in i_e3.check_set(items))


def test_e1_leakage_dev_vs_test_is_clean():
    dev = i_e1.generate("smoke", 2)[0]
    test = i_e1.generate("test", 2, per_cell=1)[0]
    assert check_leakage(dev + test) == []


def test_bases_are_selected_on_the_e1_filters():
    stats = GenStats()
    bases = U.select_bases("smoke", 3, 2, dict(U.BASE_DEFAULTS), stats)
    assert stats.accepted == 2 and stats.attempts > 2
    for b in bases:
        assert len(set(b.fingerprints.values())) == 6 and b.n_partitions >= 20


# --- the scorer on every encoding ---------------------------------------------------------------------------------


def score(item, text):
    return score_response(item.to_json(), ResponseView.from_api(api_response(text), max_tokens=32768))


def test_every_member_answer_scores_back_on_every_encoding(smoke_sets):
    n = 0
    for items in smoke_sets.values():
        for it in items:
            d = it.to_json()
            for lbl, p in it.predictions.items():
                if p["answer"] is None or lbl == "EXACT":
                    continue
                text = render(d, p["answer"])
                if text is None:
                    continue
                rec = score(it, text)
                assert rec["category"] == "ok", (it.item_id, lbl, rec["parse_detail"])
                assert lbl in rec["members_matched"], (it.item_id, lbl)
                n += 1
    assert n > 200


def test_cnf_answers(smoke_sets):
    c = next(it for it in smoke_sets["E1"] if it.cell == "C")
    assert answer_format(c.to_json()).kind == "ans_true_atoms"
    ff = c.predictions["FF-LIST (C1)"]["answer"]
    atoms = c.params["answer_map"]["atoms"]
    atom_of = {(v, col): a for a, (v, col) in atoms.items()}
    true = [atom_of[(v, col)] for v, col in ff.items()]
    rec = score(c, "ANSWER: " + ", ".join(true))
    assert rec["category"] == "ok" and rec["parsed"] == ff and rec["correct"] is True
    rec = score(c, "ANSWER:\n" + " ".join(f"{a}={'T' if a in true else 'F'}" for a in atoms))
    assert rec["parsed"] == ff and "assignment_as_pairs" in rec["flags"]
    assert score(c, "ANSWER: UNSAT")["parsed"] == "IMPOSSIBLE"
    assert score(c, "ANSWER: " + " ".join(true[:-1]))["category"] == "partial"
    v0 = next(iter(ff))
    other = next(atom_of[(v0, col)] for col in (1, 2, 3) if col != ff[v0])
    assert score(c, "ANSWER: " + " ".join(true + [other]))["category"] == "parse_fail"  # two colours for one vertex
    assert score(c, "ANSWER: " + " ".join(true + ["x99"]))["category"] == "parse_fail"
    dimacs = next(it for it in smoke_sets["E2"] if it.cell == "C-DIMACS")
    nums = {(v, col): a for a, (v, col) in dimacs.params["answer_map"]["atoms"].items()}
    lits = [nums[(v, col)] if ff[v] == col else "-" + nums[(v, col)] for v in ff for col in (1, 2, 3)]
    rec = score(dimacs, "ANSWER:\nv " + " ".join(lits) + " 0")
    assert rec["category"] == "ok" and rec["parsed"] == ff and "negated_atoms" in rec["flags"]


def test_exam_answers_may_name_the_slot(smoke_sets):
    s = next(it for it in smoke_sets["E1"] if it.cell == "S")
    ff = s.predictions["FF-LIST (C1)"]["answer"]
    names = s.params["answer_map"]["names"]
    rec = score(s, "ANSWER:\n" + "\n".join(f"{names[v]}: slot {c}" for v, c in ff.items()))
    assert rec["category"] == "ok" and rec["parsed"] == ff and rec["correct"] is True
    assert score(s, "ANSWER:\n" + "\n".join(f"{v}: {c}" for v, c in ff.items()))["category"] == "parse_fail"
    pad = next(it for it in smoke_sets["E2"] if it.cell == "G-PAD")
    long = pad.params["answer_map"]["names"]
    assert score(pad, "ANSWER:\n" + "\n".join(f"{long[v]}: {c}" for v, c in ff.items()))["parsed"] == ff
