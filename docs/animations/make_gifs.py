"""Animated GIFs of the search strategies the project studies; index.html in this folder shows them. Run from the repo
root:

    python docs/animations/make_gifs.py [--only NAME ...] [--frames DIR]

Reads committed item files only (through tracers.py) and makes no API calls. Every frame is drawn from a step tracer
that re-runs the zoo member's own logic, and tests/test_animations.py checks that each tracer ends on the answer the
member gives on the same instance. `--frames DIR` also writes every frame as a PNG, for checking the layout by eye.
Needs matplotlib and Pillow (pip install -e '.[theory]').

Numbers quoted on the frames come from the reports, not from this script:
    docs/reports/2026-12-02-heuristics-evidence/report.tex   strength labels; knapsack, give-ups, traces
    docs/reports/2026-12-04-rerun-results/report.tex         H1, H3, H5a; the C E7 pilot (exploratory)
    docs/PAPER_SKELETON.md §9 Table 14a                      "not yet tested", "no targeted test yet"
    docs/HEURISTIC_TAXONOMY.md §3.4                          ETR in the pilot runs
The script prints the facts it computes itself (colours used, packings, the ETR states, the success rate).

Colours: the dataviz skill's validated categorical palette. Graph colours 1-4 are its slots blue, yellow, magenta and
green: graph colouring puts every pair of colours side by side, so the set was checked with every pair in play
(validate_palette.js --pairs all, light mode, surface #fcfcfb: all checks pass; yellow and magenta sit below 3:1
against the surface, so every vertex carries its colour number and a dark outline). The default first four slots fail
that check (yellow beside orange).
"""

from __future__ import annotations

import argparse
import itertools
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import tracers as T  # noqa: E402

from reasoning_heuristics.heuristics import base  # noqa: E402
from reasoning_heuristics.problems.coloring import graph as G  # noqa: E402
from reasoning_heuristics.problems.entailment import formula as F  # noqa: E402

# --- look -------------------------------------------------------------------------------------------------------------

W_PX, H_PX, DPI = 720, 540, 100
SURFACE, INK, INK2, MUTED = "#fcfcfb", "#0b0b0b", "#52514e", "#898781"
RULE, WASH, FAINT = "#e1e0d9", "#f0efec", "#c3c2b7"
CRITICAL = "#d03b3b"  # status colour (a conflict, a wrong answer): always with a mark and words
COLOURS = {1: "#2a78d6", 2: "#eda100", 3: "#e87ba4", 4: "#008300"}  # validated set, see the module docstring
ON_COLOUR = {1: "#ffffff", 2: INK, 3: INK, 4: "#ffffff"}  # the number printed inside a vertex of that colour
STEP_MS, INTRO_MS, READ_MS, FINAL_MS = 1000, 2000, 2000, 3000
NOTES_ROOM = 122  # graphs stay above this line in every frame, so nothing moves when the final notes appear
PX_SEARCH, PX_LOCAL = 468, 488  # left edges of the search-path and conflict panels
# Where each colouring animation draws the graph: (box, vertex radius). tests/test_animations.py checks the layout's
# clearance in every one.
GRAPH_BOXES = {
    "first_fit_listed": ((24, 150, W_PX - 24, 462), 16.0),
    "answer_order_left": ((24, 175, 352, 445), 11.5),
    "answer_order_right": ((368, 175, W_PX - 24, 445), 11.5),
    "search": ((16, NOTES_ROOM - 30, PX_SEARCH - 8, 462), 15.0),
    "dsatur": ((24, 165, W_PX - 24, 462), 16.0),
    "local_search": ((16, NOTES_ROOM - 30, PX_LOCAL - 8, 462), 15.0),
}

plt.rcParams.update({"font.family": "DejaVu Sans", "figure.facecolor": SURFACE, "savefig.facecolor": SURFACE})

# The colouring item's graph, in layout units. It is not planar, so some edges must cross; this layout has 8 crossings.
# Found by a seeded search (80 spring-layout starts, annealed on the crossing count, then on vertex-edge clearance,
# vertex separation and room for the name labels with the crossings held) and fixed here; GraphView checks clearance.
LAYOUT = {"v84": (1.139, 0.541), "v26": (1.221, 0.792), "v35": (0.007, 0.156), "v13": (0.468, 0.165),
          "v54": (1.500, 1.000), "v63": (0.871, 0.642), "v23": (1.069, 0.340), "v46": (1.245, 0.200),
          "v39": (1.500, 0.000), "v80": (0.315, 0.000), "v93": (0.041, 0.381), "v57": (0.000, 0.981),
          "v10": (0.651, 0.377), "v45": (0.546, 0.616), "v30": (0.405, 0.457), "v44": (0.419, 0.812)}

# The task each animation solves, shown under every title, in the prompts' own terms.
TASK_FEWEST = "colour every vertex so that neighbours get different colours, using as few colours as possible"  # C E2
TASK_K3 = "colour every vertex 1, 2 or 3 so that the two ends of every edge differ, or answer IMPOSSIBLE"  # C E5, I E4
TASK_ETR = "does the conclusion follow, i.e. must it be true whenever both statements are true? YES or NO"  # B4/C4 E1


def and_list(xs) -> str:
    xs = [str(x) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


# --- a frame ----------------------------------------------------------------------------------------------------------


class Frame:
    """One 720 x 540 px frame; the axes' data coordinates are pixels, origin bottom left."""

    def __init__(self):
        self.fig = plt.figure(figsize=(W_PX / DPI, H_PX / DPI), dpi=DPI)
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set_xlim(0, W_PX)
        self.ax.set_ylim(0, H_PX)
        self.ax.axis("off")
        self.ax.add_patch(Rectangle((0, 0), W_PX, H_PX, fc=SURFACE, ec="none", zorder=-10))
        self.renderer = self.fig.canvas.get_renderer()

    def text(self, x, y, s, size=10.0, color=INK, weight="normal", ha="left", va="baseline", max_w=None,
             min_size=None, **kw):
        """Text; with max_w it shrinks to fit, and below min_size (default: 1.5 pt under the asked size) it fails
        loudly, so no label is ever cut off or made unreadably small."""
        t = self.ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, **kw)
        if max_w is not None:
            floor = size - 1.5 if min_size is None else min_size
            while t.get_window_extent(self.renderer).width > max_w:
                size -= 0.25
                if size < floor:
                    raise ValueError(f"text too wide for {max_w:.0f}px: {s!r}")
                t.set_fontsize(size)
        return t

    def width(self, t) -> float:
        return t.get_window_extent(self.renderer).width

    def header(self, title: str, task: str, badge: str) -> None:
        """The strategy's name, its evidence badge, and under them the task being solved, in plain words, so that a
        GIF shared on its own still says what problem it shows."""
        b = self.text(W_PX - 22, 510, badge, size=8.5, color=INK, weight="bold", ha="right", va="center",
                      bbox=dict(boxstyle="round,pad=0.4", fc=WASH, ec=INK2, lw=0.8))
        self.text(24, 503, title, size=15, weight="bold", max_w=W_PX - 22 - self.width(b) - 54, min_size=12.5)
        t = self.text(24, 482, "Task:", size=9, weight="bold")
        self.after(t, task, gap=5, size=9, max_w=W_PX - 24 - (24 + self.width(t) + 5), min_size=8)
        self.ax.plot([24, W_PX - 24], [470, 470], color=RULE, lw=1)

    def caption(self, s: str, notes: list[str] = ()) -> None:
        """The step in plain words (one line), and up to two smaller note lines under it."""
        assert len(notes) <= 2
        y = 30 + 15 * len(notes)
        self.ax.plot([24, W_PX - 24], [y + 22, y + 22], color=RULE, lw=1)
        self.text(24, y, s, size=11.5, max_w=W_PX - 48, min_size=10)
        for i, n in enumerate(notes):
            self.text(24, y - 18 - 15 * i, n, size=8.5, color=INK2, max_w=W_PX - 48, min_size=8)

    def after(self, t, s, gap=8, **kw):
        """Text placed right after text t on the same baseline."""
        bb = t.get_window_extent(self.renderer)
        return self.text(bb.x1 + gap, t.get_position()[1], s, **kw)

    def image(self) -> Image.Image:
        self.fig.canvas.draw()
        rgba = np.asarray(self.fig.canvas.buffer_rgba())
        plt.close(self.fig)
        return Image.fromarray(rgba[..., :3].copy())


def chip(fr: Frame, x, y, r, colour: int | None, size=10.5, lw=1.0, z=5) -> None:
    """A vertex disc: filled with its colour and showing the colour's number, or empty."""
    if colour is None:
        fr.ax.add_patch(Circle((x, y), r, fc="white", ec=MUTED, lw=lw, zorder=z))
        return
    fr.ax.add_patch(Circle((x, y), r, fc=COLOURS[colour], ec=INK, lw=lw, zorder=z))
    fr.ax.text(x, y - 0.5, str(colour), fontsize=size, color=ON_COLOUR[colour], fontweight="bold", ha="center",
               va="center", zorder=z + 1)


def panel(fr: Frame, x0, y0, x1, y1) -> None:
    fr.ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle="round,pad=0,rounding_size=6", fc="white",
                                   ec=RULE, lw=1, zorder=1))


# --- graphs -----------------------------------------------------------------------------------------------------------


def _seg_dist(p, a, b) -> float:
    """Distance from point p to the segment a-b."""
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _crossings(pos, edges) -> int:
    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return (v > 1e-9) - (v < -1e-9)

    n = 0
    for (a, b), (c, d) in itertools.combinations(edges, 2):
        if len({a, b, c, d}) == 4 and orient(pos[a], pos[b], pos[c]) * orient(pos[a], pos[b], pos[d]) < 0 \
                and orient(pos[c], pos[d], pos[a]) * orient(pos[c], pos[d], pos[b]) < 0:
            n += 1
    return n


class GraphView:
    """The colouring graph fitted into a box (x0, y0, x1, y1) of the frame. The graph is not planar, so some edges
    cross; the layout must keep every vertex clear of the edges it does not touch, and vertices apart, or this fails
    loudly. Each vertex's name, then its second label (saturation, remaining colours), goes at the spot round the vertex
    that leaves it most room (see _best_spot); a name that cannot be placed nearer its own vertex than any other fails
    loudly too."""

    NAME_BOX = (11.0, 5.5)  # half-width, half-height of a name label, px

    def __init__(self, g, box, r=15.0, name_size=8.5, num_size=10.5, tag_box=(15.0, 7.0)):
        self.g, self.r, self.name_size, self.num_size = g, r, name_size, num_size
        xs, ys = [p[0] for p in LAYOUT.values()], [p[1] for p in LAYOUT.values()]
        x0, y0, x1, y1 = box
        pad = r + 16
        s = min((x1 - x0 - 2 * pad) / (max(xs) - min(xs)), (y1 - y0 - 2 * pad) / (max(ys) - min(ys)))
        ox = (x0 + x1) / 2 - s * (max(xs) + min(xs)) / 2
        oy = (y0 + y1) / 2 - s * (max(ys) + min(ys)) / 2
        self.xy = {v: (ox + s * x, oy + s * y) for v, (x, y) in LAYOUT.items()}
        for a, b in itertools.combinations(g.vertices, 2):
            d = math.dist(self.xy[a], self.xy[b])
            assert d >= 2 * r + 8, f"vertices {a} and {b} are only {d:.0f}px apart"
        for v in g.vertices:
            for a, b in g.edges:
                if v not in (a, b):
                    d = _seg_dist(self.xy[v], self.xy[a], self.xy[b])
                    assert d >= r + 4, f"vertex {v} is {d:.0f}px from edge {a}-{b}, which it does not touch"
        placed: list[tuple[float, float, float, float]] = []  # labels so far: (x, y, half-width, half-height)
        self.name_at, self.tag_at = {}, {}
        crowded_first = sorted(g.vertices, key=lambda v: -len(g.adj[v]))
        for v in crowded_first:
            (x, y), ok = self._best_spot(v, r + 14, self.NAME_BOX, placed, margin=8)
            assert ok, f"no spot for {v}'s name that is clearly nearer {v} than any other vertex"
            self.name_at[v] = (x, y)
            placed.append((x, y, *self.NAME_BOX))
        for v in crowded_first:
            (x, y), _ = self._best_spot(v, r + 13, tag_box, placed, margin=6)
            self.tag_at[v] = (x, y)
            placed.append((x, y, *tag_box))

    def _best_spot(self, v, dist, half, placed, margin):
        """The spot at distance `dist` from v, among a few angles in every gap between its edges (more in wide gaps),
        whose worst clearance is largest: nearer v than any other vertex by `margin`, clear of other vertices, of the
        edges and of the labels placed so far. Returns the spot and whether it is nearer v by the margin."""
        x, y = self.xy[v]
        hw, hh = half
        angs = sorted(math.atan2(self.xy[u][1] - y, self.xy[u][0] - x) for u in self.g.adj[v])
        if len(angs) == 1:
            options = [angs[0] + 2 * math.pi * k / 12 for k in range(1, 12)]
        else:
            options = []
            for i, a in enumerate(angs):
                w = (angs[(i + 1) % len(angs)] - a) % (2 * math.pi)
                fracs = (0.25, 0.375, 0.5, 0.625, 0.75) if w >= 2.4 else (0.35, 0.5, 0.65) if w >= 1.0 else (0.5,)
                options += [a + w * f for f in fracs]
        best, best_slack, best_ok = None, -math.inf, False
        for a in options:
            p = (x + dist * math.cos(a), y + dist * math.sin(a))
            own = math.dist(p, (x, y))
            ok, slack = True, math.inf
            for u in self.g.vertices:
                if u != v:
                    du = math.dist(p, self.xy[u])
                    ok &= du >= own + margin
                    slack = min(slack, du - own - margin, du - self.r - max(hw, hh) - 2)
            for e0, e1 in self.g.edges:
                (ax, ay), (bx, by) = self.xy[e0], self.xy[e1]
                ln = math.hypot(bx - ax, by - ay)
                across = abs(-(by - ay) / ln) * hw + abs((bx - ax) / ln) * hh  # the label's half-extent across the edge
                slack = min(slack, _seg_dist(p, (ax, ay), (bx, by)) - across - 1)
            for qx, qy, qw, qh in placed:  # text on text reads worse than text on a line: it counts three times over
                gap = max(abs(p[0] - qx) - hw - qw, abs(p[1] - qy) - hh - qh) - 2
                slack = min(slack, gap if gap >= 0 else 3 * gap)
            if (ok, slack) > (best_ok, best_slack):
                best, best_slack, best_ok = p, slack, ok
        return best, best_ok

    def at(self, v, which=1):
        return self.name_at[v] if which == 1 else self.tag_at[v]

    def draw(self, fr: Frame, colouring: dict, *, bold=(), conflicts=(), rings=None) -> None:
        """bold: edges drawn dark (the current vertex's coloured neighbours); conflicts: edges whose ends share a
        colour; rings: vertex -> 'current' | 'forced' | 'stuck' | 'candidate' | 'new'."""
        rings = rings or {}
        bold = {frozenset(e) for e in bold}
        conflicts = {frozenset(e) for e in conflicts}
        for a, b in self.g.edges:
            (xa, ya), (xb, yb) = self.xy[a], self.xy[b]
            e = frozenset((a, b))
            if e in conflicts:
                fr.ax.plot([xa, xb], [ya, yb], color=CRITICAL, lw=3.0, ls=(0, (4, 2.5)), zorder=2)
            elif e in bold:
                fr.ax.plot([xa, xb], [ya, yb], color=INK2, lw=2.8, zorder=2, solid_capstyle="round")
            else:
                fr.ax.plot([xa, xb], [ya, yb], color=FAINT, lw=1.6, zorder=1, solid_capstyle="round")
        for v in self.g.vertices:
            x, y = self.xy[v]
            chip(fr, x, y, self.r, colouring.get(v), size=self.num_size, z=5)
            ring = rings.get(v)
            style = {"current": dict(ec=INK, lw=2.6), "forced": dict(ec=INK, lw=1.6, ls=(0, (2.5, 1.8))),
                     "stuck": dict(ec=CRITICAL, lw=2.6, ls=(0, (3, 2))), "candidate": dict(ec=CRITICAL, lw=1.6),
                     "new": dict(ec=INK, lw=2.0)}.get(ring)
            if style:
                fr.ax.add_patch(Circle((x, y), self.r + (3.5 if ring == "candidate" else 4.5), fc="none", zorder=6,
                                       **style))
            lx, ly = self.at(v, 1)
            fr.ax.text(lx, ly, v, fontsize=self.name_size, color=INK2, ha="center", va="center", zorder=7)

    def tag(self, fr: Frame, v, s, color=INK2, box=False, size=8.0, weight="normal", edge=MUTED) -> None:
        """A small label beside a vertex, in its second widest gap."""
        x, y = self.at(v, 2)
        kw = dict(bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=edge, lw=0.7 if edge == MUTED else 1.4)) \
            if box else {}
        fr.ax.text(x, y, s, fontsize=size, color=color, ha="center", va="center", zorder=8, fontweight=weight, **kw)


def order_strip(fr: Frame, order, colouring, current, y, x0=24, x1=W_PX - 24, label="", r=9.0, name_size=7.5,
                num_size=8.0) -> None:
    """A row showing a vertex order: each vertex's name with a disc under it, coloured once the vertex is."""
    if label:
        t = fr.text(x0, y + 2, label, size=8.5, color=INK2, va="center")
        x0 += fr.width(t) + 10
    cell = (x1 - x0) / len(order)
    for i, v in enumerate(order):
        cx = x0 + cell * (i + 0.5)
        if v and v == current:
            fr.ax.add_patch(FancyBboxPatch((cx - cell / 2 + 2, y - r - 5), cell - 4, 2 * r + 24,
                                           boxstyle="round,pad=0,rounding_size=4", fc=WASH, ec=INK, lw=1.8, zorder=3))
        fr.ax.text(cx, y + r + 8, v, fontsize=name_size, color=INK2, ha="center", va="center", zorder=4)
        chip(fr, cx, y, r, colouring.get(v), size=num_size, z=5)


def write_gif(path: Path, frames: list[Image.Image], durations: list[int]) -> None:
    """One palette for the whole GIF (no flicker), no dithering (flat colours stay flat), loop forever."""
    strip = Image.new("RGB", (W_PX, H_PX * len(frames)))
    for i, f in enumerate(frames):
        strip.paste(f, (0, H_PX * i))
    pal = strip.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    out = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    out[0].save(path, save_all=True, append_images=out[1:], duration=durations, loop=0, disposal=1, optimize=False)


def colouring_graph():
    task = T.item_task(T.COLOURING_ITEM)
    return task, task.graph


# --- 1. first fit in the listed order ---------------------------------------------------------------------------------


def ff_caption(step: T.FFStep) -> str:
    used = sorted(set(step.neighbour_colours.values()))
    if not used:
        return f"{step.vertex}: no neighbour is coloured yet, so it takes 1"
    return f"{step.vertex}: its neighbours use {and_list(used)}, so it takes {step.colour}"


def gif_first_fit():
    task, g = colouring_graph()
    order = list(g.vertices)
    steps = T.first_fit_steps(g, order)
    chi = G.chromatic_number(g)
    used = len(set(steps[-1].colouring.values()))
    print(f"  first fit in the listed order uses {used} colours; chromatic number {chi}")
    title = "First fit in the listed order"
    sub = TASK_FEWEST
    badge = "EVIDENCE: STRONG"
    frames, durs = [], []

    def frame(col, cur, cap, notes=()):
        fr = Frame()
        fr.header(title, sub, badge)
        box, r = GRAPH_BOXES["first_fit_listed"]
        gv = GraphView(g, box, r=r)
        bold = [(cur, u) for u in g.adj[cur] if u in col and u != cur] if cur else ()
        gv.draw(fr, col, bold=bold, rings={cur: "current"} if cur else None)
        order_strip(fr, order, col, cur, y=118, label="Listed order:")
        fr.caption(cap, list(notes))
        return fr.image()

    frames.append(frame({}, None, "Take the vertices in the order the prompt lists them, and never go back"))
    durs.append(INTRO_MS)
    for st in steps:
        frames.append(frame(st.colouring, st.vertex, ff_caption(st)))
        durs.append(STEP_MS)
    frames.append(frame(steps[-1].colouring, None, f"First fit used {used} colours; this graph needs only {chi}",
                        notes=["This graph is one of the pre-registered rerun's C E2 items; on those, exactly first "
                               "fit's colouring was",
                               "16% and 36% of gpt-oss's wrong colourings and 48% of Qwen3-14B's (H1; under 1% by "
                               "chance)."]))
    durs.append(FINAL_MS)
    return frames, durs


# --- 2. the same first fit in the order the answer is written (C E7) --------------------------------------------------


def gif_answer_order():
    task, g = colouring_graph()
    listed = list(g.vertices)
    ds = T.dsatur_steps(g)
    ds_order = [s.vertex for s in ds]
    left, right = T.first_fit_steps(g, listed), T.first_fit_steps(g, ds_order)
    assert right[-1].colouring == ds[-1].colouring, "first fit in DSATUR's order must give DSATUR's colouring"
    nl, nr = len(set(left[-1].colouring.values())), len(set(right[-1].colouring.values()))
    print(f"  listed order: {nl} colours; DSATUR's order {ds_order}: {nr} colours (= DSATUR's colouring)")
    title = "First fit in the order the answer is written"
    sub = TASK_FEWEST
    badge = "EVIDENCE: EXPLORATORY"
    frames, durs = [], []
    panels = [("Answer written in the listed order", listed, left, "answer_order_left"),
              ("Answer written in DSATUR's visiting order", ds_order, right, "answer_order_right")]

    def frame(t, cap, notes=(), final=False):
        fr = Frame()
        fr.header(title, sub, badge)
        for name, order, steps, key in panels:
            box, r = GRAPH_BOXES[key]
            x0, x1 = box[0], box[2]
            fr.text((x0 + x1) / 2, 452, name, size=9.5, weight="bold", ha="center", max_w=x1 - x0)
            col = steps[t - 1].colouring if t else {}
            cur = steps[t - 1].vertex if (t and not final) else None
            bold = [(cur, u) for u in steps[t - 1].neighbour_colours] if cur else ()
            gv = GraphView(g, box, r=r, name_size=7.5, num_size=9)
            gv.draw(fr, col, bold=bold, rings={cur: "current"} if cur else None)
            order_strip(fr, order, col, cur, y=138, x0=x0, x1=x1, r=7.5, name_size=6.5, num_size=7)
            if final:
                fr.text((x0 + x1) / 2, 104, plural(len(set(col.values())), "colour"), size=10, weight="bold",
                        ha="center")
        fr.caption(cap, list(notes))
        return fr.image()

    frames.append(frame(0, "One graph, one rule (first fit): only the order of the answer line differs"))
    durs.append(INTRO_MS)
    for t in range(1, len(listed) + 1):
        a, b = left[t - 1], right[t - 1]
        frames.append(frame(t, f"Step {t}:  listed order: {a.vertex} takes {a.colour}  ·  DSATUR's order: "
                               f"{b.vertex} takes {b.colour}"))
        durs.append(STEP_MS)
    frames.append(frame(len(listed), f"Written in DSATUR's order, first fit gives DSATUR's {nr}-colouring",
                        notes=["C E7 pilot (exploratory, 80 graphs): with the answer line in DSATUR's order, 24%, 51% "
                               "and 58% of responses",
                               "were DSATUR's exact colouring (gpt-oss-20b, gpt-oss-120b, Qwen3-14B), against 0–3% "
                               "on the control copy."], final=True))
    durs.append(FINAL_MS)
    return frames, durs


# --- 3. greedy packing (knapsack) -------------------------------------------------------------------------------------


def gif_greedy_packing():
    task = T.item_task(T.KNAPSACK_ITEM)
    k = task.knapsack
    steps = T.ratio_skip_steps(k)
    order = [k.names[i] for i in T.ratio_order(k)]
    idx = {nm: i for i, nm in enumerate(k.names)}
    packings = T.packings_by_value(k)
    best_v, _, best = packings[0]
    greedy = steps[-1].chosen
    greedy_v = sum(k.values[idx[n]] for n in greedy)
    rank = [p[2] for p in packings].index(tuple(sorted(greedy, key=k.names.index))) + 1
    others = {m: base.run("knapsack", m, task, {}).answer for m in ("VALUE", "LARGEST-FIT", "DIFF", "RATIO-PREFIX")}
    print(f"  RATIO-SKIP packs {greedy} (value {greedy_v}); best {best} (value {best_v}); greedy's rank {rank}; "
          f"other greedy rules: {others}")
    title = "Greedy packing by value per kilogram"
    sub = f"choose items to maximise the total value within {k.capacity} kg; each item can be taken at most once"
    badge = "EVIDENCE: MODERATE"
    frames, durs = [], []
    X_NAME, X_W, X_V, X_R, X_D = 70, 180, 270, 380, 470
    BAR_X0, KG = 110, 32.0  # capacity bar: px per kg
    over = max(st.load_before + st.weight for st in steps)  # the furthest an item that does not fit reaches
    LABEL_X = BAR_X0 + KG * over + 12

    def table(fr, rows, decisions, current, sorted_view):
        top = 438
        for x, s in ((X_NAME, "item"), (X_W, "weight"), (X_V, "value"), (X_R, "value per kg" if sorted_view else "")):
            fr.text(x, top, s, size=9, color=INK2, ha="center")
        for j, nm in enumerate(rows):
            i = idx[nm]
            y = top - 38 - 36 * j
            if nm == current:
                fr.ax.add_patch(FancyBboxPatch((30, y - 14), W_PX - 60, 30, boxstyle="round,pad=0,rounding_size=4",
                                               fc=WASH, ec=INK, lw=1.8, zorder=1))
            fr.text(X_NAME, y - 5, f"item {nm}", size=11, weight="bold", ha="center")
            fr.text(X_W, y - 5, f"{k.weights[i]} kg", size=11, ha="center")
            fr.text(X_V, y - 5, f"{k.values[i]}", size=11, ha="center")
            if sorted_view:
                fr.text(X_R, y - 5, f"{k.values[i] / k.weights[i]:.2f}", size=11, ha="center", weight="bold")
            d = decisions.get(nm)
            if d == "take":
                fr.text(X_D, y - 5, "✓ taken", size=11, weight="bold")
            elif d == "skip":
                fr.text(X_D, y - 5, "✗ skipped: it does not fit", size=11, color=INK2)

    def bar(fr, chosen, y, label, trial=None):
        fr.text(BAR_X0 - 12, y + 10, label, size=9.5, color=INK2, ha="right", va="center")
        fr.ax.add_patch(Rectangle((BAR_X0, y), KG * k.capacity, 22, fc="white", ec=INK2, lw=1.2, zorder=2))
        for kg in range(1, k.capacity):
            fr.ax.plot([BAR_X0 + KG * kg] * 2, [y, y + 4], color=FAINT, lw=0.8, zorder=3)
        x = BAR_X0
        for nm in chosen:
            w = k.weights[idx[nm]]
            fr.ax.add_patch(Rectangle((x + 1, y + 1), KG * w - 2, 20, fc=COLOURS[1], ec=SURFACE, lw=2, zorder=4))
            fr.ax.text(x + KG * w / 2, y + 11, f"item {nm}" if KG * w >= 60 else nm, fontsize=8.5, color="white",
                       ha="center", va="center", fontweight="bold", zorder=5)
            x += KG * w
        if trial:
            w = k.weights[idx[trial]]
            fr.ax.add_patch(Rectangle((x, y - 3), KG * w, 28, fc="none", ec=CRITICAL, lw=2, ls=(0, (4, 2)), zorder=6))
            fr.ax.text(x + KG * w / 2, y - 16, f"item {trial} needs {w} kg", fontsize=8.5, color=INK2,
                       ha="center", va="center", zorder=6)
        load = sum(k.weights[idx[n]] for n in chosen)
        val = sum(k.values[idx[n]] for n in chosen)
        fr.text(LABEL_X, y + 10, f"{load} of {k.capacity} kg, value {val}", size=10, va="center", weight="bold",
                max_w=W_PX - 24 - LABEL_X)

    def frame(rows, decisions, current, chosen, cap, notes=(), trial=None, sorted_view=True, final=False):
        fr = Frame()
        fr.header(title, sub, badge)
        table(fr, rows, decisions, current, sorted_view)
        if final:
            bar(fr, sorted(greedy, key=order.index), 190, "Greedy")
            bar(fr, list(best), 146, "Best")
        else:
            bar(fr, chosen, 176, "Knapsack", trial)
        fr.caption(cap, list(notes))
        return fr.image()

    frames.append(frame(list(k.names), {}, None, [], f"The {k.n} items, as the prompt lists them", sorted_view=False))
    durs.append(INTRO_MS)
    frames.append(frame(order, {}, None, [], "Greedy first sorts the items by value per kilogram, best first"))
    durs.append(READ_MS)
    decisions = {}
    for st in steps:
        decisions[st.item] = "take" if st.fits else "skip"
        if st.fits:
            cap = f"Item {st.item}: {st.load_before} + {st.weight} = {st.load_after} kg fits, so it is taken"
        else:
            cap = (f"Item {st.item}: {st.load_before} + {st.weight} = {st.load_before + st.weight} kg is over "
                   f"{k.capacity}, so it is skipped")
        frames.append(frame(order, dict(decisions), st.item, st.chosen, cap, trial=None if st.fits else st.item))
        durs.append(STEP_MS)
    frames.append(frame(order, dict(decisions), None, greedy,
                        f"Greedy packs value {greedy_v}; the best packing, items {and_list(best)}, is worth {best_v}",
                        notes=["Greedy's packing is the runner-up; value-first, heaviest-first and value-minus-weight "
                               "greedy pack it too.",
                               "Pre-registered rerun: a small pull towards greedy packings beyond near-optimality "
                               "(H3, gpt-oss only)."],
                        final=True))
    durs.append(FINAL_MS)
    return frames, durs


# --- 4 and 7. backtracking search, with and without a budget ----------------------------------------------------------


def search_frames(budget: int | None):
    task, g = colouring_graph()
    k = T.K3  # the 3-colour question, as C E5 and I E4 put it
    run = T.search_steps(g, k, list(g.vertices), budget)
    full = run if budget is None else T.search_steps(g, k, list(g.vertices), None)
    assert full.outcome == "found" and run.outcome == ("found" if budget is None else "budget")
    print(f"  SEARCH b={budget}: {run.outcome} after {run.counts['nodes']} nodes "
          f"({run.counts['decisions']} decisions, {run.counts['flips']} flips); complete search finds a colouring at "
          f"node {full.counts['nodes']}")
    sub = TASK_K3
    if budget is None:
        title = "Backtracking search"
        badge = "CONTRAST: COMPLETE SEARCH"
        intro = "Vertices in the listed order; when a vertex has no colour left, back up and try again"
    else:
        title = "Giving up on a solvable problem"
        badge = "PHENOMENON: CAUSE NOT IDENTIFIED"
        intro = f"Listed order, backing up at dead ends; after {budget} nodes (I E4's budget) it answers IMPOSSIBLE"
    frames, durs = [], []
    PX = PX_SEARCH
    max_lines = 12  # search-path lines the panel holds; earlier ones fold into a count

    def frame(n_shown, col, rings, cap, notes=(), domains=None, dead_end=False, end=False):
        fr = Frame()
        fr.header(title, sub, badge)
        box, r = GRAPH_BOXES["search"]
        gv = GraphView(g, box, r=r, name_size=8)
        gv.draw(fr, col, rings=rings)
        for v, d in (domains or {}).items():
            if v in col:
                continue
            if not d:  # no colour left (the caption says so): the empty set, in red, as compact as "{2,3}"
                gv.tag(fr, v, "{ }", color=CRITICAL, size=8.5, box=True, weight="bold", edge=CRITICAL)
            elif len(d) < k:
                gv.tag(fr, v, "{" + ",".join(map(str, d)) + "}", size=7.5)
        panel(fr, PX, NOTES_ROOM, W_PX - 24, 450)
        fr.text(PX + 12, 428, "Search path", size=10, weight="bold")
        shown = run.nodes[:n_shown]
        lines = shown if len(shown) <= max_lines else shown[-(max_lines - 1):]
        y0 = 406
        if len(lines) < len(shown):
            fr.text(PX + 14, y0, f"⋮  {plural(len(shown) - len(lines), 'earlier node')}", size=8.5, color=INK2)
            y0 -= 19
        for j, nd in enumerate(lines):
            depth = len(nd.trail) - 1
            cur = nd is shown[-1] and not end
            failed = nd.stuck is not None and (not cur or dead_end)
            t = fr.text(PX + 14 + 9 * depth, y0 - 19 * j, ("└ " if depth else "") + f"{nd.vertex} = {nd.colour}",
                        size=9, weight="bold" if cur else "normal", color=INK2 if failed else INK)
            if failed:
                fr.after(t, "✗ stuck", gap=6, size=8.5, color=CRITICAL, weight="bold")
        used = shown[-1].nodes if shown else 0
        if budget is not None:
            yb = NOTES_ROOM + 16
            fr.text(PX + 12, yb + 22, f"Budget: {used} of {budget} nodes used", size=9, color=INK2)
            step = min(26.0, (W_PX - 24 - PX - 24) / budget)
            for i in range(budget):
                fr.ax.add_patch(Rectangle((PX + 12 + step * i, yb), step - 5, 12, fc=INK2 if i < used else "white",
                                          ec=INK2, lw=1, zorder=3))
        else:
            fr.text(PX + 12, NOTES_ROOM + 22, f"Nodes used: {used}", size=9, color=INK2)
        fr.caption(cap, list(notes))
        return fr.image()

    frames.append(frame(0, {}, None, intro))
    durs.append(INTRO_MS)
    for i, nd in enumerate(run.nodes, start=1):
        prev = run.nodes[i - 2] if i >= 2 else None
        if nd.kind == "decide":
            head = f"Try {nd.vertex} = {nd.colour}"
        elif prev is not None and prev.vertex == nd.vertex:
            head = f"{nd.vertex} tries its next colour, {nd.colour}"
        else:
            head = f"Every colour of {prev.vertex} failed: back up to {nd.vertex} = {nd.colour}"
        forced = [v for v, _ in nd.forced]
        if len(forced) > 3:
            cap = f"{head}; that forces {len(forced)} more vertices"
        elif len(forced) == 1:
            cap = f"{head}, which leaves {forced[0]} one colour, and it takes it"
        elif forced:
            cap = f"{head}, which leaves {and_list(forced)} one colour each, and they take it"
        else:
            cap = head
        rings = {nd.vertex: "current", **{v: "forced" for v in forced}}
        frames.append(frame(i, nd.colouring, rings, cap, domains={v: d for v, d in nd.domains.items() if d}))
        durs.append(STEP_MS)
        if nd.stuck:
            around = sorted({nd.colouring[u] for u in g.adj[nd.stuck] if u in nd.colouring})
            frames.append(frame(i, nd.colouring, {nd.vertex: "current", nd.stuck: "stuck"},
                                f"Dead end: the neighbours of {nd.stuck} now use {and_list(around)}, so it has no "
                                "colour left", domains=nd.domains, dead_end=True))
            durs.append(STEP_MS)
    last = run.nodes[-1]
    if budget is None:
        frames.append(frame(len(run.nodes), run.colouring, None,
                            f"A valid 3-colouring after {run.counts['nodes']} nodes: {run.counts['decisions']} tries "
                            f"and {run.counts['flips']} changes after dead ends",
                            notes=["A contrast: gpt-oss at low effort mostly writes down its first pass (evidence "
                                   "report, section 3.4);",
                                   "at high effort, reasoning models do search and backtrack (rerun report, section "
                                   "6.3)."], end=True))
        durs.append(FINAL_MS)
    else:
        rest = [v for v in g.vertices if v not in last.colouring]
        left = and_list(rest) if len(rest) <= 3 else f"{len(rest)} vertices"
        frames.append(frame(len(run.nodes), last.colouring, None,
                            f"Budget used up with {left} still uncoloured: it answers IMPOSSIBLE",
                            domains=last.domains, end=True))
        durs.append(READ_MS)
        frames.append(frame(len(run.nodes), full.colouring, {v: "new" for v in rest},
                            f"Yet the graph is 3-colourable: the same search finds this colouring at node "
                            f"{full.counts['nodes']}",
                            notes=["C E5 tested the 'failed greedy pass' variant (FF-3-LIST-ABORT) and did not "
                                   "support it as the main source of give-ups;",
                                   "the reports favour a stopping rule ('not found yet, so impossible'), which "
                                   "is unconfirmed."], end=True))
        durs.append(FINAL_MS)
    return frames, durs


def gif_giving_up():
    return search_frames(T.SEARCH_BUDGET)


def gif_backtracking():
    return search_frames(None)


# --- 5. ETR: dropping alternatives ------------------------------------------------------------------------------------

ATOM_WORDS = {"bat:narrow": "bat narrow", "bat:wet": "bat wet", "sock:full": "sock full", "sock:blue": "sock blue",
              "vase:wide": "vase wide"}
ATOM_ORDER = ["bat:narrow", "bat:wet", "sock:full", "sock:blue", "vase:wide"]


def lit_text(a, p) -> str:
    return ATOM_WORDS[a] if p else "not " + ATOM_WORDS[a]


def state_text(s) -> str:
    return " · ".join(lit_text(a, p) for a, p in sorted(s, key=lambda lit: ATOM_ORDER.index(lit[0])))


def gif_etr():
    item = T.load_item(T.ETR_ITEM)
    task = T.item_task(T.ETR_ITEM)
    premises = list(task.premises)
    passes = T.etr_steps(premises, task.probe)
    assert len(passes) == 1 and passes[0].verdict == "YES", "the drawing assumes one pass answering YES"
    p = passes[0]
    u1, u2 = p.updates
    alls = T.all_alternatives(premises)
    probe = (task.probe[1], task.probe[2])
    atoms = F.atoms_of(premises + [task.probe])
    models = F.models(premises, atoms)
    counter = [w for w in models if not w[probe[0]]]
    assert all(w["bat:narrow"] and w["bat:wet"] for w in counter), "the last caption names the dropped alternative"
    exact = base.run("entailment", "EXACT", task, {}).answer
    member = base.run("entailment", "ETR-default", task, {"rendering": "R1"}).answer
    print(f"  ETR states after statement 1: {[state_text(s) for s in u1.after]}; kept by statement 2: "
          f"{[state_text(s) for s in u2.kept]}; final {[state_text(s) for s in p.final]}; ETR-default {member}, "
          f"EXACT {exact}; {len(models)} models, {len(counter)} with the sock not blue")
    title = "ETR: dropping alternatives (erotetic theory)"
    sub = TASK_ETR
    badge = "CANDIDATE: NOT YET TESTED"
    statements = [ln for ln in item["prompt"].splitlines() if ln[:2] in ("1.", "2.")]
    question = "Does it follow that the sock is blue?"
    LX0, LX1, RX0, RX1 = 20, 356, 364, W_PX - 20
    frames, durs = [], []

    def boxes(fr, states, x0, x1, y_top, heading, struck=(), probe_mark=False, shares=None):
        fr.text(x0, y_top + 25, heading, size=9.5, weight="bold", color=INK2, max_w=x1 - x0)
        for j, s in enumerate(states):
            yy = y_top - 38 * j
            dead = s in struck
            fr.ax.add_patch(FancyBboxPatch((x0, yy - 13), x1 - x0, 28, boxstyle="round,pad=0,rounding_size=5",
                                           fc=WASH if dead else "white", ec=MUTED if dead else INK, lw=1.3, zorder=2))
            mark = None
            if dead:
                mark = fr.text(x1 - 8, yy, "dropped", size=8.5, color=CRITICAL, weight="bold", ha="right",
                               va="center")
            elif shares is not None:
                common = sorted(s & shares, key=lambda lit: ATOM_ORDER.index(lit[0]))
                assert len(common) == u2.overlap[s], "the shared literals are the answer step's overlap"
                mark = fr.text(x1 - 8, yy, ("shares '" + ", ".join(lit_text(*lit) for lit in common) + "'") if common
                               else "shares nothing", size=8.5, color=INK, weight="bold" if common else "normal",
                               ha="right", va="center")
            elif probe_mark:
                has = probe in s
                mark = fr.text(x1 - 8, yy, "sock blue ✓" if has else "colour open ?", size=8.5,
                               color=INK if has else CRITICAL, weight="bold", ha="right", va="center")
            room = x1 - x0 - 20 - (fr.width(mark) + 6 if mark else 0)
            t = fr.text(x0 + 10, yy, state_text(s), size=10, color=MUTED if dead else INK, va="center", max_w=room,
                        min_size=9)
            if dead:
                fr.ax.plot([x0 + 8, x0 + 12 + fr.width(t)], [yy, yy], color=INK2, lw=1.4, zorder=4)

    def verdict(fr, x, s, mark, mark_colour):
        t = fr.text(x, 140, s, size=12, weight="bold")
        fr.after(t, mark, gap=10, size=11, weight="bold", color=mark_colour)

    def frame(stage, cap, notes=()):
        fr = Frame()
        fr.header(title, sub, badge)
        panel(fr, 24, 380, W_PX - 24, 460)
        for j, ln in enumerate(statements):
            hot = (stage == 1 and j == 0) or (stage in (2, 3, 4) and j == 1)
            fr.text(36, 438 - 20 * j, ln, size=10, weight="bold" if hot else "normal", max_w=W_PX - 72)
        fr.text(36, 394, "Question: " + question, size=10, weight="bold" if stage >= 5 else "normal")
        if stage == 1:
            boxes(fr, u1.after, LX0, LX1, 326, "After statement 1: two alternatives")
        elif stage == 2:
            boxes(fr, u2.before, LX0, LX1, 326, "Statement 2: sock full, or vase wide",
                  shares=frozenset().union(*u2.incoming))
        elif stage >= 3:
            boxes(fr, u2.before, LX0, LX1, 326, "ETR keeps the alternative that matches", struck=u2.dropped)
        if stage >= 4:
            boxes(fr, p.final, LX0, LX1, 222, "... then joins each alternative of statement 2", probe_mark=stage >= 5)
        if stage >= 5:
            verdict(fr, LX0, "ETR answers YES", "✗ wrong", CRITICAL)
        if stage >= 6:
            boxes(fr, alls, RX0, RX1, 326, "All the alternatives (nothing dropped)", probe_mark=True)
            verdict(fr, RX0, "It does not follow: NO", "✓ correct", INK)
        if stage >= 7:
            w = counter[-1]
            words = [lit_text(a, w[a]) for a in ATOM_ORDER]
            fr.text(RX0, 116, "A counterexample: " + ", ".join(words[:3]) + ",", size=8.5, color=INK2,
                    max_w=RX1 - RX0)
            fr.text(RX0, 101, ", ".join(words[3:]) + ": both statements hold", size=8.5, color=INK2, max_w=RX1 - RX0)
        fr.caption(cap, list(notes))
        return fr.image()

    frames.append(frame(0, "ETR reads the statements one at a time, keeping the alternatives they leave open"))
    durs.append(INTRO_MS)
    frames.append(frame(1, "Statement 1 leaves a question open, with two alternatives"))
    durs.append(STEP_MS)
    frames.append(frame(2, "Statement 2 mentions 'sock full', which only the second alternative contains"))
    durs.append(READ_MS)
    frames.append(frame(3, "ETR treats the question as answered: it keeps that one and drops the other"))
    durs.append(READ_MS)
    frames.append(frame(4, "Then it joins statement 2's alternatives to the one it kept: two cases"))
    durs.append(READ_MS)
    frames.append(frame(5, "The sock is blue in both cases, so ETR answers YES; the correct answer is NO"))
    durs.append(READ_MS)
    frames.append(frame(6, "With nothing dropped, two of the four cases leave the sock's colour open"))
    durs.append(READ_MS)
    frames.append(frame(7, "Dropped too early: whenever the sock is not blue, the bat is narrow and wet",
                        notes=["A candidate (family B4e): not yet tested in reasoning models, which barely erred on "
                               "the B4/C4 items",
                               "(paper draft, Table 14a). On A/H E5 entailment, ETR-only wrong answers came only with "
                               "thinking off."]))
    durs.append(FINAL_MS)
    return frames, durs


# --- 6. DSATUR --------------------------------------------------------------------------------------------------------


def dsatur_caption(st: T.DsaturStep) -> str:
    v, s, d, c = st.vertex, st.saturation[st.vertex], st.uncoloured_degree[st.vertex], st.colour
    if len(st.saturation) == 1:
        used = sorted(set(st.neighbour_colours.values()))
        return f"{v} is the last uncoloured vertex; its neighbours use {and_list(used)}, so it takes {c}"
    if st.decided_by == "saturation":
        return f"{v} has the most distinct colours around it ({s}), so it goes next and takes {c}"
    if st.decided_by == "uncoloured neighbours":
        return f"{v} ties at {s} and has the most uncoloured neighbours ({d}): it goes next, takes {c}"
    return f"{v} ties at {s}, and at {d} uncoloured neighbours; listed first, it goes next: takes {c}"


def gif_dsatur():
    task, g = colouring_graph()
    steps = T.dsatur_steps(g)
    used = len(set(steps[-1].colouring.values()))
    visit = [s.vertex for s in steps]
    print(f"  DSATUR visits {visit} and uses {used} colours")
    title = "DSATUR: the most constrained vertex next"
    sub = TASK_FEWEST
    badge = "CONTRAST: TEXTBOOK"
    frames, durs = [], []

    def frame(t, cap, notes=(), final=False):
        """Step t's choice: the saturations it was made on (boxed; the chosen vertex's box in bold), and its result."""
        fr = Frame()
        fr.header(title, sub, badge)
        badges = not final
        col = steps[t - 1].colouring if t else {}
        cur = steps[t - 1].vertex if t and not final else None
        sat = steps[t - 1].saturation if t else steps[0].saturation
        bold = [(cur, u) for u in steps[t - 1].neighbour_colours] if cur else ()
        box, r = GRAPH_BOXES["dsatur"]
        gv = GraphView(g, box, r=r, tag_box=(8.0, 8.0))  # the tags are boxed one-digit saturations
        gv.draw(fr, col, bold=bold, rings={cur: "current"} if cur else None)
        if badges:
            for v, s in sat.items():
                gv.tag(fr, v, str(s), color=INK, box=True, size=8.5, weight="bold" if v == cur else "normal",
                       edge=INK if v == cur else MUTED)
        order_strip(fr, visit[:t] + [""] * (len(steps) - t), col, cur, y=122, label="Visiting order:")
        if badges:
            fr.text(W_PX - 24, 152, "boxed: how many distinct colours a vertex's neighbours had when the step was "
                                    "taken (saturation)", size=8, color=INK2, ha="right")
        fr.caption(cap, list(notes))
        return fr.image()

    frames.append(frame(0, "Each step colours the uncoloured vertex whose neighbours use the most distinct colours"))
    durs.append(INTRO_MS)
    for t, st in enumerate(steps, start=1):
        frames.append(frame(t, dsatur_caption(st)))
        durs.append(STEP_MS)
    frames.append(frame(len(steps), f"DSATUR used {used} colours, the fewest this graph allows",
                        notes=["A contrast: the models' wrong colourings matched DSATUR's far less often than first "
                               "fit's",
                               "in the listed order (evidence report, section 3)."], final=True))
    durs.append(FINAL_MS)
    return frames, durs


# --- 8. local search: min-conflicts -----------------------------------------------------------------------------------


def gif_local_search():
    _, task3 = T.colouring_tasks()
    g, k = task3.graph, T.K3  # the 3-colour question, as C E5 and I E4 put it
    mc = T.MIN_CONFLICTS
    start, moves = T.min_conflicts_steps(g, k, mc["seed"], mc["k"], mc["init"], mc["pick"])
    final = moves[-1].colouring if moves else start
    solved = not T.conflicting_edges(g, final)  # the member's first run is drawn whatever its outcome
    member = base.run("coloring", "dfb:MIN-CONFLICTS", task3, {**mc, "runs": 100})
    rate = member.trace_features["success_rate"]
    print(f"  MIN-CONFLICTS seed {mc['seed']}: {len(T.conflicting_edges(g, start))} conflicting edges at the start, "
          f"{len(moves)} moves; success rate over 100 runs with these settings {rate}")
    title = "Local search: min-conflicts repair"
    sub = TASK_K3
    badge = "CONTRAST: NO TARGETED TEST YET"
    frames, durs = [], []
    PX = PX_LOCAL

    def frame(col, rings, conflicts, cap, notes=(), mv=None, after=False):
        fr = Frame()
        fr.header(title, sub, badge)
        box, r = GRAPH_BOXES["local_search"]
        gv = GraphView(g, box, r=r, name_size=8)
        gv.draw(fr, col, conflicts=conflicts, rings=rings)
        panel(fr, PX, NOTES_ROOM, W_PX - 24, 450)
        fr.text(PX + 12, 428, "Conflicting edges", size=10, weight="bold")
        num = fr.text(PX + 12, 392, str(len(conflicts)), size=24, weight="bold")
        lx = PX + 12 + fr.width(num) + 14  # the legend starts after the count, however many digits it has
        fr.ax.plot([lx, lx + 34], [401, 401], color=CRITICAL, lw=3, ls=(0, (4, 2.5)))
        fr.text(lx + 40, 397, "= a conflict", size=8.5, color=INK2)
        if mv is not None:
            fr.text(PX + 12, 350, f"{mv.vertex}'s neighbours holding each colour:", size=8.5, color=INK2,
                    max_w=W_PX - 24 - PX - 20)
            low = min(mv.clashes.values())
            for c in range(1, k + 1):
                y = 322 - 30 * (c - 1)
                chip(fr, PX + 26, y, 10, c, size=8.5)
                t = fr.text(PX + 46, y, plural(mv.clashes[c], "neighbour"), size=9.5, va="center",
                            weight="bold" if mv.clashes[c] == low else "normal")
                if after and c == mv.new:
                    fr.after(t, "← new" if mv.new != mv.old else "← kept", gap=8, size=9, va="center", weight="bold")
        fr.caption(cap, list(notes))
        return fr.image()

    c0 = T.conflicting_edges(g, start)
    frames.append(frame(start, {v: "candidate" for e in c0 for v in e}, c0,
                        f"Start from a full colouring with random colours: {len(c0)} edges join equal colours"))
    durs.append(INTRO_MS)
    col = start
    for i, mv in enumerate(moves, start=1):
        rings = {v: "candidate" for v in mv.candidates}
        rings[mv.vertex] = "current"
        frames.append(frame(col, rings, mv.conflicts,
                            f"Move {i}: pick a vertex on a conflicting edge, at random: {mv.vertex}", mv=mv))
        durs.append(STEP_MS)
        left = T.conflicting_edges(g, mv.colouring)
        low = min(mv.clashes.values())
        tied = [c for c in range(1, k + 1) if mv.clashes[c] == low]
        if mv.new == mv.old:
            how = f"{mv.vertex} keeps {mv.old}: no colour is held by fewer neighbours"
        elif len(tied) == 1:
            how = f"{mv.vertex} takes {mv.new}, the colour the fewest neighbours hold ({low})"
        else:
            how = f"{mv.vertex} takes {mv.new}: colours {and_list(tied)} tie at {low} neighbours, the lowest wins"
        frames.append(frame(mv.colouring, {**{v: "candidate" for e in left for v in e}, mv.vertex: "current"}, left,
                            f"{how}; {plural(len(left), 'conflicting edge') if left else 'no conflicting edge'} left",
                            mv=mv, after=True))
        durs.append(STEP_MS)
        col = mv.colouring
    left = T.conflicting_edges(g, final)
    if solved:
        end_cap = f"No conflicts after {len(moves)} moves: a valid 3-colouring"
    else:
        end_cap = f"Ran out of moves after {len(moves)}: {plural(len(left), 'conflicting edge')} left, so this run fails"
    frames.append(frame(final, {v: "candidate" for e in left for v in e} or None, left, end_cap,
                        notes=[f"With these settings the member reaches a valid colouring in {round(rate * 100)} of "
                               "100 runs on this graph; it never",
                               "backtracks and cannot prove impossibility. Family F: no targeted test yet (paper "
                               "draft, Table 14a)."]))
    durs.append(FINAL_MS)
    return frames, durs


# --- main -------------------------------------------------------------------------------------------------------------

GIFS = {
    "first_fit_listed": gif_first_fit,
    "first_fit_answer_order": gif_answer_order,
    "greedy_packing": gif_greedy_packing,
    "giving_up": gif_giving_up,
    "etr_dropping": gif_etr,
    "dsatur": gif_dsatur,
    "backtracking": gif_backtracking,
    "local_search": gif_local_search,
}
SIZE_CAP = 1_500_000  # bytes


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", nargs="*", choices=sorted(GIFS), help="build only these")
    ap.add_argument("--frames", type=Path, help="also write every frame as PNG into this directory")
    args = ap.parse_args()
    for name in args.only or GIFS:
        print(f"{name}:")
        frames, durs = GIFS[name]()
        path = HERE / f"{name}.gif"
        write_gif(path, frames, durs)
        size = path.stat().st_size
        print(f"  wrote {path.relative_to(HERE.parents[1])}: {len(frames)} frames, {sum(durs) / 1000:.0f} s, "
              f"{size / 1e6:.2f} MB")
        if size > SIZE_CAP:
            raise SystemExit(f"{path.name} is over the {SIZE_CAP / 1e6} MB cap")
        if args.frames:
            d = args.frames / name
            d.mkdir(parents=True, exist_ok=True)
            for old in d.glob("*.png"):
                old.unlink()
            for i, f in enumerate(frames):
                f.save(d / f"{i:02d}.png")


if __name__ == "__main__":
    main()
