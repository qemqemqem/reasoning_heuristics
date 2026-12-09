"""docs/animations: every animation's step tracer (tracers.py) ends on the answer its zoo member gives on the same
committed instance, and every committed GIF animates within the size cap.

The GIF checks read the files directly (no Pillow), so they run in CI's plain `.[dev]` install; only the last test,
which draws one animation, needs matplotlib and Pillow (pip install -e '.[theory]').
"""

import sys
from pathlib import Path

import networkx as nx
import pytest

REPO = Path(__file__).resolve().parent.parent
ANIM = REPO / "docs" / "animations"
sys.path.insert(0, str(ANIM))

import tracers as T  # noqa: E402

from reasoning_heuristics.heuristics import base  # noqa: E402
from reasoning_heuristics.heuristics import etr as E  # noqa: E402
from reasoning_heuristics.heuristics.answers import colouring_key  # noqa: E402
from reasoning_heuristics.heuristics.knapsack import sorted_items  # noqa: E402
from reasoning_heuristics.problems.coloring import graph as G  # noqa: E402
from reasoning_heuristics.problems.entailment import formula as F  # noqa: E402

GIFS = ["first_fit_listed", "first_fit_answer_order", "greedy_packing", "giving_up", "etr_dropping", "dsatur",
        "backtracking", "local_search"]
SIZE_CAP = 1_500_000  # bytes


@pytest.fixture(scope="module")
def colouring():
    task, task3 = T.colouring_tasks()
    return task, task3, task.graph


# --- the tracers against the members ----------------------------------------------------------------------------------


def test_the_graph_is_a_c_eval_graph_not_a_map(colouring):
    """A C E2 item's graph with C E2's question; 3-colourable and, like every C eval graph, not planar (on planar graphs,
    maps, four colours always suffice)."""
    task, task3, g = colouring
    assert T.COLOURING_ITEM[1].startswith("C-E2-") and task.k is None and task3.k == T.K3 == 3
    assert G.chromatic_number(g) == 3
    gx = nx.Graph()
    gx.add_nodes_from(g.vertices)
    gx.add_edges_from(g.edges)
    assert not nx.check_planarity(gx)[0]


def test_first_fit_in_the_listed_order(colouring):
    task, task3, g = colouring
    steps = T.first_fit_steps(g, list(g.vertices))
    member = base.run("coloring", "FF", task, {"order": "LIST"})
    assert steps[-1].colouring == member.answer == T.load_item(T.COLOURING_ITEM)["predictions"]["FF-LIST"]["answer"]
    assert [s.vertex for s in steps] == member.trace_features["commit_order"]
    # what the animation shows: one colour more than the graph needs
    chi = G.chromatic_number(g)
    assert len(set(member.answer.values())) == chi + 1
    # with only colours 1-3, first fit gets stuck exactly where it first needs a 4th colour
    first_extra = next(s.vertex for s in steps if s.colour == chi + 1)
    ff3 = base.run("coloring", "FF", task3, {"order": "LIST", "k": T.K3, "mode": "ABORT"})
    assert ff3.answer == "IMPOSSIBLE" and ff3.trace_features["stuck_vertex"] == first_extra


def test_first_fit_in_dsatur_order_gives_dsatur(colouring):
    task, task3, g = colouring
    ds = base.run("coloring", "DSATUR", task, {})
    order = ds.trace_features["commit_order"]
    steps = T.first_fit_steps(g, order)
    explicit = base.run("coloring", "FF", task, {"order": "EXPLICIT", "sequence": order})
    assert steps[-1].colouring == explicit.answer == ds.answer
    # a GAP graph in C E7's terms: DSATUR is optimal, first fit in the listed order is not
    chi = G.chromatic_number(g)
    assert len(set(ds.answer.values())) == chi
    assert len(set(T.first_fit_steps(g, list(g.vertices))[-1].colouring.values())) == chi + 1


def test_dsatur(colouring):
    task, task3, g = colouring
    steps = T.dsatur_steps(g)
    member = base.run("coloring", "DSATUR", task, {})
    assert steps[-1].colouring == member.answer
    assert [s.vertex for s in steps] == member.trace_features["commit_order"]


def test_ratio_skip():
    task = T.item_task(T.KNAPSACK_ITEM)
    k = task.knapsack
    steps = T.ratio_skip_steps(k)
    greedy = sorted(steps[-1].chosen)
    assert greedy == base.run("knapsack", "RATIO-SKIP", task, {}).answer
    assert T.ratio_order(k) == sorted_items(k, "RATIO")
    assert T.load_item(T.KNAPSACK_ITEM)["predictions"]["C1 RATIO-SKIP"]["answer"] == greedy
    # the final frame: the best packing is EXACT's, and greedy's is the runner-up
    exact = base.run("knapsack", "EXACT", task, {})
    packings = T.packings_by_value(k)
    assert packings[0][0] == exact.trace_features["optimum"] and sorted(packings[0][2]) == exact.answer
    assert sorted(packings[1][2]) == greedy
    for other in ("VALUE", "LARGEST-FIT", "DIFF"):  # "they pack it too"
        assert base.run("knapsack", other, task, {}).answer == greedy


def test_giving_up(colouring):
    task, task3, g = colouring
    run = T.search_steps(g, T.K3, list(g.vertices), T.SEARCH_BUDGET)
    member = base.run("coloring", "SEARCH", task3, {"order": "LIST", "b": T.SEARCH_BUDGET, "default": "IMPOSSIBLE"})
    assert run.answer == member.answer == "IMPOSSIBLE" and member.trace_features["exhausted"]
    assert run.counts == {key: member.trace_features[key] for key in run.counts}
    assert run.counts["conflicts"] >= 2  # it backtracks before the budget runs out
    assert base.run("coloring", "EXACT", task3, {}).answer == "POSSIBLE"  # on a 3-colourable graph
    # the budget is the one the I E1-I E4 items list for this member, not one picked for the animation
    path, item_id, key = T.BUDGET_SOURCE
    listed = T.load_item((path, item_id))["predictions"][key]
    assert listed["member"] == "SEARCH" and listed["params"] == {"b": T.SEARCH_BUDGET, "order": "LIST"}
    assert base.run("coloring", "SEARCH", task3, listed["params"]).answer == "IMPOSSIBLE"


def test_backtracking(colouring):
    task, task3, g = colouring
    run = T.search_steps(g, T.K3, list(g.vertices), None)
    member = base.run("coloring", "SEARCH", task3, {"order": "LIST"})
    assert run.outcome == "found" and run.answer == member.answer
    assert run.counts == {key: member.trace_features[key] for key in run.counts}
    assert not G.conflicts(g, run.colouring) and set(run.colouring.values()) <= {1, 2, 3}
    assert T.load_item(T.COLOURING_ITEM)["predictions"]["DPLL-LIST (D)"]["answer"] == member.answer
    assert run.counts["conflicts"] >= 2  # it revises at least twice
    # the give-up animation's budget runs out before this colouring is reached
    assert run.counts["nodes"] > T.SEARCH_BUDGET


def test_min_conflicts(colouring):
    task, task3, g = colouring
    mc = T.MIN_CONFLICTS
    start, moves = T.min_conflicts_steps(g, T.K3, mc["seed"], mc["k"], mc["init"], mc["pick"])
    final = moves[-1].colouring if moves else start
    solved = not T.conflicting_edges(g, final)
    # the drawn run is the member's first run with these settings, whatever its outcome
    one = base.run("coloring", "dfb:MIN-CONFLICTS", task3, {**mc, "runs": 1})
    assert one.trace_features["success_rate"] == (1.0 if solved else 0.0)
    if solved:
        assert [key for key in one.distribution if key != "_other"] == [colouring_key(final)]
        many = base.run("coloring", "dfb:MIN-CONFLICTS", task3, {**mc, "runs": 100})
        assert colouring_key(final) in many.distribution
    assert T.conflicting_edges(g, start)  # it starts from a colouring with conflicts


def pyetr_states(view, task) -> set:
    """A PyETR view's stage as a set of states, each a frozenset of (atom, polarity) over the item's atoms."""
    names = E._atom_names(task)

    def key(a):
        return f"{a.predicate.name}({','.join(str(t) for t in a.terms)})"

    return {frozenset((names[key(a)], bool(a.predicate.verifier)) for a in state) for state in view.stage}


def test_etr():
    from pyetr import View

    task = T.item_task(T.ETR_ITEM)
    premises = list(task.premises)
    passes = T.etr_steps(premises, task.probe)
    assert passes[-1].verdict == base.run("entailment", "ETR-default", task, {"rendering": "R1"}).answer == "YES"
    assert base.run("entailment", "EXACT", task, {}).answer == "NO"  # an instance where ETR's answer is wrong
    # state for state, the tracer holds the alternatives PyETR holds after each statement
    view = View.get_verum()
    for i, (v, update) in enumerate(zip(E.views(task, "R1"), passes[0].updates)):
        view = view.update(v.depose() if i == 0 else v)
        assert pyetr_states(view, task) == set(update.after)
    assert passes[0].updates[1].dropped  # a relevant alternative is dropped
    # the contrast: with nothing dropped, the probe is in every alternative exactly when it follows
    probe = (task.probe[1], task.probe[2])
    follows = F.entails(premises, task.probe)
    assert follows is False and all(probe in s for s in T.all_alternatives(premises)) == follows


# --- the committed GIFs -----------------------------------------------------------------------------------------------


def gif_info(path: Path) -> tuple[int, list[int], int | None]:
    """(frames, delays in ms, loop count) of a GIF, from its blocks."""
    b = path.read_bytes()
    assert b[:6] in (b"GIF87a", b"GIF89a"), path
    pos = 13 + (3 * 2 ** ((b[10] & 7) + 1) if b[10] & 0x80 else 0)
    frames, delays, loop = 0, [], None

    def skip_sub_blocks(p):
        while b[p]:
            p += b[p] + 1
        return p + 1

    while b[pos] != 0x3B:
        if b[pos] == 0x21:  # extension
            label, pos = b[pos + 1], pos + 2
            if label == 0xF9:  # graphic control: the delay, in hundredths of a second
                delays.append(int.from_bytes(b[pos + 2:pos + 4], "little") * 10)
            elif label == 0xFF and b[pos + 1:pos + 12] == b"NETSCAPE2.0":
                loop = int.from_bytes(b[pos + 14:pos + 16], "little")
            pos = skip_sub_blocks(pos)
        elif b[pos] == 0x2C:  # an image
            frames += 1
            flags = b[pos + 9]
            pos += 10 + (3 * 2 ** ((flags & 7) + 1) if flags & 0x80 else 0) + 1
            pos = skip_sub_blocks(pos)
        else:
            raise ValueError(f"{path.name}: unexpected block {b[pos]:#x} at byte {pos}")
    return frames, delays, loop


@pytest.mark.parametrize("name", GIFS)
def test_gif_animates_within_the_cap(name):
    path = ANIM / f"{name}.gif"
    assert path.stat().st_size <= SIZE_CAP
    frames, delays, loop = gif_info(path)
    assert frames > 1 and len(delays) == frames
    assert loop == 0  # loops forever
    assert delays[-1] == 3000 and all(1000 <= d <= 3000 for d in delays)


def test_gallery_shows_every_gif():
    gallery = (ANIM / "index.html").read_text(encoding="utf-8")
    for name in GIFS:
        assert f'src="{name}.gif"' in gallery, name
    assert 'href="animations/"' in (REPO / "docs" / "index.html").read_text(encoding="utf-8")


def test_make_gifs_draws_an_animation():
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    import make_gifs

    frames, durations = make_gifs.gif_greedy_packing()
    assert len(frames) == len(durations) > 1 and frames[0].size == (make_gifs.W_PX, make_gifs.H_PX)


def test_layout_keeps_vertices_clear_of_edges():
    """Every box a colouring animation draws the graph in: no vertex within r + 4 px of an edge it does not touch, and
    vertices well apart (GraphView raises otherwise)."""
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    import make_gifs

    task, _ = T.colouring_tasks()
    for box, r in make_gifs.GRAPH_BOXES.values():
        make_gifs.GraphView(task.graph, box, r=r)
