"""Power and precision of the 2026-12-02 pre-registration's confirmatory tests, simulated from the pilot runs.

    python analysis/prereg_power.py --reps 1000      # writes analysis/out/prereg_2026_12_02/power.{json,md} (compy: minutes)

No API calls. For each hypothesis the simulation draws fresh data sets of the pre-registered sizes from what the models
did on the pilot items (data/items/pc20, pc40; runs data/runs/2026-11-18-pc*-* and 2026-11-19-repeat-pc*-*), runs the
confirmatory statistics of analysis/prereg_confirmatory.py on them, and applies its decision rule (Holm over the eight
hypotheses, every run, the smallest effects of interest), in the configuration's runs (prereg_confirmatory.CONFIGS:
`recommended`, the two gpt-oss runs), with the Qwen3-14B replication's decisions from the same data sets. Reported per hypothesis:
P(confirmed), P(disconfirmed), P(inconclusive); per run: P(supports), P(contradicts), the median estimate, and at the
pilot's rates the median half-width of the 95% interval (from the first PRECISION_REPS data sets).

How a data set is drawn (a nonparametric bootstrap over the unit the statistic clusters on):
- gpt-oss at low effort has two samples per pilot item (the repeat runs, PR #51): units (items, bases or sets) are
  resampled with both samples together, so the within-item dependence is the pilot's own.
- Qwen3 with thinking has one sample per pilot item. Its second sample copies the first with probability RHO (0.3:
  between gpt-oss low's recurrence of wrong answers, 0.23-0.41, and Qwen3 direct's per-item stickiness, 0.45-1;
  docs/PER_ITEM_LIKELIHOOD.md §5), and is otherwise the first sample of another unit of the same kind.
- H2b (I E6) and H5b (the fewest-colours twins) have no pilot data: no model has answered those items. They are
  simulated under stated scenarios: H2b with each run's C E1 rates (first fit in the listing order where it is also
  the answer order, in the listing order where it is not, in the answer order) moved onto I E6's two cells; H5b with
  each run's pilot success rate on the k = 3 graphs and a fewest-colours success rate set to give a chosen Delta.

Null scenarios (the effect absent or below the smallest effect of interest) show how often each rule disconfirms:
H1 FF-LIST share 0.05; H2a copy labels shuffled within base and sample; H2b no answer-order effect; H2c the listing
and answer fingerprints swapped at random on the crossed copies; H3 greedy flags
redrawn from the rank null; H4 I and I+R swapped at random within pair; H5a control give-ups thinned to 0.3 of the
stuck rate; H5b Delta = -0.2 and -0.4.
"""

from __future__ import annotations

import argparse
import gzip
import importlib.util
import json
import math
import sys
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
OUT = C.OUT
RHO = 0.3
DRAWS = 2000  # relabellings per randomisation test (a Monte Carlo p-value is valid for any number)
PRECISION_REPS = 100  # data sets at the pilot's rates whose 95% intervals are computed
PILOT_RUNS = {  # setting -> (pc20 run, pc40 run); the repeat runs hold both samples
    "gpt-oss-20b low": ("2026-11-19-repeat-pc20-gpt-oss-20b-thinking-low", "2026-11-19-repeat-pc40-gpt-oss-20b-thinking-low"),
    "gpt-oss-120b low": ("2026-11-19-repeat-pc20-gpt-oss-120b-thinking-low", "2026-11-19-repeat-pc40-gpt-oss-120b-thinking-low"),
    "Qwen3-14B thinking": ("2026-11-18-pc20-qwen3-14b-thinking-high", "2026-11-18-pc40-qwen3-14b-thinking-high"),
}
# the pre-registered sizes (data/items/prereg-2026-12-02/MANIFEST.json): units per hypothesis
SIZES = {"H1": 300, "H2a": 80, "H2b": 80, "H2c": 80, "H3": 600, "H4": 80, "H5a": 80, "H5b": 80}
CONFIGS = {name: {"runs": list(runs), "replication": list(C.REPLICATION), "sizes": SIZES} for name, runs in C.CONFIGS.items()}


def load_gz(p: Path) -> list[dict[str, Any]]:
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def pilot_items(item_set: str, name: str) -> list[dict[str, Any]]:
    return load_gz(REPO / "data" / "items" / item_set / f"{name}_dev_s1.jsonl.gz")


def records(run: str) -> dict[tuple[str, int], dict[str, Any]]:
    return C.by_item_sample(load_gz(REPO / "data" / "runs" / run / "scored.jsonl.gz"))


def samples_of(setting: str) -> int:
    return 2 if setting.startswith("gpt-oss") else 1


# --- pilot features per unit ---------------------------------------------------------------------------------------
# Each hypothesis's pilot data become an array with one row per unit and a leading sample axis: x[unit, sample, ...].


def unit_h1(items, recs, n_s):
    """Per item and sample: (wrong colouring, equal to FF-LIST's); per item, whether FF-LIST is wrong and random-order
    first fit's probability of FF-LIST's colouring (prereg_confirmatory.ro_ff_probability)."""
    rows, chance, ff_wrong = [], [], []
    for it in items:
        chi = it["ground_truth"]["chromatic_number"]
        ff = it["predictions"]["FF-LIST"]["answer"]
        ffk = C.answer_key("coloring", ff)
        ffw = len(set(ff.values())) > chi
        ff_wrong.append(ffw)
        chance.append(C.ro_ff_probability(it, ffk) if ffw else 0.0)
        r = []
        for s in range(n_s):
            x = recs.get((it["item_id"], s))
            k = C.key_of(x)
            wrong = k is not None and x.get("correct") is False
            r.append([float(wrong), float(wrong and ffw and k == ffk)])
        rows.append(r)
    return np.array(rows), np.array(chance), np.array(ff_wrong, bool)


def unit_h2a(items, recs, n_s):
    save = C.SAMPLES
    C.SAMPLES = n_s
    try:
        f = C.features_h2a(items, recs)
    finally:
        C.SAMPLES = save
    M = f["M"].reshape(-1, n_s, 3, 3)
    ok = f["ok"].reshape(-1, n_s, 3)
    return M, ok


def unit_h3(items, recs, n_s):
    tables = [C.knapsack_table(it) for it in items]
    rows = []
    for it, t in zip(items, tables):
        r = []
        for s in range(n_s):
            x = recs.get((it["item_id"], s))
            if x and x.get("category") == "ok" and x.get("correct") is False and isinstance(x.get("parsed"), list):
                pk = frozenset(x["parsed"])
                r.append([1.0, float(t["rank"].get(pk, 0)), float(pk in t["greedy"])])
            else:
                r.append([0.0, -1.0, 0.0])
        rows.append(r)
    return np.array(rows), [t["greedy_share_by_rank"] for t in tables]


def unit_h4(items, recs, n_s):
    by = {}
    for it in items:
        if it["cell"] in ("ENT/I", "ENT/I+R"):
            by.setdefault(it["base_hash"], {})[it["cell"].split("/")[1]] = it
    rows = []
    for b, d in sorted(by.items()):
        if set(d) != {"I", "I+R"}:
            continue
        r = []
        for s in range(n_s):
            ri, rr = recs.get((d["I"]["item_id"], s)), recs.get((d["I+R"]["item_id"], s))
            oi = bool(ri) and ri.get("category") == "ok"
            orr = bool(rr) and rr.get("category") == "ok"
            r.append([float(oi), float(orr), float(oi and C.is_textbook(ri)), float(orr and C.is_textbook(rr))])
        rows.append(r)
    return np.array(rows)


def unit_h5(items, recs, n_s):
    """Per set and sample: (ok, IMPOSSIBLE, correct) on the stuck graph and on its control (k = 3)."""
    by = {}
    for it in items:
        if it["cell"] in ("COL/STUCK/vA/eA", "COL/CONTROL/vA/eA"):
            by.setdefault(it["set_id"], {})[it["cell"]] = it
    rows = []
    for sid, d in sorted(by.items()):
        if len(d) != 2:
            continue
        r = []
        for s in range(n_s):
            v = []
            for cell in ("COL/STUCK/vA/eA", "COL/CONTROL/vA/eA"):
                x = recs.get((d[cell]["item_id"], s))
                ok = bool(x) and x.get("category") == "ok"
                v += [float(ok), float(ok and x.get("parsed") == "IMPOSSIBLE"), float(ok and x.get("correct") is True)]
            r.append(v)
        rows.append(r)
    return np.array(rows)


def second_sample(x: np.ndarray, rng: np.random.Generator, strata: np.ndarray | None = None) -> np.ndarray:
    """Give one-sample pilot units a second sample: a copy of the first with probability RHO, else the first sample of
    another unit of the same stratum. x[unit, 1, ...] -> x[unit, 2, ...]."""
    n = x.shape[0]
    strata = np.zeros(n, int) if strata is None else strata
    other = np.empty(n, int)
    for g in np.unique(strata):
        ix = np.flatnonzero(strata == g)
        other[ix] = rng.choice(ix, size=len(ix))
    copy = rng.random(n) < RHO
    s1 = np.where(copy.reshape((-1,) + (1,) * (x.ndim - 2)), x[:, 0], x[other, 0])
    return np.stack([x[:, 0], s1], axis=1)


def resample(n_units: int, size: int, rng: np.random.Generator) -> np.ndarray:
    return rng.integers(0, n_units, size=size)


# --- one simulated run per hypothesis ------------------------------------------------------------------------------


def sim_h1(px, chance, ff_wrong, size, rng, one_sample, null=False, bounds=False):
    ix = resample(len(px), size, rng)
    x = px[ix]
    ch, fw = chance[ix], ff_wrong[ix]
    if one_sample:
        x = second_sample(x, rng, strata=fw.astype(int))
    w = x[..., 0].sum(axis=1)
    o = x[..., 1].sum(axis=1)
    if null:  # thin FF-LIST's matches to a share of 0.05 of the wrong colourings
        theta = o.sum() / max(w.sum(), 1)
        o = rng.binomial(o.astype(int), min(1.0, 0.05 / theta) if theta > 0 else 0.0).astype(float)
    return C.stats_h1({"w": w, "o": o, "ff_wrong": fw, "p_ro_ff": ch}, bounds=bounds)


def sim_h2a(pM, pok, size, rng, one_sample, null=False, null_c=False, draws=DRAWS, bounds=False):
    """pM[unit, sample, copy, fingerprint] and pok[unit, sample, copy] (an ok colouring) from the pilot. Returns the
    H2a and the H2c results of one simulated data set (both are computed from the same C E1 responses)."""
    ix = resample(len(pM), size, rng)
    X = np.concatenate([pM[ix], pok[ix][..., None]], axis=3)  # [unit, sample, copy, 4]: matches and ok, kept together
    if one_sample:
        X = second_sample(X, rng)
    X = X.reshape(-1, 3, 4).copy()
    if null:  # the answer line irrelevant: each (base, sample)'s responses relabelled among the three copies
        perm = np.array(C.PERMS3)[rng.integers(0, 6, size=X.shape[0])]
        X = X[np.arange(X.shape[0])[:, None], perm, :]
    if null_c:  # no preference between the orders: on each crossed copy, the listing and answer columns swapped at random
        for copy, own in ((1, 1), (2, 2)):
            sw = rng.random(X.shape[0]) < 0.5
            a, b = X[sw, copy, 0].copy(), X[sw, copy, own].copy()
            X[sw, copy, 0], X[sw, copy, own] = b, a
    f = {"M": X[..., :3], "ok": X[..., 3]}
    return C.stats_h2a(f, rng=rng, draws=draws, bounds=bounds), C.stats_h2c(f, rng=rng, draws=draws)


def sim_h2b(rates, size, rng, ok_share=0.8, draws=DRAWS, bounds=False):
    """rates: (a, b, c, d) = P(match pi_L fp | L-XORD), P(pi_L fp | L-XORD-OUT), P(pi' fp | L-XORD-OUT),
    P(pi' fp | L-XORD), each among ok colourings, which are ok_share of the responses."""
    a, b, c, d = rates
    n = size * C.SAMPLES
    M = np.zeros((n, 2, 2))
    for ci, (p_l, p_x) in enumerate(((a, d), (b, c))):
        u = rng.random(n)
        okr = rng.random(n) < ok_share
        M[:, ci, 0] = (okr & (u < p_l)).astype(float)
        M[:, ci, 1] = (okr & (u >= p_l) & (u < p_l + p_x)).astype(float)
    f = {"M": M, "ok": np.full((n, 2), ok_share)}
    return C.stats_h2b(f, rng=rng, draws=draws, bounds=bounds)


def sim_h3(px, shares, size, rng, null=False, bounds=False):
    ix = resample(len(px), size, rng)
    x = px[ix]
    wrong = x[..., 0] > 0
    item = np.repeat(np.arange(size)[:, None], x.shape[1], axis=1)[wrong]
    rank = x[..., 1][wrong].astype(int)
    greedy = x[..., 2][wrong]
    sh = [shares[i] for i in ix]
    if null:
        W = len(rank)
        rr, cc = np.unique(rank, return_counts=True)
        p_rank = {int(r): c / W for r, c in zip(rr, cc)}
        q = np.array([sum(pr * sh[i].get(rk, 0.0) for rk, pr in p_rank.items() if rk > 0) for i in item])
        greedy = (rng.random(W) < q).astype(float)
    f = {"item": item, "rank": rank, "greedy": greedy, "shares": sh, "n_items": size}
    return C.stats_h3(f, bounds=bounds)


def sim_h4(px, size, rng, one_sample, null=False, draws=DRAWS, bounds=False):
    ix = resample(len(px), size, rng)
    x = px[ix]
    if one_sample:
        x = second_sample(x, rng)
    if null:
        swap = rng.random(x.shape[:2]) < 0.5
        x = x.copy()
        x[..., [2, 3]] = np.where(swap[..., None], x[..., [3, 2]], x[..., [2, 3]])
    both = (x[..., 0] > 0) & (x[..., 1] > 0)
    diff = (x[..., 2] - x[..., 3]) * both
    pos, neg = (diff > 0).sum(axis=1).astype(float), (diff < 0).sum(axis=1).astype(float)
    n = both.sum(axis=1).astype(float)
    return C.stats_h4({"d": pos - neg, "n": n, "pos": pos, "neg": neg}, rng=rng, draws=draws, bounds=bounds)


def sim_h5a(px, size, rng, one_sample, null=False, bounds=False):
    ix = resample(len(px), size, rng)
    x = px[ix]
    if one_sample:
        x = second_sample(x, rng)
    x = x.copy()
    if null:  # control give-ups thinned to 0.3 of the stuck rate (the dead-end account)
        r_s = x[..., 1].sum() / max(x[..., 0].sum(), 1)
        r_c = x[..., 4].sum() / max(x[..., 3].sum(), 1)
        keep = min(1.0, 0.3 * r_s / r_c) if r_c > 0 else 1.0
        x[..., 4] = x[..., 4] * (rng.random(x[..., 4].shape) < keep)
    f = {"s": x[..., 1].sum(axis=1), "ns": x[..., 0].sum(axis=1), "c": x[..., 4].sum(axis=1), "nc": x[..., 3].sum(axis=1)}
    return C.stats_h5a(f, bounds=bounds)


def sim_h5b(px, size, rng, one_sample, delta, rho_pair=0.3, bounds=False):
    """k = 3 success from the pilot (stuck and control); fewest-colours success with marginal rate (k = 3 rate - delta)
    per graph type, correlated with the k = 3 outcome of the same graph and sample (phi = rho_pair where possible)."""
    ix = resample(len(px), size, rng)
    x = px[ix]
    if one_sample:
        x = second_sample(x, rng)
    y = np.zeros(size)
    n = np.zeros(size)
    pos = neg = 0
    for col in (2, 5):  # correct on the stuck graph, on the control
        sk = x[..., col]
        r = sk.mean()
        q = float(np.clip(r - delta, 0.0, 1.0))
        # P(F = 1 | K = 1) and P(F = 1 | K = 0) with marginal q and correlation rho_pair (clipped to the feasible range)
        cov = rho_pair * math.sqrt(max(r * (1 - r) * q * (1 - q), 0.0))
        p11 = min(1.0, max(0.0, (q * r + cov) / r)) if r > 0 else q
        p01 = min(1.0, max(0.0, (q - r * p11) / (1 - r))) if r < 1 else q
        sf = (rng.random(sk.shape) < np.where(sk > 0, p11, p01)).astype(float)
        y += (sk - sf).sum(axis=1)
        n += sk.shape[1]
        pos += int((sk > sf).sum())
        neg += int((sk < sf).sum())
    zeros = np.zeros(size)
    n_s = x.shape[1]
    # every pair complete: each set's two graphs have n_s complete pairs each
    return C.stats_h5b({"y": y, "n": n, "k3_stuck": zeros, "few_stuck": zeros, "k3_control": zeros, "few_control": zeros,
                        "pairs_per_graph": np.full(2 * size, float(n_s)), "pos": pos, "neg": neg,
                        "expected_per_question": 2 * size * n_s, "incomplete_k3": 0, "incomplete_fewest": 0}, bounds=bounds)


# --- the simulation ----------------------------------------------------------------------------------------------------


def load_pilot() -> dict[str, Any]:
    c2 = [it for it in pilot_items("pc20", "C_E2") if it["domain"] == "colouring"]
    kn = [it for it in pilot_items("pc20", "C_E2") if it["domain"] == "knapsack"]
    c1 = [it for it in pilot_items("pc20", "C_E1") if it["domain"] == "colouring" and it["cell"].split("/")[1][:2] in ("c2", "c3", "c4")]
    a5 = [it for it in pilot_items("pc20", "AH_E5") if it["cell"] in ("ENT/I", "ENT/I+R")]
    c5 = [it for it in pilot_items("pc40", "C_E5") if it["cell"] in ("COL/STUCK/vA/eA", "COL/CONTROL/vA/eA")]
    out = {}
    for setting, (r20, r40) in PILOT_RUNS.items():
        n_s = samples_of(setting)
        rec20, rec40 = records(r20), records(r40)
        M, ok = unit_h2a(c1, rec20, n_s)
        h3 = unit_h3(kn, rec20, n_s) if setting.startswith("gpt-oss") else None
        out[setting] = {"one_sample": n_s == 1, "h1": unit_h1(c2, rec20, n_s), "h2a": M, "h2a_ok": ok, "h3": h3,
                        "h4": unit_h4(a5, rec20, n_s), "h5": unit_h5(c5, rec40, n_s)}
        # H2b scenario rates from C E1: first fit in the listing order on c2 (listing = answer), on c4 (listing only),
        # first fit in c4's answer order on c4, and on c2 (where it is not shown)
        out[setting]["h2b_rates"] = (float(M[:, :, 2, 2].mean()), float(M[:, :, 0, 2].mean()),
                                     float(M[:, :, 0, 0].mean()), float(M[:, :, 2, 0].mean()))
    return out


def one_replicate(pilot, cfg_name: str, rng, scenario: dict[str, Any], bounds: bool = False) -> dict[str, dict[str, Any]]:
    cfg = CONFIGS[cfg_name]
    sizes, runs = cfg["sizes"], cfg["runs"] + cfg["replication"]
    res: dict[str, dict[str, Any]] = {h: {} for h in C.HYPOTHESES}
    for s in runs:
        P = pilot[s]
        one = P["one_sample"]
        res["H1"][s] = sim_h1(*P["h1"], sizes["H1"], rng, one, null=scenario.get("H1") == "null", bounds=bounds)
        res["H2a"][s], res["H2c"][s] = sim_h2a(P["h2a"], P["h2a_ok"], sizes["H2a"], rng, one, null=scenario.get("H2a") == "null",
                                               null_c=scenario.get("H2c") == "null", bounds=bounds)
        rates = P["h2b_rates"]
        if scenario.get("H2b") == "null":
            rates = (rates[1], rates[1], rates[2], rates[2])
        elif scenario.get("H2b") == "half":
            rates = tuple(r / 2 for r in rates)
        res["H2b"][s] = sim_h2b(rates, sizes["H2b"], rng, ok_share=scenario.get("H2b_ok", 0.8), bounds=bounds)
        if s in C.GPT_OSS and s in cfg["runs"]:
            res["H3"][s] = sim_h3(*P["h3"], sizes["H3"], rng, null=scenario.get("H3") == "null", bounds=bounds)
        res["H4"][s] = sim_h4(P["h4"], sizes["H4"], rng, one, null=scenario.get("H4") == "null", bounds=bounds)
        res["H5a"][s] = sim_h5a(P["h5"], sizes["H5a"], rng, one, null=scenario.get("H5a") == "null", bounds=bounds)
        res["H5b"][s] = sim_h5b(P["h5"], sizes["H5b"], rng, one, delta=scenario.get("H5b_delta", 0.0), bounds=bounds)
    return res


def half_widths(h: str, r: dict[str, Any]) -> list[float]:
    """Half the width of the 95% interval(s): for H5a, r_C's and the contrast's."""
    cis = [r.get("r_control_ci95"), r.get("contrast_ci95")] if h == "H5a" else [r.get("ci95")]
    out = []
    for ci in cis:
        ok = ci and None not in ci and all(math.isfinite(v) for v in ci)
        out.append((ci[1] - ci[0]) / 2 if ok else float("nan"))
    return out


def simulate(pilot, cfg_name: str, scenario: dict[str, Any], reps: int, seed: int, precision: bool = False) -> dict[str, Any]:
    """`reps` data sets of the configuration under the scenario; with precision, the first PRECISION_REPS also get
    their 95% intervals."""
    cfg = CONFIGS[cfg_name]
    rng = np.random.default_rng(seed)
    tallies = {h: {"confirmed": 0, "disconfirmed": 0, "inconclusive": 0} for h in C.HYPOTHESES}
    rep_tallies = {h: {"supports": 0, "contradicts": 0, "inconclusive": 0, "holds_in_both_families": 0}
                   for h in C.REPLICATION_HYPOTHESES}
    per_run = {h: {s: {"supports": 0, "contradicts": 0, "est": [], "hw": []}
                   for s in C.runs_of(h, cfg_name) + (cfg["replication"] if h in C.REPLICATION_HYPOTHESES else [])}
               for h in C.HYPOTHESES}
    for i in range(reps):
        with_bounds = precision and i < PRECISION_REPS
        res = one_replicate(pilot, cfg_name, rng, scenario, bounds=with_bounds)
        conf = {h: {s: r for s, r in d.items() if s in cfg["runs"]} for h, d in res.items()}
        dec = C.decide(conf, cfg_name)
        rep_res = {h: res[h].get(cfg["replication"][0]) for h in C.REPLICATION_HYPOTHESES} if cfg["replication"] else {}
        rep_dec = C.replication_decisions(rep_res, dec) if cfg["replication"] else {}
        for h in C.HYPOTHESES:
            tallies[h][dec[h]["decision"]] += 1
            thr = dec[h]["holm"]["threshold"]
            for s, r in res[h].items():
                pr = per_run[h][s]
                if s in cfg["runs"]:
                    p = r.get("p")
                    pr["supports"] += int(bool(r.get("evaluable")) and p is not None and math.isfinite(p) and p <= thr
                                          and C.reaches_delta(h, r))
                    pr["contradicts"] += int(C.contradicts(h, r, cfg_name))
                else:  # the replication: its own Holm over seven hypotheses, contradictions at 0.05/7
                    pr["supports"] += int(rep_dec[h]["decision"] == "supports")
                    pr["contradicts"] += int(rep_dec[h]["decision"] == "contradicts")
                e = r["estimate"]
                pr["est"].append(list(e) if isinstance(e, tuple) else [e])
                if with_bounds and h != "H2c":
                    pr["hw"].append(half_widths(h, r))
        for h, d in rep_dec.items():
            rep_tallies[h][d["decision"]] += 1
            rep_tallies[h]["holds_in_both_families"] += int(d["holds_in_both_families"])
    out = {"config": cfg_name, "runs": cfg["runs"], "replication": cfg["replication"], "sizes": cfg["sizes"],
           "scenario": scenario, "reps": reps,
           "decisions": {h: {k: v / reps for k, v in t.items()} for h, t in tallies.items()},
           "replication_decisions": {h: {k: v / reps for k, v in t.items()} for h, t in rep_tallies.items()}, "per_run": {}}
    for h, d in per_run.items():
        out["per_run"][h] = {}
        for s, pr in d.items():
            est = np.array([[np.nan if v is None else v for v in e] for e in pr["est"]], float)
            hw = np.array(pr["hw"], float) if pr["hw"] else None
            med = [float(np.nanmedian(est[:, j])) if np.isfinite(est[:, j]).any() else None for j in range(est.shape[1])]
            out["per_run"][h][s] = {"supports": pr["supports"] / reps, "contradicts": pr["contradicts"] / reps,
                                    "median_estimate": med if h == "H5a" else med[0],
                                    "median_ci95_half_width": (None if hw is None else
                                                               [float(np.nanmedian(hw[:, j])) for j in range(hw.shape[1])]
                                                               if h == "H5a" else float(np.nanmedian(hw[:, 0])))}
    return out


SCENARIOS = {
    "pilot rates": {},
    "H1 null (FF-LIST share 0.05)": {"H1": "null"},
    "H2a null (answer line irrelevant)": {"H2a": "null"},
    "H2c null (no preference between the orders)": {"H2c": "null"},
    "H2b null": {"H2b": "null"},
    "H2b at half the C E1 rates": {"H2b": "half"},
    "H2b, 40% ok colourings": {"H2b_ok": 0.4},
    "H3 null (no greedy pull)": {"H3": "null"},
    "H4 null (I = I+R)": {"H4": "null"},
    "H5a null (control give-ups 0.3 of stuck)": {"H5a": "null"},
    "H5b Delta = +0.10": {"H5b_delta": 0.10},
    "H5b Delta = -0.10": {"H5b_delta": -0.10},
    "H5b Delta = -0.20": {"H5b_delta": -0.20},
    "H5b Delta = -0.40": {"H5b_delta": -0.40},
}


def markdown(all_res: list[dict[str, Any]], pilot_summary: dict[str, Any]) -> str:
    L = ["# Pre-registration 2026-12-02: simulated power and precision", "",
         "Generated by `analysis/prereg_power.py` (see its docstring for how data sets are drawn). Each row is the share of "
         "simulated data sets in which the hypothesis is confirmed / disconfirmed / inconclusive under the full decision "
         "rule (Holm over eight hypotheses, every run, the smallest effect of interest).", ""]
    L += ["## Pilot inputs", "", "```", json.dumps(pilot_summary, indent=1), "```", ""]
    for res in all_res:
        L += [f"## {res['config']}: {res['scenario_name']} ({res['reps']} data sets)", "",
              "| Hypothesis | confirmed | disconfirmed | inconclusive |", "|---|---|---|---|"]
        for h, d in res["decisions"].items():
            L.append(f"| {h} | {d['confirmed']:.2f} | {d['disconfirmed']:.2f} | {d['inconclusive']:.2f} |")
        if res.get("replication_decisions"):
            L += ["", f"The replication ({', '.join(res['replication'])}; own Holm over seven hypotheses, contradiction at 0.05/7):",
                  "", "| Hypothesis | supports | contradicts | inconclusive | holds in both families |", "|---|---|---|---|---|"]
            for h, d in res["replication_decisions"].items():
                L.append(f"| {h} | {d['supports']:.2f} | {d['contradicts']:.2f} | {d['inconclusive']:.2f} | "
                         f"{d['holds_in_both_families']:.2f} |")
        L += ["", "| Hypothesis | run | P(supports) | P(contradicts) | median estimate | median 95% CI half-width |",
              "|---|---|---|---|---|---|"]
        for h, d in res["per_run"].items():
            for s, r in d.items():
                L.append(f"| {h} | {s} | {r['supports']:.2f} | {r['contradicts']:.2f} | {fmt3(r['median_estimate'])} | "
                         f"{fmt3(r.get('median_ci95_half_width'))} |")
        L.append("")
    return "\n".join(L)


def fmt3(x: Any) -> str:
    if isinstance(x, list):
        return " / ".join(fmt3(v) for v in x)
    return "–" if x is None or (isinstance(x, float) and not math.isfinite(x)) else f"{x:.3f}"


def pilot_summary(pilot) -> dict[str, Any]:
    out = {}
    for s, P in pilot.items():
        x, ch, _ = P["h1"]
        h5 = P["h5"]
        out[s] = {"H1_ff_share_of_wrong": round(float(x[..., 1].sum() / max(x[..., 0].sum(), 1)), 3),
                  "H1_wrong_per_item": round(float(x[..., 0].mean()), 3),
                  "H2b_scenario_rates(a,b,c,d)": [round(r, 3) for r in P["h2b_rates"]],
                  "H5_stuck_giveup": round(float(h5[..., 1].sum() / max(h5[..., 0].sum(), 1)), 3),
                  "H5_control_giveup": round(float(h5[..., 4].sum() / max(h5[..., 3].sum(), 1)), 3),
                  "H5_k3_correct_stuck": round(float(h5[..., 2].mean()), 3),
                  "H5_k3_correct_control": round(float(h5[..., 5].mean()), 3),
                  "samples_per_pilot_item": 1 if P["one_sample"] else 2}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reps", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=20261202)
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS))
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--merge", type=Path, nargs="+",
                    help="combine the power.json files of runs split by --scenarios (a scenario in a later file replaces it)")
    a = ap.parse_args(argv)
    if a.merge:
        parts = [json.loads((d / "power.json").read_text()) for d in a.merge]
        order = {(c, n): i for i, (c, n) in enumerate((c, n) for c in CONFIGS for n in SCENARIOS)}
        latest = {(r["config"], r["scenario_name"]): r for p in parts for r in p["results"]}  # a later part wins
        res = sorted(latest.values(), key=lambda r: order[(r["config"], r["scenario_name"])])
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "power.json").write_text(json.dumps({"pilot": parts[0]["pilot"], "results": res}, indent=1) + "\n")
        (a.out / "power.md").write_text(markdown(res, parts[0]["pilot"]))
        return 0
    pilot = load_pilot()
    summ = pilot_summary(pilot)
    all_res = []
    for cfg in a.configs:
        for i, name in enumerate(a.scenarios):
            if cfg != "recommended" and name != "pilot rates":
                continue  # any other configuration is simulated at the pilot rates only
            r = simulate(pilot, cfg, SCENARIOS[name], a.reps, a.seed + i, precision=name == "pilot rates")
            r["scenario_name"] = name
            all_res.append(r)
            print(f"{cfg} / {name}: " + ", ".join(f"{h} {d['confirmed']:.2f}/{d['disconfirmed']:.2f}" for h, d in r["decisions"].items()),
                  flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "power.json").write_text(json.dumps(C.jsonable({"pilot": summ, "results": all_res}), indent=1) + "\n")
    (a.out / "power.md").write_text(markdown(all_res, summ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
