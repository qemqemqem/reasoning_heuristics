"""A/H E3 (finite-size scaling sweep): the fast model counter, ground truth against brute force,
the design invariants, validation and determinism."""

import itertools

import numpy as np

from reasoning_heuristics.generators import ah_e3
from reasoning_heuristics.heuristics.ah_a import count_models
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.lexicon import fixed_width_names
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.validate.checks import run_checks

SMALL = {"sat_ns": [10], "sat_alphas": [3.0, 4.26, 6.0], "col_ns": [10], "col_degrees": [3.0, 4.69, 6.5]}


def brute_count(n: int, clauses) -> int:
    return sum(all(any((l > 0) == bits[abs(l) - 1] for l in c) for c in clauses)
               for bits in itertools.product((False, True), repeat=n))


def brute_colourable(g: Graph, k: int) -> bool:
    return any(all(col[g.vertices.index(u)] != col[g.vertices.index(v)] for u, v in g.edges)
               for col in itertools.product(range(k), repeat=g.n))


def test_count_models_matches_brute_force():
    rng = np.random.default_rng(0)
    for n in (4, 7, 10):
        for m in (5, 20, 45):
            cnf = S.random_ksat(n, m, 3, rng, tuple(fixed_width_names("x", n)))
            assert count_models(n, cnf.clauses) == brute_count(n, cnf.clauses)
    assert count_models(3, [(1,), (-1,)]) == 0
    assert count_models(5, []) == 32  # unused variables count twice each


def test_sample_dpll_equals_sample_m():
    rng = np.random.default_rng(1)
    for n, m in ((8, 28), (10, 42), (12, 50)):
        task = SatTask(S.random_ksat(n, m, 3, rng, tuple(fixed_width_names("x", n))))
        a = run("sat", "SAMPLE-m", task, {"m": 8})
        b = run("sat", "SAMPLE-m-DPLL", task, {"m": 8})
        assert a.trace_features == b.trace_features
        assert all(abs(a.distribution[k] - b.distribution[k]) < 1e-12 for k in a.distribution)


def test_smoke_validates_and_covers_the_grid():
    items, stats = ah_e3.generate("smoke", 3, **SMALL)
    assert sorted({it.cell for it in items}) == sorted(ah_e3.cells(SMALL))
    assert stats["attempts"] == stats["accepted"] == len(items)  # no rejection: the natural distribution
    assert run_checks(items, ah_e3.check_set)["failures"] == []


def test_ground_truth_against_brute_force():
    items, _ = ah_e3.generate("smoke", 5, per_cell=2, **SMALL)
    for it in items:
        task = load_task(it.instance)
        if it.domain == "SAT":
            s = brute_count(task.cnf.n, task.cnf.clauses)
            assert it.ground_truth["n_solutions"] == s
            assert it.ground_truth["satisfiable"] == (s > 0)
        else:
            assert it.ground_truth["colourable"] == brute_colourable(task.graph, 3)


def test_default_grid_has_equal_m_cells_at_different_alpha():
    ms = {}
    for n, a in ah_e3._grid({}, "SAT"):
        ms.setdefault(round(a * n), []).append((n, a))
    shared = {m: cells for m, cells in ms.items() if len({a for _, a in cells}) > 1}
    assert 60 in shared and len(shared[60]) == 3
    assert len(ah_e3.cells({})) == 90


def test_deterministic():
    a, _ = ah_e3.generate("smoke", 7, **SMALL)
    b, _ = ah_e3.generate("smoke", 7, **SMALL)
    assert [x.to_json() for x in a] == [x.to_json() for x in b]


def test_check_set_catches_a_wrong_size():
    items, _ = ah_e3.generate("smoke", 3, domains=["SAT"], sat_ns=[10], sat_alphas=[4.26])
    bad = items[0]
    bad.params["grid"]["alpha"] = 5.2
    assert ah_e3.check_set([bad])
