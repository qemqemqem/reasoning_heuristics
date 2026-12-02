"""A/H E6 (rarity dose-response): design invariants, ground truth by brute force, determinism."""

import itertools
import json
import math

import numpy as np
import pytest

from reasoning_heuristics.generators import ah_e6
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.validate.checks import run_checks


@pytest.fixture(scope="module")
def smoke():
    return ah_e6.generate("smoke", 3)


def _eval(f, w):
    """A tiny evaluator written for the test (literals, and, or)."""
    if f[0] == "lit":
        return w[f[1]] == f[2]
    parts = [_eval(g, w) for g in f[1]]
    return all(parts) if f[0] == "and" else any(parts)


def _flip(f, n, counter):
    if f[0] == "lit":
        counter[0] += 1
        return ("lit", f[1], (not f[2]) if counter[0] - 1 == n else f[2])
    return (f[0], tuple(_flip(g, n, counter) for g in f[1]))


def _lits(f):
    return [f] if f[0] == "lit" else [l for g in f[1] for l in _lits(g)]


def test_smoke_validates_and_fills_every_cell(smoke):
    items, stats = smoke
    assert sorted(it.cell for it in items) == sorted(ah_e6.cells({}))
    report = run_checks(items, ah_e6.check_set)
    assert report["failures"] == []
    assert stats["decorrelation"]["selected"] == 1 and set(stats["decorrelation"]["corr_rho_with"]) == set(ah_e6.DECORRELATE)


def test_ent_ground_truth_rho_kappa_by_brute_force(smoke):
    items, _ = smoke
    for it in items:
        if it.domain != "ENT":
            continue
        t = load_task(it.instance)
        atoms = sorted({l[1] for p in t.premises for l in _lits(p)})
        assert len(atoms) == 7
        ws = [dict(zip(atoms, bits)) for bits in itertools.product((False, True), repeat=7)]
        models = [w for w in ws if all(_eval(p, w) for p in t.premises)]
        counter = [w for w in models if not _eval(t.probe, w)]
        assert len(models) == it.ground_truth["n_models"] in (16, 32)
        assert len(counter) == it.ground_truth["countermodels"]
        assert it.params["rho"] == pytest.approx(len(counter) / len(models))
        assert it.ground_truth["follows"] == (not counter)
        # kappa: single literal-occurrence flips under which the misread premises entail C
        flips = [(i, j) for i, p in enumerate(t.premises) for j in range(len(_lits(p)))]
        hits = 0
        for i, j in flips:
            prem = [(_flip(p, j, [0]) if q == i else p) for q, p in enumerate(t.premises)]
            hits += all(_eval(t.probe, w) for w in ws if all(_eval(p, w) for p in prem))
        assert it.params["kappa"] == pytest.approx(hits / len(flips))
        # eta: index of the first counter-model in truth-table order, atoms in first mention order, true first
        order = list(dict.fromkeys(l[1] for p in t.premises for l in _lits(p)))
        eta, seen = None, 0
        for bits in itertools.product((True, False), repeat=7):
            w = dict(zip(order, bits))
            if all(_eval(p, w) for p in t.premises):
                seen += 1
                if not _eval(t.probe, w):
                    eta = seen
                    break
        assert eta == it.params["eta_first_countermodel"]


def test_rho_levels_and_conclusion_form(smoke):
    items, _ = smoke
    rho_set = [it for it in items if it.cell.startswith("ENT/")]
    assert [it.params["level"] for it in rho_set] == list(ah_e6.LEVELS)
    for it in rho_set:
        lv = it.params["level"]
        if lv in ah_e6.RHO_LEVELS:
            assert it.params["rho"] == pytest.approx(ah_e6.RHO_LEVELS[lv])
        else:
            assert 5 / 8 <= it.params["rho"] <= 7 / 8
        c = load_task(it.instance).probe
        assert c[0] == "or" and sorted(l[2] for l in c[1]) == [False, True]
    assert len({it.params["words"] for it in rho_set}) == 1
    pairs = [it for it in items if it.cell.startswith("ENT-2x2/")]
    for it in pairs:
        if it.params["kappa_cell"] == "lo":
            assert it.params["kappa"] <= ah_e6.KAPPA_LO
        else:
            assert it.params["kappa"] >= ah_e6.KAPPA_HI


def test_sat_solution_counts_by_brute_force(smoke):
    items, _ = smoke
    sat = [it for it in items if it.domain == "SAT"]
    assert len(sat) == len(ah_e6.SAT_BINS)
    bits = ((np.arange(2 ** 20)[:, None] >> np.arange(20)[None, :]) & 1).astype(bool)
    for it in sat:
        cnf = load_task(it.instance).cnf
        ok = np.ones(2 ** 20, dtype=bool)
        for c in cnf.clauses:
            sat_c = np.zeros(2 ** 20, dtype=bool)
            for l in c:
                sat_c |= bits[:, abs(l) - 1] if l > 0 else ~bits[:, abs(l) - 1]
            ok &= sat_c
        assert int(ok.sum()) == it.ground_truth["n_solutions"]
        assert it.cell == f"SAT/{ah_e6.sat_bin(int(ok.sum()))}"


def test_running_sums_match_pearson():
    rng = np.random.default_rng(0)
    base_rho, base_x = rng.random(7), rng.random((7, 4))
    sums = ah_e6.Sums()
    sums.add(base_rho, base_x)
    rho, x = rng.random((3, 5)), rng.random((3, 5, 4))
    got = sums.corr_with(rho, x)
    for c in range(3):
        for v in range(4):
            r = np.concatenate([base_rho, rho[c]])
            xv = np.concatenate([base_x[:, v], x[c, :, v]])
            assert got[c, v] == pytest.approx(abs(np.corrcoef(r, xv)[0, 1]))
    assert ah_e6.corr([1, 2, 3], [0, 0, 0]) == 0.0
    flat = ah_e6.Sums()
    assert flat.corr_with(np.array([[0.1, 0.2, 0.3]]), np.zeros((1, 3, 4))).tolist() == [[0.0] * 4]


def test_deterministic():
    a, _ = ah_e6.generate("smoke", 4, domains=["ENT-2x2", "SAT"])
    b, _ = ah_e6.generate("smoke", 4, domains=["ENT-2x2", "SAT"])
    assert [json.dumps(i.to_json(), sort_keys=True) for i in a] == [json.dumps(i.to_json(), sort_keys=True) for i in b]
    assert all(math.isfinite(it.params.get("rho", 0.0)) for it in a)
