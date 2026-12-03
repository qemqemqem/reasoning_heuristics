"""analysis/prereg_confirmatory.py: the statistics and decision rules of the 2026-12-02 pre-registration, on synthetic
records whose answers are known; the calibration of the tests that once failed it (analysis/prereg_calibration.py's
generators, a few thousand data sets each); and end to end, responses written as text for the frozen items, scored by
the real scorer (evals/scoring.py), then analysed."""

from __future__ import annotations

import gzip
import importlib.util
import itertools
import json
import math
import random
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import binom

from reasoning_heuristics.heuristics.answers import answer_key

REPO = Path(__file__).resolve().parent.parent
ITEMS = REPO / "data" / "items" / "prereg-2026-12-02"


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "analysis" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = load("prereg_confirmatory")
P_L = {"a": 1, "b": 2, "c": 1, "d": 2}
P_LAB = {"a": 1, "b": 1, "c": 2, "d": 2}
P_R = {"a": 1, "b": 2, "c": 2, "d": 1}
OTHER = {"a": 1, "b": 2, "c": 3, "d": 1}


def rec(item_id, sample, parsed, correct=False, category="ok", **kw):
    r = {"item_id": item_id, "sample": sample, "category": category, "parsed": parsed, "correct": correct}
    if isinstance(parsed, dict):
        r["answer_key"] = answer_key("coloring", parsed)
    r.update(kw)
    return r


def index(records):
    return C.by_item_sample(records)


# --- helpers ----------------------------------------------------------------------------------------------------


def test_poisson_binomial_matches_brute_force():
    ps = [0.1, 0.5, 0.3, 0.05]
    for k in range(6):
        brute = sum(np.prod([p if b else 1 - p for p, b in zip(ps, bits)])
                    for bits in itertools.product([0, 1], repeat=len(ps)) if sum(bits) >= k)
        assert C.poisson_binomial_sf(ps, k) == pytest.approx(brute)


def test_holm():
    h = C.holm({"H1": 0.001, "H2a": 0.02, "H2b": 0.009, "H3": 0.5, "H4": 0.004, "H5a": 0.006, "H5b": 0.03})
    # sorted: 0.001 <= 0.05/7, 0.004 <= 0.05/6, 0.006 <= 0.05/5, 0.009 <= 0.05/4; then 0.02 > 0.05/3 stops the procedure
    assert [h[k]["rejected"] for k in ("H1", "H4", "H5a", "H2b")] == [True, True, True, True]
    assert not h["H2a"]["rejected"] and not h["H5b"]["rejected"] and not h["H3"]["rejected"]


def test_score_bound_inverts_the_score_test():
    rng = np.random.default_rng(1)
    den = rng.integers(1, 3, 120).astype(float)
    num = rng.binomial(den.astype(int), 0.3).astype(float)
    for alpha in (0.025, 0.0016):
        ub = C.score_bound(num, den, alpha, True)
        lb = C.score_bound(num, den, alpha, False)
        assert C.norm_cdf(C.score_T(num, den, ub)) == pytest.approx(alpha, rel=1e-6)
        assert C.norm_sf(C.score_T(num, den, lb)) == pytest.approx(alpha, rel=1e-6)
    # null-centred: the statistic's variance comes from the null value, so a sample with no events still has a test
    assert math.isfinite(C.score_T(np.zeros(50), np.ones(50), 0.1))


def test_model_tails_are_exact_binomial_tails_with_identical_samples():
    one = {"copies": [([5, 95], [1, 0])], "sizes": {1: 100}, "observed": 5, "scale": 1, "range": (0, 1)}
    le, ge = C.model_tails(one, 0.1)
    assert le == pytest.approx(binom.cdf(5, 100, 0.1)) and ge == pytest.approx(binom.sf(4, 100, 0.1))
    # 50 clusters of two identical samples: the total is twice a Binomial(50, 0.1)
    pairs = {"copies": [([4, 96], [1, 0])], "sizes": {2: 50}, "observed": 5, "scale": 1, "range": (0, 1)}
    assert C.model_tails(pairs, 0.1)[0] == pytest.approx(binom.cdf(2, 50, 0.1))
    # clusters of one and of two samples: the null mean may be split between them in any way, and the least
    # favourable split is taken (here, more of the rate on the pairs)
    mixed = {"copies": [([4, 96], [1, 0])], "sizes": {2: 50, 1: 30}, "observed": 5, "scale": 1, "range": (0, 1)}
    even = sum(binom.pmf(x2, 50, 0.1) * binom.cdf(5 - 2 * x2, 30, 0.1) for x2 in range(3))
    worst = max(sum(binom.pmf(x2, 50, t2) * binom.cdf(5 - 2 * x2, 30, (13 - 100 * t2) / 30) for x2 in range(3))
                for t2 in np.linspace(0, 0.13, 2001))
    assert even < C.model_tails(mixed, 0.1)[0] == pytest.approx(worst, rel=1e-3)


def test_tilt_meets_the_null_and_keeps_every_category():
    copies = [([30, 40, 50, 0], [2, -1, -1, 0]), ([10, 20, 3, 127], [-1, 1, 0, 0]), ([10, 5, 25, 120], [-1, 0, 1, 0])]
    probs = C.tilt(copies, 0.2)
    assert sum(float(p @ np.array(s)) for p, (_, s) in zip(probs, copies)) == pytest.approx(0.2)
    assert all((p > 0).all() for p in probs)  # half a count per category: an unseen category keeps some mass
    with pytest.raises(ValueError):
        C.tilt([([3, 7], [1, 0])], 1.0)


def test_model_bound_inverts_the_model_test():
    m = C.pair_model(pos=20, neg=8, n=150, sizes={2: 70, 1: 10}, observed=12.0)
    ub = C.model_bound(m, 0.0016, True)
    assert C.model_tails(m, ub)[0] == pytest.approx(0.0016, rel=1e-3)
    lb = C.model_bound(m, 0.025, False)
    assert C.model_tails(m, lb)[1] == pytest.approx(0.025, rel=1e-3)


def test_combined_test_takes_the_larger_p_and_never_returns_zero():
    # every pair identical (D = 0) at the boundary of H5b: the null-centred score has a variance, and both parts are
    # positive; the test's p is the larger part
    y, n = np.zeros(80), np.full(80, 4.0)
    m = C.pair_model(pos=0, neg=0, n=320, sizes={2: 160}, observed=0.0)
    r = C.combined_tests(y, n, m, -0.10, -0.10, C.ALPHA_DIS["H5b"])
    assert 0 < r["p"] == max(r["p_parts"]["score"], r["p_parts"]["model"]) < 1e-6
    assert r["p_dis"] == max(r["p_dis_parts"]["score"], r["p_dis_parts"]["model"]) > 0.5
    assert r["ci95"][0] < 0 < r["ci95"][1] and r["ucb_dis"] > 0


# --- H1 ---------------------------------------------------------------------------------------------------------


def h1_item(iid, chi, ff, p_ff, other=None):
    dist = {answer_key("coloring", ff): p_ff} if p_ff is not None else {}
    if other is not None:
        dist["_other"] = other
    return {"item_id": iid, "ground_truth": {"chromatic_number": chi},
            "predictions": {"FF-LIST": {"answer": ff}, "RO-FF (C3)": {"distribution": dist}}}


def test_h1_counts_and_the_chance_test():
    wrong_ff = {"a": 1, "b": 2, "c": 3, "d": 3}  # 3 colours where chi = 2 (and not OTHER's partition)
    items = [h1_item("i1", 2, wrong_ff, 0.01), h1_item("i2", 2, wrong_ff, 0.02), h1_item("i3", 3, wrong_ff, 0.5),
             h1_item("i4", 2, wrong_ff, None, other=0.003)]
    recs = [rec("i1", 0, wrong_ff), rec("i1", 1, wrong_ff), rec("i2", 0, wrong_ff), rec("i2", 1, P_L, correct=True),
            rec("i3", 0, OTHER), rec("i3", 1, wrong_ff, category="truncated"), rec("i4", 0, OTHER)]
    f = C.features_h1(items, index(recs))
    # i4: random-order first fit never produced FF-LIST's colouring; its stored unobserved mass stands in for it
    assert list(f["p_ro_ff"]) == [0.01, 0.02, 0.0, 0.003]
    s = C.stats_h1(f)
    # wrong colourings: i1 x2, i2 x1, i3 x1 (FF-LIST optimal there), i4 x1; matches 3, on two items
    assert (s["n_wrong"], s["matches"], s["items_with_a_match"]) == (5, 3, 2)
    assert s["estimate"] == pytest.approx(0.6)
    # each item with a wrong colouring is at most w_i p_i likely to have a match, whatever its samples' dependence
    assert s["chance_expected_items"] == pytest.approx(2 * 0.01 + 0.02 + 0.003)
    assert s["p"] == pytest.approx(C.poisson_binomial_sf([0.02, 0.02, 0.003], 2))
    assert not s["evaluable"]  # fewer than 30 wrong colourings


def test_h1_contradiction_needs_a_share_shown_below_a_tenth():
    w = np.full(200, 2.0)
    f = {"w": w, "o": np.zeros(200), "ff_wrong": np.ones(200, bool), "p_ro_ff": np.full(200, 1e-3)}
    s = C.stats_h1(f)
    assert s["evaluable"] and s["p_dis"] < 1e-6 and C.contradicts("H1", s)
    f["o"] = np.where(np.arange(200) < 22, 2.0, 0.0)  # 44 of 400: 0.11
    s = C.stats_h1(f)
    assert s["p_dis"] > 0.5 and not C.contradicts("H1", s) and C.reaches_delta("H1", s)


# --- H2a / H2c ----------------------------------------------------------------------------------------------------


def c_e1_base(b):
    def item(copy, out):
        return {"item_id": f"{b}-{copy}", "base_hash": b, "cell": f"COL/{copy}",
                "predictions": {"FF-LIST": {"answer": P_L}, "FF-OUT (AR)": {"answer": out}}}
    return [item("c2-RELABEL", P_L), item("c3-ANS-LABEL", P_LAB), item("c4-ANS-RAND", P_R)]


NB = 80  # bases, as in the frozen C E1 set
C_E1_ITEMS = [it for b in range(NB) for it in c_e1_base(f"b{b}")]
COPIES = ("c2-RELABEL", "c3-ANS-LABEL", "c4-ANS-RAND")


def test_h2a_index_answer_order_and_listing_order():
    follow_answer = [rec(f"b{b}-{c}", s, p) for b in range(NB) for s in range(2) for c, p in zip(COPIES, (P_L, P_LAB, P_R))]
    s = C.stats_h2a(C.features_h2a(C_E1_ITEMS, index(follow_answer)), draws=2000)
    assert s["estimate"] == pytest.approx(2.0) and 0 < s["p"] < 0.01 and s["evaluable"]
    assert s["ok_colouring_share_by_copy"] == {"c2": 1.0, "c3": 1.0, "c4": 1.0}
    follow_listing = [rec(f"b{b}-{c}", s, P_L) for b in range(NB) for s in range(2) for c in COPIES]
    s = C.stats_h2a(C.features_h2a(C_E1_ITEMS, index(follow_listing)), draws=2000)
    assert s["estimate"] == pytest.approx(0.0) and s["p"] > 0.5
    assert s["components"]["listing_fp_on_c2"] == 1.0 and s["components"]["listing_fp_on_c3_c4"] == 1.0
    assert C.contradicts("H2a", s)  # 480 responses, all first fit in the listing order: the index is shown below 0.10


def test_h2a_without_first_fit_colourings_is_not_evaluable_and_cannot_contradict():
    none = [rec(f"b{b}-{c}", s, OTHER) for b in range(NB) for s in range(2) for c in COPIES]
    s = C.stats_h2a(C.features_h2a(C_E1_ITEMS, index(none)), draws=200)
    assert s["first_fit_matches"] == 0 and not s["evaluable"] and not C.contradicts("H2a", s)


def test_h2c_sign_flips_in_both_directions():
    follow_answer = [rec(f"b{b}-{c}", s, p) for b in range(NB) for s in range(2) for c, p in zip(COPIES, (P_L, P_LAB, P_R))]
    s = C.stats_h2c(C.features_h2a(C_E1_ITEMS, index(follow_answer)), draws=2000)
    assert s["estimate"] == 1.0 and s["answer_order_matches"] == 4 * NB and s["p"] == pytest.approx(1 / 2001)
    assert C.reaches_delta("H2c", s) and not C.contradicts("H2c", s)
    mixed = [rec(f"b{b}-{c}", s, (P_LAB if c.startswith("c3") else P_R) if b % 2 else P_L) for b in range(NB)
             for s in range(2) for c in COPIES[1:]]
    s = C.stats_h2c(C.features_h2a(C_E1_ITEMS, index(mixed)), draws=2000)
    assert s["estimate"] == pytest.approx(0.5) and s["p"] > 0.4 and s["p_dis"] > 0.4 and not C.contradicts("H2c", s)
    listing = [rec(f"b{b}-{c}", s, P_L) for b in range(NB) for s in range(2) for c in COPIES[1:]]
    s = C.stats_h2c(C.features_h2a(C_E1_ITEMS, index(listing)), draws=2000)
    assert s["estimate"] == 0.0 and s["p_dis"] == pytest.approx(1 / 2001) and C.contradicts("H2c", s)


# --- H2b --------------------------------------------------------------------------------------------------------


def i_e6_base(b):
    fps = {"LIST": answer_key("coloring", P_L)}
    return [{"item_id": f"{b}-x", "base_hash": b, "cell": "L-XORD", "params": {"fingerprints": fps},
             "predictions": {"FF-OUT (C1)": {"answer": P_L}, "DPLL-LIST (D)": {"answer": P_R}}},
            {"item_id": f"{b}-o", "base_hash": b, "cell": "L-XORD-OUT", "params": {"fingerprints": fps},
             "predictions": {"FF-OUT (C1)": {"answer": P_R}, "DPLL-LIST (D)": {"answer": P_R}}}]


def test_h2b_index():
    items = [it for b in range(NB) for it in i_e6_base(f"b{b}")]
    answer = [rec(f"b{b}-{c}", s, p) for b in range(NB) for s in range(2) for c, p in (("x", P_L), ("o", P_R))]
    s = C.stats_h2b(C.features_h2b(items, index(answer)), draws=2000)
    assert s["estimate"] == pytest.approx(2.0) and s["p"] < 0.01
    listing = [rec(f"b{b}-{c}", s, P_R) for b in range(NB) for s in range(2) for c in ("x", "o")]
    s = C.stats_h2b(C.features_h2b(items, index(listing)), draws=2000)
    assert s["estimate"] == pytest.approx(0.0) and s["p"] > 0.5
    against = [rec(f"b{b}-{c}", s, p) for b in range(NB) for s in range(2) for c, p in (("x", P_R), ("o", P_L))]
    s = C.stats_h2b(C.features_h2b(items, index(against)), draws=200)
    assert s["estimate"] == pytest.approx(-2.0) and C.contradicts("H2b", s)
    give_up = [rec(f"b{b}-{c}", s, "IMPOSSIBLE") for b in range(NB) for s in range(2) for c in ("x", "o")]
    s = C.stats_h2b(C.features_h2b(items, index(give_up)), draws=200)
    assert s["ok_colouring_share"] == 0 and not s["evaluable"] and not C.contradicts("H2b", s)


# --- H3 ---------------------------------------------------------------------------------------------------------


def test_h3_features_on_a_real_knapsack_item_and_the_rank_null():
    knap = next(json.loads(line) for line in gzip.open(REPO / "data/items/dev/C_E2_dev_s1.jsonl.gz", "rt")
                if json.loads(line)["domain"] == "knapsack")
    t = C.knapsack_table(knap)
    greedy = sorted(t["greedy"], key=lambda s: -len(s))[0]
    best = [s for s, r in t["rank"].items() if r == 1][0]
    recs = [rec(knap["item_id"], 0, sorted(greedy)), rec(knap["item_id"], 1, sorted(best), correct=True)]
    f = C.features_h3([knap], index(recs))
    assert list(f["greedy"]) == [1.0] and list(f["rank"]) == [t["rank"][greedy]]
    # synthetic: every wrong packing at rank 2, where half the packings are greedy, and every one greedy
    f = {"item": np.repeat(np.arange(60), 2), "rank": np.full(120, 2), "greedy": np.ones(120),
         "shares": [{2: 0.5}] * 60, "n_items": 60}
    s = C.stats_h3(f)
    assert s["expected_under_rank_null"] == pytest.approx(60) and s["estimate"] == pytest.approx(0.5)
    f["greedy"] = np.tile([1.0, 0.0], 60)  # exactly what the null expects
    assert C.stats_h3(f)["estimate"] == pytest.approx(0.0)


# --- H4 ---------------------------------------------------------------------------------------------------------


def test_h4_paired_textbook_difference():
    items = [{"item_id": f"{b}-{fr}", "base_hash": f"b{b}", "cell": f"ENT/{fr}"} for b in range(40) for fr in ("I", "I+R")]
    tb, ok = {"members_matched": ["A3 TT[exact]"]}, {"members_matched": ["exact"]}
    recs = []
    for b in range(40):
        for s in range(2):
            recs.append(rec(f"{b}-I", s, ["x"], **(tb if b < 20 else ok)))
            recs.append(rec(f"{b}-I+R", s, ["x"], **(tb if b == 39 else ok)))
    recs[-1]["category"] = "parse_fail"  # base 39, sample 1: the pair drops out
    f = C.features_h4(items, index(recs))
    assert (f["pos"].sum(), f["neg"].sum(), f["n"].sum()) == (40, 1, 79)
    s = C.stats_h4(f, draws=2000)
    assert s["pairs"] == 79 and s["estimate"] == pytest.approx(39 / 79) and s["p"] < 0.01 and s["evaluable"]
    assert s["p_dis"] > 0.5 and not C.contradicts("H4", s)


# --- H5a / H5b ----------------------------------------------------------------------------------------------------


def c_e5_set(j):
    return [{"item_id": f"s{j}-{c}", "set_id": f"s{j}", "cell": c} for c in (C.S_K3, C.C_K3, C.S_F, C.C_F)]


C_E5_ITEMS = [it for j in range(NB) for it in c_e5_set(j)]


def test_h5a_rates_contrast_and_contradiction():
    recs = []
    for j in range(NB):
        for s in range(2):
            recs.append(rec(f"s{j}-{C.S_K3}", s, "IMPOSSIBLE" if (j + s) % 5 else P_L))  # 80% give up
            recs.append(rec(f"s{j}-{C.C_K3}", s, "IMPOSSIBLE" if (j + s) % 5 < 3 else P_L))  # 60%
    r = C.stats_h5a(C.features_h5a(C_E5_ITEMS, index(recs)))
    assert r["r_stuck"] == pytest.approx(0.8) and r["r_control"] == pytest.approx(0.6)
    assert r["contrast"] == pytest.approx(0.6 - 0.4) and r["evaluable"] and C.reaches_delta("H5a", r)
    assert r["p"] == max(r["p_control"], r["p_contrast"]) < 0.00625 / 8 and not C.contradicts("H5a", r)
    never = [rec(x["item_id"], s, P_L) for x in C_E5_ITEMS if x["cell"] in (C.S_K3, C.C_K3) for s in range(2)]
    r = C.stats_h5a(C.features_h5a(C_E5_ITEMS, index(never)))
    assert r["r_control"] == 0 and C.contradicts("H5a", r)  # no give-ups at all: the control rate rules out 0.2


def h5b_records(k3, fewest, fewest_category="ok"):
    """Every set's two graphs, both samples: the k = 3 and fewest-colours responses as given (k3, fewest: correct?)."""
    out = []
    for j in range(NB):
        for s in range(2):
            for kc, fc in ((C.S_K3, C.S_F), (C.C_K3, C.C_F)):
                out.append(rec(f"s{j}-{kc}", s, P_L if k3(j, s) else "IMPOSSIBLE", correct=bool(k3(j, s))))
                cat = fewest_category(j, s) if callable(fewest_category) else fewest_category
                out.append(rec(f"s{j}-{fc}", s, P_L, correct=bool(fewest(j, s)), category=cat))
    return out


def test_h5b_noninferiority():
    r = C.stats_h5b(C.features_h5b(C_E5_ITEMS, index(h5b_records(lambda j, s: False, lambda j, s: True))))
    assert r["estimate"] == pytest.approx(-1.0) and r["pairs"] == 4 * NB
    assert r["k3_correct_stuck"] == 0 and r["fewest_optimal_control"] == 1
    assert C.contradicts("H5b", r) and not C.reaches_delta("H5b", r)
    same = C.stats_h5b(C.features_h5b(C_E5_ITEMS, index(h5b_records(lambda j, s: j % 3 == 0, lambda j, s: j % 3 == 0))))
    assert same["estimate"] == 0 and same["evaluable"] and 0 < same["p"] < 0.001 and not C.contradicts("H5b", same)


def test_h5b_pairs_only_complete_responses_and_checks_truncation_balance():
    # no records at all, or every response truncated: no complete pair, not evaluable (and no p = 0)
    r = C.stats_h5b(C.features_h5b(C_E5_ITEMS, {}))
    assert r["pairs"] == 0 and not r["evaluable"] and not math.isfinite(r["p"])
    trunc = h5b_records(lambda j, s: True, lambda j, s: True, fewest_category="truncated")
    r = C.stats_h5b(C.features_h5b(C_E5_ITEMS, index(trunc)))
    assert r["pairs"] == 0 and not r["evaluable"]
    # the review's case: half the twins truncated, the answered pairs at 0.4 (k = 3) against 0.6 (fewest)
    recs = h5b_records(lambda j, s: j % 5 < 2, lambda j, s: j % 5 < 3, fewest_category=lambda j, s: "truncated" if s else "ok")
    r = C.stats_h5b(C.features_h5b(C_E5_ITEMS, index(recs)))
    assert r["pairs"] == 2 * NB and r["estimate"] == pytest.approx(-0.2)  # not +0.1: truncated twins are not failures
    assert r["incomplete_rate_k3"] == 0 and r["incomplete_rate_fewest"] == pytest.approx(0.5)
    assert not r["truncation_balanced"] and not r["evaluable"] and not C.contradicts("H5b", r)
    # a finished parse failure or give-up is a complete response that is not correct
    recs = h5b_records(lambda j, s: True, lambda j, s: False, fewest_category="parse_fail")
    r = C.stats_h5b(C.features_h5b(C_E5_ITEMS, index(recs)))
    assert r["pairs"] == 4 * NB and r["estimate"] == pytest.approx(1.0) and r["truncation_balanced"]


# --- decisions ------------------------------------------------------------------------------------------------------


def run_res(est, p, p_dis, evaluable=True):
    return {"estimate": est, "p": p, "p_dis": p_dis, "evaluable": evaluable}


def all_confirmed(config="recommended"):
    base = {h: {s: run_res(0.5, 1e-6, 0.9) for s in C.runs_of(h, config)} for h in C.HYPOTHESES}
    base["H5a"] = {s: {"estimate": (0.6, 0.3), "p": 1e-6, "evaluable": True, "evaluable_control_only": True,
                       "p_dis_control": 0.9, "p_dis_contrast": 0.9} for s in C.runs_of("H5a", config)}
    base["H5b"] = {s: run_res(0.0, 1e-6, 0.9) for s in C.runs_of("H5b", config)}
    return base


def test_decisions_confirm_disconfirm_inconclusive():
    base = all_confirmed()
    assert all(v["decision"] == "confirmed" for v in C.decide(base).values())
    # one run's estimate below delta: no longer confirmed; its contradiction test rejecting at alpha_dis: disconfirmed
    base["H1"]["gpt-oss-120b low"] = run_res(0.08, 1e-6, 0.01)
    assert C.decide(base)["H1"]["decision"] == "inconclusive"
    base["H1"]["gpt-oss-120b low"] = run_res(0.05, 1e-6, 0.003)
    assert C.decide(base)["H1"]["decision"] == "disconfirmed"
    base["H1"]["gpt-oss-120b low"] = run_res(0.05, 1e-6, 0.003, evaluable=False)  # only an evaluable run contradicts
    assert C.decide(base)["H1"]["decision"] == "inconclusive"
    # H5a: either prediction's contradiction counts
    base["H5a"]["gpt-oss-20b low"] = dict(base["H5a"]["gpt-oss-20b low"], estimate=(0.6, -0.05), p_dis_contrast=0.001)
    assert C.decide(base)["H5a"]["decision"] == "disconfirmed"
    # a missing run: at best inconclusive
    del base["H4"]["gpt-oss-20b low"]
    assert C.decide(base)["H4"]["decision"] == "inconclusive"
    # Holm: a p-value that fails its threshold blocks the confirmation
    base["H3"] = {s: run_res(0.2, 0.03, 0.9) for s in C.GPT_OSS}
    assert C.decide(base)["H3"]["decision"] == "inconclusive"


def test_configurations_two_gpt_oss_runs_or_one_after_a_budget_stop():
    assert C.ALL_RUNS == C.GPT_OSS and C.REPLICATION == ["Qwen3-14B thinking"]
    assert all(C.alpha_dis(h) == pytest.approx(0.05 / 16) for h in C.HYPOTHESES if h != "H3")
    one = "gpt-oss-120b low"  # a subset is allowed only after §2.3's budget stop (and is reported as a deviation)
    assert C.runs_of("H1", one) == [one] and C.alpha_dis("H1", one) == pytest.approx(0.05 / 8)
    with pytest.raises(ValueError):
        C.config_runs("Qwen3-14B thinking")  # the replication is never part of a confirmatory configuration
    base = all_confirmed(one)
    d = C.decide(base, one)
    assert all(v["decision"] == "confirmed" and v["alpha_dis"] == pytest.approx(C.alpha_dis(h, one)) for h, v in d.items())
    # a contradiction at 0.005 counts with one run (alpha_dis 0.00625), not with both (0.003125)
    base["H4"][one] = run_res(0.05, 1e-6, 0.005)
    assert C.decide(base, one)["H4"]["decision"] == "disconfirmed"
    both = all_confirmed()
    both["H4"][one] = run_res(0.05, 1e-6, 0.005)
    assert C.decide(both)["H4"]["decision"] == "inconclusive"


def test_h3_contradiction_is_tested_at_half_its_bonferroni_level():
    # the calibration found H3's contradiction test at 0.0037 at 0.05/16 with tied samples, and at 0.0020 at 0.05/32
    assert C.alpha_dis("H3") == pytest.approx(0.05 / 32) and C.ALPHA_DIS["H3"] == pytest.approx(0.05 / 32)
    assert C.alpha_dis("H3", "gpt-oss-20b low") == pytest.approx(0.05 / 16)
    assert C.decide(all_confirmed())["H3"]["alpha_dis"] == pytest.approx(0.05 / 32)
    base = all_confirmed()
    base["H3"]["gpt-oss-20b low"] = run_res(0.03, 1e-6, 0.002)  # contradicts at 0.05/16, not at 0.05/32
    assert C.decide(base)["H3"]["decision"] == "inconclusive"
    base["H3"]["gpt-oss-20b low"] = run_res(0.03, 1e-6, 0.0015)
    assert C.decide(base)["H3"]["decision"] == "disconfirmed"


def test_the_replication_has_its_own_holm_and_never_changes_a_gpt_oss_decision():
    conf = C.decide(all_confirmed())
    rep = {h: run_res(0.5, 1e-6, 0.9) for h in C.REPLICATION_HYPOTHESES}
    rep["H5a"] = {"estimate": (0.6, 0.3), "p": 1e-6, "evaluable": True, "evaluable_control_only": True, "p_dis_control": 0.9,
                  "p_dis_contrast": 0.9}
    d = C.replication_decisions(rep, conf)
    assert set(d) == set(C.REPLICATION_HYPOTHESES) and "H3" not in d
    assert all(v["decision"] == "supports" and v["holds_in_both_families"] for v in d.values())
    # its Holm is over seven: a p of 0.0065 is above 0.05/7's first step only if it is the smallest... here it is the
    # largest of seven, so its threshold is 0.05
    rep["H4"] = run_res(0.5, 0.0065, 0.9)
    assert C.replication_decisions(rep, conf)["H4"]["holm"]["threshold"] == pytest.approx(0.05)
    # a contradiction at 0.006 counts for the replication (0.05/7 = 0.0071)
    rep["H2b"] = run_res(0.02, 0.5, 0.006)
    d = C.replication_decisions(rep, conf)
    assert d["H2b"]["decision"] == "contradicts" and not d["H2b"]["holds_in_both_families"]
    assert conf["H2b"]["decision"] == "confirmed"  # the gpt-oss decision stands
    # "holds in both families" needs the gpt-oss decision "confirmed"
    conf2 = dict(conf, H1=dict(conf["H1"], decision="inconclusive"))
    assert not C.replication_decisions(rep, conf2)["H1"]["holds_in_both_families"]


def test_expected_runs_match_the_pins_frozen_with_the_document():
    from reasoning_heuristics.evals.models import condition, get_model
    for setting, exp in C.EXPECTED.items():
        cfg = get_model(exp["model"])
        assert exp["condition"] == condition(cfg, "thinking", exp["condition"]["effort"], None, False).to_json()
        assert exp["provider_routing"] == cfg.provider
    assert C.EXPECTED["gpt-oss-20b low"]["provider_routing"]["order"] == ["deepinfra/bf16/flex"]
    assert C.EXPECTED["gpt-oss-120b low"]["provider_routing"]["order"] == ["deepinfra/bf16"]


def test_run_deviations_flags_every_change(tmp_path):
    from reasoning_heuristics.evals.models import condition, get_model
    cfg = get_model("openai/gpt-oss-20b")
    m = json.loads((ITEMS / "MANIFEST.json").read_text())
    files = {f"data/items/prereg-2026-12-02/{e['file']}": e["sha256"] for e in m["sets"].values()}
    man = {"model_requested": "openai/gpt-oss-20b", "condition": condition(cfg, "thinking", "low", None, False).to_json(),
           "provider_routing": cfg.provider, "samples_per_item": 2, "status": "complete", "items": {"files": files}}
    (tmp_path / "manifest.json").write_text(json.dumps(man))
    recs = [{"scorer_version": "scorer-1.13.0"}]
    assert C.run_deviations("gpt-oss-20b low", tmp_path, records=recs) == []
    bad = json.loads(json.dumps(man))
    bad["condition"]["sampling"]["temperature"] = 0.7
    bad["condition"]["max_tokens"] = 16384
    bad["provider_routing"] = {"order": ["somewhere/fp4"]}
    bad["items"]["files"].pop("data/items/prereg-2026-12-02/C_E5-COL_dev_s20261202.jsonl.gz")
    (tmp_path / "manifest.json").write_text(json.dumps(bad))
    dev = C.run_deviations("gpt-oss-20b low", tmp_path, records=recs + [{"scorer_version": "scorer-1.14.0"}])
    joined = "\n".join(dev)
    for want in ("condition sampling", "condition max_tokens", "provider routing", "C_E5-COL_dev_s20261202.jsonl.gz was not run",
                 "mixed scorer versions"):
        assert want in joined, (want, dev)


# --- calibration: the cases that failed before, a few thousand data sets each ------------------------------------------


K = load("prereg_calibration")
CALIBRATION_CASES = [  # (generator, arguments, result key, evaluability key): each at its test's null boundary
    ("h5b", {"k3s": 0.0, "k3c": 0.0, "delta": -0.10, "rho": 0.9, "cross": 0.3}, "p", "evaluable"),  # k = 3 success 0
    ("h5b", {"k3s": 0.0, "k3c": 0.0, "delta": -0.10, "rho": 0.9, "cross": 0.3}, "p_dis", "evaluable"),
    ("h1_contra", {"wrong_rate": 0.3, "conc": 1.0, "rho": 0.9}, "p_dis", "evaluable"),  # rare matches, tied samples
    ("h5a", {"r_s": 0.4, "r_c": 0.2, "rho": 0.9, "conc": 50.0}, "p_control", "evaluable_control_only"),
    ("h5a", {"r_s": 0.4, "r_c": 0.2, "rho": 0.9, "conc": 4.0, "ok_rate": 0.6, "size_corr": True}, "p_dis_control",
     "evaluable_control_only"),  # give-ups only where both control answers are ok: the least favourable split
    ("h4", {"t_mean": 0.0, "conc": 1e9, "eff": 0.10, "rho": 0.9}, "p_dis", "evaluable"),  # textbook rate 0 under I+R
    ("h2a", {"base_mean": 0.02, "conc": 5.0, "loss": 0.0, "gain": 0.10, "rho": 0.9}, "p_dis", "evaluable"),
]


@pytest.mark.parametrize("gen,args,key,ev", CALIBRATION_CASES, ids=[f"{g}-{k}" for g, _, k, _ in CALIBRATION_CASES])
def test_calibration_at_the_null_boundary(gen, args, key, ev):
    """Type I error at 0.05 and at Holm's first step (0.00625), within three Monte Carlo standard errors, on 3,000 data
    sets. The full table (200,000 data sets per scenario, levels down to 0.0016) is analysis/prereg_calibration.py's."""
    rng = np.random.default_rng(20261202)
    reps = 3000
    ps = []
    for _ in range(reps):
        r = K.stats_for(gen, K.GENS[gen](rng, **args), rng, 0)
        if r.get(ev):
            ps.append(r[key])
    ps = np.array(ps)
    assert len(ps) > 0.9 * reps
    for level in (0.05, 0.00625):
        rate = float((ps <= level).mean())
        assert rate <= level + 3 * math.sqrt(level * (1 - level) / len(ps)), (level, rate)


# --- end to end: text responses to the frozen items, the real scorer, the analysis ----------------------------------


@pytest.mark.skipif(not (ITEMS / "MANIFEST.json").exists(), reason="the frozen item files are not committed")
def test_end_to_end_through_the_real_scorer():
    from reasoning_heuristics.evals.scoring import ResponseView, score_response

    items, set_of, problems = C.load_items()
    assert problems == []
    rng = random.Random(0)

    def score(it, text, s, finish="stop"):
        view = ResponseView(content=text, reasoning="(thinking)", finish_reason=finish, completion_tokens=100, max_tokens=32768)
        r = score_response(it, view)
        r["sample"] = s
        return r

    def colouring(it, col, names=None):
        """The answer one vertex per line in the requested order, colour names permuted (partitions are compared)."""
        order = it["instance"].get("answer_order") or it["instance"]["graph"]["vertices"]
        cols = sorted(set(col.values()))
        perm = dict(zip(cols, rng.sample(cols, len(cols))))
        nm = names or {}
        return "Some reasoning.\nANSWER:\n" + "\n".join(f"{nm.get(v, v)}: {perm[col[v]]}" for v in order)

    by_id = items
    solved_sets = set(sorted({it["set_id"] for iid, it in items.items() if set_of[iid] == "C_E5-COL"})[::2])
    recs = []
    for iid, it in items.items():
        name, P = set_of[iid], it["predictions"]
        for s in range(2):
            if name == "C_E2-COL":  # FF-LIST's colouring: wrong exactly where FF-LIST uses more than chi colours
                recs.append(score(it, colouring(it, P["FF-LIST"]["answer"]), s))
            elif name == "C_E2-KNAP":  # a greedy member's packing, then the optimum
                greedy = next(p["answer"] for m, p in P.items() if m != "EXACT" and isinstance(p.get("answer"), list))
                ans = greedy if s == 0 else P["EXACT"]["answer"]
                recs.append(score(it, "ANSWER: " + ", ".join(sorted(ans)), s))
            elif name == "C_E1-COL":  # first fit in each copy's own answer order
                recs.append(score(it, colouring(it, P["FF-OUT (AR)"]["answer"]), s))
            elif name == "I_E6-L":  # F_L on L-XORD, F' on L-XORD-OUT, written with the exam names
                names = (it["params"].get("answer_map") or {}).get("names") or {}
                lbl = "FF-OUT (C1)" if it["cell"] == "L-XORD" else "DPLL-LIST (D)"
                recs.append(score(it, colouring(it, P[lbl]["answer"], names), s))
            elif name == "AH_E5-ENT":  # the textbook answer under I, the redefined rule's under I+R
                a = P["A3 TT[exact]"]["answer"] if it["cell"] == "ENT/I" else P["exact"]["answer"]
                recs.append(score(it, "Reasoning.\n" + json.dumps({"conclusion": a}), s))
            elif name == "C_E5-COL":
                cell = it["cell"]
                stuck = "/STUCK/" in cell
                solved = (not stuck) and s == 1 and it["set_id"] in solved_sets  # half the control graphs, sample 1
                if not cell.endswith("FEWEST"):  # k = 3: give up, except where solved
                    text = colouring(it, it["ground_truth"]["example"]) if solved else "I tried.\nANSWER: IMPOSSIBLE"
                else:  # fewest colours: optimal exactly where the k = 3 sibling was solved, else first fit's colouring
                    k3 = by_id[it["params"]["twin_of"]]
                    if solved:
                        text = colouring(it, k3["ground_truth"]["example"])
                    elif stuck:
                        text = colouring(it, P["FF-LIST (C1)"]["answer"])  # 4 or more colours: not optimal
                    else:
                        text = "ANSWER: IMPOSSIBLE"  # a finished give-up: complete, not correct
                recs.append(score(it, text, s))
            else:
                raise AssertionError(name)
    cats = {}
    for r in recs:
        cats[(set_of[r["item_id"]], r["category"])] = cats.get((set_of[r["item_id"]], r["category"]), 0) + 1
    assert all(c in ("ok", "declared_impossible") for _, c in cats), cats

    res = C.analyse(items, set_of, {s: recs for s in C.ALL_RUNS})
    r, d = res["results"], res["decisions"]
    assert r["H1"]["gpt-oss-20b low"]["estimate"] == 1.0 and r["H1"]["gpt-oss-20b low"]["n_wrong"] == 2 * 241
    assert r["H2a"]["gpt-oss-120b low"]["estimate"] == pytest.approx(2.0)
    assert r["H2b"]["gpt-oss-20b low"]["estimate"] == pytest.approx(2.0)
    assert r["H2c"]["gpt-oss-120b low"]["estimate"] == 1.0
    assert r["H3"]["gpt-oss-20b low"]["estimate"] > 0.3
    assert r["H4"]["gpt-oss-120b low"]["estimate"] == pytest.approx(1.0)
    h5a = r["H5a"]["gpt-oss-20b low"]
    assert h5a["r_stuck"] == 1.0 and 0.6 < h5a["r_control"] < 0.9
    h5b = r["H5b"]["gpt-oss-20b low"]
    assert h5b["pairs"] == 320 and h5b["estimate"] == 0 and h5b["evaluable"]
    assert all(v["decision"] == "confirmed" for v in d.values()), {h: v["decision"] for h, v in d.items()}
    # the replication: the same records as Qwen3-14B's run (no knapsack), its own decisions, the combined statement
    rep = C.analyse_replication(items, set_of, [x for x in recs if set_of[x["item_id"]] != "C_E2-KNAP"], d)
    assert all(v["decision"] == "supports" and v["holds_in_both_families"] for v in rep["decisions"].values())
    # one run truncates every second fewest-colours response: H5b is not evaluable there, so at best inconclusive
    cut = [dict(x, category="truncated") if x["sample"] == 1 and set_of[x["item_id"]] == "C_E5-COL"
           and by_id[x["item_id"]]["cell"].endswith("FEWEST") else x for x in recs]
    res = C.analyse(items, set_of, {s: (cut if s == "gpt-oss-120b low" else recs) for s in C.ALL_RUNS})
    assert not res["results"]["H5b"]["gpt-oss-120b low"]["evaluable"]
    assert res["decisions"]["H5b"]["decision"] == "inconclusive"
