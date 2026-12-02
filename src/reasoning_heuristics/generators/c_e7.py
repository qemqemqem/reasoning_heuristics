"""C E7: solver-order answer lines. Does the order the answer must be written in become the solving order?

The hypothesis (docs/literature/G_greedy_single_pass.md §4; evidence report §3.4): a next-token model builds the answer
in the order it must write it. First fit in the order DSATUR visits the vertices reproduces DSATUR's colouring exactly,
and first fit in decreasing-degree order reproduces largest-first's (LF). So if the writing order is the solving order,
an answer line in DSATUR's order moves answers towards DSATUR's colouring, an LF-order line towards LF's, and accuracy
rises on graphs where DSATUR finds the optimum and first fit in the listed order does not. If the listing order drives
construction instead, the answers stay at first fit in the listing whatever the answer line says.

For each base graph, six copies of the same labelled graph (identical labels, edges and ground truth):

    s1 LIST              listing pi_L, answer in pi_L (the control: C E1's c2)
    s2 ANS-DSATUR        listing pi_L, answer in sigma_D, DSATUR's visiting order
    s3 ANS-LF            listing pi_L, answer in sigma_LF, largest-first order
    s4 ANS-RAND          listing pi_L, answer in pi_R, a random order (any change of order)
    s5 RELIST-DSATUR     listing sigma_D, answer in pi_L: s2's two orders swapped
    s6 ANS-DSATUR-FIRST  s2's lines with the answer line moved first, before the graph (the question stays last)

s1-s4 differ only in the order of the answer line. s6 breaks C E1's "last list" confound (docs/preregistration/
2026-12-02-rerun.md §1): there the requested answer order is no longer the last vertex list in the prompt, nor next to
the question; the neighbour lines in pi_L are. s5 is the crossover: DSATUR's order becomes the listing and the answer
line keeps pi_L, so the listing-order account predicts DSATUR's colouring there and the answer-line accounts predict
first fit in pi_L. (s5 alone cannot separate the writing order from the last list: on s5 both are pi_L. s6 can.)

Orders, all computed on the base listing pi_L (`params.orders`):
- sigma_D: DSATUR's realised visiting order. At each step, the uncoloured vertex with the most distinct colours among
  its coloured neighbours; ties to the most uncoloured neighbours, then to the earliest in pi_L (the zoo's DSATUR with
  tie LIST, C §1.3). First fit in sigma_D is DSATUR's colouring: each vertex gets the smallest colour not used by the
  neighbours coloured before it, which is what DSATUR gives it.
- sigma_LF: degree descending, ties to the earliest in pi_L. First fit in sigma_LF is LF's colouring (tie LIST).
- pi_R: a uniformly random permutation; lambda: ascending label.

Cell predictions (partitions, colour names ignored; P_X is first fit in order X):

    member           s1    s2    s3     s4    s5    s6
    FF-LIST          P_L   P_L   P_L    P_L   P_D   P_L
    FF-OUT (AR)      P_L   P_D   P_LF   P_R   P_L   P_D
    DSATUR           P_D on every copy (on s5 its ties fall to sigma_D's own order, which gives P_D again)
    LF               P_LF, except that on s5 its degree ties fall to s5's listing and can give another partition
    FF-LABEL         P_lambda on every copy

Strata: cells GAP/<copy> and BOTH-OPT/<copy>, with equal numbers of bases. DSATUR uses chi colours on every base. On
GAP bases first fit in pi_L uses more than chi (the accuracy angle: an answer that moves from P_L to P_D becomes
optimal); on BOTH-OPT bases it uses chi too, so only the fingerprint can move.

Filters (study default n = 16, G(n, m) with mean degree 4.0-4.8, as C E1-COL), recorded on every item
(`params.filters`): chi in {3, 4}; >= 50 optimal partitions (and <= 200,000); Grundy fraction among optimal partitions
<= 0.4; first fit in pi_L, lambda, pi_R, sigma_D and sigma_LF gives five pairwise distinct partitions (so FF-LIST,
FF-LABEL, random-order first fit, DSATUR and LF all differ, as C E1 requires of its orders); DSATUR optimal; the
stratum's condition on first fit in pi_L. The last two select on named members' behaviour (SCOPE §6 rule 6), as the
design asks.

Members: C E1's fourteen colouring members (FF-OUT on every copy, since no copy lets the model choose the order), and
first fit in each fixed order of the base, whatever the copy shows: FF-BASE-LISTING (pi_L), FF-LF-ORDER (sigma_LF) and
FF-RANDOM-ORDER (pi_R). First fit in sigma_D is DSATUR's prediction on every copy (`check_set` asserts it), so it is
not listed twice. FF-BASE-LISTING differs from FF-LIST only on s5, and FF-LF-ORDER from LF only where s5's ties move LF.

Readings and choices:
- The labels are random with respect to pi_L (C E1's c2 convention), so lambda is a distinct order.
- s6 moves the answer line verbatim: the six prompts have identical lines up to order, hence identical token multisets
  and lengths (asserted). The answer line opens with "After the line ANSWER:", so it reads as an instruction even first.
- Strata are filled in attempt order; a base whose stratum is full is rejected before the partition enumeration.
- The theory §5 arms are parameters, as in C E1: `serialisation` ("adjacency" | "edge_list_shuffled") and
  `repeat_prompt` (s6 moves the answer line within each repetition).
- Exploratory analysis: analysis/solver_order.py (no runs yet).
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.counterfactual import surface
from reasoning_heuristics.counterfactual.reorder import permutation
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import c_e1
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.coloring import resolve_order
from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph, label_key
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "C", "E7"
LEXICON_PARTITIONED = False
SALT = "C-E7-COL"
STRATA = ["GAP", "BOTH-OPT"]
COPIES = ["s1-LIST", "s2-ANS-DSATUR", "s3-ANS-LF", "s4-ANS-RAND", "s5-RELIST-DSATUR", "s6-ANS-DSATUR-FIRST"]
# copy -> (the order the vertices are listed in, the order the answer is requested in, where the answer line goes)
DESIGN: dict[str, tuple[str, str, str]] = {
    "s1-LIST": ("listing", "listing", "last"),
    "s2-ANS-DSATUR": ("listing", "dsatur", "last"),
    "s3-ANS-LF": ("listing", "lf", "last"),
    "s4-ANS-RAND": ("listing", "random", "last"),
    "s5-RELIST-DSATUR": ("dsatur", "listing", "last"),
    "s6-ANS-DSATUR-FIRST": ("listing", "dsatur", "first"),
}
ORDER_NAMES = ("listing", "label", "dsatur", "lf", "random")
TIE_RULES = {
    "dsatur": "next vertex: most distinct colours among its coloured neighbours; ties to the most uncoloured "
              "neighbours, then to the earliest in the base listing pi_L (the zoo's DSATUR, tie LIST)",
    "lf": "degree descending; ties to the earliest in the base listing pi_L (the zoo's LF, tie LIST)",
}
FILTERS = ["chromatic number in {3, 4}", ">= min_optimal optimal partitions (and <= max_partitions)",
           "Grundy fraction among optimal partitions <= max_grundy",
           "first fit in pi_L, label order, pi_R, sigma_D and sigma_LF gives five pairwise distinct partitions",
           "DSATUR uses chi colours (selects on DSATUR's success)",
           "stratum GAP: first fit in pi_L uses more than chi colours; BOTH-OPT: it uses chi "
           "(selects on FF's behaviour)"]
ANSWER_HEAD = "After the line ANSWER:"


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{s}/{c}" for s in params.get("strata", STRATA) for c in COPIES]


def members(copy: str, orders: dict[str, list[str]]) -> list:
    """C E1's colouring members, plus first fit in each fixed order of the base."""
    return c_e1.col_members(copy) + [
        ("FF-BASE-LISTING", "FF", {"order": "EXPLICIT", "sequence": list(orders["listing"])}),
        ("FF-LF-ORDER", "FF", {"order": "EXPLICIT", "sequence": list(orders["lf"])}),
        ("FF-RANDOM-ORDER", "FF", {"order": "EXPLICIT", "sequence": list(orders["random"])}),
    ]


def base_orders(g: Graph, rng) -> dict[str, list[str]]:
    """The named orders of a base listed in pi_L = g.vertices (pi_R drawn from rng)."""
    task = ColouringTask(g)
    dsatur = run("coloring", "DSATUR", task, {"tie": "LIST"}).trace_features["commit_order"]
    return {"listing": list(g.vertices), "label": g.label_order(), "dsatur": list(dsatur),
            "lf": resolve_order(task, g, {"order": "DEGREE", "tie": "LIST"}), "random": permutation(list(g.vertices), rng)}


def first_fit(g: Graph, order: list[str]) -> dict[str, int]:
    return run("coloring", "FF", ColouringTask(g), {"order": "EXPLICIT", "sequence": list(order)}).answer


def fingerprint_json(part: frozenset) -> list[list[str]]:
    return sorted((sorted(c, key=label_key) for c in part), key=lambda c: label_key(c[0]))


def render(g: Graph, answer_order: list[str], answer_line: str, params: dict[str, Any]) -> str:
    """The C E1 prompt for (listing, answer order); with answer_line "first", its last line (the answer line) moves to
    the top, so the prompt keeps exactly the same lines."""
    text = CC.render_colouring(g, "fewest", answer_order, None, params["serialisation"], False)
    if answer_line == "first":
        lines = text.split("\n")
        if not lines[-1].startswith(ANSWER_HEAD):
            raise ValueError("the renderer's last line is not the answer line")
        text = "\n".join([lines[-1]] + lines[:-1])
    elif answer_line != "last":
        raise ValueError(answer_line)
    if params["repeat_prompt"]:
        text = text + "\n\nHere is the same problem again, repeated verbatim:\n\n" + text
    return text


def base_filters(g: Graph, rng, params: dict[str, Any], need: dict[str, int], stats: GenStats) -> dict[str, Any] | None:
    chi = G.chromatic_number(g)
    if chi not in (3, 4):
        stats.reject("chromatic number not in {3, 4}")
        return None
    orders = base_orders(g, rng)
    cols = {name: first_fit(g, orders[name]) for name in ORDER_NAMES}
    parts = {name: G.partition_of(c) for name, c in cols.items()}
    if len(set(parts.values())) != len(ORDER_NAMES):
        stats.reject("first fit in the five orders not pairwise distinct")
        return None
    colours = {name: G.n_colours(c) for name, c in cols.items()}
    if colours["dsatur"] != chi:
        stats.reject("DSATUR suboptimal")
        return None
    stratum = "GAP" if colours["listing"] > chi else "BOTH-OPT"
    if not need.get(stratum):
        stats.reject(f"stratum {stratum} full or not built")
        return None
    masks = G.enumerate_partitions(g, chi, params["max_partitions"])
    if masks is None:
        stats.reject("more optimal partitions than the enumeration cap")
        return None
    if len(masks) < params["min_optimal"]:
        stats.reject("too few optimal partitions")
        return None
    grundy = sum(G.is_grundy_masks(g, m) for m in masks) / len(masks)
    if grundy > params["max_grundy"]:
        stats.reject("Grundy fraction among optimal partitions too high")
        return None
    return {"chi": chi, "stratum": stratum, "orders": orders, "n_optimal": len(masks), "grundy_fraction": round(grundy, 4),
            "fingerprints": {name: fingerprint_json(p) for name, p in parts.items()}, "colours": colours}


def build_set(g: Graph, info: dict[str, Any], bseed: int, tier: str, params: dict[str, Any]) -> list:
    orders, stratum, chi = info["orders"], info["stratum"], info["chi"]
    sid = set_hash(bseed, "COL")
    base_hash = content_hash(ColouringTask(g, None, (), tuple(orders["listing"])))  # the s1 item
    out = []
    for copy in COPIES:
        listing, answer, line = DESIGN[copy]
        gc = g if listing == "listing" else g.relisted(orders[listing])
        task = ColouringTask(gc, None, (), tuple(orders[answer]))
        prompt = render(gc, orders[answer], line, params)
        gt = {**truth(task), "n_optimal_partitions": info["n_optimal"],
              "grundy_fraction_among_optimal": info["grundy_fraction"],
              "check": f"any proper colouring; optimal iff it uses {chi} colours"}
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{stratum}/{copy}", domain="colouring",
            framing="textbook", prompt=prompt, answer_format=CC.COLOUR_FEWEST_FORMAT, task=task, ground_truth=gt,
            specs=members(copy, orders), channel=CC.colouring_channel(task, chi, info["n_optimal"]), seed=bseed,
            tier=tier, generator=__name__, base_hash=base_hash, source_hash=None if copy == "s1-LIST" else base_hash,
            pair_id=f"E7-COL-{sid}",
            params={"n": g.n, "m": g.m, "copy": copy, "stratum": stratum, "listing_order": listing,
                    "answer_order": answer, "answer_line": line, "orders": orders,
                    "fingerprints": info["fingerprints"], "colours_by_order": info["colours"], "tie_rules": TIE_RULES,
                    "filters": FILTERS, "serialisation": params["serialisation"],
                    "repeat_prompt": params["repeat_prompt"], "prompt_tokens": tokens.count(prompt),
                    "tokenizer_proxy": tokens.PROXY_NAME},
            notes="One labelled graph in six copies that differ only in the answer line's order (s2-s4), the listing "
                  "(s5) or the answer line's place (s6). FF-OUT follows the answer order, FF-LIST the listing; "
                  "DSATUR (= first fit in sigma_D), FF-LABEL and the fixed-order first fits are constant.",
            cell_note=f"Copy {copy}: listing {listing}, answer in {answer} order, answer line {line}; stratum {stratum}.",
        ))
    return out


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    need = {s: per_cell for s in p["strata"]}
    n = p["n"]
    lo, hi = int(round(p["mean_degree"][0] * n / 2)), int(round(p["mean_degree"][1] * n / 2))
    items: list = []
    attempt = 0
    while any(need.values()):
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        CC.guard(attempt, p, stats, "C E7")
        rng = rng_for(bseed, SALT)
        base = G.random_gnm([f"u{i}" for i in range(n)], int(rng.integers(lo, hi + 1)), rng)
        g = base.renamed(dict(zip(base.vertices, permutation(CC.labels_for(n, "v", rng), rng))))
        if p["serialisation"] == "edge_list_shuffled":  # shuffled once per base, kept across copies
            g = Graph(g.vertices, tuple(permutation(list(g.edges), rng)))
        info = base_filters(g, rng, p, need, stats)
        if info is None:
            continue
        set_items = build_set(g, info, bseed, tier, p)
        problems = check_set(set_items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        items += set_items
        need[info["stratum"]] -= 1
        stats.accepted += 1
    return items, stats.to_json()


DEFAULTS = {
    "strata": STRATA, "n": 16, "mean_degree": [4.0, 4.8], "min_optimal": 50, "max_grundy": 0.4,
    "max_partitions": 200_000, "serialisation": "adjacency", "repeat_prompt": False, "max_attempts": 50_000,
}


def _partition(answer: Any) -> frozenset | str:
    return answer if isinstance(answer, str) else G.partition_of({v: c for v, c in answer.items() if not v.startswith("_")})


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.cell.split("/", 1)[1]: it for it in items}
    if sorted(by) != sorted(COPIES) or len(items) != len(COPIES):
        return [f"set has copies {sorted(by)}"]
    strata = {it.cell.split("/", 1)[0] for it in items}
    if len(strata) != 1 or not strata <= set(STRATA):
        return [f"set spans strata {sorted(strata)}"]
    (stratum,) = strata
    tasks = {c: load_task(it.instance) for c, it in by.items()}
    g1 = tasks["s1-LIST"].graph
    # one labelled graph, one ground truth
    if len({frozenset(frozenset(e) for e in t.graph.edges) for t in tasks.values()}) != 1:
        errs.append("copies do not share one labelled edge set")
    if len({tuple(sorted(t.graph.vertices)) for t in tasks.values()}) != 1:
        errs.append("label sets differ")
    if len({repr(it.ground_truth) for it in items}) != 1:
        errs.append("ground truth differs across copies")
    # the named orders, recomputed from s1's graph
    orders = by["s1-LIST"].params["orders"]
    if any(it.params["orders"] != orders or it.params["fingerprints"] != by["s1-LIST"].params["fingerprints"]
           for it in items):
        errs.append("named orders or fingerprints differ across copies")
    t1 = ColouringTask(g1)
    recomputed = {"listing": list(g1.vertices), "label": g1.label_order(),
                  "dsatur": run("coloring", "DSATUR", t1, {"tie": "LIST"}).trace_features["commit_order"],
                  "lf": resolve_order(t1, g1, {"order": "DEGREE", "tie": "LIST"})}
    for name, want in recomputed.items():
        if orders[name] != want:
            errs.append(f"the {name} order is not the recomputed one")
    if sorted(orders["random"]) != sorted(g1.vertices):
        errs.append("the random order is not a permutation of the vertices")
    # listing, answer order and answer line per copy
    for c, (listing, answer, line) in DESIGN.items():
        t, prm = tasks[c], by[c].params
        if list(t.graph.vertices) != orders[listing]:
            errs.append(f"{c}: not listed in the {listing} order")
        if list(t.answer_order or ()) != orders[answer]:
            errs.append(f"{c}: answer not requested in the {answer} order")
        if (prm["listing_order"], prm["answer_order"], prm["answer_line"]) != (listing, answer, line):
            errs.append(f"{c}: params do not record its design")
    # prompts: s1-s4 differ only in the answer line; s6 is s2 with the answer line moved first; same token multisets
    if len({by[c].prompt.split(ANSWER_HEAD)[0] for c in COPIES[:4]}) != 1:
        errs.append("s1-s4 differ before the answer line")
    if not by["s2-ANS-DSATUR"].params["repeat_prompt"]:
        lines = by["s2-ANS-DSATUR"].prompt.split("\n")
        if by["s6-ANS-DSATUR-FIRST"].prompt.split("\n") != [lines[-1]] + lines[:-1]:
            errs.append("s6 is not s2 with its answer line moved first")
    errs += surface.equal_token_multisets({c: by[c].prompt for c in COPIES})
    errs += surface.equal_lengths({c: by[c].prompt for c in COPIES})
    # predictions: each member is first fit in the order the design says
    fp = {name: frozenset(frozenset(cls) for cls in classes) for name, classes in by["s1-LIST"].params["fingerprints"].items()}
    if len(set(fp.values())) != len(ORDER_NAMES):
        errs.append("the five first-fit fingerprints are not pairwise distinct")

    def part(c: str, label: str) -> frozenset | str:
        return _partition(by[c].predictions[label]["answer"])

    for c, (listing, answer, _) in DESIGN.items():
        expect = {"FF-LIST": listing, "FF-OUT (AR)": answer, "DSATUR": "dsatur", "FF-LABEL": "label",
                  "FF-BASE-LISTING": "listing", "FF-LF-ORDER": "lf", "FF-RANDOM-ORDER": "random"}
        if c != "s5-RELIST-DSATUR":
            expect["LF"] = "lf"
        for label, name in expect.items():
            if part(c, label) != fp[name]:
                errs.append(f"{c}: {label} is not first fit in the {name} order")
    # strata
    chi = by["s1-LIST"].ground_truth["chromatic_number"]
    cols = by["s1-LIST"].params["colours_by_order"]
    if cols["dsatur"] != chi or len(fp["dsatur"]) != chi:
        errs.append("DSATUR is not optimal")
    if (cols["listing"] > chi) != (stratum == "GAP") or cols["listing"] != len(fp["listing"]):
        errs.append("the stratum does not match first fit in the listing order")
    return errs
