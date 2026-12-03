"""Calibration of the 2026-12-02 pre-registration's tests and bounds (analysis/prereg_confirmatory.py).

    python analysis/prereg_calibration.py --reps 200000 --rand-reps 20000 --slow-reps 50000 --workers 12
        # writes analysis/out/prereg_2026_12_02/calibration.{json,md} (compy, 12 cores: two to three hours)

No API calls. Every number comes from the confirmatory script's own `stats_*` functions, run on synthetic data sets of
the registered sizes (80 bases or sets, 300 items, two samples per item) drawn at the null boundary of each test:
- for a test of "theta > theta0" (and for the other direction of H2c, H5a and H5b): data with theta = theta0;
- for a contradiction ("theta < delta"): data with theta = delta.
The share of data sets in which a test rejects at a level is its type I error there. A confidence bound is the
inversion of its test, so its miscoverage at the boundary is the same share. Levels the decision rules use: 0.00625
(Holm's first step over the eight hypotheses, 0.05/8), 0.0031 (the contradiction level with two gpt-oss runs, 0.05/16)
and 0.0071 (the replication's Holm first step and contradiction level, 0.05/7); 0.05, 0.025 (each side of the 95%
interval) and 0.0016 (0.05/32) are shown for reference. A rate passes when it is at most the level plus two Monte Carlo
standard errors of a rate equal to the level, sqrt(level (1 - level) / data sets). Rates are among data sets that the
decision rule would evaluate (all of them, except at the lowest match rates).

Since the first full table, H3's contradiction is tested at 0.0016, half its Bonferroni level, because it ran over
0.0031 with tied samples (0.0037 at rho 0.5). Its acceptance is its rate at 0.0016 (0.0020) against the 0.0031 that
the familywise bound allots it; the table keeps judging every row at 0.0071, 0.00625 and 0.0031, so it shows why.

H5a's two predictions are tested together (both must hold for H5a to be true), so each test's null boundary is taken
inside H5a's null: r_C = 0.2 with r_S = 0.4 for the r_C tests, and D = 0 with r_C >= 0.2 for the contrast tests.
Contrast scenarios with r_C < 0.2 are reported but are outside H5a's null: there prediction (i) already fails, so a
contradiction from the contrast cannot wrongly disconfirm a true H5a, and the r_C test guards confirmation.

Scenarios extend the independent review of PR #91 (its stat_sim.py): the second sample copies the first with
probability rho in {0, 0.5, 0.9} (H1's chance test also 1), rates down to floors at 0 and up to 1, heterogeneous
clusters (Beta-distributed rates), rates that differ with a cluster's size, and asymmetric heterogeneity for the
sign-flip test. The randomisation tests (H2a, H2b, H4 and both directions of H2c) are exact under exchangeability;
they get fewer data sets (--rand-reps), with 1,999 random relabellings each (a Monte Carlo p-value is valid for any
number of relabellings).
"""

from __future__ import annotations

import argparse
import gzip
import importlib.util
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))


def _load_confirmatory():
    spec = importlib.util.spec_from_file_location("prereg_confirmatory", REPO / "analysis" / "prereg_confirmatory.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load_confirmatory()
LEVELS = {"0.05": 0.05, "0.025": 0.025, "0.0071": 0.05 / 7, "0.00625": 0.05 / 8, "0.0031": 0.05 / 16, "0.0016": 0.05 / 32}
ACCEPT_LEVELS = ["0.0071", "0.00625", "0.0031"]
B = 80  # bases or sets
RAND_DRAWS = 1999


def pair(rng: np.random.Generator, p: np.ndarray, rho: float) -> tuple[np.ndarray, np.ndarray]:
    """Two Bernoulli(p) samples per unit; the second copies the first with probability rho."""
    x0 = rng.random(p.shape) < p
    x1 = np.where(rng.random(p.shape) < rho, x0, rng.random(p.shape) < p)
    return x0, x1


def beta_around(rng: np.random.Generator, mean: float, conc: float, n: int) -> np.ndarray:
    if conc >= 1e6 or mean <= 0 or mean >= 1:
        return np.full(n, float(mean))
    return rng.beta(conc * mean, conc * (1 - mean), n)


# --- data sets at the null boundary, one per statistic -----------------------------------------------------------


def gen_h1_contradiction(rng, wrong_rate: float, conc: float, rho: float, twice_only: bool = False,
                         n_items: int = 300) -> dict:
    """Per item: wrong answers (0-2) and wrong answers equal to FF-LIST's (0-2) over two samples; the second sample
    repeats the first (its wrongness and its answer) with probability rho. Each item's chance that a wrong colouring is
    FF-LIST's is Beta-distributed around 0.10; with twice_only, only items wrong in both samples ever match, at the rate
    that keeps the ratio of sums at 0.10."""
    copy = rng.random(n_items) < rho
    w0 = rng.random(n_items) < wrong_rate
    w1 = np.where(copy, w0, rng.random(n_items) < wrong_rate)
    if twice_only:
        pi2 = wrong_rate * (rho + (1 - rho) * wrong_rate)
        pi1 = 2 * wrong_rate * (1 - wrong_rate) * (1 - rho)
        fi = beta_around(rng, C.DELTA["H1"] * (pi1 + 2 * pi2) / (2 * pi2), conc, n_items) * (w0 & w1)
    else:
        fi = beta_around(rng, C.DELTA["H1"], conc, n_items)
    m0 = w0 & (rng.random(n_items) < fi)
    m1 = np.where(copy, m0, w1 & (rng.random(n_items) < fi))
    n = n_items
    return {"w": w0.astype(float) + w1, "o": m0.astype(float) + m1, "ff_wrong": np.ones(n, bool), "p_ro_ff": np.full(n, 1e-4)}


H1_ITEMS: dict[str, np.ndarray] = {}


def h1_items() -> dict[str, np.ndarray]:
    if not H1_ITEMS:
        items = [json.loads(line) for line in gzip.open(REPO / "data/items/prereg-2026-12-02/C_E2-COL_dev_s20261202.jsonl.gz", "rt")]
        ffw, pro = [], []
        for it in items:
            ff = it["predictions"]["FF-LIST"]["answer"]
            k = C.answer_key("coloring", ff)
            wrong = len(set(ff.values())) > it["ground_truth"]["chromatic_number"]
            ffw.append(wrong)
            pro.append(C.ro_ff_probability(it, k) if wrong else 0.0)
        H1_ITEMS.update({"ff_wrong": np.array(ffw), "p_ro_ff": np.array(pro)})
    return H1_ITEMS


def gen_h1_chance(rng, rho: float, wrong_rate: float = 0.85) -> dict:
    """The frozen C E2 items; every wrong colouring is FF-LIST's with random-order first fit's probability."""
    it = h1_items()
    p, n = it["p_ro_ff"], len(it["p_ro_ff"])
    copy = rng.random(n) < rho
    w0 = rng.random(n) < wrong_rate
    w1 = np.where(copy, w0, rng.random(n) < wrong_rate)
    m0 = w0 & (rng.random(n) < p)
    m1 = np.where(copy, m0, w1 & (rng.random(n) < p))
    return {"w": w0.astype(float) + w1, "o": (m0.astype(float) + m1) * it["ff_wrong"], "ff_wrong": it["ff_wrong"], "p_ro_ff": p}


def gen_h2a(rng, base_mean: float, conc: float, loss: float, gain: float, rho: float, own: float = 0.02,
            not_ok: float = 0.05) -> dict:
    """Categories per (base, sample, copy): 0 FF-LIST, 1 c3's answer order, 2 c4's answer order, 3 other ok, 4 not ok.
    The crossed copies lose `loss` of FF-LIST and gain `gain` of their own answer order's first fit, so the index is
    loss + gain exactly (FF-LIST's rate on c2 is at least `loss` in every base)."""
    base_L = np.clip(beta_around(rng, base_mean, conc, B), loss, min(0.85, 0.9 + loss - gain))  # every probability in [0, 1]
    M = np.zeros((B, 2, 3, 3))
    ok = np.ones((B, 2, 3))
    for c in range(3):
        probs = np.zeros((B, 5))
        probs[:, 0] = base_L - (loss if c > 0 else 0.0)
        probs[:, 1] = own + (gain if c == 1 else 0.0)
        probs[:, 2] = own + (gain if c == 2 else 0.0)
        probs[:, 4] = not_ok
        probs[:, 3] = 1 - probs[:, [0, 1, 2, 4]].sum(1)
        assert (probs >= 0).all()
        cum = probs.cumsum(1)
        d0 = (rng.random((B, 1)) > cum).sum(1)
        d1 = np.where(rng.random(B) < rho, d0, (rng.random((B, 1)) > cum).sum(1))
        for s, d in ((0, d0), (1, d1)):
            for fp in range(3):
                M[:, s, c, fp] = d == fp
            ok[:, s, c] = d != 4
    return {"M": M.reshape(-1, 3, 3), "ok": ok.reshape(-1, 3)}


def gen_h2b(rng, base_mean: float, conc: float, eff: float, rho: float) -> dict:
    base = np.clip(beta_around(rng, base_mean, conc, B), 0, 0.4)
    M = np.zeros((B, 2, 2, 2))
    for c in range(2):
        pL = base + (eff / 2 if c == 0 else 0.0)
        pX = base + (eff / 2 if c == 1 else 0.0)
        u0 = rng.random(B)
        u1 = np.where(rng.random(B) < rho, u0, rng.random(B))
        for s, u in ((0, u0), (1, u1)):
            M[:, s, c, 0] = u < pL
            M[:, s, c, 1] = (u >= pL) & (u < pL + pX)
    return {"M": M.reshape(-1, 2, 2), "ok": np.ones((B * 2, 2))}


def gen_h2c(rng, m: float, rho: float, conc: float, mix: bool = False) -> dict:
    """Per base: a match rate m_b around m and an answer-order share s_b with mean 0.5, Beta(conc/2, conc/2), or with
    mix a lopsided two-point mixture (0.8 with probability 3/8, 0.32 otherwise)."""
    mb = np.clip(rng.beta(2, 2 * (1 - m) / m, B), 0, 0.98)
    sb = np.where(rng.random(B) < 3 / 8, 0.8, 0.32) if mix else rng.beta(conc * 0.5, conc * 0.5, B)
    M = np.zeros((B, 2, 3, 3))
    for c in (1, 2):
        u0 = rng.random(B)
        u1 = np.where(rng.random(B) < rho, u0, rng.random(B))
        for s, u in ((0, u0), (1, u1)):
            M[:, s, c, c] = u < mb * sb
            M[:, s, c, 0] = (u >= mb * sb) & (u < mb)
    return {"M": M.reshape(-1, 3, 3), "ok": np.ones((B * 2, 3))}


def gen_h4(rng, t_mean: float, conc: float, eff: float, rho: float, ok_rate: float = 0.9, size_corr: bool = False) -> dict:
    """Textbook answers under I+R at a Beta-distributed rate t per base, under I at t + eff; with size_corr the effect
    is only in bases whose two pairs are both ok, at the size that keeps the ratio of sums at eff."""
    oks = {fr: pair(rng, np.full(B, ok_rate), rho) for fr in ("I", "R")}
    both = [oks["I"][s] & oks["R"][s] for s in range(2)]
    n = both[0].astype(float) + both[1]
    if size_corr:
        pi2 = (ok_rate * (rho + (1 - rho) * ok_rate)) ** 2  # both pairs ok
        pi1 = 2 * (ok_rate ** 2 - pi2)  # exactly one
        eff_b = np.where(n == 2, eff * (pi1 + 2 * pi2) / (2 * pi2), 0.0)
    else:
        eff_b = np.full(B, eff)
    t = np.minimum(beta_around(rng, t_mean, conc, B), 1 - eff_b - 0.02)  # keeps I's rate below 1
    xi, xr = pair(rng, t + eff_b, rho), pair(rng, t, rho)
    pos, neg = np.zeros(B), np.zeros(B)
    for s in range(2):
        diff = xi[s].astype(float) - xr[s]
        pos += (diff > 0) & both[s]
        neg += (diff < 0) & both[s]
    return {"d": pos - neg, "n": n, "pos": pos, "neg": neg}


def gen_h5a(rng, r_s: float, r_c: float, rho: float, conc: float, ok_rate: float = 0.95, size_corr: bool = False) -> dict:
    """Give-ups on the stuck graph and its control, each Beta-distributed per set; with size_corr, control give-ups
    happen only in sets with both control answers ok, at the rate that keeps r_C."""
    f = {}
    for key, mean in (("s", r_s), ("c", r_c)):
        o0, o1 = rng.random(B) < ok_rate, rng.random(B) < ok_rate
        if key == "c" and size_corr:
            pi2, pi1 = ok_rate ** 2, 2 * ok_rate * (1 - ok_rate)
            p = beta_around(rng, mean * (pi1 + 2 * pi2) / (2 * pi2), conc, B) * (o0 & o1)
        else:
            p = beta_around(rng, mean, conc, B)
        g0, g1 = pair(rng, p, rho)
        f[key] = (g0 & o0).astype(float) + (g1 & o1)
        f["n" + key] = o0.astype(float) + o1
    return f


def gen_h5b(rng, k3s: float, k3c: float, delta: float, rho: float, cross: float, conc: float = 4.0,
            missing: float = 0.05, size_corr: bool = False) -> dict:
    """Per set and graph (stuck, control): success with colours 1..3 and with as few colours as possible, Delta =
    delta in every graph; the two questions' responses correlated (cross), the second sample copying the first with
    probability rho, and each pair incomplete with probability `missing`. With size_corr the difference is only in
    graphs with both pairs complete, at the size that keeps the ratio of sums at delta."""
    y, n = np.zeros(B), np.zeros(B)
    per_graph, pos, neg = [], 0, 0
    for k3 in (k3s, k3c):
        comp = [rng.random(B) >= missing for _ in range(2)]
        if size_corr:
            pi2, pi1 = (1 - missing) ** 2, 2 * missing * (1 - missing)
            d_b = np.where(comp[0] & comp[1], delta * (pi1 + 2 * pi2) / (2 * pi2), 0.0)
        else:
            d_b = np.full(B, delta)
        pk = beta_around(rng, k3, conc, B) if 0 < k3 < 1 else np.full(B, k3)
        pk = np.clip(pk, np.maximum(0.0, d_b), np.minimum(1.0, 1.0 + d_b))  # both success rates stay in [0, 1]
        pf = pk - d_b
        prev = None
        m = np.zeros(B)
        for s in range(2):
            uk = rng.random(B)
            uf = np.where(rng.random(B) < cross, uk, rng.random(B))
            if prev is not None:
                keep = rng.random(B) < rho
                uk, uf = np.where(keep, prev[0], uk), np.where(keep, prev[1], uf)
            prev = (uk, uf)
            complete = comp[s]
            diff = (uk < pk).astype(float) - (uf < pf)
            y += diff * complete
            n += complete
            m += complete
            pos += int(((diff > 0) & complete).sum())
            neg += int(((diff < 0) & complete).sum())
        per_graph.append(m)
    z = np.zeros(B)
    return {"y": y, "n": n, "k3_stuck": z, "few_stuck": z, "k3_control": z, "few_control": z,
            "pairs_per_graph": np.concatenate(per_graph), "pos": pos, "neg": neg,
            "expected_per_question": 4 * B, "incomplete_k3": 0, "incomplete_fewest": 0}


KNAP: dict[str, Any] = {}


def knap_tables() -> dict[str, Any]:
    if not KNAP:
        items = [json.loads(line) for line in gzip.open(REPO / "data/items/prereg-2026-12-02/C_E2-KNAP_dev_s20261202.jsonl.gz", "rt")]
        T = [C.knapsack_table(it) for it in items]
        by_rank = []
        for t in T:
            br: dict[int, list] = {}
            for s, r in t["rank"].items():
                br.setdefault(r, []).append(s)
            by_rank.append(br)
        KNAP.update({"T": T, "by_rank": by_rank, "shares": [t["greedy_share_by_rank"] for t in T],
                     "greedy_nonopt": [[s for s in t["greedy"] if t["rank"].get(s, 0) > 1] for t in T]})
    return KNAP


# the wrong packings' spread over value ranks (rank 0: over the weight limit), from gpt-oss-20b's pilot repeat run
PILOT_RANKS = {0: 8, 2: 120, 3: 52, 4: 30, 5: 18, 6: 12, 7: 8, 8: 6, 9: 5, 10: 4, 12: 3, 15: 2, 20: 2, 30: 1}


def h3_item_laws(pull: float) -> list[dict[str, Any]]:
    """Per item, a wrong packing's law under gen_h3: P(rank) and P(greedy)."""
    K = knap_tables()
    ranks = np.array(list(PILOT_RANKS))
    pr = np.array(list(PILOT_RANKS.values()), float)
    laws = []
    for i, t in enumerate(K["T"]):
        avail = np.array([r == 0 or r in K["by_rank"][i] for r in ranks])
        p = pr * avail
        p = p / p.sum()
        pul = pull if K["greedy_nonopt"][i] else 0.0
        law = {int(r): (1 - pul) * float(q) for r, q in zip(ranks, p)}
        for s in K["greedy_nonopt"][i]:
            r = t["rank"][s]
            law[r] = law.get(r, 0.0) + pul / len(K["greedy_nonopt"][i])
        greedy = pul + (1 - pul) * sum(float(q) * K["shares"][i].get(int(r), 0.0) for r, q in zip(ranks, p) if r > 0)
        laws.append({"rank": law, "greedy": greedy})
    return laws


def h3_excess(pull: float) -> float:
    """The population value of H3's statistic under gen_h3 (every item equally likely to be answered wrongly):
    mean greediness minus the greediness expected from the pooled rank spread."""
    K = knap_tables()
    laws = h3_item_laws(pull)
    pooled: dict[int, float] = {}
    for law in laws:
        for r, q in law["rank"].items():
            pooled[r] = pooled.get(r, 0.0) + q / len(laws)
    return float(np.mean([law["greedy"] - sum(q * K["shares"][i].get(r, 0.0) for r, q in pooled.items() if r > 0)
                          for i, law in enumerate(laws)]))


def h3_pull_for(target: float) -> float:
    lo, hi = 0.0, 0.5
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if h3_excess(mid) < target else (lo, mid)
    return (lo + hi) / 2


def gen_h3(rng, pull: float, rho: float, wrong_rate: float = 0.45) -> dict:
    K = knap_tables()
    T, by_rank, nonopt = K["T"], K["by_rank"], K["greedy_nonopt"]
    ranks = np.array(list(PILOT_RANKS))
    pr = np.array(list(PILOT_RANKS.values()), float)
    pr /= pr.sum()

    def wrong(i):
        if pull > 0 and nonopt[i] and rng.random() < pull:
            s = nonopt[i][rng.integers(len(nonopt[i]))]
            return T[i]["rank"][s], float(s in T[i]["greedy"])
        avail = np.array([r == 0 or r in by_rank[i] for r in ranks])
        p = pr * avail
        r = int(rng.choice(ranks, p=p / p.sum()))
        if r == 0:
            return 0, 0.0
        packs = by_rank[i][r]
        s = packs[rng.integers(len(packs))]
        return r, float(s in T[i]["greedy"])

    item, rk, gr = [], [], []
    for i in range(len(T)):
        x0 = wrong(i) if rng.random() < wrong_rate else None
        x1 = x0 if rng.random() < rho else (wrong(i) if rng.random() < wrong_rate else None)
        for x in (x0, x1):
            if x is not None:
                item.append(i)
                rk.append(x[0])
                gr.append(x[1])
    return {"item": np.array(item, int), "rank": np.array(rk, int), "greedy": np.array(gr, float),
            "shares": K["shares"], "n_items": len(T)}


# --- scenarios -----------------------------------------------------------------------------------------------------
# Each scenario is one data-generating process and the tests that are at their null boundary under it, as
# (test name, result key, evaluability key).

H1C = ("H1 contradiction (theta < 0.10)", "p_dis", "evaluable")
H2A = ("H2a (answer-order index > 0)", "p", "evaluable")
H2AC = ("H2a contradiction (index < 0.10)", "p_dis", "evaluable")
H2B = ("H2b (answer-order index > 0)", "p", "evaluable")
H2BC = ("H2b contradiction (index < 0.10)", "p_dis", "evaluable")
H2C = ("H2c (answer order preferred)", "p", "evaluable")
H2CC = ("H2c contradiction (listing order preferred)", "p_dis", "evaluable")
H3 = ("H3 (greedy excess > 0)", "p", "evaluable")
H3C = ("H3 contradiction (excess < 0.05)", "p_dis", "evaluable")
H4 = ("H4 (textbook I - I+R > 0)", "p", "evaluable")
H4C = ("H4 contradiction (difference < 0.10)", "p_dis", "evaluable")
H5RC = ("H5a r_C > 0.2", "p_control", "evaluable_control_only")
H5RCC = ("H5a contradiction r_C < 0.2", "p_dis_control", "evaluable_control_only")
H5D = ("H5a contrast > 0", "p_contrast", "evaluable")
H5DC = ("H5a contradiction contrast < 0", "p_dis_contrast", "evaluable")
H5B = ("H5b non-inferiority (Delta > -0.10)", "p", "evaluable")
H5BC = ("H5b contradiction (Delta < -0.10)", "p_dis", "evaluable")
TEST_ORDER = [("H1 chance (vs random-order first fit)", "p", "evaluable"), H1C, H2A, H2AC, H2B, H2BC, H2C, H2CC, H3, H3C,
              H4, H4C, H5RC, H5RCC, H5D, H5DC, H5B, H5BC]


def scenarios() -> list[dict[str, Any]]:
    S: list[dict[str, Any]] = []

    def add(gen, args, label, checks, kind="closed", outside=False):
        S.append({"gen": gen, "args": args, "label": label, "checks": checks, "kind": kind, "outside": outside})

    for rho in (0.0, 0.5, 1.0):
        add("h1_chance", {"rho": rho}, f"rho {rho}", [TEST_ORDER[0]])
    for wr in (0.8, 0.3):
        for conc in (1.0, 5.0, 50.0):
            for rho in (0.0, 0.5, 0.9):
                add("h1_contra", {"wrong_rate": wr, "conc": conc, "rho": rho}, f"wrong {wr}, item spread {conc}, rho {rho}", [H1C])
        for rho in (0.0, 0.5):
            add("h1_contra", {"wrong_rate": wr, "conc": 5.0, "rho": rho, "twice_only": True},
                f"wrong {wr}, matches only on items wrong twice, rho {rho}", [H1C])
    for bm, conc in ((0.3, 5.0), (0.05, 5.0)):
        for rho in (0.0, 0.9):
            add("h2a", {"base_mean": bm, "conc": conc, "loss": 0.0, "gain": 0.0, "rho": rho}, f"FF-LIST on c2 {bm}, rho {rho}",
                [H2A], "rand")
    for bm, conc, loss, gain in ((0.3, 5.0, 0.06, 0.04), (0.10, 5.0, 0.06, 0.04), (0.06, 20.0, 0.04, 0.06),
                                 (0.5, 5.0, 0.08, 0.02), (0.02, 5.0, 0.0, 0.10)):
        for rho in (0.0, 0.5, 0.9):
            add("h2a", {"base_mean": bm, "conc": conc, "loss": loss, "gain": gain, "rho": rho},
                f"FF-LIST on c2 {bm}, loss {loss}, gain {gain}, rho {rho}", [H2AC])
    for bm in (0.2, 0.03):
        for rho in (0.0, 0.9):
            add("h2b", {"base_mean": bm, "conc": 10.0, "eff": 0.0, "rho": rho}, f"base rate {bm}, rho {rho}", [H2B], "rand")
        for rho in (0.0, 0.5, 0.9):
            add("h2b", {"base_mean": bm, "conc": 10.0, "eff": 0.10, "rho": rho}, f"base rate {bm}, rho {rho}", [H2BC])
    for m in (0.05, 0.1, 0.2):
        for rho in (0.0, 0.9):
            for conc in (2.0, 1000.0):
                add("h2c", {"m": m, "rho": rho, "conc": conc}, f"match rate {m}, rho {rho}, spread {conc}", [H2C, H2CC], "rand")
            add("h2c", {"m": m, "rho": rho, "conc": 0.0, "mix": True}, f"match rate {m}, rho {rho}, lopsided mixture",
                [H2C, H2CC], "rand")
    for rho in (0.0, 0.5):
        add("h3", {"pull": 0.0, "rho": rho}, f"no pull, rho {rho}", [H3], "slow")
        add("h3", {"pull": "excess 0.05", "rho": rho}, f"excess 0.05, rho {rho}", [H3C], "slow")
    for tm, conc in ((0.3, 5.0), (0.03, 20.0), (0.6, 5.0)):
        for rho in (0.0, 0.9):
            add("h4", {"t_mean": tm, "conc": conc, "eff": 0.0, "rho": rho}, f"textbook rate {tm}, rho {rho}", [H4], "rand")
    for tm, conc in ((0.3, 5.0), (0.03, 20.0), (0.5, 5.0), (0.0, 1e9)):
        for rho in (0.0, 0.5, 0.9):
            add("h4", {"t_mean": tm, "conc": conc, "eff": 0.10, "rho": rho}, f"textbook rate under I+R {tm}, rho {rho}", [H4C])
    for tm, conc in ((0.03, 20.0), (0.3, 5.0)):
        for rho in (0.0, 0.5):
            add("h4", {"t_mean": tm, "conc": conc, "eff": 0.10, "rho": rho, "ok_rate": 0.6, "size_corr": True},
                f"textbook rate under I+R {tm}, ok rate 0.6, effect only where both pairs ok, rho {rho}", [H4C])
    for conc in (4.0, 50.0):
        for rho in (0.0, 0.5, 0.9):
            add("h5a", {"r_s": 0.4, "r_c": 0.2, "rho": rho, "conc": conc}, f"spread {conc}, rho {rho}", [H5RC, H5RCC])
    for rho in (0.0, 0.5, 0.9):
        add("h5a", {"r_s": 0.4, "r_c": 0.2, "rho": rho, "conc": 4.0, "ok_rate": 0.6}, f"ok rate 0.6, rho {rho}", [H5RC, H5RCC])
        add("h5a", {"r_s": 0.4, "r_c": 0.2, "rho": rho, "conc": 4.0, "ok_rate": 0.6, "size_corr": True},
            f"ok rate 0.6, give-ups only where both answers ok, rho {rho}", [H5RC, H5RCC])
    for rs, rc in ((0.4, 0.2), (0.6, 0.3), (0.8, 0.4), (0.98, 0.49), (1.0, 0.5)):
        for rho in (0.0, 0.5, 0.9):
            add("h5a", {"r_s": rs, "r_c": rc, "rho": rho, "conc": 4.0}, f"r_S {rs}, r_C {rc}, rho {rho}", [H5D, H5DC])
    for rs, rc in ((0.1, 0.05), (0.02, 0.01)):  # outside H5a's null (r_C < 0.2): reported, not part of the acceptance
        for rho in (0.0, 0.5, 0.9):
            add("h5a", {"r_s": rs, "r_c": rc, "rho": rho, "conc": 4.0}, f"r_S {rs}, r_C {rc}, rho {rho} (outside H5a's null)",
                [H5D, H5DC], outside=True)
    for k3s, k3c in ((0.0, 0.0), (0.15, 0.30), (0.30, 0.45), (0.80, 0.85), (0.9, 0.9)):
        for rho in (0.0, 0.5, 0.9):
            for cross in (0.0, 0.3):
                add("h5b", {"k3s": k3s, "k3c": k3c, "delta": -0.10, "rho": rho, "cross": cross},
                    f"k=3 success {k3s}/{k3c}, rho {rho}, cross {cross}", [H5B, H5BC])
    for k3s, k3c in ((0.0, 0.0), (0.30, 0.45)):
        for rho in (0.0, 0.9):
            add("h5b", {"k3s": k3s, "k3c": k3c, "delta": -0.10, "rho": rho, "cross": 0.3, "missing": 0.4, "size_corr": True},
                f"k=3 success {k3s}/{k3c}, 40% of pairs incomplete, difference only where both pairs complete, rho {rho}",
                [H5B, H5BC])
    return S


def stats_for(gen: str, f: dict, rng: np.random.Generator, draws: int) -> dict:
    if gen in ("h1_chance", "h1_contra"):
        return C.stats_h1(f, bounds=False)
    if gen == "h2a":
        return C.stats_h2a(f, rng=rng, draws=draws, bounds=False)
    if gen == "h2b":
        return C.stats_h2b(f, rng=rng, draws=draws, bounds=False)
    if gen == "h2c":
        return C.stats_h2c(f, rng=rng, draws=draws)
    if gen == "h3":
        return C.stats_h3(f, bounds=False)
    if gen == "h4":
        return C.stats_h4(f, rng=rng, draws=draws, bounds=False)
    if gen == "h5a":
        return C.stats_h5a(f, bounds=False)
    if gen == "h5b":
        return C.stats_h5b(f, bounds=False)
    raise ValueError(gen)


GENS = {"h1_chance": gen_h1_chance, "h1_contra": gen_h1_contradiction, "h2a": gen_h2a, "h2b": gen_h2b, "h2c": gen_h2c,
        "h3": gen_h3, "h4": gen_h4, "h5a": gen_h5a, "h5b": gen_h5b}


def run_one(sc: dict[str, Any], reps: int, seed: int, h3_pull: float) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    args = dict(sc["args"])
    if sc["gen"] == "h3" and isinstance(args.get("pull"), str):
        args["pull"] = h3_pull
    draws = RAND_DRAWS if sc["kind"] == "rand" else 0
    ps: dict[str, list[float]] = {c[1]: [] for c in sc["checks"]}
    ests: list[float] = []
    t0 = time.time()
    for _ in range(reps):
        r = stats_for(sc["gen"], GENS[sc["gen"]](rng, **args), rng, draws)
        for _, key, ev in sc["checks"]:
            if r.get(ev):
                p = r.get(key)
                ps[key].append(1.0 if p is None or not math.isfinite(p) else float(p))
        e = r.get("estimate")
        if isinstance(e, tuple):
            e = e[1] if sc["checks"][0] in (H5D, H5DC) else e[0]
        if isinstance(e, (int, float)) and math.isfinite(e):
            ests.append(float(e))
    rows = []
    for test, key, _ in sc["checks"]:
        a_ = np.array(ps[key])
        n = len(a_)
        row = {"test": test, "key": key, "label": sc["label"], "gen": sc["gen"], "args": sc["args"], "reps": reps, "used": n,
               "evaluable_share": n / reps, "seconds": round(time.time() - t0, 1), "outside_null": sc.get("outside", False),
               "mean_estimate": float(np.mean(ests)) if ests else None, "rates": {}, "pass": True}
        for name, a in LEVELS.items():
            rate = float((a_ <= a).mean()) if n else float("nan")
            lim = a + 2 * math.sqrt(a * (1 - a) / max(n, 1))
            ok = (not n) or rate <= lim
            row["rates"][name] = {"rate": rate, "limit": lim, "pass": ok}
            if name in ACCEPT_LEVELS:
                row["pass"] = row["pass"] and ok
        rows.append(row)
    return rows


def _work(job):
    sc, reps, seed, h3_pull = job
    return run_one(sc, reps, seed, h3_pull)


def markdown(rows: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    L = ["# Pre-registration 2026-12-02: calibration of the confirmatory tests and bounds", "",
         "Generated by `analysis/prereg_calibration.py` (see its docstring for the design). Each row is one synthetic "
         "data-generating process at the null boundary of one test: the share of data sets in which the test rejects "
         "at each level (its type I error; for a confidence bound, which inverts the test, its miscoverage), and "
         "whether every rate at the levels the decision rules use, 0.0071 (the replication's, 0.05/7), 0.00625 (Holm's "
         "first step, 0.05/8) and 0.0031 (alpha_dis with two runs, 0.05/16), is at most the level plus two Monte Carlo "
         "standard errors. "
         f"Data sets per scenario: {meta['reps']:,} (closed-form tests), {meta['rand_reps']:,} (randomisation tests, "
         f"{RAND_DRAWS:,} relabellings each), {meta['slow_reps']:,} (H3). H3's contradiction scenarios pull wrong "
         f"packings towards greedy ones with probability {meta['h3_pull']:.5f}, which makes the population excess "
         f"0.05 ({meta['h3_excess']:.5f}); without a pull the excess is {meta['h3_excess0']:+.5f}. Rows marked "
         "\"outside H5a's null\" (r_C < 0.2) are reported for completeness and are not part of the acceptance.", ""]
    tests = [t[0] for t in TEST_ORDER if any(r["test"] == t[0] for r in rows)]
    L += ["## Summary (scenarios inside each hypothesis's null)", "",
          "| Test | scenarios | data sets each | worst rate at 0.0071 | at 0.00625 | at 0.0031 | at 0.0016 | all pass |",
          "|---|---|---|---|---|---|---|---|"]
    for t in tests:
        rr = [r for r in rows if r["test"] == t and not r.get("outside_null")]
        worst = {a: max(r["rates"][a]["rate"] for r in rr if r["used"]) for a in ("0.0071", "0.00625", "0.0031", "0.0016")}
        L.append(f"| {t} | {len(rr)} | {min(r['used'] for r in rr):,}–{max(r['used'] for r in rr):,} | "
                 f"{worst['0.0071']:.5f} | {worst['0.00625']:.5f} | {worst['0.0031']:.5f} | {worst['0.0016']:.5f} | "
                 f"{'yes' if all(r['pass'] for r in rr) else '**no**'} |")
    L += ["", "## Every scenario", "",
          "| Test | Scenario | data sets used | mean estimate | " + " | ".join(f"at {a}" for a in LEVELS) + " | pass |",
          "|---|---|---|---|" + "---|" * len(LEVELS) + "---|"]
    for t in tests:
        for r in (r for r in rows if r["test"] == t):
            cells = " | ".join(f"{r['rates'][a]['rate']:.5f}" for a in LEVELS)
            me = "–" if r["mean_estimate"] is None else f"{r['mean_estimate']:.4f}"
            verdict = ("yes" if r["pass"] else "no (outside the null)") if r.get("outside_null") else ("yes" if r["pass"] else "**no**")
            L.append(f"| {r['test']} | {r['label']} | {r['used']:,} | {me} | {cells} | {verdict} |")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reps", type=int, default=200_000, help="data sets per closed-form scenario")
    ap.add_argument("--rand-reps", type=int, default=20_000, help="data sets per randomisation-test scenario")
    ap.add_argument("--slow-reps", type=int, default=50_000, help="data sets per H3 scenario")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default="", help="run only scenarios with a test whose name contains this text")
    ap.add_argument("--seed", type=int, default=20261202)
    ap.add_argument("--out", type=Path, default=C.OUT)
    a = ap.parse_args(argv)
    S = [s for s in scenarios() if any(a.only in c[0] for c in s["checks"])]
    reps = {"closed": a.reps, "rand": a.rand_reps, "slow": a.slow_reps}
    h3_pull = h3_pull_for(C.DELTA["H3"]) if any(s["gen"] == "h3" for s in S) else float("nan")
    meta = {"reps": a.reps, "rand_reps": a.rand_reps, "slow_reps": a.slow_reps, "seed": a.seed, "h3_pull": h3_pull,
            "h3_excess": h3_excess(h3_pull) if math.isfinite(h3_pull) else float("nan"),
            "h3_excess0": h3_excess(0.0) if math.isfinite(h3_pull) else float("nan")}
    # the slowest scenarios first, so that the pool finishes together
    order = sorted(range(len(S)), key=lambda i: {"slow": 0, "closed": 1, "rand": 2}[S[i]["kind"]])
    jobs = [(S[i], reps[S[i]["kind"]], a.seed + i, h3_pull) for i in order]
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        done = list(ex.map(_work, jobs))
    rows = [r for i in sorted(range(len(order)), key=lambda j: order[j]) for r in done[i]]
    a.out.mkdir(parents=True, exist_ok=True)
    name = "calibration" if not a.only else "calibration_" + "".join(ch for ch in a.only if ch.isalnum())
    (a.out / f"{name}.json").write_text(json.dumps(C.jsonable({"meta": meta, "rows": rows}), indent=1) + "\n")
    (a.out / f"{name}.md").write_text(markdown(rows, meta))
    inside = [r for r in rows if not r.get("outside_null")]
    bad = [r for r in inside if not r["pass"]]
    print(markdown(rows, meta))
    print(f"{len(inside) - len(bad)} of {len(inside)} rows inside the nulls pass ({len(rows) - len(inside)} rows outside H5a's null)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
