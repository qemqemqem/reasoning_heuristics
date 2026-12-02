"""I E4-E6 generators (agent tag xf-b): the direct encoding, transported members, the doc's computed
facts, ground truth against brute force, the designed invariants, determinism and scoring."""

import itertools
import json

import numpy as np
import pytest

from reasoning_heuristics.evals.scoring import ResponseView, score_response
from reasoning_heuristics.generators import i_e4, i_e5, i_e6
from reasoning_heuristics.generators import xf_b_util as U
from reasoning_heuristics.heuristics import xf_b as X
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.validate.checks import run_checks


def graphs(n, m, count, seed=0):
    rng = np.random.default_rng(seed)
    return [U.draw_graph(rng, n, m) for _ in range(count)]


def brute_colourings(g, fixed=()):
    """Every labelled 3-colouring, by trying all 3^n assignments (no shared code with the generators)."""
    fx = dict(fixed)
    out = []
    for cols in itertools.product((1, 2, 3), repeat=g.n):
        col = dict(zip(g.vertices, cols))
        if all(col[v] == c for v, c in fx.items()) and all(col[u] != col[v] for u, v in g.edges):
            out.append(col)
    return out


# --- the direct encoding ----------------------------------------------------------------------------


@pytest.mark.parametrize("g", graphs(9, 14, 5), ids=lambda g: str(g.m))
def test_encoding_round_trip(g):
    st = X.struct_of_graph(g, ((g.vertices[2], 1),))
    enc = X.Encoded(st)
    assert len(enc.clauses) == 1 + g.n + 3 * g.n + 3 * g.m
    back, vc = X.decode([tuple((enc.names[abs(l) - 1], l > 0) for l in c) for c in enc.clauses])
    rename = dict(zip(back.lam, st.lam))
    assert [rename[v] for v in back.vertices] == list(st.vertices)
    assert [(rename[u], rename[v]) for u, v in back.edges] == list(st.edges)
    assert [(rename[v], c) for v, c in back.fixed] == list(st.fixed)
    assert all(enc.var_of[(rename[v], c)] == enc.names.index(name) + 1 for name, (v, c) in vc.items())


def test_decode_rejects_non_encodings():
    enc = X.Encoded(X.struct_of_graph(graphs(6, 7, 1)[0]))
    lits = [tuple((enc.names[abs(l) - 1], l > 0) for l in c) for c in enc.clauses]
    with pytest.raises(ValueError):
        X.decode(lits[:-1])  # one conflict clause missing
    with pytest.raises(ValueError):
        X.decode(lits + [(("x01", False), ("x05", False))])  # a conflict between different colours


# --- transported members agree with their native runs (matched orders) --------------------------------


@pytest.mark.parametrize("g", graphs(12, 20, 6, seed=3), ids=lambda g: str(g.m))
def test_transported_members_match_native(g):
    col_task = ColouringTask(g, 3, (), tuple(g.vertices))
    vw = X.view(col_task)
    sat_task = SatTask(vw.cnf, (), vw.names)
    smap = {v: v for v in g.vertices}
    cmap = U.structure_map("C", sat_task, g, {})
    for (label, n1, p1), (_, n2, p2) in zip(U.find_members("coloring"), U.find_members("sat")):
        a = U.canonical(run("coloring", n1, col_task, p1).answer, col_task, smap)
        b = U.canonical(run("sat", n2, sat_task, p2).answer, sat_task, cmap)
        assert a == b, label


# --- the doc's computed facts (§0.2) -------------------------------------------------------------------


def test_list_family_coincides_where_it_succeeds():
    """Fact 1: FF-LIST, UC-DET, DPLL-LIST and DPLL-MENTION give the same colouring wherever FF-LIST succeeds."""
    seen = 0
    for g in graphs(10, 17, 60, seed=7):
        if G.k_colour(g, 3) is None:
            continue
        t = ColouringTask(g, 3, (), tuple(g.vertices))
        specs = {lbl: (n, p) for lbl, n, p in U.find_members("coloring")}
        ans = {lbl: U.canonical(run("coloring", specs[lbl][0], t, specs[lbl][1]).answer, t, {v: v for v in g.vertices})
               for lbl in U.LIST_FAMILY}
        if U.is_valid(ans["FF-LIST (C1)"], g):
            seen += 1
            assert len(set(ans.values())) == 1, ans
    assert seen >= 10


def test_collapse_members_say_impossible_on_colourable_graphs():
    """Fact 2: POLARITY, GREEDY-MENTION, FIRST, BICOND and ONL(k <= 64) collapse on colouring-derived clauses."""
    for g in graphs(10, 17, 30, seed=11):
        if G.k_colour(g, 3) is None:
            continue
        t = ColouringTask(g, 3, (), tuple(g.vertices))
        for lbl, n, p in U.find_members("coloring"):
            if lbl in U.COLLAPSE:
                assert run("coloring", n, t, p).answer == "IMPOSSIBLE", lbl


def test_wp_t_equals_up_2t():
    """Fact 3: UP-2t on the clauses derives what WP-t derives on the graph (every query)."""
    rng = np.random.default_rng(5)
    checked = 0
    for g in graphs(10, 15, 25, seed=13):
        a, b = (g.vertices[int(i)] for i in rng.choice(g.n, 2, replace=False))
        fixed = tuple(sorted(((a, 1), (b, 2)), key=lambda vc: g.position[vc[0]]))
        if G.k_colour(g, 3, dict(fixed)) is None:
            continue
        for w in g.vertices[:4]:
            for c in (1, 2, 3):
                task = U.must_task("G", g, fixed, (w, c))
                for t in (1, 2, 3):
                    assert run("entailment", "XF-WP", task, {"t": t}).answer == run("entailment", "UP-k", task, {"k": 2 * t}).answer
                    checked += 1
    assert checked > 100


def test_onl_is_representation_bound_somewhere():
    """Fact 4 / §1.5: ONL reads the surface form, so premise form (L) and clause form (C) can disagree."""
    items, _ = i_e5.generate("dev", 1)
    by = {(it.set_id, it.cell): it for it in items}
    differ = sum(1 for (sid, cell), it in by.items() if cell.endswith("/C")
                 for lbl in ("ONL(1) (C4)", "ONL(8) (C4)")
                 if it.predictions[lbl]["answer"] != by[(sid, cell[:-1] + "L")].predictions[lbl]["answer"])
    assert differ >= 1


# --- ground truth against brute force -------------------------------------------------------------------


@pytest.mark.parametrize("g", graphs(8, 13, 8, seed=17), ids=lambda g: str(g.m))
def test_backbone_truth_against_brute_force(g):
    fixed = ((g.vertices[0], 1), (g.vertices[3], 2))
    sols = brute_colourings(g, fixed)
    if not sols:
        pytest.skip("precolouring not extendable")
    for w in g.vertices[1:3]:
        for c in (1, 2, 3):
            for enc in ("G", "C"):
                gt = i_e5.ground_truth(U.must_task(enc, g, fixed, (w, c)))
                assert gt["follows"] == all(s[w] == c for s in sols)
                assert gt["n_models"] == len(sols)
                assert gt["countermodels"] == sum(1 for s in sols if s[w] != c)


@pytest.mark.parametrize("g", graphs(8, 15, 8, seed=19), ids=lambda g: str(g.m))
def test_colourability_and_counts_against_brute_force(g):
    sols = brute_colourings(g)
    assert (G.k_colour(g, 3) is not None) == bool(sols)
    parts = {frozenset(frozenset(v for v in s if s[v] == c) - {frozenset()} for c in (1, 2, 3)) for s in sols}
    parts = {frozenset(x for x in p if x) for p in parts}
    assert (U.count_partitions(g) if sols else 0) == len(parts)
    vw = X.view(ColouringTask(g, 3))
    from reasoning_heuristics.generators import c_common as CC
    assert CC.count_models(vw.cnf) == len(sols)


# --- generated sets ----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def smoke():
    return {mod.EVAL_ID: (mod, *mod.generate("smoke", 1)) for mod in (i_e4, i_e5, i_e6)}


def test_smoke_sets_validate(smoke):
    for eid, (mod, items, _) in smoke.items():
        rep = run_checks(items, mod.check_set)
        assert rep["pass_rate"] == 1.0, (eid, rep["failures"][:3])
        assert {it.cell for it in items} == set(mod.cells({})), eid
        assert all(0 <= it.seed < 100_000 and it.tier == "smoke" for it in items)


def test_generation_is_deterministic(smoke):
    for eid, (mod, items, _) in smoke.items():
        again, _ = mod.generate("smoke", 1)
        assert [json.dumps(it.to_json(), sort_keys=True) for it in items] == \
               [json.dumps(it.to_json(), sort_keys=True) for it in again], eid


def test_e6_matched_arms_validate():
    items, _ = i_e6.generate("smoke", 2, matched_arms=True)
    assert {it.cell for it in items} == {"G", "C", "L", "C-XORD", "L-XORD"}
    assert run_checks(items, i_e6.check_set)["pass_rate"] == 1.0


def test_set_checks_catch_a_broken_set(smoke):
    _, items, _ = smoke["E4"]
    a1 = [it for it in items if it.cell.startswith("a1/")]
    assert i_e4.check_set(a1) == []
    assert i_e4.check_set(a1[:3])  # a missing encoding
    _, items, _ = smoke["E5"]
    f_up = [it for it in items if it.cell.startswith("F-UP/")]
    broken = [it for it in f_up]
    broken[0] = type(f_up[0]).from_json({**f_up[0].to_json(), "ground_truth": {**f_up[0].ground_truth, "answer": "NO"}})
    assert i_e5.check_set(broken)


def test_perception_noise_grows_with_statements(smoke):
    """Fact 6: equal per-statement noise gives more false 'possible' on the clausal encodings."""
    _, items, _ = smoke["E4"]
    q = {it.cell: it.predictions[U.PN_LABEL]["distribution"]["_other"] for it in items if it.cell.startswith("c/")}
    assert q["c/C"] == q["c/L"] > q["c/G"] == q["c/S"]


# --- the scorer reads every encoding's answer ----------------------------------------------------------


def _answer_text(answer):
    if isinstance(answer, str):
        return "ANSWER: " + answer
    if all(isinstance(v, bool) for v in answer.values()):
        return "ANSWER: " + ", ".join(f"{k}={'T' if v else 'F'}" for k, v in answer.items())
    return "ANSWER:\n" + "\n".join(f"{k}: {v}" for k, v in answer.items())


def test_scorer_classifies_member_answers(smoke):
    for eid in ("E4", "E6", "E5"):
        _, items, _ = smoke[eid]
        for it in items:
            d = it.to_json()
            classes = d["extra"]["outcome_classes"]
            for lbl, rec in it.predictions.items():
                if rec["answer"] is None or lbl == "EXACT" or rec["answer"] == "X":  # X has no yes/no wording
                    continue
                r = score_response(d, ResponseView(content="Working...\n" + _answer_text(rec["answer"]), reasoning=None,
                                                   finish_reason="stop"))
                assert r["category"] == "ok", (it.item_id, lbl, r)
                key = classes[r["outcome_class"]]
                assert lbl in d["disconfirms"][r["outcome_class"]] and d["disconfirms"][r["outcome_class"]][lbl] == min(
                    d["disconfirms"][r["outcome_class"]].values()), (it.item_id, lbl, key)


def test_exam_names_follow_label_order():
    g = graphs(12, 18, 1, seed=23)[0]
    exam = U.exam_names(g, np.random.default_rng(0))
    assert [exam[v] for v in g.label_order()] == sorted(exam.values())
    t = U.find_task("S", g, exam)
    assert load_task(t.to_json()) == t
