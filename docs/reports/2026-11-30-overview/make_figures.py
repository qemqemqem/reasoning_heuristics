"""Data figures for the 2026-11-30 overview report (report.tex). Reads committed analysis outputs only:

    analysis/out/prelim_2026_11_18.json   fits, descriptive counts, runs
    analysis/out/budget_sweep.json        accuracy under a thinking budget
    analysis/out/repeat_samples.json      test-retest recurrence

and the item files for each prediction's family. Writes figures/*.pdf. Run from the repo root:

    python docs/reports/2026-11-30-overview/make_figures.py

Palette: the dataviz reference palette (light mode), categorical slots 1-4 for the four models, a single blue
ramp for magnitude. Every multi-series chart is directly labelled.
"""

from __future__ import annotations

import collections
import glob
import gzip
import json
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8984", "#e4e3df", "#fcfcfb"
MODEL_COLOURS = {"gpt-oss-120b": "#2a78d6", "gpt-oss-20b": "#eb6834", "Qwen3-32B": "#1baf7a", "Qwen3-14B": "#eda100"}
MODEL_MARKERS = {"gpt-oss-120b": "o", "gpt-oss-20b": "s", "Qwen3-32B": "D", "Qwen3-14B": "^"}
BLUES = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf",
         "#1c5cab", "#184f95", "#104281", "#0d366b"]
SEQ = LinearSegmentedColormap.from_list("blue", ["#f4f8fd"] + BLUES)

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "figure.facecolor": "white",
    "axes.facecolor": "white", "savefig.bbox": "tight", "savefig.pad_inches": 0.03, "pdf.fonttype": 42,
})


def load(p: str) -> dict:
    return json.load(open(REPO / p))


RES = load("analysis/out/prelim_2026_11_18.json")
RUN_LABEL = {r["run_id"]: r["label"] for r in RES["runs"]}

SETTINGS = ["gpt-oss-120b thinking-low", "gpt-oss-120b thinking-high", "gpt-oss-20b thinking-low",
            "gpt-oss-20b thinking-high", "Qwen3-32B direct", "Qwen3-32B thinking-high", "Qwen3-14B direct",
            "Qwen3-14B thinking-high"]
SETTING_SHORT = {s: s.replace("thinking-high", "think high").replace("thinking-low", "think low") for s in SETTINGS}

UNIT_NAME = {
    "AH_E1/COL": "A/H E1 colouring", "AH_E1/ENT": "A/H E1 entailment", "AH_E1/SAT": "A/H E1 SAT",
    "AH_E2/COL": "A/H E2 colouring", "AH_E2/ENT": "A/H E2 entailment", "AH_E2/SAT": "A/H E2 SAT",
    "AH_E5/COL": "A/H E5 colouring", "AH_E5/ENT": "A/H E5 entailment", "AH_E5/KNAP": "A/H E5 knapsack",
    "AH_E5/SAT": "A/H E5 SAT", "B4C4_E1/entailment": "B4/C4 E1 entailment", "B4C4_E2/entailment": "B4/C4 E2 entailment",
    "C_E1/3-SAT": "C E1 SAT", "C_E1/colouring": "C E1 colouring", "C_E2/3-SAT": "C E2 SAT",
    "C_E2/colouring": "C E2 colouring", "C_E2/knapsack": "C E2 knapsack", "C_E3/colouring (gadget)": "C E3 colouring gadget",
    "C_E5/3-SAT": "C E5 SAT", "C_E5/3-SAT (partial assignment given)": "C E5 SAT, state given",
    "C_E5/colouring (k=3)": "C E5 colouring", "C_E5/colouring (k=3, partial colouring given)": "C E5 colouring, state given",
    "C_E5/propositional entailment": "C E5 entailment",
}


def fig_coverage() -> None:
    """Eval unit x model setting: fitted / answers only / not run, with responses collected."""
    units = list(UNIT_NAME)
    n = collections.defaultdict(int)
    for rid, by in RES["descriptive"].items():
        for u, v in by.items():
            n[(u, RUN_LABEL[rid])] += v["n"]
    fitted = {(u, RUN_LABEL[rid]) for u, by in RES["fits"].items() for rid in by}
    fig, ax = plt.subplots(figsize=(6.6, 5.4))
    for i, u in enumerate(units):
        for j, s in enumerate(SETTINGS):
            if (u, s) in fitted:
                fc, tc, txt = "#256abf", "white", str(n[(u, s)])
            elif n[(u, s)]:
                fc, tc, txt = "#cde2fb", INK2, str(n[(u, s)])
            else:
                fc, tc, txt = "#f0efec", MUTED, "–"
            ax.add_patch(plt.Rectangle((j + 0.04, i + 0.06), 0.92, 0.88, fc=fc, ec="none"))
            ax.text(j + 0.5, i + 0.52, txt, ha="center", va="center", fontsize=6.5, color=tc)
    ax.set_xlim(0, len(SETTINGS)); ax.set_ylim(len(units), 0)
    ax.set_xticks([j + 0.5 for j in range(len(SETTINGS))])
    ax.set_xticklabels([SETTING_SHORT[s] for s in SETTINGS], rotation=35, ha="left", fontsize=7.2)
    ax.xaxis.tick_top()
    ax.set_yticks([i + 0.5 for i in range(len(units))]); ax.set_yticklabels([UNIT_NAME[u] for u in units], fontsize=7.2)
    for side in ("left", "bottom", "top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    for i, u in enumerate(units[1:], start=1):  # rule between verticals
        if u.split("_")[0] != units[i - 1].split("_")[0]:
            ax.axhline(i, color=MUTED, lw=0.6)
    ax.legend(handles=[Patch(fc="#256abf", label="mixture fitted"), Patch(fc="#cde2fb", label="answers collected, not fitted"),
                       Patch(fc="#f0efec", label="not run")], loc="upper center", bbox_to_anchor=(0.45, -0.01), ncol=3,
              frameon=False, fontsize=7.2, handlelength=1.2)
    fig.savefig(OUT / "coverage.pdf")
    plt.close(fig)
    print("coverage:", len(units), "units;", len(fitted), "fitted cells;",
          sum(1 for u in units for s in SETTINGS if n[(u, s)] and (u, s) not in fitted), "answer-only cells;",
          sum(1 for u in units for s in SETTINGS if not n[(u, s)]), "empty cells")


def model_of(text: str) -> str:
    for m in MODEL_COLOURS:
        if m.lower() in text.lower():
            return m
    raise ValueError(text)


def fig_budget() -> None:
    b = load("analysis/out/budget_sweep.json")
    fig, ax = plt.subplots(figsize=(3.3, 2.5))
    budgets = ["k1024", "k2048", "k4096", "k8192", "k16384"]
    xs = [1, 2, 4, 8, 16]
    ends = []
    for g in b["groups"]:
        m = model_of(g["model"])
        rows = {r["budget"]: r for r in g["rows"] if r["unit"] == "all units"}
        ys = [rows[k]["accuracy"] for k in budgets]
        own = rows[budgets[0]]["natural_correct"] / rows[budgets[0]]["items"]
        c = MODEL_COLOURS[m]
        ax.plot(xs, ys, color=c, lw=1.6, marker=MODEL_MARKERS[m], ms=4, mec="white", mew=0.6, zorder=3)
        ax.plot([16, 32], [ys[-1], own], color=c, lw=1.0, ls=(0, (2, 2)), zorder=2)
        ax.plot([32], [own], marker=MODEL_MARKERS[m], ms=4.5, mfc="white", mec=c, mew=1.2, zorder=3)
        ends.append((own, m))
    ends.sort()
    pos = [y for y, _ in ends]
    for _ in range(200):  # direct labels: push apart to a 0.04 gap, keeping their mean
        for i in range(1, len(pos)):
            gap = pos[i] - pos[i - 1]
            if gap < 0.04:
                pos[i - 1] -= (0.04 - gap) / 2
                pos[i] += (0.04 - gap) / 2
    for (y, m), y_lab in zip(ends, pos):
        ax.text(36, y_lab, m, va="center", fontsize=7, color=INK2)
    ax.set_xscale("log", base=2)
    ax.set_xticks(xs + [32]); ax.set_xticklabels(["1k", "2k", "4k", "8k", "16k", "own\n(32k)"], fontsize=7)
    ax.set_xlim(0.85, 34); ax.set_ylim(0.2, 0.85)
    ax.set_ylabel("share correct")
    ax.set_xlabel("thinking budget (tokens), then the forced answer")
    ax.grid(axis="y", color=GRID, lw=0.5); ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    fig.savefig(OUT / "budget_sweep.pdf")
    plt.close(fig)


def fig_recurrence() -> None:
    r = load("analysis/out/repeat_samples.json")
    pool = collections.defaultdict(collections.Counter)
    for run, v in r["runs"].items():
        m = model_of(run)
        for k in ("built_matched", "built_matched_same", "built_unmatched", "built_unmatched_same"):
            pool[m][k] += v["full_answer"][k]
    order = ["gpt-oss-120b", "gpt-oss-20b", "Qwen3-32B", "Qwen3-14B"]
    cond = {"gpt-oss-120b": "low effort", "gpt-oss-20b": "low effort", "Qwen3-32B": "direct", "Qwen3-14B": "direct"}
    fig, ax = plt.subplots(figsize=(4.2, 2.5))
    w = 0.36
    for i, m in enumerate(order):
        c = pool[m]
        a = c["built_matched_same"] / c["built_matched"]
        u = c["built_unmatched_same"] / c["built_unmatched"]
        ax.bar(i - w / 2 - 0.01, a, w, color="#2a78d6", zorder=3)
        ax.bar(i + w / 2 + 0.01, u, w, color="#eb6834", zorder=3)
        ax.text(i - w / 2 - 0.01, a + 0.015, f"{100 * a:.0f}%", ha="center", fontsize=6.5, color=INK2)
        ax.text(i + w / 2 + 0.01, u + 0.015, f"{100 * u:.0f}%", ha="center", fontsize=6.5, color=INK2)
    ax.set_xticks(range(4)); ax.set_xticklabels([f"{m}\n{cond[m]}" for m in order], fontsize=7)
    ax.set_ylim(0, 0.8); ax.set_ylabel("same wrong answer twice")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.grid(axis="y", color=GRID, lw=0.5); ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    ax.legend(handles=[Patch(fc="#2a78d6", label="wrong answer = a listed heuristic's"),
                       Patch(fc="#eb6834", label="wrong answer = no listed heuristic's")],
              loc="lower left", bbox_to_anchor=(0.0, 1.0), frameon=False, fontsize=6.8, handlelength=1.0, ncol=1)
    fig.savefig(OUT / "recurrence.pdf")
    plt.close(fig)


def family_of_labels() -> dict[str, str]:
    """Prediction label -> family, from the item files (the label a fit's column carries)."""
    fam: dict[str, str] = {}
    for p in glob.glob(str(REPO / "data/items/*/*.jsonl.gz")):
        with gzip.open(p, "rt") as fh:
            for line in fh:
                it = json.loads(line)
                for label, rec in it.get("predictions", {}).items():
                    fam.setdefault(label, rec.get("family") or "?")
    return fam


FAMILY_NAME = {"A1": "A1 default answer", "A2": "A2 surface cue", "A3": "A3 textbook transfer", "B1": "B1 propagation",
               "B4": "B4 restriction", "C0": "C0 one-shot scoring", "C1": "C1 greedy", "C->F": "C1 greedy",
               "pBT-2": "C1 greedy", "C2": "C2 adaptive greedy", "C3": "C3 random-order greedy", "D": "D search", "E": "E local",
               "F": "F local search", "H": "H guess / sample", "nuisance": "noisy exact", "null": "exact (correct)",
               "q": "unexplained (noise)"}


def fit_families(fam: dict[str, str], unit: str, rid: str) -> dict[str, float]:
    w = RES["fits"][unit][rid]["fit"]["weights"]
    out = collections.Counter()
    for label, v in w.items():
        if isinstance(v["pi"], str):
            continue
        if label == "unexplained (q)":
            f = "q"
        elif label.upper() in ("EXACT",) or label.lower() == "exact" or label.startswith("EXACT"):
            f = "null"
        else:
            first = label.split(" = ")[0]
            f = fam.get(first) or fam.get(label) or "?"
            if f == "?":
                raise ValueError(f"no family for {label!r} in {unit}")
        out[CANON.get(f, f)] += v["pi"]
    return dict(out)


CANON = {"pBT-2": "C1", "C->F": "C1", "B4/C4": "B4"}  # RATIO+BEST-SINGLE and greedy-with-repair are greedy variants


FIT_RUNS = ["gpt-oss-120b thinking-low", "gpt-oss-20b thinking-low", "Qwen3-32B direct", "Qwen3-14B direct",
            "Qwen3-32B thinking-high", "Qwen3-14B thinking-high"]


def fig_mixture_example(fam: dict[str, str]) -> None:
    """Stacked bars: the share of answers each family explains, C E2 colouring, four runs."""
    unit = "C_E2/colouring"
    runs = {RUN_LABEL[r]: r for r in RES["fits"][unit]}
    show = ["Qwen3-14B thinking-high", "Qwen3-32B thinking-high", "gpt-oss-120b thinking-low", "gpt-oss-20b thinking-low"]
    fams = ["C1", "C3", "C2", "D", "null", "nuisance", "H", "q"]
    colours = {"C1": "#2a78d6", "C3": "#eb6834", "C2": "#1baf7a", "D": "#eda100", "null": "#e87ba4",
               "nuisance": "#6250d6", "H": "#008300", "q": "#d6d5d0"}
    fig, ax = plt.subplots(figsize=(6.4, 1.9))
    for i, s in enumerate(show):
        ff = fit_families(fam, unit, runs[s])
        left = 0.0
        for f in fams:
            v = ff.get(f, 0.0)
            if v <= 0:
                continue
            ax.barh(i, v, left=left, height=0.62, color=colours[f], ec="white", lw=1.2)
            if v >= 0.07:
                ax.text(left + v / 2, i, f"{v:.2f}", ha="center", va="center", fontsize=6.8,
                        color="white" if f not in ("q", "C3", "D", "null") else INK)
            left += v
        assert abs(left - 1) < 0.02, (s, left)
    ax.set_yticks(range(len(show))); ax.set_yticklabels([SETTING_SHORT[s] for s in show], fontsize=7.4)
    ax.set_ylim(len(show) - 0.5, -0.5); ax.set_xlim(0, 1)
    ax.set_xlabel("share of the model's answers on one eval unit (C E2 colouring) explained by each family")
    for side in ("left", "top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0)
    present = [f for f in fams if any(fit_families(fam, unit, runs[s]).get(f, 0) >= 0.01 for s in show)]
    ax.legend(handles=[Patch(fc=colours[f], label=FAMILY_NAME[f]) for f in present], loc="upper center",
              bbox_to_anchor=(0.5, -0.42), ncol=4, frameon=False, fontsize=6.8, handlelength=1.0)
    fig.savefig(OUT / "mixture_example.pdf")
    plt.close(fig)


def fig_family_weights(fam: dict[str, str]) -> None:
    """Appendix heatmap: per fitted unit, each family's summed weight in each of the six pilot runs."""
    rows, vals = [], []
    for unit in RES["fits"]:
        runs = {RUN_LABEL[r]: r for r in RES["fits"][unit]}
        per = {s: fit_families(fam, unit, runs[s]) for s in FIT_RUNS}
        fams = sorted({f for d in per.values() for f, v in d.items() if v >= 0.02 or f == "q"},
                      key=lambda f: (f == "q", f == "null", f))
        for f in fams:
            rows.append((UNIT_NAME[unit], FAMILY_NAME.get(f, f)))
            vals.append([per[s].get(f, 0.0) for s in FIT_RUNS])
    fig, ax = plt.subplots(figsize=(6.4, 0.2 * len(rows) + 0.9))
    for i, (r, v) in enumerate(zip(rows, vals)):
        for j, x in enumerate(v):
            ax.add_patch(plt.Rectangle((j + 0.03, i + 0.05), 0.94, 0.9, fc=SEQ(min(1.0, x)), ec="none"))
            ax.text(j + 0.5, i + 0.52, f"{x:.2f}" if x >= 0.005 else "·", ha="center", va="center", fontsize=6.3,
                    color="white" if x > 0.5 else INK2)
    ax.set_xlim(0, len(FIT_RUNS)); ax.set_ylim(len(rows), 0)
    ax.set_xticks([j + 0.5 for j in range(len(FIT_RUNS))])
    ax.set_xticklabels([SETTING_SHORT[s] for s in FIT_RUNS], rotation=30, ha="left", fontsize=7)
    ax.xaxis.tick_top()
    ax.set_yticks([i + 0.5 for i in range(len(rows))])
    ax.set_yticklabels([f"{u}  ·  {f}" if i == 0 or rows[i - 1][0] != u else f for i, (u, f) in enumerate(rows)], fontsize=6.6)
    for i in range(1, len(rows)):
        if rows[i][0] != rows[i - 1][0]:
            ax.axhline(i, color=MUTED, lw=0.6)
    for side in ("left", "bottom", "top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    fig.savefig(OUT / "family_weights.pdf")
    plt.close(fig)


def fig_accuracy() -> None:
    """Share correct per model setting on the dev items (all units; truncated or unparsed counts as not correct)."""
    acc = {}
    for rid, by in RES["descriptive"].items():
        if "-dev-" not in rid:
            continue
        c = sum(v["correct"] for v in by.values()); n = sum(v["n"] for v in by.values())
        acc[RUN_LABEL[rid]] = (c / n, n)
    order = [s for s in SETTINGS if s in acc]
    fig, ax = plt.subplots(figsize=(3.3, 2.3))
    for i, s in enumerate(order):
        m = model_of(s)
        a, n = acc[s]
        ax.plot([0, a], [i, i], color=GRID, lw=1.0, zorder=1)
        ax.plot([a], [i], marker=MODEL_MARKERS[m], color=MODEL_COLOURS[m], ms=5.5, mec="white", mew=0.6, zorder=3)
        ax.text(a + 0.02, i, f"{100 * a:.0f}%", va="center", fontsize=6.8, color=INK2)
    ax.set_yticks(range(len(order))); ax.set_yticklabels([SETTING_SHORT[s] for s in order], fontsize=7.2)
    ax.set_ylim(len(order) - 0.5, -0.5); ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("share correct, dev items (1,270 per setting)")
    ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    fig.savefig(OUT / "accuracy.pdf")
    plt.close(fig)
    print("accuracy:", {s: round(acc[s][0], 3) for s in order}, {s: acc[s][1] for s in order})


if __name__ == "__main__":
    fam = family_of_labels()
    fig_coverage()
    fig_budget()
    fig_recurrence()
    fig_mixture_example(fam)
    fig_family_weights(fam)
    fig_accuracy()
    print("wrote", sorted(p.name for p in OUT.glob("*.pdf")))
