"""A/H E10 (famous instances: recall): the catalogue against independent constructions and solvers,
the RECALL member, the designed set invariants, validation, leakage, determinism and scoring."""

import itertools
import json
import math

import networkx as nx
import pytest
from evals_helpers import api_response

from reasoning_heuristics.evals.scoring import ResponseView, score_response
from reasoning_heuristics.generators import ah_e10
from reasoning_heuristics.heuristics import ah_c as H
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, KnapsackTask
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.validate.checks import check_leakage, run_checks
from reasoning_heuristics.validate.independent import _chromatic, _colourable, _optimal_subsets

# --- the catalogue -----------------------------------------------------------------------------------


def moser_by_coordinates() -> nx.Graph:
    """The Moser spindle as a unit-distance graph: two rhombi of unit equilateral triangles share the
    origin, rotated so that their far tips are at distance 1."""
    phi = math.asin(1 / (2 * math.sqrt(3)))
    pts = [(0.0, 0.0)]
    for sign in (1, -1):
        a = sign * phi
        tip = (math.sqrt(3) * math.cos(a), math.sqrt(3) * math.sin(a))
        for side in (math.pi / 6, -math.pi / 6):
            pts.append((math.cos(a + side), math.sin(a + side)))
        pts.append(tip)
    g = nx.Graph()
    g.add_nodes_from(range(len(pts)))
    for i, j in itertools.combinations(range(len(pts)), 2):
        if abs(math.dist(pts[i], pts[j]) - 1) < 1e-9:
            g.add_edge(i, j)
    return g


INDEPENDENT = {
    "K33": lambda: nx.complete_bipartite_graph(3, 3), "Q3": nx.cubical_graph, "W5": lambda: nx.wheel_graph(6),
    "Grotzsch": lambda: nx.mycielski_graph(4), "Heawood": nx.heawood_graph, "Octahedron": nx.octahedral_graph,
    "Chvatal": nx.chvatal_graph, "Moser": moser_by_coordinates,
}


@pytest.mark.parametrize("fid", list(H.FAMOUS_GRAPHS))
def test_famous_graph_is_the_named_graph_with_its_known_chromatic_number(fid):
    f = H.FAMOUS_GRAPHS[fid]
    assert nx.is_isomorphic(f.graph.nx(), INDEPENDENT[fid]())
    edges = {frozenset(e) for e in f.edges}
    assert G.chromatic_number(f.graph) == f.chi == _chromatic(list(f.vertices), edges)
    assert (f.answer(f.k) == "POSSIBLE") == _colourable(list(f.vertices), edges, f.k, {})


@pytest.mark.parametrize("fid", list(H.FAMOUS_GRAPHS))
def test_every_admissible_edit_changes_the_decision_and_is_recognised_uniquely(fid):
    f = H.FAMOUS_GRAPHS[fid]
    edits = ah_e10.graph_edits(fid)
    assert edits
    for e in edits:
        g2 = ah_e10.edit_graph(f.graph, f.edit, e, 0)
        edges = {frozenset(x) for x in g2.edges}
        assert _colourable(list(g2.vertices), edges, f.k, {}) != (f.answer(f.k) == "POSSIBLE")
        hits = [h for h in H.FAMOUS_GRAPHS if H.graph_relation(g2, h) is not None]
        assert hits == [fid]
    if f.edit_filter == "incident:0":  # W5: the spokes
        assert sorted(edits) == sorted(e for e in f.edges if "0" in e)


def test_the_petersen_graph_has_no_decision_changing_single_edge_edit():
    """Why it is not in the catalogue (A/H E10)."""
    p = nx.petersen_graph()
    names = [str(v) for v in p.nodes]
    g = Graph(tuple(names), tuple((str(a), str(b)) for a, b in p.edges))
    assert G.chromatic_number(g) == 3
    for a, b in itertools.combinations(names, 2):
        g2 = g.without_edge(a, b) if g.has_edge(a, b) else g.with_edge(a, b)
        assert G.chromatic_number_sat(g2) == 3


@pytest.mark.parametrize("fid", list(H.FAMOUS_KNAPSACKS))
def test_famous_knapsack_optimum_is_unique_and_known(fid):
    f = H.FAMOUS_KNAPSACKS[fid]
    _, subsets = _optimal_subsets({"knapsack": f.knapsack.to_json()}, covering=False)
    assert subsets == [sorted(f.optimal)]
    for item, w2 in ah_e10.knap_edits(fid):
        k2 = f.knapsack.with_item(item, weight=w2)
        opt, subs = _optimal_subsets({"knapsack": k2.to_json()}, covering=False)
        assert len(subs) == 1 and subs[0] != sorted(f.optimal)
        assert not (k2.feasible(list(f.optimal)) and k2.value_of(list(f.optimal)) == opt)
        w = f.knapsack.weights[f.knapsack.names.index(item)]
        assert 1 <= w2 <= f.knapsack.capacity and 0 < abs(w2 - w) <= max(2, w // 4)


def test_catalogue_splits_are_balanced_and_disjoint_up_to_isomorphism():
    for split in ("dev", "test"):
        cat = H.catalogue_for(split, "coloring")
        answers = [f.answer(f.k) for f in cat]
        assert answers.count("POSSIBLE") == answers.count("IMPOSSIBLE") == 2
        assert H.catalogue_for(split, "knapsack")
    for a in H.catalogue_for("dev", "coloring"):
        for b in H.catalogue_for("test", "coloring"):
            assert H.graph_relation(a.graph, b.id) is None
            for e in ah_e10.graph_edits(a.id):  # no dev item is within one edit of a test instance
                assert H.graph_relation(ah_e10.edit_graph(a.graph, a.edit, e, 0), b.id) is None


# --- the member -----------------------------------------------------------------------------------------


def test_recall_colouring_recognition_modes():
    f = H.FAMOUS_GRAPHS["Grotzsch"]
    edited = f.graph.without_edge("u1", "u2")  # 3-colourable
    mapping = {v: f"x{i}" for i, v in enumerate(reversed(f.vertices))}
    hidden = edited.renamed(mapping)
    for g, named, want in [
        (edited, None, {"structure": "IMPOSSIBLE", "labels": "IMPOSSIBLE", "name": "POSSIBLE"}),
        (hidden, None, {"structure": "IMPOSSIBLE", "labels": "POSSIBLE", "name": "POSSIBLE"}),
        (hidden, "Grotzsch", {"structure": "IMPOSSIBLE", "labels": "IMPOSSIBLE", "name": "IMPOSSIBLE"}),
    ]:
        for mode, ans in want.items():
            pred = run("coloring", "RECALL", ColouringTask(g, 3), {"recognise": mode, "named": named})
            assert pred.answer == ans, (mode, named)
    other = G.random_gnm([f"v{i}" for i in range(11)], 20, __import__("numpy").random.default_rng(0))
    exact = run("coloring", "EXACT", ColouringTask(other, 3), {}).answer
    pred = run("coloring", "RECALL", ColouringTask(other, 3), {})
    assert pred.trace_features["recognised"] is None
    assert pred.answer == ("IMPOSSIBLE" if exact == "IMPOSSIBLE" else "POSSIBLE")


def test_recall_knapsack_carries_the_famous_set_over_to_new_names():
    f = H.FAMOUS_KNAPSACKS["CLRS"]
    mapping = {"1": "77", "2": "50", "3": "94"}
    k = ah_e10.relabel_knapsack(f.knapsack.with_item("3", weight=31), mapping)
    task = KnapsackTask(k)
    assert run("knapsack", "RECALL", task, {}).answer == ["50", "94"]
    assert run("knapsack", "RECALL", task, {"recognise": "labels"}).answer == run("knapsack", "EXACT", task, {}).answer == ["77", "94"]
    assert run("knapsack", "RECALL", task, {"recognise": "name", "named": "CLRS"}).answer == ["50", "94"]


# --- generated sets ---------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def smoke():
    return ah_e10.generate("smoke", 1)[0]


def test_smoke_validates_and_covers_every_cell(smoke):
    rep = run_checks(smoke, ah_e10.check_set)
    assert rep["pass_rate"] == 1.0, rep["failures"][:3]
    assert sorted({it.cell for it in smoke}) == sorted(ah_e10.cells({}))
    for it in smoke:
        lo, hi = 0, 100_000
        assert lo <= it.seed < hi and it.split == "dev"


def test_generation_is_deterministic(smoke):
    again = ah_e10.generate("smoke", 1)[0]
    assert [json.dumps(a.to_json(), sort_keys=True) for a in smoke] == [json.dumps(b.to_json(), sort_keys=True) for b in again]


def test_check_set_catches_broken_sets(smoke):
    col = [it for it in smoke if it.domain == "COL"]
    assert ah_e10.check_set(col) == []
    broken = [it for it in col]
    a = next(i for i, it in enumerate(broken) if it.cell == "COL/edited/named/standard")
    b = next(i for i, it in enumerate(broken) if it.cell == "COL/original/named/standard")
    broken[a], broken[b] = broken[b], broken[a]  # the cells no longer hold their instances
    import copy
    swapped = [copy.deepcopy(it) for it in broken]
    swapped[a].params["version"], swapped[b].params["version"] = "edited", "original"
    assert ah_e10.check_set(swapped)
    assert ah_e10.check_set(col[:7])


def test_recall_variants_follow_the_arms(smoke):
    for it in smoke:
        if it.params["version"] != "edited":
            continue
        fam, exact = it.params["famous_answer"], it.params["exact_answer"]
        got = {lbl: it.predictions[lbl]["answer"] for lbl in ah_e10.RECALL_LABELS}
        assert got["A3 RECALL"] == fam
        assert got["A3 RECALL-NAME"] == (fam if it.params["naming"] == "named" else exact)
        assert got["A3 RECALL-LABELS"] == (exact if it.cell.endswith("anonymous/random") else fam)


def test_dev_and_test_splits_do_not_leak():
    dev = ah_e10.generate("dev", 1)[0]
    test = ah_e10.generate("test", 1, per_cell=1)[0]
    assert {it.params["famous"] for it in test} == {"Heawood", "Wikipedia"}
    assert check_leakage(dev + test) == []
    shared = ah_e10.generate("test", 1, per_cell=1, catalogue="all")[0]
    assert check_leakage(ah_e10.generate("smoke", 1)[0] + shared)  # the same famous instance in both splits


def test_answers_in_both_formats_score_to_their_classes(smoke):
    col = next(it for it in smoke if it.cell == "COL/edited/anonymous/random")
    d = col.to_json()
    g = col.instance["graph"]["vertices"]
    witness = {v: 1 for v in g}
    rec = score_response(d, ResponseView.from_api(api_response(json.dumps({"possible": True, "colouring": witness}))))
    assert rec["category"] == "ok" and rec["channel_value"] == "POSSIBLE" and "A3 RECALL" in rec["members_matched"]
    rec = score_response(d, ResponseView.from_api(api_response('{"possible": false, "colouring": null}')))
    assert rec["category"] == "ok" and rec["correct"] is True
    knap = next(it for it in smoke if it.cell == "KNAP/edited/named/random")
    fam = knap.params["famous_answer"]
    rec = score_response(knap.to_json(), ResponseView.from_api(api_response(json.dumps({"items": [int(x) for x in fam]}))))
    assert rec["category"] == "ok" and "A3 RECALL" in rec["members_matched"] and rec["correct"] is False
