"""Confirmatory analysis of the 2026-12-02 pre-registered rerun (docs/preregistration/2026-12-02-rerun.md, §3).

    python analysis/prereg_confirmatory.py                        # writes analysis/out/prereg_2026_12_02/confirmatory.{json,md}
    python analysis/prereg_confirmatory.py --runs-root DIR --out DIR

Written and committed before any data were collected, and frozen with the pre-registration at the git tag
prereg-2026-12-02. It reads the frozen item files (data/items/prereg-2026-12-02/, checked against MANIFEST.json) and
the scored records of the four confirmatory runs, data/runs/<date>-prereg-<model>-<condition>/scored.jsonl.gz, one run
per setting (SETTINGS). No API calls.

Eight confirmatory hypotheses, each predicted in every run (each model at its setting), each tested in every run and
decided by one rule (docs/preregistration/2026-12-02-rerun.md §3.9):

- a run SUPPORTS h when its one-sided test of the no-effect value THETA0[h] rejects at h's Holm level and its point
  estimate reaches the smallest effect of interest DELTA[h];
- a run CONTRADICTS h when its one-sided upper confidence bound at level 1 - ALPHA_DIS[h] is below DELTA[h];
- h is CONFIRMED when Holm rejects h (its p-value is the largest of its runs' p-values: an intersection-union test)
  and every run's estimate reaches DELTA[h]; DISCONFIRMED when any evaluable run contradicts it; otherwise
  INCONCLUSIVE. The two are exclusive: a confirmed h has every estimate >= DELTA, a contradicting run an upper bound
  below it.

Holm runs over the eight hypothesis-level p-values at familywise ALPHA = 0.05. A contradiction needs the upper bound at
ALPHA / (8 x the number of runs of h), Bonferroni over hypotheses and runs, because any one run can disconfirm.

The statistics (each run separately; clusters as named):

H1  C E2 colouring. theta = wrong colourings equal to first fit in the listed order (FF-LIST, as partitions) / all
    wrong colourings. Null: random-order first fit (the stored RO-FF distribution), whose expected count is summed over
    the wrong colourings on items where FF-LIST is wrong (the evidence report's chance level); p = P(Poisson-binomial
    >= observed). SE: ratio estimator, items as clusters. DELTA 0.10.
H2a C E1 colouring, copies c2 (answer in the listing order), c3 (label order), c4 (random order); same graph, labels
    and listing. Answer-order index per (base, sample): for each crossed copy x in {c3, c4}, the gain of first fit in
    x's answer order on x over c2, plus the loss of first fit in the listing order on x against c2; averaged over the
    two copies. 0 when the answer line changes nothing. p: the copy labels permuted at random within each base, the
    same permutation for both samples (exact under exchangeable copies), 20,000 draws. SE: bases as clusters. DELTA 0.10.
H2b I E6, L-XORD (statements in pi', answer line in pi_L) against L-XORD-OUT (both in pi'). Index per (base, sample):
    [L-XORD - L-XORD-OUT] matches to first fit in pi_L (the base's LIST fingerprint) + [L-XORD-OUT - L-XORD] matches
    to the listing order's colouring under pi' (DPLL-LIST in pi'). p: one random sign flip per base. DELTA 0.10.
H2c C E1 crossed copies c3 and c4 (the evidence report's §3.4 count). s = responses equal to first fit in the answer
    order / those equal to first fit in the answer order or in the listing order. Null s = 0.5 (no preference between
    the two orders); z test, bases as clusters (ratio estimator). THETA0 = DELTA = 0.5: a run contradicts when the
    listing order is followed significantly more often than the answer order.
H3  C E2 knapsack (gpt-oss runs only). theta = (wrong packings equal to a greedy member's - the number expected from
    the run's own spread of wrong answers over value ranks, ignoring which packings are greedy) / wrong packings: the
    evidence report's near-optimality null (analysis/findings_checks.py, knapsack_near_optimality). p: z test, items as
    clusters. DELTA 0.05.
H4  A/H E5 entailment, framings I and I+R paired by base and sample (both answers ok). theta = textbook rate under I
    minus under I+R. p: sign flips per base. DELTA 0.10.
H5a C E5 3-colouring, STUCK/vA/eA against its matched CONTROL/vA/eA (k = 3, IMPOSSIBLE allowed; every graph is
    3-colourable). Two predictions, both needed: the control give-up rate r_C > 0.2, and r_C / r_S > 0.5 (most
    give-ups on stuck graphs are not caused by list-order first fit's dead end). p: the larger of the two one-sided
    z tests (log ratio by the delta method), sets as clusters. THETA0 = DELTA = (0.2, 0.5).
H5b The same graphs with their fewest-colours twins: Delta = P(correct | colours 1..3 given) - P(optimal | as few as
    possible), paired by graph and sample. Non-inferiority: Delta > -0.10 (stating the target does not lower success,
    as it should if a give-up is the end of the same search). p: z test, sets as clusters. THETA0 = DELTA = -0.10.

Evaluability (a run that fails it neither supports nor contradicts; h is then at best inconclusive): H1 >= 30 wrong
colourings; H2a, H2b >= 30 bases and >= half the responses ok colourings; H2c >= 20 responses equal to either first
fit; H3 >= 40 wrong packings; H4 >= 30 pairs;
H5a >= 20 ok answers in each cell and a stuck give-up rate above 0 (else only r_C can contradict); H5b >= 30 pairs.

Everything a run's records cannot settle is reported, not imputed: an item with no record, or a record that is not ok,
counts as no match (H1 and H3 count only ok wrong answers; H4 only pairs with both answers ok; H5a only ok answers).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from reasoning_heuristics.heuristics.answers import answer_key  # noqa: E402
from reasoning_heuristics.heuristics.tasks import load_task  # noqa: E402

ITEMS = REPO / "data" / "items" / "prereg-2026-12-02"
OUT = REPO / "analysis" / "out" / "prereg_2026_12_02"

ALPHA = 0.05
HYPOTHESES = ["H1", "H2a", "H2b", "H2c", "H3", "H4", "H5a", "H5b"]
K = len(HYPOTHESES)
GPT_OSS = ["gpt-oss-20b low", "gpt-oss-120b low"]
QWEN3 = ["Qwen3-14B thinking", "Qwen3-32B thinking"]
ALL_RUNS = GPT_OSS + QWEN3
# setting -> the run directory's name pattern (data/runs/<date>-prereg-<model>-<condition>)
SETTINGS = {
    "gpt-oss-20b low": "*-prereg-gpt-oss-20b-thinking-low",
    "gpt-oss-120b low": "*-prereg-gpt-oss-120b-thinking-low",
    "Qwen3-14B thinking": "*-prereg-qwen3-14b-thinking-high",
    "Qwen3-32B thinking": "*-prereg-qwen3-32b-thinking-high",
}
EXPECTED = {  # what each run must be: model, condition label, samples per item (deviations are reported)
    "gpt-oss-20b low": ("openai/gpt-oss-20b", "thinking-low"),
    "gpt-oss-120b low": ("openai/gpt-oss-120b", "thinking-low"),
    "Qwen3-14B thinking": ("qwen/qwen3-14b", "thinking-high"),
    "Qwen3-32B thinking": ("qwen/qwen3-32b", "thinking-high"),
}
SAMPLES = 2
RUNS_OF = {h: (GPT_OSS if h == "H3" else ALL_RUNS) for h in HYPOTHESES}
SETS_OF = {"H1": "C_E2-COL", "H2a": "C_E1-COL", "H2b": "I_E6-L", "H2c": "C_E1-COL", "H3": "C_E2-KNAP", "H4": "AH_E5-ENT",
           "H5a": "C_E5-COL", "H5b": "C_E5-COL"}
THETA0 = {"H1": None, "H2a": 0.0, "H2b": 0.0, "H2c": 0.5, "H3": 0.0, "H4": 0.0, "H5a": (0.2, 0.5), "H5b": -0.10}
DELTA = {"H1": 0.10, "H2a": 0.10, "H2b": 0.10, "H2c": 0.5, "H3": 0.05, "H4": 0.10, "H5a": (0.2, 0.5), "H5b": -0.10}
ALPHA_DIS = {h: ALPHA / (K * len(RUNS_OF[h])) for h in HYPOTHESES}
PERMUTATIONS = 20_000
PERM_SEED = 20261202


def z_of(p: float) -> float:
    """The standard normal quantile of 1 - p."""
    from statistics import NormalDist
    return NormalDist().inv_cdf(1 - p)


def norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def z_pvalue(est: float, theta0: float, se: float) -> float:
    """One-sided p of est > theta0 by a z test; a zero SE (every unit identical) gives 0 or 1."""
    if not (math.isfinite(est) and math.isfinite(se)):
        return float("nan")
    if se == 0:
        return 0.0 if est > theta0 else 1.0
    return norm_sf((est - theta0) / se)


# --- loading -----------------------------------------------------------------------------------------------


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_items(item_dir: Path = ITEMS) -> tuple[dict[str, dict[str, Any]], dict[str, str], list[str]]:
    """item_id -> item, item_id -> set name, and every mismatch with MANIFEST.json (a deviation)."""
    m = json.loads((item_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    items, set_of, problems = {}, {}, []
    for name, e in m["sets"].items():
        p = item_dir / e["file"]
        if sha256_file(p) != e["sha256"]:
            problems.append(f"{e['file']}: SHA-256 differs from MANIFEST.json")
        for line in gzip.open(p, "rt", encoding="utf-8"):
            if line.strip():
                it = json.loads(line)
                items[it["item_id"]] = it
                set_of[it["item_id"]] = name
    return items, set_of, problems


def find_runs(runs_root: Path) -> dict[str, Path | None]:
    out = {}
    for setting, pat in SETTINGS.items():
        hits = sorted(d for d in runs_root.glob(pat) if (d / "scored.jsonl.gz").exists())
        if len(hits) > 1:
            raise SystemExit(f"{setting}: more than one run matches {pat}: {[h.name for h in hits]}")
        out[setting] = hits[0] if hits else None
    return out


def load_records(run_dir: Path) -> list[dict[str, Any]]:
    with gzip.open(run_dir / "scored.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def run_deviations(setting: str, run_dir: Path, item_dir: Path = ITEMS) -> list[str]:
    """What differs from the pre-registered run: model, condition, samples, item files, status."""
    man = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    model, label = EXPECTED[setting]
    out = []
    if man.get("model_requested") != model:
        out.append(f"model {man.get('model_requested')} (pre-registered {model})")
    if (man.get("condition") or {}).get("label") != label:
        out.append(f"condition {(man.get('condition') or {}).get('label')} (pre-registered {label})")
    if man.get("samples_per_item") != SAMPLES:
        out.append(f"{man.get('samples_per_item')} samples per item (pre-registered {SAMPLES})")
    if man.get("status") != "complete":
        out.append(f"status {man.get('status')}")
    files = (man.get("items") or {}).get("files") or {}
    mm = json.loads((item_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    want = {f"data/items/{item_dir.name}/{e['file']}": e["sha256"] for e in mm["sets"].values()}
    for f, h in files.items():
        if f in want and want[f] != h:
            out.append(f"item file {f} hashed differently at run time")
        if f not in want:
            out.append(f"item file {f} is not one of the frozen sets")
    return out


def by_item_sample(records: list[dict[str, Any]]) -> dict[tuple[str, int], dict[str, Any]]:
    out = {}
    for r in records:
        out[(r["item_id"], int(r.get("sample", 0)))] = r
    return out


def key_of(r: dict[str, Any] | None) -> str | None:
    """The response's answer as a partition key, when it is an ok colouring (else None: no match with anything)."""
    if not r or r.get("category") != "ok" or not isinstance(r.get("parsed"), dict):
        return None
    return r.get("answer_key") or answer_key("coloring", r["parsed"])


def pred_key(it: dict[str, Any], label: str) -> str | None:
    a = it["predictions"][label]["answer"]
    return None if a is None or isinstance(a, str) else answer_key("coloring", a)


def cell_items(items: dict[str, dict[str, Any]], set_of: dict[str, str], name: str) -> list[dict[str, Any]]:
    return [it for iid, it in items.items() if set_of.get(iid) == name]


# --- common statistics ---------------------------------------------------------------------------------------


def ratio_se(num: np.ndarray, den: np.ndarray) -> tuple[float, float]:
    """Ratio estimator sum(num)/sum(den) over clusters, with its linearised cluster-robust SE."""
    D = den.sum()
    if D <= 0:
        return float("nan"), float("nan")
    est = num.sum() / D
    n = len(num)
    if n < 2:
        return float(est), float("nan")
    u = num - est * den
    return float(est), float(math.sqrt(n / (n - 1) * (u ** 2).sum()) / D)


def mean_se(x: np.ndarray) -> tuple[float, float]:
    n = len(x)
    if n == 0:
        return float("nan"), float("nan")
    m = float(x.mean())
    return m, (float(x.std(ddof=1) / math.sqrt(n)) if n > 1 else float("nan"))


def bounds(est: float, se: float, h: str) -> dict[str, float]:
    """95% two-sided interval (reported) and the one-sided upper bound that decides a contradiction."""
    if not (math.isfinite(est) and math.isfinite(se)):
        return {"ci95": [None, None], "ucb_dis": None}
    z95, zd = 1.959963984540054, z_of(ALPHA_DIS[h])
    return {"ci95": [est - z95 * se, est + z95 * se], "ucb_dis": est + zd * se}


def poisson_binomial_sf(ps: list[float], k: int) -> float:
    """P(sum of independent Bernoulli(ps) >= k), exactly."""
    if k <= 0:
        return 1.0
    dist = np.zeros(len(ps) + 2)
    dist[0] = 1.0
    for p in ps:
        dist[1:] = dist[1:] * (1 - p) + dist[:-1] * p
        dist[0] *= 1 - p
    return float(min(1.0, max(0.0, dist[k:].sum())))


def perm_pvalue(A: np.ndarray, groups: int, rng: np.random.Generator, draws: int = PERMUTATIONS) -> float:
    """One-sided Monte Carlo p-value for mean(A[:, 0]) (the observed labelling) against the labellings in A's columns.

    A has one row per exchangeable unit and one column per relabelling of that unit (column 0 is the observed one);
    under the null every column is equally likely. p = (1 + #{draws >= observed}) / (1 + draws)."""
    n = A.shape[0]
    if n == 0:
        return float("nan")
    obs = A[:, 0].mean()
    idx = rng.integers(0, groups, size=(draws, n))
    sims = A[np.arange(n)[None, :], idx].mean(axis=1)
    return float((1 + (sims >= obs - 1e-12).sum()) / (1 + draws))


# --- H1: first fit in the listed order, C E2 colouring -------------------------------------------------------


def features_h1(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """Per item: wrong colourings, those equal to FF-LIST's, and (on items where FF-LIST is wrong) RO-FF's probability
    of FF-LIST's colouring for each wrong colouring there."""
    w, o, p_list = [], [], []
    for it in items:
        chi = it["ground_truth"]["chromatic_number"]
        ff = it["predictions"]["FF-LIST"]["answer"]
        ffk = answer_key("coloring", ff)
        ff_wrong = len(set(ff.values())) > chi
        p_ro = it["predictions"]["RO-FF (C3)"]["distribution"].get(ffk, 0.0) if ff_wrong else 0.0
        wi = oi = 0
        for s in range(SAMPLES):
            r = recs.get((it["item_id"], s))
            k = key_of(r)
            if k is None or r.get("correct") is not False:
                continue
            wi += 1
            oi += int(ff_wrong and k == ffk)
            if ff_wrong:
                p_list.append(p_ro)
        w.append(wi)
        o.append(oi)
    return {"w": np.array(w, float), "o": np.array(o, float), "p_chance": np.array(p_list, float)}


def stats_h1(f: dict[str, np.ndarray]) -> dict[str, Any]:
    W, O = int(f["w"].sum()), int(f["o"].sum())
    keep = f["w"] > 0
    est, se = ratio_se(f["o"][keep], f["w"][keep])
    E = float(f["p_chance"].sum())
    p = poisson_binomial_sf(list(f["p_chance"]), O) if W else float("nan")
    return {"estimate": est, "se": se, "p": p, "n_wrong": W, "matches": O, "chance_expected": E,
            "evaluable": W >= 30, **bounds(est, se, "H1")}


# --- H2a / H2b: the answer-order index -----------------------------------------------------------------------


def c_e1_bases(items: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    by: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for it in items:
        by[it["base_hash"]][it["cell"].split("/")[1][:2]] = it
    return {b: d for b, d in by.items() if set(d) == {"c2", "c3", "c4"}}


def features_h2a(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """M[unit, copy, fingerprint] for every (base, sample): copies (c2, c3, c4), fingerprints (listing, c3's answer
    order = labels, c4's answer order = random); and whether each response is an ok colouring."""
    M, ok = [], []
    for b, d in sorted(c_e1_bases(items).items()):
        fl = pred_key(d["c2"], "FF-LIST")
        if not (fl == pred_key(d["c3"], "FF-LIST") == pred_key(d["c4"], "FF-LIST") == pred_key(d["c2"], "FF-OUT (AR)")):
            raise ValueError(f"C E1 base {b}: FF-LIST differs across c2-c4")
        fps = (fl, pred_key(d["c3"], "FF-OUT (AR)"), pred_key(d["c4"], "FF-OUT (AR)"))
        if len(set(fps)) != 3:
            raise ValueError(f"C E1 base {b}: the three first-fit colourings are not distinct")
        for s in range(SAMPLES):
            m = np.zeros((3, 3))
            okr = np.zeros(3)
            for ci, c in enumerate(("c2", "c3", "c4")):
                k = key_of(recs.get((d[c]["item_id"], s)))
                okr[ci] = k is not None
                for fi, fp in enumerate(fps):
                    m[ci, fi] = float(k is not None and k == fp)
            M.append(m)
            ok.append(okr)
    return {"M": np.array(M).reshape(-1, 3, 3), "ok": np.array(ok).reshape(-1, 3), "samples": SAMPLES}


def index_h2a(M: np.ndarray) -> np.ndarray:
    """The answer-order index of each unit, from M[unit, copy (c2, c3, c4), fingerprint (L, lambda, R)]."""
    d3 = (M[:, 1, 1] - M[:, 0, 1]) + (M[:, 0, 0] - M[:, 1, 0])
    d4 = (M[:, 2, 2] - M[:, 0, 2]) + (M[:, 0, 0] - M[:, 2, 0])
    return (d3 + d4) / 2


PERMS3 = list(itertools.permutations(range(3)))


def stats_h2a(f: dict[str, np.ndarray], rng: np.random.Generator | None = None, draws: int = PERMUTATIONS) -> dict[str, Any]:
    M, ok = f["M"], f["ok"]
    n_units = M.shape[0]
    bases = n_units // SAMPLES
    A = np.stack([index_h2a(M[:, list(p), :]) for p in PERMS3], axis=1)  # column 0 is the identity
    # one permutation per base, the same for both samples: valid even if a prompt's two samples are dependent
    A_b = A.reshape(bases, SAMPLES, len(PERMS3)).mean(axis=1) if bases else np.zeros((0, len(PERMS3)))
    a_b = A_b[:, 0]
    est, se = mean_se(a_b)
    rng = rng or np.random.default_rng(PERM_SEED)
    p = perm_pvalue(A_b, len(PERMS3), rng, draws)
    ok_share = float(ok.mean()) if ok.size else float("nan")
    comp = {"listing_fp_on_c2": float(M[:, 0, 0].mean()) if n_units else None,
            "listing_fp_on_c3_c4": float(M[:, 1:, 0].mean()) if n_units else None,
            "answer_fp_on_own_copy": float((M[:, 1, 1] + M[:, 2, 2]).mean() / 2) if n_units else None,
            "answer_fp_on_c2": float((M[:, 0, 1] + M[:, 0, 2]).mean() / 2) if n_units else None}
    return {"estimate": est, "se": se, "p": p, "bases": bases, "ok_colouring_share": ok_share, "components": comp,
            "evaluable": bases >= 30 and ok_share >= 0.5, **bounds(est, se, "H2a")}


def stats_h2c(f: dict[str, np.ndarray]) -> dict[str, Any]:
    """On the crossed copies (c3, c4): the share of responses equal to first fit in the answer order among those equal
    to first fit in the answer order or in the listing order (the evidence report's §3.4 count). Bases as clusters."""
    M = f["M"]
    n_units = M.shape[0]
    bases = n_units // SAMPLES
    out = (M[:, 1, 1] + M[:, 2, 2]).reshape(bases, SAMPLES).sum(axis=1) if bases else np.array([])
    lst = (M[:, 1, 0] + M[:, 2, 0]).reshape(bases, SAMPLES).sum(axis=1) if bases else np.array([])
    est, se = ratio_se(out, out + lst)
    n_match = int((out + lst).sum())
    p = z_pvalue(est, THETA0["H2c"], se)
    return {"estimate": est, "se": se, "p": p, "answer_order_matches": int(out.sum()), "listing_order_matches": int(lst.sum()),
            "evaluable": n_match >= 20, **bounds(est, se, "H2c")}


def features_h2b(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """M[unit, copy (L-XORD, L-XORD-OUT), fingerprint (first fit in pi_L, the listing order's colouring under pi')]."""
    by: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for it in items:
        by[it["base_hash"]][it["cell"]] = it
    M, ok = [], []
    for b, d in sorted(by.items()):
        if set(d) != {"L-XORD", "L-XORD-OUT"}:
            continue
        f_l = pred_key(d["L-XORD"], "FF-OUT (C1)")
        f_x = pred_key(d["L-XORD-OUT"], "DPLL-LIST (D)")
        if f_l != d["L-XORD"]["params"]["fingerprints"]["LIST"] or f_x != pred_key(d["L-XORD"], "DPLL-LIST (D)") or f_l == f_x:
            raise ValueError(f"I E6 base {b}: fingerprints are not the design's")
        for s in range(SAMPLES):
            m = np.zeros((2, 2))
            okr = np.zeros(2)
            for ci, c in enumerate(("L-XORD", "L-XORD-OUT")):
                k = key_of(recs.get((d[c]["item_id"], s)))
                okr[ci] = k is not None
                m[ci, 0] = float(k is not None and k == f_l)
                m[ci, 1] = float(k is not None and k == f_x)
            M.append(m)
            ok.append(okr)
    return {"M": np.array(M).reshape(-1, 2, 2), "ok": np.array(ok).reshape(-1, 2)}


def index_h2b(M: np.ndarray) -> np.ndarray:
    return (M[:, 0, 0] - M[:, 1, 0]) + (M[:, 1, 1] - M[:, 0, 1])


def stats_h2b(f: dict[str, np.ndarray], rng: np.random.Generator | None = None, draws: int = PERMUTATIONS) -> dict[str, Any]:
    M, ok = f["M"], f["ok"]
    n_units = M.shape[0]
    bases = n_units // SAMPLES
    a = index_h2b(M)
    a_b = a.reshape(bases, SAMPLES).mean(axis=1) if bases else np.array([])
    est, se = mean_se(a_b)
    rng = rng or np.random.default_rng(PERM_SEED + 1)
    p = perm_pvalue(np.stack([a_b, -a_b], axis=1), 2, rng, draws)  # one sign flip per base, both samples together
    ok_share = float(ok.mean()) if ok.size else float("nan")
    comp = {"pi_L_fp_on_L-XORD": float(M[:, 0, 0].mean()) if n_units else None,
            "pi_L_fp_on_L-XORD-OUT": float(M[:, 1, 0].mean()) if n_units else None,
            "pi_prime_fp_on_L-XORD-OUT": float(M[:, 1, 1].mean()) if n_units else None,
            "pi_prime_fp_on_L-XORD": float(M[:, 0, 1].mean()) if n_units else None}
    return {"estimate": est, "se": se, "p": p, "bases": bases, "ok_colouring_share": ok_share, "components": comp,
            "evaluable": bases >= 30 and ok_share >= 0.5, **bounds(est, se, "H2b")}


# --- H3: greedy packings beyond near-optimality, C E2 knapsack ----------------------------------------------


def knapsack_table(it: dict[str, Any]) -> dict[str, Any]:
    """Every feasible packing with its dense value rank (1 = optimal), and the greedy members' packings (as in
    analysis/findings_checks.py: every member but EXACT whose answer is a packing)."""
    kn = load_task(it["instance"]).knapsack
    names = list(kn.names)
    vals, wts = dict(zip(names, kn.values)), dict(zip(names, kn.weights))
    feas = {}
    for k in range(len(names) + 1):
        for combo in itertools.combinations(names, k):
            if sum(wts[n] for n in combo) <= kn.capacity:
                feas[frozenset(combo)] = sum(vals[n] for n in combo)
    distinct = sorted(set(feas.values()), reverse=True)
    rank_of_value = {v: i + 1 for i, v in enumerate(distinct)}
    rank = {s: rank_of_value[v] for s, v in feas.items()}
    greedy = {frozenset(p["answer"]) for m, p in it["predictions"].items() if m != "EXACT" and isinstance(p.get("answer"), list)}
    by_rank: dict[int, list[frozenset]] = defaultdict(list)
    for s, r in rank.items():
        by_rank[r].append(s)
    share = {r: sum(s in greedy for s in packs) / len(packs) for r, packs in by_rank.items()}
    return {"rank": rank, "greedy": greedy, "greedy_share_by_rank": share}


def features_h3(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]],
                tables: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Per wrong packing: its item's index, its value rank (0 = infeasible) and whether it is a greedy packing; and per
    item, the share of greedy packings at each rank."""
    tables = tables or {it["item_id"]: knapsack_table(it) for it in items}
    item_ix, rank, greedy = [], [], []
    shares = []
    for i, it in enumerate(items):
        t = tables[it["item_id"]]
        shares.append(t["greedy_share_by_rank"])
        for s in range(SAMPLES):
            r = recs.get((it["item_id"], s))
            if not r or r.get("category") != "ok" or r.get("correct") is not False or not isinstance(r.get("parsed"), list):
                continue
            pk = frozenset(r["parsed"])
            item_ix.append(i)
            rank.append(t["rank"].get(pk, 0))
            greedy.append(float(pk in t["greedy"]))
    return {"item": np.array(item_ix, int), "rank": np.array(rank, int), "greedy": np.array(greedy, float),
            "shares": shares, "n_items": len(items)}


def stats_h3(f: dict[str, Any]) -> dict[str, Any]:
    W = len(f["rank"])
    if W == 0:
        return {"estimate": float("nan"), "se": float("nan"), "p": float("nan"), "n_wrong": 0, "evaluable": False,
                **bounds(float("nan"), float("nan"), "H3")}
    ranks, counts = np.unique(f["rank"], return_counts=True)
    p_rank = {int(r): c / W for r, c in zip(ranks, counts)}
    # each wrong packing's expected greediness under the null: the run's rank spread, the item's greedy share per rank
    q = np.array([sum(pr * f["shares"][i].get(rk, 0.0) for rk, pr in p_rank.items() if rk > 0) for i in f["item"]])
    O, E = float(f["greedy"].sum()), float(q.sum())
    d_i = np.zeros(f["n_items"])
    w_i = np.zeros(f["n_items"])
    np.add.at(d_i, f["item"], f["greedy"] - q)
    np.add.at(w_i, f["item"], 1.0)
    keep = w_i > 0
    est, se = ratio_se(d_i[keep], w_i[keep])
    p = z_pvalue(est, THETA0["H3"], se)
    return {"estimate": est, "se": se, "p": p, "n_wrong": W, "greedy_matches": O, "expected_under_rank_null": E,
            "rank_counts": {str(k): int(v) for k, v in zip(ranks, counts)}, "evaluable": W >= 40, **bounds(est, se, "H3")}


# --- H4: the textbook answer under a redefined rule, A/H E5 entailment --------------------------------------


def is_textbook(r: dict[str, Any]) -> bool:
    return any(m.startswith("A3") for m in (r.get("members_matched") or []) + (r.get("sets_matched") or []))


def features_h4(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """Per base: the summed (textbook under I - textbook under I+R) over the samples with both answers ok, and the
    number of such pairs."""
    by: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for it in items:
        by[it["base_hash"]][it["cell"].split("/")[1]] = it
    d, n = [], []
    for b, x in sorted(by.items()):
        if set(x) != {"I", "I+R"}:
            continue
        db = nb = 0
        for s in range(SAMPLES):
            ri, rr = recs.get((x["I"]["item_id"], s)), recs.get((x["I+R"]["item_id"], s))
            if not ri or not rr or ri.get("category") != "ok" or rr.get("category") != "ok":
                continue
            nb += 1
            db += int(is_textbook(ri)) - int(is_textbook(rr))
        d.append(db)
        n.append(nb)
    return {"d": np.array(d, float), "n": np.array(n, float)}


def signflip_pvalue(d: np.ndarray, rng: np.random.Generator, draws: int = PERMUTATIONS) -> float:
    if len(d) == 0 or not np.any(d):
        return 1.0
    obs = d.sum()
    signs = rng.choice([-1.0, 1.0], size=(draws, len(d)))
    sims = (signs * d[None, :]).sum(axis=1)
    return float((1 + (sims >= obs - 1e-12).sum()) / (1 + draws))


def stats_h4(f: dict[str, np.ndarray], rng: np.random.Generator | None = None, draws: int = PERMUTATIONS) -> dict[str, Any]:
    keep = f["n"] > 0
    est, se = ratio_se(f["d"][keep], f["n"][keep])
    rng = rng or np.random.default_rng(PERM_SEED + 2)
    p = signflip_pvalue(f["d"][keep], rng, draws)
    pairs = int(f["n"].sum())
    return {"estimate": est, "se": se, "p": p, "pairs": pairs, "evaluable": pairs >= 30, **bounds(est, se, "H4")}


# --- H5a / H5b: giving up on solvable graphs -------------------------------------------------------------------


def c_e5_sets(items: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    by: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for it in items:
        by[it["set_id"]][it["cell"]] = it
    return dict(sorted(by.items()))


S_K3, C_K3, S_F, C_F = "COL/STUCK/vA/eA", "COL/CONTROL/vA/eA", "COL/STUCK/vA/eA/FEWEST", "COL/CONTROL/vA/eA/FEWEST"


def features_h5a(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """Per set: IMPOSSIBLE answers and ok answers on the stuck graph and on its control (k = 3 cells)."""
    s, ns, c, nc = [], [], [], []
    for sid, d in c_e5_sets(items).items():
        if S_K3 not in d or C_K3 not in d:
            continue
        row = []
        for cell in (S_K3, C_K3):
            k = n = 0
            for smp in range(SAMPLES):
                r = recs.get((d[cell]["item_id"], smp))
                if r and r.get("category") == "ok":
                    n += 1
                    k += int(r.get("parsed") == "IMPOSSIBLE")
            row += [k, n]
        s.append(row[0]); ns.append(row[1]); c.append(row[2]); nc.append(row[3])
    return {"s": np.array(s, float), "ns": np.array(ns, float), "c": np.array(c, float), "nc": np.array(nc, float)}


def stats_h5a(f: dict[str, np.ndarray]) -> dict[str, Any]:
    s, ns, c, nc = f["s"], f["ns"], f["c"], f["nc"]
    Ns, Nc, J = ns.sum(), nc.sum(), len(s)
    r_s = s.sum() / Ns if Ns else float("nan")
    r_c, se_c = ratio_se(c, nc)
    out: dict[str, Any] = {"r_stuck": r_s, "r_control": r_c, "se_r_control": se_c, "ok_stuck": int(Ns), "ok_control": int(Nc),
                           "sets": J}
    zd = z_of(ALPHA_DIS["H5a"])
    ucb_c = r_c + zd * se_c if math.isfinite(se_c) else float("nan")
    p_c = z_pvalue(r_c, THETA0["H5a"][0], se_c)
    if Ns and s.sum() > 0 and c.sum() > 0 and J > 1:
        u = (c - r_c * nc) / (r_c * Nc) - (s - r_s * ns) / (r_s * Ns)
        se_log = math.sqrt(J / (J - 1) * (u ** 2).sum())
        log_rho = math.log(r_c / r_s)
        p_rho = z_pvalue(log_rho, math.log(THETA0["H5a"][1]), se_log)
        out.update({"ratio": r_c / r_s, "se_log_ratio": se_log,
                    "ratio_ci95": [math.exp(log_rho - 1.959963984540054 * se_log), math.exp(log_rho + 1.959963984540054 * se_log)],
                    "ratio_ucb_dis": math.exp(log_rho + zd * se_log)})
    else:
        p_rho = float("nan")
        out.update({"ratio": (r_c / r_s) if (Ns and s.sum() > 0) else None, "se_log_ratio": None, "ratio_ci95": [None, None],
                    "ratio_ucb_dis": None})
    out["p_control"], out["p_ratio"] = p_c, p_rho
    out["p"] = max(p_c, p_rho) if math.isfinite(p_c) and math.isfinite(p_rho) else float("nan")
    out["estimate"] = (r_c, out["ratio"])
    out["r_control_ci95"] = [r_c - 1.959963984540054 * se_c, r_c + 1.959963984540054 * se_c] if math.isfinite(se_c) else [None, None]
    out["r_control_ucb_dis"] = ucb_c
    out["evaluable"] = bool(Ns >= 20 and Nc >= 20 and s.sum() > 0)
    # with no give-up at all on the stuck graphs the ratio is undefined; the control rate can still contradict
    out["evaluable_control_only"] = bool(Nc >= 20)
    return out


def features_h5b(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """Per set: summed (correct with colours 1..3 - optimal with as few colours as possible) over graph and sample
    pairs, the number of pairs, and the two success counts (stuck and control separately)."""
    y, n, ks, fs, kc, fc = [], [], [], [], [], []
    for sid, d in c_e5_sets(items).items():
        if not all(c in d for c in (S_K3, C_K3, S_F, C_F)):
            continue
        yy = nn = 0
        per = {}
        for k3, fw in ((S_K3, S_F), (C_K3, C_F)):
            a = b = 0
            for smp in range(SAMPLES):
                rk, rf = recs.get((d[k3]["item_id"], smp)), recs.get((d[fw]["item_id"], smp))
                sk = int(bool(rk) and rk.get("category") == "ok" and rk.get("correct") is True)
                sf = int(bool(rf) and rf.get("category") == "ok" and rf.get("correct") is True)
                yy += sk - sf
                nn += 1
                a += sk
                b += sf
            per[k3] = (a, b)
        y.append(yy); n.append(nn)
        ks.append(per[S_K3][0]); fs.append(per[S_K3][1]); kc.append(per[C_K3][0]); fc.append(per[C_K3][1])
    return {"y": np.array(y, float), "n": np.array(n, float), "k3_stuck": np.array(ks, float), "few_stuck": np.array(fs, float),
            "k3_control": np.array(kc, float), "few_control": np.array(fc, float)}


def stats_h5b(f: dict[str, np.ndarray]) -> dict[str, Any]:
    est, se = ratio_se(f["y"], f["n"])
    p = z_pvalue(est, THETA0["H5b"], se)
    N = f["n"].sum()
    half = N / 2 if N else float("nan")
    return {"estimate": est, "se": se, "p": p, "pairs": int(N),
            "k3_correct_stuck": float(f["k3_stuck"].sum() / half) if N else None,
            "fewest_optimal_stuck": float(f["few_stuck"].sum() / half) if N else None,
            "k3_correct_control": float(f["k3_control"].sum() / half) if N else None,
            "fewest_optimal_control": float(f["few_control"].sum() / half) if N else None,
            "evaluable": N >= 30, **bounds(est, se, "H5b")}


# --- decisions -----------------------------------------------------------------------------------------------


def reaches_delta(h: str, res: dict[str, Any]) -> bool:
    if h == "H5a":
        rc, rho = res["estimate"]
        return rc is not None and rho is not None and rc >= DELTA[h][0] and rho >= DELTA[h][1]
    e = res["estimate"]
    return e is not None and math.isfinite(e) and e >= DELTA[h]


def contradicts(h: str, res: dict[str, Any]) -> bool:
    if h == "H5a":
        c1 = res.get("evaluable_control_only") and res.get("r_control_ucb_dis") is not None and \
            math.isfinite(res["r_control_ucb_dis"]) and res["r_control_ucb_dis"] < DELTA[h][0]
        c2 = res.get("evaluable") and res.get("ratio_ucb_dis") is not None and res["ratio_ucb_dis"] < DELTA[h][1]
        return bool(c1 or c2)
    u = res.get("ucb_dis")
    return bool(res.get("evaluable") and u is not None and math.isfinite(u) and u < DELTA[h])


def holm(pvals: dict[str, float], alpha: float = ALPHA) -> dict[str, dict[str, Any]]:
    """Holm's step-down procedure: the i-th smallest p (1-based) is compared with alpha / (K - i + 1) until one fails."""
    order = sorted(pvals, key=lambda h: (pvals[h], HYPOTHESES.index(h)))
    out, still = {}, True
    for i, h in enumerate(order):
        thr = alpha / (len(order) - i)
        rej = still and pvals[h] <= thr
        still = still and rej
        out[h] = {"p": pvals[h], "rank": i + 1, "threshold": thr, "rejected": rej}
    return out


def decide(results: dict[str, dict[str, dict[str, Any] | None]]) -> dict[str, dict[str, Any]]:
    """results[h][setting] -> run-level result (None: the run is missing). Returns each hypothesis's decision."""
    pvals, info = {}, {}
    for h in HYPOTHESES:
        runs = results.get(h, {})
        ok = [s for s in RUNS_OF[h] if runs.get(s) and runs[s].get("evaluable") and math.isfinite(runs[s].get("p", float("nan")))]
        all_eval = len(ok) == len(RUNS_OF[h])
        pvals[h] = max(runs[s]["p"] for s in ok) if all_eval else 1.0
        info[h] = {"all_evaluable": all_eval, "evaluable_runs": ok,
                   "reach_delta": {s: reaches_delta(h, runs[s]) for s in ok},
                   "contradicting_runs": [s for s in RUNS_OF[h] if runs.get(s) and contradicts(h, runs[s])]}
    hm = holm(pvals)
    out = {}
    for h in HYPOTHESES:
        i = info[h]
        confirmed = hm[h]["rejected"] and i["all_evaluable"] and all(i["reach_delta"].values())
        disconfirmed = bool(i["contradicting_runs"])
        assert not (confirmed and disconfirmed), h
        out[h] = {"decision": "confirmed" if confirmed else "disconfirmed" if disconfirmed else "inconclusive",
                  "p_iut": pvals[h], "holm": hm[h], **i, "delta": DELTA[h], "theta0": THETA0[h], "alpha_dis": ALPHA_DIS[h]}
    return out


# --- driver --------------------------------------------------------------------------------------------------

FEATURES: dict[str, Callable] = {"H1": features_h1, "H2a": features_h2a, "H2b": features_h2b, "H2c": features_h2a, "H3": features_h3,
                                 "H4": features_h4, "H5a": features_h5a, "H5b": features_h5b}
STATS: dict[str, Callable] = {"H1": stats_h1, "H2a": stats_h2a, "H2b": stats_h2b, "H2c": stats_h2c, "H3": stats_h3, "H4": stats_h4,
                              "H5a": stats_h5a, "H5b": stats_h5b}


def analyse(items: dict[str, dict[str, Any]], set_of: dict[str, str], runs: dict[str, list[dict[str, Any]] | None]) -> dict[str, Any]:
    per_set = {name: cell_items(items, set_of, name) for name in set(SETS_OF.values())}
    tables = {it["item_id"]: knapsack_table(it) for it in per_set["C_E2-KNAP"]}
    results: dict[str, dict[str, Any]] = {h: {} for h in HYPOTHESES}
    for setting, recs in runs.items():
        if recs is None:
            continue
        idx = by_item_sample(recs)
        for h in HYPOTHESES:
            if setting not in RUNS_OF[h]:
                continue
            its = per_set[SETS_OF[h]]
            f = FEATURES[h](its, idx, tables) if h == "H3" else FEATURES[h](its, idx)
            results[h][setting] = STATS[h](f)
    return {"results": results, "decisions": decide(results)}


def jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else round(float(x), 6)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def fmt(x: Any, nd: int = 3) -> str:
    if x is None:
        return "–"
    if isinstance(x, (tuple, list)):
        return ", ".join(fmt(v, nd) for v in x)
    if isinstance(x, float):
        return "–" if not math.isfinite(x) else (f"{x:.2e}" if 0 < abs(x) < 1e-3 else f"{x:.{nd}f}")
    return str(x)


def markdown(res: dict[str, Any], meta: dict[str, Any]) -> str:
    L = ["# Pre-registered rerun (2026-12-02): confirmatory results", "",
         "Generated by `analysis/prereg_confirmatory.py`, frozen at the tag `prereg-2026-12-02`; the decision rules are in "
         "docs/preregistration/2026-12-02-rerun.md §3.9.", ""]
    if meta.get("deviations"):
        L += ["## Deviations found by the script", ""] + [f"- {d}" for d in meta["deviations"]] + [""]
    L += ["## Decisions", "", "| Hypothesis | Decision | IUT p | Holm threshold | runs reaching delta | contradicting runs |",
          "|---|---|---|---|---|---|"]
    for h, d in res["decisions"].items():
        reach = sum(d["reach_delta"].values())
        L.append(f"| {h} | **{d['decision']}** | {fmt(d['p_iut'])} | {fmt(d['holm']['threshold'])} | {reach} of {len(RUNS_OF[h])} | "
                 f"{', '.join(d['contradicting_runs']) or '–'} |")
    L += ["", "## Runs", "", "| Hypothesis | Run | estimate | 95% CI | p | upper bound (contradiction) | evaluable |",
          "|---|---|---|---|---|---|---|"]
    for h in HYPOTHESES:
        for s in RUNS_OF[h]:
            r = res["results"][h].get(s)
            if r is None:
                L.append(f"| {h} | {s} | (no run) | | | | |")
                continue
            if h == "H5a":
                L.append(f"| {h} | {s} | r_C {fmt(r['r_control'])}, ratio {fmt(r['ratio'])} | {fmt(r['r_control_ci95'])}; "
                         f"{fmt(r['ratio_ci95'])} | {fmt(r['p'])} | {fmt(r['r_control_ucb_dis'])}; {fmt(r['ratio_ucb_dis'])} | "
                         f"{r['evaluable']} |")
            else:
                L.append(f"| {h} | {s} | {fmt(r['estimate'])} | {fmt(r['ci95'])} | {fmt(r['p'])} | {fmt(r['ucb_dis'])} | {r['evaluable']} |")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs-root", type=Path, default=REPO / "data" / "runs")
    ap.add_argument("--items", type=Path, default=ITEMS)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    items, set_of, problems = load_items(a.items)
    dirs = find_runs(a.runs_root)
    deviations = list(problems)
    runs = {}
    for setting, d in dirs.items():
        if d is None:
            deviations.append(f"{setting}: no run found ({SETTINGS[setting]})")
            runs[setting] = None
            continue
        deviations += [f"{setting} ({d.name}): {x}" for x in run_deviations(setting, d, a.items)]
        runs[setting] = load_records(d)
    res = analyse(items, set_of, runs)
    meta = {"runs": {s: (d.name if d else None) for s, d in dirs.items()}, "deviations": deviations}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "confirmatory.json").write_text(json.dumps(jsonable({**meta, **res}), indent=1) + "\n")
    (a.out / "confirmatory.md").write_text(markdown(res, meta))
    print(markdown(res, meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
