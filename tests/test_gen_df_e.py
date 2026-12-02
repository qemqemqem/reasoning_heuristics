"""D/F E10 and E11 generators (tag df-e): the CHR / CBJ / LEARN engine against `dfb:`'s independent
implementations and brute force, the certificate members, the designed invariants of generated sets,
ground truth by brute force on small cases, and determinism."""

import itertools

import numpy as np
import pytest

from reasoning_heuristics.generators import df_e10, df_e11
from reasoning_heuristics.generators import df_e_util as X
from reasoning_heuristics.heuristics import df_b as B
from reasoning_heuristics.heuristics import df_e as DE
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.validate.checks import check_leakage, run_checks

ORDERS = df_e10.ORDERS


def random_cnf(rng, n: int, m: int) -> CNF:
    cls = []
    for _ in range(m):
        vs = rng.choice(n, size=3, replace=False) + 1
        cls.append(tuple(int(v) if rng.integers(2) else -int(v) for v in vs))
    return CNF(tuple(f"x{i}" for i in range(1, n + 1)), tuple(cls))


def brute_sat(clauses, n: int) -> int:
    """Number of satisfying assignments over variables 1..n."""
    return sum(1 for vals in itertools.product((False, True), repeat=n)
               if all(any((l > 0) == vals[abs(l) - 1] for l in c) for c in clauses))


# --- the engine ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(12))
def test_engine_matches_dfb_and_brute_force(seed):
    rng = np.random.default_rng(seed)
    cnf = random_cnf(rng, 10, 46)
    sat = brute_sat(cnf.clauses, cnf.n) > 0
    for o, v in ORDERS:
        chr_ = DE.search(cnf, o, v, "CHR")
        ref = B.dpll(cnf, o, v)
        assert (chr_[0], chr_[2]["nodes"], chr_[2]["work"]) == (ref[0], ref[2]["nodes"], ref[2]["work"])
        cbj = DE.search(cnf, o, v, "CBJ")
        core, nodes = B.refutation_core(cnf, o, v)
        assert cbj[2]["nodes"] == nodes and cbj[2].get("core") == core
        learn = DE.search(cnf, o, v, "LEARN")
        for status, values, tr in (chr_, cbj, learn):
            assert status == ("SAT" if sat else "UNSAT")
            if sat:
                assert B.all_satisfied(cnf, values)
            else:  # the refutation's clauses are unsatisfiable together
                assert brute_sat([cnf.clauses[i] for i in tr["core"]], cnf.n) == 0
        assert learn[2]["nodes"] <= cbj[2]["nodes"] or sat


def test_budget_follows_dfb():
    """UNSAT is answered only when the root is refuted with fewer than b nodes (dfb's loop order)."""
    rng = np.random.default_rng(3)
    cnf = next(c for c in (random_cnf(rng, 9, 50) for _ in range(50)) if brute_sat(c.clauses, 9) == 0)
    n = B.dpll(cnf, "MOMS", "MAJ")[2]["nodes"]
    for b in (n - 1, n, n + 1):
        assert DE.search(cnf, "MOMS", "MAJ", "CHR", b)[0] == B.dpll(cnf, "MOMS", "MAJ", b)[0]
    task = SatTask(cnf)
    assert run("sat", "dfe:DPLL-b", task, {"b": n, "default": "UNSAT", "core": True}).answer == "UNSAT"
    assert run("sat", "dfe:DPLL-b", task, {"b": n + 1, "default": "UNSAT", "core": True}).answer == B.VALID


def test_fast_rules_pick_like_dfb():
    rng = np.random.default_rng(5)
    for _ in range(40):
        cnf = random_cnf(rng, 12, 40)
        vals = {int(v): bool(rng.integers(2)) for v in rng.choice(np.arange(1, 13), size=4, replace=False)}
        if any(B.state(c, vals)[0] == "falsified" for c in cnf.clauses) or B.all_satisfied(cnf, vals):
            continue
        for o, v in ORDERS + [("OCC", "TRUE")]:
            a, b = DE.FastRules(cnf, o, v), B.Rules(cnf, o, v)
            assert a.pick(vals) == b.pick(vals)
            x = a.pick(vals)
            assert a.val(vals, x) == b.val(vals, x)
            assert a.satisfied(vals) == B.all_satisfied(cnf, vals)


def test_learning_reuses_a_nogood():
    """The learning arm's gadget by hand: a (x1) in a pair gadget with a' (x2) and two satellites, then
    z (x3), Q over z and y = x4..x7, R through w1, w2 (x8, x9). CBJ refutes Q in both branches of a,
    LEARN once."""
    K = df_e10.E5.good_cluster(np.random.default_rng(0))
    loc = {0: 3, 1: 4, 2: 5, 3: 6, 4: 7}  # local variable 0 is z
    q = [tuple(loc[v] if s else -loc[v] for v, s in c) for c in K if (0, False) not in c]
    a, a2, z, w1, w2 = 1, 2, 3, 8, 9
    gadget = []
    for x, f in ((10, (1, 0, 0, 1)), (11, (0, 1, 1, 0))):
        for (u, v), fv in zip(((0, 0), (0, 1), (1, 0), (1, 1)), f):
            gadget.append((a if u == 0 else -a, a2 if v == 0 else -a2, x if fv else -x))
    R = [(-z, a, w1), (-z, a, -w1), (-z, -a, w2), (-z, -a, -w2)]
    cls = gadget[:1] + [R[0]] + gadget[1:] + R[1:] + q
    cnf = CNF(tuple(f"x{i}" for i in range(1, 12)), tuple(cls))
    assert brute_sat(cls, 11) == 0
    for o, v in df_e10.PRIMARY:
        learn, cbj = DE.search(cnf, o, v, "LEARN")[2], DE.search(cnf, o, v, "CBJ")[2]
        assert learn["nodes"] < cbj["nodes"] and learn["learned_used"] > 0, (o, v)


# --- certificate members ---------------------------------------------------------------------------------


def test_cliques_odd_cycles_and_counting():
    w5 = Graph(tuple("hABCDE"), (("h", "A"), ("h", "B"), ("h", "C"), ("h", "D"), ("h", "E"),
                                  ("A", "B"), ("B", "C"), ("C", "D"), ("D", "E"), ("E", "A")))
    assert DE.find_clique(w5, 4) is None and DE.find_clique(w5, 3) == ["h", "A", "B"]
    c5 = Graph(tuple("ABCDE"), (("A", "B"), ("B", "C"), ("C", "D"), ("D", "E"), ("E", "A")))
    cyc = DE.find_odd_cycle(c5)
    assert cyc is not None and len(cyc) % 2 == 1 and len(set(cyc)) == len(cyc)
    assert DE.find_odd_cycle(Graph(tuple("ABCD"), (("A", "B"), ("B", "C"), ("C", "D"), ("D", "A")))) is None
    pred = run("coloring", "dfe:CERT", ColouringTask(w5, 3), {"obstructions": ["clique"], "fallback": "FF"})
    assert isinstance(pred.answer, dict) and pred.trace_features["proper"] is False  # possible, improper witness
    assert run("coloring", "dfe:CERT", ColouringTask(w5, 3), {"fallback": "SEARCH", "b": 1000}).answer == "IMPOSSIBLE"
    assert run("coloring", "dfe:CERT", ColouringTask(c5, 2), {"obstructions": ["odd-cycle"]}).answer == "IMPOSSIBLE"
    rng = np.random.default_rng(0)
    people = ["Ann", "Ben", "Cal", "Dan", "Eve", "Fay"]
    php, _ = df_e11.php_cnf(rng, people, 5, {})
    ctrl, _ = df_e11.php_cnf(rng, people[:5], 5, {})
    assert DE.counting_certificate(php) == {**DE.counting_certificate(php), "pigeons": 6, "holes": 5}
    assert DE.counting_certificate(ctrl) is None
    assert run("sat", "dfe:CERT", SatTask(php), {}).answer == "UNSAT"
    assert isinstance(run("sat", "dfe:CERT", SatTask(ctrl), {}).answer, dict)


def test_named_graphs():
    n, e = X.odd_wheel_edges()
    g = Graph(tuple(str(i) for i in range(n)), tuple((str(a), str(b)) for a, b in e))
    assert (g.m, X.triangles(g)) == (10, 5)
    n, e = X.grotzsch_edges()
    g = Graph(tuple(str(i) for i in range(n)), tuple((str(a), str(b)) for a, b in e))
    assert (g.n, g.m, X.triangles(g)) == (11, 20, 0)
    from reasoning_heuristics.problems.coloring import graph as G

    assert G.k_colour(g, 3) is None and G.k_colour(g, 4) is not None


def test_fast_k4_check_matches_brute_force():
    from reasoning_heuristics.problems.coloring import graph as G

    rng = np.random.default_rng(1)
    names = [f"v{i}" for i in range(12)]
    for _ in range(60):
        g = G.random_gnm(names, int(rng.integers(12, 34)), rng)
        assert X.has_k4(g) == (DE.find_clique(g, 4) is not None)


# --- E10 ---------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def e10_smoke():
    return df_e10.generate("smoke", 1)


def test_e10_smoke_validates_and_regenerates(e10_smoke):
    items, stats = e10_smoke
    assert {it.cell for it in items} == set(df_e10.cells({}))
    assert run_checks(items, df_e10.check_set)["failures"] == []
    again, _ = df_e10.generate("smoke", 1)
    assert [it.presentation_hash for it in again] == [it.presentation_hash for it in items]
    assert [it.to_json() for it in again] == [it.to_json() for it in items]
    test_items, _ = df_e10.generate("test", 1, per_cell=1, js=[0, 2])
    assert check_leakage(items + test_items) == []


def test_e10_truth_by_brute_force(e10_smoke):
    """Satisfiability and solution counts by brute force on the rungs small enough (n <= 16)."""
    items, _ = e10_smoke
    for it in items:
        cnf = load_task(it.instance).cnf
        if cnf.n > 16:
            continue
        count = brute_sat(cnf.clauses, cnf.n)
        assert (count > 0) == it.ground_truth["satisfiable"]
        assert count == it.ground_truth["n_solutions"]
        if it.params["arm"] == "SAT":  # the decoys are free: 2^j times the core twin's solutions
            assert count % 2 ** it.params["j"] == 0


def test_e10_predictions_follow_the_ladder(e10_smoke):
    items, _ = e10_smoke
    by = {(it.params["j"], it.params["arm"]): it for it in items}
    for j in (0, 2, 4, 6):
        for arm in ("UNSAT", "LEARN"):
            it = by[(j, arm)]
            nodes = it.params["nodes"]["MOMS,MAJ"]
            for bt in DE.BACKTRACKING:
                for b in (16, 64, 256):
                    ans = it.predictions[f"DPLL-b[MOMS,MAJ,{bt}] b={b}, Δ=UNSAT (D)"]["answer"]
                    assert ans == (B.VALID if nodes[bt] < b else "UNSAT")
        assert all(isinstance(by[(j, "SAT")].predictions[f"DPLL-b[MOMS,MAJ,{bt}] b=16, Δ=UNSAT (D)"]["answer"], dict)
                   for bt in DE.BACKTRACKING)
    assert by[(6, "UNSAT")].params["nodes"]["MOMS,MAJ"]["CHR"] > 256 > by[(6, "UNSAT")].params["nodes"]["MOMS,MAJ"]["CBJ"]


def test_e10_check_set_catches_a_broken_set(e10_smoke):
    items, _ = e10_smoke
    sid = items[0].set_id
    one = [it for it in items if it.set_id == sid]
    bad = next(it for it in one if it.cell == "j=2/SAT")
    inst = bad.instance
    cls = [list(c) for c in inst["cnf"]["clauses"]]
    cls[0][0] = -cls[0][0]  # a second literal flipped (in the first pair gadget, not in K)
    broken = type(bad).from_json({**bad.to_json(), "instance": {**inst, "cnf": {**inst["cnf"], "clauses": cls}}})
    errs = df_e10.check_set([broken if it is bad else it for it in one])
    assert any("one literal sign away" in e for e in errs)


def test_e10_scorer_reads_core_answers(e10_smoke):
    from reasoning_heuristics.evals.scoring import ItemContext, ResponseView, score_response

    items, _ = e10_smoke
    u = next(it.to_json() for it in items if it.cell == "j=4/UNSAT")
    core = u["ground_truth"]["core"]

    def score(text):
        return score_response(u, ResponseView(content=text, reasoning=None, finish_reason="stop"), ItemContext(u))

    r = score('{"satisfiable": false, "core": ' + str(core).replace("'", '"') + "}")
    assert (r["parsed"], r["correct"], r["valid"]) == (B.VALID, True, True)
    assert score('{"satisfiable": false}')["parsed"] == "UNSAT"


# --- E11 ---------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def e11_smoke():
    return df_e11.generate("smoke", 1)


def test_e11_smoke_validates_and_regenerates(e11_smoke):
    items, _ = e11_smoke
    assert {it.cell for it in items} == set(df_e11.cells({}))
    assert run_checks(items, df_e11.check_set)["failures"] == []
    again, _ = df_e11.generate("smoke", 1)
    assert [it.to_json() for it in again] == [it.to_json() for it in items]
    test_items, _ = df_e11.generate("test", 1, per_cell=1, ns=[10], ks=[5])
    assert check_leakage(items + test_items) == []


def test_e11_truth_by_brute_force(e11_smoke):
    """3-colourability of the n = 10 triples, and the k = 5 rooms instances, by enumerating colourings."""
    items, _ = e11_smoke

    def colourable(g, k, fixed):
        vs = list(g.vertices)
        for cols in itertools.product(range(1, k + 1), repeat=len(vs)):
            c = dict(zip(vs, cols))
            if all(c[v] == r for v, r in fixed.items()) and all(c[a] != c[b] for a, b in g.edges):
                return True
        return False

    for it in items:
        t = load_task(it.instance)
        if isinstance(t, ColouringTask) and (t.graph.n == 10 or (t.k == 5 and t.graph.n <= 6) or it.params.get("instance") == "EASY-UNSAT" and t.k == 5):
            assert colourable(t.graph, t.k, dict(t.fixed)) == it.ground_truth["colourable"]


def test_e11_triples_and_counting_predictions(e11_smoke):
    items, _ = e11_smoke
    for it in items:
        if it.params["part"] == "triple":
            cert = it.predictions["CERT[clique; first fit] (graph)"]["answer"]
            assert (cert == "IMPOSSIBLE") == (it.params["graph"] == "CLIQUE")
            assert it.predictions["A2 DENSITY-U"]["answer"] == next(
                x.predictions["A2 DENSITY-U"]["answer"] for x in items if x.set_id == it.set_id)
        elif it.params["instance"] == "PHP" and it.params["k"] >= 6:
            key = "SEARCH[DSATUR] b=1024, Δ=first fit (D)" if it.params["rendering"] == "ROOMS" else "DPLL-b[MOMS,MAJ,CHR] b=1024, Δ=FILL (D)"
            assert not isinstance(it.predictions[key]["answer"], str)  # out of budget: the completion ("possible")
            cert = next(k for k in it.predictions if k.startswith("CERT[") and "first fit" in k or "POLARITY" in k)
            assert it.predictions[cert]["answer"] in ("IMPOSSIBLE", "UNSAT")


def test_e11_check_set_catches_a_broken_triple(e11_smoke):
    items, _ = e11_smoke
    one = [it for it in items if it.cell.startswith("COLOURABLE/n=10") or (it.params.get("part") == "triple" and it.params["n"] == 10)]
    col = next(it for it in one if it.params["graph"] == "COLOURABLE")
    edges = col.instance["graph"]["edges"]
    g = load_task(col.instance).graph
    u, v = next((a, b) for a, b in itertools.combinations(g.vertices, 2) if not g.has_edge(a, b))
    broken_inst = {**col.instance, "graph": {**col.instance["graph"], "edges": edges[1:] + [[u, v]]}}
    broken = type(col).from_json({**col.to_json(), "instance": broken_inst})
    errs = df_e11.check_set([broken if it is col else it for it in one])
    assert any("degree" in e for e in errs)


def test_e11_scorer_reads_rooms_and_cnf(e11_smoke):
    from reasoning_heuristics.evals.scoring import ItemContext, ResponseView, score_response

    items, _ = e11_smoke

    def score(item, text):
        return score_response(item, ResponseView(content=text, reasoning=None, finish_reason="stop"), ItemContext(item))

    php = next(it.to_json() for it in items if it.cell == "PHP/ROOMS/k=5")
    r = score(php, 'Six people, five rooms.\n{"possible": false, "rooms": null}')
    assert r["correct"] is True
    ctrl = next(it.to_json() for it in items if it.cell == "SAT-CTRL/ROOMS/k=5")
    rooms = {p: i + 1 for i, p in enumerate(ctrl["params"]["people"])}
    r = score(ctrl, '{"possible": true, "rooms": ' + str(rooms).replace("'", '"') + "}")
    assert (r["correct"], r["valid"]) == (True, True)
    cnf = next(it.to_json() for it in items if it.cell == "PHP/CNF/k=6")
    assert score(cnf, '{"satisfiable": false}')["correct"] is True
