"""C E7 (solver-order answer lines): do the colourings follow the order the answer must be written in? Exploratory.

    python analysis/solver_order.py                    # writes analysis/out/solver_order.{json,md}
    python analysis/solver_order.py --items FILE --run "gpt-oss-20b low=data/runs/<run_id>" [--run ...] [--no-traces]

Reads the C E7 item file (default: the pilot set, data/items/c-e7-pilot/C_E7_dev_s1.jsonl.gz) and the scored runs
(data/runs/<run>/scored.jsonl.gz, and raw.jsonl.gz for the traces). No API calls. By default each setting's run is
found by its pattern under data/runs (`RUNS`); a setting with no run is left out with a note on stderr, and two runs matching one pattern are
refused. The design is in src/reasoning_heuristics/generators/c_e7.py and docs/verticals/C_constructive.md (E7).

Every base graph has six copies, all the same labelled graph: s1 the control (answer in the listing order pi_L), s2 the
answer in DSATUR's visiting order sigma_D, s3 in largest-first order sigma_LF, s4 in a random order pi_R, s5 listed in
sigma_D with the answer in pi_L (s2's orders swapped), s6 as s2 with the answer line first. A response *equals* a
first fit when its colouring is the same partition (colour names ignored). Responses that are not ok colourings equal
nothing and are not correct. The named partitions of a base (`params.fingerprints`):

    P_L   first fit in pi_L (the listing of every copy but s5)    P_LF      first fit in sigma_LF = LF's colouring
    P_D   first fit in sigma_D = DSATUR's colouring                P_R       first fit in pi_R (s4's answer order)
    P_lam first fit in label order                                 FF-OUT    first fit in the copy's answer order
                                                                   FF-LIST   first fit in the copy's listing (s5: P_D)

Per copy (per setting, pooled and by stratum): responses, ok colourings, correct (of all responses and of ok
colourings), answers written in the requested order (no `order_differs_from_requested` flag), the share equal to each
named partition, and as a chance level the share expected if every response were random-order first fit (the items'
RO-FF distribution; for a partition none of its 10,000 runs produced, the mass of all unobserved outcomes, an upper
bound). With traces: the share of reasoning traces whose first colouring pass follows the copy's listing, and its
answer order (Kendall tau >= 0.8 with that order; analysis/trace_coding.py).

Indices, one value per base (its samples averaged). With m(x, F) = 1 when the response on copy x equals F, the pair
index of a control x0 and a copy x1 with fingerprints F0 (x0's) and F1 (x1's) is

    I = [m(x1, F1) - m(x0, F1)] + [m(x0, F0) - m(x1, F0)],    from -2 to 2.

- S-DSATUR (s1, s2; P_L, P_D): the answer line in DSATUR's order against the listing-order control. The
  pre-registration's H2a index (docs/preregistration/2026-12-02-rerun.md §3.2) with one crossed copy.
- S-LF (s1, s3; P_L, P_LF) and S-RAND (s1, s4; P_L, P_R).
- S-ANSWER (s1; s2, s3, s4): H2a's form over the three answer-order copies, the mean of their three pair indices.
- S-LISTING (s1, s5; P_L, P_D): DSATUR's order as the listing, the answer line keeping pi_L.
- S-FIRST (s1, s6; P_L, P_D): DSATUR's answer order stated before the graph.
- POSITION (s6, s2; P_L, P_D): the same answer order last (s2) against first (s6). Positive if the answer line pulls
  harder when it is the last vertex list in the prompt.
- Accuracy contrasts ACC-sX: correct on copy sX minus correct on s1, per base (the samples averaged).

Randomisation test. If the copies' wording changes nothing, the copies of a base are exchangeable. The copy labels of
the copies an index uses are permuted at random within every base, the same relabelling for both samples (so the test
stays exact even if a prompt's two samples are dependent), 20,000 times: p_up = (1 + #{permuted mean >= observed}) /
20,001 for a positive index, and p_down the same for <=. Standard errors treat bases as clusters.

What the outcomes would mean:
- the writing order is the solving order: S-DSATUR, S-LF and S-RAND > 0; S-FIRST about S-DSATUR; S-LISTING and
  POSITION about 0; ACC-s2 > 0 on GAP bases (DSATUR is optimal there and first fit in pi_L is not);
- the last vertex list before the question, not the writing order: S-DSATUR > 0, S-FIRST about 0, POSITION > 0;
- the listing order drives construction: S-DSATUR about 0 and S-LISTING > 0 (ACC-s5 > 0 on GAP bases);
- no order use: every index about 0.
"""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_coding import TAU_FOLLOW, code_colouring  # noqa: E402

from reasoning_heuristics.generators.c_e7 import COPIES, DESIGN, STRATA  # noqa: E402
from reasoning_heuristics.heuristics.answers import colouring_key  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
ITEMS = REPO / "data" / "items" / "c-e7-pilot" / "C_E7_dev_s1.jsonl.gz"
RUNS_ROOT = REPO / "data" / "runs"
OUT_JSON = REPO / "analysis" / "out" / "solver_order.json"
OUT_MD = REPO / "analysis" / "out" / "solver_order.md"
RUNS = {  # setting -> its run directory's pattern under data/runs
    "gpt-oss-20b low": "*-c-e7-pilot-gpt-oss-20b-thinking-low",
    "gpt-oss-120b low": "*-c-e7-pilot-gpt-oss-120b-thinking-low",
    "Qwen3-14B thinking": "*-c-e7-pilot-qwen3-14b-thinking-high",
}
FPS = ("listing", "dsatur", "lf", "random", "label")  # the named partitions P_L, P_D, P_LF, P_R, P_lam
FP_LABEL = {"listing": "P_L", "dsatur": "P_D (DSATUR)", "lf": "P_LF (LF)", "random": "P_R", "label": "P_lam"}
L, D, LF, R = (FPS.index(x) for x in ("listing", "dsatur", "lf", "random"))
CI = {c: i for i, c in enumerate(COPIES)}
PERMUTATIONS = 20_000
PERM_SEED = 20261202
ORDER_FLAG = "order_differs_from_requested"


def pair_index(S: np.ndarray, x0: int, x1: int, f0: int, f1: int) -> np.ndarray:
    """Per unit: [m(x1, F1) - m(x0, F1)] + [m(x0, F0) - m(x1, F0)], from S[unit, copy, fingerprint]."""
    return (S[:, x1, f1] - S[:, x0, f1]) + (S[:, x0, f0] - S[:, x1, f0])


# name -> (the copies it uses, in position order; the index from S[unit, position, fingerprint])
INDICES: dict[str, tuple[tuple[str, ...], Any]] = {
    "S-DSATUR": (("s1-LIST", "s2-ANS-DSATUR"), lambda S: pair_index(S, 0, 1, L, D)),
    "S-LF": (("s1-LIST", "s3-ANS-LF"), lambda S: pair_index(S, 0, 1, L, LF)),
    "S-RAND": (("s1-LIST", "s4-ANS-RAND"), lambda S: pair_index(S, 0, 1, L, R)),
    "S-ANSWER": (("s1-LIST", "s2-ANS-DSATUR", "s3-ANS-LF", "s4-ANS-RAND"),
                 lambda S: (pair_index(S, 0, 1, L, D) + pair_index(S, 0, 2, L, LF) + pair_index(S, 0, 3, L, R)) / 3),
    "S-LISTING": (("s1-LIST", "s5-RELIST-DSATUR"), lambda S: pair_index(S, 0, 1, L, D)),
    "S-FIRST": (("s1-LIST", "s6-ANS-DSATUR-FIRST"), lambda S: pair_index(S, 0, 1, L, D)),
    "POSITION": (("s6-ANS-DSATUR-FIRST", "s2-ANS-DSATUR"), lambda S: pair_index(S, 0, 1, L, D)),
}
INDEX_MEANING = {
    "S-DSATUR": "answer line in DSATUR's order (s2) vs the listing-order control (s1)",
    "S-LF": "answer line in largest-first order (s3) vs s1",
    "S-RAND": "answer line in a random order (s4) vs s1",
    "S-ANSWER": "the pre-registration's H2a form over s2, s3 and s4 vs s1",
    "S-LISTING": "DSATUR's order as the listing, answer line in pi_L (s5) vs s1",
    "S-FIRST": "DSATUR's answer order stated before the graph (s6) vs s1",
    "POSITION": "DSATUR's answer order last (s2) vs first (s6)",
}


# --- loading ----------------------------------------------------------------------------------------------------------


def load_items(path: Path = ITEMS) -> dict[str, dict[str, Any]]:
    items = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            it = json.loads(line)
            if (it["vertical"], it["eval_id"]) == ("C", "E7"):
                items[it["item_id"]] = it
    if not items:
        raise ValueError(f"{path}: no C E7 items")
    return items


def bases_of(items: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """base_hash -> {"stratum", "copies": {copy: item}, "keys": {name: partition key}}; every base must be complete."""
    by: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for it in items.values():
        by[it["base_hash"]][it["params"]["copy"]] = it
    out = {}
    for b, copies in sorted(by.items()):
        if sorted(copies) != sorted(COPIES):
            raise ValueError(f"base {b}: copies {sorted(copies)}")
        s1 = copies["s1-LIST"]
        keys = {name: "|".join(",".join(c) for c in s1["params"]["fingerprints"][name]) for name in FPS}
        if len(set(keys.values())) != len(FPS):
            raise ValueError(f"base {b}: the named first fits are not distinct")
        for c, it in copies.items():
            if it["params"]["fingerprints"] != s1["params"]["fingerprints"]:
                raise ValueError(f"base {b}: {c} records other fingerprints")
            if colouring_key(it["predictions"]["FF-OUT (AR)"]["answer"]) != keys[DESIGN[c][1]]:
                raise ValueError(f"base {b}: {c}'s FF-OUT is not first fit in its answer order")
        out[b] = {"stratum": s1["params"]["stratum"], "copies": copies, "keys": keys}
    return out


def find_run(pattern: str, runs_root: Path = RUNS_ROOT) -> Path | None:
    found = sorted(d for d in runs_root.glob(pattern) if (d / "scored.jsonl.gz").exists())
    if len(found) > 1:
        raise SystemExit(f"two or more runs match {pattern!r}: {[d.name for d in found]}; name one with --run")
    return found[0] if found else None


def load_run(run_dir: Path, items: dict[str, dict[str, Any]], traces: bool) -> dict[tuple[str, int], dict[str, Any]]:
    """(item_id, sample) -> {key, ok, correct, in_order, trace}: the response's partition key (None unless an ok
    colouring), whether it is correct, whether it was written in the requested order, and its trace codes."""
    recs: dict[tuple[str, int], dict[str, Any]] = {}
    with gzip.open(run_dir / "scored.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["item_id"] not in items:
                continue
            ok = r.get("category") == "ok" and isinstance(r.get("parsed"), dict)
            recs[(r["item_id"], int(r.get("sample", 0)))] = {
                "key": (r.get("answer_key") or colouring_key(r["parsed"])) if ok else None, "ok": ok,
                "correct": ok and r.get("correct") is True, "in_order": ok and ORDER_FLAG not in (r.get("flags") or []),
                "parsed": r["parsed"] if ok else None, "trace": None}
    raw = run_dir / "raw.jsonl.gz"
    if traces and raw.exists():
        with gzip.open(raw, "rt", encoding="utf-8") as fh:
            for line in fh:
                x = json.loads(line)
                rec = recs.get((x["item_id"], int(x.get("sample", 0))))
                if rec is None or not rec["ok"]:
                    continue
                msg = ((x.get("response") or {}).get("choices") or [{}])[0].get("message") or {}
                text = msg.get("reasoning") or ""
                if text:
                    fp = code_colouring(text, items[x["item_id"]], rec["parsed"], msg.get("content") or "")["first_pass"]
                    rec["trace"] = None if fp is None else {k: fp["tau"].get(k) for k in ("LIST", "OUT")}
    return recs


# --- statistics -------------------------------------------------------------------------------------------------------


def unit_arrays(bases: dict[str, dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]], samples: list[int]) -> dict[str, Any]:
    """M[unit, copy, fingerprint], OK and CORRECT[unit, copy], one unit per (base, sample), bases in sorted order."""
    n = len(bases) * len(samples)
    M = np.zeros((n, len(COPIES), len(FPS)))
    OK = np.zeros((n, len(COPIES)))
    COR = np.zeros((n, len(COPIES)))
    missing = 0
    u = 0
    for b in sorted(bases):
        for s in samples:
            for c, it in bases[b]["copies"].items():
                r = recs.get((it["item_id"], s))
                if r is None:
                    missing += 1
                    continue
                OK[u, CI[c]] = r["ok"]
                COR[u, CI[c]] = r["correct"]
                for f, name in enumerate(FPS):
                    M[u, CI[c], f] = r["key"] is not None and r["key"] == bases[b]["keys"][name]
            u += 1
    return {"M": M, "OK": OK, "COR": COR, "missing": missing, "samples": len(samples), "bases": sorted(bases)}


def perm_pvalues(A: np.ndarray, rng: np.random.Generator, draws: int = PERMUTATIONS) -> tuple[float, float]:
    """One-sided Monte Carlo p-values for mean(A[:, 0]), the observed labelling, against the relabellings in A's
    columns (one row per base; every column equally likely under the null): (p for a positive mean, p for a negative
    one), each (1 + #{draws at least as extreme}) / (1 + draws). nan with no bases or no draws."""
    n = A.shape[0]
    if n == 0 or draws <= 0:
        return float("nan"), float("nan")
    obs = A[:, 0].mean()
    idx = rng.integers(0, A.shape[1], size=(draws, n))
    sims = A[np.arange(n)[None, :], idx].mean(axis=1)
    return (float((1 + (sims >= obs - 1e-12).sum()) / (1 + draws)),
            float((1 + (sims <= obs + 1e-12).sum()) / (1 + draws)))


def summarise(A: np.ndarray, rng: np.random.Generator, draws: int) -> dict[str, Any]:
    """A[base, permutation]: column 0 the observed labelling."""
    n = A.shape[0]
    est = float(A[:, 0].mean()) if n else float("nan")
    se = float(A[:, 0].std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    p_up, p_down = perm_pvalues(A, rng, draws)
    return {"bases": n, "estimate": round(est, 4), "se": round(se, 4), "p_up": round(p_up, 5), "p_down": round(p_down, 5)}


def index_table(arr: dict[str, Any], rows: np.ndarray, rng: np.random.Generator, draws: int) -> dict[str, Any]:
    """Every index and accuracy contrast over the bases selected by the boolean `rows` (one per base)."""
    M, COR, k = arr["M"], arr["COR"], arr["samples"]
    nb = len(arr["bases"])
    out: dict[str, Any] = {}
    for name, (copies, fn) in INDICES.items():
        S = M[:, [CI[c] for c in copies], :]
        perms = list(itertools.permutations(range(len(copies))))
        A = np.stack([fn(S[:, list(p), :]) for p in perms], axis=1)  # column 0 is the identity
        A_b = A.reshape(nb, k, len(perms)).mean(axis=1)[rows]
        out[name] = summarise(A_b, rng, draws)
    for c in COPIES[1:]:
        d = COR[:, CI[c]] - COR[:, CI["s1-LIST"]]
        A_b = np.stack([d, -d], axis=1).reshape(nb, k, 2).mean(axis=1)[rows]
        out[f"ACC-{c.split('-')[0]}"] = summarise(A_b, rng, draws)
    return out


def copy_table(bases: dict[str, dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]], samples: list[int],
               keep: set[str]) -> dict[str, Any]:
    out = {}
    for c in COPIES:
        listing, answer, _ = DESIGN[c]
        t: dict[str, Any] = {"responses": 0, "missing": 0, "ok": 0, "correct": 0, "in_order": 0,
                             "equals": {**{name: 0 for name in FPS}, "FF-OUT": 0, "FF-LIST": 0},
                             "ro_ff_share": {**{name: 0.0 for name in FPS}, "FF-OUT": 0.0, "FF-LIST": 0.0},
                             "traces": 0, "first_pass_follows": {"listing": 0, "answer order": 0}}
        for b in sorted(keep):
            it = bases[b]["copies"][c]
            keys = dict(bases[b]["keys"], **{"FF-OUT": bases[b]["keys"][answer], "FF-LIST": bases[b]["keys"][listing]})
            dist = it["predictions"]["RO-FF (C3)"]["distribution"]
            for s in samples:
                t["responses"] += 1
                for name, key in keys.items():
                    t["ro_ff_share"][name] += float(dist.get(key, dist.get("_other", 0.0)))
                r = recs.get((it["item_id"], s))
                if r is None:
                    t["missing"] += 1
                    continue
                t["ok"] += r["ok"]
                t["correct"] += r["correct"]
                t["in_order"] += r["in_order"]
                for name, key in keys.items():
                    t["equals"][name] += r["key"] is not None and r["key"] == key
                if r["trace"] is not None:
                    t["traces"] += 1
                    t["first_pass_follows"]["listing"] += (r["trace"]["LIST"] or 0) >= TAU_FOLLOW
                    t["first_pass_follows"]["answer order"] += (r["trace"]["OUT"] or 0) >= TAU_FOLLOW
        n = t["responses"]
        t["ro_ff_share"] = {k: round(v / n, 4) if n else None for k, v in t["ro_ff_share"].items()}
        out[c] = t
    return out


def analyse(items: dict[str, dict[str, Any]], recs: dict[tuple[str, int], dict[str, Any]], draws: int = PERMUTATIONS,
            seed: int = PERM_SEED) -> dict[str, Any]:
    bases = bases_of(items)
    samples = sorted({s for (_, s) in recs}) or [0]
    arr = unit_arrays(bases, recs, samples)
    rng = np.random.default_rng(seed)
    res: dict[str, Any] = {"bases": len(bases), "samples": samples, "missing_responses": arr["missing"], "by_stratum": {}}
    for label, keep in [("all", set(bases))] + [(s, {b for b, v in bases.items() if v["stratum"] == s}) for s in STRATA]:
        rows = np.array([b in keep for b in arr["bases"]])
        res["by_stratum"][label] = {"bases": len(keep), "copies": copy_table(bases, recs, samples, keep),
                                    "indices": index_table(arr, rows, rng, draws) if keep else {}}
    return res


def build(item_path: Path, runs: dict[str, Path], traces: bool = True, draws: int = PERMUTATIONS) -> dict[str, Any]:
    items = load_items(item_path)
    res: dict[str, Any] = {"description": "C E7 colourings against first fit in each named order; see analysis/solver_order.py",
                           "items": str(item_path.relative_to(REPO)) if item_path.is_relative_to(REPO) else str(item_path),
                           "by_setting": {}}
    for setting, run_dir in runs.items():
        recs = load_run(run_dir, items, traces)
        if not recs:  # fail loudly: a run that answered other items (or none) is a wrong path, not an empty setting
            raise SystemExit(f"{setting}: run {run_dir} has no scored records for the items in {item_path}; "
                             "check the run directory and --items")
        res["by_setting"][setting] = {"run": run_dir.name, **analyse(items, recs, draws)}
    return res


# --- report -----------------------------------------------------------------------------------------------------------


def _pct(a: float, b: float) -> str:
    return f"{a / b:.2f}" if b else "–"


def markdown(res: dict[str, Any]) -> str:
    out = ["# C E7 solver-order answer lines: answers", "",
           f"Generated by `analysis/solver_order.py` from `{res['items']}` (exploratory; see the script's docstring for the "
           "copies, the indices and what each outcome means). Shares are of all responses; a response that is not an ok "
           "colouring equals nothing and is not correct. P_L, P_D, P_LF, P_R and P_lam are first fit in pi_L, sigma_D "
           "(= DSATUR), sigma_LF (= LF), pi_R and label order; FF-OUT is first fit in the copy's answer order and FF-LIST "
           "in its listing. In brackets: the share expected under random-order first fit.", ""]
    for setting, sb in res["by_setting"].items():
        out += [f"## {setting} (`{sb['run']}`)", "",
                f"{sb['bases']} bases, samples {sb['samples']}, {sb['missing_responses']} responses missing.", ""]
        for stratum, block in sb["by_stratum"].items():
            if not block["bases"]:
                continue
            out += [f"### {'All bases' if stratum == 'all' else 'Stratum ' + stratum} ({block['bases']} bases)", "",
                    "| copy | responses | ok | correct | written in order | = P_L | = P_D (DSATUR) | = P_LF (LF) | = P_R | = P_lam "
                    "| = FF-OUT | = FF-LIST | traces | 1st pass follows listing | follows answer order |",
                    "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for c, t in block["copies"].items():
                n, e, ro = t["responses"], t["equals"], t["ro_ff_share"]
                cells = [f"{_pct(e[k], n)} [{ro[k]:.3f}]" for k in ("listing", "dsatur", "lf", "random", "label", "FF-OUT", "FF-LIST")]
                out.append(f"| {c} | {n} | {_pct(t['ok'], n)} | {_pct(t['correct'], n)} | {_pct(t['in_order'], n)} | "
                           + " | ".join(cells) + f" | {t['traces']} | {_pct(t['first_pass_follows']['listing'], t['traces'])} | "
                           f"{_pct(t['first_pass_follows']['answer order'], t['traces'])} |")
            out += ["", "| index | what it contrasts | bases | estimate | SE | p (> 0) | p (< 0) |", "|---|---|---|---|---|---|---|"]
            for name, v in block["indices"].items():
                what = INDEX_MEANING.get(name) or f"correct on {name[4:]} minus correct on s1"
                out.append(f"| {name} | {what} | {v['bases']} | {v['estimate']:+.3f} | {v['se']:.3f} | {v['p_up']:.4f} | {v['p_down']:.4f} |")
            out.append("")
    if not res["by_setting"]:
        out.append("No C E7 runs found.")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--items", type=Path, default=ITEMS, help="the C E7 item file the runs answered")
    ap.add_argument("--run", action="append", default=[], metavar="SETTING=DIR",
                    help="a run directory for a setting (repeatable); default: the patterns in RUNS under data/runs")
    ap.add_argument("--runs-root", type=Path, default=RUNS_ROOT)
    ap.add_argument("--no-traces", action="store_true", help="skip the trace coding (faster)")
    ap.add_argument("--draws", type=int, default=PERMUTATIONS)
    ap.add_argument("--out-json", type=Path, default=OUT_JSON)
    ap.add_argument("--out-md", type=Path, default=OUT_MD)
    a = ap.parse_args(argv)
    if a.run:
        runs = {k: Path(v) for k, _, v in (r.partition("=") for r in a.run)}
    else:
        runs = {s: d for s, pat in RUNS.items() if (d := find_run(pat, a.runs_root)) is not None}
        for s in sorted(set(RUNS) - set(runs)):  # a setting not run yet is reported, not silently left out
            print(f"note: no C E7 run found for {s} (pattern {RUNS[s]!r}); it is not in this report", file=sys.stderr)
    if not runs:
        print(f"no C E7 runs found under {a.runs_root} (patterns {sorted(RUNS.values())}); nothing written", file=sys.stderr)
        return 2
    res = build(a.items, runs, traces=not a.no_traces, draws=a.draws)
    a.out_json.parent.mkdir(parents=True, exist_ok=True)
    a.out_json.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    a.out_md.write_text(markdown(res))
    print(f"wrote {a.out_md} and {a.out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
