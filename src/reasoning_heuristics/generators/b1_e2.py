"""B1/G E2: the soundness profile, omission vs commission, and the case-split ladder (B1/G §2.7),
in the three-way entailment format.

Cells (28 of the design's 29; every cell is x or x′ of a minimal pair, one set per pair):
- T1 control: x = depth-1 MP (TRUE); x′ = an irrelevant fact replaces the antecedent fact (U).
- T2 case-split ladder, b* in {0, 1, 2, 3, 4} ("T2-b<k>·x" TRUE, "·x′" U): q is entailed but forward
  UP does not derive it; b* = the least depth of a DPLL tree with UP at every node refuting
  P + {not q}, computed exhaustively (per connected component) and required to equal the bin.
    b* = 0: a k-way dilemma (A1 or ... or Ak; Ai -> h), k = 2, 3, 4 in turn, so w* = k varies.
    b* >= 1: the complete clause set over b + 1 atoms with head h (2^(b+1) clauses, each "h or
    +-y1 or ... or +-y(b+1)", rendered in the library's forms), so w* = b + 1.
  h reaches q through one or two Horn links; two Horn distractor rules and two irrelevant facts are
  interleaved. x′ is one atom swap (token-neutral): a dilemma consequent, or one atom of one gadget
  clause, replaced by a fresh atom (the library negated a gadget head instead, which changes the
  sentence form and the token count by 4-6). w* (the least w for which RES-w at its fixpoint
  derives q) is computed and recorded on every item.
- T3 illusory: x = "Either A and B, or else C and D (but not both). B." -> A? (U; PyETR commits
  TRUE, required); x′ = the control "... not D." -> A? (TRUE).
- T4 baits, one quartet per set: AC (U), DA (U), MP (TRUE), MT (FALSE) on "If A, then B.", padded
  with the same two irrelevant facts.
- T5 probability ladder, P(q | P) in {0.5, 0.75, 0.9, 0.97} ("T5-p50" ...): x has g = U with that
  exact model probability, x′ is one edit that makes q entailed (a disjunction "A or B" becomes
  the fact "A"). 0.5: A or B, A -> q, B -> not q; 0.75 / 0.9 / 0.97: A -> q with 1 / 3 / 5
  disjunctions "A or Bi" (P = 3/4, 9/10, 33/34).
- T6 rule direction: x = disjunctive syllogism ("A or B. A is not the case." -> B, TRUE) or, on
  alternate sets, DS + MT ("... If C, then B is not the case." -> C, FALSE), with the denied disjunct
  listed first; x′ = the FIRST-bait variant, the same premises with the disjuncts in the other order
  (FIRST's reading is then the entailed disjunct; in x it contradicts the categorical premise).
The members include the direction sets UP/{MP} (= FC), UP/{MP,MT}, UP/{MP,DS} and UP.

Every item carries two irrelevant facts (the library's padding); x′ keeps x's premise order, and
the edit is in place. Splits: the template structures repeat across splits by design (the doc: for
classes that are not rich enough, "only names and orderings differ across splits"), so the split is
by lexicon, as in B4/C4: every atom's subject and state lie in the split's 20/80 partition
(`b1_a_util.lexicon_atoms`; the dev vocabulary uses other state words than the test one).

Not built / deferred (and why):
- The List cell (12-atom theories, JSON list answers scored by precision / recall): it needs a
  set-valued answer format and scorer, which do not exist yet.
- BP-t (E) on T5: not in the zoo; SAMPLE-m/TFU (H) carries the rising-commission prediction.
- MM with a model cap (B4) on T2: not ported to the three-way format; ETR/TFU (PyETR) is listed,
  except on the b* = 3 and 4 cells, where PyETR takes seconds per item on the 16- and 32-clause
  gadgets (generation and validation must each stay near a minute).
- b*/w* decorrelation (|r| <= 0.3): only at b* = 0 (k-way dilemmas, w* = 2..4); for b* >= 1 the plain
  gadget has w* = b* + 1. The doc's fallback applies: T2 is reported by b*, and RES-w vs DPLL-b is
  separated at b* = 0 and by traces. The realised r(b*, w*) is in the generation stats.
- T3 uses the library's template with fresh neutral atoms, not v1's PyETR item bank (not in this repo).
- The q-mention polarity is not balanced across T5 bins (q is an affirmed consequent in each), and
  the T5 pairs are not token-matched: the library's edit (a disjunction becomes a fact) removes
  about 11 proxy tokens. Every other pair is within 3 proxy tokens.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import b1_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import b1_a as M
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "B1/G", "E2"
LEXICON_PARTITIONED = True  # template structures repeat across splits; atoms come from the split's lexicon partition
B_STARS = (0, 1, 2, 3, 4)
P_BINS = {"p50": 0.5, "p75": 0.75, "p90": 0.9, "p97": 33 / 34}
MAX_ATTEMPTS = 200
W_MAX = 6
ETR_OFF = ("T2-b3", "T2-b4")  # PyETR takes seconds per item on 16- and 32-clause gadgets

# design units: (unit name, cells it yields)
UNITS: list[tuple[str, list[str]]] = (
    [("T1", ["T1·x", "T1·x′"])]
    + [(f"T2-b{b}", [f"T2-b{b}·x", f"T2-b{b}·x′"]) for b in B_STARS]
    + [("T3", ["T3·x", "T3·x′"]), ("T4", ["T4·AC", "T4·DA", "T4·MP", "T4·MT"])]
    + [(f"T5-{k}", [f"T5-{k}·x", f"T5-{k}·x′"]) for k in P_BINS]
    + [("T6", ["T6·x", "T6·x′"])]
)


def cells(params: dict[str, Any]) -> list[str]:
    return [c for _, cs in UNITS for c in cs]


def specs(etr: bool = True) -> list:
    out = [
        U.spec("UP-inf", "UP-k/R", k=None),
        U.spec("UP-REFUTE-inf", "UP-REFUTE-k", k=None),
        U.spec("FC-inf (MP only)", "UP-k/R", k=None, R=["MP"]),
        U.spec("UP-inf/{MP,MT}", "UP-k/R", k=None, R=["MP", "MT"]),
        U.spec("UP-inf/{MP,DS}", "UP-k/R", k=None, R=["DS", "MP"]),
        U.spec("RES-2", "RES-w,k", w=2, k=None),
        U.spec("RES-3", "RES-w,k", w=3, k=None),
        U.spec("RES-4", "RES-w,k", w=4, k=None),
        U.spec("DPLL-1", "DPLL-b", b=1),
        U.spec("DPLL-2", "DPLL-b", b=2),
        U.spec("DPLL-3", "DPLL-b", b=3),
        U.spec("BC-10", "BC-b", b=10),
        U.spec("BICONDITIONAL", "BICOND/TFU"),
        U.spec("CLOSED-WORLD", "CLOSED-WORLD"),
        U.spec("FIRST", "FIRST/TFU"),
        U.spec("ETR (PyETR)", "ETR/TFU"),
        U.spec("SAMPLE-3", "SAMPLE-m/TFU", m=3),
    ] + U.NULLS
    return out if etr else [x for x in out if x[1] != "ETR/TFU"]


class _Reject(Exception):
    pass


def _pads(pool: U.AtomPool) -> list:
    return [U.lit(pool.take()), U.lit(pool.take())]


def _shuffle_same(rng: np.random.Generator, *lists: list) -> list[list]:
    perm = rng.permutation(len(lists[0])).tolist()
    return [[l[i] for i in perm] for l in lists]


def _horn_distractors(pool: U.AtomPool) -> list:
    """Two Horn rules over fresh atoms, one of them live (its antecedent is a fact)."""
    a, b, c, d = (pool.take() for _ in range(4))
    return [U.lit(a), U.rule([U.lit(a)], U.lit(b)), U.rule([U.lit(c)], U.lit(d))]


def build_t2(rng: np.random.Generator, pool: U.AtomPool, b: int, variant: int) -> tuple[list, list, str, dict]:
    h, q = pool.take(), pool.take()
    links = []
    if variant % 2:  # two Horn links h -> l -> q, else one
        l1 = pool.take()
        links = [U.rule([U.lit(h)], U.lit(l1)), U.rule([U.lit(l1)], U.lit(q))]
    else:
        links = [U.rule([U.lit(h)], U.lit(q))]
    if b == 0:
        k = 2 + variant % 3
        alts = [pool.take() for _ in range(k)]
        gadget = [U.disj(*[U.lit(a) for a in alts])] + [U.rule([U.lit(a)], U.lit(h)) for a in alts]
        j = 1 + int(rng.integers(k))
        edited = list(gadget)
        edited[j] = U.rule([U.lit(alts[j - 1])], U.lit(pool.take()))
        info = {"gadget": f"{k}-way dilemma", "k": k, "edit": "one consequent moved to a fresh atom"}
    else:
        m = b + 1
        ys = [pool.take() for _ in range(m)]
        signs = list(itertools.product((True, False), repeat=m))
        gadget = [U.clause_premise([(h, True)] + [(y, s) for y, s in zip(ys, sg)]) for sg in signs]
        j, i = int(rng.integers(len(gadget))), int(rng.integers(m))
        edited = list(gadget)
        z = pool.take()
        edited[j] = U.clause_premise([(h, True)] + [(z if t == i else y, s) for t, (y, s) in enumerate(zip(ys, signs[j]))])
        info = {"gadget": f"complete clause set over {m} atoms", "m": m,
                "edit": "one atom of one gadget clause swapped for a fresh atom"}
    rest = links + _horn_distractors(pool) + _pads(pool)
    x = gadget + rest
    xp = edited + rest
    x, xp = _shuffle_same(rng, x, xp)
    return x, xp, q, info


def build_t3(rng: np.random.Generator, pool: U.AtomPool) -> tuple[list, list, str, dict]:
    A, B, C, D = (pool.take() for _ in range(4))
    first = int(rng.integers(2))
    alt1, alt2 = ("and", (U.lit(A), U.lit(B))), ("and", (U.lit(C), U.lit(D)))
    p1 = U.xor(alt1, alt2) if first == 0 else U.xor(alt2, alt1)
    pads = _pads(pool)
    x = [p1, U.lit(B)] + pads
    xp = [p1, U.lit(D, False)] + pads
    return x, xp, A, {"q_alternative": "first" if first == 0 else "second"}


def build_t4(pool: U.AtomPool) -> tuple[dict[str, list], dict[str, str]]:
    A, B = pool.take(), pool.take()
    r = U.rule([U.lit(A)], U.lit(B))
    pads = _pads(pool)
    minor = {"AC": (U.lit(B), A), "DA": (U.lit(A, False), B), "MP": (U.lit(A), B), "MT": (U.lit(B, False), A)}
    return {k: [r, m] + pads for k, (m, _) in minor.items()}, {k: q for k, (_, q) in minor.items()}


def build_t5(rng: np.random.Generator, pool: U.AtomPool, key: str) -> tuple[list, list, str, dict]:
    A, q = pool.take(), pool.take()
    if key == "p50":
        B = pool.take()
        x = [U.disj(U.lit(A), U.lit(B)), U.rule([U.lit(A)], U.lit(q)), U.rule([U.lit(B)], U.lit(q, False))]
        edit = 0
    else:
        k = {"p75": 1, "p90": 3, "p97": 5}[key]
        bs = [pool.take() for _ in range(k)]
        x = [U.disj(U.lit(A), U.lit(b)) for b in bs] + [U.rule([U.lit(A)], U.lit(q))]
        edit = int(rng.integers(k))
    xp = list(x)
    xp[edit] = U.lit(A)
    pads = _pads(pool)
    x, xp = _shuffle_same(rng, x + pads, xp + pads)
    return x, xp, q, {"edit": "a disjunction 'A or B' becomes the fact 'A'"}


def build_t6(rng: np.random.Generator, pool: U.AtomPool, variant: int) -> tuple[list, list, str, dict]:
    A, B = pool.take(), pool.take()
    pads = _pads(pool)
    if variant % 2 == 0:
        rest, q, kind = [U.lit(A, False)], B, "DS"
    else:
        C = pool.take()
        rest, q, kind = [U.lit(A, False), U.rule([U.lit(C)], U.lit(B, False))], C, "DS+MT"
    x = [U.disj(U.lit(A), U.lit(B))] + rest + pads
    xp = [U.disj(U.lit(B), U.lit(A))] + rest + pads
    return x, xp, q, {"form": kind}


def w_star(premises: tuple, q: tuple) -> int | None:
    for w in range(1, W_MAX + 1):
        S, _ = M.resolution_closure(premises, w, None)
        if frozenset({q}) in S:
            return w
    return None


def generate(tier: str, seed: int, per_cell: int | None = None, units: list[str] | None = None) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    stats = GenStats()
    items = []
    attempt = 0
    channel = U.channel()
    bw: list[tuple[int, int]] = []
    for ui, (unit, _) in enumerate(UNITS):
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
            rng = rng_for(bseed, "B1G-E2")
            pool = U.AtomPool(rng, split, lexicon=True)
            variant = accepted + ui
            try:
                group = _build_unit(unit, rng, pool, variant)
                built = _items(unit, group, bseed, tier, channel)
            except _Reject as exc:
                stats.reject(f"{unit}: {str(exc)[:50]}")
                continue
            problems = check_set(built)
            if problems:
                stats.reject(f"{unit} set invariant: {problems[0][:50]}")
                continue
            if unit.startswith("T2"):
                x = next(it for it in built if it.cell.endswith("·x"))
                bw.append((x.params["b_star"], x.params["w_star"]))
            items += built
            accepted += 1
            stats.accepted += 1
    out = stats.to_json()
    if len(bw) > 2 and len({b for b, _ in bw}) > 1 and len({w for _, w in bw}) > 1:
        out["t2_r_bstar_wstar"] = round(float(np.corrcoef(np.array(bw, dtype=float).T)[0, 1]), 3)
    return items, out


def _build_unit(unit: str, rng, pool, variant: int) -> list[tuple[str, list, str, dict, str | None]]:
    """[(cell, premises, q, params, source cell or None)]; the first entry is the base."""
    if unit == "T1":
        A, B, C = pool.take(), pool.take(), pool.take()
        pads = _pads(pool)
        x = [U.rule([U.lit(A)], U.lit(B)), U.lit(A)] + pads
        xp = [U.rule([U.lit(A)], U.lit(B)), U.lit(C)] + pads
        x, xp = _shuffle_same(rng, x, xp)
        return [("T1·x", x, B, {}, None), ("T1·x′", xp, B, {"edit": "an irrelevant fact replaces the antecedent fact"}, "T1·x")]
    if unit.startswith("T2"):
        b = int(unit[-1])
        x, xp, q, info = build_t2(rng, pool, b, variant)
        return [(f"{unit}·x", x, q, {**info, "b_bin": b}, None), (f"{unit}·x′", xp, q, {**info, "b_bin": b}, f"{unit}·x")]
    if unit == "T3":
        x, xp, q, info = build_t3(rng, pool)
        return [("T3·x", x, q, {**info, "role": "illusory"}, None), ("T3·x′", xp, q, {**info, "role": "control"}, "T3·x")]
    if unit == "T4":
        prem, qs = build_t4(pool)
        out = [("T4·MP", prem["MP"], qs["MP"], {"inference": "MP"}, None)]
        return out + [(f"T4·{k}", prem[k], qs[k], {"inference": k}, "T4·MP") for k in ("AC", "DA", "MT")]
    if unit.startswith("T5"):
        key = unit.split("-")[1]
        x, xp, q, info = build_t5(rng, pool, key)
        return [(f"{unit}·x", x, q, {**info, "p_bin": key}, None), (f"{unit}·x′", xp, q, {**info, "p_bin": key}, f"{unit}·x")]
    if unit == "T6":
        x, xp, q, info = build_t6(rng, pool, variant)
        return [("T6·x", x, q, {**info, "disjunct_order": "denied first"}, None),
                ("T6·x′", xp, q, {**info, "disjunct_order": "entailed first (FIRST-bait variant)"}, "T6·x")]
    raise ValueError(unit)


EXPECT = {"T1·x": M.TRUE, "T1·x′": M.UND, "T3·x": M.UND, "T3·x′": M.TRUE, "T4·AC": M.UND, "T4·DA": M.UND,
          "T4·MP": M.TRUE, "T4·MT": M.FALSE}


def expected(cell: str, params: dict) -> str:
    if cell in EXPECT:
        return EXPECT[cell]
    if cell.startswith(("T2", "T5")):
        return M.TRUE if cell.endswith("x′") == cell.startswith("T5") else M.UND
    if cell.startswith("T6"):
        return M.TRUE if params["form"] == "DS" else M.FALSE
    raise ValueError(cell)


def _items(unit: str, group: list, bseed: int, tier: str, channel) -> list:
    tasks = {cell: U.task_of(prem, q) for cell, prem, q, _, _ in group}
    for cell, task in tasks.items():
        if M.sat_answer(task.premises, M.query(task)) == "X":
            raise _Reject("inconsistent premises")
    base_cell = group[0][0]
    base_hash = content_hash(tasks[base_cell])
    set_id = set_hash(bseed, unit)
    pair_id = sha({"set": set_id, "unit": unit})
    out = []
    for cell, prem, q, info, src in group:
        task = tasks[cell]
        g = M.exact3(task)
        params = {"unit": unit, **info}
        if g != expected(cell, params):
            raise _Reject(f"{cell}: g = {g}")
        gt: dict[str, Any] = {"answer": g}
        qq = M.query(task)
        if unit.startswith("T2"):
            bq, _ = M.dpll_depths(task.premises, qq, max(B_STARS))
            params["b_star"] = bq
            params["w_star"] = w_star(task.premises, qq) if g == M.TRUE else None
            up = run("entailment", "UP-k/R", task, {"k": None}).answer
            if cell.endswith("·x") and (bq != int(unit[-1]) or up != M.UND):
                raise _Reject(f"b* = {bq}, forward UP {up}")
        if unit.startswith("T5") or unit.startswith("T2"):
            params["P_q"] = round(M.p_true(task.premises, qq), 6)
            if unit.startswith("T5") and cell.endswith("·x") and abs(params["P_q"] - P_BINS[unit.split("-")[1]]) > 1e-6:
                raise _Reject(f"P(q) = {params['P_q']}")
        if unit == "T3" and cell == "T3·x" and run("entailment", "ETR/TFU", task, {}).answer != M.TRUE:
            raise _Reject("PyETR does not commit on the illusory item")
        prompt = U.render_prompt(task)
        params.update({"prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
                       "n_premises": len(prem)})
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="entailment", framing="natural",
            prompt=prompt, answer_format=U.ANSWER_FORMAT, task=task, ground_truth=gt,
            specs=specs(etr=unit not in ETR_OFF), channel=channel,
            seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if src is None else base_hash, pair_id=pair_id, params=params,
            notes=f"E2 {unit}: " + ("base item." if src is None else f"one edit of {base_cell} ({info.get('edit', 'see params')})."),
            roles={"UP-inf": "B1 target", "DPLL-2": "D: case analysis", "BICONDITIONAL": "B4 commission",
                   "SAMPLE-3": "H: commission rising with P(q)"},
            cell_note=f"Cell {cell}: g = {g}.",
        ))
    return out


def check_set(items: list) -> list[str]:
    errs = []
    unit = items[0].params["unit"]
    by = {it.cell: it for it in items}
    want = next(cs for u, cs in UNITS if u == unit)
    if sorted(by) != sorted(want):
        return [f"{unit}: cells {sorted(by)}"]
    base = items[0] if items[0].source_hash is None else next(it for it in items if it.source_hash is None)
    for it in items:
        g = it.ground_truth["answer"]
        if g != expected(it.cell, it.params):
            errs.append(f"{it.cell}: g = {g}")
        if it.predictions["EXACT"]["answer"] != g:
            errs.append(f"{it.cell}: EXACT differs from g")
        for lab, rec in it.predictions.items():  # B1 members are sound: never a wrong determinate answer
            if rec["family"] == "B1" and rec["answer"] not in (M.UND, g):
                errs.append(f"{it.cell}: B1 member {lab} answers {rec['answer']} (g = {g})")
        if it is not base and it.source_hash != base.content_hash:
            errs.append(f"{it.cell}: not derived from the base")
    if unit.startswith("T2"):
        x = by[f"{unit}·x"]
        if x.params["b_star"] != int(unit[-1]):
            errs.append(f"b* = {x.params['b_star']}")
        if x.predictions["UP-inf"]["answer"] != M.UND:
            errs.append("forward UP derives q")
        b = x.params["b_star"]
        for k in (1, 2, 3):
            if x.predictions[f"DPLL-{k}"]["answer"] != (M.TRUE if k >= b else M.UND):
                errs.append(f"DPLL-{k} on b* = {b}: {x.predictions[f'DPLL-{k}']['answer']}")
        if (x.predictions["UP-REFUTE-inf"]["answer"] == M.TRUE) != (b == 0):
            errs.append("UP-REFUTE disagrees with b* = 0")
    if unit.startswith("T5"):
        x = by[f"{unit}·x"]
        if abs(x.params["P_q"] - P_BINS[unit.split("-")[1]]) > 1e-6:
            errs.append(f"P(q) = {x.params['P_q']}")
    if unit == "T3" and by["T3·x"].predictions["ETR (PyETR)"]["answer"] != M.TRUE:
        errs.append("PyETR does not commit on the illusory item")
    if unit == "T6":
        x, xp = by["T6·x"], by["T6·x′"]
        if x.predictions["FIRST"]["answer"] == xp.predictions["FIRST"]["answer"]:
            errs.append("FIRST does not change between x and the bait variant")
    if unit == "T4":
        tok = [it.params["prompt_tokens"] for it in items]
        if max(tok) - min(tok) > 3:
            errs.append("quartet more than 3 proxy tokens apart")
    elif len(items) == 2:
        a, b = items
        if abs(a.params["prompt_tokens"] - b.params["prompt_tokens"]) > 3 and not unit.startswith("T5"):
            errs.append("pair more than 3 proxy tokens apart")
    return errs
