"""I E4-E6 generators (built by agent xf-b, moved onto I E1's convention in the second pass): one canonical
task per base, answer maps and partition classes on every encoding, the crossed-order members, the doc's
computed facts, ground truth against brute force, the designed invariants, determinism and scoring."""

import itertools
import json

import numpy as np
import pytest
from evals_helpers import api_response, render

from reasoning_heuristics.evals.scoring import ResponseView, answer_format, score_response
from reasoning_heuristics.generators import i_e1, i_e4, i_e5, i_e6
from reasoning_heuristics.generators import xf_a_util as U
from reasoning_heuristics.generators.c_common import count_models
from reasoning_heuristics.heuristics import xf_b as X
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.heuristics.xf_a import relisted, xord_edges
from reasoning_heuristics.validate.checks import run_checks


def tasks(n, m, count, seed=0):
    rng = np.random.default_rng(seed)
    return [U.draw_graph_task(rng, n, m) for _ in range(count)]


def brute_colourings(g, fixed=()):
    """Every labelled 3-colouring, by trying all 3^n assignments (no shared code with the generators)."""
    fx = dict(fixed)
    out = []
    for cols in itertools.product((1, 2, 3), repeat=g.n):
        col = dict(zip(g.vertices, cols))
        if all(col[v] == c for v, c in fx.items()) and all(col[u] != col[v] for u, v in g.edges):
            out.append(col)
    return out


# --- the direct encoding read back -------------------------------------------------------------------


@pytest.mark.parametrize("t", tasks(9, 14, 5), ids=lambda t: str(t.graph.m))
def test_encoding_round_trip(t):
    g = t.graph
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
    enc = X.Encoded(X.struct_of_graph(tasks(6, 7, 1)[0].graph))
    lits = [tuple((enc.names[abs(l) - 1], l > 0) for l in c) for c in enc.clauses]
    with pytest.raises(ValueError):
        X.decode(lits[:-1])  # one conflict clause missing
    with pytest.raises(ValueError):
        X.decode(lits + [(("x01", False), ("x05", False))])  # a conflict between different colours


# --- crossed orders: the transported members are the native ones on the encoding's own listing ------------


@pytest.mark.parametrize("t", tasks(12, 18, 6, seed=3), ids=lambda t: str(t.graph.m))
def test_crossed_members_are_native_runs_on_the_relisted_graph(t):
    """Every member on a crossed encoding of the canonical task (graph members IN-ORDER, CNF and logic members
    reading the clauses in π′) answers as the matched member does on the graph listed in π′."""
    g = t.graph
    order = [g.vertices[int(i)] for i in np.random.default_rng(g.m).permutation(g.n)]
    spec = {"vertex_order": order, "edge_order": xord_edges(g, order)}
    moved = relisted(t, spec)
    assert list(moved.graph.vertices) == order and moved.answer_order == t.answer_order
    for enc, matched in (("C-XORD", "C"), ("L-XORD", "L")):
        here = {lbl: (name, p) for lbl, name, p in U.member_specs(enc, spec)}
        there = {lbl: (name, p) for lbl, name, p in U.member_specs(matched, {})}
        assert here.keys() == there.keys()
        for lbl in here:
            if lbl == "RO-FF (C3)":  # order-free by definition: not relisted
                assert here[lbl] == there[lbl]
                continue
            a = run("coloring", here[lbl][0], t, here[lbl][1])
            b = run("coloring", there[lbl][0], moved, there[lbl][1])
            assert answer_key("coloring", a.answer) == answer_key("coloring", b.answer), (enc, lbl)


def test_in_order_with_the_listing_is_the_member_itself():
    for t in tasks(10, 16, 4, seed=5):
        spec = {"vertex_order": list(t.graph.vertices)}
        for lbl, name, p in U.GRAPH_MEMBERS:
            if name == "RO-FF":
                continue
            a = run("coloring", f"IN-ORDER:{name}", t, {**p, "cnf": spec}).answer
            assert answer_key("coloring", a) == answer_key("coloring", run("coloring", name, t, p).answer), lbl


# --- the doc's computed facts (§0.2) ---------------------------------------------------------------------


def test_drop_last_is_in_the_list_family_exactly_when_its_colouring_is_proper():
    """I §1.6 lists DROP-LAST-1 in the LIST family on the library's bases. It is the lexicographically first
    colouring of the graph minus its last edge: when that colouring is proper on the whole graph it is FF-LIST's
    (= DPLL-LIST's), otherwise an improper colouring."""
    seen = {True: 0, False: 0}
    for t in tasks(12, 18, 60, seed=7):
        if X.solve_clauses(X.view(t).clauses) is None:
            continue
        drop = run("coloring", "DROP-LAST-LIST", t, {"q": 1}).answer
        dpll = run("coloring", "SEARCH", t, {"order": "LIST"}).answer
        proper = all(drop[u] != drop[v] for u, v in t.graph.edges)
        seen[proper] += 1
        assert (answer_key("coloring", drop) == answer_key("coloring", dpll)) == proper
    assert seen[True] >= 10 and seen[False] >= 1, seen


def test_wp_t_equals_up_2t():
    """Fact 3: UP-2t on the clauses derives what WP-t derives on the graph (every query)."""
    rng = np.random.default_rng(5)
    checked = 0
    for t in tasks(10, 15, 25, seed=13):
        g = t.graph
        a, b = (g.vertices[int(i)] for i in rng.choice(g.n, 2, replace=False))
        fixed = tuple(sorted(((a, 1), (b, 2)), key=lambda vc: g.position[vc[0]]))
        if not brute_colourings(g, fixed):
            continue
        for w in [v for v in g.vertices if v not in (a, b)][:4]:
            for c in (1, 2, 3):
                task = i_e5.must_task(g, fixed, (w, c))
                for k in (1, 2, 3):
                    assert run("entailment", "XF-WP", task, {"t": k}).answer == run("entailment", "UP-k", task, {"k": 2 * k}).answer
                    checked += 1
    assert checked > 100


def test_onl_is_representation_bound_somewhere():
    """Fact 4 / §1.5: ONL reads the surface form, so premise form (L) and clause form (C) can disagree on one task."""
    items, _ = i_e5.generate("dev", 1)
    by = {(it.set_id, it.cell): it for it in items}
    differ = sum(1 for (sid, cell), it in by.items() if cell.endswith("/C")
                 for lbl in ("ONL(1) (C4)", "ONL(8) (C4)")
                 if it.predictions[lbl]["answer"] != by[(sid, cell[:-1] + "L")].predictions[lbl]["answer"])
    assert differ >= 1


def test_clause_form_onl_is_the_zoos_onl_on_the_clauses():
    t = tasks(10, 15, 1, seed=2)[0]
    g = t.graph
    fixed = ((g.vertices[0], 1), (g.vertices[1], 2)) if not g.has_edge(g.vertices[0], g.vertices[1]) else ((g.vertices[0], 1),)
    task = i_e5.must_task(g, fixed, (g.vertices[4], 3))
    clauses = X.clause_form(task)
    assert all(p[0] in ("lit", "or") for p in clauses.premises) and X.view(clauses).clauses == X.view(task).clauses
    for k in (1, 8):
        assert run("entailment", "XF-ONL", task, {"k": k, "form": "C"}).answer == run("entailment", "ONL", clauses, {"k": k}).answer
        assert run("entailment", "XF-ONL", task, {"k": k, "form": "L"}).answer == run("entailment", "ONL", task, {"k": k}).answer


# --- ground truth against brute force -------------------------------------------------------------------


@pytest.mark.parametrize("t", tasks(8, 13, 8, seed=17), ids=lambda t: str(t.graph.m))
def test_backbone_truth_against_brute_force(t):
    g = t.graph
    fixed = tuple(sorted(((g.vertices[0], 1), (g.vertices[3], 2)), key=lambda vc: g.position[vc[0]]))
    sols = brute_colourings(g, fixed)
    if not sols:
        pytest.skip("precolouring not extendable")
    for w in g.vertices[1:3]:
        for c in (1, 2, 3):
            gt = i_e5.ground_truth(i_e5.must_task(g, fixed, (w, c)))
            assert gt["follows"] == all(s[w] == c for s in sols)
            assert gt["n_models"] == len(sols)
            assert gt["countermodels"] == sum(1 for s in sols if s[w] != c)


@pytest.mark.parametrize("t", tasks(8, 15, 8, seed=19), ids=lambda t: str(t.graph.m))
def test_colourability_and_counts_against_brute_force(t):
    g = t.graph
    sols = brute_colourings(g)
    parts = {frozenset(frozenset(v for v in s if s[v] == c) for c in (1, 2, 3)) - {frozenset()} for s in sols}
    assert (U.count_colourings(g, 10**6) if sols else (0, 0)) == (len(parts), len(sols))
    assert count_models(X.view(t).cnf) == len(sols)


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


def test_one_canonical_task_per_base(smoke):
    """I E1's convention: the encodings of one instance share content and base hash; C is a colouring task too."""
    for eid, (_, items, _) in smoke.items():
        by: dict[tuple, set] = {}
        for it in items:
            variant = it.cell.split("/")[0] if "/" in it.cell else ""
            by.setdefault((it.set_id, variant), set()).add(it.content_hash)
            assert it.instance["kind"] == ("entailment_task" if eid == "E5" else "coloring_task"), (eid, it.cell)
        assert all(len(h) == 1 for h in by.values()), eid
        assert all(len({it.base_hash for it in items if it.set_id == sid}) == 1 for sid in {it.set_id for it in items})


def test_e6_is_built_on_e1s_bases(smoke):
    _, e6, _ = smoke["E6"]
    e1, _ = i_e1.generate("smoke", 1)
    assert {it.base_hash for it in e6} == {it.base_hash for it in e1}
    assert {it.content_hash for it in e6} == {it.content_hash for it in e1}
    assert {it.seed for it in e6} == {it.seed for it in e1}


def test_e6_answer_orders(smoke):
    _, items, _ = smoke["E6"]
    by = {it.cell: it for it in items}
    listing = by["L-XORD"].params["listing"]
    xord = by["L-XORD"].params["xord"]
    names = by["L-XORD"].params["answer_map"]["names"]
    assert by["L-XORD"].prompt.endswith("in this order: " + ", ".join(names[v] for v in listing) + ".")
    assert by["L-XORD-OUT"].prompt.endswith("in this order: " + ", ".join(names[v] for v in xord) + ".")
    assert by["L-XORD"].prompt.split("\n\n")[0] == by["L-XORD-OUT"].prompt.split("\n\n")[0]  # the same statements
    statements = [ln for ln in by["L-XORD"].prompt.splitlines() if ln.endswith("slot 1, slot 2 or slot 3.")]
    assert [s.split(" exam ")[0].split("The ")[1] for s in statements] == [names[v] for v in xord]
    ff = {c: answer_key("coloring", by[c].predictions["FF-OUT (C1)"]["answer"]) for c in ("L-XORD", "L-XORD-OUT")}
    assert ff["L-XORD"] == by["L-XORD"].params["fingerprints"]["LIST"] != ff["L-XORD-OUT"]
    assert "FF-OUT (C1)" not in by["C-XORD"].predictions
    assert "FF-OUT (C1)" in by["L-XORD-OUT"].params["changed_vs_G"] and "FF-OUT (C1)" not in by["L-XORD"].params["changed_vs_G"]


def test_generation_is_deterministic(smoke):
    for eid, (mod, items, _) in smoke.items():
        again, _ = mod.generate("smoke", 1)
        assert [json.dumps(it.to_json(), sort_keys=True) for it in items] == \
               [json.dumps(it.to_json(), sort_keys=True) for it in again], eid


def test_set_checks_catch_a_broken_set(smoke):
    _, items, _ = smoke["E4"]
    a1 = [it for it in items if it.cell.startswith("a1/")]
    assert i_e4.check_set(a1) == []
    assert i_e4.check_set(a1[:3])  # a missing encoding
    _, items, _ = smoke["E5"]
    f_up = [it for it in items if it.cell.startswith("F-UP/")]
    broken = list(f_up)
    broken[0] = type(f_up[0]).from_json({**f_up[0].to_json(), "ground_truth": {**f_up[0].ground_truth, "answer": "NO"}})
    assert i_e5.check_set(broken)
    broken = [type(it).from_json(it.to_json()) for it in f_up]
    broken[2].params["query"]["colour"] = 1 + broken[2].params["query"]["colour"] % 3  # C's question no longer matches
    assert any("query" in e for e in i_e5.check_set(broken))
    _, items, _ = smoke["E6"]
    broken = [type(it).from_json(it.to_json()) for it in items]
    out = next(it for it in broken if it.cell == "L-XORD-OUT")
    out.instance["answer_order"] = list(out.params["listing"])  # the answer order no longer matches the prompt
    assert any("answer order" in e for e in i_e6.check_set(broken))


def test_perception_noise_grows_with_statements(smoke):
    """Fact 6: equal per-statement noise gives more false 'possible' on the clausal encodings."""
    _, items, _ = smoke["E4"]
    q = {it.cell: it.predictions[U.PN_LABEL]["distribution"]["_other"] for it in items if it.cell.startswith("c/")}
    assert q["c/C"] == q["c/L"] > q["c/G"] == q["c/S"]


# --- the scorer reads every encoding's answer in the canonical space ---------------------------------------


def score(item, text):
    return score_response(item.to_json(), ResponseView.from_api(api_response(text), max_tokens=32768))


def test_scorer_classifies_member_answers(smoke):
    n = 0
    for eid in ("E4", "E6", "E5"):
        _, items, _ = smoke[eid]
        for it in items:
            d = it.to_json()
            for lbl, rec in it.predictions.items():
                if rec["answer"] is None or lbl == "EXACT" or rec["answer"] == "X":  # X has no yes/no wording
                    continue
                text = render(d, rec["answer"])
                if text is None:  # a colour outside 1..3 (ONL's open vertices) has no CNF atom
                    continue
                r = score(it, text)
                assert r["category"] == "ok", (it.item_id, lbl, r["parse_detail"])
                assert lbl in d["disconfirms"][r["outcome_class"]] and d["disconfirms"][r["outcome_class"]][lbl] == min(
                    d["disconfirms"][r["outcome_class"]].values()), (it.item_id, lbl)
                n += 1
    assert n > 300


def test_a_colour_renamed_answer_is_the_members_answer_on_every_encoding(smoke):
    """P3: answers are partitions in every encoding, C included (xf-b's C scored assignments)."""
    _, items, _ = smoke["E4"]
    for it in (x for x in items if x.cell.startswith("b/")):
        ff = it.predictions["FF-LIST (C1)"]["answer"]
        swapped = {v: {1: 2, 2: 1}.get(c, c) for v, c in ff.items()}
        r = score(it, render(it.to_json(), swapped))
        assert r["category"] == "ok" and "FF-LIST (C1)" in r["members_matched"], it.cell
        assert answer_format(it.to_json()).kind == ("ans_true_atoms" if it.cell.endswith("/C") else "ans_col")


def test_exam_answers_may_name_the_slot(smoke):
    _, items, _ = smoke["E4"]
    for it in (x for x in items if x.cell in ("b/S", "b/L")):
        ff = it.predictions["FF-LIST (C1)"]["answer"]
        names = it.params["answer_map"]["names"]
        rec = score(it, "ANSWER:\n" + "\n".join(f"{names[v]}: slot {c}" for v, c in ff.items()))
        assert rec["category"] == "ok" and rec["parsed"] == ff and rec["correct"] is True


def test_exam_names_follow_label_order():
    t = tasks(12, 18, 1, seed=23)[0]
    exam = U.exam_names_from(np.random.default_rng(0), t.graph)
    assert [exam[v] for v in t.graph.label_order()] == sorted(exam.values())
    assert load_task(ColouringTask(t.graph, 3, (), t.answer_order).to_json()).graph == t.graph
