"""B4/C4 E5: abduction / diagnosis: alternative causes, rule order, observation position, closure.

Design (B4/C4 §2.5 E5, §2.10), per frame (a fictional mechanism: two causes A, B, one effect E):
    rules    1 ("If A, then E") | 2 (plus "If B, then E")
    order    AB | BA (2 rules)
    obs      "E." last | first
    closure  open | "E only if A" (1 rule) / "E only if A or B" (2 rules), after the rules
    probe    A (1 rule); A, B, "A or B (or both)", not-B (2 rules)
4 one-rule cells + 32 two-rule cells = 36. g = NO everywhere except the closure twins of the
"A or B" probe (2 rules) and of A (1 rule), where it is YES.

Readings of the doc and computed departures from its table (the generator uses the computed
values, SCOPE §6 rule 5; the departures are findings for the doc):
- MM-S1 / MM-G / MM-elim. The zoo's mental-model port conjoins "if A then E" and "if B then E"
  into the single explicit model [A B E] (each conditional's implicit model meets the other's
  explicit model as null, since E is represented in both), so after "E" it endorses A and B
  alike: no suppression. The doc's table (MM-S1 = 1 on one rule, 0 on two) is the suppression
  account; the port does not produce it. The port is flagged provisional by the doc itself, and
  other evals use it, so it is unchanged. CW-COMP keeps the suppression signature (YES on one
  rule, NO on two; YES on "A or B").
- MM-S1-ALT (heuristics/b4_a.py) is the suppression account as a member: two rules with one
  consequent are read as alternatives, "if A or B then E", with cases [A E], [B E], [A B E], then
  MM-S1 as ported. It gives the doc's MM-S1 row and the library's MM-S1 column on every cell, and
  ties with CW-COMP on E5. It equals MM-S1 wherever no two conditionals share a consequent (every
  other B4/C4 eval), so only E5 lists it.
- mSentential v1.1 on these premises (from its source; B4/C4 doc §2.5 E5) matches neither: its
  System 1 keeps [A E], [B E] and [A B E] apart, but stating E turns the implicit model into an
  explicit [E], so A is only "weakly valid" with one rule and with two (no suppression), and "A or
  B" is never necessary in System 1.
- PRIMACY on "A or B": the zoo's PRIMACY endorses only a probe whose every literal occurs in the
  first premise, so it answers NO on "A or B" (the doc's table: 1).
- FIRST and the closure: FIRST rewrites disjunctive premises only (§1.1), and the closure is a
  conditional, so FIRST leaves it as stated (the library's FIRST also cut the closure's
  disjunction, giving YES on its closure·A cells).
- The closure's disjunction follows the rule order ("E only if B or A" in BA cells), so BA cells
  mirror AB cells exactly; the library always wrote "A or B". The "A or B" probe is written in
  the same order (A first) in every cell.
- "E only if A or B" is the conditional E -> (A or B). The members that build cases from a
  conditional (ONL's alternatives, MM's initial models, ETR's views) treat a disjunctive
  consequent as one case per disjunct: [E A], [E B] (+ [E A B] for MM, as for any "or"), with
  ¬E as ONL's remaining alternative (heuristics/entailment.py, heuristics/etr.py).
- Mechanisms are composed from a pool of controls ("the blue lever is pulled") and effects ("the
  bell is ringing"); every combination is a fictional machine with no world-knowledge cause list.
  The lexicon units are the cause phrases ("the blue lever"), the effect phrase ("the bell") and
  the two state words, each from the split's lexicon partition. The library's re-themed "alarm"
  cells are other frames here.

Set = one frame (36 cells). The base is 2r·AB·obs-last·open·A and every other cell is derived
from it. Cells that differ only in rule order or observation position share the premise
content (`content_hash`, `pair_id`) and are token-multiset permutations of each other (asserted).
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

VERTICAL, EVAL_ID = "B4/C4", "E5"
LEXICON_PARTITIONED = True
PROBES = ("A", "B", "AorB", "notB")
# control noun -> verbs it takes; effect device -> states it takes
CONTROLS = {
    "lever": ("pulled", "released", "pushed"), "button": ("pressed", "released"), "switch": ("flipped",),
    "dial": ("turned",), "knob": ("turned", "pressed"), "handle": ("turned", "pulled", "squeezed"),
    "pedal": ("pressed", "released"), "key": ("turned", "pressed"), "latch": ("released", "lifted"),
    "cord": ("pulled",), "plate": ("pressed", "struck"), "crank": ("turned",), "valve": ("opened", "turned"),
    "trigger": ("squeezed", "pulled"), "chain": ("pulled",), "panel": ("pressed", "struck"),
}
EFFECTS = {
    "bell": ("ringing", "chiming"), "clock": ("chiming", "ticking"), "chime": ("sounding", "chiming"),
    "gong": ("sounding",), "buzzer": ("buzzing", "sounding"), "siren": ("wailing", "sounding"),
    "horn": ("sounding", "blowing"), "whistle": ("blowing", "sounding"), "lamp": ("glowing", "blinking"),
    "light": ("flashing", "blinking"), "bulb": ("glowing", "blinking"), "beacon": ("flashing", "blinking"),
    "screen": ("glowing", "blinking"), "fan": ("spinning", "running"), "wheel": ("spinning",),
    "drum": ("spinning",), "propeller": ("spinning",), "turbine": ("spinning", "running"), "rotor": ("spinning",),
    "counter": ("clicking",), "meter": ("clicking", "ticking"), "relay": ("clicking",), "ratchet": ("clicking",),
    "motor": ("humming", "running"), "pump": ("humming", "running"), "rattle": ("shaking", "rattling"),
    "platform": ("shaking",),
}
COLOURS = ("red blue green yellow white black grey orange purple pink brown silver golden copper brass iron steel "
           "wooden left right upper lower front back").split()


def cells(params: dict[str, Any]) -> list[str]:
    out = [f"1r·A·obs-{obs}·{cl}·A" for obs in ("last", "first") for cl in ("open", "closure")]
    return out + [f"2r·{order}·obs-{obs}·{cl}·{probe}" for order in ("AB", "BA") for obs in ("last", "first")
                  for cl in ("open", "closure") for probe in PROBES]


def mechanisms(split: str) -> tuple[list[tuple[str, str, list[str]]], list[tuple[str, str]]]:
    """Controls (noun, verb, colours whose cause phrase is in the split) and effects (device, state)."""
    controls = []
    for noun, verbs in CONTROLS.items():
        colours = [c for c in COLOURS if U.in_split([f"the {c} {noun}"], split)]
        for verb in U.in_split(verbs, split):
            if len(colours) >= 2:
                controls.append((noun, verb, colours))
    effects = [(d, s) for d, states in EFFECTS.items() if U.in_split([f"the {d}"], split) for s in U.in_split(states, split)]
    return controls, effects


def build(cause_a: str, cause_b: str, effect: str, rules: int, order: str, obs: str, closure: bool,
          probe: str) -> tuple[EntailmentTask, list[str], str]:
    """Atoms are "the blue lever@pulled" (renders "the blue lever is pulled")."""
    A, Bc, E = F.lit(cause_a), F.lit(cause_b), F.lit(effect)
    causes = [A] if rules == 1 else ([A, Bc] if order == "AB" else [Bc, A])
    premises = [F.cond(c, E) for c in causes]
    statements = [F.sentence(p) for p in premises]
    if closure:
        premises.append(F.cond(E, causes[0] if rules == 1 else F.disj(*causes)))
        statements.append(U.capitalise(F.render(E)) + " only if " + " or ".join(F.render(c) for c in causes) + ".")
    if obs == "last":
        premises.append(E)
        statements.append(F.sentence(E))
    else:
        premises.insert(0, E)
        statements.insert(0, F.sentence(E))
    q, text = {"A": (A, F.render(A)), "B": (Bc, F.render(Bc)),
               "AorB": (F.disj(A, Bc), f"{F.render(A)} or {F.render(Bc)} (or both)"),
               "notB": (F.lit(cause_b, False), F.render(F.lit(cause_b, False)))}[probe]
    return EntailmentTask(tuple(premises), q, "YN"), statements, text


def expected(rules: int, closure: bool, probe: str) -> str:
    return "YES" if closure and probe == ("A" if rules == 1 else "AorB") else "NO"


def member_specs() -> list:
    """The B4/C4 rows (`b4_common.members`) plus MM-S1-ALT after MM-G."""
    specs = B.members("YN", with_conditionals=True)
    at = [label for label, _, _ in specs].index("MM-G") + 1
    return specs[:at] + [("MM-S1-ALT", "MM-S1-ALT", {})] + specs[at:]


def generate(tier: str, seed: int, per_cell: int | None = None, repeat_prompt: bool = False) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    controls, effects = mechanisms(split)
    if not controls or not effects:
        raise ValueError(f"no mechanism in the {split} lexicon partition")
    specs = member_specs()
    stats = GenStats()
    items = []
    attempt = 0
    used_bases: set[str] = set()
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        rng = rng_for(bseed, "B4-E5-ab")
        noun, verb, colours = controls[int(rng.integers(len(controls)))]
        fits = [e for e in effects if e[0] != noun]
        device, state = fits[int(rng.integers(len(fits)))]
        c1, c2 = U.draw(rng, colours, 2, f"{noun} colours")
        cause_a, cause_b, effect = f"the {c1} {noun}@{verb}", f"the {c2} {noun}@{verb}", f"the {device}@{state}"
        frame = {"control": noun, "verb": verb, "colours": [c1, c2], "device": device, "state": state}
        set_id = set_hash(bseed, "E5")
        base_hash = content_hash(build(cause_a, cause_b, effect, 2, "AB", "last", False, "A")[0])
        frame_items = []
        for cell in cells({}):
            parts = cell.split("·")
            rules = int(parts[0][0])
            order, obs, cl, probe = parts[1], parts[2][4:], parts[3], parts[4]
            order = "AB" if rules == 1 else order
            task, statements, question = build(cause_a, cause_b, effect, rules, order, obs, cl == "closure", probe)
            gt = truth(task)
            prompt = U.render_prompt(statements, question, repeat_prompt=repeat_prompt)
            frame_items.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="entailment",
                framing="mechanism", prompt=prompt, answer_format=B.YN_ANSWER, task=task, ground_truth=gt,
                specs=specs, channel=B.channel("YN"), seed=bseed, tier=tier, generator=__name__,
                base_hash=base_hash, source_hash=None if cell == "2r·AB·obs-last·open·A" else base_hash,
                pair_id=sha({"content": task.content_key(), "set": set_id}),
                params={"rules": rules, "rule_order": order if rules == 2 else "A", "obs": obs,
                        "closure": cl == "closure", "probe": probe, "frame": frame,
                        "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
                        "repeat_prompt": repeat_prompt},
                notes="Abduction over a fictional mechanism. Every member recomputed on this cell; rule-order and "
                      "observation-position variants share the premise content (pair_id).",
                cell_note=f"Cell {cell}: the ground truth is {gt['answer']}.",
            ))
        problems = check_set(frame_items)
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
    errs = []
    by = {it.cell: it for it in items}
    groups: dict[tuple, dict[str, Any]] = {}
    for it in items:
        p = it.params
        want = expected(p["rules"], p["closure"], p["probe"])
        if it.ground_truth["answer"] != want:
            errs.append(f"{it.cell}: ground truth {it.ground_truth['answer']} (design: {want})")
        groups.setdefault((p["rules"], p["closure"], p["probe"]), {})[it.cell] = it
    for key, group in groups.items():
        errs += surface.equal_token_multisets({c: it.prompt for c, it in group.items()})
        if len({repr(B.premise_multiset(load_task(it.instance))) for it in group.values()}) != 1:
            errs.append(f"{key}: order variants do not share the premise multiset")
    # The closure twin is h-fixed for the members that read the causes as the only ones (or 'if' as 'iff').
    for order in ("AB", "BA"):
        for obs in ("last", "first"):
            for label in ("BICOND", "CW-COMP"):
                for cl in ("open", "closure"):
                    if by[f"2r·{order}·obs-{obs}·{cl}·AorB"].predictions[label]["answer"] != "YES":
                        errs.append(f"{label} does not endorse 'A or B' ({order}, obs-{obs}, {cl})")
    # Suppression (CW-COMP), first-listed cause (ONL(2)) and last-listed cause after the observation (ETR-default-R2).
    ans = {c: {lbl: r["answer"] for lbl, r in it.predictions.items()} for c, it in by.items()}
    if (ans["1r·A·obs-last·open·A"]["CW-COMP"], ans["2r·AB·obs-last·open·A"]["CW-COMP"]) != ("YES", "NO"):
        errs.append("CW-COMP shows no suppression")
    # MM-S1-ALT: suppression (YES on one rule, NO on either cause with two) and YES on "A or B", in every order.
    for order in ("AB", "BA"):
        for obs in ("last", "first"):
            row = [ans[f"1r·A·obs-{obs}·open·A"]["MM-S1-ALT"]] + [ans[f"2r·{order}·obs-{obs}·open·{q}"]["MM-S1-ALT"]
                                                                for q in ("A", "B", "AorB")]
            if row != ["YES", "NO", "NO", "YES"]:
                errs.append(f"MM-S1-ALT shows no suppression ({order}, obs-{obs}): {row}")
    for order, first, second in (("AB", "A", "B"), ("BA", "B", "A")):
        if (ans[f"2r·{order}·obs-last·open·{first}"]["ONL(2)"], ans[f"2r·{order}·obs-last·open·{second}"]["ONL(2)"]) != ("YES", "NO"):
            errs.append(f"ONL(2) does not commit to the first-listed cause ({order})")
        if (ans[f"2r·{order}·obs-first·open·{first}"]["ETR-default-R2"],
                ans[f"2r·{order}·obs-first·open·{second}"]["ETR-default-R2"]) != ("NO", "YES"):
            errs.append(f"ETR-default-R2 does not pick the last-listed cause after an early observation ({order})")
    return errs
