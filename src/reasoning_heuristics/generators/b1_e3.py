"""B1/G E3: premise-selection probes (B1/G §2.8), in the three-way entailment format.

Skeleton: a chain of depth d (a fact a0, links a(i-1) -> a(i), a(d) = q) in N = 96 premises with the
doc's quota (20 facts, 40 one-antecedent rules, 36 AND-rules). The critical premise pi* is the middle
link. Distractors are dead: facts whose atoms head no rule (they appear elsewhere only as the second
antecedent of a dead AND-rule), and rules whose first antecedent is a "sink" (never a fact, never
derivable); q's second mention is a dead rule with a private sink.
Polarity: a skeleton's determined items have g = TRUE or FALSE, alternating across the skeletons of
each sub-design and between sub-designs (as E1). A FALSE skeleton's last link ends "then not q", and
q's dead mention (and, in P, that link's dead twin) carries the same negation. With one catch
(g = UNDETERMINED) per skeleton, dev is 40% TRUE, 38% FALSE and 22% UNDETERMINED, so no constant
answer scores above 40% (all-TRUE scored 78% before polarity was added). Every contrast is within a
skeleton, so within one polarity.

Cells (18; every skeleton is rendered in all cells of its sub-design, plus one catch):
- P (position x proof order), d = 4 and d = 12 as separate skeletons: "P-d<d>·<early|late>·<fwd|rev>".
  The cone's d + 1 premises sit in d + 1 slots of the first third (early) or of the last third (late),
  in derivation order (fwd) or reversed (rev). Each cone premise has a type- and token-matched dead
  twin (a fact for the fact, a dead one-antecedent rule for each link) that takes the other third's
  slots, so the premise multiset and every other position are identical across the four cells.
- O (phrasing x overlap), d = 8, cone late in proof order: "O·<cond|disj>·<hi|lo>". disj renders
  pi* as "Either it is not the case that A, or B." Overlap: every chain atom (and q) shares q's object
  noun and state ("the <colour> flag is raised"), and no other premise uses q's colour, object or
  state. In hi, pi*'s two atoms are such strings; in lo, they trade strings with a dead distractor
  "if X then Y" (private atoms), so the same strings appear in every cell in permuted roles and, in
  lo, the query overlaps the dead distractor instead of pi*.
- Q (query position), d = 8, cone late in proof order: "Q·last" (the library's layout) and "Q·first"
  (the question moved above the premises, same text).
- Catches: "P-d4·catch", "P-d12·catch", "O·catch", "Q·catch": pi* reversed (g = U) on the late / fwd,
  cond / hi and query-last items. BICOND commits on them, to the skeleton's polarity (required).
The base of a set is its late / fwd (P), cond / hi (O) or last (Q) item; the other cells are derived
from it. P and Q cells of one skeleton share a content hash (the premises as a set are identical).

Members: UP-k for k = 4, 8, 12 and the fixpoint; UP-PASS-p for p = 1, 3, 6 (C4 ONLINE-STATE answers
as UP-PASS-1 on these Horn items: it reads premises once and stores derived literals); PS(RECENT, 48),
PS(FIRST, 48), PS(TYPE: disjunction), PS(OVERLAP) (every premise sharing a content word with the
query sentence; the §1.4 table's top-j with j = their number); FC (MP only); BC-10, BC-40;
BICONDITIONAL, CLOSED-WORLD; NONE, FREQ, EXACT, NOISY-EXACT, PERCEPTION-NOISE, RANDOM.

Readings and deviations:
- PS(OVERLAP) can only succeed when every cone premise overlaps the query, so the O skeleton's
  chain atoms share q's object noun (the doc: "overlap is created by giving atom names shared head
  nouns"). Answers on the Q cells cannot differ for any member (no member reads the query position);
  the doc's "query-first helps" for BC and OVERLAP is a reading-order hypothesis for traces.
- One disjunctive template (the library's), not three; the disj cells are 5 proxy tokens longer
  than cond. P and Q cells are token-multiset identical within a set; O's hi and lo cells have the
  same token count and vocabulary (the traded strings are mentioned a different number of times).
- No negations other than the disjunctive phrasing and a FALSE skeleton's "then not q" (with q's dead
  mention and, in P, the last link's twin, which match it); the doc's E3 quota names none and its
  skeletons don't fix the target's polarity, which balances the answers here.
- The catch is the library's (reversed middle link); the doc's "catch siblings at 25%" becomes one
  catch per skeleton (20% of P items, 20% of O, 33% of Q).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import b1_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import b1_a as M
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "B1/G", "E3"
LEXICON_PARTITIONED = False
N = 96
QUOTA = {"fact": 20, "rule": 40, "AND-rule": 36}
MAX_ATTEMPTS = 200

UNITS: dict[str, list[str]] = {
    "P-d4": [f"P-d4·{p}·{o}" for p in ("early", "late") for o in ("fwd", "rev")] + ["P-d4·catch"],
    "P-d12": [f"P-d12·{p}·{o}" for p in ("early", "late") for o in ("fwd", "rev")] + ["P-d12·catch"],
    "O": [f"O·{ph}·{ov}" for ph in ("cond", "disj") for ov in ("hi", "lo")] + ["O·catch"],
    "Q": ["Q·last", "Q·first", "Q·catch"],
}
BASE = {"P-d4": "P-d4·late·fwd", "P-d12": "P-d12·late·fwd", "O": "O·cond·hi", "Q": "Q·last"}


def cells(params: dict[str, Any]) -> list[str]:
    return [c for cs in UNITS.values() for c in cs]


def specs() -> list:
    return [
        U.spec("UP-4", "UP-k/R", k=4), U.spec("UP-8", "UP-k/R", k=8), U.spec("UP-12", "UP-k/R", k=12),
        U.spec("UP-inf", "UP-k/R", k=None),
        U.spec("UP-PASS-1", "UP-PASS-p", p=1), U.spec("UP-PASS-3", "UP-PASS-p", p=3), U.spec("UP-PASS-6", "UP-PASS-p", p=6),
        U.spec(f"PS(RECENT,{N // 2})", "PREMISE-SUBSET/TFU", sel="RECENT", j=N // 2),
        U.spec(f"PS(FIRST,{N // 2})", "PREMISE-SUBSET/TFU", sel="FIRST", j=N // 2),
        U.spec("PS(TYPE:disjunction)", "PREMISE-SUBSET/TFU", sel="TYPE", T="disjunction"),
        U.spec("PS(OVERLAP)", "PREMISE-SUBSET/TFU", sel="OVERLAP", j=None),
        U.spec("FC-inf (MP only)", "UP-k/R", k=None, R=["MP"]),
        U.spec("BC-10", "BC-b", b=10), U.spec("BC-40", "BC-b", b=40),
        U.spec("BICONDITIONAL", "BICOND/TFU"), U.spec("CLOSED-WORLD", "CLOSED-WORLD"),
    ] + U.NULLS


class _Reject(Exception):
    pass


class _Skeleton:
    """Roles and premises of one skeleton; `layout` places them in slots."""

    def __init__(self, rng: np.random.Generator, split: str, d: int, twins: bool, overlap: bool, polarity: bool = True):
        self.rng, self.d, self.polarity = rng, d, polarity
        cols = U.colours_for(split)
        left = dict(QUOTA)
        if overlap:
            obj = list(U.OBJECTS)[int(rng.integers(len(U.OBJECTS)))]
            pick = [cols[int(i)] for i in rng.choice(len(cols), size=d + 1, replace=False)]
            chain = [U.atom(c, obj) for c in pick[1:]] + [U.atom(pick[0], obj)]
            others = [o for o in U.OBJECTS if o != obj]
            pool = U.AtomPool(rng, split, objects=others, colours=[c for c in cols if c != pick[0]])
        else:
            pool = U.AtomPool(rng, split)
            chain = [pool.take() for _ in range(d + 1)]
        self.pool, self.chain, self.q = pool, chain, chain[-1]
        self.mid = (d + 1) // 2  # pi* = link number mid (1-based): a(mid-1) -> a(mid)
        lit, rule = U.lit, U.rule
        self.cone = [lit(chain[0])] + [rule([lit(chain[i - 1])], lit(chain[i], polarity if i == d else True))
                                       for i in range(1, d + 1)]
        left["fact"] -= 1
        left["rule"] -= d
        self.twins = []
        if twins:
            self.twins = [lit(pool.take())] + [rule([lit(pool.take())], lit(pool.take(), polarity if j == d - 1 else True))
                                               for j in range(d)]
            left["fact"] -= 1
            left["rule"] -= d
        self.dead_q = rule([lit(pool.take())], lit(self.q, polarity))
        left["rule"] -= 1
        self.decoy = None
        if overlap:  # the dead distractor that trades strings with pi*'s atoms
            self.decoy_atoms = (pool.take(), pool.take())
            self.decoy = rule([lit(self.decoy_atoms[0])], lit(self.decoy_atoms[1]))
            left["rule"] -= 1
        facts = [lit(pool.take()) for _ in range(left["fact"])]
        n_sinks = max(6, (left["rule"] + left["AND-rule"]) // 3)
        sinks = [pool.take() for _ in range(n_sinks)]
        dead = []
        fact_atoms = [f[1] for f in facts]
        while left["rule"] > 0 or left["AND-rule"] > 0:
            s1, s2 = (sinks[int(i)] for i in rng.choice(n_sinks, size=2, replace=False))
            if left["rule"] > 0 and (left["AND-rule"] == 0 or rng.random() < 0.5):
                dead.append(rule([lit(s1)], lit(s2)))
                left["rule"] -= 1
            else:
                x = fact_atoms[int(rng.integers(len(fact_atoms)))] if rng.random() < 0.5 else sinks[int(rng.integers(n_sinks))]
                if x in (s1, s2):
                    continue
                dead.append(rule([lit(s1), lit(x)], lit(s2)))
                left["AND-rule"] -= 1
        self.others = facts + dead + [self.dead_q] + ([self.decoy] if self.decoy else [])
        rng.shuffle(self.others)
        third = N // 3
        n_cone = d + 1
        self.early = sorted(rng.choice(third, size=n_cone, replace=False).tolist())
        self.late = sorted((N - third + rng.choice(third, size=n_cone, replace=False)).tolist())

    def layout(self, position: str, order: str, cone: list | None = None) -> list:
        cone = list(cone if cone is not None else self.cone)
        slots_cone = self.early if position == "early" else self.late
        slots_twin = self.late if position == "early" else self.early
        out: list = [None] * N
        for s, p in zip(slots_cone, cone if order == "fwd" else cone[::-1]):
            out[s] = p
        if self.twins:
            for s, p in zip(slots_twin, self.twins):
                out[s] = p
        rest = iter(self.others)
        for i in range(N):
            if out[i] is None:
                out[i] = next(rest)
        if next(rest, None) is not None:
            raise _Reject("slot count mismatch")
        return out

    def reversed_mid(self) -> list:
        cone = list(self.cone)
        link = cone[self.mid]
        cone[self.mid] = ("if", link[2], link[1])
        return cone

    def disjunctive_mid(self, cone: list) -> list:
        cone = list(cone)
        link = cone[self.mid]
        cone[self.mid] = ("or", (U.lit(link[1][1], False), link[2]))
        return cone

    def swapped(self, premises: list) -> list:
        """Trade pi*'s two atom strings with the decoy's (the lo cells)."""
        a, b = self.chain[self.mid - 1], self.chain[self.mid]
        x, y = self.decoy_atoms
        m = {a: x, b: y, x: a, y: b}

        def ren(f):
            if f[0] == "lit":
                return ("lit", m.get(f[1], f[1]), f[2])
            if f[0] in ("and", "or", "nand", "nor"):
                return (f[0], tuple(ren(g) for g in f[1]))
            return (f[0], ren(f[1]), ren(f[2]))

        return [ren(p) for p in premises]


def build_unit(unit: str, rng: np.random.Generator, split: str, polarity: bool = True
               ) -> tuple[list[tuple[str, list, bool, dict]], _Skeleton]:
    """([(cell, premises, query_first, params)], skeleton); the first entry is the base."""
    pol = {"polarity": M.TRUE if polarity else M.FALSE}
    if unit.startswith("P"):
        d = int(unit.split("-d")[1])
        sk = _Skeleton(rng, split, d, twins=True, overlap=False, polarity=polarity)
        out = [(BASE[unit], sk.layout("late", "fwd"), False, {"position": "late", "order": "fwd"})]
        for pos in ("early", "late"):
            for o in ("fwd", "rev"):
                if (pos, o) != ("late", "fwd"):
                    out.append((f"{unit}·{pos}·{o}", sk.layout(pos, o), False, {"position": pos, "order": o}))
        out.append((f"{unit}·catch", sk.layout("late", "fwd", sk.reversed_mid()), False,
                    {"position": "late", "order": "fwd", "catch": "reversed middle link"}))
        return [(c, p, qf, {**prm, "d": d, "sub_design": "P", **pol}) for c, p, qf, prm in out], sk
    if unit == "O":
        sk = _Skeleton(rng, split, 8, twins=False, overlap=True, polarity=polarity)
        hi_cond = sk.layout("late", "fwd")
        hi_disj = sk.layout("late", "fwd", sk.disjunctive_mid(sk.cone))
        out = [("O·cond·hi", hi_cond, False, {"phrasing": "cond", "overlap": "hi"}),
               ("O·cond·lo", sk.swapped(hi_cond), False, {"phrasing": "cond", "overlap": "lo"}),
               ("O·disj·hi", hi_disj, False, {"phrasing": "disj", "overlap": "hi"}),
               ("O·disj·lo", sk.swapped(hi_disj), False, {"phrasing": "disj", "overlap": "lo"}),
               ("O·catch", sk.layout("late", "fwd", sk.reversed_mid()), False,
                {"phrasing": "cond", "overlap": "hi", "catch": "reversed middle link"})]
        return [(c, p, qf, {**prm, "d": 8, "sub_design": "O", **pol}) for c, p, qf, prm in out], sk
    if unit == "Q":
        sk = _Skeleton(rng, split, 8, twins=False, overlap=False, polarity=polarity)
        prem = sk.layout("late", "fwd")
        out = [("Q·last", prem, False, {"query": "last"}), ("Q·first", prem, True, {"query": "first"}),
               ("Q·catch", sk.layout("late", "fwd", sk.reversed_mid()), False, {"query": "last", "catch": "reversed middle link"})]
        return [(c, p, qf, {**prm, "d": 8, "sub_design": "Q", **pol}) for c, p, qf, prm in out], sk
    raise ValueError(unit)


def generate(tier: str, seed: int, per_cell: int | None = None, units: list[str] | None = None) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    stats = GenStats()
    items = []
    attempt = 0
    channel = U.channel()
    for ui, unit in enumerate(UNITS):
        if units is not None and unit not in units:
            continue
        accepted = tries = 0
        while accepted < per_cell:
            tries += 1
            if tries > MAX_ATTEMPTS:
                raise RuntimeError(f"{unit}: nothing accepted in {MAX_ATTEMPTS} attempts; rejections {stats.rejections}")
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            rng = rng_for(bseed, "B1G-E3")
            polarity = (accepted + ui) % 2 == 0  # balanced within a sub-design and across them (smoke has one each)
            try:
                group, sk = build_unit(unit, rng, split, polarity)
                built = _items(unit, group, sk, bseed, tier, channel)
            except _Reject as exc:
                stats.reject(f"{unit}: {str(exc)[:50]}")
                continue
            problems = check_set(built)
            if problems:
                stats.reject(f"{unit} set invariant: {problems[0][:50]}")
                continue
            items += built
            accepted += 1
            stats.accepted += 1
    return items, stats.to_json()


def _items(unit: str, group: list, sk: _Skeleton, bseed: int, tier: str, channel) -> list:
    tasks = {cell: U.task_of(prem, sk.q) for cell, prem, _, _ in group}
    base_cell = group[0][0]
    base_hash = content_hash(tasks[base_cell])
    set_id = set_hash(bseed, unit)
    pair_id = sha({"set": set_id, "unit": unit})
    out = []
    for cell, prem, query_first, info in group:
        task = tasks[cell]
        if M.sat_answer(task.premises, M.query(task)) == "X":
            raise _Reject("inconsistent premises")
        g = M.exact3(task)
        want = M.UND if "catch" in info else info["polarity"]
        if g != want:
            raise _Reject(f"{cell}: g = {g}")
        prompt = U.render_prompt(task, query_first=query_first)
        slots = sk.early if info.get("position") == "early" else sk.late
        cone_pos = [x + 1 for x in (slots if info.get("order", "fwd") == "fwd" else slots[::-1])]  # in derivation order
        params = {"unit": unit, **info, "N": N, "pi_star_link": sk.mid, "cone_positions": cone_pos,
                  "types": U.type_counts(prem), "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME}
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="entailment", framing="natural",
            prompt=prompt, answer_format=U.ANSWER_FORMAT, task=task, ground_truth={"answer": g}, specs=specs(),
            channel=channel, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if cell == base_cell else base_hash, pair_id=pair_id, params=params,
            notes=f"E3 {unit}: " + ("base item." if cell == base_cell else f"rendered from the {base_cell} skeleton."),
            roles={"UP-inf": "B1: all premises, no selection", f"PS(RECENT,{N // 2})": "B1 selector: recency",
                   f"PS(FIRST,{N // 2})": "B1 selector: primacy", "UP-PASS-1": "B1 / C4: one pass in text order"},
            cell_note=f"Cell {cell}: g = {g}.",
        ))
    return out


def check_set(items: list) -> list[str]:
    errs = []
    unit = items[0].params["unit"]
    by = {it.cell: it for it in items}
    if sorted(by) != sorted(UNITS[unit]):
        return [f"{unit}: cells {sorted(by)}"]

    def ans(cell: str, label: str) -> str:
        return by[cell].predictions[label]["answer"]

    polarities = {it.params["polarity"] for it in items}
    if len(polarities) != 1 or not polarities <= {M.TRUE, M.FALSE}:
        return [f"{unit}: polarities {sorted(polarities)}"]
    want = polarities.pop()  # the determined items' answer
    for it in items:
        g = it.ground_truth["answer"]
        if g != (M.UND if "catch" in it.params else want):
            errs.append(f"{it.cell}: g = {g}")
        if it.predictions["EXACT"]["answer"] != g:
            errs.append(f"{it.cell}: EXACT differs from g")
        for lab, rec in it.predictions.items():
            if rec["family"] == "B1" and rec["answer"] not in (M.UND, g):
                errs.append(f"{it.cell}: B1 member {lab} answers {rec['answer']} (g = {g})")
        if "catch" in it.params and it.predictions["BICONDITIONAL"]["answer"] != want:
            errs.append(f"{it.cell}: BICONDITIONAL does not commit to {want}")
    if unit.startswith("P"):
        rec, first = f"PS(RECENT,{N // 2})", f"PS(FIRST,{N // 2})"
        for pos in ("early", "late"):
            for o in ("fwd", "rev"):
                c = f"{unit}·{pos}·{o}"
                if (ans(c, rec) == want) != (pos == "late") or (ans(c, first) == want) != (pos == "early"):
                    errs.append(f"{c}: the position selectors do not follow the cone")
                if (ans(c, "UP-PASS-1") == want) != (o == "fwd"):
                    errs.append(f"{c}: UP-PASS-1 does not follow the proof order")
        multisets = {repr(sorted(map(repr, F_prem(it)))) for c, it in by.items() if "catch" not in it.params}
        if len(multisets) != 1:
            errs.append("P cells do not share the premise multiset")
        toks = {repr(sorted(tokens.multiset(it.prompt).items())) for it in items if "catch" not in it.params}
        if len(toks) != 1:
            errs.append("P cells differ in token multiset")
    if unit == "O":
        for ph in ("cond", "disj"):
            for ov in ("hi", "lo"):
                c = f"O·{ph}·{ov}"
                if (ans(c, "PS(OVERLAP)") == want) != (ov == "hi"):
                    errs.append(f"{c}: PS(OVERLAP) does not follow the overlap")
                for lab in ("PS(TYPE:disjunction)", "FC-inf (MP only)"):
                    if (ans(c, lab) == want) != (ph == "cond"):
                        errs.append(f"{c}: {lab} does not follow the phrasing")
        for ph in ("cond", "disj"):
            a, b = by[f"O·{ph}·hi"].prompt, by[f"O·{ph}·lo"].prompt
            if tokens.count(a) != tokens.count(b) or set(tokens.multiset(a)) != set(tokens.multiset(b)):
                errs.append(f"O·{ph}: hi and lo differ in token count or vocabulary")
    if unit == "Q":
        if any(ans("Q·last", lab) != ans("Q·first", lab) for lab in by["Q·last"].predictions):
            errs.append("a member answers differently by query position")
        if tokens.multiset(by["Q·last"].prompt) != tokens.multiset(by["Q·first"].prompt):
            errs.append("Q cells differ in token multiset")
    base = next(it for it in items if it.source_hash is None)
    if any(it.source_hash not in (None, base.content_hash) for it in items):
        errs.append("lineage: an item not derived from the base")
    return errs


def F_prem(it) -> list:
    return [F.from_json(p) for p in it.instance["premises"]]
