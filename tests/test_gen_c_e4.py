"""C E4 (threshold knees and item-level co-failure): designed invariants, ground truth against brute
force, the new witness-channel members, the colouring counters, and determinism."""

import itertools
import json

import numpy as np
import pytest

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import c_e4
from reasoning_heuristics.generators import c_util as U
from reasoning_heuristics.generators.common import rule_assignment, rule_colouring
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.validate import independent_c as IC
from reasoning_heuristics.validate.checks import check_leakage, run_checks
from reasoning_heuristics.validate.independent import _count_partitions, _graph

SMALL = dict(sat_ns=[12], alphas=[2.5, 4.0], col_ns=[10], degrees=[3.0, 4.0])


@pytest.fixture(scope="module")
def small_set():
    return c_e4.generate("smoke", 3, **SMALL)


def brute_partitions(g, k):
    """Distinct partitions of V into at most k independent sets, from all k^n colourings."""
    seen = set()
    for cols in itertools.product(range(k), repeat=g.n):
        col = dict(zip(g.vertices, cols))
        if G.is_proper(g, col):
            seen.add(frozenset(frozenset(v for v in g.vertices if col[v] == c) for c in set(cols)))
    return len(seen)


def test_cells_and_pairs(small_set):
    items, stats = small_set
    assert {it.cell for it in items} == set(c_e4.cells(SMALL))
    assert len(c_e4.cells({})) == 2 * (16 + 12)  # the doc's grid: (2 n x 8 alpha) SAT + (2 n x 6 c) colouring, two sides
    by_set = {}
    for it in items:
        by_set.setdefault(it.set_id, []).append(it)
    assert all(len(v) == 2 and c_e4.check_set(v) == [] for v in by_set.values())


def test_validates_with_lineage_and_no_leakage(small_set):
    items, _ = small_set
    assert run_checks(items, c_e4.check_set)["failures"] == []
    test_items, _ = c_e4.generate("test", 3, per_cell=1, **SMALL)
    assert check_leakage(items + test_items) == []


def test_ground_truth_against_brute_force(small_set):
    items, _ = small_set
    for it in items:
        task = load_task(it.instance)
        if task.domain == "sat":
            assert it.ground_truth["n_solutions"] == S.brute_force_count(task.cnf) > 0
        else:
            assert it.ground_truth["n_partitions_at_most_k"] == brute_partitions(task.graph, 3) > 0
            assert it.ground_truth["colourable"]


def test_pairs_balance_and_match(small_set):
    items, _ = small_set
    for it in items:
        task = load_task(it.instance)
        part = "SAT" if task.domain == "sat" else "COL"
        ok = it.params["member_success"][c_e4.BALANCE[part]]
        assert ok == (1.0 if it.params["side"].endswith("-OK") else 0.0)
        if part == "SAT":
            assert (run("sat", "UC", task).answer != "UNSAT") == (ok == 1.0)
        else:
            assert (run("coloring", "DSATUR", task, {"k": 3}).answer != "IMPOSSIBLE") == (ok == 1.0)


def test_member_success_of_monte_carlo_members_counts_only_valid_answers(small_set):
    items, _ = small_set
    for it in items:
        task = load_task(it.instance)
        for label in ("RO-GREEDY (C3)", "RO-FF-3 (C3)"):
            rec = it.predictions.get(label)
            if rec is None:
                continue
            for key, p in rec["distribution"].items():
                if key in ("UNSAT", "IMPOSSIBLE", "_other"):
                    continue
                if task.domain == "sat":
                    assert rule_assignment(task, key), key
                else:
                    assert rule_colouring(task, key, colours=3), key


def test_determinism():
    a, _ = c_e4.generate("smoke", 9, parts=["SAT"], sat_ns=[12], alphas=[3.0])
    b, _ = c_e4.generate("smoke", 9, parts=["SAT"], sat_ns=[12], alphas=[3.0])
    assert [json.dumps(x.to_json(), sort_keys=True) for x in a] == [json.dumps(x.to_json(), sort_keys=True) for x in b]


# --- new members ----------------------------------------------------------------------------------------


def _random_cnf(rng, n, m):
    return S.random_ksat(n, m, 3, rng, tuple(f"x{10 + i}" for i in range(n)))


def _uc_infeas_reference(cnf):
    """C §1.3 UC-DET with -INFEAS, written from the pseudocode: unit clause first in clause order,
    else the first unassigned variable in first-mention order set T; never stops early."""
    vals = {}
    mention = [abs(l) for c in cnf.clauses for l in c]
    order = list(dict.fromkeys(mention)) + [v for v in range(1, cnf.n + 1) if v not in mention]
    while len(vals) < cnf.n:
        unit = None
        for c in cnf.clauses:
            if any(vals.get(abs(l)) == (l > 0) for l in c):
                continue
            free = [l for l in c if abs(l) not in vals]
            if len(free) == 1:
                unit = free[0]
                break
        if unit is not None:
            vals[abs(unit)] = unit > 0
        else:
            vals[next(v for v in order if v not in vals)] = True
    return {cnf.var_names[v - 1]: b for v, b in vals.items()}


@pytest.mark.parametrize("seed", range(20))
def test_uc_det_infeas_matches_reference_and_uc(seed):
    rng = np.random.default_rng(seed)
    cnf = _random_cnf(rng, 10, int(rng.integers(20, 50)))
    task = SatTask(cnf)
    got = run("sat", "UC-DET-INFEAS", task)
    assert got.answer == _uc_infeas_reference(cnf)
    abort = run("sat", "UC", task)
    if abort.answer != "UNSAT":
        assert got.answer == abort.answer and "dead_end" not in got.trace_features
    else:
        assert "dead_end" in got.trace_features and got.trace_features["falsified"]


def test_walk_and_noisy_witness_members():
    rng = np.random.default_rng(1)
    cnf = _random_cnf(rng, 12, 40)
    while S.solve(cnf) is None:
        cnf = _random_cnf(rng, 12, 40)
    task = SatTask(cnf)
    w = run("sat", "WALK-WITNESS", task)
    rate = run("sat", "WALK", task).trace_features["success_rate"]
    assert w.distribution.get("_exact", 0) == rate and abs(sum(w.distribution.values()) - 1) < 1e-12
    q = run("sat", "NOISY-EXACT-WITNESS", task, {"p": 0.01}).distribution
    assert q["_exact"] == pytest.approx(0.99 ** cnf.m) and q["_other"] == pytest.approx(1 - 0.99 ** cnf.m)


# --- counters -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(25))
def test_partition_counts_routes_agree_with_brute_force(seed, monkeypatch):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(4, 9))
    g = G.random_gnm(CC.labels_for(n, "v", rng), int(rng.integers(0, n * (n - 1) // 2 + 1)), rng)
    want = brute_partitions(g, 3)
    assert sum(U.partition_counts(g, 3).values()) == want  # enumeration route
    monkeypatch.setattr(U, "ENUM_LIMIT", -1)  # force the variable-elimination route
    assert sum(U.partition_counts(g, 3).values()) == want
    v, e = _graph(ColouringTask(g, 3).to_json())
    assert IC.count_partitions_at_most(v, e, 3) == _count_partitions(v, e, 3) == want


def test_large_count_uses_elimination_and_validator_agrees():
    rng = np.random.default_rng(4)
    g = G.random_gnm(CC.labels_for(40, "v", rng), 60, rng)
    counts = U.partition_counts(g, 3)
    total = sum(counts.values())
    assert total > U.ENUM_LIMIT
    assert IC.recount_partitions(ColouringTask(g, 3).to_json(), total) == total
    assert U.labelled_colourings(counts, 3) == U.ve_colourings(g, 3)


@pytest.mark.parametrize("seed", range(4))
def test_fast_sampler_and_uc_filter_match_the_zoo(seed):
    rng = np.random.default_rng(seed)
    for _ in range(60):
        n = int(rng.choice([8, 12, 25])); alpha = float(rng.choice([2.0, 3.0, 4.26, 5.0]))
        cnf = U.labelled_3sat(rng, n, alpha)
        assert cnf.m == round(alpha * n) and all(len({abs(l) for l in c}) == 3 for c in cnf.clauses)
        names = [cnf.var_names[v - 1] for v in cnf.mention_order()]
        assert names == sorted(names, key=G.label_key)  # labels ascend along first mention
        assert U.uc_det_succeeds(cnf) == (run("sat", "UC", SatTask(cnf)).answer != "UNSAT")


@pytest.mark.parametrize("seed", range(10))
def test_model_counter_against_brute_force_and_the_validator(seed):
    from reasoning_heuristics.validate.independent import _count_models

    rng = np.random.default_rng(100 + seed)
    for _ in range(20):
        n = int(rng.integers(1, 13))
        m = int(rng.integers(0, 5 * n + 1))
        width = int(rng.integers(1, 4))
        clauses = []
        for _ in range(m):
            vs = rng.choice(np.arange(1, n + 1), size=min(width, n), replace=False)
            clauses.append(tuple(int(v) * (1 if rng.random() < 0.5 else -1) for v in vs))
        cnf = S.CNF(tuple(f"x{10 + i}" for i in range(n)), tuple(clauses))
        assert U.count_models(cnf) == S.brute_force_count(cnf)
    cnf = U.labelled_3sat(rng, 30, 2.0)
    assert U.count_models(cnf) == _count_models(cnf.n, [list(c) for c in cnf.clauses])
