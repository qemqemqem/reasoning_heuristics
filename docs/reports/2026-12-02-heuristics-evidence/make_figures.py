"""Figures for the heuristics-evidence report (report.tex). Run from the repo root:

    python docs/reports/2026-12-02-heuristics-evidence/make_figures.py

Data figures read committed analysis outputs only:

    analysis/out/findings_checks.json           chance levels, knapsack null, give-ups by cell, paired tests
    analysis/out/prelim_2026_11_18.json         M0 fits (pre-registered noise model), descriptive counts
    analysis/out/noise_model/fits_KEQ.json      KEQ fits (KEQ-r equals KEQ on colouring: reach 6)
    analysis/out/repeat_samples.json            test-retest recurrence
    analysis/out/order_source.json              C E1 answers against first fit in each order (exploratory)
    analysis/out/trace_coding.json              reasoning-trace codes for colouring (exploratory; docs/TRACES.md)
    data/items/pc20/C_E2_dev_s1.jsonl.gz        how often FF-LIST is wrong on the C E2 colouring items

The two worked examples (a 7-vertex graph, a 5-item knapsack) are constructed for this report, not project items.
Every answer shown for them is computed here, and the script asserts the properties the text relies on.
It prints every number the text quotes from these computations. Writes figures/*.pdf.

Palette: as the 2026-11-30 overview (blue #2a78d6, orange #eb6834, aqua #1baf7a, yellow #eda100; categorical slots
1-4 for the four models).
"""

from __future__ import annotations

import gzip
import itertools
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Patch  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

INK, INK2, MUTED, GRID, WASH = "#0b0b0b", "#52514e", "#8a8984", "#e4e3df", "#f0efec"
BLUE, ORANGE, AQUA, YELLOW, VIOLET = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#6250d6"
MODEL_COLOURS = {"gpt-oss-120b": BLUE, "gpt-oss-20b": ORANGE, "Qwen3-32B": AQUA, "Qwen3-14B": YELLOW}
COLOUR_OF = {1: BLUE, 2: ORANGE, 3: AQUA, 4: YELLOW}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "figure.facecolor": "white",
    "axes.facecolor": "white", "savefig.bbox": "tight", "savefig.pad_inches": 0.03, "pdf.fonttype": 42,
})


def load(p: str) -> dict:
    return json.load(open(REPO / p))


FC = load("analysis/out/findings_checks.json")
PRE = load("analysis/out/prelim_2026_11_18.json")
KEQ = load("analysis/out/noise_model/fits_KEQ.json")

RUN_LABEL = {  # pilot run id (without the date) -> short label used in the text
    "pc20-gpt-oss-120b-thinking-low": "gpt-oss-120b, low effort",
    "pc20-gpt-oss-20b-thinking-low": "gpt-oss-20b, low effort",
    "pc20-qwen3-32b-thinking-high": "Qwen3-32B, thinking",
    "pc20-qwen3-14b-thinking-high": "Qwen3-14B, thinking",
    "pc20-qwen3-32b-direct": "Qwen3-32B, direct",
    "pc20-qwen3-14b-direct": "Qwen3-14B, direct",
}
REASONING_RUNS = ["pc20-gpt-oss-120b-thinking-low", "pc20-gpt-oss-20b-thinking-low", "pc20-qwen3-32b-thinking-high",
                  "pc20-qwen3-14b-thinking-high"]


def model_of(run: str) -> str:
    for m in MODEL_COLOURS:
        if m.lower() in run.lower():
            return m
    raise ValueError(run)


def style_axis(ax, grid_axis: str = "y") -> None:
    ax.grid(axis=grid_axis, color=GRID, lw=0.5)
    ax.set_axisbelow(True)


# =====================================================================================================================
# 1. Worked example: first fit in the listed order on a 7-vertex graph
# =====================================================================================================================

V = list("abcdefg")  # the listed order
E = [("a", "d"), ("a", "e"), ("b", "f"), ("c", "f"), ("c", "g"), ("d", "e"), ("e", "g"), ("f", "g")]
ADJ = {v: set() for v in V}
for x, y in E:
    ADJ[x].add(y)
    ADJ[y].add(x)
POS = {"a": (0.0, 1.2), "d": (0.0, 0.0), "e": (1.05, 0.6), "g": (2.35, 0.6), "c": (3.4, 1.2), "f": (3.4, 0.0),
       "b": (4.45, 0.0)}


def first_fit(order: list[str]) -> dict[str, int]:
    col: dict[str, int] = {}
    for v in order:
        used = {col[u] for u in ADJ[v] if u in col}
        col[v] = next(k for k in itertools.count(1) if k not in used)
    return col


def dsatur() -> tuple[dict[str, int], list[str]]:
    """DSATUR with the project's tie-breaks: highest saturation, then most uncoloured neighbours, then listed order."""
    col: dict[str, int] = {}
    seq = []
    while len(col) < len(V):
        def key(v):
            sat = len({col[u] for u in ADJ[v] if u in col})
            deg = sum(1 for u in ADJ[v] if u not in col)
            return (-sat, -deg, V.index(v))
        v = min((v for v in V if v not in col), key=key)
        used = {col[u] for u in ADJ[v] if u in col}
        col[v] = next(k for k in itertools.count(1) if k not in used)
        seq.append(v)
    return col, seq


def largest_first() -> tuple[dict[str, int], list[str]]:
    order = sorted(V, key=lambda v: (-len(ADJ[v]), V.index(v)))
    return first_fit(order), order


def proper(col: dict[str, int]) -> bool:
    return all(col[x] != col[y] for x, y in E)


def chromatic_number() -> int:
    for k in range(1, len(V) + 1):
        for c in itertools.product(range(1, k + 1), repeat=len(V)):
            if proper(dict(zip(V, c))):
                return k
    raise AssertionError


def partition(col: dict[str, int]) -> frozenset:
    return frozenset(frozenset(v for v in V if col[v] == k) for k in set(col.values()))


def draw_graph(ax, col: dict[str, int], title: str, highlight: str | None = None, order_marks: bool = False) -> None:
    for x, y in E:
        (x0, y0), (x1, y1) = POS[x], POS[y]
        ax.plot([x0, x1], [y0, y1], color=MUTED, lw=1.1, zorder=1)
    for v in V:
        x, y = POS[v]
        c = COLOUR_OF[col[v]]
        ring = INK if v == highlight else "white"
        ax.add_patch(Circle((x, y), 0.26, fc=c, ec=ring, lw=1.6 if v == highlight else 1.0, zorder=3))
        ax.text(x, y + 0.01, v, ha="center", va="center", fontsize=9.5, color="white" if col[v] != 4 else INK,
                fontweight="bold", zorder=4)
        ax.text(x + 0.2, y - 0.33, str(col[v]), ha="left", va="center", fontsize=7, color=INK2, zorder=4)
        if order_marks:
            ax.text(x - 0.33, y + 0.3, f"{V.index(v) + 1}", ha="center", va="center", fontsize=6.3, color=MUTED)
    ax.set_xlim(-0.55, 5.0)
    ax.set_ylim(-0.6, 1.65)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=8.6, color=INK, loc="left", pad=2)


def fig_ff_example() -> None:
    ff = first_fit(V)
    chi = chromatic_number()
    ds, ds_seq = dsatur()
    lf, lf_order = largest_first()
    n_ff, n_ds, n_lf = (len(set(c.values())) for c in (ff, ds, lf))
    assert proper(ff) and proper(ds) and proper(lf)
    assert chi == 3 and n_ff == 4 and n_ds == 3 and n_lf == 3, (chi, n_ff, n_ds, n_lf)
    # chance: how many of the 7! orders give FF-LIST's colouring (as a partition, colours up to renaming)
    target = partition(ff)
    hits = sum(partition(first_fit(list(p))) == target for p in itertools.permutations(V))
    total = math.factorial(len(V))
    print(f"FF example: chi={chi}; FF-LIST {n_ff} colours {ff}; DSATUR {n_ds} {ds} order {ds_seq}; "
          f"LF {n_lf} {lf} order {lf_order}; random orders giving FF-LIST's colouring: {hits} of {total}")

    fig = plt.figure(figsize=(6.6, 2.75))
    ax1 = fig.add_axes([0.0, 0.08, 0.36, 0.84])
    ax2 = fig.add_axes([0.37, 0.0, 0.30, 1.0])
    ax3 = fig.add_axes([0.68, 0.08, 0.32, 0.84])
    draw_graph(ax1, ff, "(a) first fit in the listed order: 4 colours", highlight="g", order_marks=True)
    ax1.text(-0.5, -0.56, "small grey numbers: position in the list", fontsize=6.3, color=MUTED, ha="left")
    # step table
    ax2.axis("off")
    ax2.set_xlim(0, 1)
    ax2.set_ylim(0, 1)
    ax2.text(0.02, 0.95, "(b) the steps, in the listed order", fontsize=8.6, color=INK, ha="left", va="center")
    ax2.text(0.04, 0.86, "vertex", fontsize=6.6, color=INK2, ha="left", va="center")
    ax2.text(0.24, 0.86, "earlier neighbours", fontsize=6.6, color=INK2, ha="left", va="center")
    ax2.text(0.97, 0.86, "colour", fontsize=6.6, color=INK2, ha="right", va="center")
    done: dict[str, int] = {}
    for i, v in enumerate(V):
        y = 0.77 - i * 0.105
        earlier = sorted((u for u in ADJ[v] if u in done), key=V.index)
        txt = ", ".join(f"{u}={done[u]}" for u in earlier) if earlier else "none yet"
        ax2.add_patch(FancyBboxPatch((0.02, y - 0.042), 0.96, 0.084, boxstyle="round,pad=0,rounding_size=0.015",
                                     fc="#fdf1ea" if v == "g" else WASH, ec="none"))
        ax2.text(0.05, y, v, fontsize=8, ha="left", va="center", fontweight="bold", color=INK)
        ax2.text(0.24, y, txt, fontsize=7.2, ha="left", va="center", color=INK2)
        ax2.add_patch(Circle((0.93, y), 0.03, fc=COLOUR_OF[ff[v]], ec="none", transform=ax2.transData))
        ax2.text(0.86, y, str(ff[v]), fontsize=7.5, ha="right", va="center", color=INK)
        done[v] = ff[v]
    draw_graph(ax3, ds, "(c) an optimal colouring: 3 colours")
    fig.savefig(OUT / "ff_example.pdf")
    plt.close(fig)


# =====================================================================================================================
# 2. FF-LIST against chance, and against the other greedy orders
# =====================================================================================================================


def fig_ff_chance() -> None:
    members = [("FF-LIST", "first fit, listed order"), ("LF", "largest first"), ("DSATUR", "DSATUR"),
               ("FF-LABEL", "first fit, label order"), ("DSATUR-LABEL", "DSATUR, label ties")]
    ch = FC["colouring_ro_ff_chance"]
    fig, axes = plt.subplots(1, 4, figsize=(6.7, 2.2), sharey=True)
    for ax, run in zip(axes, REASONING_RUNS):
        d = ch[run]
        ys = range(len(members))
        for i, (m, _) in enumerate(members):
            obs, exp = d[m]["observed"], d[m]["expected_ro_ff"]
            ax.barh(i, obs, height=0.6, color=MODEL_COLOURS[model_of(run)] if m == "FF-LIST" else "#b9b8b3",
                    zorder=3)
            ax.plot([exp], [i], marker="|", ms=9, mew=1.6, color=INK, zorder=4)
            ax.text(obs + 2.5, i, f"{obs}", va="center", fontsize=6.8, color=INK2)
        ax.set_xlim(0, 115)
        ax.set_xticks([0, 50, 100])
        ax.set_title(f"{RUN_LABEL[run]}\n({d['FF-LIST']['both_wrong']} items both wrong)", fontsize=7.2,
                     color=INK, pad=3)
        style_axis(ax, "x")
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(list(range(len(members))))
    axes[0].set_yticklabels([lab for _, lab in members], fontsize=7)
    axes[0].set_ylim(len(members) - 0.5, -0.6)
    fig.text(0.55, -0.04, "items where the model's wrong colouring equals the procedure's wrong colouring   "
             "(black tick: expected from a first fit in a random order, about 1 or less)", ha="center",
             fontsize=7, color=INK2)
    fig.savefig(OUT / "ff_chance.pdf")
    plt.close(fig)
    for run in REASONING_RUNS:
        print("chance", run, {m: (ch[run][m]["observed"], ch[run][m]["expected_ro_ff"], ch[run][m]["both_wrong"])
                              for m, _ in members})


# =====================================================================================================================
# 3. Mixture weights on C E2 colouring under both noise models
# =====================================================================================================================

FIT_RUNS = ["pc20-gpt-oss-120b-thinking-low", "pc20-gpt-oss-20b-thinking-low", "pc20-qwen3-32b-thinking-high",
            "pc20-qwen3-14b-thinking-high", "pc20-qwen3-32b-direct", "pc20-qwen3-14b-direct"]
FF_KEY = "FF-LIST = GREEDY+REPAIR-LIST (C->F)"


def weight(fits: dict, unit: str, run: str, label: str) -> tuple[float, float, float]:
    w = fits[unit]["2026-11-18-" + run]["fit"]["weights"].get(label)
    if w is None or isinstance(w["pi"], str):
        return (0.0, 0.0, 0.0)
    return (w["pi"], w["lo"], w["hi"])


def fig_ff_weights() -> None:
    unit = "C_E2/colouring"
    members = [(FF_KEY, "FF-LIST"), ("RO-FF (C3)", "random-order first fit"), ("LF", "largest first"),
               ("DPLL-LIST (D)", "search (list)"), ("EXACT", "exact")]
    fig, axes = plt.subplots(1, len(members), figsize=(6.7, 2.15), sharey=True)
    for ax, (lab, name) in zip(axes, members):
        for j, run in enumerate(FIT_RUNS):
            c = MODEL_COLOURS[model_of(run)]
            for k, (fits, off, mk) in enumerate([(PRE["fits"], -0.15, "o"), (KEQ["fits"], 0.15, "D")]):
                pi, lo, hi = weight(fits, unit, run, lab)
                ax.plot([lo, hi], [j + off, j + off], color=c, lw=1.2, zorder=2)
                ax.plot([pi], [j + off], marker=mk, ms=3.6, color=c if k == 0 else "white", mec=c, mew=1.0, zorder=3)
        ax.set_xlim(0, 0.6)
        ax.set_xticks([0, 0.2, 0.4, 0.6])
        ax.set_xticklabels(["0", ".2", ".4", ".6"])
        ax.set_title(name, fontsize=7.2, color=INK, pad=3)
        style_axis(ax, "x")
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.axhline(3.5, color=GRID, lw=0.8)
    axes[0].set_yticks(range(len(FIT_RUNS)))
    axes[0].set_yticklabels([RUN_LABEL[r] for r in FIT_RUNS], fontsize=7)
    axes[0].set_ylim(len(FIT_RUNS) - 0.5, -0.6)
    fig.text(0.58, -0.05, "share of all the model's answers on C E2 colouring given to each procedure, with its 95% "
             "interval.  Filled: pre-registered noise model (M0).  Open: adopted model (KEQ-r).", ha="center",
             fontsize=6.8, color=INK2)
    fig.savefig(OUT / "ff_weights.pdf")
    plt.close(fig)
    for run in FIT_RUNS:
        print("weights", run, {name: (tuple(round(x, 3) for x in weight(PRE["fits"], unit, run, lab)),
                                      tuple(round(x, 3) for x in weight(KEQ["fits"], unit, run, lab)))
                               for lab, name in members})


def ff_wrong_on_items() -> None:
    """How often FF-LIST's own colouring is wrong (more colours than needed) on the C E2 colouring items."""
    n = wrong = 0
    extra: dict[int, int] = {}
    chi: dict[int, int] = {}
    with gzip.open(REPO / "data/items/pc20/C_E2_dev_s1.jsonl.gz", "rt") as fh:
        for line in fh:
            it = json.loads(line)
            if not it["cell"].startswith("COL"):
                continue
            n += 1
            d = it["predictions"]["FF-LIST"]["trace_features"]["colours_used"] - it["ground_truth"]["chromatic_number"]
            extra[d] = extra.get(d, 0) + 1
            x = it["ground_truth"]["chromatic_number"]
            chi[x] = chi.get(x, 0) + 1
            wrong += d > 0
    print(f"C E2 colouring items: {n}; FF-LIST uses more colours than needed on {wrong}; extra colours: {extra}; "
          f"chromatic numbers: {chi}")


# =====================================================================================================================
# 3b. Which order: C E1 answers and the reasoning traces (exploratory; analysis/order_source.py, trace_coding.py)
# =====================================================================================================================

TRACE_SETTING = {"pc20-gpt-oss-120b-thinking-low": "gpt-oss-120b low", "pc20-gpt-oss-20b-thinking-low": "gpt-oss-20b low",
                 "pc20-qwen3-32b-thinking-high": "Qwen3-32B thinking", "pc20-qwen3-14b-thinking-high": "Qwen3-14B thinking"}


def fig_order_source() -> None:
    osrc = load("analysis/out/order_source.json")["by_setting"]
    tc = load("analysis/out/trace_coding.json")["by_setting"]
    fig, axes = plt.subplots(1, 3, figsize=(6.7, 2.1), sharey=True, gridspec_kw={"wspace": 0.5})
    rows = []
    for j, run in enumerate(REASONING_RUNS):
        s = TRACE_SETTING[run]
        c = MODEL_COLOURS[model_of(run)]
        a = osrc[s]["c3_c4"]
        cells = tc[s]["C E1"]["by_cell"]
        t_out = sum(cells[k]["first_pass_order"]["OUT"]["tau_ge_0.8"] for k in ("c3", "c4"))
        t_list = sum(cells[k]["first_pass_order"]["LIST"]["tau_ge_0.8"] for k in ("c3", "c4"))
        t_n = sum(cells[k]["coded"] for k in ("c3", "c4"))
        ff = tc[s]["C E2"]["all"]["first_fit"]
        panels = [(a["matches"]["OUT"] / a["responses"], a["matches"]["LIST"] / a["responses"],
                   f"{a['matches']['OUT']} vs {a['matches']['LIST']} of {a['responses']}"),
                  (t_out / t_n, t_list / t_n, f"{t_out} vs {t_list} of {t_n}")]
        for ax, (p_out, p_list, txt) in zip(axes[:2], panels):
            ax.barh(j - 0.17, p_out, height=0.32, color=c, zorder=3)
            ax.barh(j + 0.17, p_list, height=0.32, color="#b9b8b3", zorder=3)
            ax.text(1.02, j, txt, va="center", fontsize=6.2, color=INK2, transform=ax.get_yaxis_transform())
        obs, exp = ff["first_fit"] / ff["assignments"], ff["expected_if_random_proper"] / ff["assignments"]
        axes[2].barh(j, obs, height=0.5, color=c, zorder=3)
        axes[2].plot([exp], [j], marker="|", ms=9, mew=1.6, color=INK, zorder=4)
        axes[2].text(1.02, j, f"{obs:.0%}", va="center", fontsize=6.4, color=INK2, transform=axes[2].get_yaxis_transform())
        rows.append((run, a["matches"]["OUT"], a["matches"]["LIST"], a["responses"], a["ro_ff_expected"]["OUT"],
                     a["control_matches"], t_out, t_list, t_n, ff["first_fit"], ff["assignments"], ff["expected_if_random_proper"]))
    titles = ["(a) C E1 answers equal to\nfirst fit in each order", "(b) C E1 traces: first pass\nfollows each order",
              "(c) C E2 first passes: share of\nassignments that are first fit"]
    for ax, t in zip(axes, titles):
        ax.set_xlim(0, 1 if ax is axes[2] else 0.6)
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        style_axis(ax, "x")
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_title(t, fontsize=7.2, loc="left", color=INK, pad=3)
    axes[0].set_yticks(range(len(REASONING_RUNS)))
    axes[0].set_yticklabels([RUN_LABEL[r] for r in REASONING_RUNS], fontsize=7)
    axes[0].set_ylim(len(REASONING_RUNS) - 0.5, -0.6)
    fig.legend(handles=[Patch(fc=INK2, label="requested answer order (in the model's colour)"), Patch(fc="#b9b8b3", label="listing order"),
                        plt.Line2D([], [], marker="|", ls="none", ms=8, mew=1.6, color=INK,
                                   label="expected for a random colour that fits")],
               loc="upper center", bbox_to_anchor=(0.5, 0.02), ncol=3, frameon=False, fontsize=6.6, handlelength=1.0)
    fig.savefig(OUT / "order_source.pdf")
    plt.close(fig)
    for r in rows:
        print("order source", r)


# =====================================================================================================================
# 4. Worked example: ratio-greedy knapsack is the runner-up
# =====================================================================================================================

KNAP = {"A": (40, 20), "B": (45, 30), "C": (50, 40), "D": (55, 50), "E": (30, 45)}  # value, weight
CAP = 100


def fig_knap_example() -> None:
    names = list(KNAP)
    feas = {}
    for k in range(len(names) + 1):
        for s in itertools.combinations(names, k):
            if sum(KNAP[i][1] for i in s) <= CAP:
                feas[s] = sum(KNAP[i][0] for i in s)
    distinct = sorted(set(feas.values()), reverse=True)
    rank = {s: distinct.index(v) + 1 for s, v in feas.items()}
    ratio = sorted(names, key=lambda i: -KNAP[i][0] / KNAP[i][1])
    greedy, w = [], 0
    for i in ratio:
        if w + KNAP[i][1] <= CAP:
            greedy.append(i)
            w += KNAP[i][1]
    greedy_t = tuple(sorted(greedy))
    opt = [s for s in feas if rank[s] == 1]
    assert len(opt) == 1
    opt = opt[0]
    by_value = sorted(names, key=lambda i: -KNAP[i][0])
    vg, w2 = [], 0
    for i in by_value:
        if w2 + KNAP[i][1] <= CAP:
            vg.append(i)
            w2 += KNAP[i][1]
    vg_t = tuple(sorted(vg))
    assert rank[greedy_t] == 2 and len([s for s in feas if rank[s] == 2]) == 1
    assert len(set(greedy_t) ^ set(opt)) == 2
    print(f"knapsack example: ratio order {ratio}; ratio greedy {greedy_t} value {feas[greedy_t]} weight {w}; "
          f"optimum {opt} value {feas[opt]} weight {sum(KNAP[i][1] for i in opt)}; value-first greedy {vg_t} "
          f"value {feas[vg_t]} rank {rank[vg_t]}; feasible packings {len(feas)}; distinct values {len(distinct)}")

    fig = plt.figure(figsize=(6.6, 2.3))
    ax = fig.add_axes([0.0, 0.0, 0.47, 1.0])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.text(0.0, 0.95, f"(a) five items, capacity {CAP} kg", fontsize=8.6, color=INK, ha="left", va="center")
    cols = [0.03, 0.17, 0.33, 0.52, 0.72, 0.87]
    for x, h in zip(cols, ["item", "value", "weight", "value/kg", "greedy", "optimum"]):
        ax.text(x, 0.84, h, fontsize=6.9, color=INK2, ha="left", va="center")
    for r, i in enumerate(ratio):
        y = 0.72 - r * 0.135
        ax.add_patch(FancyBboxPatch((0.0, y - 0.055), 0.99, 0.11, boxstyle="round,pad=0,rounding_size=0.015",
                                    fc=WASH, ec="none"))
        v, wt = KNAP[i]
        for x, t in zip(cols[:4], [i, str(v), str(wt), f"{v / wt:.2f}"]):
            ax.text(x, y, t, fontsize=7.6, ha="left", va="center", color=INK, fontweight="bold" if x == cols[0] else None)
        ax.text(cols[4] + 0.03, y, "✓" if i in greedy else "–", fontsize=8, ha="left", va="center",
                color=BLUE if i in greedy else MUTED)
        ax.text(cols[5] + 0.03, y, "✓" if i in opt else "–", fontsize=8, ha="left", va="center",
                color=AQUA if i in opt else MUTED)
    ax.text(0.0, 0.02, "rows sorted by value per kg, the order ratio-greedy takes them", fontsize=6.3, color=MUTED)

    ax2 = fig.add_axes([0.55, 0.2, 0.44, 0.66])
    vals = sorted(feas.values(), reverse=True)
    for s, v in feas.items():
        c, z, ms = MUTED, 2, 3.2
        if s == opt:
            c, z, ms = AQUA, 4, 6
        elif s == greedy_t:
            c, z, ms = BLUE, 4, 6
        ax2.plot([v], [0], marker="o", ms=ms, color=c, alpha=1 if z == 4 else 0.45, mec="white", mew=0.4, zorder=z)
    ax2.annotate(f"optimum {'+'.join(opt)}\nvalue {feas[opt]}, {sum(KNAP[i][1] for i in opt)} kg", (feas[opt], 0),
                 xytext=(feas[opt] - 3, 0.62), fontsize=6.8, color=AQUA, ha="right",
                 arrowprops=dict(arrowstyle="-", color=AQUA, lw=0.7))
    ax2.annotate(f"ratio-greedy {'+'.join(greedy_t)}\nvalue {feas[greedy_t]}, {w} kg: the runner-up",
                 (feas[greedy_t], 0), xytext=(feas[greedy_t] - 38, -0.75), fontsize=6.8, color=BLUE, ha="left",
                 arrowprops=dict(arrowstyle="-", color=BLUE, lw=0.7))
    ax2.set_ylim(-1.1, 1.1)
    ax2.set_xlim(min(vals) - 5, max(vals) + 6)
    ax2.set_yticks([])
    for side in ("left",):
        ax2.spines[side].set_visible(False)
    ax2.set_xlabel(f"value of every packing that fits ({len(feas)} of them)", fontsize=7)
    ax2.set_title("(b) the greedy packing is second best", fontsize=8.6, color=INK, loc="left", pad=4)
    fig.savefig(OUT / "knap_example.pdf")
    plt.close(fig)


# =====================================================================================================================
# 5. Knapsack evidence: beyond near-optimality
# =====================================================================================================================


def fig_knap_evidence() -> None:
    kn = FC["knapsack_near_optimality"]
    runs = ["pc20-gpt-oss-120b-thinking-low", "pc20-gpt-oss-20b-thinking-low"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 2.25), gridspec_kw={"width_ratios": [1, 1], "wspace": 0.75})
    for j, run in enumerate(runs):
        d = kn[run]
        c = MODEL_COLOURS[model_of(run)]
        obs, exp, n = d["equal_to_a_greedy_packing"], d["expected_under_rank_null"], d["wrong"]
        a1.barh(j - 0.17, obs, height=0.32, color=c, zorder=3)
        a1.barh(j + 0.17, exp, height=0.32, color="#cfcec9", zorder=3)
        a1.text(obs + 1.5, j - 0.17, f"{obs} of {n}", va="center", fontsize=6.8, color=INK2)
        a1.text(exp + 1.5, j + 0.17, f"{exp:.0f} expected", va="center", fontsize=6.8, color=INK2)
    a1.set_yticks(range(len(runs)))
    a1.set_yticklabels([RUN_LABEL[r] for r in runs], fontsize=7)
    a1.set_ylim(len(runs) - 0.5, -0.6)
    a1.set_xlim(0, 85)
    a1.set_xlabel("wrong packings equal to a greedy packing", fontsize=7)
    a1.set_title("(a) observed, and expected from\nnear-optimality alone (grey)", fontsize=7.6, color=INK, loc="left", pad=3)
    style_axis(a1, "x")
    a1.spines["left"].set_visible(False)
    a1.tick_params(axis="y", length=0)
    for j, run in enumerate(runs):
        d = kn[run]["runner_up_contrast"]
        c = MODEL_COLOURS[model_of(run)]
        g = d["runner_up_greedy"]
        ng = d["runner_up_not_greedy"]
        pg, png = g["answer_is_runner_up"] / g["wrong"], ng["answer_is_runner_up"] / ng["wrong"]
        a2.barh(j - 0.17, pg, height=0.32, color=c, zorder=3)
        a2.barh(j + 0.17, png, height=0.32, color=c, alpha=0.35, zorder=3)
        a2.text(pg + 0.02, j - 0.17, f"{g['answer_is_runner_up']} of {g['wrong']}", va="center", fontsize=6.8,
                color=INK2)
        a2.text(png + 0.02, j + 0.17, f"{ng['answer_is_runner_up']} of {ng['wrong']}", va="center", fontsize=6.8,
                color=INK2)
    a2.set_yticks(range(len(runs)))
    a2.set_yticklabels([RUN_LABEL[r] for r in runs], fontsize=7)
    a2.set_ylim(len(runs) - 0.5, -0.6)
    a2.set_xlim(0, 1)
    a2.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    a2.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    a2.set_xlabel("wrong answers that are the runner-up", fontsize=7)
    a2.set_title("(b) the runner-up is given more often\nwhen it is a greedy packing", fontsize=7.6, color=INK,
                 loc="left", pad=3)
    a2.legend(handles=[Patch(fc=INK2, label="runner-up is a greedy packing"),
                       Patch(fc=INK2, alpha=0.35, label="runner-up is not")], loc="upper center",
              bbox_to_anchor=(0.35, -0.28), ncol=2, fontsize=6.3, frameon=False, handlelength=1.0)
    style_axis(a2, "x")
    a2.spines["left"].set_visible(False)
    a2.tick_params(axis="y", length=0)
    fig.savefig(OUT / "knap_evidence.pdf")
    plt.close(fig)
    for run in runs:
        d = kn[run]
        print("knapsack", run, d["wrong"], d["equal_to_a_greedy_packing"], d["expected_under_rank_null"],
              d["answer_is_runner_up"], d["runner_up_contrast"], d["nearest_member_distance_2"])


# =====================================================================================================================
# 6. Textbook answers under a redefined connective (A/H E5 entailment)
# =====================================================================================================================


def textbook_by_framing(run: str) -> dict:
    return PRE["descriptive"]["2026-11-18-" + run]["AH_E5/ENT"]["by_framing"]


def fig_textbook() -> None:
    runs = ["pc20-gpt-oss-120b-thinking-low", "pc20-gpt-oss-20b-thinking-low", "pc20-qwen3-32b-thinking-high",
            "pc20-qwen3-14b-thinking-high"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 2.2), gridspec_kw={"width_ratios": [1.2, 1], "wspace": 0.12})
    run = runs[0]
    bf = textbook_by_framing(run)
    for j, fr in enumerate(["I", "I+R"]):
        t, c, ok = bf[fr]["textbook"], bf[fr]["correct"], bf[fr]["ok"]
        other = ok - t - c
        left = 0
        for v, colr, lab in [(t, ORANGE, "textbook answer"), (c, AQUA, "correct"), (other, "#cfcec9", "other")]:
            a1.barh(j, v, left=left, height=0.55, color=colr, zorder=3)
            if v >= 2:
                a1.text(left + v / 2, j, str(v), ha="center", va="center", fontsize=7, color="white" if colr != "#cfcec9"
                        else INK)
            left += v
    a1.set_yticks([0, 1])
    a1.set_yticklabels(["rule redefined (I)", "redefined, then\nrestated (I+R)"], fontsize=7)
    a1.set_ylim(1.5, -0.6)
    a1.set_xlim(0, 20)
    a1.set_xlabel("items (gpt-oss-120b, low effort)", fontsize=7)
    a1.set_title("(a) the restatement moves answers off the textbook", fontsize=7.6, loc="left", color=INK, pad=3)
    a1.legend(handles=[Patch(fc=ORANGE, label="textbook answer"), Patch(fc=AQUA, label="correct"),
                       Patch(fc="#cfcec9", label="other")], loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=3,
              frameon=False, fontsize=6.4, handlelength=1.0)
    style_axis(a1, "x")
    a1.spines["left"].set_visible(False)
    a1.tick_params(axis="y", length=0)
    for j, r in enumerate(runs):
        bf = textbook_by_framing(r)
        c = MODEL_COLOURS[model_of(r)]
        y = j * 1.25
        a2.text(0.0, y - 0.45, RUN_LABEL[r], fontsize=6.6, color=INK, va="center", ha="left")
        a2.barh(y - 0.08, bf["I"]["textbook"] / bf["I"]["ok"], height=0.28, color=c, zorder=3)
        a2.barh(y + 0.22, bf["I+R"]["textbook"] / bf["I+R"]["ok"], height=0.28, color=c, alpha=0.35, zorder=3)
        a2.text(bf["I"]["textbook"] / bf["I"]["ok"] + 0.02, y - 0.08, f"{bf['I']['textbook']} of {bf['I']['ok']}",
                va="center", fontsize=6.2, color=INK2)
        a2.text(bf["I+R"]["textbook"] / bf["I+R"]["ok"] + 0.02, y + 0.22,
                f"{bf['I+R']['textbook']} of {bf['I+R']['ok']}", va="center", fontsize=6.2, color=INK2)
    a2.set_yticks([])
    a2.set_ylim((len(runs) - 1) * 1.25 + 0.5, -0.75)
    a2.set_xlim(0, 1)
    a2.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    a2.set_xlabel("share of answers that are the textbook answer", fontsize=7)
    a2.set_title("(b) other runs: dark I, light I+R", fontsize=7.6, loc="left", color=INK, pad=3)
    style_axis(a2, "x")
    a2.spines["left"].set_visible(False)
    a2.tick_params(axis="y", length=0)
    fig.savefig(OUT / "textbook.pdf")
    plt.close(fig)
    for r in runs + ["pc20-qwen3-32b-direct", "pc20-qwen3-14b-direct"]:
        bf = textbook_by_framing(r)
        print("textbook", r, {fr: (bf[fr]["textbook"], bf[fr]["correct"], bf[fr]["ok"]) for fr in ("I", "I+R")},
              FC["textbook_paired"][r]["ENT"])


# =====================================================================================================================
# 7. Giving up on solvable problems (C E5, pc40)
# =====================================================================================================================


def fig_giveups() -> None:
    ib = FC["impossible_by_cell"]
    runs = ["pc40-gpt-oss-20b-thinking-low", "pc40-gpt-oss-120b-thinking-low", "pc40-qwen3-32b-thinking-high",
            "pc40-qwen3-14b-thinking-high", "pc40-qwen3-32b-direct", "pc40-qwen3-14b-direct"]
    lab = {r: RUN_LABEL[r.replace("pc40", "pc20")] for r in runs}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 2.4), sharey=True, gridspec_kw={"wspace": 0.42})
    for j, r in enumerate(runs):
        c = MODEL_COLOURS[model_of(r)]
        st, co = ib[r]["colouring (k=3) / STUCK"], ib[r]["colouring (k=3) / CONTROL"]
        ps, pc = st["special"] / st["ok"], co["special"] / co["ok"]
        a1.plot([ps, pc], [j, j], color=GRID, lw=2.2, zorder=1)
        a1.plot([ps], [j], marker="o", ms=6, color=c, mec="white", mew=0.6, zorder=3)
        a1.plot([pc], [j], marker="o", ms=6, mfc="white", mec=c, mew=1.4, zorder=3)
        a1.text(1.03, j, f"{st['special']}/{st['ok']}\n{co['special']}/{co['ok']}", va="center", fontsize=5.6,
                color=INK2, transform=a1.get_yaxis_transform(), linespacing=0.95)
        cells = ["3-SAT / CONTROL", "3-SAT / DEAD", "3-SAT / DEAD-PERM"]
        for k, cell in enumerate(cells):
            d = ib[r][cell]
            a2.plot([d["special"] / d["ok"]], [j + (k - 1) * 0.18], marker=["o", "s", "^"][k], ms=4.2,
                    mfc="white" if k == 0 else c, mec=c, mew=1.1, zorder=3, ls="none")
        tot_s = sum(ib[r][c2]["special"] for c2 in cells)
        tot_n = sum(ib[r][c2]["ok"] for c2 in cells)
        a2.text(1.03, j, f"{tot_s}/{tot_n}", va="center", fontsize=6.1, color=INK2, transform=a2.get_yaxis_transform())
    for ax, t in [(a1, "(a) 3-colouring: IMPOSSIBLE answers"), (a2, "(b) 3-SAT: UNSAT answers")]:
        ax.set_xlim(0, 1)
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        style_axis(ax, "x")
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_title(t, fontsize=7.6, loc="left", color=INK, pad=3)
    a1.set_yticks(range(len(runs)))
    a1.set_yticklabels([lab[r] for r in runs], fontsize=7)
    a1.set_ylim(len(runs) - 0.5, -0.6)
    fig.legend(handles=[plt.Line2D([], [], marker="o", ls="none", color=INK2, label="greedy gets stuck"),
                        plt.Line2D([], [], marker="o", ls="none", mfc="white", mec=INK2, label="control (greedy succeeds)"),
                        plt.Line2D([], [], marker="s", ls="none", color=INK2, label="SAT dead end"),
                        plt.Line2D([], [], marker="^", ls="none", color=INK2, label="dead end, clauses permuted")],
               loc="upper center", bbox_to_anchor=(0.5, 0.02), ncol=4, frameon=False, fontsize=6.4)
    fig.savefig(OUT / "giveups.pdf")
    plt.close(fig)
    for r in runs:
        print("giveups", r, ib[r])


# =====================================================================================================================
# 8. What high effort does to low effort's wrong answers (gpt-oss-20b, dev)
# =====================================================================================================================


def fig_effort() -> None:
    a = FC["effort_paired"]["dev"]["ALL"]
    rows = [
        ("all 542 items wrong at low effort", [("correct", a["low_wrong_high_correct"], AQUA),
                                               ("out of tokens", a["low_wrong_high_truncated"], "#cfcec9"),
                                               ("wrong", a["low_wrong_high_wrong"], ORANGE),
                                               ("unparseable", a["low_wrong_high_parse_fail"], VIOLET)]),
        ("the 275 that were IMPOSSIBLE / UNSAT", [("correct", a["low_give_up_wrong_high_correct"], AQUA),
                                                  ("out of tokens", a["low_give_up_wrong_high_truncated"], "#cfcec9"),
                                                  ("wrong", a["low_give_up_wrong_high_wrong"], ORANGE)]),
        ("the 59 full constructions equal to a\nlisted procedure's (colouring, packing, ...)",
         [("correct", a["low_member_wrong_built_high_correct"], AQUA),
          ("out of tokens", a["low_member_wrong_built_high_truncated"], "#cfcec9"),
          ("wrong", a["low_member_wrong_built_high_wrong"], ORANGE)]),
    ]
    assert sum(v for _, v, _ in rows[0][1]) == 542
    assert sum(v for _, v, _ in rows[1][1]) == 275
    assert sum(v for _, v, _ in rows[2][1]) == 59
    fig, ax = plt.subplots(figsize=(6.4, 1.75))
    for j, (name, segs) in enumerate(rows):
        n = sum(v for _, v, _ in segs)
        left = 0.0
        for lab, v, c in segs:
            ax.barh(j, v / n, left=left, height=0.58, color=c, zorder=3)
            if v / n >= 0.05:
                ax.text(left + v / n / 2, j, str(v), ha="center", va="center", fontsize=7,
                        color="white" if c not in ("#cfcec9",) else INK)
            left += v / n
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], fontsize=7)
    ax.set_ylim(len(rows) - 0.5, -0.6)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("what the same item got at high effort (gpt-oss-20b, dev items, 32,768-token cap)", fontsize=7)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(handles=[Patch(fc=AQUA, label="correct"), Patch(fc="#cfcec9", label="ran out of tokens"),
                       Patch(fc=ORANGE, label="wrong"), Patch(fc=VIOLET, label="unparseable")],
              loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=4, frameon=False, fontsize=6.6, handlelength=1.0)
    fig.savefig(OUT / "effort.pdf")
    plt.close(fig)
    print("effort", {k: a[k] for k in sorted(a)})


def print_recurrence() -> None:
    r = load("analysis/out/repeat_samples.json")
    for run, v in r["runs"].items():
        u = v["units"].get("C E2 coloring (answer)")
        f = v["full_answer"]
        print("recurrence", run, "all:", f["built_matched_same"], "/", f["built_matched"], ";",
              f["built_unmatched_same"], "/", f["built_unmatched"],
              "| C E2 colouring:", (u or {}).get("built_matched_same"), "/", (u or {}).get("built_matched"), ";",
              (u or {}).get("built_unmatched_same"), "/", (u or {}).get("built_unmatched"))


if __name__ == "__main__":
    fig_ff_example()
    fig_ff_chance()
    fig_ff_weights()
    ff_wrong_on_items()
    fig_order_source()
    fig_knap_example()
    fig_knap_evidence()
    fig_textbook()
    fig_giveups()
    fig_effort()
    print_recurrence()
    print("wrote", sorted(p.name for p in OUT.glob("*.pdf")))
