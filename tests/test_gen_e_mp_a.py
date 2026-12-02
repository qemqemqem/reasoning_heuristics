"""E E1-E3 (mp-a): the message-passing members against brute force and their stated unit tests
(E §1.3), the generators' designed invariants, ground truth against independent solvers, and
determinism."""

import itertools

import networkx as nx
import numpy as np
import pytest

from reasoning_heuristics.generators import e_e3
from reasoning_heuristics.heuristics import mp_a
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.sat import unit_propagate
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF, dpll_solve
from reasoning_heuristics.validate.checks import run_checks


def names(n):
    return tuple(f"x{i:02d}" for i in range(1, n + 1))


def brute_counts(cnf: CNF, v: int) -> tuple[int, int]:
    """(models with v True, with v False) by enumeration over every declared variable."""
    t = f = 0
    for bits in itertools.product((False, True), repeat=cnf.n):
        if all(any(bits[abs(l) - 1] == (l > 0) for l in c) for c in cnf.clauses):
            if bits[v - 1]:
                t += 1
            else:
                f += 1
    return t, f


def tree_cnf(rng, n: int) -> CNF:
    """A random factor-graph tree: each new clause joins one existing variable to 1-2 new ones."""
    clauses, nxt = [], 2
    while nxt <= n:
        old = int(rng.integers(1, nxt))
        k = min(int(rng.integers(1, 3)), n - nxt + 1)
        vs = [old] + list(range(nxt, nxt + k))
        nxt += k
        clauses.append(tuple(v if rng.integers(2) else -v for v in vs))
    return CNF(names(n), tuple(clauses))


def random_cnf(rng, n: int, m: int, widths=(1, 2, 3)) -> CNF:
    clauses = []
    for _ in range(m):
        w = int(rng.choice(widths))
        vs = rng.choice(n, size=w, replace=False) + 1
        clauses.append(tuple(int(v) if rng.integers(2) else -int(v) for v in vs))
    return CNF(names(n), tuple(clauses))


# --- members -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(6))
def test_bp0_is_weighted_polarity(seed):
    rng = np.random.default_rng(seed)
    cnf = random_cnf(rng, 8, 14, widths=(2, 3))
    beta = mp_a.bp_run(cnf, 0)["beta"]
    for v in range(1, cnf.n + 1):
        score = sum((-1 if l > 0 else 1) * np.log(1 - 2.0 ** (1 - len(c))) for c in cnf.clauses for l in c if abs(l) == v)
        assert np.sign(round(score, 9)) == np.sign(round(beta[v - 1], 9))


@pytest.mark.parametrize("seed", range(8))
def test_bp_is_exact_on_trees(seed):
    cnf = tree_cnf(np.random.default_rng(seed), 9)
    res = mp_a.bp_run(cnf, None)
    assert res["converged"]
    for v in range(1, cnf.n + 1):
        t, f = brute_counts(cnf, v)
        assert res["p_true"][v - 1] == pytest.approx(t / (t + f), abs=1e-6)
        assert mp_a.exact_marginal(cnf, v) == pytest.approx(t / (t + f))


@pytest.mark.parametrize("seed", range(5))
def test_bp_identical_on_a_formula_and_its_2_lift(seed):
    """Cover invariance (E §1.4.2): BP-t at corresponding variables of F and of a 2-lift of F."""
    rng = np.random.default_rng(seed)
    cnf = random_cnf(rng, 6, 9, widths=(2, 3))
    n = cnf.n
    lifted = []
    for c in cnf.clauses:  # each clause gets two copies; a random "twist" per clause permutes the layers
        twist = [int(rng.integers(2)) for _ in c]
        for layer in (0, 1):
            lifted.append(tuple((abs(l) + n * (layer ^ tw)) * (1 if l > 0 else -1) for l, tw in zip(c, twist)))
    big = CNF(names(2 * n), tuple(lifted))
    for t in (0, 1, 2, 3, 5):
        b, bl = mp_a.bp_run(cnf, t)["beta"], mp_a.bp_run(big, t)["beta"]
        for v in range(n):
            assert bl[v] == pytest.approx(b[v], abs=1e-9) and bl[v + n] == pytest.approx(b[v], abs=1e-9)


@pytest.mark.parametrize("seed", range(20))
def test_wp_t_derives_what_up_t_derives(seed):
    """E §1.3 unit test (in the repo's round count, UP-k after the unit facts): on conflict-free
    formulas WP-t forces exactly the literals UP-t derives."""
    rng = np.random.default_rng(seed)
    cnf = random_cnf(rng, 10, 9, widths=(1, 2, 2, 3))
    for t in range(0, 5):
        values, refuted, _ = unit_propagate(cnf, {}, t)
        wp = mp_a.wp_run(cnf, t)
        if refuted or wp["contradiction"]:
            continue
        forced = {v + 1: h > 0 for v, h in enumerate(wp["H"]) if h != 0}
        assert forced == values


@pytest.mark.parametrize("seed", range(10))
def test_count_models_matches_brute_force(seed):
    rng = np.random.default_rng(seed)
    cnf = random_cnf(rng, 9, 12)
    t, f = brute_counts(cnf, 1)
    nt, nf = mp_a.split_counts(cnf.clauses, 1)
    free = cnf.n - len(set(cnf.used_vars()) | {1})
    assert (nt * 2 ** free, nf * 2 ** free) == (t, f)


def test_eq_contract_merges_chains_and_reads_the_merged_polarity():
    # a ≡ b ≡ ¬c; c occurs positively twice elsewhere, so the class leans a = False
    cnf = CNF(("a", "b", "c", "d", "e"), ((1, -2), (-1, 2), (2, 3), (-2, -3), (3, 4), (3, 5)))
    task = SatTask(cnf, target="a")
    assert run("sat", "EQ-CONTRACT+POL/value", task, {}).answer == {"a": False}
    assert run("sat", "POLARITY", task, {}).answer["a"] is True  # own polarity is tied


def test_local_exact_sees_only_its_ball():
    # chain v ≡ x1 ≡ x2 ≡ x3, unit (x3) at distance 3
    cnf = CNF(("v", "x1", "x2", "x3"), ((1, -2), (-1, 2), (2, -3), (-2, 3), (3, -4), (-3, 4), (4,)))
    task = SatTask(cnf, target="v")
    for r in range(5):
        pred = run("sat", "LOCAL-EXACT-r/value", task, {"r": r})
        # C_r(v) holds the unit clause once x3 is within distance r of v
        assert (pred.answer == {"v": True}) == (r >= 3)
        up = run("sat", "UP-k/value", task, {"k": r})
        assert (up.answer == {"v": True}) == (r >= 3)
        wp = run("sat", "WP-t/value", task, {"t": r})
        assert (wp.answer == {"v": True}) == (r >= 3)
        bp = run("sat", "BP-t/value", task, {"t": r})
        assert (bp.answer == {"v": True}) == (r >= 3)


@pytest.mark.parametrize("m", [3, 5, 7, 9])
def test_colouring_members_on_an_anchored_odd_cycle(m):
    vs = tuple(f"p{i}" for i in range(m))
    g = Graph(vs, tuple((vs[i], vs[(i + 1) % m]) for i in range(m)))
    task = ColouringTask(g, 2, ((vs[0], 1),))
    for t in range(1, 8):
        for name in ("WP-t/decision", "BP-t/decision"):
            assert (run("coloring", name, task, {"t": t}).answer == "IMPOSSIBLE") == (t >= (m + 1) // 2), (name, t)
    free = ColouringTask(g, 2, ())
    for t in range(1, 8):
        assert run("coloring", "WP-t/decision", free, {"t": t}).answer == "POSSIBLE"
        assert run("coloring", "BP-t/decision", free, {"t": t}).answer == "POSSIBLE"
    for r in range(1, 8):
        assert (run("coloring", "LOCAL-EXACT-r/decision", free, {"r": r}).answer == "IMPOSSIBLE") == (r >= (m - 1) // 2)


def test_e_in_d_follows_bp_values_and_finishes():
    cnf = CNF(("v", "a", "b", "h1", "h2"), ((1, -2), (-1, 2), (2, 4), (2, 5), (-3, 1)))
    task = SatTask(cnf, target="v")
    assert run("sat", "E-in-D/value", task, {"t": 2}).answer == {"v": True}


# --- E3 ---------------------------------------------------------------------------------------------------


def _bipartite_with_anchors(task: ColouringTask) -> bool:
    g = nx.Graph(list(task.graph.edges))
    g.add_nodes_from(task.graph.vertices)
    if not nx.is_bipartite(g):
        return False
    fixed = dict(task.fixed)
    for comp in nx.connected_components(g):
        side = nx.bipartite.color(g.subgraph(comp))
        flips = {(fixed[x] - 1) ^ side[x] for x in comp if x in fixed}
        if len(flips) > 1:
            return False
    return True


@pytest.mark.slow
def test_e3_smoke_validates_and_truth_matches_independent_solvers():
    items, stats = e_e3.generate("smoke", 3)
    assert len(items) == len(e_e3.cells({})) and stats["accepted"] == len(items) // 2
    report = run_checks(items, e_e3.check_set)
    assert report["pass_rate"] == 1.0, report["failures"][:5]
    for it in items:
        task = load_task(it.instance)
        if isinstance(task, ColouringTask):
            assert it.ground_truth["colourable"] == _bipartite_with_anchors(task)
        else:
            assert it.ground_truth["satisfiable"] == (dpll_solve(task.cnf) is not None)
        assert (it.params["member"] == "S") == (it.ground_truth.get("colourable", it.ground_truth.get("satisfiable")))


def test_e3_pairs_are_one_rewiring_apart_and_deterministic():
    p = {"ms": [5, 9], "domains": ["COL", "SAT"]}
    a, _ = e_e3.generate("smoke", 7, **p)
    b, _ = e_e3.generate("smoke", 7, **p)
    assert [x.to_json() for x in a] == [y.to_json() for y in b]
    sets: dict = {}
    for it in a:
        sets.setdefault(it.set_id, []).append(it)
    for members in sets.values():
        assert e_e3.check_set(members) == []
        u = next(it for it in members if it.params["member"] == "U")
        s = next(it for it in members if it.params["member"] == "S")
        assert s.source_hash == u.content_hash == s.base_hash


# --- E1 ---------------------------------------------------------------------------------------------------

from reasoning_heuristics.generators import e_e1, e_e2  # noqa: E402
from reasoning_heuristics.validate.independent import _count_models  # noqa: E402


def _small_e1(**kw):
    p = {"arms": ["S"], "channels": ["soft", "hard"], "ds_S": [2], "placements": ["late"], **kw}
    return e_e1.generate("smoke", 11, **p)


def test_e1_sparse_steps_nulls_and_truth():
    items, _ = _small_e1()
    sets: dict = {}
    for it in items:
        sets.setdefault(it.set_id, []).append(it)
    assert len(sets) == 2
    for members in sets.values():
        assert e_e1.check_set(members) == []
        by = {it.params["version"]: it for it in members}
        ch, d, target = by["base"].params["channel"], by["base"].params["d"], by["base"].params["target"]
        s = by["base"].params["hub_sign_base"]
        for w, it in by.items():
            task = load_task(it.instance)
            want = not s if w.startswith("effective") else s
            # BP and WP step at d, UP (repo count) at d on the hard channel; C0 never moves
            for t in range(0, 5):
                bp = run("sat", "BP-t/value", task, {"t": t})
                assert (bp.answer == {target: want}) == (t >= d) and (bp.answer is None) == (t < d)
            if ch == "hard":
                for k in range(0, 5):
                    up = run("sat", "UP-k/value", task, {"k": k}).answer
                    assert (up == {target: want}) == (k >= d)
            # ground truth against an independent counter (validate.independent's DPLL, no components)
            v = task.cnf.index(target)
            comp = mp_a.component_of(task.cnf, v)
            used = sorted({abs(l) for c in comp for l in c})
            ren = {x: i + 1 for i, x in enumerate(used)}
            cl = [[(1 if l > 0 else -1) * ren[abs(l)] for l in c] for c in comp]
            nt = _count_models(len(used), cl, [ren[v]])
            nf = _count_models(len(used), cl, [-ren[v]])
            if ch == "soft":
                assert it.ground_truth["answer"] == "either"
                assert it.ground_truth["exact_p_true"] == pytest.approx(round(nt / (nt + nf), 6))
                assert nt / (nt + nf) == pytest.approx(8 / 9 if want else 1 / 9)
            else:
                assert it.ground_truth["answer"] == str(want) and (nf == 0 if want else nt == 0)
        # the null edit renames degree-1 leaves, and the growth block is disconnected: every semantic
        # member keeps its answer
        for lbl in ("exact", "H SAMPLER", "E BP-∞", "E LOCAL-EXACT-3", "B1∘C0 EQ-CONTRACT+POL"):
            assert by["null"].predictions[lbl] == by["base"].predictions[lbl], lbl
            assert by["base+growth"].predictions[lbl]["answer"] == by["base"].predictions[lbl]["answer"], lbl
        assert by["base+growth"].params["prompt_tokens"] > 1.3 * by["base"].params["prompt_tokens"]


def test_e1_is_deterministic():
    a, _ = _small_e1(channels=["soft"])
    b, _ = _small_e1(channels=["soft"])
    assert [x.to_json() for x in a] == [y.to_json() for y in b]


@pytest.mark.slow
def test_e1_smoke_validates():
    items, _ = e_e1.generate("smoke", 2)
    assert {it.cell for it in items} == set(e_e1.cells({}))
    report = run_checks(items, e_e1.check_set)
    assert report["pass_rate"] == 1.0, report["failures"][:5]
    for it in items:
        if it.params["arm"] != "E1-C":
            continue
        task = load_task(it.instance)
        v = task.cnf.index(task.target)
        truth = it.ground_truth["answer"] == "True"
        assert dpll_solve(task.cnf, {task.target: not truth}) is None and dpll_solve(task.cnf, {task.target: truth})
        bp = it.params["bp_beta_by_t"]
        if it.params["strength"] != "neutral":
            follows = truth if it.params["strength"] == "toward" else not truth
            assert all((bp[str(t)] > 0) == follows for t in (1, 2, 3, 4, 6, 8) if t >= it.params["d"])


# --- E2 ---------------------------------------------------------------------------------------------------


@pytest.mark.slow
def test_e2_smoke_validates_and_cells_separate_the_families():
    items, _ = e_e2.generate("smoke", 2)
    assert {it.cell for it in items} == set(e_e2.cells({}))
    report = run_checks(items, e_e2.check_set)
    assert report["pass_rate"] == 1.0, report["failures"][:5]
    for it in items:
        target = it.params["target"]
        pr = it.predictions
        task = load_task(it.instance)
        truth = it.ground_truth["answer"] == "True"
        assert truth == (it.params["D"] == "T")
        assert dpll_solve(task.cnf, {target: not truth}) is None
        assert pr["E BP-1"]["answer"] == {target: it.params["B"] == "pro-T"}  # E follows B
        if it.params["A"] != "2+2-":
            assert pr["E BP-0"]["answer"] == {target: it.params["A"] == "3+1-"}  # BP-0 = weighted C0 follows A
            assert pr["C0 POLARITY"]["answer"][target] == (it.params["A"] == "3+1-")
        assert pr["H SAMPLER"]["distribution"]["True"] == (1.0 if truth else 0.0)
        assert pr["B1 UP-3"]["distribution"] == {"True": 0.5, "False": 0.5}  # no unit clause: silent


# --- the single-value answer format ---------------------------------------------------------------------


def test_single_value_answers_parse_and_score():
    from reasoning_heuristics.evals.scoring import ResponseView, score_response

    items, _ = _small_e1(channels=["hard"])
    it = next(x for x in items if x.params["version"] == "base").to_json()
    target = it["params"]["target"]
    truth = it["ground_truth"]["answer"]

    def score(text):
        view = ResponseView(content=text, reasoning=None, finish_reason="stop")
        return score_response(it, view)

    for text, want in [("ANSWER: True", True), ("ANSWER: false", False), (f"ANSWER: {target} = F", False),
                       ("Some reasoning.\n\nANSWER: **True**", True), ("False", False)]:
        rec = score(text)
        assert rec["category"] == "ok" and rec["parsed"] == {target: want}, text
        assert rec["channel_value"] == str(want)
        assert rec["correct"] == (str(want) == truth)
    assert score("ANSWER: I can't tell")["category"] == "declared_impossible"
    assert score("ANSWER: unsatisfiable")["category"] == "declared_impossible"
    assert "several_values" in score("ANSWER: True (not False)")["flags"]
