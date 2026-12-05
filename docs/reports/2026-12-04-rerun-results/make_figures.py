"""Figures for the rerun-results report (report.tex). Run from the repo root:

    python docs/reports/2026-12-04-rerun-results/make_figures.py

It reads committed outputs only and makes no API calls:

    analysis/out/prereg_2026_12_02/confirmatory.json    the gpt-oss decisions and each run's statistics
    analysis/out/prereg_2026_12_02/replication.json     Qwen3-14B's (the second-family replication)
    analysis/out/solver_order.json                      the C E7 solver-order pilot (exploratory)
    data/runs/2026-12-03-prereg-*/scored.jsonl.gz       two descriptive counts: IMPOSSIBLE answers on I E6, and the
                                                        records the scorer read generously
    data/runs/2026-12-03-c-e7-pilot-*/scored.jsonl.gz   generous reads on C E7's s6 copy, and what they equal
    data/items/c-e7-pilot/C_E7_dev_s1.jsonl.gz          C E7's named first fits, for that check

It prints every number it computes that the text quotes. It writes figures/*.pdf. It needs the project on the path
(for the scorer's list of generous flags), so run it with the project's environment, as the analysis scripts.

Palette: as the earlier reports for gpt-oss (blue #2a78d6 gpt-oss-120b, orange #eb6834 gpt-oss-20b). Qwen3-14B is
aqua #1baf7a here: the earlier reports' yellow fails the normal-vision check against orange (the dataviz validator,
Delta E 13.7 < 15), and blue, orange and aqua pass every check. Marker shape carries the role too: circles for the
confirmatory gpt-oss runs, diamonds for the Qwen3-14B replication.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
from reasoning_heuristics.evals.scoring import GENEROUS_FLAGS  # noqa: E402

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#8a8984", "#e4e3df"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "figure.facecolor": "white",
    "axes.facecolor": "white", "savefig.bbox": "tight", "savefig.pad_inches": 0.03, "pdf.fonttype": 42,
})


def load(p: str) -> dict:
    return json.load(open(REPO / p))


CONF = load("analysis/out/prereg_2026_12_02/confirmatory.json")
REPL = load("analysis/out/prereg_2026_12_02/replication.json")
SO = load("analysis/out/solver_order.json")

# setting label in the outputs -> (short label, colour, marker)
RUNS = {
    "gpt-oss-20b low": ("gpt-oss-20b, low effort", ORANGE, "o"),
    "gpt-oss-120b low": ("gpt-oss-120b, low effort", BLUE, "o"),
    "Qwen3-14B thinking": ("Qwen3-14B, thinking", AQUA, "D"),
}
ORDER = list(RUNS)


def result(h: str, run: str) -> dict | None:
    """One run's statistics for hypothesis h: the gpt-oss runs from confirmatory.json (keyed by hypothesis, then run),
    Qwen3-14B from replication.json (keyed by hypothesis only; no H3, since it skipped knapsack)."""
    if run == "Qwen3-14B thinking":
        assert REPL["setting"] == run, REPL["setting"]
        return REPL["results"].get(h)
    return CONF["results"][h][run]


def style_axis(ax, grid_axis: str = "x") -> None:
    ax.grid(axis=grid_axis, color=GRID, lw=0.5)
    ax.set_axisbelow(True)


# =====================================================================================================================
# 1. The decisions: every run's estimate and 95% interval against the smallest effect of interest
# =====================================================================================================================

PANELS = [  # (hypothesis, title, statistic, delta, theta0, x limits)
    ("H1", "H1  first fit, listed order", "share of wrong colourings", 0.10, None, (0, 0.62)),
    ("H2a", "H2a  answer order (C E1)", "answer-order index", 0.10, 0.0, (-0.12, 0.92)),
    ("H2b", "H2b  answer order (I E6)", "answer-order index", 0.10, 0.0, (-0.12, 0.92)),
    ("H2c", "H2c  answer vs listing order", "answer order's share of the two", 0.5, None, (0.3, 1.02)),
    ("H3", "H3  greedy packing excess", "excess, share of wrong packings", 0.05, 0.0, (-0.02, 0.25)),
    ("H4", "H4  textbook answer", "difference in textbook share", 0.10, 0.0, (-0.02, 0.5)),
    ("H5a:rC", "H5a (i)  give-ups on controls", "IMPOSSIBLE share on controls", 0.2, None, (0, 1.02)),
    ("H5a:D", "H5a (ii)  controls vs half of stuck", "contrast D", 0.0, None, (-0.12, 0.6)),
    ("H5b", "H5b  \u201cuse 3\u201d vs \u201cfewest\u201d", "\u0394 success (use 3 \u2212 fewest)", -0.10, 0.0,
     (-0.16, 0.24)),
]


def point(h: str, run: str) -> tuple[float, float | None, float | None, bool] | None:
    """(estimate, lo, hi, evaluable) for one panel, or None where the run did not test it."""
    key = h.split(":")[0]
    r = result(key, run)
    if r is None:
        return None
    if h == "H5a:rC":
        return r["r_control"], *r["r_control_ci95"], r["evaluable"]
    if h == "H5a:D":
        return r["contrast"], *r["contrast_ci95"], r["evaluable"]
    lo, hi = r["ci95"]
    return r["estimate"], lo, hi, r["evaluable"]


def decision_line(h: str) -> str:
    key = h.split(":")[0]
    g = CONF["decisions"][key]["decision"]
    q = REPL["decisions"].get(key, {}).get("decision", "not tested")
    return f"gpt-oss {g} · Qwen3 {q}"


def fig_decisions() -> None:
    fig, axes = plt.subplots(3, 3, figsize=(6.9, 4.2), gridspec_kw={"hspace": 1.15, "wspace": 0.16})
    for ax, (h, title, stat, delta, theta0, xlim) in zip(axes.flat, PANELS):
        style_axis(ax)
        ax.set_xlim(*xlim)
        ax.set_ylim(len(ORDER) - 0.4, -0.6)
        ax.axvline(delta, color=INK2, lw=0.9, ls=(0, (3, 2)), zorder=1)
        if theta0 is not None:
            ax.axvline(theta0, color=MUTED, lw=0.6, zorder=1)
        for j, run in enumerate(ORDER):
            label, colour, marker = RUNS[run]
            p = point(h, run)
            if p is None:
                ax.text(xlim[0] + 0.02 * (xlim[1] - xlim[0]), j, "not tested (no knapsack)", va="center",
                        fontsize=6.2, color=MUTED)
                continue
            est, lo, hi, ok = p
            if h == "H2c":
                r = result("H2c", run)
                n_a, n_l = r["answer_order_matches"], r["listing_order_matches"]
                ax.plot([est], [j], marker=marker, ms=5.5, color=colour, mec="white", mew=0.5, zorder=3, ls="none")
                ax.text(est - 0.03, j, f"{n_a} vs {n_l}", va="center", ha="right", fontsize=6.2, color=INK2)
                continue
            if lo is not None:
                ax.plot([lo, hi], [j, j], color=colour if ok else MUTED, lw=1.6, solid_capstyle="round", zorder=2)
            ax.plot([est], [j], marker=marker, ms=5.5, color=colour if ok else "white", mec=colour if ok else MUTED,
                    mew=0.5 if ok else 1.1, zorder=3, ls="none")
            if not ok:
                ax.text(max(hi, delta) + 0.04 * (xlim[1] - xlim[0]), j, "not evaluable", va="center", fontsize=6.2,
                        color=MUTED)
        ax.set_yticks(range(len(ORDER)))
        if ax in axes[:, 0]:
            ax.set_yticklabels([RUNS[r][0] for r in ORDER], fontsize=6.6)
        else:
            ax.set_yticklabels([])
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="x", labelsize=6.4)
        ax.set_xlabel(stat, fontsize=6.6, labelpad=1.5)
        ax.set_title(f"{title}\n{decision_line(h)}", fontsize=6.3, loc="left", color=INK, pad=3, linespacing=1.25)
    fig.savefig(OUT / "decisions.pdf")
    plt.close(fig)


# =====================================================================================================================
# 2. C E7: which first fit the answers equal, copy by copy (exploratory)
# =====================================================================================================================

COPIES = ["s1-LIST", "s2-ANS-DSATUR", "s3-ANS-LF", "s4-ANS-RAND", "s5-RELIST-DSATUR", "s6-ANS-DSATUR-FIRST"]
COPY_LABEL = {
    "s1-LIST": "s1  control: answer in the listing order",
    "s2-ANS-DSATUR": "s2  answer in DSATUR's order",
    "s3-ANS-LF": "s3  answer in largest-first order",
    "s4-ANS-RAND": "s4  answer in a random order",
    "s5-RELIST-DSATUR": "s5  listed in DSATUR's order,\n      answer in the old listing order",
    "s6-ANS-DSATUR-FIRST": "s6  as s2, answer line before the graph",
}


def so_copy(run: str, copy: str, stratum: str = "all") -> dict:
    return SO["by_setting"][run]["by_stratum"][stratum]["copies"][copy]


def fig_solver_copies() -> None:
    fig, axes = plt.subplots(1, 3, figsize=(6.9, 2.25), sharey=True, gridspec_kw={"wspace": 0.1})
    for ax, run in zip(axes, ORDER):
        label, colour, _ = RUNS[run]
        style_axis(ax)
        for j, c in enumerate(COPIES):
            d = so_copy(run, c)
            n = d["responses"]
            out, lst = d["equals"]["FF-OUT"] / n, d["equals"]["FF-LIST"] / n
            ax.plot([min(out, lst), max(out, lst)], [j, j], color=GRID, lw=2.2, zorder=1)
            if c == "s1-LIST":  # the two orders are the same on the control
                ax.plot([out], [j], marker="o", ms=5.5, color=INK2, mec="white", mew=0.5, zorder=3)
                continue
            ax.plot([lst], [j], marker="o", ms=6.2, mfc="white", mec=INK2, mew=1.1, zorder=3)
            ax.plot([out], [j], marker="o", ms=4.6, color=colour, mec="white", mew=0.4, zorder=4)
        ax.set_xlim(0, 0.82)
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        ax.set_title(label, fontsize=7.4, loc="left", color=INK, pad=3)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", labelsize=6.6)
    axes[0].set_yticks(range(len(COPIES)))
    axes[0].set_yticklabels([COPY_LABEL[c] for c in COPIES], fontsize=6.6)
    axes[0].set_ylim(len(COPIES) - 0.5, -0.6)
    fig.legend(handles=[
        plt.Line2D([], [], marker="o", ls="none", color=INK2, label="first fit in the order the answer is written in"),
        plt.Line2D([], [], marker="o", ls="none", mfc="white", mec=INK2, label="first fit in the order the graph is listed in"),
    ], loc="upper center", bbox_to_anchor=(0.55, 0.0), ncol=2, frameon=False, fontsize=6.8)
    fig.savefig(OUT / "solver_copies.pdf")
    plt.close(fig)


# =====================================================================================================================
# 3. C E7: the pair indices, and accuracy on the DSATUR-order copy (exploratory)
# =====================================================================================================================

INDICES = [
    ("S-DSATUR", "S-DSATUR  answer in DSATUR's order (s2)"),
    ("S-LF", "S-LF  answer in largest-first order (s3)"),
    ("S-RAND", "S-RAND  answer in a random order (s4)"),
    ("S-LISTING", "S-LISTING  listed in DSATUR's order (s5)"),
    ("S-FIRST", "S-FIRST  DSATUR's order stated first (s6)"),
    ("POSITION", "POSITION  stated last (s2) vs first (s6)"),
]


def fig_solver_indices() -> None:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.9, 2.2), gridspec_kw={"width_ratios": [1.45, 1], "wspace": 0.55})
    style_axis(a1)
    offsets = {run: (k - 1) * 0.24 for k, run in enumerate(ORDER)}
    for j, (name, _) in enumerate(INDICES):
        for run in ORDER:
            label, colour, marker = RUNS[run]
            ix = SO["by_setting"][run]["by_stratum"]["all"]["indices"][name]
            y = j + offsets[run]
            a1.plot([ix["estimate"] - 1.96 * ix["se"], ix["estimate"] + 1.96 * ix["se"]], [y, y], color=colour, lw=1.4,
                    solid_capstyle="round", zorder=2)
            a1.plot([ix["estimate"]], [y], marker=marker, ms=4.6, color=colour, mec="white", mew=0.5, zorder=3)
    a1.axvline(0, color=INK2, lw=0.7, zorder=1)
    a1.set_yticks(range(len(INDICES)))
    a1.set_yticklabels([t for _, t in INDICES], fontsize=6.6)
    a1.set_ylim(len(INDICES) - 0.5, -0.6)
    a1.set_xlim(-0.55, 1.4)
    a1.spines["left"].set_visible(False)
    a1.tick_params(axis="y", length=0)
    a1.tick_params(axis="x", labelsize=6.6)
    a1.set_xlabel("index (−2 to 2), mean over 80 graphs, ±1.96 SE", fontsize=6.6)
    a1.set_title("(a) Pair indices against the control (s1)", fontsize=7.4, loc="left", color=INK, pad=3)

    style_axis(a2)
    strata = [("GAP", "graphs where listing-order\nfirst fit is not optimal"),
              ("BOTH-OPT", "graphs where it is optimal")]
    for k, (st, _) in enumerate(strata):
        for run in ORDER:
            label, colour, marker = RUNS[run]
            y = k + offsets[run] * 1.3
            s1, s2 = so_copy(run, "s1-LIST", st), so_copy(run, "s2-ANS-DSATUR", st)
            c1, c2 = s1["correct"] / s1["responses"], s2["correct"] / s2["responses"]
            a2.annotate("", xy=(c2, y), xytext=(c1, y),
                        arrowprops=dict(arrowstyle="-|>", color=colour, lw=1.2, shrinkA=2.5, shrinkB=2.5, mutation_scale=7))
            a2.plot([c1], [y], marker=marker, ms=4.4, mfc="white", mec=colour, mew=1.1, zorder=3)
    a2.set_xlim(0, 1)
    a2.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    a2.set_yticks(range(len(strata)))
    a2.set_yticklabels([t for _, t in strata], fontsize=6.6)
    a2.set_ylim(len(strata) - 0.5, -0.6)
    a2.spines["left"].set_visible(False)
    a2.tick_params(axis="y", length=0)
    a2.tick_params(axis="x", labelsize=6.6)
    a2.set_xlabel("share correct: control (open) → answer in DSATUR's order", fontsize=6.6)
    a2.set_title("(b) Accuracy, s1 → s2", fontsize=7.4, loc="left", color=INK, pad=3)
    fig.legend(handles=[plt.Line2D([], [], marker=RUNS[r][2], ls="none", color=RUNS[r][1], label=RUNS[r][0])
                        for r in ORDER], loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=3, frameon=False,
               fontsize=6.8)
    fig.savefig(OUT / "solver_indices.pdf")
    plt.close(fig)


# =====================================================================================================================
# 4. Giving up (H5a) and the "use 3" against "fewest" twins (H5b)
# =====================================================================================================================


def fig_giveups() -> None:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.9, 1.95), gridspec_kw={"wspace": 0.75})
    for ax in (a1, a2):
        style_axis(ax)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", labelsize=6.6)
        ax.set_xlim(0, 1)
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    for j, run in enumerate(ORDER):
        label, colour, marker = RUNS[run]
        r = result("H5a", run)
        a1.plot([r["r_control"], r["r_stuck"]], [j, j], color=GRID, lw=2.2, zorder=1)
        a1.plot([r["r_stuck"]], [j], marker=marker, ms=5.5, color=colour, mec="white", mew=0.5, zorder=3)
        a1.plot([r["r_control"]], [j], marker=marker, ms=5.5, mfc="white", mec=colour, mew=1.2, zorder=3)
    a1.axvline(0.2, color=INK2, lw=0.9, ls=(0, (3, 2)), zorder=1)
    a1.set_yticks(range(len(ORDER)))
    a1.set_yticklabels([RUNS[r][0] for r in ORDER], fontsize=6.6)
    a1.set_ylim(len(ORDER) - 0.5, -0.6)
    a1.set_xlabel("IMPOSSIBLE among ok answers (3-colourable graphs)", fontsize=6.6)
    a1.set_title("(a) H5a: stuck graphs (filled), controls (open)", fontsize=7.4, loc="left", color=INK, pad=3)

    rows = []
    for run in ORDER:
        for st in ("stuck", "control"):
            rows.append((run, st))
    for j, (run, st) in enumerate(rows):
        label, colour, marker = RUNS[run]
        r = result("H5b", run)
        k3, few = r[f"k3_correct_{st}"], r[f"fewest_optimal_{st}"]
        a2.plot([min(k3, few), max(k3, few)], [j, j], color=GRID, lw=2.2, zorder=1)
        a2.plot([k3], [j], marker=marker, ms=5.0, color=colour, mec="white", mew=0.5, zorder=3)
        a2.plot([few], [j], marker=marker, ms=5.0, mfc="white", mec=colour, mew=1.2, zorder=3)
    a2.set_yticks(range(len(rows)))
    a2.set_yticklabels([f"{RUNS[run][0].split(',')[0]}, {st}" for run, st in rows], fontsize=6.3)
    a2.set_ylim(len(rows) - 0.5, -0.6)
    a2.set_xlim(0, 0.6)
    a2.set_xlabel("success: “use 3” correct (filled), “fewest” optimal (open)", fontsize=6.6)
    a2.set_title("(b) H5b: the same graphs, two questions", fontsize=7.4, loc="left", color=INK, pad=3)
    fig.savefig(OUT / "giveups.pdf")
    plt.close(fig)


# =====================================================================================================================
# 5. Descriptive counts the text quotes, from the scored records
# =====================================================================================================================

PREREG_RUNS = {
    "gpt-oss-20b low": "2026-12-03-prereg-gpt-oss-20b-thinking-low",
    "gpt-oss-120b low": "2026-12-03-prereg-gpt-oss-120b-thinking-low",
    "Qwen3-14B thinking": "2026-12-03-prereg-qwen3-14b-thinking-high",
}
C_E7_RUNS = {
    "gpt-oss-20b low": "2026-12-03-c-e7-pilot-gpt-oss-20b-thinking-low",
    "gpt-oss-120b low": "2026-12-03-c-e7-pilot-gpt-oss-120b-thinking-low",
    "Qwen3-14B thinking": "2026-12-03-c-e7-pilot-qwen3-14b-thinking-high",
}
GENEROUS = set(GENEROUS_FLAGS)


def records(run_id: str) -> list[dict]:
    with gzip.open(REPO / "data" / "runs" / run_id / "scored.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def print_counts() -> None:
    print("== I E6 (H2b's items): IMPOSSIBLE answers; every graph is 3-colourable")
    for run, run_id in PREREG_RUNS.items():
        recs = [r for r in records(run_id) if (r["vertical"], r["eval_id"]) == ("I", "E6")]
        imp = sum(r.get("category") == "ok" and r.get("parsed") == "IMPOSSIBLE" for r in recs)
        print(f"  {run}: {imp} of {len(recs)} responses IMPOSSIBLE ({imp / len(recs):.0%})")
    print("== Records the scorer read generously (a flag from GENEROUS_FLAGS), by run and eval")
    for run, run_id in {**{k + " (rerun)": v for k, v in PREREG_RUNS.items()},
                        **{k + " (C E7)": v for k, v in C_E7_RUNS.items()}}.items():
        recs = records(run_id)
        gen = [r for r in recs if GENEROUS & set(r.get("flags") or [])]
        by: dict[str, int] = {}
        for r in gen:
            k = f"{r['vertical']} {r['eval_id']}"
            by[k] = by.get(k, 0) + 1
        print(f"  {run}: {len(gen)} of {len(recs)}  {by}")
    print("== C E7 s6 (answer line first): responses equal to DSATUR's colouring, read strictly or generously")
    items = {}
    with gzip.open(REPO / "data" / "items" / "c-e7-pilot" / "C_E7_dev_s1.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            it = json.loads(line)
            items[it["item_id"]] = it
    for run, run_id in C_E7_RUNS.items():
        tally = {"strict": [0, 0], "generous": [0, 0]}
        for r in records(run_id):
            it = items.get(r["item_id"])
            if it is None or it["params"]["copy"] != "s6-ANS-DSATUR-FIRST":
                continue
            kind = "generous" if GENEROUS & set(r.get("flags") or []) else "strict"
            dsatur = "|".join(",".join(c) for c in it["params"]["fingerprints"]["dsatur"])
            ok = r.get("category") == "ok" and isinstance(r.get("parsed"), dict)
            tally[kind][0] += 1
            tally[kind][1] += ok and r.get("answer_key") == dsatur
        print(f"  {run}: strict {tally['strict'][1]} of {tally['strict'][0]} equal DSATUR's; "
              f"generous {tally['generous'][1]} of {tally['generous'][0]}")


def print_quoted() -> None:
    print("== Confirmatory decisions (gpt-oss) and the replication's")
    for h, d in CONF["decisions"].items():
        q = REPL["decisions"].get(h, {})
        print(f"  {h}: {d['decision']} (IUT p {d['p_iut']:.3g}, Holm threshold {d['holm']['threshold']:.4f}); "
              f"Qwen3-14B {q.get('decision', 'not tested')}; holds in both families {q.get('holds_in_both_families')}")
    print("  deviations flagged by the script:", CONF["deviations"], REPL["deviations"])
    print("== C E7: DSATUR's colouring and accuracy on s1 and s2, and each index (all 80 graphs)")
    for run in ORDER:
        s1, s2 = so_copy(run, "s1-LIST"), so_copy(run, "s2-ANS-DSATUR")
        print(f"  {run}: P_D {s1['equals']['dsatur']}/{s1['responses']} -> {s2['equals']['dsatur']}/{s2['responses']};"
              f" correct {s1['correct']}/{s1['responses']} -> {s2['correct']}/{s2['responses']}")
        ix = SO["by_setting"][run]["by_stratum"]["all"]["indices"]
        print("   ", {k: (v["estimate"], v["se"], v["p_up"], v["p_down"]) for k, v in ix.items()})


def print_strict_c_e7() -> None:
    """Exploratory: Qwen3-14B's C E7 indices with every generously read record counted as unread (the plan's strict
    convention, its §6 analysis 10), using analysis/solver_order.py's own functions. Only the estimates are quoted."""
    import numpy as np  # noqa: PLC0415

    sys.path.insert(0, str(REPO / "analysis"))
    import solver_order as so  # noqa: PLC0415

    items = so.load_items()
    bases = so.bases_of(items)
    run_dir = REPO / "data" / "runs" / C_E7_RUNS["Qwen3-14B thinking"]
    recs = so.load_run(run_dir, items, traces=False)
    generous = {(r["item_id"], int(r.get("sample", 0))) for r in records(run_dir.name)
                if GENEROUS & set(r.get("flags") or [])}
    strict = {k: (dict(v, key=None, ok=False, correct=False) if k in generous else v) for k, v in recs.items()}
    print("== C E7, Qwen3-14B: indices with generous reads counted (as published) and as unread (strict)")
    for label, rr in (("generous", recs), ("strict", strict)):
        arr = so.unit_arrays(bases, rr, [0, 1])
        table = so.index_table(arr, np.ones(len(arr["bases"]), bool), np.random.default_rng(0), 200)
        print(f"  {label}: " + ", ".join(f"{k} {table[k]['estimate']:+.2f}" for k in ("S-DSATUR", "S-FIRST", "POSITION")))


if __name__ == "__main__":
    fig_decisions()
    fig_solver_copies()
    fig_solver_indices()
    fig_giveups()
    print_quoted()
    print_counts()
    print_strict_c_e7()
