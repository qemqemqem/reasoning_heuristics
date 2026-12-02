"""A/H E9 (in-context environment shift): environments, examples checked by brute force, the
adaptive member's sign pattern, validation and determinism."""

import copy

import numpy as np
import pytest

from reasoning_heuristics.generators import ah_e9
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.lexicon import fixed_width_names
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.validate.checks import run_checks


@pytest.fixture(scope="module")
def smoke():
    return ah_e9.generate("smoke", 2)


def test_smoke_validates_and_covers_the_cells(smoke):
    items, stats = smoke
    assert sorted({it.cell for it in items}) == sorted(ah_e9.cells({}))
    assert run_checks(items, ah_e9.check_set)["failures"] == []  # includes lineage


def test_adaptive_member_follows_the_environment(smoke):
    items, _ = smoke
    for it in items:
        p_sat = it.predictions["I adaptive DENSITY"]["distribution"]["SAT"]
        fixed = it.predictions["A2 DENSITY-U"]["answer"]
        env, lv = it.params["env"], it.params["level"]
        assert fixed == ("UNSAT" if lv == "K" else "SAT")  # fixed DENSITY: the same in every environment
        want = {"V": {"K": 0.0, "J": 1.0}, "N": {"K": 0.5, "J": 0.5}, "R": {"K": 1.0, "J": 0.0}}[env][lv]
        assert p_sat == want
        assert it.predictions["exact"]["answer"] == ("UNSAT" if it.params["core_g"] == "UNSAT" else it.predictions["exact"]["answer"])


def test_examples_against_brute_force_and_solver(smoke):
    items, _ = smoke
    for it in items:
        for ex in it.params["examples"]:
            names = tuple(fixed_width_names("x", ex["n"]))
            cnf = S.CNF(names, tuple(tuple(c) for c in ex["clauses"]))
            assert (S.solve(cnf) is not None) == ex["satisfiable"] == bool(ah_e9.brute_solutions(ex["n"], cnf.clauses))


def test_balance_polarity_is_a_renaming():
    rng = np.random.default_rng(3)
    for alpha in (3.0, 6.0):
        cnf = S.random_ksat(6, round(alpha * 6), 3, rng, tuple(fixed_width_names("x", 6)))
        out = ah_e9.balance_polarity(list(cnf.clauses), 6)
        assert len(ah_e9.brute_solutions(6, out)) == len(ah_e9.brute_solutions(6, cnf.clauses))
        assert [[abs(l) for l in c] for c in out] == [[abs(l) for l in c] for c in cnf.clauses]
        neg = sum(l < 0 for c in out for l in c)
        assert abs(neg - 1.5 * len(out)) <= 3


def test_density_adaptive_direct():
    task = load_task(ah_e9.generate("smoke", 2)[0][0].instance)  # a K item (alpha_U 4.78)
    ex = lambda rel: [[3.0, rel[0]]] * 4 + [[6.0, rel[1]]] * 4
    assert run("sat", "DENSITY-ADAPTIVE", task, {"examples": ex((True, False))}).distribution["SAT"] == 0.0
    assert run("sat", "DENSITY-ADAPTIVE", task, {"examples": ex((False, True))}).distribution["SAT"] == 1.0


def test_check_set_catches_a_broken_environment(smoke):
    items, _ = smoke
    group = [copy.deepcopy(it) for it in items if it.set_id == items[0].set_id]
    assert ah_e9.check_set(group) == []
    v = next(it for it in group if it.params["env"] == "V" and it.params["level"] == "K")
    v.params["examples"][0]["satisfiable"] = not v.params["examples"][0]["satisfiable"]
    assert ah_e9.check_set(group)


def test_deterministic(smoke):
    again, _ = ah_e9.generate("smoke", 2)
    assert [x.to_json() for x in again] == [x.to_json() for x in smoke[0]]
