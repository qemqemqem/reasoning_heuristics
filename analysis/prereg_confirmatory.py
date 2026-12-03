"""Confirmatory analysis of the 2026-12-02 pre-registered rerun (docs/preregistration/2026-12-02-rerun.md, §3).

    python analysis/prereg_confirmatory.py --runs recommended    # writes analysis/out/prereg_2026_12_02/confirmatory.{json,md}
    python analysis/prereg_confirmatory.py --runs replication    # the secondary replication: replication.{json,md}
    python analysis/prereg_confirmatory.py --runs-root DIR --out DIR

Written and committed before any data were collected, and frozen with the pre-registration at the git tag
prereg-2026-12-02. It reads the frozen item files (data/items/prereg-2026-12-02/, checked against MANIFEST.json) and
the scored records of the two confirmatory runs (gpt-oss-20b and gpt-oss-120b at low effort), and for the secondary
replication those of Qwen3-14B with thinking: data/runs/<date>-prereg-<model>-<condition>/scored.jsonl.gz, one run per
setting (SETTINGS). No API calls.

Eight confirmatory hypotheses, each predicted in both gpt-oss runs, each tested in each run and decided by one rule
(docs/preregistration/2026-12-02-rerun.md §3.9):

- a run SUPPORTS h when its one-sided test of the no-effect value THETA0[h] rejects at h's Holm level and its point
  estimate reaches the smallest effect of interest DELTA[h];
- a run CONTRADICTS h when its one-sided test of "the effect is at least DELTA[h]" rejects at alpha_dis(h): the effect
  is shown to be below DELTA[h];
- h is CONFIRMED when Holm rejects h (its p-value is the largest of its runs' p-values: an intersection-union test over
  the runs of the configuration) and every run's estimate reaches DELTA[h]; DISCONFIRMED when any evaluable run
  contradicts it; otherwise INCONCLUSIVE. The two exclude each other (`decide` asserts it).

Holm runs over the eight hypothesis-level p-values at familywise ALPHA = 0.05. A contradiction needs the level
alpha_dis(h) = ALPHA / (8 x the number of runs of h in the configuration), Bonferroni over hypotheses and runs: 0.05/16;
H3's is half that, 0.05/32, because its score-only contradiction test ran over 0.05/16 in the calibration.

The configuration (`--runs`) is frozen with the rest: `recommended` (both gpt-oss runs) is the plan. One run alone is
allowed only after the budget stop of §2.3; the IUT and alpha_dis then follow it, and it is reported as a deviation.
`--runs replication` analyses Qwen3-14B, the secondary second-family replication: the same statistics, its own Holm
over its seven hypotheses (no knapsack), contradictions at 0.05/7, and "holds in both families" where the gpt-oss
decision is "confirmed" and Qwen3-14B supports it. It never changes a gpt-oss decision.

How every test and bound is computed (calibrated by analysis/prereg_calibration.py; §3.9 gives its table):
- Randomisation tests where the null makes units exchangeable: H2a (copy labels permuted per base), H2b, H4 and H2c
  (one sign flip per base), 20,000 draws, p = (1 + #{draws at least as extreme}) / 20,001, exact under exchangeability.
  H2c is tested in both directions, its contradiction from the opposite tail.
- H1's chance test counts items with at least one wrong colouring equal to FF-LIST's against a Poisson-binomial with
  probability min(1, w_i p_i) per item (w_i wrong colourings, p_i random-order first fit's probability of FF-LIST's
  colouring, the stored unobserved-outcome mass when that colouring never came up): valid whatever the dependence
  between an item's two samples (the union bound).
- Everything else (the contradictions of H1, H2a, H2b, H4 and H5b, H5b's support test, and both directions of H5a's
  two predictions) is the combined test, the larger of two p-values, so that it rejects only when both parts do:
  (a) the null-centred, self-normalised score statistic with clusters (items, bases or sets) as units,
      T(theta) = sum_j u_j(theta) / sqrt(sum_j u_j(theta)^2), u_j(theta) = num_j - theta * den_j
  (den_j = 1 for a mean), against the standard normal: its variance is taken at the null value, never at the estimate;
  (b) an exact test under a worst-case model of the null: every unit (a response, a pair, a base's copies) follows one
  distribution, the run's category counts plus PSEUDO per category exponentially tilted until the null value holds,
  and every cluster repeats one unit's outcome for all its samples (`model_tails`); the null distribution of the
  run's total is computed exactly by convolution.
  H3 uses (a) alone: its null is estimated from the run itself. Confidence bounds invert the same tests.

The statistics (each run separately):

H1  C E2 colouring. theta = wrong colourings equal to FF-LIST's (as partitions) / all wrong colourings. DELTA 0.10.
H2a C E1 colouring, copies c2 (answer in the listing order), c3 (label order), c4 (random order); same graph, labels
    and listing. Answer-order index per (base, sample): for each crossed copy x in {c3, c4}, the gain of first fit in
    x's answer order on x over c2, plus the loss of first fit in the listing order on x against c2; averaged over the
    two copies. 0 when the answer line changes nothing. DELTA 0.10.
H2b I E6, L-XORD (statements in pi', answer line in pi_L) against L-XORD-OUT (both in pi'). Index per (base, sample):
    [L-XORD - L-XORD-OUT] matches to first fit in pi_L + [L-XORD-OUT - L-XORD] matches to the listing order's colouring
    under pi' (DPLL-LIST in pi'). DELTA 0.10.
H2c C E1 crossed copies c3 and c4 (the evidence report's §3.4 count). s = responses equal to first fit in the answer
    order / those equal to first fit in the answer order or in the listing order. Per base d = (answer-order matches)
    - (listing-order matches); sign flips per base. THETA0 = DELTA = 0.5.
H3  C E2 knapsack (gpt-oss runs only). theta = (wrong packings equal to a greedy member's - the number expected from
    the run's own spread of wrong answers over value ranks) / wrong packings: the evidence report's near-optimality
    null (analysis/findings_checks.py, knapsack_near_optimality). DELTA 0.05.
H4  A/H E5 entailment, framings I and I+R paired by base and sample (both answers ok). theta = textbook rate under I
    minus under I+R. DELTA 0.10.
H5a C E5 3-colouring, STUCK/vA/eA against its matched CONTROL/vA/eA. Two predictions, both needed: the control
    give-up rate r_C > 0.2 (ratio of sums over sets), and the contrast D = mean over sets of (r_C,set - 0.5 r_S,set)
    > 0, i.e. control give-ups are at least half as common as stuck ones. THETA0 = DELTA = (0.2, 0). The run's p is
    the larger of the two; either contradiction counts.
H5b The same graphs with their fewest-colours twins: Delta = P(correct | colours 1..3) - P(optimal | as few as
    possible), over complete pairs (both responses present and not truncated) of the same graph and sample.
    Non-inferiority, THETA0 = DELTA = -0.10. A run whose rate of missing or truncated responses differs by more than
    0.10 between the two questions is not evaluable for H5b.

Evaluability (a run that fails it neither supports nor contradicts; h is then at best inconclusive): H1 >= 30 wrong
colourings; H2a >= 30 bases, >= half the responses ok colourings and >= 20 responses equal to one of its three
first-fit colourings; H2b the same with its two colourings; H2c >= 20 responses equal to either first fit; H3 >= 40
wrong packings; H4 >= 30 pairs; H5a >= 20 ok answers on each of the stuck and control graphs (r_C alone can
contradict with >= 20 ok control answers); H5b >= 30 complete pairs and no truncation imbalance.

Everything a run's records cannot settle is reported, not imputed: an item with no record, or a record that is not ok,
counts as no match (H1 and H3 count only ok wrong answers; H4 only pairs with both answers ok; H5a only ok answers;
H5b only complete pairs, where a finished parse failure, refusal or give-up counts as not correct).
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
from scipy.optimize import brentq
from scipy.stats import binom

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
ALL_RUNS = GPT_OSS  # the confirmatory runs
REPLICATION = ["Qwen3-14B thinking"]  # the secondary, second-family replication (`--runs replication`; §3.10)
# setting -> the run directory's name pattern (data/runs/<date>-prereg-<model>-<condition>)
SETTINGS = {
    "gpt-oss-20b low": "*-prereg-gpt-oss-20b-thinking-low",
    "gpt-oss-120b low": "*-prereg-gpt-oss-120b-thinking-low",
    "Qwen3-14B thinking": "*-prereg-qwen3-14b-thinking-high",
}


def _pin(tag: str, quantization: str) -> dict[str, Any]:
    return {"order": [tag], "allow_fallbacks": False, "require_parameters": True, "quantizations": [quantization]}


_GPT_OSS_LOW = {"name": "thinking", "label": "thinking-low", "effort": "low", "max_tokens": 32768, "system_prompt": None,
                "reasoning": {"effort": "low"}, "sampling": {"temperature": 1.0, "top_p": 1.0}, "prompt_suffix": ""}
# What each run must be, frozen here rather than read from evals/models.py at analysis time (a later change there is
# itself a deviation): the model, the condition exactly as the runner records it, and the provider routing.
EXPECTED = {
    "gpt-oss-20b low": {"model": "openai/gpt-oss-20b", "condition": _GPT_OSS_LOW,
                        "provider_routing": _pin("deepinfra/bf16/flex", "bf16")},
    "gpt-oss-120b low": {"model": "openai/gpt-oss-120b", "condition": _GPT_OSS_LOW,
                         "provider_routing": _pin("deepinfra/bf16", "bf16")},
    "Qwen3-14B thinking": {"model": "qwen/qwen3-14b",
                           "condition": {"name": "thinking", "label": "thinking-high", "effort": "high", "max_tokens": 32768,
                                         "system_prompt": None, "reasoning": {"effort": "high"},
                                         "sampling": {"temperature": 0.6, "top_p": 0.95, "top_k": 20}, "prompt_suffix": ""},
                           "provider_routing": _pin("deepinfra/fp8/flex", "fp8")},
}
SAMPLES = 2
# the plan: both gpt-oss runs. A subset (--runs with a setting's name) is allowed only after the budget stop of §2.3,
# and the analysis then reports it as a deviation.
CONFIGS = {"recommended": ALL_RUNS}
FILES_OF = {"gpt-oss-20b low": "all", "gpt-oss-120b low": "all", "Qwen3-14B thinking": "no knapsack"}
REPLICATION_HYPOTHESES = [h for h in HYPOTHESES if h != "H3"]  # Qwen3 is not run on knapsack
ALPHA_REPLICATION = ALPHA / len(REPLICATION_HYPOTHESES)  # its contradictions: Bonferroni over its seven hypotheses
SETS_OF = {"H1": "C_E2-COL", "H2a": "C_E1-COL", "H2b": "I_E6-L", "H2c": "C_E1-COL", "H3": "C_E2-KNAP", "H4": "AH_E5-ENT",
           "H5a": "C_E5-COL", "H5b": "C_E5-COL"}
THETA0 = {"H1": None, "H2a": 0.0, "H2b": 0.0, "H2c": 0.5, "H3": 0.0, "H4": 0.0, "H5a": (0.2, 0.0), "H5b": -0.10}
DELTA = {"H1": 0.10, "H2a": 0.10, "H2b": 0.10, "H2c": 0.5, "H3": 0.05, "H4": 0.10, "H5a": (0.2, 0.0), "H5b": -0.10}
PERMUTATIONS = 20_000
PERM_SEED = 20261202


def config_runs(config: str | list[str] = "recommended") -> list[str]:
    """The confirmatory runs of a configuration: `recommended` (both gpt-oss runs), or a subset given as a list or a
    comma-separated string of settings (only after §2.3's budget stop, a deviation)."""
    if isinstance(config, str):
        runs = CONFIGS[config] if config in CONFIGS else [r.strip() for r in config.split(",") if r.strip()]
    else:
        runs = list(config)
    unknown = [r for r in runs if r not in ALL_RUNS]
    if unknown or not runs:
        raise ValueError(f"unknown or empty configuration {config!r}; the runs are {ALL_RUNS}")
    return [r for r in ALL_RUNS if r in runs]


def config_name(config: str | list[str]) -> str:
    runs = config_runs(config)
    return "recommended" if runs == ALL_RUNS else ",".join(runs)


def runs_of(h: str, config: str | list[str] = "recommended") -> list[str]:
    """The runs that answer hypothesis h in the configuration (H3: the gpt-oss runs only)."""
    runs = config_runs(config)
    return [r for r in GPT_OSS if r in runs] if h == "H3" else runs


# H3's contradiction is tested at half its Bonferroni level: the calibration found its score-only test (its null is
# estimated from the run, so it has no exact model part) at 0.0037 at 0.0031 with tied samples (rho 0.5), and at 0.0020
# at 0.0016, inside the 0.0031 that the familywise bound allots each run (docs/preregistration/2026-12-02-rerun.md §3.9).
CONTRADICTION_SHARE = {"H3": 0.5}


def alpha_dis(h: str, config: str | list[str] = "recommended") -> float:
    """The contradiction level: Bonferroni over the eight hypotheses and over h's runs in the configuration (0.05/16
    with both gpt-oss runs), halved for H3 (0.05/32)."""
    n = len(runs_of(h, config))
    return ALPHA / (K * n) * CONTRADICTION_SHARE.get(h, 1.0) if n else float("nan")


# the recommended configuration's (kept for readers and for the default arguments)
RUNS_OF = {h: runs_of(h) for h in HYPOTHESES}
ALPHA_DIS = {h: alpha_dis(h) for h in HYPOTHESES}


def z_of(p: float) -> float:
    """The standard normal quantile of 1 - p."""
    from statistics import NormalDist
    return NormalDist().inv_cdf(1 - p)


def norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def norm_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2))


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


def run_deviations(setting: str, run_dir: Path, item_dir: Path = ITEMS, records: list[dict[str, Any]] | None = None) -> list[str]:
    """What differs from the pre-registered run (EXPECTED): model, condition (effort, sampling, max_tokens, system
    prompt), provider routing, samples per item, item files (a frozen file missing, extra or hashed differently),
    status, and scorer versions (more than one among the scored records)."""
    man = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    exp = EXPECTED[setting]
    out = []
    if man.get("model_requested") != exp["model"]:
        out.append(f"model {man.get('model_requested')} (pre-registered {exp['model']})")
    want_cond, got_cond = exp["condition"], man.get("condition") or {}
    for k in sorted(set(want_cond) | set(got_cond)):
        if want_cond.get(k) != got_cond.get(k):
            out.append(f"condition {k}: {got_cond.get(k)!r} (pre-registered {want_cond.get(k)!r})")
    if (man.get("provider_routing") or None) != exp["provider_routing"]:
        out.append(f"provider routing {man.get('provider_routing')} (pre-registered {exp['provider_routing']})")
    if man.get("samples_per_item") != SAMPLES:
        out.append(f"{man.get('samples_per_item')} samples per item (pre-registered {SAMPLES})")
    if man.get("status") != "complete":
        out.append(f"status {man.get('status')}")
    files = (man.get("items") or {}).get("files") or {}
    mm = json.loads((item_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    want = {f"data/items/{item_dir.name}/{e['file']}": e["sha256"] for name, e in mm["sets"].items()
            if FILES_OF[setting] == "all" or name != "C_E2-KNAP"}
    for f, h in files.items():
        if f in want and want[f] != h:
            out.append(f"item file {f} hashed differently at run time")
        if f not in want:
            out.append(f"item file {f} is not one of the frozen sets this run answers")
    for f in sorted(set(want) - set(files)):
        out.append(f"frozen item file {f} was not run")
    if records is not None:
        versions = sorted({str(r.get("scorer_version")) for r in records})
        if len(versions) > 1:
            out.append(f"mixed scorer versions: {versions}")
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
#
# Every test of a ratio of sums or of a mean, other than the randomisation tests and H1's chance test, is the larger
# of two p-values, so it rejects only when both parts reject (and is valid whenever either part is):
#  (a) the null-centred, self-normalised score statistic with clusters as units (`score_T`): robust to any dependence
#      within a cluster and to differences between clusters, but liberal in the far tail when events are rare;
#  (b) an exact test under a worst-case model of the null (`model_tails`): every unit (a response, a pair of
#      responses, or one base's or set's responses) follows one distribution fitted under the null, and every cluster
#      repeats one unit's outcome for all its samples, the dependence between a prompt's two samples that gives the
#      heaviest tails. Its null distribution is computed exactly by convolution, so rare events and skew are handled
#      exactly.
# Bounds invert the same combined test: an upper bound is the larger of the two parts' upper bounds.


def score_T(num: np.ndarray, den: np.ndarray, theta: float) -> float:
    """The null-centred, self-normalised score statistic for theta = sum(num) / sum(den) at a null value theta, one row
    per cluster: T = sum(u) / sqrt(sum(u^2)) with u = num - theta * den (den = 1 for a mean). nan when every u is 0."""
    u = num - theta * den
    v = float((u ** 2).sum())
    return float(u.sum() / math.sqrt(v)) if v > 0 else float("nan")


def score_bound(num: np.ndarray, den: np.ndarray, alpha: float, upper: bool) -> float:
    """The one-sided confidence bound that inverts score_T: the upper bound is the largest theta with
    T(theta) >= -z_alpha, the lower bound the smallest with T(theta) <= z_alpha. (sum(num) - theta sum(den))^2 =
    z^2 sum((num - theta den)^2) is a quadratic in theta; the bound is its upper or lower root."""
    if len(num) == 0 or den.sum() <= 0:
        return float("nan")
    z = z_of(alpha)
    A, B = float(num.sum()), float(den.sum())
    Snn, Snd, Sdd = float((num * num).sum()), float((num * den).sum()), float((den * den).sum())
    qa = B * B - z * z * Sdd
    qb = -2 * (A * B - z * z * Snd)
    qc = A * A - z * z * Snn
    est = A / B
    if qa <= 0:  # the statistic never reaches the critical value on that side: no finite bound
        return float("inf") if upper else float("-inf")
    disc = qb * qb - 4 * qa * qc
    if disc < 0:
        return est
    r = math.sqrt(disc)
    return (-qb + r) / (2 * qa) if upper else (-qb - r) / (2 * qa)


PSEUDO = 0.5  # added to every category count when the null model is fitted, so that no category has probability 0


def tilt(copies: list[tuple[Any, Any]], target: float) -> list[np.ndarray]:
    """The null model's category probabilities. Each copy (one response position within a unit, e.g. one copy of a
    base, or the pair difference) has category counts n_k and integer scores s_k; its probabilities are
    p_k ~ (n_k + PSEUDO) exp(mu s_k), one common mu chosen so that the unit's expected total score
    sum_copies sum_k s_k p_k equals target (exponential tilting of the observed frequencies onto the null)."""
    logs = [np.log(np.asarray(n, float) + PSEUDO) for n, _ in copies]
    scs = [np.asarray(s, float) for _, s in copies]
    lo_t, hi_t = sum(float(s.min()) for s in scs), sum(float(s.max()) for s in scs)
    if not lo_t < target < hi_t:
        raise ValueError(f"null value {target} outside the possible range ({lo_t}, {hi_t})")

    def probs(mu: float) -> list[np.ndarray]:
        out = []
        for lg, s in zip(logs, scs):
            z = lg + mu * s
            e = np.exp(z - z.max())
            out.append(e / e.sum())
        return out

    def gap(mu: float) -> float:
        return sum(float(p @ s) for p, s in zip(probs(mu), scs)) - target

    lo, hi = -1.0, 1.0
    while gap(lo) > 0 and lo > -1e6:
        lo *= 2
    while gap(hi) < 0 and hi < 1e6:
        hi *= 2
    return probs(brentq(gap, lo, hi, xtol=1e-12, rtol=1e-12, maxiter=500))


def unit_distribution(copies: list[tuple[Any, Any]], probs: list[np.ndarray]) -> tuple[int, np.ndarray]:
    """One unit's total score when its copies are independent: (lowest value, PMF over consecutive integers)."""
    off, pmf = 0, np.ones(1)
    for (_, s), p in zip(copies, probs):
        s = np.asarray(s, int)
        q = np.zeros(int(s.max() - s.min()) + 1)
        np.add.at(q, s - s.min(), p)
        off += int(s.min())
        pmf = np.convolve(pmf, q)
    return off, pmf


def iid_sum(dist: tuple[int, np.ndarray], m: int) -> tuple[int, np.ndarray]:
    """The sum of m independent draws from a lattice distribution (repeated squaring of the convolution)."""
    off, pmf = dist
    out, base, k = np.ones(1), pmf, m
    while k:
        if k & 1:
            out = np.convolve(out, base)
        k >>= 1
        if k:
            base = np.convolve(base, base)
    return off * m, out


def cluster_total(unit: tuple[int, np.ndarray], sizes: dict[int, int]) -> tuple[int, np.ndarray]:
    """The null distribution of the run's total: for each cluster size k, sizes[k] clusters, each contributing k times
    one unit's score (all its samples identical)."""
    off, pmf = 0, np.ones(1)
    for k, m in sorted(sizes.items()):
        if k <= 0 or m <= 0:
            continue
        o, q = iid_sum(unit, int(m))
        if k > 1:
            qs = np.zeros((len(q) - 1) * k + 1)
            qs[::k] = q
            q, o = qs, o * k
        off += o
        pmf = np.convolve(pmf, q)
    return off, pmf


def lattice_tails(dist: tuple[int, np.ndarray], x: float) -> tuple[float, float]:
    """(P(S <= x), P(S >= x)) for a lattice distribution and a real x."""
    off, pmf = dist
    i = math.floor(x - off + 1e-9)
    j = math.ceil(x - off - 1e-9)
    le = float(pmf[:i + 1].sum()) if i >= 0 else 0.0
    ge = float(pmf[max(j, 0):].sum()) if j < len(pmf) else 0.0
    return min(1.0, le), min(1.0, ge)


SPLIT_GRID = 41  # splits of the null mean between clusters of one unit and of two (plus the even split)


def _split_grid(target: float, m1: int, m2: int, lo: float, hi: float) -> tuple[np.ndarray, np.ndarray]:
    """Per-unit class means (t1, t2) with m1 t1 + 2 m2 t2 = target (m1 + 2 m2), both strictly inside (lo, hi): every
    way the null mean can be split between clusters of one unit and clusters of two, on a grid with the even split."""
    w = m1 + 2 * m2
    a, b = lo + 1e-6 * (hi - lo), hi - 1e-6 * (hi - lo)
    lo2, hi2 = max(a, (target * w - m1 * b) / (2 * m2)), min(b, (target * w - m1 * a) / (2 * m2))
    lo2, hi2 = min(lo2, target), max(hi2, target)  # the even split is always one (rounding aside)
    t2 = np.unique(np.append(np.linspace(lo2, hi2, SPLIT_GRID), target))
    return (target * w - 2 * m2 * t2) / m1, t2


def _tilt_single(counts: Any, scores: Any, targets: np.ndarray) -> np.ndarray:
    """`tilt` for one copy at many targets: (targets, categories). Closed form for the scores {1, 0, -1}."""
    n, sc = np.asarray(counts, float) + PSEUDO, np.asarray(scores, float)
    if sorted(sc.tolist()) == [-1.0, 0.0, 1.0]:
        ip, i0, im = (int(np.flatnonzero(sc == v)[0]) for v in (1.0, 0.0, -1.0))
        t = np.asarray(targets, float)
        x = (t * n[i0] + np.sqrt((t * n[i0]) ** 2 + 4 * (1 - t) * (1 + t) * n[ip] * n[im])) / (2 * (1 - t) * n[ip])
        out = np.zeros((len(t), 3))
        out[:, ip], out[:, i0], out[:, im] = n[ip] * x, n[i0], n[im] / x
        return out / out.sum(axis=1, keepdims=True)
    return np.array([tilt([(counts, scores)], float(t))[0] for t in targets])


def _sum_pmf(q: np.ndarray, m: int) -> np.ndarray:
    """Unit PMFs (rows) on consecutive integers -> PMFs of the sum of m independent units (by FFT)."""
    if m == 0:
        return np.ones((q.shape[0], 1))
    n = m * (q.shape[1] - 1) + 1
    size = 1 << int(np.ceil(np.log2(n)))
    return np.clip(np.fft.irfft(np.fft.rfft(q, size, axis=1) ** m, size, axis=1)[:, :n], 0.0, None)


def _split_tails(copy: tuple[Any, Any], m1: int, m2: int, observed: float, target: float) -> tuple[float, float]:
    """The model test with clusters of one unit (m1) and of two (m2): the largest tail probability over every split
    of the null mean between the two kinds of cluster (a run's rate may differ with how many of a prompt's responses
    count). One copy per unit."""
    counts, scores = copy
    sc = np.asarray(scores, int)
    lo, hi = int(sc.min()), int(sc.max())
    t1, t2 = _split_grid(target, m1, m2, float(lo), float(hi))
    if len(sc) == 2 and sorted(sc.tolist()) == [0, 1]:  # one Bernoulli per unit: exact binomials
        x2 = np.arange(m2 + 1)
        pmf2 = binom.pmf(x2[None, :], m2, t2[:, None])
        rest = observed - 2 * x2
        le = (pmf2 * binom.cdf(np.floor(rest + 1e-9)[None, :], m1, t1[:, None])).sum(axis=1)
        ge = (pmf2 * binom.sf(np.ceil(rest - 1e-9)[None, :] - 1, m1, t1[:, None])).sum(axis=1)
        return float(min(1.0, le.max())), float(min(1.0, ge.max()))

    def unit(P: np.ndarray) -> np.ndarray:
        q = np.zeros((P.shape[0], hi - lo + 1))
        for k, v in enumerate(sc):
            q[:, v - lo] += P[:, k]
        return q

    T1, T2 = _sum_pmf(unit(_tilt_single(counts, scores, t1)), m1), _sum_pmf(unit(_tilt_single(counts, scores, t2)), m2)
    n1 = T1.shape[1]
    C1 = np.cumsum(T1, axis=1)  # P(T1 <= m1 lo + i)
    R1 = np.cumsum(T1[:, ::-1], axis=1)[:, ::-1]  # P(T1 >= m1 lo + i)
    rest = observed - 2 * (m2 * lo + np.arange(T2.shape[1])) - m1 * lo  # what T1 must be, for each value of T2
    i_le, i_ge = np.floor(rest + 1e-9).astype(int), np.ceil(rest - 1e-9).astype(int)
    le = (T2 * np.where(i_le < 0, 0.0, C1[:, np.clip(i_le, 0, n1 - 1)])).sum(axis=1)
    ge = (T2 * np.where(i_ge > n1 - 1, 0.0, R1[:, np.clip(i_ge, 0, n1 - 1)])).sum(axis=1)
    return float(min(1.0, le.max())), float(min(1.0, ge.max()))


def model_tails(model: dict[str, Any], theta: float) -> tuple[float, float]:
    """The worst-case model test at a null value theta: (P(total <= observed), P(total >= observed)).

    model: copies [(counts, integer scores)] of one unit; sizes {k: clusters with k units}; observed (the run's total
    in score units); scale (score units per unit of theta); range (the possible values of theta). With clusters of one
    and of two units, the null mean may be split between them in any way, and the least favourable split is taken."""
    copies = model["copies"]
    sizes = {int(k): int(m) for k, m in model["sizes"].items() if k > 0 and m > 0}
    target = theta * model["scale"]
    if len(copies) == 1 and set(sizes) == {1, 2}:
        return _split_tails(copies[0], sizes[1], sizes[2], model["observed"], target)
    probs = tilt(copies, target)
    return lattice_tails(cluster_total(unit_distribution(copies, probs), sizes), model["observed"])


def model_bound(model: dict[str, Any], alpha: float, upper: bool) -> float:
    """The model test's one-sided confidence bound at level alpha: the largest theta that its lower-tail test does not
    reject (upper bound), or the smallest that its upper-tail test does not reject (lower bound)."""
    lo, hi = model["range"]
    a, b = lo + 1e-5 * (hi - lo), hi - 1e-5 * (hi - lo)
    side = 0 if upper else 1

    def f(t: float) -> float:
        return model_tails(model, t)[side] - alpha

    fa, fb = f(a), f(b)
    if upper:
        return hi if fb > 0 else lo if fa <= 0 else brentq(f, a, b, xtol=1e-7)
    return lo if fa > 0 else hi if fb <= 0 else brentq(f, a, b, xtol=1e-7)


def larger(*ps: float) -> float:
    """The largest finite p-value (nan if none is finite)."""
    ok = [p for p in ps if p is not None and math.isfinite(p)]
    return max(ok) if ok else float("nan")


def finite_min(*xs: float) -> float:
    ok = [x for x in xs if x is not None and not math.isnan(x)]
    return min(ok) if ok else float("nan")


def finite_max(*xs: float) -> float:
    ok = [x for x in xs if x is not None and not math.isnan(x)]
    return max(ok) if ok else float("nan")


def combined_tests(num: np.ndarray, den: np.ndarray, model: dict[str, Any] | None, theta0: float | None, delta: float,
                   alpha_for_bound: float, bounds: bool = True) -> dict[str, Any]:
    """Both one-sided tests used by the decision rule, each the larger of the score p and the model p: p (theta >
    theta0; skipped when theta0 is None) and p_dis (theta < delta). With bounds: a 95% interval and the upper bound at
    alpha_for_bound (reported; the decision uses p_dis, which is equivalent)."""
    D = float(den.sum()) if len(den) else 0.0
    out: dict[str, Any] = {"estimate": float(num.sum() / D) if D > 0 else float("nan"), "p": float("nan"),
                           "p_dis": float("nan"), "ci95": [None, None], "ucb_dis": None}
    if model is None or D <= 0:
        return out
    td = score_T(num, den, delta)
    le_d, ge_d = model_tails(model, delta)
    out["p_dis"] = larger(norm_cdf(td) if math.isfinite(td) else float("nan"), le_d)
    out["p_dis_parts"] = {"score": norm_cdf(td) if math.isfinite(td) else None, "model": le_d}
    if theta0 is not None:
        t0 = score_T(num, den, theta0)
        ge_0 = ge_d if theta0 == delta else model_tails(model, theta0)[1]
        out["p"] = larger(norm_sf(t0) if math.isfinite(t0) else float("nan"), ge_0)
        out["p_parts"] = {"score": norm_sf(t0) if math.isfinite(t0) else None, "model": ge_0}
    if bounds:
        out["ci95"] = [finite_min(score_bound(num, den, 0.025, False), model_bound(model, 0.025, False)),
                       finite_max(score_bound(num, den, 0.025, True), model_bound(model, 0.025, True))]
        out["ucb_dis"] = finite_max(score_bound(num, den, alpha_for_bound, True), model_bound(model, alpha_for_bound, True))
    return out


def score_tests(num: np.ndarray, den: np.ndarray, theta0: float, delta: float, alpha_for_bound: float,
                bounds: bool = True) -> dict[str, Any]:
    """The score part alone (H3, whose null is estimated from the run itself): p (theta > theta0), p_dis
    (theta < delta), and with bounds a 95% interval and the upper bound at alpha_for_bound."""
    D = den.sum()
    est = float(num.sum() / D) if D > 0 else float("nan")
    t0, td = score_T(num, den, theta0), score_T(num, den, delta)
    return {"estimate": est,
            "p": norm_sf(t0) if math.isfinite(t0) else float("nan"),
            "p_dis": norm_cdf(td) if math.isfinite(td) else float("nan"),
            "ci95": [score_bound(num, den, 0.025, False), score_bound(num, den, 0.025, True)] if bounds else [None, None],
            "ucb_dis": score_bound(num, den, alpha_for_bound, True) if bounds else None}


def sizes_of(n: np.ndarray) -> dict[int, int]:
    """Clusters by their number of units: {k: how many clusters have k}."""
    ks, cs = np.unique(np.asarray(n, int), return_counts=True)
    return {int(k): int(c) for k, c in zip(ks, cs) if k > 0}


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
    under the null every column is equally likely. p = (1 + #{draws >= observed}) / (1 + draws). nan when draws is 0
    (the test is skipped)."""
    n = A.shape[0]
    if n == 0 or draws <= 0:
        return float("nan")
    obs = A[:, 0].mean()
    idx = rng.integers(0, groups, size=(draws, n))
    sims = A[np.arange(n)[None, :], idx].mean(axis=1)
    return float((1 + (sims >= obs - 1e-12).sum()) / (1 + draws))


def signflip_pvalues(d: np.ndarray, rng: np.random.Generator, draws: int = PERMUTATIONS) -> tuple[float, float]:
    """Both one-sided Monte Carlo p-values of a sign-flip test on per-unit values d (one random sign per unit):
    (p for a positive sum, p for a negative sum), each (1 + #{draws at least as extreme}) / (1 + draws). With no
    non-zero value there is no evidence either way: (1, 1). nan when draws is 0 (the test is skipped)."""
    if draws <= 0:
        return float("nan"), float("nan")
    if len(d) == 0 or not np.any(d):
        return 1.0, 1.0
    obs = d.sum()
    signs = rng.choice([-1.0, 1.0], size=(draws, len(d)))
    sims = (signs * d[None, :]).sum(axis=1)
    return (float((1 + (sims >= obs - 1e-12).sum()) / (1 + draws)),
            float((1 + (sims <= obs + 1e-12).sum()) / (1 + draws)))


def signflip_pvalue(d: np.ndarray, rng: np.random.Generator, draws: int = PERMUTATIONS) -> float:
    return signflip_pvalues(d, rng, draws)[0]


# --- H1: first fit in the listed order, C E2 colouring -------------------------------------------------------


def ro_ff_probability(it: dict[str, Any], key: str) -> float:
    """Random-order first fit's probability of a colouring: the stored frequency, or for a colouring none of its 10,000
    runs produced, the stored mass of every unobserved outcome together (an upper bound for that one colouring)."""
    dist = it["predictions"]["RO-FF (C3)"]["distribution"]
    return float(dist.get(key, dist.get("_other", 0.0)))


def features_h1(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """Per item: wrong colourings, those equal to FF-LIST's, whether FF-LIST is wrong there, and random-order first
    fit's probability of FF-LIST's colouring."""
    w, o, ffw, pro = [], [], [], []
    for it in items:
        chi = it["ground_truth"]["chromatic_number"]
        ff = it["predictions"]["FF-LIST"]["answer"]
        ffk = answer_key("coloring", ff)
        ff_wrong = len(set(ff.values())) > chi
        wi = oi = 0
        for s in range(SAMPLES):
            r = recs.get((it["item_id"], s))
            k = key_of(r)
            if k is None or r.get("correct") is not False:
                continue
            wi += 1
            oi += int(ff_wrong and k == ffk)
        w.append(wi)
        o.append(oi)
        ffw.append(ff_wrong)
        pro.append(ro_ff_probability(it, ffk) if ff_wrong else 0.0)
    return {"w": np.array(w, float), "o": np.array(o, float), "ff_wrong": np.array(ffw, bool), "p_ro_ff": np.array(pro, float)}


def stats_h1(f: dict[str, np.ndarray], alpha_for_bound: float = ALPHA_DIS["H1"], bounds: bool = True) -> dict[str, Any]:
    w, o = f["w"], f["o"]
    W, O = int(w.sum()), int(o.sum())
    keep = w > 0
    model = {"copies": [([O, W - O], [1, 0])], "sizes": sizes_of(w[keep]), "observed": O, "scale": 1,
             "range": (0.0, 1.0)} if W else None
    res = combined_tests(o[keep], w[keep], model, None, DELTA["H1"], alpha_for_bound, bounds)
    # the chance test: items with at least one wrong colouring equal to FF-LIST's, each at most min(1, w_i p_i) likely
    elig = f["ff_wrong"] & keep
    q = np.minimum(1.0, w[elig] * f["p_ro_ff"][elig])
    x = int((o[elig] > 0).sum())
    res["p"] = poisson_binomial_sf(list(q), x) if W else float("nan")
    res.update({"n_wrong": W, "matches": O, "items_with_a_match": x, "chance_expected_items": float(q.sum()),
                "chance_expected_matches": float((w[elig] * f["p_ro_ff"][elig]).sum()), "evaluable": W >= 30})
    return res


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
# twice the index, by copy and by the fingerprint a response equals (L, lambda, R, none): the index is half the sum of
# its three copies' scores
H2A_SCORES = {0: [2, -1, -1, 0], 1: [-1, 1, 0, 0], 2: [-1, 0, 1, 0]}
H2B_SCORES = {0: [1, -1, 0], 1: [-1, 1, 0]}  # the index is the sum of its two copies' scores


def copy_counts(M: np.ndarray) -> list[np.ndarray]:
    """Per copy: how many units' responses equal each fingerprint, and how many equal none."""
    n = M.shape[0]
    return [np.append(M[:, c, :].sum(axis=0), n - M[:, c, :].sum()) for c in range(M.shape[1])]


def stats_h2a(f: dict[str, np.ndarray], rng: np.random.Generator | None = None, draws: int = PERMUTATIONS,
              alpha_for_bound: float = ALPHA_DIS["H2a"], bounds: bool = True) -> dict[str, Any]:
    M, ok = f["M"], f["ok"]
    n_units = M.shape[0]
    bases = n_units // SAMPLES
    A = np.stack([index_h2a(M[:, list(p), :]) for p in PERMS3], axis=1)  # column 0 is the identity
    # one permutation per base, the same for both samples: valid even if a prompt's two samples are dependent
    A_b = A.reshape(bases, SAMPLES, len(PERMS3)).mean(axis=1) if bases else np.zeros((0, len(PERMS3)))
    a_b = A_b[:, 0]
    model = {"copies": [(n, H2A_SCORES[c]) for c, n in enumerate(copy_counts(M))], "sizes": {1: bases},
             "observed": 2 * float(a_b.sum()), "scale": 2, "range": (-1.5, 2.0)} if bases else None
    res = combined_tests(a_b, np.ones_like(a_b), model, None, DELTA["H2a"], alpha_for_bound, bounds)
    rng = rng or np.random.default_rng(PERM_SEED)
    res["p"] = perm_pvalue(A_b, len(PERMS3), rng, draws)
    ok_share = float(ok.mean()) if ok.size else float("nan")
    matches = int(M.sum())
    comp = {"listing_fp_on_c2": float(M[:, 0, 0].mean()) if n_units else None,
            "listing_fp_on_c3_c4": float(M[:, 1:, 0].mean()) if n_units else None,
            "answer_fp_on_own_copy": float((M[:, 1, 1] + M[:, 2, 2]).mean() / 2) if n_units else None,
            "answer_fp_on_c2": float((M[:, 0, 1] + M[:, 0, 2]).mean() / 2) if n_units else None}
    ok_by_copy = {c: float(ok[:, i].mean()) if n_units else None for i, c in enumerate(("c2", "c3", "c4"))}
    res.update({"bases": bases, "ok_colouring_share": ok_share, "ok_colouring_share_by_copy": ok_by_copy,
                "first_fit_matches": matches, "components": comp,
                "evaluable": bases >= 30 and ok_share >= 0.5 and matches >= 20})
    return res


def stats_h2c(f: dict[str, np.ndarray], rng: np.random.Generator | None = None, draws: int = PERMUTATIONS) -> dict[str, Any]:
    """On the crossed copies (c3, c4): the share of responses equal to first fit in the answer order among those equal
    to first fit in the answer order or in the listing order (the evidence report's §3.4 count). Tested with one sign
    flip per base of d = answer-order matches - listing-order matches, in both directions: p for the answer order,
    p_dis for the listing order (the contradiction)."""
    M = f["M"]
    n_units = M.shape[0]
    bases = n_units // SAMPLES
    out = (M[:, 1, 1] + M[:, 2, 2]).reshape(bases, SAMPLES).sum(axis=1) if bases else np.array([])
    lst = (M[:, 1, 0] + M[:, 2, 0]).reshape(bases, SAMPLES).sum(axis=1) if bases else np.array([])
    n_match = int((out + lst).sum())
    est = float(out.sum() / n_match) if n_match else float("nan")
    rng = rng or np.random.default_rng(PERM_SEED + 3)
    p_up, p_low = signflip_pvalues(out - lst, rng, draws)
    return {"estimate": est, "p": p_up, "p_dis": p_low, "answer_order_matches": int(out.sum()),
            "listing_order_matches": int(lst.sum()), "ci95": [None, None], "ucb_dis": None, "evaluable": n_match >= 20}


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


def stats_h2b(f: dict[str, np.ndarray], rng: np.random.Generator | None = None, draws: int = PERMUTATIONS,
              alpha_for_bound: float = ALPHA_DIS["H2b"], bounds: bool = True) -> dict[str, Any]:
    M, ok = f["M"], f["ok"]
    n_units = M.shape[0]
    bases = n_units // SAMPLES
    a = index_h2b(M)
    a_b = a.reshape(bases, SAMPLES).mean(axis=1) if bases else np.array([])
    model = {"copies": [(n, H2B_SCORES[c]) for c, n in enumerate(copy_counts(M))], "sizes": {1: bases},
             "observed": float(a_b.sum()), "scale": 1, "range": (-2.0, 2.0)} if bases else None
    res = combined_tests(a_b, np.ones_like(a_b), model, None, DELTA["H2b"], alpha_for_bound, bounds)
    rng = rng or np.random.default_rng(PERM_SEED + 1)
    res["p"] = perm_pvalue(np.stack([a_b, -a_b], axis=1), 2, rng, draws)  # one sign flip per base, both samples together
    ok_share = float(ok.mean()) if ok.size else float("nan")
    matches = int(M.sum())
    comp = {"pi_L_fp_on_L-XORD": float(M[:, 0, 0].mean()) if n_units else None,
            "pi_L_fp_on_L-XORD-OUT": float(M[:, 1, 0].mean()) if n_units else None,
            "pi_prime_fp_on_L-XORD-OUT": float(M[:, 1, 1].mean()) if n_units else None,
            "pi_prime_fp_on_L-XORD": float(M[:, 0, 1].mean()) if n_units else None}
    ok_by_copy = {c: float(ok[:, i].mean()) if n_units else None for i, c in enumerate(("L-XORD", "L-XORD-OUT"))}
    res.update({"bases": bases, "ok_colouring_share": ok_share, "ok_colouring_share_by_copy": ok_by_copy,
                "first_fit_matches": matches, "components": comp,
                "evaluable": bases >= 30 and ok_share >= 0.5 and matches >= 20})
    return res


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


def stats_h3(f: dict[str, Any], alpha_for_bound: float = ALPHA_DIS["H3"], bounds: bool = True) -> dict[str, Any]:
    W = len(f["rank"])
    if W == 0:
        return {"estimate": float("nan"), "p": float("nan"), "p_dis": float("nan"), "n_wrong": 0, "evaluable": False,
                "ci95": [None, None], "ucb_dis": None}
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
    res = score_tests(d_i[keep], w_i[keep], THETA0["H3"], DELTA["H3"], alpha_for_bound, bounds)
    res.update({"n_wrong": W, "greedy_matches": O, "expected_under_rank_null": E,
                "rank_counts": {str(k): int(v) for k, v in zip(ranks, counts)}, "evaluable": W >= 40})
    return res


# --- H4: the textbook answer under a redefined rule, A/H E5 entailment --------------------------------------


def is_textbook(r: dict[str, Any]) -> bool:
    return any(m.startswith("A3") for m in (r.get("members_matched") or []) + (r.get("sets_matched") or []))


def features_h4(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, np.ndarray]:
    """Per base, over the samples with both answers ok: the summed (textbook under I - textbook under I+R), the number
    of such pairs, and how many pairs differ each way."""
    by: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for it in items:
        by[it["base_hash"]][it["cell"].split("/")[1]] = it
    d, n, pos, neg = [], [], [], []
    for b, x in sorted(by.items()):
        if set(x) != {"I", "I+R"}:
            continue
        nb = pb = qb = 0
        for s in range(SAMPLES):
            ri, rr = recs.get((x["I"]["item_id"], s)), recs.get((x["I+R"]["item_id"], s))
            if not ri or not rr or ri.get("category") != "ok" or rr.get("category") != "ok":
                continue
            nb += 1
            diff = int(is_textbook(ri)) - int(is_textbook(rr))
            pb += diff > 0
            qb += diff < 0
        d.append(pb - qb)
        n.append(nb)
        pos.append(pb)
        neg.append(qb)
    return {"d": np.array(d, float), "n": np.array(n, float), "pos": np.array(pos, float), "neg": np.array(neg, float)}


def pair_model(pos: float, neg: float, n: float, sizes: dict[int, int], observed: float) -> dict[str, Any]:
    """The worst-case model for a ratio of summed pair differences in {-1, 0, 1}: one distribution for every pair (the
    pairs' counts tilted onto the null), every cluster's pairs identical."""
    return {"copies": [([pos, n - pos - neg, neg], [1, 0, -1])], "sizes": sizes, "observed": observed, "scale": 1,
            "range": (-1.0, 1.0)}


def stats_h4(f: dict[str, np.ndarray], rng: np.random.Generator | None = None, draws: int = PERMUTATIONS,
             alpha_for_bound: float = ALPHA_DIS["H4"], bounds: bool = True) -> dict[str, Any]:
    keep = f["n"] > 0
    pairs = int(f["n"].sum())
    model = pair_model(float(f["pos"].sum()), float(f["neg"].sum()), pairs, sizes_of(f["n"][keep]),
                       float(f["d"][keep].sum())) if pairs else None
    res = combined_tests(f["d"][keep], f["n"][keep], model, None, DELTA["H4"], alpha_for_bound, bounds)
    rng = rng or np.random.default_rng(PERM_SEED + 2)
    res["p"] = signflip_pvalue(f["d"][keep], rng, draws)
    res.update({"pairs": pairs, "evaluable": pairs >= 30})
    return res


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


def stats_h5a(f: dict[str, np.ndarray], alpha_for_bound: float = ALPHA_DIS["H5a"], bounds: bool = True) -> dict[str, Any]:
    """(i) r_C, the control give-up rate (a ratio of sums over sets), against 0.2; (ii) the contrast D, the mean over
    sets of r_C,set - 0.5 r_S,set (sets with ok answers on both graphs), against 0. Each tested both ways."""
    s, ns, c, nc = f["s"], f["ns"], f["c"], f["nc"]
    Ns, Nc = ns.sum(), nc.sum()
    r_s = float(s.sum() / Ns) if Ns else float("nan")
    kc = nc > 0
    m_c = {"copies": [([c.sum(), Nc - c.sum()], [1, 0])], "sizes": sizes_of(nc[kc]), "observed": float(c.sum()),
           "scale": 1, "range": (0.0, 1.0)} if Nc else None
    rc = combined_tests(c[kc], nc[kc], m_c, THETA0["H5a"][0], DELTA["H5a"][0], alpha_for_bound, bounds)
    both = (ns > 0) & (nc > 0)
    g = c[both] / nc[both] - 0.5 * s[both] / ns[both]
    cb, ncb, sb, nsb = c[both].sum(), nc[both].sum(), s[both].sum(), ns[both].sum()
    # four times the contrast per set: 4 per control give-up rate, -2 per stuck give-up rate
    m_d = {"copies": [([cb, ncb - cb], [4, 0]), ([sb, nsb - sb], [-2, 0])], "sizes": {1: int(both.sum())},
           "observed": 4 * float(g.sum()), "scale": 4, "range": (-0.5, 1.0)} if both.any() else None
    dd = combined_tests(g, np.ones_like(g), m_d, THETA0["H5a"][1], DELTA["H5a"][1], alpha_for_bound, bounds)
    out: dict[str, Any] = {
        "r_stuck": r_s, "r_control": rc["estimate"], "ratio": (rc["estimate"] / r_s) if Ns and s.sum() > 0 else None,
        "contrast": dd["estimate"], "ok_stuck": int(Ns), "ok_control": int(Nc), "sets": len(s), "sets_with_both": int(both.sum()),
        "p_control": rc["p"], "p_contrast": dd["p"], "p_dis_control": rc["p_dis"], "p_dis_contrast": dd["p_dis"],
        "r_control_ci95": rc["ci95"], "r_control_ucb_dis": rc["ucb_dis"], "contrast_ci95": dd["ci95"],
        "contrast_ucb_dis": dd["ucb_dis"]}
    out["p"] = max(rc["p"], dd["p"]) if math.isfinite(rc["p"]) and math.isfinite(dd["p"]) else float("nan")
    out["estimate"] = (rc["estimate"], dd["estimate"])
    out["evaluable"] = bool(Ns >= 20 and Nc >= 20 and math.isfinite(dd["p"]))
    out["evaluable_control_only"] = bool(Nc >= 20 and math.isfinite(rc["p"]))
    return out


def incomplete(r: dict[str, Any] | None) -> bool:
    """No response to analyse: the record is missing, the call never returned, or the response was cut at the cap."""
    return r is None or r.get("category") in ("truncated", "api_error")


def features_h5b(items: list[dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]]) -> dict[str, Any]:
    """Per set: over complete pairs (the k = 3 and the fewest-colours response to the same graph with the same sample
    index, both present and not truncated), the summed (correct with colours 1..3 - optimal with as few colours as
    possible), the number of complete pairs, and the four success counts; per graph (stuck or control of a set), its
    number of complete pairs; how many pairs differ each way; and, per question, how many of the expected responses
    are missing or truncated."""
    y, n, ks, fs, kc, fc, n_stuck, n_control, per_graph = [], [], [], [], [], [], [], [], []
    expected = miss_k = miss_f = pos = neg = 0
    for sid, d in c_e5_sets(items).items():
        if not all(c in d for c in (S_K3, C_K3, S_F, C_F)):
            continue
        yy = nn = 0
        per = {}
        for k3, fw in ((S_K3, S_F), (C_K3, C_F)):
            a = b = m = 0
            for smp in range(SAMPLES):
                rk, rf = recs.get((d[k3]["item_id"], smp)), recs.get((d[fw]["item_id"], smp))
                expected += 1
                miss_k += incomplete(rk)
                miss_f += incomplete(rf)
                if incomplete(rk) or incomplete(rf):
                    continue
                sk = int(rk.get("category") == "ok" and rk.get("correct") is True)
                sf = int(rf.get("category") == "ok" and rf.get("correct") is True)
                yy += sk - sf
                nn += 1
                a += sk
                b += sf
                m += 1
                pos += sk > sf
                neg += sk < sf
            per[k3] = (a, b, m)
            per_graph.append(m)
        y.append(yy); n.append(nn)
        ks.append(per[S_K3][0]); fs.append(per[S_K3][1]); kc.append(per[C_K3][0]); fc.append(per[C_K3][1])
        n_stuck.append(per[S_K3][2]); n_control.append(per[C_K3][2])
    return {"y": np.array(y, float), "n": np.array(n, float), "k3_stuck": np.array(ks, float), "few_stuck": np.array(fs, float),
            "k3_control": np.array(kc, float), "few_control": np.array(fc, float), "pairs_stuck": np.array(n_stuck, float),
            "pairs_control": np.array(n_control, float), "pairs_per_graph": np.array(per_graph, float), "pos": pos,
            "neg": neg, "expected_per_question": expected, "incomplete_k3": miss_k, "incomplete_fewest": miss_f}


TRUNCATION_IMBALANCE = 0.10  # H5b: a larger gap between the two questions' missing-or-truncated rates is not evaluable


def stats_h5b(f: dict[str, Any], alpha_for_bound: float = ALPHA_DIS["H5b"], bounds: bool = True) -> dict[str, Any]:
    keep = f["n"] > 0
    N = float(f["n"].sum())
    # the model's clusters are graphs (a set's stuck or control graph, both questions, two samples); the score part's
    # are sets
    model = pair_model(float(f["pos"]), float(f["neg"]), N, sizes_of(f["pairs_per_graph"]), float(f["y"].sum())) if N else None
    res = combined_tests(f["y"][keep], f["n"][keep], model, THETA0["H5b"], DELTA["H5b"], alpha_for_bound, bounds)
    exp = f.get("expected_per_question", 0) or 0
    r_k = f.get("incomplete_k3", 0) / exp if exp else float("nan")
    r_f = f.get("incomplete_fewest", 0) / exp if exp else float("nan")
    balanced = bool(exp) and abs(r_k - r_f) <= TRUNCATION_IMBALANCE
    ps_, pc_ = float(np.sum(f.get("pairs_stuck", np.zeros(1)))), float(np.sum(f.get("pairs_control", np.zeros(1))))
    res.update({"pairs": int(N), "incomplete_rate_k3": r_k, "incomplete_rate_fewest": r_f, "truncation_balanced": balanced,
                "k3_correct_stuck": float(f["k3_stuck"].sum() / ps_) if ps_ else None,
                "fewest_optimal_stuck": float(f["few_stuck"].sum() / ps_) if ps_ else None,
                "k3_correct_control": float(f["k3_control"].sum() / pc_) if pc_ else None,
                "fewest_optimal_control": float(f["few_control"].sum() / pc_) if pc_ else None,
                "evaluable": N >= 30 and balanced and math.isfinite(res["p"])})
    return res


# --- decisions -----------------------------------------------------------------------------------------------


def reaches_delta(h: str, res: dict[str, Any]) -> bool:
    if h == "H5a":
        rc, dd = res["estimate"]
        return rc is not None and dd is not None and math.isfinite(rc) and math.isfinite(dd) \
            and rc >= DELTA[h][0] and dd >= DELTA[h][1]
    e = res["estimate"]
    return e is not None and math.isfinite(e) and e >= DELTA[h]


def contradicts(h: str, res: dict[str, Any], config: str | list[str] = "recommended", alpha: float | None = None) -> bool:
    """The run shows the effect below delta: its contradiction test rejects at alpha_dis(h, config) (or at alpha)."""
    a = alpha_dis(h, config) if alpha is None else alpha

    def below(p: Any) -> bool:
        return p is not None and math.isfinite(p) and p <= a

    if h == "H5a":
        return bool((res.get("evaluable_control_only") and below(res.get("p_dis_control")))
                    or (res.get("evaluable") and below(res.get("p_dis_contrast"))))
    return bool(res.get("evaluable") and below(res.get("p_dis")))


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


def decide(results: dict[str, dict[str, dict[str, Any] | None]], config: str | list[str] = "recommended") -> dict[str, dict[str, Any]]:
    """results[h][setting] -> run-level result (None or absent: the run is missing). Each hypothesis's decision over the
    runs of the configuration."""
    pvals, info = {}, {}
    for h in HYPOTHESES:
        runs = results.get(h, {})
        want = runs_of(h, config)
        ok = [s for s in want if runs.get(s) and runs[s].get("evaluable") and math.isfinite(runs[s].get("p", float("nan")))]
        all_eval = len(ok) == len(want)
        pvals[h] = max(runs[s]["p"] for s in ok) if all_eval else 1.0
        info[h] = {"runs": want, "all_evaluable": all_eval, "evaluable_runs": ok,
                   "reach_delta": {s: reaches_delta(h, runs[s]) for s in ok},
                   "contradicting_runs": [s for s in want if runs.get(s) and contradicts(h, runs[s], config)]}
    hm = holm(pvals)
    out = {}
    for h in HYPOTHESES:
        i = info[h]
        confirmed = hm[h]["rejected"] and i["all_evaluable"] and all(i["reach_delta"].values())
        disconfirmed = bool(i["contradicting_runs"])
        assert not (confirmed and disconfirmed), h
        out[h] = {"decision": "confirmed" if confirmed else "disconfirmed" if disconfirmed else "inconclusive",
                  "p_iut": pvals[h], "holm": hm[h], **i, "delta": DELTA[h], "theta0": THETA0[h],
                  "alpha_dis": alpha_dis(h, config), "config": config_name(config)}
    return out


# --- driver --------------------------------------------------------------------------------------------------

FEATURES: dict[str, Callable] = {"H1": features_h1, "H2a": features_h2a, "H2b": features_h2b, "H2c": features_h2a, "H3": features_h3,
                                 "H4": features_h4, "H5a": features_h5a, "H5b": features_h5b}
STATS: dict[str, Callable] = {"H1": stats_h1, "H2a": stats_h2a, "H2b": stats_h2b, "H2c": stats_h2c, "H3": stats_h3, "H4": stats_h4,
                              "H5a": stats_h5a, "H5b": stats_h5b}


def run_statistics(per_set: dict[str, list[dict[str, Any]]], tables: dict[str, dict[str, Any]], recs: list[dict[str, Any]],
                   hyps: list[str], alpha_of: Callable[[str], float]) -> dict[str, dict[str, Any]]:
    """One run's statistics for the hypotheses hyps (alpha_of(h): the level of its reported upper bound)."""
    idx = by_item_sample(recs)
    out = {}
    for h in hyps:
        its = per_set[SETS_OF[h]]
        f = FEATURES[h](its, idx, tables) if h == "H3" else FEATURES[h](its, idx)
        kw = {} if h == "H2c" else {"alpha_for_bound": alpha_of(h)}
        out[h] = STATS[h](f, **kw)
    return out


def item_sets(items: dict[str, dict[str, Any]], set_of: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    per_set = {name: cell_items(items, set_of, name) for name in set(SETS_OF.values())}
    return per_set, {it["item_id"]: knapsack_table(it) for it in per_set["C_E2-KNAP"]}


def analyse(items: dict[str, dict[str, Any]], set_of: dict[str, str], runs: dict[str, list[dict[str, Any]] | None],
            config: str | list[str] = "recommended") -> dict[str, Any]:
    """The confirmatory analysis: every hypothesis in every run of the configuration, and the decisions."""
    per_set, tables = item_sets(items, set_of)
    results: dict[str, dict[str, Any]] = {h: {} for h in HYPOTHESES}
    for setting, recs in runs.items():
        if recs is None or setting not in config_runs(config):
            continue
        hyps = [h for h in HYPOTHESES if setting in runs_of(h, config)]
        for h, r in run_statistics(per_set, tables, recs, hyps, lambda h: alpha_dis(h, config)).items():
            results[h][setting] = r
    return {"results": results, "decisions": decide(results, config), "config": config_name(config)}


# --- the second-family replication (secondary; docs/preregistration/2026-12-02-rerun.md §3.10) -----------------------
# Qwen3-14B with thinking, on the same frozen items (no knapsack), with the same statistics. Its own decisions use the
# run-level rule with Holm over its seven hypotheses and contradictions at 0.05/7; "holds in both families" needs the
# gpt-oss decision "confirmed" and Qwen3-14B's "supports" (an intersection-union test for each hypothesis; across the
# seven combined statements the familywise error can approach 0.10, since a false one can come from either family's
# Holm error at 0.05). It is reported separately and never changes a gpt-oss decision. Dropping the replication
# removes this block and nothing else.


def replication_decisions(rep: dict[str, dict[str, Any] | None], confirmatory: dict[str, dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
    pvals = {h: (rep[h]["p"] if rep.get(h) and rep[h].get("evaluable") and math.isfinite(rep[h].get("p", float("nan")))
                 else 1.0) for h in REPLICATION_HYPOTHESES}
    hm = holm(pvals)
    out = {}
    for h in REPLICATION_HYPOTHESES:
        r = rep.get(h)
        supports = bool(r and r.get("evaluable") and hm[h]["rejected"] and reaches_delta(h, r))
        contra = bool(r and contradicts(h, r, alpha=ALPHA_REPLICATION))
        assert not (supports and contra), h
        gpt = (confirmatory or {}).get(h, {}).get("decision")
        out[h] = {"decision": "supports" if supports else "contradicts" if contra else "inconclusive", "holm": hm[h],
                  "alpha_dis": ALPHA_REPLICATION, "evaluable": bool(r and r.get("evaluable")), "gpt_oss_decision": gpt,
                  "holds_in_both_families": gpt == "confirmed" and supports}
    return out


def analyse_replication(items: dict[str, dict[str, Any]], set_of: dict[str, str], recs: list[dict[str, Any]] | None,
                        confirmatory: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    per_set, tables = item_sets(items, set_of)
    rep = run_statistics(per_set, tables, recs, REPLICATION_HYPOTHESES, lambda h: ALPHA_REPLICATION) if recs else {}
    return {"results": rep, "decisions": replication_decisions(rep, confirmatory), "setting": REPLICATION[0]}


def markdown_replication(rep: dict[str, Any], meta: dict[str, Any]) -> str:
    L = ["# Pre-registered rerun (2026-12-02): the second-family replication (Qwen3-14B with thinking)", "",
         "Secondary, and reported separately: it never changes a gpt-oss decision (docs/preregistration/2026-12-02-rerun.md "
         "§3.10). Holm over its seven hypotheses; contradiction at 0.05/7.", ""]
    if meta.get("deviations"):
        L += ["## Deviations found by the script", ""] + [f"- {d}" for d in meta["deviations"]] + [""]
    L += ["| Hypothesis | estimate | p | Holm threshold | p (contradiction) | evaluable | Qwen3-14B | gpt-oss | holds in both families |",
          "|---|---|---|---|---|---|---|---|---|"]
    for h in REPLICATION_HYPOTHESES:
        d, r = rep["decisions"][h], rep["results"].get(h) or {}
        est = (r.get("r_control"), r.get("contrast")) if h == "H5a" else r.get("estimate")
        p_dis = (r.get("p_dis_control"), r.get("p_dis_contrast")) if h == "H5a" else r.get("p_dis")
        L.append(f"| {h} | {fmt(est)} | {fmt(r.get('p'))} | {fmt(d['holm']['threshold'])} | {fmt(p_dis)} | {d['evaluable']} | "
                 f"**{d['decision']}** | {d['gpt_oss_decision'] or '–'} | {'yes' if d['holds_in_both_families'] else 'no'} |")
    return "\n".join(L) + "\n"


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
    config = res.get("config", "recommended")
    L = ["# Pre-registered rerun (2026-12-02): confirmatory results", "",
         "Generated by `analysis/prereg_confirmatory.py`, frozen at the tag `prereg-2026-12-02`; the decision rules are in "
         f"docs/preregistration/2026-12-02-rerun.md §3.9. Configuration: `{config}`.", ""]
    if meta.get("deviations"):
        L += ["## Deviations found by the script", ""] + [f"- {d}" for d in meta["deviations"]] + [""]
    L += ["## Decisions", "", "| Hypothesis | Decision | IUT p | Holm threshold | runs reaching delta | contradicting runs |",
          "|---|---|---|---|---|---|"]
    for h, d in res["decisions"].items():
        reach = sum(d["reach_delta"].values())
        L.append(f"| {h} | **{d['decision']}** | {fmt(d['p_iut'])} | {fmt(d['holm']['threshold'])} | {reach} of {len(d['runs'])} | "
                 f"{', '.join(d['contradicting_runs']) or '–'} |")
    L += ["", "## Runs", "", "| Hypothesis | Run | estimate | 95% CI | p | p (contradiction) | upper bound at alpha_dis | evaluable |",
          "|---|---|---|---|---|---|---|---|"]
    for h in HYPOTHESES:
        for s in runs_of(h, config):
            r = res["results"][h].get(s)
            if r is None:
                L.append(f"| {h} | {s} | (no run) | | | | | |")
                continue
            if h == "H5a":
                L.append(f"| {h} | {s} | r_C {fmt(r['r_control'])}, D {fmt(r['contrast'])} (ratio {fmt(r['ratio'])}) | "
                         f"{fmt(r['r_control_ci95'])}; {fmt(r['contrast_ci95'])} | {fmt(r['p'])} | "
                         f"{fmt(r['p_dis_control'])}; {fmt(r['p_dis_contrast'])} | {fmt(r['r_control_ucb_dis'])}; "
                         f"{fmt(r['contrast_ucb_dis'])} | {r['evaluable']} |")
            else:
                L.append(f"| {h} | {s} | {fmt(r['estimate'])} | {fmt(r.get('ci95'))} | {fmt(r['p'])} | {fmt(r.get('p_dis'))} | "
                         f"{fmt(r.get('ucb_dis'))} | {r['evaluable']} |")
    extra = []
    for h in ("H2a", "H2b"):
        for s in runs_of(h, config):
            r = res["results"][h].get(s)
            if r:
                extra.append(f"| {h} | {s} | {fmt(r['ok_colouring_share_by_copy'])} | {r['first_fit_matches']} |")
    if extra:
        L += ["", "Ok colourings by copy (H2a: c2, c3, c4; H2b: L-XORD, L-XORD-OUT) and responses equal to a first-fit "
              "colouring:", "", "| Hypothesis | Run | ok share by copy | first-fit matches |", "|---|---|---|---|"] + extra
    h5 = [f"| {s} | {fmt(r['incomplete_rate_k3'])} | {fmt(r['incomplete_rate_fewest'])} | {r['pairs']} |"
          for s in runs_of("H5b", config) if (r := res["results"]["H5b"].get(s))]
    if h5:
        L += ["", "H5b: missing or truncated responses by question, and complete pairs:", "",
              "| Run | k = 3 | fewest colours | complete pairs |", "|---|---|---|---|"] + h5
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs-root", type=Path, default=REPO / "data" / "runs")
    ap.add_argument("--items", type=Path, default=ITEMS)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--runs", default="recommended",
                    help="recommended (both gpt-oss runs: the confirmatory analysis), replication (Qwen3-14B, the "
                         "secondary replication, next to the gpt-oss decisions), or one gpt-oss setting (only after "
                         "§2.3's budget stop; reported as a deviation)")
    a = ap.parse_args(argv)
    replication = a.runs == "replication"
    chosen = config_runs("recommended" if replication else a.runs)
    items, set_of, problems = load_items(a.items)
    dirs = find_runs(a.runs_root)
    deviations = list(problems)
    if chosen != ALL_RUNS:
        deviations.append(f"configuration {config_name(chosen)} instead of recommended (allowed only after the budget stop "
                          f"of §2.3); alpha_dis {alpha_dis('H1', chosen):.5f}")
    wanted = chosen + (REPLICATION if replication else [])
    runs = {}
    for setting, d in dirs.items():
        if setting not in wanted:
            runs[setting] = None
            continue
        if d is None:
            deviations.append(f"{setting}: no run found ({SETTINGS[setting]})")
            runs[setting] = None
            continue
        recs = load_records(d)
        deviations += [f"{setting} ({d.name}): {x}" for x in run_deviations(setting, d, a.items, recs)]
        runs[setting] = recs
    res = analyse(items, set_of, {s_: r for s_, r in runs.items() if s_ in chosen}, chosen)
    meta = {"runs": {s_: (d.name if d else None) for s_, d in dirs.items() if s_ in wanted}, "deviations": deviations}
    a.out.mkdir(parents=True, exist_ok=True)
    if replication:
        rep = analyse_replication(items, set_of, runs.get(REPLICATION[0]), res["decisions"])
        (a.out / "replication.json").write_text(json.dumps(jsonable({**meta, **rep}), indent=1) + "\n")
        (a.out / "replication.md").write_text(markdown_replication(rep, meta))
        print(markdown_replication(rep, meta))
        return 0
    (a.out / "confirmatory.json").write_text(json.dumps(jsonable({**meta, **res}), indent=1) + "\n")
    (a.out / "confirmatory.md").write_text(markdown(res, meta))
    print(markdown(res, meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
