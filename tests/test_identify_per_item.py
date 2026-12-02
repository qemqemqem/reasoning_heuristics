"""The per-item strategy likelihood (docs/PER_ITEM_LIKELIHOOD.md): on each item a strategy distribution
theta ~ Dirichlet(alpha pi) over the members and q, and each of the item's samples picks its strategy from theta.

The checks: with one sample per item it is the current likelihood; alpha -> infinity is independent draws and
alpha -> 0 one strategy per item; the N = 2 closed form E[theta_h theta_h'] = alpha pi_h (alpha pi_h' + delta) /
(alpha (alpha + 1)) and a brute-force Polya-urn sum over every strategy sequence (N = 3, 4) equal the engine's
set-partition sum; the urn sampler draws from the same model; the EM recovers alpha and pi on planted pairs; and
nothing changes when the option is off."""

import itertools
import math
from pathlib import Path

import numpy as np
import pytest
from identify_helpers import plant

from reasoning_heuristics.identify.fake import Scenario, simulate, simulate_samples, urn_draw
from reasoning_heuristics.identify.likelihood import Observation, UnitModel
from reasoning_heuristics.identify.mixture import (LOG_ALPHA_MAX, LOG_ALPHA_MIN, _GeneralStepper, _PerItemStepper, em,
                                                   em_general, fit, loglik_at, set_partitions)
from reasoning_heuristics.identify.noise import CANDIDATES, NoiseModel
from reasoning_heuristics.identify.units import load_items, make_units

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def knapsack_unit():
    return make_units(load_items(ROOT / "data/items/dev/C_E2_dev_s1.jsonl.gz"))["C_E2/knapsack"]


def det_labels(um: UnitModel, k: int = 3) -> list[str]:
    return [c.members[0] for c in um.columns
            if all(um.pred(i, c.members[0]).kind == "det" for i in range(len(um.items)))][:k]


def random_state(step: _GeneralStepper, rng: np.random.Generator, log_alpha: float | None = None) -> dict[str, np.ndarray]:
    """Arbitrary parameters: weights, slip rate, kernel, and (strata q) stratum probabilities and tau."""
    st = step.init(1, None, 0.1)
    st["pi"] = rng.dirichlet(np.ones(st["pi"].shape[1]))[None]
    st["eps"] = np.array([[0.37]])
    g = st["g"].copy()
    g[g > 0] = rng.random(int((g > 0).sum())) + 0.1
    st["g"] = g / g.sum()
    if "P" in st:
        P = rng.random(st["P"].shape) * (st["P"] > 0)
        grp = step.qs.group
        for gi in set(grp.tolist()):
            P[0, grp == gi] /= max(P[0, grp == gi].sum(), 1e-300)
        st["P"] = P
        st["tau"] = np.array([0.2 if step.qs.tau_free else 0.0])
    if log_alpha is not None:
        st["log_alpha"] = np.array([log_alpha])
    return st


def paired_obs(um: UnitModel, rng: np.random.Generator, samples: int = 2, alpha: float | None = 1.0, q: float = 0.1,
               eps: float = 0.2) -> list[Observation]:
    labels = det_labels(um)
    sc = Scenario("t", "mix", dict(zip(labels, (0.5, 0.3, 0.1))), q=q, eps=eps, rho=0.4, alpha=alpha)
    return [o for s in simulate_samples(um, sc, rng, samples) for o in s]


def components(T, st, rows):
    """(rows, G + 1): each component's likelihood of each row (members' slips at the state, then q), and the
    item's weights renormalised over the available components, from the tensors directly."""
    G = T.A.shape[1]
    S = T.B0 + T.C @ st["g"][0]
    e = st["eps"][0][None, :]
    L = (1 - e) * T.A + e * S
    step = _GeneralStepper(T, np.ones((1, T.n)), None)
    Q = step.q_rows(st)[0]
    comp = np.concatenate([L, Q[:, None]], 1)[rows]
    w = np.concatenate([st["pi"][0, :G] * T.avail[rows[0]], st["pi"][0, G:]])
    return comp, w / w.sum()


# --- the likelihood ---------------------------------------------------------------------------


def test_set_partitions_are_the_bell_numbers():
    assert [len(set_partitions(n)) for n in range(1, 7)] == [1, 2, 5, 15, 52, 203]
    for n in range(1, 5):
        for p in set_partitions(n):
            assert sorted(k for b in p for k in b) == list(range(n))


@pytest.mark.parametrize("cand", ["M0", "KEQ-r"])
def test_one_sample_per_item_is_the_current_likelihood(knapsack_unit, cand):
    """With one sample per item the per-item likelihood is the current one at every alpha, and one EM step
    moves every parameter the same way."""
    noise = CANDIDATES[cand]
    um0 = UnitModel(knapsack_unit, noise=noise)
    um1 = UnitModel(knapsack_unit, noise=noise, per_item=True)
    rng = np.random.default_rng(1)
    obs = paired_obs(um0, rng, samples=1)
    T0, T1 = um0.tensors(obs), um1.tensors(obs)
    assert not T0.per_item and T1.per_item
    s0, s1 = _GeneralStepper(T0, np.ones((1, T0.n)), None), _PerItemStepper(T1, np.ones((1, T1.n)), None)
    st = random_state(s0, rng)
    ll0 = s0.loglik(st)[0]
    for la in (-5.0, 0.0, 3.0, 12.0):
        st1 = dict(st, log_alpha=np.array([la]))
        assert s1.loglik(st1)[0] == pytest.approx(ll0, rel=1e-12, abs=1e-9)
    n0, _ = s0(st)
    n1, _ = s1(dict(st, log_alpha=np.array([0.0])))
    for k in n0:
        assert np.allclose(n0[k], n1[k], rtol=1e-10, atol=1e-13), k
    assert n1["log_alpha"][0] == 0.0  # no item with two samples: alpha is not moved


def test_one_sample_fit_equals_the_current_fit_and_says_alpha_is_not_identified(knapsack_unit):
    noise = CANDIDATES["KEQ-r"]
    rng = np.random.default_rng(2)
    um0, um1 = UnitModel(knapsack_unit, noise=noise), UnitModel(knapsack_unit, noise=noise, per_item=True)
    obs = paired_obs(um0, rng, samples=1)
    a = fit(um0.tensors(obs), n_boot=0)
    b = fit(um1.tensors(obs), n_boot=0)
    assert np.abs(a.pi - b.pi).max() < 1e-7 and abs(a.eps - b.eps) < 1e-7 and b.loglik == pytest.approx(a.loglik, abs=1e-6)
    info = b.extra["per_item"]
    assert info["identified"] is False and info["items_by_samples"] == {"1": len(knapsack_unit.items)}
    assert info["alpha"] is None


@pytest.mark.parametrize("cand", ["M0", "KEQ-r"])
def test_alpha_to_infinity_is_independent_draws(knapsack_unit, cand):
    noise = CANDIDATES[cand]
    um0 = UnitModel(knapsack_unit, noise=noise)
    um1 = UnitModel(knapsack_unit, noise=noise, per_item=True)
    rng = np.random.default_rng(3)
    obs = paired_obs(um0, rng, samples=3, alpha=0.5)
    T0, T1 = um0.tensors(obs), um1.tensors(obs)
    s0 = _GeneralStepper(T0, np.ones((1, T0.n)), None)
    s1 = _PerItemStepper(T1, np.ones((1, T1.n)), None)
    st = random_state(s0, rng)
    ll0 = s0.loglik(st)[0]
    assert s1.loglik(dict(st, log_alpha=np.array([math.log(1e14)])))[0] == pytest.approx(ll0, rel=1e-10)
    # and the gap closes as alpha grows
    gaps = [abs(s1.loglik(dict(st, log_alpha=np.array([math.log(a)])))[0] - ll0) for a in (1e2, 1e4, 1e6)]
    assert gaps[0] > gaps[1] > gaps[2]
    # a fit with alpha fixed at infinity is the independent fit
    a = em(T0)
    b = em(T1, fix_alpha=1e14)
    assert np.abs(a.pi - b.pi).max() < 1e-5 and abs(a.loglik[0] - b.loglik[0]) < 1e-5


def test_alpha_to_zero_is_one_strategy_per_item(knapsack_unit):
    noise = CANDIDATES["KEQ-r"]
    um = UnitModel(knapsack_unit, noise=noise, per_item=True)
    rng = np.random.default_rng(4)
    obs = paired_obs(um, rng, samples=2, alpha=0.5)
    T = um.tensors(obs)
    s1 = _PerItemStepper(T, np.ones((1, T.n)), None)
    st = random_state(s1, rng, log_alpha=math.log(1e-30))
    want = 0.0
    for i in np.unique(T.item):
        rows = np.where(T.item == i)[0]
        comp, w = components(T, st, rows)
        want += math.log((w * comp.prod(0)).sum()) + T.log_scale[rows].sum()
    assert s1.loglik(st)[0] == pytest.approx(want, rel=1e-9)


def test_two_samples_closed_form_matches_the_urn_sum(knapsack_unit):
    """P(y1, y2 | x) = sum_h,h' E[theta_h theta_h'] P(y1 | h) P(y2 | h'), with
    E[theta_h theta_h'] = alpha pi_h (alpha pi_h' + delta_hh') / (alpha (alpha + 1))."""
    um = UnitModel(knapsack_unit, noise=CANDIDATES["KEQ-r"], per_item=True)
    rng = np.random.default_rng(5)
    obs = paired_obs(um, rng, samples=2, alpha=0.5)
    T = um.tensors(obs)
    s1 = _PerItemStepper(T, np.ones((1, T.n)), None)
    for alpha in (0.05, 1.0, 7.0, 300.0):
        st = random_state(s1, rng, log_alpha=math.log(alpha))
        want = 0.0
        for i in np.unique(T.item):
            rows = np.where(T.item == i)[0]
            comp, w = components(T, st, rows)
            E = alpha * w[:, None] * (alpha * w[None, :] + np.eye(len(w))) / (alpha * (alpha + 1))
            want += math.log(comp[0] @ E @ comp[1]) + T.log_scale[rows].sum()
        assert s1.loglik(st)[0] == pytest.approx(want, rel=1e-10)


@pytest.mark.parametrize("n", [3, 4])
def test_set_partition_sum_equals_the_sequential_polya_urn(n):
    """Brute force over every strategy sequence z_1..z_n with P(z_k = h | z_<k) = (alpha pi_h + n_h) / (alpha + k - 1),
    on a toy problem, against the stepper's set-partition sum (through `loglik_at` on hand-made tensors)."""
    from reasoning_heuristics.identify.likelihood import Tensors

    rng = np.random.default_rng(6 + n)
    G = 3
    A = rng.random((n, G))
    T = Tensors(A=A, B0=np.zeros((n, G)), C=np.zeros((n, G, 7)), Q=rng.random(n), avail=np.ones((n, G), dtype=bool),
                slips=np.zeros(G, dtype=bool), log_scale=np.zeros(n), item=np.zeros(n, dtype=np.int64),
                cluster=np.zeros(n, dtype=np.int64), labels=list("abc"), per_item=True)
    pi = rng.dirichlet(np.ones(G + 1))
    comp = np.concatenate([A, T.Q[:, None]], 1)
    for alpha in (0.2, 2.0, 40.0):
        total = 0.0
        for z in itertools.product(range(G + 1), repeat=n):
            p, counts = 1.0, np.zeros(G + 1)
            for k, h in enumerate(z):
                p *= (alpha * pi[h] + counts[h]) / (alpha + k)
                counts[h] += 1
            total += p * np.prod([comp[k, h] for k, h in enumerate(z)])
        st = {"pi": pi[None], "eps": np.zeros((1, 1)), "g": np.zeros((1, 7)), "rho": np.array([0.3]),
              "log_alpha": np.array([math.log(alpha)])}
        assert loglik_at(T, st) == pytest.approx(math.log(total), rel=1e-12)


# --- the sampler ------------------------------------------------------------------------------


def test_urn_draw_matches_the_two_sample_closed_form():
    """P(z1 = h, z2 = h') = E[theta_h theta_h'] under Dirichlet(alpha pi); None is independent draws."""
    rng = np.random.default_rng(7)
    pi = np.array([0.5, 0.3, 0.2])
    n = 40000
    for alpha in (0.5, 4.0, None):
        draws = np.array([urn_draw(pi, alpha, 2, rng) for _ in range(n)])
        emp = np.zeros((3, 3))
        np.add.at(emp, (draws[:, 0], draws[:, 1]), 1.0 / n)
        if alpha is None:
            want = np.outer(pi, pi)
        else:
            want = alpha * pi[:, None] * (alpha * pi[None, :] + np.eye(3)) / (alpha * (alpha + 1))
        assert np.abs(emp - want).max() < 0.012


def test_simulate_is_unchanged_and_simulate_samples_pairs_items(knapsack_unit):
    """`simulate` draws the same answers as before the per-item sampler was added (its random stream is untouched),
    and `simulate_samples` gives every item one row per sample; with alpha small the two samples share a member."""
    um = UnitModel(knapsack_unit)
    labels = det_labels(um)
    sc = Scenario("t", "mix", dict(zip(labels, (0.6, 0.3, 0.1))), eps=0.1, rho=0.3)
    a = [o.key for o in simulate(um, sc, np.random.default_rng(8))]
    b = [o.key for o in plant_like_simulate(um, sc, np.random.default_rng(8))]
    assert a == b
    sc0 = Scenario("t", "mix", dict(zip(labels, (0.5, 0.5))), eps=0.0, alpha=1e-6)
    s = simulate_samples(um, sc0, np.random.default_rng(9), samples=2)
    assert [o.item for o in s[0]] == [o.item for o in s[1]] == list(range(len(um.items)))
    differ = [i for i in range(len(um.items)) if um.pred(i, labels[0]).key != um.pred(i, labels[1]).key]
    assert differ and all(s[0][i].key == s[1][i].key for i in differ)


def plant_like_simulate(um, sc, rng):
    """`simulate`'s mix path written out as it was before the answer draw moved into a helper."""
    out = []
    for i in range(len(um.items)):
        w = sc.weights
        avail = [l for l in w if um.pred(i, l).available and w[l] > 0]
        probs = np.array([w[l] for l in avail] + [sc.q], dtype=float)
        j = int(rng.choice(len(probs), p=probs / probs.sum()))
        label = None if j == len(avail) else avail[j]
        out.append(Observation(i, um.sample_q(i, rng) if label is None else um.sample(i, label, sc.eps, sc.rho, rng)))
    return out


# --- the fit ----------------------------------------------------------------------------------


def stacked_tensors(um, gen, sc, rng, copies: int):
    """Tensors of `copies` independent two-sample data sets on the unit's items, each copy its own items and
    clusters (the dev unit has 75 items; four copies are pilot-sized)."""
    obs, copy_of = [], []
    for c in range(copies):
        for s in simulate_samples(gen, sc, rng, 2):
            obs += s
            copy_of += [c] * len(s)
    T = um.tensors(obs)
    copy_of = np.array(copy_of)
    T.item = T.item + len(um.items) * copy_of
    T.cluster = T.cluster + (int(T.cluster.max()) + 1) * copy_of
    return T


@pytest.mark.parametrize("alpha", [0.3, 30.0])
def test_alpha_and_weights_are_recovered_on_planted_pairs(knapsack_unit, alpha):
    """Two samples per item on 300 items: alpha's same-strategy share 1 / (1 + alpha) and the weights come back."""
    gen = UnitModel(knapsack_unit)
    um = UnitModel(knapsack_unit, noise=CANDIDATES["KEQ-r"], per_item=True)
    labels = det_labels(gen)
    sc = Scenario("t", "mix", dict(zip(labels, (0.6, 0.3, 0.1))), eps=0.1, rho=0.3, alpha=alpha)
    r = em(stacked_tensors(um, gen, sc, np.random.default_rng(10), 4))
    lam = 1 / (1 + math.exp(r.state["log_alpha"][0]))
    assert abs(lam - 1 / (1 + alpha)) < 0.1
    pi = dict(zip([c.name for c in um.columns], r.pi[0]))
    col = {m: c.name for c in um.columns for m in c.members}
    for lbl, w in zip(labels, (0.6, 0.3, 0.1)):
        assert abs(pi[col[lbl]] - w) < 0.06


def test_per_item_fit_reports_alpha_with_a_bootstrap_interval(knapsack_unit):
    um = UnitModel(knapsack_unit, noise=CANDIDATES["KEQ-r"], per_item=True)
    rng = np.random.default_rng(11)
    obs = paired_obs(um, rng, samples=2, alpha=0.5)
    res = fit(um.tensors(obs), n_boot=20, rng=rng)
    info = res.extra["per_item"]
    assert info["identified"] is True and info["items_by_samples"] == {"2": len(knapsack_unit.items)}
    lo, hi = info["log_alpha_ci"]
    assert LOG_ALPHA_MIN <= lo <= info["log_alpha"] <= hi <= LOG_ALPHA_MAX
    assert info["same_strategy_ci"][0] <= info["same_strategy"] <= info["same_strategy_ci"][1]
    assert "log_alpha" in res.extra["state"]


def test_alpha_at_the_bounds(knapsack_unit):
    """Pairs that always share a member push alpha to its lower bound; independent pairs (alpha = infinity) give a
    small same-strategy share, with the interval reaching alpha's upper bound."""
    um = UnitModel(knapsack_unit, noise=CANDIDATES["KEQ-r"], per_item=True)
    gen = UnitModel(knapsack_unit)
    labels = det_labels(gen)
    rng = np.random.default_rng(12)
    sticky = Scenario("t", "mix", dict(zip(labels, (0.5, 0.5))), eps=0.0, alpha=1e-9)
    r = em(stacked_tensors(um, gen, sticky, rng, 2))
    assert r.state["log_alpha"][0] < math.log(0.05)
    indep = Scenario("t", "mix", dict(zip(labels, (0.5, 0.5))), eps=0.0, alpha=None)
    res = fit(stacked_tensors(um, gen, indep, rng, 4), n_boot=30, rng=rng)
    info = res.extra["per_item"]
    assert info["same_strategy"] < 0.12 and info["log_alpha_ci"][1] == pytest.approx(LOG_ALPHA_MAX)


def test_options_fail_loudly(knapsack_unit):
    um0 = UnitModel(knapsack_unit)
    obs = plant(um0, dict(zip(det_labels(um0), (0.6, 0.4))), eps=0.1, rho=0.3, rng=np.random.default_rng(13))
    with pytest.raises(ValueError, match="per-item"):
        em(um0.tensors(obs), fix_alpha=1.0)
    um1 = UnitModel(knapsack_unit, per_item=True)
    with pytest.raises(ValueError, match="fix_rho"):
        em(um1.tensors(obs), fix_rho=0.3)
    sc = Scenario("t", "mix", {det_labels(um0)[0]: 1.0}, clustered=True, alpha=1.0)
    with pytest.raises(NotImplementedError):
        simulate_samples(um0, sc, np.random.default_rng(0), 2)


def test_off_by_default_nothing_changes(knapsack_unit):
    """Without the option the tensors carry per_item False, the default model still takes the default EM, and a
    per-item unit model of the default noise model takes the general EM."""
    um = UnitModel(knapsack_unit)
    assert um.per_item is False
    obs = plant(um, dict(zip(det_labels(um), (0.6, 0.4))), eps=0.1, rho=0.3, rng=np.random.default_rng(14), reps=2)
    T = um.tensors(obs)
    assert T.per_item is False and T.subset(np.arange(5)).per_item is False
    assert em(T).state is None  # the default EM
    T1 = UnitModel(knapsack_unit, per_item=True).tensors(obs)
    assert T1.subset(np.arange(5)).per_item is True
    assert em(T1).state is not None and NoiseModel().is_default
    assert em_general(T1).state["log_alpha"].shape == (1,)


# --- the recovery harness -----------------------------------------------------------------------


def test_per_item_recovery_cli_end_to_end(tmp_path, capsys):
    """`recovery per-item` plants the triple with repeated samples at each alpha, fits per item and independently,
    and summarises the weights' gates and alpha's; the table renders."""
    from reasoning_heuristics.identify.recovery import main

    out = tmp_path / "pi.json"
    rc = main(["per-item", "--items", str(ROOT / "data/items/dev/C_E2_dev_s1.jsonl.gz"), "--units", "C_E2/knapsack",
               "--alphas", "0.5,inf", "--null-q", "--reps", "2", "--chunk", "1", "--boot", "6", "--noise", "KEQ-r",
               "--independent", "--bca", "--workers", "1", "--out", str(out)])
    assert rc == 0
    import json

    doc = json.loads(out.read_text())
    sc = doc["units"]["C_E2/knapsack"]["scenarios"]
    assert set(sc) == {"mix alpha=0.5", "mix alpha=inf", "null_q"}
    assert sc["mix alpha=0.5"]["replicates"] == 2 and sc["mix alpha=0.5"]["same_strategy"]["truth_same_strategy"] == pytest.approx(2 / 3)
    assert sc["mix alpha=inf"]["same_strategy"]["truth_same_strategy"] == 0.0
    assert "independent" in sc["mix alpha=0.5"] and "note" in sc["null_q"]["same_strategy"]
    main(["per-item-table", str(out)])
    assert "mix alpha=0.5" in capsys.readouterr().out


def test_point_estimate_keeps_the_best_alpha_start(knapsack_unit):
    """The per-item point estimate starts log alpha at each of ALPHA_STARTS and keeps the best: its likelihood is at
    least that of any one start."""
    from reasoning_heuristics.identify.mixture import ALPHA_STARTS

    um = UnitModel(knapsack_unit, noise=CANDIDATES["KEQ-r"], per_item=True)
    T = um.tensors(paired_obs(um, np.random.default_rng(15), samples=2, alpha=2.0))
    best = em(T).loglik[0]
    for u in ALPHA_STARTS + (-6.0, 2.0):
        assert best >= em_general(T, init={"log_alpha": np.array([u])}).loglik[0] - 1e-6


def test_per_item_doc_tables_match_the_committed_results():
    """docs/PER_ITEM_LIKELIHOOD.md's tables are what analysis/per_item_eval.py makes from analysis/out/per_item/."""
    import subprocess
    import sys

    r = subprocess.run([sys.executable, str(ROOT / "analysis" / "per_item_eval.py"), "tables", "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
