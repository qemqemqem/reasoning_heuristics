"""analysis/prereg_confirmatory.py: the statistics and decision rules of the 2026-12-02 pre-registration, on synthetic
records whose answers are known, and end to end on the frozen item files with fabricated answers."""

from __future__ import annotations

import gzip
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np
import pytest

from reasoning_heuristics.heuristics.answers import answer_key

REPO = Path(__file__).resolve().parent.parent
ITEMS = REPO / "data" / "items" / "prereg-2026-12-02"


def load():
    spec = importlib.util.spec_from_file_location("prereg_confirmatory", REPO / "analysis" / "prereg_confirmatory.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = load()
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


def test_ratio_se_and_holm():
    est, se = C.ratio_se(np.array([1.0, 2.0, 0.0, 3.0]), np.array([2.0, 2.0, 2.0, 2.0]))
    assert est == pytest.approx(6 / 8)
    u = np.array([1, 2, 0, 3]) - 0.75 * 2
    assert se == pytest.approx(math.sqrt(4 / 3 * (u ** 2).sum()) / 8)
    h = C.holm({"H1": 0.001, "H2a": 0.02, "H2b": 0.009, "H3": 0.5, "H4": 0.004, "H5a": 0.006, "H5b": 0.03})
    # sorted: 0.001 <= 0.05/7, 0.004 <= 0.05/6, 0.006 <= 0.05/5, 0.009 <= 0.05/4; then 0.02 > 0.05/3 stops the procedure
    assert [h[k]["rejected"] for k in ("H1", "H4", "H5a", "H2b")] == [True, True, True, True]
    assert not h["H2a"]["rejected"] and not h["H5b"]["rejected"] and not h["H3"]["rejected"]


# --- H1 ---------------------------------------------------------------------------------------------------------


def h1_item(iid, chi, ff, p_ff):
    return {"item_id": iid, "ground_truth": {"chromatic_number": chi},
            "predictions": {"FF-LIST": {"answer": ff}, "RO-FF (C3)": {"distribution": {answer_key("coloring", ff): p_ff}}}}


def test_h1_counts_and_chance():
    wrong_ff = {"a": 1, "b": 2, "c": 3, "d": 3}  # 3 colours where chi = 2 (and not OTHER's partition)
    items = [h1_item("i1", 2, wrong_ff, 0.01), h1_item("i2", 2, wrong_ff, 0.02), h1_item("i3", 3, wrong_ff, 0.5)]
    recs = [rec("i1", 0, wrong_ff), rec("i1", 1, OTHER), rec("i2", 0, wrong_ff), rec("i2", 1, P_L, correct=True),
            rec("i3", 0, OTHER), rec("i3", 1, wrong_ff, category="truncated")]
    f = C.features_h1(items, index(recs))
    s = C.stats_h1(f)
    # wrong colourings: i1 x2, i2 x1, i3 x1 (i3's FF-LIST is optimal, so no chance mass there); matches: 2
    assert (s["n_wrong"], s["matches"]) == (4, 2)
    assert s["estimate"] == pytest.approx(0.5)
    assert s["chance_expected"] == pytest.approx(0.01 + 0.01 + 0.02)
    assert s["p"] == pytest.approx(C.poisson_binomial_sf([0.01, 0.01, 0.02], 2))
    assert not s["evaluable"]  # fewer than 30 wrong colourings


# --- H2a --------------------------------------------------------------------------------------------------------


def c_e1_base(b):
    def item(copy, out):
        return {"item_id": f"{b}-{copy}", "base_hash": b, "cell": f"COL/{copy}",
                "predictions": {"FF-LIST": {"answer": P_L}, "FF-OUT (AR)": {"answer": out}}}
    return [item("c2-RELABEL", P_L), item("c3-ANS-LABEL", P_LAB), item("c4-ANS-RAND", P_R)]


def test_h2a_index_answer_order_and_listing_order():
    items = [it for b in range(40) for it in c_e1_base(f"b{b}")]
    follow_answer = [rec(f"b{b}-{c}", s, p) for b in range(40) for s in range(2)
                     for c, p in (("c2-RELABEL", P_L), ("c3-ANS-LABEL", P_LAB), ("c4-ANS-RAND", P_R))]
    s = C.stats_h2a(C.features_h2a(items, index(follow_answer)), draws=2000)
    assert s["estimate"] == pytest.approx(2.0) and s["p"] < 0.01 and s["evaluable"]
    follow_listing = [rec(f"b{b}-{c}", s, P_L) for b in range(40) for s in range(2)
                      for c in ("c2-RELABEL", "c3-ANS-LABEL", "c4-ANS-RAND")]
    s = C.stats_h2a(C.features_h2a(items, index(follow_listing)), draws=2000)
    assert s["estimate"] == pytest.approx(0.0) and s["p"] > 0.5
    assert s["components"]["listing_fp_on_c2"] == 1.0 and s["components"]["listing_fp_on_c3_c4"] == 1.0


def test_h2c_share_of_answer_order_matches():
    items = [it for b in range(40) for it in c_e1_base(f"b{b}")]
    follow_answer = [rec(f"b{b}-{c}", s, p) for b in range(40) for s in range(2)
                     for c, p in (("c2-RELABEL", P_L), ("c3-ANS-LABEL", P_LAB), ("c4-ANS-RAND", P_R))]
    s = C.stats_h2c(C.features_h2a(items, index(follow_answer)))
    assert s["estimate"] == 1.0 and s["answer_order_matches"] == 160 and s["p"] == 0.0 and C.reaches_delta("H2c", s)
    mixed = [rec(f"b{b}-{c}", s, (P_LAB if c.startswith("c3") else P_R) if b % 2 else P_L) for b in range(40) for s in range(2)
             for c in ("c3-ANS-LABEL", "c4-ANS-RAND")]
    s = C.stats_h2c(C.features_h2a(items, index(mixed)))
    assert s["estimate"] == pytest.approx(0.5) and s["p"] == pytest.approx(0.5) and not C.contradicts("H2c", s)
    listing = [rec(f"b{b}-{c}", s, P_L) for b in range(40) for s in range(2) for c in ("c3-ANS-LABEL", "c4-ANS-RAND")]
    s = C.stats_h2c(C.features_h2a(items, index(listing)))
    assert s["estimate"] == 0.0 and C.contradicts("H2c", s)


def test_h2a_null_pvalues_are_roughly_uniform():
    rng = np.random.default_rng(0)
    items = [it for b in range(40) for it in c_e1_base(f"b{b}")]
    choices = [P_L, P_LAB, P_R, OTHER]
    ps = []
    for rep in range(40):
        recs = [rec(f"b{b}-{c}", s, choices[rng.integers(4)]) for b in range(40) for s in range(2)
                for c in ("c2-RELABEL", "c3-ANS-LABEL", "c4-ANS-RAND")]
        ps.append(C.stats_h2a(C.features_h2a(items, index(recs)), rng=np.random.default_rng(rep), draws=500)["p"])
    assert 0.25 < np.mean(ps) < 0.75 and np.mean(np.array(ps) < 0.05) < 0.2


# --- H2b --------------------------------------------------------------------------------------------------------


def i_e6_base(b):
    fps = {"LIST": answer_key("coloring", P_L)}
    return [{"item_id": f"{b}-x", "base_hash": b, "cell": "L-XORD", "params": {"fingerprints": fps},
             "predictions": {"FF-OUT (C1)": {"answer": P_L}, "DPLL-LIST (D)": {"answer": P_R}}},
            {"item_id": f"{b}-o", "base_hash": b, "cell": "L-XORD-OUT", "params": {"fingerprints": fps},
             "predictions": {"FF-OUT (C1)": {"answer": P_R}, "DPLL-LIST (D)": {"answer": P_R}}}]


def test_h2b_index():
    items = [it for b in range(40) for it in i_e6_base(f"b{b}")]
    answer = [rec(f"b{b}-{c}", s, p) for b in range(40) for s in range(2) for c, p in (("x", P_L), ("o", P_R))]
    s = C.stats_h2b(C.features_h2b(items, index(answer)), draws=2000)
    assert s["estimate"] == pytest.approx(2.0) and s["p"] < 0.01
    listing = [rec(f"b{b}-{c}", s, P_R) for b in range(40) for s in range(2) for c in ("x", "o")]
    s = C.stats_h2b(C.features_h2b(items, index(listing)), draws=2000)
    assert s["estimate"] == pytest.approx(0.0) and s["p"] > 0.5
    give_up = [rec(f"b{b}-{c}", s, "IMPOSSIBLE") for b in range(40) for s in range(2) for c in ("x", "o")]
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
            recs.append(rec(f"{b}-I+R", s, ["x"], **ok))
    recs[-1]["category"] = "parse_fail"  # base 39, sample 1: the pair drops out
    s = C.stats_h4(C.features_h4(items, index(recs)), draws=2000)
    assert s["pairs"] == 79 and s["estimate"] == pytest.approx(40 / 79) and s["p"] < 0.01 and s["evaluable"]


# --- H5a / H5b ----------------------------------------------------------------------------------------------------


def c_e5_set(j):
    return [{"item_id": f"s{j}-{c}", "set_id": f"s{j}", "cell": c} for c in (C.S_K3, C.C_K3, C.S_F, C.C_F)]


def test_h5a_rates_ratio_and_contradiction():
    items = [it for j in range(40) for it in c_e5_set(j)]
    recs = []
    for j in range(40):
        for s in range(2):
            recs.append(rec(f"s{j}-{C.S_K3}", s, "IMPOSSIBLE" if (j + s) % 5 else P_L))  # 80% give up
            recs.append(rec(f"s{j}-{C.C_K3}", s, "IMPOSSIBLE" if (j + s) % 5 < 3 else P_L))  # 60%
    r = C.stats_h5a(C.features_h5a(items, index(recs)))
    assert r["r_stuck"] == pytest.approx(0.8) and r["r_control"] == pytest.approx(0.6)
    assert r["ratio"] == pytest.approx(0.75) and r["evaluable"] and C.reaches_delta("H5a", r)
    never = [rec(x["item_id"], s, P_L) for x in items if x["cell"] in (C.S_K3, C.C_K3) for s in range(2)]
    r = C.stats_h5a(C.features_h5a(items, index(never)))
    assert not r["evaluable"] and C.contradicts("H5a", r)  # no give-ups at all: the control rate rules out 0.2


def test_h5b_noninferiority():
    items = [it for j in range(40) for it in c_e5_set(j)]
    recs = []
    for j in range(40):
        for s in range(2):
            for k3, fw in ((C.S_K3, C.S_F), (C.C_K3, C.C_F)):
                recs.append(rec(f"s{j}-{k3}", s, "IMPOSSIBLE"))         # never correct with colours 1..3
                recs.append(rec(f"s{j}-{fw}", s, P_L, correct=True))    # always optimal when asked for the fewest
    r = C.stats_h5b(C.features_h5b(items, index(recs)))
    assert r["estimate"] == pytest.approx(-1.0) and r["pairs"] == 160
    assert r["k3_correct_stuck"] == 0 and r["fewest_optimal_control"] == 1
    assert C.contradicts("H5b", r) and not C.reaches_delta("H5b", r)


# --- decisions ------------------------------------------------------------------------------------------------------


def run_res(est, p, ucb, evaluable=True):
    return {"estimate": est, "p": p, "ucb_dis": ucb, "evaluable": evaluable}


def test_decisions_confirm_disconfirm_inconclusive():
    base = {h: {s: run_res(0.5, 1e-6, 0.6) for s in C.RUNS_OF[h]} for h in C.HYPOTHESES}
    base["H5a"] = {s: {"estimate": (0.6, 0.9), "p": 1e-6, "evaluable": True, "evaluable_control_only": True,
                       "r_control_ucb_dis": 0.7, "ratio_ucb_dis": 1.1} for s in C.ALL_RUNS}
    base["H5b"] = {s: run_res(0.0, 1e-6, 0.1) for s in C.ALL_RUNS}
    d = C.decide(base)
    assert all(v["decision"] == "confirmed" for v in d.values())
    # one run's estimate below delta: no longer confirmed; its upper bound below delta: disconfirmed
    base["H1"]["Qwen3-32B thinking"] = run_res(0.08, 1e-6, 0.12)
    assert C.decide(base)["H1"]["decision"] == "inconclusive"
    base["H1"]["Qwen3-32B thinking"] = run_res(0.05, 1e-6, 0.09)
    assert C.decide(base)["H1"]["decision"] == "disconfirmed"
    # a missing run: at best inconclusive
    del base["H4"]["gpt-oss-20b low"]
    assert C.decide(base)["H4"]["decision"] == "inconclusive"
    # Holm: a p-value that fails its threshold blocks the confirmation
    base["H3"] = {s: run_res(0.2, 0.03, 0.3) for s in C.GPT_OSS}  # 6th smallest p: threshold 0.05 / 2 = 0.025
    assert C.decide(base)["H3"]["decision"] == "inconclusive"


def test_alpha_dis_is_bonferroni_over_hypotheses_and_runs():
    assert C.K == 8
    assert C.ALPHA_DIS["H1"] == pytest.approx(0.05 / 32) and C.ALPHA_DIS["H3"] == pytest.approx(0.05 / 16)


# --- end to end on the frozen items ------------------------------------------------------------------------------------


@pytest.mark.skipif(not (ITEMS / "MANIFEST.json").exists(), reason="the frozen item files are not committed yet")
def test_end_to_end_on_the_frozen_items_with_fabricated_answers():
    items, set_of, problems = C.load_items()
    assert problems == []

    def answer(it, s):
        name = set_of[it["item_id"]]
        P = it["predictions"]
        if name == "C_E2-COL":  # FF-LIST's colouring: wrong exactly where FF-LIST uses more than chi colours
            ff = P["FF-LIST"]["answer"]
            return rec(it["item_id"], s, ff, correct=len(set(ff.values())) == it["ground_truth"]["chromatic_number"])
        if name == "C_E1-COL":
            return rec(it["item_id"], s, P["FF-OUT (AR)"]["answer"], correct=False)
        if name == "I_E6-L":
            lbl = "FF-OUT (C1)" if it["cell"] == "L-XORD" else "DPLL-LIST (D)"
            return rec(it["item_id"], s, P[lbl]["answer"], correct=True)
        if name == "AH_E5-ENT":
            return rec(it["item_id"], s, ["x"], members_matched=["A3 TT[exact]"] if it["cell"] == "ENT/I" else ["exact"])
        if name == "C_E5-COL":
            if it["cell"].endswith("FEWEST"):
                return rec(it["item_id"], s, P["EXACT"]["answer"] or {"v": 1}, correct=True)
            return rec(it["item_id"], s, "IMPOSSIBLE", correct=False)
        if name == "C_E2-KNAP":
            greedy = next(p["answer"] for m, p in P.items() if m != "EXACT" and isinstance(p.get("answer"), list))
            return rec(it["item_id"], s, sorted(greedy), correct=False)
        raise AssertionError(name)

    recs = [answer(it, s) for it in items.values() for s in range(2)]
    runs = {s: recs for s in C.ALL_RUNS}
    res = C.analyse(items, set_of, runs)
    r = res["results"]
    assert r["H1"]["gpt-oss-20b low"]["estimate"] == 1.0
    assert r["H2a"]["Qwen3-14B thinking"]["estimate"] > 0.9
    assert r["H2b"]["Qwen3-32B thinking"]["estimate"] == pytest.approx(2.0)
    assert r["H4"]["gpt-oss-120b low"]["estimate"] == pytest.approx(1.0)
    assert r["H5a"]["gpt-oss-20b low"]["r_control"] == pytest.approx(1.0)
    assert r["H5b"]["gpt-oss-20b low"]["estimate"] == pytest.approx(-1.0)
    d = res["decisions"]
    assert d["H5b"]["decision"] == "disconfirmed" and d["H2b"]["decision"] == "confirmed"
