"""B4/C4 E3: online capacity, anchored disjunction chains (width x order x probe side x size).

Design (B4/C4 §2.5 E3, §2.10), per frame (a theme and a lexicon draw):
    chain   m premises over m+1 named devices X_1..X_{m+1}: "At least one of these lamps is on:
            the X_i lamp, the X_{i+1} lamp" (W = incl) or "Exactly one of ..." (W = excl, the same
            sentence with one word changed)
    anchors "The X_i lamp is not on" for every odd i
    O       late (chain, then anchors) | early (anchors, then chain) | jit (each anchor just
            before its first chain premise)
    side    probe near = X_2 | far = the last even-indexed device
    m       3, 5, 8, 12, 16 (`sizes=[...]`)
so 5 x 2 x 3 x 2 = 60 cells. g = YES in every cell (the premises have exactly one model, every
even device on and every odd one off), and the probe is one propagation step from an anchor.
Under the inclusive reading the chain alone has Fib(m+3) models (4,181 at m = 16; recorded as
`chain_models`), under the exclusive reading 2.

Readings of the doc, where it is ambiguous:
- Answer format. The prompt offers "ANSWER: CONTRADICTORY" (§2.4); the scorer reads these items
  with the YES/NO format, so a CONTRADICTORY answer is the separate `declared_impossible`
  category and members whose state is contradictory (X: FIRST, ONL(1)-strict) map to NO on the
  decision channel, as in E1 and E2. A three-way channel (X as its own class) is not built.
- Probe side. §2.5 says the near probe uses "the chain indices reversed"; the library keeps the
  premises and asks about X_2, which is what is built (same premises, different probe).
- Names. Devices are named from a pool of plain words (trees, flowers, birds, stones), listed in
  alphabetical order along the chain as in the library (Alder, Birch, Cedar, ...), so the chain
  order is the reading order in every cell. Themes are the doc's lamp / switch / flag / door; the
  state word is the first of the theme's candidates in the split's lexicon partition (lamps are
  "on" in dev and "lit" in test). The lexicon units are the device phrase ("the Alder lamp") and
  the state word: `check_leakage` checks those, so a bare name such as "Alder" may occur in both
  splits but never with the same device.
- PyETR. ETR-default and ETR-1p are listed on every inclusive cell and on exclusive cells with
  m <= 8; PyETR does not finish exclusive chains with m >= 12 in reasonable time (the library's
  n/c cells), so those cells do not list the ETR members (a rule by cell, never by timing). Each
  verdict is computed once per chain structure (heuristics/etr.yn_verdict memoises PyETR up to
  renaming): every frame poses the same chains under other names.
- Capacities. ONL(k) is listed for k in {1, 2, 4, 8, 32, 128} (primacy truncation, reset on an
  empty state) plus ONL(1)-strict, and the doc's recency-truncation sensitivity variant
  ONL(k)-rec for k in {2, 8, 32, 128} (keep the last k cases). The doc expects the recency
  variant to depend on the probe side; computed, it does not on these chains (both probes are
  decided by the anchors read last), but its cliff sits at larger m than primacy's: on late
  inclusive chains ONL(8)-rec fails from m = 12, ONL(32)-rec only at m = 16, ONL(128)-rec never.
- Rate members (NOISY-EXACT, PERCEPTION-NOISE, SAMPLE-3) are computed on the formulas, so their
  rates differ from the library's scratch numbers; they are recomputed by the validators.

Set = one frame x one m (12 cells: W x O x side). The base is incl·late·far; every other cell is
derived from it (one-word W edit, reordering, other probe). O variants share the premise
multiset (`pair_id`) and are token-multiset permutations of each other (asserted); W pairs
differ by exactly one proxy token per chain premise ("At least" / "Exactly").
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.counterfactual import surface
from reasoning_heuristics.generators import b4_a_util as U
from reasoning_heuristics.generators import b4_common as B
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.tasks import EntailmentTask, load_task
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "B4/C4", "E3"
LEXICON_PARTITIONED = True
SIZES = (3, 5, 8, 12, 16)
WIDTHS = ("incl", "excl")
ORDERS = ("late", "early", "jit")
SIDES = ("near", "far")
ETR_MAX_EXCL = 8  # PyETR is listed on exclusive chains up to this m
CAPACITIES = (8, 32, 128)  # ONL(k) beyond b4_common's k in {1, 2, 4}
RECENCY_CAPACITIES = (2, 8, 32, 128)  # ONL(k)-rec: recency truncation
# theme -> (device, plural, state candidates in preference order; the first in the split's partition is used)
THEMES = {
    "lamp": ("lamp", "lamps", ("on", "lit", "glowing")),
    "switch": ("switch", "switches", ("on", "up", "down")),
    "flag": ("flag", "flags", ("raised", "displayed", "flying")),
    "door": ("door", "doors", ("open", "ajar", "unlocked")),
}
NAMES = (
    "Acacia Alder Almond Ash Aspen Banyan Baobab Beech Birch Cedar Cherry Chestnut Cypress Ebony Elm Fig Fir Hawthorn "
    "Hazel Hemlock Hickory Holly Juniper Larch Laurel Linden Magnolia Mango Maple Myrtle Oak Olive Palm Pear Pecan "
    "Pine Plum Poplar Quince Redwood Rowan Sequoia Spruce Sumac Sycamore Tamarind Teak Walnut Willow Yew "
    "Aster Basil Bramble Briar Clover Dahlia Daisy Fennel Fern Heather Iris Ivy Jasmine Lavender Lilac Lily Lotus "
    "Marigold Orchid Pansy Peony Poppy Saffron Sorrel Tansy Thistle Thyme Tulip Yarrow Zinnia "
    "Crane Crow Dove Eagle Falcon Finch Gull Hawk Heron Ibis Jay Kestrel Lark Magpie Merlin Oriole Osprey Owl Petrel "
    "Plover Puffin Quail Raven Robin Rook Snipe Sparrow Starling Stork Swan Teal Tern Thrush Warbler Wren "
    "Agate Amber Beryl Coral Garnet Jade Jasper Onyx Opal Pearl Quartz Ruby Topaz Zircon Flint Slate Cobalt"
).split()


def cells(params: dict[str, Any]) -> list[str]:
    sizes = params.get("sizes", SIZES)
    return [f"m{m}·{W}·{O}·{side}" for m in sizes for W in WIDTHS for O in ORDERS for side in SIDES]


def theme_state(theme: str, split: str) -> str | None:
    return U.first_in_split(THEMES[theme][2], split)


def themes_for(split: str) -> list[str]:
    return [t for t in THEMES if theme_state(t, split) is not None]


def atoms_of_chain(theme: str, state: str, names: list[str]) -> list[str]:
    device = THEMES[theme][0]
    return [f"the {n} {device}@{state}" for n in names]


def anchor_indices(m: int) -> list[int]:
    """0-based indices of the anchored (odd, 1-based) devices."""
    return list(range(0, m + 1, 2))


def probe_index(m: int, side: str) -> int:
    return 1 if side == "near" else max(i for i in range(m + 1) if i % 2 == 1)


def chain_premise(atoms: list[str], i: int, W: str) -> F.Formula:
    L = F.lit
    if W == "incl":
        return F.disj(L(atoms[i]), L(atoms[i + 1]))
    return F.disj(F.conj(L(atoms[i]), L(atoms[i + 1], False)), F.conj(L(atoms[i], False), L(atoms[i + 1])))


def premise_order(m: int, O: str) -> list[tuple[str, int]]:
    """("chain", i) for chain premise i (devices i, i+1) and ("anchor", j) for anchor on device j."""
    chain = [("chain", i) for i in range(m)]
    anchors = [("anchor", j) for j in anchor_indices(m)]
    if O == "late":
        return chain + anchors
    if O == "early":
        return anchors + chain
    if O == "jit":  # each anchor just before the first chain premise that mentions its device
        out = []
        for i in range(m):
            out += [("anchor", j) for j in anchor_indices(m) if max(j - 1, 0) == i]
            out.append(("chain", i))
        return out
    raise ValueError(O)


def build(theme: str, state: str, names: list[str], W: str, O: str, side: str) -> tuple[EntailmentTask, list[str], str]:
    """The task, its statements as rendered, and the probe clause."""
    m = len(names) - 1
    atoms = atoms_of_chain(theme, state, names)
    device, plural, _ = THEMES[theme]
    premises, statements = [], []
    for kind, i in premise_order(m, O):
        if kind == "chain":
            premises.append(chain_premise(atoms, i, W))
            quant = "At least" if W == "incl" else "Exactly"
            statements.append(f"{quant} one of these {plural} is {state}: the {names[i]} {device}, the {names[i + 1]} {device}.")
        else:
            premises.append(F.lit(atoms[i], False))
            statements.append(F.sentence(F.lit(atoms[i], False)))
    probe = F.lit(atoms[probe_index(m, side)])
    return EntailmentTask(tuple(premises), probe, "YN"), statements, F.render(probe)


def specs(m: int, W: str) -> list:
    out = [s for s in B.members("YN", with_conditionals=False)
           if not (s[1].startswith("ETR") and W == "excl" and m > ETR_MAX_EXCL)]
    return (out + [(f"ONL({k})", "ONL", {"k": k}) for k in CAPACITIES]
            + [(f"ONL({k})-rec", "ONL", {"k": k, "truncation": "recency"}) for k in RECENCY_CAPACITIES])


def generate(tier: str, seed: int, per_cell: int | None = None, sizes: list[int] | None = None,
             themes: list[str] | None = None, repeat_prompt: bool = False) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    sizes = list(sizes or SIZES)
    themes = themes or themes_for(split)
    if any(theme_state(t, split) is None for t in themes):
        raise ValueError(f"themes without a state word in the {split} partition: {themes}")
    stats = GenStats()
    items = []
    attempt = 0
    used_bases: set[str] = set()
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        rng = rng_for(bseed, "B4-E3-ch")
        theme = themes[stats.accepted % len(themes)]
        state = theme_state(theme, split)
        device = THEMES[theme][0]
        pool = [n for n in NAMES if U.in_split([f"the {n} {device}"], split)]
        frame_items = []
        for m in sizes:
            names = sorted(U.draw(rng, pool, m + 1, f"{device} names"))
            set_id = f"{set_hash(bseed, m)}-m{m}"
            base_task = build(theme, state, names, "incl", "late", "far")[0]
            base_hash = content_hash(base_task)
            chain_models = {W: len(F.models([chain_premise(atoms_of_chain(theme, state, names), i, W) for i in range(m)]))
                            for W in WIDTHS}
            for W in WIDTHS:
                for O in ORDERS:
                    for side in SIDES:
                        task, statements, question = build(theme, state, names, W, O, side)
                        cell = f"m{m}·{W}·{O}·{side}"
                        gt = truth(task)
                        prompt = U.render_prompt(statements, question, contradictory=True, repeat_prompt=repeat_prompt)
                        frame_items.append(make_item(
                            vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="entailment",
                            framing=theme, prompt=prompt, answer_format=B.YN_ANSWER, task=task, ground_truth=gt,
                            specs=specs(m, W), channel=B.channel("YN"), seed=bseed, tier=tier, generator=__name__,
                            base_hash=base_hash, source_hash=None if (W, O, side) == ("incl", "late", "far") else base_hash,
                            pair_id=sha({"content": task.content_key(), "set": set_id}),
                            params={"m": m, "W": W, "O": O, "side": side, "theme": theme, "state": state,
                                    "names": names, "chain_models": chain_models[W], "n_premises": len(task.premises),
                                    "probe_index": probe_index(m, side) + 1,
                                    "etr_listed": not (W == "excl" and m > ETR_MAX_EXCL),
                                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
                                    "repeat_prompt": repeat_prompt},
                            notes="Anchored disjunction chain. Every member recomputed on this cell from the structured "
                                  "form; O variants share the premise multiset (pair_id). 'ANSWER: CONTRADICTORY' is "
                                  "scored as the declared_impossible category; X maps to NO on the channel.",
                            cell_note=f"Cell {cell}: the ground truth is {gt['answer']}; the chain alone has "
                                      f"{chain_models[W]} models.",
                        ))
        problems = [msg for sid in dict.fromkeys(it.set_id for it in frame_items)
                    for msg in check_set([it for it in frame_items if it.set_id == sid])]
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        bases = {it.base_hash for it in frame_items}
        if bases & used_bases:
            stats.reject("duplicate frame (a base already drawn)")
            continue
        used_bases |= bases
        items += frame_items
        stats.accepted += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    """Designed invariants of one frame x m set."""
    errs = []
    by = {(it.params["W"], it.params["O"], it.params["side"]): it for it in items}
    m = items[0].params["m"]
    for it in items:
        if it.ground_truth["answer"] != "YES":
            errs.append(f"{it.cell}: ground truth {it.ground_truth['answer']} (design: YES)")
    for W in WIDTHS:
        if len(F.models(list(load_task(by[(W, "late", "far")].instance).premises))) != 1:
            errs.append(f"{W}: the premises do not have exactly one model")
        for side in SIDES:
            group = {O: by[(W, O, side)] for O in ORDERS}
            errs += surface.equal_token_multisets({O: it.prompt for O, it in group.items()})
            if len({repr(B.premise_multiset(load_task(it.instance))) for it in group.values()}) != 1:
                errs.append(f"{W}·{side}: O variants do not share the premise multiset")
    for O in ORDERS:
        for side in SIDES:
            d = tokens.count(by[("incl", O, side)].prompt) - tokens.count(by[("excl", O, side)].prompt)
            if d != m:
                errs.append(f"{O}·{side}: incl and excl differ by {d} proxy tokens, not one per chain premise ({m})")
    # The designed signatures: C4 fails only late and inclusive; ETR fails on inclusive chains in every order.
    for label in [f"ONL({k})" for k in (1, 2, 8, 32, 128)] + [f"ONL({k})-rec" for k in RECENCY_CAPACITIES]:
        if any(by[(W, "early", s)].predictions[label]["answer"] != "YES" for W in WIDTHS for s in SIDES):
            errs.append(f"{label} misses the probe in early order")
    if m >= 12 and any(by[("incl", "late", s)].predictions["ONL(128)"]["answer"] != "NO" for s in SIDES):
        errs.append("ONL(128) does not fail the late inclusive chain at m >= 12")
    if any(by[("incl", "late", s)].predictions["ONL(1)"]["answer"] != "NO" for s in SIDES):
        errs.append("ONL(1) does not fail the late inclusive chain")
    for (W, O, s), it in by.items():
        etr = it.predictions.get("ETR-default")
        if etr is None:
            continue
        want = "NO" if W == "incl" else "YES"
        if etr["answer"] != want:
            errs.append(f"{it.cell}: ETR-default answers {etr['answer']}, the design's {want}")
    if by[("incl", "late", "near")].predictions["PRIMACY"]["answer"] != "YES":
        errs.append("PRIMACY does not endorse the near probe in late order")
    return errs
