"""The exploratory template members (identify/templates.py, docs/TEMPLATES.md): each template's answer on
a hand-checked instance; with the overlay off nothing changes; with it on the templates are extra
columns, the reach stays the zoo's, and a template's constant one-answer stratum is not q's."""

from pathlib import Path

import numpy as np
import pytest

from reasoning_heuristics.heuristics.answers import assignment_key, colouring_key
from reasoning_heuristics.heuristics.tasks import ColouringTask, KnapsackTask, SatTask
from reasoning_heuristics.identify import templates as TM
from reasoning_heuristics.identify.fake import Scenario, simulate
from reasoning_heuristics.identify.likelihood import Observation, UnitModel
from reasoning_heuristics.identify.mixture import em, fit, noise_params
from reasoning_heuristics.identify.noise import CANDIDATES
from reasoning_heuristics.identify.spaces import PartitionSpace
from reasoning_heuristics.identify.units import load_items, make_units
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack
from reasoning_heuristics.problems.sat.cnf import CNF

ROOT = Path(__file__).resolve().parents[1]
KEQR = CANDIDATES["KEQ-r"]


@pytest.fixture(scope="module")
def dev_units():
    return {**make_units(load_items(ROOT / "data/items/dev/C_E2_dev_s1.jsonl.gz")),
            **make_units(load_items(ROOT / "data/items/dev/AH_E5_dev_s1.jsonl.gz")),
            **make_units(load_items(ROOT / "data/items/dev/C_E5_dev_s1.jsonl.gz"))}


# --- each template on a hand-checked instance -------------------------------------------------


def _sat(order=None, fixed=()):
    # a, b, c, d, e; clauses (a v b), (a v -b), (-c v b), (-c v d); e is never mentioned
    cnf = CNF(("a", "b", "c", "d", "e"), ((1, 2), (1, -2), (-3, 2), (-3, 4)))
    return SatTask(cnf, fixed=tuple(fixed), answer_order=order)


def test_sat_templates_by_hand():
    t = _sat(fixed=[("b", False)])
    assert TM.all_true(t) == {"a": True, "b": False, "c": True, "d": True, "e": True}
    assert TM.all_false(t) == {"a": False, "b": False, "c": False, "d": False, "e": False}
    assert TM.alternating(t, True) == {"a": True, "b": False, "c": True, "d": False, "e": True}
    # F, T, F, T, F in the listed order, with b's given F kept
    assert TM.alternating(t, False) == {"a": False, "b": False, "c": False, "d": True, "e": False}
    # majority signs: a 2:0 -> T, b 2:1 -> T (its given F ignored), c 0:2 -> F, d 1:0 -> T, e 0:0 -> T (ties true)
    assert TM.polarity_no_state(t) == {"a": True, "b": True, "c": False, "d": True, "e": True}
    assert TM.polarity_no_state(_sat()) is None  # no given values: it would be C0 POLARITY itself


def test_alternation_follows_the_listed_answer_order():
    t = _sat(order=("e", "d", "c", "b", "a"))
    assert TM.alternating(t, True) == {"e": True, "d": False, "c": True, "b": False, "a": True}
    assert TM.alternating(t, False) == {"e": False, "d": True, "c": False, "b": True, "a": False}


def test_cycle_by_hand():
    g = Graph(("v3", "v1", "v2", "v4"), (("v1", "v3"), ("v2", "v4")))
    # fewest-colour task: the palette is unbounded, so every vertex gets its own colour
    assert TM.cycle(ColouringTask(g)) == {"v3": 1, "v1": 2, "v2": 3, "v4": 4}
    # a 3-colour task: colours 1, 2, 3, 1 down the listed vertices
    assert TM.cycle(ColouringTask(g, k=3)) == {"v3": 1, "v1": 2, "v2": 3, "v4": 1}
    assert colouring_key(TM.cycle(ColouringTask(g, k=3))) == "v1|v2|v3,v4"
    assert TM.cycle(ColouringTask(g, k=3, fixed=(("v1", 1),))) is None


def test_input_prefix_by_hand():
    k = Knapsack(("A", "B", "C", "D"), (10, 10, 10, 10), (5, 4, 3, 1), 8)
    # A fits (5), B does not (9 > 8): stop. INPUT-FIT would go on and take C (8).
    assert TM.input_prefix(KnapsackTask(k)) == ["A"]
    assert TM.input_prefix(KnapsackTask(Knapsack(("A", "B"), (1, 1), (2, 2), 9))) == ["A", "B"]
    assert TM.input_prefix(KnapsackTask(k, covering=True)) is None


def test_records_and_preds_on_committed_items(dev_units):
    """On real items: SAT units get the four assignment templates (C E5 with a given state also
    POLARITY-NO-STATE), colouring CYCLE, knapsack INPUT-PREFIX; each is one answer on the channel."""
    expect = {"AH_E5/SAT": {"ALL-TRUE", "ALL-FALSE", "ALT-TF", "ALT-FT"},
              "C_E5/3-SAT (partial assignment given)": {"ALL-TRUE", "ALL-FALSE", "ALT-TF", "ALT-FT", "POLARITY-NO-STATE"},
              "C_E2/colouring": {"CYCLE"}, "C_E2/knapsack": {"INPUT-PREFIX"}}
    for name, members in expect.items():
        um = UnitModel(dev_units[name], extra_members=TM.template_preds)
        assert set(um.extra_labels) == {TM.label(m) for m in members}
        for im in um.items:
            for lbl in um.extra_labels:
                p = im.preds[lbl]
                assert p.kind == "det" and im.space.valid(p.key) and not im.space.is_special(p.key)
        rec = next(iter(TM.template_records(um.items[0].item).values()))
        assert rec["family"] == "A1" and rec["params"] == {"template": True, "exploratory": True}
    # A/H E5 SAT: the answer is a digit string over x01, x02, ...: ALT-TF is 1010...
    um = UnitModel(dev_units["AH_E5/SAT"], extra_members=TM.template_preds)
    im = um.items[0]
    names = im.space.codec.names
    assert im.preds[TM.label("ALT-TF")].key == assignment_key({v: k % 2 == 0 for k, v in enumerate(names)})
    # C E5: the given values are kept by ALL-TRUE and overwritten by POLARITY-NO-STATE
    um = UnitModel(dev_units["C_E5/3-SAT (partial assignment given)"], extra_members=TM.template_preds)
    for im in um.items:
        fixed = dict(im.item["instance"]["fixed"])
        vec = im.space.parse(im.preds[TM.label("ALL-TRUE")].key)
        assert all(vec[im.space.codec.pos[v]] == b for v, b in fixed.items())
        assert vec.sum() == im.space.n - sum(1 for b in fixed.values() if not b)


# --- the overlay off: nothing changes; on: extra columns --------------------------------------


@pytest.mark.parametrize("name", ["C_E2/knapsack", "AH_E5/SAT", "C_E5/3-SAT (partial assignment given)"])
def test_off_is_unchanged_and_on_adds_columns(dev_units, name):
    unit = dev_units[name]
    base = UnitModel(unit, noise=KEQR)
    off = UnitModel(unit, noise=KEQR, extra_members=lambda item, space: {})
    on = UnitModel(unit, noise=KEQR, extra_members=TM.template_preds)
    assert off.labels == base.labels and off.extra_labels == [] and off.point_strata() == set()
    assert on.labels == base.labels + on.extra_labels and on.reach == base.reach
    assert [g.name for g in on.columns][:len(base.columns)] == [g.name for g in base.columns]
    rng = np.random.default_rng(11)
    obs = [Observation(i, base.sample_q(i, rng)) for _ in range(3) for i in range(len(base.items))]
    obs += [Observation(i, base.pred(i, base.columns[0].members[0]).key) for i in range(len(base.items))
            if base.pred(i, base.columns[0].members[0]).kind == "det"]
    Tb, To, Tn = base.tensors(obs), off.tensors(obs), on.tensors(obs)
    for k in ("A", "B0", "C", "Q", "log_scale", "avail"):
        assert np.array_equal(getattr(Tb, k), getattr(To, k)), k
    assert np.array_equal(Tb.qs.p0, To.qs.p0) and np.array_equal(Tb.qs.row, To.qs.row)
    rb, ro = em(Tb), em(To)
    assert np.array_equal(rb.pi, ro.pi) and np.array_equal(rb.loglik, ro.loglik)
    # on: one more column per template; the zoo's rows rescaled together with them (same ratios)
    G = len(base.columns)
    assert Tn.A.shape[1] == G + len(on.extra_labels)
    ratio = np.exp(Tn.log_scale - Tb.log_scale)
    assert np.allclose(Tn.A[:, :G] * ratio[:, None], Tb.A) and np.allclose(Tn.B0[:, :G] * ratio[:, None], Tb.B0)
    assert np.allclose(Tn.C[:, :G] * ratio[:, None, None], Tb.C)


def test_reach_ignores_the_templates_palette(dev_units):
    """CYCLE gives every vertex its own colour; it must not widen the palette that sets KEQ-r's reach."""
    unit = dev_units["C_E2/colouring"]
    assert UnitModel(unit, noise=KEQR, extra_members=TM.template_preds).reach == UnitModel(unit, noise=KEQR).reach


# --- one-answer strata -----------------------------------------------------------------------


def test_constant_template_strata_are_not_qs(dev_units):
    """ALL-TRUE and ALL-FALSE answer the one-answer strata on A/H E5 SAT; q keeps them empty."""
    unit = dev_units["AH_E5/SAT"]
    um = UnitModel(unit, noise=KEQR, extra_members=TM.template_preds)
    ns = {im.space.n for im in um.items}
    assert um.point_strata() == {("bits", n, s) for n in ns for s in (0, n)}
    keys, group, p0 = um.strata_index()
    for j, k in enumerate(keys):
        assert (p0[j] == 0) == (k in um.point_strata())
    for gi in set(group.tolist()):
        assert abs(p0[group == gi].sum() - 1) < 1e-12
    assert UnitModel(unit, noise=KEQR).point_strata() == set()


def test_a_planted_constant_template_is_recovered(dev_units):
    """Planted: half ALL-TRUE (no slips), half q on the middle strata (beyond the reach of the all-true and
    all-false answers). q cannot answer all true, so ALL-TRUE gets the all-true answers: about half."""
    unit = dev_units["AH_E5/SAT"]
    um = UnitModel(unit, noise=KEQR, extra_members=TM.template_preds)
    assert um.reach == 4
    keys, _, _ = um.strata_index()
    lbl = TM.label("ALL-TRUE")
    P = np.array([1.0 if abs(k[2] - k[1] / 2) <= 1 else 0.0 for k in keys])
    P /= np.array([sum(1 for kk in keys if kk[1] == k[1] and abs(kk[2] - kk[1] / 2) <= 1) for k in keys])
    state = {"eps": [0.0], "g": np.r_[0, np.ones(6)] / 6, "P": P, "tau": 0.0}
    prm = noise_params(state, KEQR, [g.members[0] for g in um.columns], keys)
    sc = Scenario("t", "mix", {lbl: 0.5}, q=0.5, params=prm)
    rng = np.random.default_rng(12)
    obs = [o for _ in range(20) for o in simulate(um, sc, rng)]
    T = um.tensors(obs)
    r = fit(T, n_boot=0)
    w = dict(zip(r.labels, r.pi))
    share = np.mean([o.key == um.pred(o.item, lbl).key for o in obs])
    assert abs(share - 0.5) < 0.05 and abs(w[lbl] - share) < 0.01
    assert w[TM.label("ALL-FALSE")] < 0.01


# --- the partition kernel for answers with many colours (CYCLE on a fewest-colour task) ----------


def test_naming_count_equals_enumeration():
    """The DP count of colour namings within reach equals listing every naming."""
    from reasoning_heuristics.identify.spaces import DMAX, _naming_hist, _perms

    rng = np.random.default_rng(13)
    n = 8
    for _ in range(40):
        ry = PartitionSpace.canon(rng.integers(0, rng.integers(1, n + 1), size=n))
        ra = PartitionSpace.canon(rng.integers(0, rng.integers(1, n + 1), size=n))
        by, C = int(ry.max()) + 1, int(ra.max()) + 2
        if by > C:
            continue
        O = np.bincount(ry * C + ra, minlength=by * C).reshape(by, C)
        match = O[np.arange(by)[None, :], _perms(C, by)].sum(1)
        want = np.bincount(n - match, minlength=n + 1)[: DMAX + 1]
        assert np.array_equal(_naming_hist(O, np.bincount(ry, minlength=by), DMAX), want)


def test_partition_kernel_is_a_pmf_on_the_counting_path(monkeypatch):
    """With every slip counted by the DP (PERM_LIMIT 0), the kernel from an all-distinct colouring is still
    a pmf over the partitions, and equals the enumerated one answer by answer."""
    import itertools

    from reasoning_heuristics.identify import spaces as SP

    space = PartitionSpace([f"v{i}" for i in range(6)], None)
    keys = sorted({space.encode(space.canon(np.array(c))) for c in itertools.product(range(6), repeat=6)})
    a = space.encode(np.arange(6))
    g = SP.trunc_geom(0.5)
    listed = {y: space.slip(y, a)[1] for y in keys}
    monkeypatch.setattr(SP, "PERM_LIMIT", 0)
    counted = {y: space.slip(y, a)[1] for y in keys}
    assert all(np.allclose(listed[y], counted[y], rtol=1e-12, atol=0) for y in keys)
    assert abs(sum(float(c @ g) for c in counted.values()) - 1) < 1e-9


def test_cycle_rows_are_quick_on_sixteen_vertices():
    """A 16-vertex all-distinct intended answer: the kernel's rows come back (they would list 17! namings)."""
    import time

    space = PartitionSpace([f"v{i}" for i in range(16)], None)
    a = space.encode(np.arange(16))
    near = np.arange(16)
    near[[3, 9]] = near[[2, 8]]  # two vertices recoloured into a neighbour's colour
    far = np.arange(16) % 4
    t0 = time.time()
    b0, c = space.slip(space.encode(PartitionSpace.canon(near)), a)
    assert c[2] > 0 and c[1] == 0
    assert not space.slip(space.encode(PartitionSpace.canon(far)), a)[1].any()
    assert time.time() - t0 < 10


def test_templates_doc_tables_match_the_committed_results():
    """docs/TEMPLATES.md's tables are what analysis/templates_report.py makes from analysis/out/."""
    import subprocess
    import sys

    r = subprocess.run([sys.executable, str(ROOT / "analysis" / "templates_report.py"), "--check"], capture_output=True,
                       text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
