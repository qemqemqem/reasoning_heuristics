"""The per-item strategy likelihood on the repeat-sample runs (docs/PER_ITEM_LIKELIHOOD.md).

The eight cheap runs redrawn with a second sample (PR #51; data/runs/2026-11-19-repeat-*: Qwen3-14B and -32B direct,
gpt-oss-20b and -120b at low effort, on pc20 and pc40) give every item two samples. On each gated unit of each run
(16 fits) this fits both samples twice under one noise model: with independent draws (the current likelihood), and
with the per-item likelihood (`UnitModel(per_item=True)`: a strategy distribution per item, theta ~ Dirichlet(alpha
pi), alpha estimated), each with cluster-bootstrap intervals. From each fit it draws fake pair data sets (every item
answered twice, `fake.simulate_samples`; alpha = infinity for the independent fit) and compares them with the data:

- **recurrence**: on the items answered (ok, on the channel) in both samples, the number whose two answers are the
  same wrong answer, by sample 0's class (matching no zoo member, a zoo member's answer, a special token), as in
  docs/NOISE_MODEL.md §4.7; with `--templates`, also the unmatched repeats that are a template's answer;
- **predictive checks**: the four single-answer checks of the prelim script (the shares of answers equal to a
  slipping member's answer, beyond every slipping member's reach, special tokens, each inside the fake data sets'
  5-95% range, and the distance profile's p >= 0.05), on both samples' answers; and four pair checks, the counts of
  same-wrong repeats in each class and of identical answers (right or wrong) inside the fake data sets' 5-95% range.

The fake data plant each fit's point estimate as it is (every weight, no rounding) with all its noise parameters.

    OMP_NUM_THREADS=1 python analysis/per_item_eval.py fits --noise KEQ-r --workers 3 --out analysis/out/per_item/fits_KEQ-r.json
    OMP_NUM_THREADS=1 python analysis/per_item_eval.py fits --noise KEQ-r --templates --workers 3 \\
        --out analysis/out/per_item/fits_KEQ-r_templates.json
    python analysis/per_item_eval.py tables [--write-doc | --check]   # docs/PER_ITEM_LIKELIHOOD.md's tables

Nothing here calls a model; it reads the committed runs and items.
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import dataclasses  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import multiprocessing as mp  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from collections import defaultdict  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import noise_model_eval as NE  # noqa: E402
import prelim_2026_11_18 as P  # noqa: E402
from noise_model_tables import SHORT, UNITS, md, run_label  # noqa: E402

from reasoning_heuristics.identify import agreement  # noqa: E402
from reasoning_heuristics.identify.engine import identifiability, weight_ranges  # noqa: E402
from reasoning_heuristics.identify.fake import Scenario, simulate_samples  # noqa: E402
from reasoning_heuristics.identify.likelihood import UnitModel  # noqa: E402
from reasoning_heuristics.identify.mixture import UNEXPLAINED, fit, noise_params  # noqa: E402
from reasoning_heuristics.identify.noise import NoiseModel  # noqa: E402
from reasoning_heuristics.identify.templates import template_preds  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "analysis" / "out" / "per_item"
DOC = REPO / "docs" / "PER_ITEM_LIKELIHOOD.md"
REPEAT_PATTERN = "2026-11-19-repeat-*"
CLASSES = ("unmatched", "member", "special")
PAIR_CHECKS = ("same_wrong_unmatched", "same_wrong_member", "same_wrong_special", "same_answer")


# =============================================================================================
# fits
# =============================================================================================


def load(runs_root: Path) -> list[tuple[str, str, str]]:
    """The repeat runs and the gated units of their item sets, as (item set, unit, run id)."""
    sets: dict[str, Any] = {}
    rids = sorted(d.name for d in runs_root.glob(REPEAT_PATTERN) if (d / "scored.jsonl.gz").exists())
    if len(rids) != 8:
        raise FileNotFoundError(f"expected the 8 repeat runs under {runs_root}, found {rids}")
    runs = {rid: P.load_run(runs_root, rid, sets) for rid in rids}
    P._CTX.update(sets=sets, runs=runs)
    return [(runs[r]["item_set"], n, r) for r in rids for n in P.GATED[runs[r]["item_set"]]]


def responses(name: str, run_id: str) -> list:
    return [r for r, it in P._CTX["runs"][run_id]["pairs"] if P.unit_name(it) == name]


def weights_of(res, um: UnitModel, ident: dict[str, Any]) -> dict[str, Any]:
    out = {lab: {"pi": float(p), "lo": float(a), "hi": float(b)} for lab, p, a, b in zip(res.labels, res.pi, res.lo, res.hi)}
    if ident["deficiency"]:
        names = [g.name for g in um.columns] + [res.labels[-1]]
        lo_r, hi_r = weight_ranges(res.pi, ident["null_basis"])
        for lab in ident["involved"]:
            c = ident["columns"].index(lab)
            out[names[c]].update({"identified": False, "range": [float(lo_r[c]), float(hi_r[c])]})
    return out


def fit_summary(res, um: UnitModel, ident: dict[str, Any], T) -> dict[str, Any]:
    st = NE.state_of(res, T)
    out = {"weights": weights_of(res, um, ident), "eps": res.eps, "eps_ci": list(res.eps_ci), "loglik": res.loglik,
           "n_rows": res.n_rows, "n_clusters": res.n_clusters, "converged": res.converged, "iters": res.iters,
           "state": {k: v[0].tolist() if v.ndim > 1 else float(v[0]) for k, v in st.items()},
           "eps_at_cap": bool(T.slip_identified and res.eps >= um.noise.eps_max - 1e-6)}
    if "per_item" in res.extra:
        out["per_item"] = res.extra["per_item"]
    return out


def scenario_of(um: UnitModel, res, noise: NoiseModel, alpha: float | None) -> Scenario:
    """The fit's point estimate as a fake model: every column's weight on its first member, q, the noise parameters."""
    st = {k: np.asarray(v) for k, v in res.extra["state"].items()}
    prm = noise_params(st, noise, [g.members[0] for g in um.columns], um.strata_index()[0] if noise.q == "strata" else None)
    w = {g.members[0]: float(p) for g, p in zip(um.columns, res.pi[:-1]) if p > 0}
    return Scenario("fit", "mix", weights=w, q=float(res.pi[-1]), params=prm, alpha=alpha)


class Classifier:
    """Correctness and zoo class of (item, answer), cached; with templates, which templates give the answer."""

    def __init__(self, um: UnitModel):
        self.um = um
        self.cache: dict[tuple[int, str], tuple[bool, str, tuple[str, ...]]] = {}

    def __call__(self, i: int, y: str) -> tuple[bool, str, tuple[str, ...]]:
        k = (i, y)
        if k not in self.cache:
            um = self.um
            tmpl = tuple(lbl for lbl in um.extra_labels if (p := um.pred(i, lbl)).kind == "det" and p.key == y)
            self.cache[k] = (agreement.is_correct(um, i, y), NE.answer_class(um, i, y), tmpl)
        return self.cache[k]


def pair_counts(pairs: dict[int, tuple[str, str]], cls: Classifier, templates: list[str]) -> dict[str, float]:
    """Same wrong answer on both samples, by sample 0's class; identical answers; unmatched repeats per template."""
    out = {f"same_wrong_{c}": 0 for c in CLASSES}
    out["same_answer"] = 0
    out.update({f"template:{t}": 0 for t in templates})
    for i, (a, b) in pairs.items():
        if a != b:
            continue
        out["same_answer"] += 1
        right, c, tmpl = cls(i, a)
        if right:
            continue
        out[f"same_wrong_{c}"] += 1
        if c == "unmatched":
            for t in tmpl:
                out[f"template:{t}"] += 1
    return out


def fit_job(args: tuple) -> dict[str, Any]:
    set_name, name, run_id, cand, templates, n_boot, n_sims, ppc_reps = args
    t0 = time.time()
    noise = NoiseModel.parse(cand)
    unit = P._unit(set_name, name)
    extra = template_preds if templates else None
    um = UnitModel(unit, noise=noise, extra_members=extra)
    P.check_ties(set_name, name, um)
    obs, exc = um.observations(responses(name, run_id))
    by_sample: dict[int, set[int]] = defaultdict(set)
    for ob in obs:
        by_sample[ob.response.sample].add(ob.item)
    if set(by_sample) != {0, 1}:
        raise ValueError(f"{name} {run_id}: samples {sorted(by_sample)}, expected 0 and 1")
    T_i = um.tensors(obs)
    T_p = dataclasses.replace(T_i, per_item=True)  # the same rows; a second UnitModel would rebuild the spaces
    seed = P.job_seed("per-item", name, run_id, cand, str(templates))
    ident = identifiability(um, rng=np.random.default_rng(seed))
    res_i = fit(T_i, n_boot=n_boot, rng=np.random.default_rng(seed))
    res_p = fit(T_p, n_boot=n_boot, rng=np.random.default_rng(seed))
    rep: dict[str, Any] = {"unit": name, "run_id": run_id, "item_set": set_name, "noise": noise.to_json(),
                           "templates": templates, "seed": seed, "groups": [g.members for g in um.columns],
                           "excluded": exc.to_json(), "n_rows": len(obs),
                           "items_by_samples": res_p.extra["per_item"]["items_by_samples"],
                           "independent": fit_summary(res_i, um, ident, T_i),
                           "per_item": fit_summary(res_p, um, ident, T_p),
                           "dloglik": res_p.loglik - res_i.loglik}
    if templates:
        rep["template_labels"] = um.extra_labels
        rep["answers_equal_template"] = NE.template_matches(um, obs)
    # observed: the items answered (ok, on the channel) in both samples
    keys = {(ob.item, ob.response.sample): ob.key for ob in obs}
    pair_items = sorted(by_sample[0] & by_sample[1])
    cls = Classifier(um)
    observed = pair_counts({i: (keys[(i, 0)], keys[(i, 1)]) for i in pair_items}, cls, um.extra_labels)
    rep["observed"] = {"items_answered_twice": len(pair_items), "counts": observed,
                       "reach": P.reach_stats(um, obs, T_i), "near": P.nearest_distances(um, obs)}
    rows = sorted(keys)  # the observed (item, sample) design
    for which, res, alpha in (("independent", res_i, None), ("per_item", res_p, res_p.extra["per_item"]["alpha"])):
        sc = scenario_of(um, res, noise, alpha)
        rng = np.random.default_rng(seed + (1 if which == "per_item" else 2))
        counts, reach, near = [], [], []
        for r in range(n_sims):
            s = simulate_samples(um, sc, rng, 2)
            counts.append(pair_counts({i: (s[0][i].key, s[1][i].key) for i in pair_items}, cls, um.extra_labels))
            if r < ppc_reps:
                sim = [s[k][i] for i, k in rows]
                reach.append(P.reach_stats(um, sim, um.tensors(sim)))
                near.append(P.near_shares(um, sim))
        keys_c = list(counts[0])
        arr = {k: np.array([c[k] for c in counts], dtype=float) for k in keys_c}
        pred = {k: {"mean": float(v.mean()), "p05_p95": [float(np.percentile(v, 5)), float(np.percentile(v, 95))]}
                for k, v in arr.items()}
        sim_single = {k: {"mean": float(np.mean([x[k] for x in reach])),
                          "p05_p95": [float(np.percentile([x[k] for x in reach], p)) for p in (5, 95)]} for k in NE.CHECKS}
        dc = P.distance_check(rep["observed"]["near"], np.array(near))
        fails = [k for k in NE.CHECKS if not sim_single[k]["p05_p95"][0] - 1e-9 <= rep["observed"]["reach"][k]
                 <= sim_single[k]["p05_p95"][1] + 1e-9]
        if dc["p_value"] < 0.05:
            fails.append("distance")
        pair_fails = [k for k in PAIR_CHECKS if not pred[k]["p05_p95"][0] - 1e-9 <= observed[k] <= pred[k]["p05_p95"][1] + 1e-9]
        rep[which]["predicted"] = pred
        rep[which]["ppc"] = {"simulated": sim_single, "distance_check": dc, "fails": fails, "pair_fails": pair_fails,
                             "pass": not fails, "pairs_pass": not pair_fails}
    rep["seconds"] = round(time.time() - t0, 1)
    return P.to_jsonable(rep)


def cmd_fits(a: argparse.Namespace) -> int:
    t0 = time.time()
    targets = load(a.runs_root)
    if a.only:
        targets = [t for t in targets if any(o in f"{t[1]} {t[2]}" for o in a.only.split(";"))]
    jobs = [(s, n, r, a.noise, a.templates, a.n_boot, a.sims, a.ppc_reps) for s, n, r in targets]
    jobs.sort(key=lambda j: ("colouring" not in j[1], j[1], j[2]))  # the slow colouring fits first
    out: dict[str, dict[str, Any]] = defaultdict(dict)
    with mp.get_context("fork").Pool(a.workers) as pool:
        for rep in pool.imap_unordered(fit_job, jobs, chunksize=1):
            out[rep["unit"]][rep["run_id"]] = rep
            print(f"[{time.time() - t0:6.0f}s] {rep['unit']} {rep['run_id']} ({rep['seconds']} s)", flush=True)
    doc = {"noise": a.noise, "noise_model": NoiseModel.parse(a.noise).to_json(), "templates": a.templates,
           "command": " ".join(sys.argv), "settings": {"n_boot": a.n_boot, "sims": a.sims, "ppc_reps": a.ppc_reps},
           "git": P.git_state(), "seconds": round(time.time() - t0), "fits": out}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(P.to_jsonable(doc), indent=1, sort_keys=True) + "\n")
    print(f"wrote {a.out} ({round(time.time() - t0)} s)")
    return 0


# =============================================================================================
# observed: where the repeated unmatched answers lie (data only, no fit)
# =============================================================================================


def observed_job(args: tuple) -> dict[str, Any]:
    """The items whose two samples are the same unmatched wrong answer: how far that answer is from the nearest zoo
    member, and whether it is within a slipping member's reach under KEQ-r (so that a slip shared by both samples
    could produce it) or beyond every member's reach (only q, or a member the zoo lacks)."""
    set_name, name, run_ids = args
    um = UnitModel(P._unit(set_name, name), noise=NoiseModel.parse("KEQ-r"))
    out = {}
    for run_id in run_ids:
        obs, _ = um.observations(responses(name, run_id))
        T = um.tensors(obs)
        s = T.slips
        reach = ((T.A[:, s] + T.B0[:, s] + T.C[:, s].sum(2)) > 0).any(1)
        row = {(ob.item, ob.response.sample): n for n, ob in enumerate(obs)}
        reps = []
        for (i, k), n in row.items():
            if k != 0 or (i, 1) not in row or obs[row[(i, 1)]].key != obs[n].key:
                continue
            y = obs[n].key
            if agreement.is_correct(um, i, y) or NE.answer_class(um, i, y) != "unmatched":
                continue
            reps.append(n)
        near = P.nearest_distances(um, [obs[n] for n in reps])
        out[run_id] = {"repeats": len(reps), "within_reach": int(reach[reps].sum()) if reps else 0,
                       "reach": um.reach, "nearest": near["bins"]}
    return {"unit": name, "runs": out}


def cmd_observed(a: argparse.Namespace) -> int:
    t0 = time.time()
    targets = load(a.runs_root)
    by_unit: dict[tuple[str, str], list[str]] = defaultdict(list)
    for s, n, r in targets:
        by_unit[(s, n)].append(r)
    with mp.get_context("fork").Pool(a.workers) as pool:
        res = pool.map(observed_job, [(s, n, rs) for (s, n), rs in by_unit.items()], chunksize=1)
    doc = {"command": " ".join(sys.argv), "git": P.git_state(), "units": {r["unit"]: r["runs"] for r in res},
           "seconds": round(time.time() - t0)}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(P.to_jsonable(doc), indent=1, sort_keys=True) + "\n")
    print(f"wrote {a.out} ({round(time.time() - t0)} s)")
    return 0


# =============================================================================================
# tables (docs/PER_ITEM_LIKELIHOOD.md)
# =============================================================================================

FITS = {"plain": OUT / "fits_KEQ-r.json", "templates": OUT / "fits_KEQ-r_templates.json"}
RECOVERY = [OUT / f"recovery_{x}_KEQ-r.json" for x in ("pc20", "pc20_colouring", "pc20_knapsack", "pc20_ah", "pc40")]
# (whichever exist: the pc20 run whole, or split by unit as per_item_run.sh runs it)


def ordered(fits: dict[str, Any]) -> list[tuple[str, str]]:
    """(unit, run) in the order of docs/NOISE_MODEL.md's recurrence table: unit, then Qwen3 direct, then gpt-oss."""
    order = NE.REPEAT_RUNS
    return [(u, r) for u in UNITS for r in sorted(fits.get(u, {}), key=lambda r: order.index(r.replace("2026-11-19-repeat-", "2026-11-18-")))]


def short_run(rid: str) -> str:
    return run_label(rid.replace("2026-11-19-repeat-", "2026-11-18-"))


def alpha_cell(fp: dict[str, Any]) -> str:
    info = fp["per_item"]
    if not info["identified"]:
        return "not identified"
    lo, hi = info["log_alpha_ci"]
    f = lambda u: f"{math.exp(u):.2g}" if math.exp(u) < 1e3 else f"{math.exp(u):.0e}".replace("e+0", "e")  # noqa: E731
    bound = {"lower": " (lower bound)", "upper": " (upper bound)"}.get(info["at_bound"] or "", "")
    return f"{f(info['log_alpha'])} [{f(lo)}, {f(hi)}]{bound}"


def lam_cell(fp: dict[str, Any]) -> str:
    """λ and its bootstrap interval; ‡ marks an estimate at a bound of α, where that interval can be too narrow (the
    replicates start at the estimate's α; docs/PER_ITEM_LIKELIHOOD.md §2.2)."""
    info = fp["per_item"]
    if not info["identified"]:
        return "–"
    lo, hi = info["same_strategy_ci"]
    mark = " ‡" if info["at_bound"] else ""
    return f"{info['same_strategy']:.2f} [{lo:.2f}, {hi:.2f}]{mark}"


def table_alpha(docs: dict[str, Any]) -> str:
    rows = []
    for u, r in ordered(docs["plain"]):
        row = [SHORT[u], short_run(r), docs["plain"][u][r]["observed"]["items_answered_twice"]]
        for k in ("plain", "templates"):
            rep = docs[k].get(u, {}).get(r)
            if rep is None:
                row += ["–", "–", "–"]
                continue
            row += [alpha_cell(rep["per_item"]), lam_cell(rep["per_item"]), f"{rep['dloglik']:+.1f}"]
        rows.append(row)
    return md(["Unit", "Run", "Items answered twice", "α [95%]", "Same strategy, 1/(1+α)", "Δ log L",
               "With templates: α [95%]", "Same strategy", "Δ log L"], rows)


def table_recurrence(docs: dict[str, Any]) -> str:
    rows = []
    for u, r in ordered(docs["plain"]):
        p, t = docs["plain"][u][r], docs["templates"].get(u, {}).get(r)
        row = [SHORT[u], short_run(r), p["observed"]["items_answered_twice"]]
        for c in CLASSES:
            k = f"same_wrong_{c}"
            cell = f"{p['observed']['counts'][k]} / {p['independent']['predicted'][k]['mean']:.1f} / {p['per_item']['predicted'][k]['mean']:.1f}"
            if t is not None:
                cell += f" · {t['independent']['predicted'][k]['mean']:.1f} / {t['per_item']['predicted'][k]['mean']:.1f}"
            row.append(cell)
        if t is not None and t.get("template_labels"):
            o = sum(t["observed"]["counts"][f"template:{x}"] for x in t["template_labels"])
            ei = sum(t["independent"]["predicted"][f"template:{x}"]["mean"] for x in t["template_labels"])
            ep = sum(t["per_item"]["predicted"][f"template:{x}"]["mean"] for x in t["template_labels"])
            row.append(f"{o} / {ei:.1f} / {ep:.1f}")
        else:
            row.append("–")
        rows.append(row)
    tot = {}
    for k in ("plain", "templates"):
        for which in ("observed", "independent", "per_item"):
            for c in CLASSES:
                key = f"same_wrong_{c}"
                tot[(k, which, c)] = sum((docs[k][u][r]["observed"]["counts"][key] if which == "observed"
                                          else docs[k][u][r][which]["predicted"][key]["mean"])
                                         for u, r in ordered(docs[k]))
    rows.append(["**All 16 fits**", "", sum(docs["plain"][u][r]["observed"]["items_answered_twice"] for u, r in ordered(docs["plain"]))]
                + [f"{tot[('plain', 'observed', c)]:.0f} / {tot[('plain', 'independent', c)]:.1f} / {tot[('plain', 'per_item', c)]:.1f} · "
                   f"{tot[('templates', 'independent', c)]:.1f} / {tot[('templates', 'per_item', c)]:.1f}" for c in CLASSES]
                + [template_total(docs["templates"])])
    head = "observed / independent / per-item · with templates: independent / per-item"
    return md(["Unit", "Run", "Items answered twice", f"Unmatched: {head}", f"Member's answer: {head}",
               f"Special token: {head}", "Unmatched repeats of a template's answer: observed / independent / per-item (with templates)"],
              rows)


def template_total(fits: dict[str, Any]) -> str:
    o = ei = ep = 0.0
    for u, r in ordered(fits):
        t = fits[u][r]
        for x in t.get("template_labels", []):
            o += t["observed"]["counts"][f"template:{x}"]
            ei += t["independent"]["predicted"][f"template:{x}"]["mean"]
            ep += t["per_item"]["predicted"][f"template:{x}"]["mean"]
    return f"{o:.0f} / {ei:.1f} / {ep:.1f}"


def moved(i: dict[str, Any], p: dict[str, Any], tol: float = 0.03) -> str:
    """Weights that move by more than tol between the independent and the per-item fit, largest first."""
    out = []
    for lab, wi in i["weights"].items():
        wp = p["weights"][lab]
        d = wp["pi"] - wi["pi"]
        if abs(d) > tol:
            short = lab.replace(" (A1 template)", "")
            out.append((abs(d), f"{short} {wi['pi']:.2f} → {wp['pi']:.2f}"))
    return "; ".join(s for _, s in sorted(out, reverse=True)) or "none"


def table_weights(docs: dict[str, Any], key: str) -> str:
    rows = []
    for u, r in ordered(docs[key]):
        rep = docs[key][u][r]
        i, p = rep["independent"], rep["per_item"]
        q = UNEXPLAINED
        rows.append([SHORT[u], short_run(r), f"{i['weights'][q]['pi']:.2f} → {p['weights'][q]['pi']:.2f}",
                     f"{i['eps']:.2f} → {p['eps']:.2f}", moved(i, p),
                     f"{max(wi['hi'] - wi['lo'] for wi in i['weights'].values()):.2f} → "
                     f"{max(wp['hi'] - wp['lo'] for wp in p['weights'].values()):.2f}"])
    return md(["Unit", "Run", "π₀ (q): independent → per-item", "ε", "Weights that move by more than 0.03",
               "Widest 95% interval"], rows)


def table_ppc(docs: dict[str, Any]) -> str:
    rows = []
    for u, r in ordered(docs["plain"]):
        cells = [SHORT[u], short_run(r)]
        for k in ("plain", "templates"):
            rep = docs[k].get(u, {}).get(r)
            for which in ("independent", "per_item"):
                if rep is None:
                    cells.append("–")
                    continue
                ppc = rep[which]["ppc"]
                f = ", ".join(ppc["fails"]) or "pass"
                pf = ", ".join(x.replace("same_wrong_", "").replace("same_answer", "same answer") for x in ppc["pair_fails"]) or "pass"
                cells.append(f"{f}; pairs: {pf}")
        rows.append(cells)
    return md(["Unit", "Run", "Independent", "Per-item", "With templates: independent", "Per-item"], rows)


def table_recovery(paths: list[Path]) -> str:
    rows = []
    for path in paths:
        doc = json.loads(path.read_text())
        for u in UNITS:
            if u not in doc["units"]:
                continue
            ud = doc["units"][u]
            for name, s in ud["scenarios"].items():
                w = s["weights"]
                ss = s["same_strategy"]
                planted = name.replace("mix alpha=", "60/30/10, α = ").replace("inf", "∞ (independent)").replace("null_q", "pure q")
                if name == "null_q" and u == "C_E5/3-SAT (partial assignment given)":
                    planted += " †"  # fails by definition under the strata q (NOISE_MODEL §4.3)
                gate = "PASS" if w["pass"] else "fail (" + ", ".join(k for k in ("bias", "coverage", "width") if not w["gates"][k]) + ")"
                bca = (" / BCa " + ("PASS" if w["bca"]["pass"] else "fail")) if "bca" in w else ""
                if "coverage" in ss:
                    a = (f"{ss['truth_same_strategy']:.2f} / {ss['mean_same_strategy']:.2f} / {ss['coverage']:.2f} / "
                         f"{ss['median_width']:.2f}")
                    ag = "PASS" if ss["pass"] else "fail (" + ", ".join(k for k in ("bias", "coverage", "width") if not ss["gates"][k]) + ")"
                else:
                    a, ag = "not identified", "–"
                ind = s.get("independent")
                icell = (f"{ind['max_abs_bias']:.3f} / {ind['min_coverage']:.2f} / {ind['median_width']:.2f}" if ind else "–")
                rows.append([SHORT[u], f"{ud['n_items']} ({doc['label']})", planted,
                             f"{w['max_abs_bias']:.3f} / {w['min_coverage']:.2f} / {w['median_width']:.2f}", f"{gate}{bca}",
                             a, ag, icell])
    return md(["Unit", "Items", "Planted", "Weights: max |bias| / min coverage / median width", "Weights' gates (percentile intervals)",
               "Same strategy 1/(1+α): truth / mean / coverage / median width", "α's gates", "Independent fit's weights: max |bias| / min coverage / median width"],
              rows).replace("max |bias|", "max \\|bias\\|")


def table_observed(path: Path) -> str:
    """The repeated unmatched answers: within a slipping member's reach under KEQ-r, and the nearest member's distance."""
    doc = json.loads(path.read_text())
    bins = ("1", "2", "3", "4-6", ">6", "no member")
    rows = []
    for u in UNITS:
        runs = doc["units"].get(u, {})
        for r in sorted(runs, key=lambda r: NE.REPEAT_RUNS.index(r.replace("2026-11-19-repeat-", "2026-11-18-"))):
            x = runs[r]
            if not x["repeats"]:
                continue
            rows.append([SHORT[u], short_run(r), x["repeats"], f"{x['within_reach']} (reach {x['reach']})"]
                        + [x["nearest"].get(b, 0) for b in bins])
    return md(["Unit", "Run", "Repeated unmatched answers", "Within a slipping member's reach"]
              + [f"Nearest member at {b}" if b != "no member" else "No member to compare" for b in bins], rows)


def settings_line(docs: dict[str, Any]) -> str:
    s = docs["plain_doc"]["settings"]
    assert docs["templates_doc"]["settings"] == s, "the fits with and without templates were run with different settings"
    return (f"Settings: both samples, {s['n_boot']} cluster-bootstrap draws per fit; {s['sims']} fake pair data sets per fit "
            f"for the recurrence and the pair checks, the first {s['ppc_reps']} of them for the single-answer checks.")


def tables() -> dict[str, str]:
    docs = {}
    for k, p in FITS.items():
        d = json.loads(p.read_text())
        if d["noise"] != "KEQ-r" or bool(d["templates"]) != (k == "templates"):
            raise SystemExit(f"{p} is not KEQ-r with templates={k == 'templates'}")
        docs[k] = d["fits"]
        docs[f"{k}_doc"] = d
    return {"settings": settings_line(docs), "alpha": table_alpha(docs), "recurrence": table_recurrence(docs),
            "weights": table_weights(docs, "plain"), "weights-templates": table_weights(docs, "templates"),
            "ppc": table_ppc(docs), "recovery": table_recovery([p for p in RECOVERY if p.exists()]),
            "observed": table_observed(OUT / "observed.json")}


def splice(doc: str, tabs: dict[str, str]) -> str:
    def sub(m: "re.Match[str]") -> str:
        name = m.group(1)
        if name not in tabs:
            raise KeyError(f"no table named {name!r}")
        return f"<!-- BEGIN pi:{name} -->\n{tabs[name]}\n<!-- END pi:{name} -->"

    return re.sub(r"<!-- BEGIN pi:([\w-]+) -->.*?<!-- END pi:\1 -->", sub, doc, flags=re.S)


def cmd_tables(a: argparse.Namespace) -> int:
    tabs = tables()
    if not (a.write_doc or a.check):
        for k, v in tabs.items():
            print(f"## {k}\n\n{v}\n")
        return 0
    old = DOC.read_text()
    new = splice(old, tabs)
    if a.check:
        if new != old:
            print(f"{DOC} is out of date: run python analysis/per_item_eval.py tables --write-doc", file=sys.stderr)
            return 1
        return 0
    DOC.write_text(new)
    print(f"wrote {DOC}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fits")
    f.add_argument("--noise", required=True, help="a name in noise.CANDIDATES or an option string")
    f.add_argument("--templates", action="store_true", help="add the exploratory template members (docs/TEMPLATES.md)")
    f.add_argument("--runs-root", type=Path, default=REPO / "data" / "runs")
    f.add_argument("--n-boot", type=int, default=1000)
    f.add_argument("--sims", type=int, default=400, help="fake pair data sets per fit (recurrence, pair checks)")
    f.add_argument("--ppc-reps", type=int, default=50, help="of those, how many feed the single-answer checks")
    f.add_argument("--workers", type=int, default=3)
    f.add_argument("--only", default=None, help="';'-separated substrings of 'unit run_id' to keep")
    f.add_argument("--out", type=Path, required=True)
    o = sub.add_parser("observed", help="where the repeated unmatched answers lie (data only)")
    o.add_argument("--runs-root", type=Path, default=REPO / "data" / "runs")
    o.add_argument("--workers", type=int, default=3)
    o.add_argument("--out", type=Path, default=OUT / "observed.json")
    t = sub.add_parser("tables")
    t.add_argument("--write-doc", action="store_true")
    t.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    return {"fits": cmd_fits, "observed": cmd_observed, "tables": cmd_tables}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
