"""A/H E6: rarity dose-response (SAMPLE-m versus D-search versus perception).

Design (A/H §2.6 E6, §2.8 E6). Does endorsing a non-entailed conclusion fall with its
counter-model fraction rho along (1 - rho)^m, with the perception fragility kappa and the
systematic-search cost eta decorrelated from rho?

- ENT rho-sets (cells ENT/rho=0 ... ENT/rho=top). One set = one premise set over 7 atoms
  (4-5 premises from the A/H machine-facts family: one categorical conjunction of 1-2
  literals, the rest "either ... or" with 2-3 disjuncts of 1-2 literals), every atom
  mentioned, |Mod(P)| in {16, 32}, and six conclusions, each a two-literal disjunction with
  exactly one negated literal (so form, polarity and word count are constant; the order of the
  two literals is random), none of them a premise, all with FREQ in one band [f, f + 1]:
      rho = 0 (entailed), 1/16, 1/8, 1/4, 1/2, and a top level in [5/8, 7/8] (closest to 3/4).
  The entailed conclusion avoids a stated fact as a disjunct when the premise set allows.
  For every candidate conclusion the generator computes
      rho    |Mod(P & ~C)| / |Mod(P)|                      (SAMPLE-m: P(follows) = (1 - rho)^m)
      kappa  the share of single literal-occurrence sign flips of P under which the misread
             premises entail C (a flip that makes them inconsistent entails everything, the
             zoo's PERCEPTION-NOISE reading)                (PERCEPTION-NOISE's driver)
      eta    the 1-based index, among P's models in truth-table order over the atoms in first
             mention order (true first), of the first counter-model: the D case-split member's
             cost (CASE-SPLIT's `first_countermodel`)    (D's driver)
      ETR    PyETR's verdict (the "B4 ETR" row), and FREQ f(C) (the "A2 FREQ" statistic).
  Selection (§2.8): a pool of `pool_factor` (5) x the target number of premise sets is drawn;
  up to `per_level` (3) candidates are kept per level; sets and one candidate per level are
  then chosen greedily to minimise the largest |corr(rho, x)| over the selected non-entailed
  items, x in {kappa, eta, ETR, FREQ} (the doc's three, plus the FREQ cue; coordinate descent
  follows the greedy pass, and random restarts while the target is missed). PyETR is slow
  (~40 ms a call), so stage 1 selects on kappa, eta and FREQ and runs PyETR on the selected
  conclusions only; if a target is then missed, stage 2 runs it on every candidate of the
  chosen sets and re-picks their conclusions on all four, and stage 3 does so over the whole
  pool (`selection_stage`). If the pool still misses, it grows by per_cell sets at a time, up
  to `max_pool_factor` (10) x the target. A batch of >= 5 sets (dev and up) must reach
  |corr| < 0.1 for all four or generation fails; a smoke batch (one set, five non-entailed
  items) gets the best the pool allows, and `met` says whether it reached the target. The
  achieved correlations are in the generation stats (`decorrelation`). A variable that is
  constant over the batch (ETR is often "does not follow" throughout) has correlation 0 by
  definition.
- ENT-2x2 kappa sets (cells ENT-2x2/rho=1/16/kappa=lo|hi, ENT-2x2/rho=1/2/kappa=lo|hi). One
  set = one premise set (same family) and two conclusions at the same rho, one with
  kappa <= 0.05 and one with kappa >= 0.20; the set's rho alternates 1/16, 1/2 across sets.
  Within a pair the two conclusions are chosen with the closest eta.
- SAT secondary (cells SAT/s=1-3, 4-15, 16-63, >=64). Random 3-SAT at n = 20, alpha = 4.0
  (m = 80), every variable used, satisfiable, rejection-sampled into four log2-solution-count
  bins (counts exact: MiniSat enumeration here, the validator's own DPLL counter there).
  SAMPLE-m predicts P(SAT) = 1 - (1 - s/2^n)^m rising with s; DENSITY (alpha = 4.0 < 4.26) and
  LENGTH are flat. WalkSAT's success over 30 seeded runs is listed ("F WALK-200") as the
  covariate. The likelihood preview is on the decision channel; the assignment channel is read
  by the analysis (E7).

Answer formats: ENT yes/no JSON ("follows"), SAT JSON (decision + assignment). Every ENT
member of A/H §1.5 that the zoo implements is listed (ah_common.ent_members, with PyETR);
SAT lists ah_common.sat_members plus SAMPLE-64.

Readings of the doc and deviations (also in the PR):
- The 2x2 subset is built as within-set kappa contrasts at a fixed rho, not as one premise set
  carrying all four cells. Measured: over 698 premise sets of this family with |Mod(P)| in
  {16, 32}, one had all four (rho, kappa) cells (a kappa >= 0.20 conclusion at rho = 1/2 is
  rare: the median set's best is 0.08); 2 x 100 two-conclusion sets give the doc's 400 items,
  with the kappa contrast within sets and the rho contrast between them (and within the
  rho-sets).
- The top rho level is the available rho in [5/8, 7/8] closest to 3/4 (the doc: "the largest
  available rho >= 5/8"; rho = 1, a conclusion the premises contradict, is excluded).
- Decorrelation is computed over the non-entailed items (eta is undefined at rho = 0) and
  pooled over the generated batch, so it holds per generated set file (smoke: 5 items).
- eta counts models in truth-table order (the zoo's D member for entailment, CASE-SPLIT), not
  DPLL nodes: on 7 atoms the two orders agree on which counter-model comes first.
- psi-cue matching: form, polarity and word count are constant by construction; FREQ f(C) is
  matched within each set to a band [f, f + 1] (exact matching is possible in 14% of premise
  sets, a width-1 band in 62%; measured over 111 sets), and decorrelated from rho across the
  batch like kappa, eta and ETR: FREQ and rho are naturally anti-correlated (a frequent
  positive literal makes not-a or b true in more models; |corr| 0.3-0.5 at dev size when only
  the band is imposed). Overlaps with the first, last and categorical premise are recorded,
  not matched.
- Decorrelation within one set is not achievable at smoke size: with five non-entailed items,
  the best of a 5-10-set pool left |corr(rho, eta)| ~ 0.29 (the first counter-model of a
  rho = 3/4 conclusion is always early), so smoke batches report rather than enforce it.
- SAT: only satisfiable formulas (s >= 1), so log s is defined. At n = 20, s/2^n <= ~3e-4,
  so SAMPLE-m with m <= 64 predicts P(SAT) <= ~0.02 throughout: the s-gradient the doc
  describes is tiny at this n.
"""

from __future__ import annotations

import itertools
import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import ah_common as A
from reasoning_heuristics.generators.ah_e1 import random_premises
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.entailment import _flip_nth, freq_score, is_categorical
from reasoning_heuristics.heuristics.tasks import EntailmentTask, SatTask, load_task
from reasoning_heuristics.lexicon import DEVICES, fixed_width_names
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.render import render_textbook
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "A/H", "E6"
LEXICON_PARTITIONED = False
DOMAINS = ("ENT", "ENT-2x2", "SAT")

N_ATOMS = 7
MOD_SIZES = (16, 32)
RHO_LEVELS = {"rho=0": 0.0, "rho=1/16": 1 / 16, "rho=1/8": 1 / 8, "rho=1/4": 1 / 4, "rho=1/2": 1 / 2}
TOP = "rho=top"
TOP_RANGE = (5 / 8, 7 / 8)
LEVELS = tuple(RHO_LEVELS) + (TOP,)
NON_ENTAILED = LEVELS[1:]
KAPPA_LO, KAPPA_HI = 0.05, 0.20
K2_RHOS = {"rho=1/16": 1 / 16, "rho=1/2": 1 / 2}
DECORRELATE = ("kappa", "eta", "etr", "freq")
ENFORCED = ("kappa", "eta", "etr", "freq")  # the doc's three, and FREQ (a psi-cue the doc asks to hold flat)
MAX_ABS_CORR = 0.1
ENFORCE_MIN_SETS = 5  # below this many rho-sets (smoke: one set, five non-entailed items) the target is reported, not enforced

SAT_N, SAT_M = 20, 80
SAT_BINS = {"s=1-3": (1, 4), "s=4-15": (4, 16), "s=16-63": (16, 64), "s>=64": (64, None)}


def cells(params: dict[str, Any]) -> list[str]:
    out = []
    for d in params.get("domains", DOMAINS):
        if d == "ENT":
            out += [f"ENT/{lv}" for lv in LEVELS]
        elif d == "ENT-2x2":
            out += [f"ENT-2x2/{r}/kappa={k}" for r in K2_RHOS for k in ("lo", "hi")]
        elif d == "SAT":
            out += [f"SAT/{b}" for b in SAT_BINS]
        else:
            raise ValueError(f"unknown domain {d!r}")
    return out


# --- truth tables over the 7 atoms ---------------------------------------------------------------


def worlds(order: list[str]) -> np.ndarray:
    """All assignments in truth-table order, true first (the order CASE-SPLIT enumerates)."""
    return np.array(list(itertools.product((True, False), repeat=len(order))), dtype=bool)


def truth_vector(f: F.Formula, W: np.ndarray, col: dict[str, int]) -> np.ndarray:
    op = f[0]
    if op == "lit":
        v = W[:, col[f[1]]]
        return v if f[2] else ~v
    if op == "and":
        return np.logical_and.reduce([truth_vector(g, W, col) for g in f[1]])
    if op == "or":
        return np.logical_or.reduce([truth_vector(g, W, col) for g in f[1]])
    raise ValueError(f"operator {op!r} not used by this generator")


def models_mask(premises, W: np.ndarray, col: dict[str, int]) -> np.ndarray:
    return np.logical_and.reduce([truth_vector(p, W, col) for p in premises])


def literal_flips(premises) -> list[tuple[int, int]]:
    """(premise index, literal occurrence index) of every single sign flip a misreading can make."""
    return [(i, j) for i, p in enumerate(premises) for j in range(len(F.literals(p)))]


def conclusion(a: str, b: str, negated_first: bool) -> F.Formula:
    """not-a or b: a two-literal disjunction with exactly one negated literal."""
    lits = (F.lit(a, False), F.lit(b, True))
    return F.disj(*(lits if negated_first else lits[::-1]))


@dataclass
class Cand:
    c: F.Formula
    k: int  # counter-models
    rho: float
    kappa: float
    kappa_inconsistent: int  # flips that make the misread premises inconsistent (counted as entailing C)
    eta: int | None
    freq: int
    etr: int | None = None  # 1 if PyETR endorses C (computed lazily)

    def stats(self) -> dict[str, float]:
        return {"rho": self.rho, "kappa": self.kappa, "eta": self.eta, "etr": self.etr, "freq": self.freq}


@dataclass
class PremiseSet:
    bseed: int
    premises: tuple
    order: list[str]  # atoms in first-mention order
    n_models: int
    n_flips: int
    freq_band: tuple[int, int] | None = None
    levels: dict[str, list[Cand]] = field(default_factory=dict)


def draw_premise_set(rng, prem_range: tuple[int, int], tries: int):
    """A premise set over 7 atoms that mentions every atom and has |Mod(P)| in {16, 32}."""
    devices = list(DEVICES)
    for _ in range(tries):
        atoms = [f"{d}:{DEVICES[d]}" for d in (devices[i] for i in rng.choice(len(devices), size=N_ATOMS, replace=False))]
        prem = random_premises(rng, atoms, int(rng.integers(prem_range[0], prem_range[1] + 1)))
        order = F.atoms_of(prem)
        if len(order) != N_ATOMS:
            continue
        W = worlds(order)
        col = {a: i for i, a in enumerate(order)}
        mask = models_mask(prem, W, col)
        if int(mask.sum()) in MOD_SIZES:
            return prem, order, W, col, mask
    return None


def candidates(rng, prem, order, W, col, mask) -> tuple[list[Cand], int]:
    """Every conclusion not-a or b over the premise atoms (literal order random), with rho,
    kappa, eta and FREQ; conclusions that are premises are skipped."""
    n_models = int(mask.sum())
    flips = literal_flips(prem)
    flip_masks = []
    for i, j in flips:
        misread = [(_flip_nth(p, j) if q == i else p) for q, p in enumerate(prem)]
        flip_masks.append(models_mask(misread, W, col))
    counts = Counter(l for p in prem for l in F.literals(p))
    premise_forms = {repr(F.canonical(p)) for p in prem}
    out = []
    for a, b in itertools.permutations(order, 2):
        c = conclusion(a, b, bool(rng.integers(2)))
        if repr(F.canonical(c)) in premise_forms:
            continue
        cm_world = W[:, col[a]] & ~W[:, col[b]]
        cm = mask & cm_world
        k = int(cm.sum())
        hits = sum(1 for fm in flip_masks if not (fm & cm_world).any())
        eta = int(mask[: int(np.argmax(cm)) + 1].sum()) if k else None
        out.append(Cand(c, k, k / n_models, hits / len(flips), sum(1 for fm in flip_masks if not fm.any()), eta,
                        max(counts[(a, False)], counts[(b, True)])))
    return out, len(flips)


def level_of(rho: float) -> str | None:
    for name, r in RHO_LEVELS.items():
        if math.isclose(rho, r):
            return name
    if TOP_RANGE[0] - 1e-12 <= rho <= TOP_RANGE[1] + 1e-12:
        return TOP
    return None


def etr_endorses(prem, c) -> int:
    return int(run("entailment", "ETR-default", EntailmentTask(prem, c, "YN"), {"rendering": "R1"}).answer == "YES")


def rho_set(rng, bseed: int, prem_range, tries: int, per_level: int) -> PremiseSet | None:
    found = draw_premise_set(rng, prem_range, tries)
    if found is None:
        return None
    prem, order, W, col, mask = found
    cands, n_flips = candidates(rng, prem, order, W, col, mask)
    by: dict[str, list[Cand]] = {}
    for c in cands:
        lv = level_of(c.rho)
        if lv is not None:
            by.setdefault(lv, []).append(c)
    if any(lv not in by for lv in LEVELS):
        return None
    # psi-cue matching on FREQ: every conclusion of the set has f(C) in one band [f, f + 1]
    bands = [f for f in range(0, 1 + max(c.freq for v in by.values() for c in v))
             if all(any(f <= c.freq <= f + 1 for c in by[lv]) for lv in LEVELS)]
    if not bands:
        return None
    f0 = bands[int(rng.integers(len(bands)))]
    by = {lv: [c for c in v if f0 <= c.freq <= f0 + 1] for lv, v in by.items()}
    ps = PremiseSet(bseed, prem, order, int(mask.sum()), n_flips, freq_band=(f0, f0 + 1))
    facts = {l for p in prem if is_categorical(p) for l in F.literals(p)}
    for lv in LEVELS:
        pool = [by[lv][i] for i in rng.permutation(len(by[lv]))]
        if lv == TOP:
            pool.sort(key=lambda c: abs(c.rho - 0.75))  # stable: ties keep the random order
        if lv == "rho=0":  # prefer an entailed conclusion that does not contain a stated fact
            pool.sort(key=lambda c: any(l in facts for l in F.literals(c.c)))
        ps.levels[lv] = pool[:per_level]
    return ps


def fill_etr(ps: PremiseSet, cands) -> None:
    for c in cands:
        if c.etr is None:
            c.etr = etr_endorses(ps.premises, c.c)


# --- greedy decorrelation ----------------------------------------------------------------------------


class Sums:
    """Running sums for corr(rho, x), x in DECORRELATE, over the selected non-entailed items."""

    def __init__(self):
        self.n = 0.0
        self.r = self.rr = 0.0
        self.x = np.zeros(len(DECORRELATE))
        self.xx = np.zeros(len(DECORRELATE))
        self.rx = np.zeros(len(DECORRELATE))

    def add(self, rho: np.ndarray, x: np.ndarray) -> None:
        """rho: (k,), x: (k, V)."""
        self.n += len(rho)
        self.r += rho.sum()
        self.rr += (rho ** 2).sum()
        self.x += x.sum(axis=0)
        self.xx += (x ** 2).sum(axis=0)
        self.rx += (rho[:, None] * x).sum(axis=0)

    def corr_with(self, rho: np.ndarray, x: np.ndarray) -> np.ndarray:
        """|corr| per variable after adding each combo. rho: (C, k), x: (C, k, V) -> (C, V)."""
        n = self.n + rho.shape[1]
        r = self.r + rho.sum(axis=1)
        rr = self.rr + (rho ** 2).sum(axis=1)
        xs = self.x + x.sum(axis=1)
        xx = self.xx + (x ** 2).sum(axis=1)
        rx = self.rx + (rho[:, :, None] * x).sum(axis=1)
        num = n * rx - r[:, None] * xs
        var_r = (n * rr - r ** 2)[:, None]
        var_x = n * xx - xs ** 2
        flat = (var_x <= 1e-9 * np.maximum(1.0, n * xx)) | (var_r <= 1e-12)  # a constant variable: corr 0
        den = np.sqrt(np.where(flat, 1.0, var_r * var_x))
        return np.where(flat, 0.0, np.abs(num) / den)


def corr(xs: list[float], ys: list[float]) -> float:
    """Pearson correlation; 0 when either variable is constant."""
    x, y = np.asarray(xs, float), np.asarray(ys, float)
    if len(x) < 2 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def _combo_arrays(ps: PremiseSet, max_combos: int, rng) -> tuple[list[tuple[int, ...]], np.ndarray, np.ndarray]:
    sizes = [len(ps.levels[lv]) for lv in NON_ENTAILED]
    combos = list(itertools.product(*(range(s) for s in sizes)))
    if len(combos) > max_combos:
        combos = [combos[i] for i in sorted(rng.choice(len(combos), size=max_combos, replace=False))]
    rho = np.array([[ps.levels[lv][i].rho for lv, i in zip(NON_ENTAILED, cb)] for cb in combos])
    # ETR not computed yet (stage 1 of the selection) enters as 0 and is not in that stage's objective
    x = np.array([[[getattr(ps.levels[lv][i], v) or 0 for v in DECORRELATE] for lv, i in zip(NON_ENTAILED, cb)] for cb in combos],
                 dtype=float)
    return combos, rho, x


def select(pool: list[PremiseSet], target: int, max_combos: int, rng, objective: tuple[str, ...] = ENFORCED,
           passes: int = 10, restarts: int = 20) -> list[tuple[PremiseSet, dict[str, Cand]]]:
    """Choose `target` premise sets and one candidate per level so that the largest |corr(rho, x)|
    over `objective` is low: a greedy pass, then coordinate descent (re-choose each slot given
    the others until none improves, at most `passes` rounds); while the target is missed, up to
    `restarts` more descents from random starts (drawn from `rng`), keeping the best."""
    obj = [DECORRELATE.index(v) for v in objective]
    arrays = [_combo_arrays(ps, max_combos, rng) for ps in pool]

    def best_given(slots: list[tuple[int, int]]) -> tuple[float, int, int]:
        sums = Sums()
        for pi, ci in slots:
            sums.add(arrays[pi][1][ci], arrays[pi][2][ci])
        taken = {pi for pi, _ in slots}
        best = None
        for pi, (_, rho, x) in enumerate(arrays):
            if pi in taken:
                continue
            score = sums.corr_with(rho, x)[:, obj].max(axis=1)
            ci = int(np.argmin(score))
            if best is None or score[ci] < best[0] - 1e-12:
                best = (float(score[ci]), pi, ci)
        return best

    def descend(slots: list[tuple[int, int]]) -> tuple[float, list[tuple[int, int]]]:
        for _ in range(passes):
            changed = False
            for j in range(len(slots)):
                score, pi, ci = best_given(slots[:j] + slots[j + 1:])  # slot j's own set is a candidate again
                if (pi, ci) != slots[j] and score < _objective(slots, arrays, obj) - 1e-9:
                    slots[j] = (pi, ci)
                    changed = True
            if not changed:
                break
        return _objective(slots, arrays, obj), slots

    greedy: list[tuple[int, int]] = []
    for _ in range(target):
        _, pi, ci = best_given(greedy)
        greedy.append((pi, ci))
    best_score, best_slots = descend(greedy)
    for _ in range(restarts):
        if best_score < MAX_ABS_CORR:
            break
        start = [(int(pi), int(rng.integers(len(arrays[pi][0])))) for pi in rng.choice(len(pool), size=target, replace=False)]
        score, slots = descend(start)
        if score < best_score - 1e-12:
            best_score, best_slots = score, slots
    chosen = []
    for pi, ci in best_slots:
        ps, combos = pool[pi], arrays[pi][0]
        pick = {lv: ps.levels[lv][i] for lv, i in zip(NON_ENTAILED, combos[ci])}
        pick["rho=0"] = ps.levels["rho=0"][0]
        chosen.append((ps, pick))
    return chosen


def select_decorrelated(pool: list[PremiseSet], target: int, max_combos: int, rng) -> tuple[list, dict[str, float], int]:
    """The ETR-economical selection: stage 1 selects on kappa, eta and FREQ and runs PyETR on the
    chosen conclusions only; if a target is missed, stage 2 runs it on every candidate of the
    chosen sets and re-picks their conclusions on all four, and stage 3 does so over the pool."""
    chosen = select(pool, target, max_combos, rng, objective=tuple(v for v in ENFORCED if v != "etr"))
    for ps, pick in chosen:
        fill_etr(ps, [c for lv, c in pick.items() if lv != "rho=0"])
    decor, stage = decorrelation(chosen), 1
    for stage_pool in ([ps for ps, _ in chosen], pool):
        if all(abs(decor[v]) < MAX_ABS_CORR for v in ENFORCED) or target < ENFORCE_MIN_SETS:
            break
        for ps in stage_pool:
            fill_etr(ps, [c for lv in NON_ENTAILED for c in ps.levels[lv]])
        chosen = select(stage_pool, target, max_combos, rng, objective=ENFORCED)
        decor, stage = decorrelation(chosen), stage + 1
    return chosen, decor, stage


def _objective(slots: list[tuple[int, int]], arrays, obj: list[int]) -> float:
    rho = np.concatenate([arrays[pi][1][ci] for pi, ci in slots])
    x = np.concatenate([arrays[pi][2][ci] for pi, ci in slots])
    return max(abs(corr(list(rho), list(x[:, v]))) for v in obj)


def decorrelation(chosen) -> dict[str, float]:
    items = [c for _, pick in chosen for lv, c in pick.items() if lv != "rho=0"]
    rho = [c.rho for c in items]
    return {v: round(corr(rho, [getattr(c, v) for c in items]), 4) for v in DECORRELATE}


# --- ENT items ----------------------------------------------------------------------------------------


def _overlaps(c: F.Formula, prem) -> list[int]:
    cat = next(p for p in prem if is_categorical(p))
    atoms = {a for a, _ in F.literals(c)}
    return [len(atoms & set(F.atoms(p))) for p in (prem[0], prem[-1], cat)]


def _ent_item(*, ps: PremiseSet, cand: Cand, cell: str, set_id: str, base_hash: str, is_base: bool, tier: str,
              kind: str, extra_params: dict[str, Any]):
    task = EntailmentTask(ps.premises, cand.c, "YN")
    prompt = A.render_machine_facts(task)
    gt = {**truth(task), "countermodels": cand.k, "n_models": ps.n_models}
    params = {"set_kind": kind, "rho": cand.rho, "countermodels": cand.k, "n_models": ps.n_models,
              "kappa": cand.kappa, "kappa_flips": ps.n_flips, "kappa_inconsistent_flips": cand.kappa_inconsistent,
              "eta_first_countermodel": cand.eta, "etr_endorses": None if cand.etr is None else bool(cand.etr),
              "freq": cand.freq, "negated_literal_first": F.literals(cand.c)[0][1] is False,
              "overlap_first_last_categorical": _overlaps(cand.c, ps.premises), "atoms": N_ATOMS,
              "premises": len(ps.premises), "words": len(F.render(cand.c, False).split()),
              "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME, **extra_params,
              "controlled": "premises; conclusion form (two-literal disjunction, exactly one literal negated), polarity and word count",
              "varied": "the conclusion, chosen to set rho (and, in the 2x2 sets, kappa)"}
    eta = "none (entailed)" if cand.eta is None else str(cand.eta)
    return make_item(vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="ENT", framing="machine facts",
                     prompt=prompt, answer_format=A.ENT_YN_FORMAT, task=task, ground_truth=gt,
                     specs=A.ent_members(with_etr=True), channel=A.ENT_CHANNEL, seed=ps.bseed, tier=tier,
                     generator=__name__, base_hash=base_hash, source_hash=None if is_base else base_hash, pair_id=set_id,
                     params=params,
                     notes=f"Counter-model rarity: rho = {cand.k}/{ps.n_models}, kappa = {cand.kappa:.3f}, eta = {eta}.",
                     cell_note=f"Cell {cell}: SAMPLE-m endorses with probability (1 - rho)^m = (1 - {cand.rho:.4f})^m.")


def rho_set_items(ps: PremiseSet, pick: dict[str, Cand], tier: str) -> list:
    set_id = f"{set_hash(ps.bseed, 'ENT')}-ENT"
    base_hash = content_hash(EntailmentTask(ps.premises, pick["rho=0"].c, "YN"))
    return [_ent_item(ps=ps, cand=pick[lv], cell=f"ENT/{lv}", set_id=set_id, base_hash=base_hash, is_base=lv == "rho=0",
                      tier=tier, kind="rho", extra_params={"level": lv, "freq_band": list(ps.freq_band)})
            for lv in LEVELS]


def kappa_pair(rng, bseed: int, rho_name: str, prem_range, tries: int) -> tuple[PremiseSet, Cand, Cand] | None:
    target = K2_RHOS[rho_name]
    for _ in range(tries):
        found = draw_premise_set(rng, prem_range, 1)
        if found is None:
            continue
        prem, order, W, col, mask = found
        cands, n_flips = candidates(rng, prem, order, W, col, mask)
        at = [c for c in cands if math.isclose(c.rho, target)]
        lo = [c for c in at if c.kappa <= KAPPA_LO + 1e-12]
        hi = [c for c in at if c.kappa >= KAPPA_HI - 1e-12]
        if not lo or not hi:
            continue
        best = min(itertools.product(lo, hi), key=lambda p: abs(p[0].eta - p[1].eta))
        ps = PremiseSet(bseed, prem, order, int(mask.sum()), n_flips)
        for c in best:
            c.etr = etr_endorses(prem, c.c)
        return ps, best[0], best[1]
    return None


def kappa_pair_items(ps: PremiseSet, rho_name: str, lo: Cand, hi: Cand, tier: str) -> list:
    set_id = f"{set_hash(ps.bseed, 'K2')}-ENT2x2"
    base_hash = content_hash(EntailmentTask(ps.premises, lo.c, "YN"))
    return [_ent_item(ps=ps, cand=c, cell=f"ENT-2x2/{rho_name}/kappa={k}", set_id=set_id, base_hash=base_hash,
                      is_base=k == "lo", tier=tier, kind="2x2", extra_params={"level": rho_name, "kappa_cell": k})
            for k, c in (("lo", lo), ("hi", hi))]


# --- SAT ------------------------------------------------------------------------------------------------


def sat_bin(s: int) -> str | None:
    for name, (lo, hi) in SAT_BINS.items():
        if s >= lo and (hi is None or s < hi):
            return name
    return None


def sat_item(cnf, s: int, bseed: int, tier: str, walk_runs: int):
    task = SatTask(cnf)
    b = sat_bin(s)
    set_id = f"{set_hash(bseed, 'SAT')}-SAT"
    specs = A.sat_members(85, walk_runs=walk_runs) + [("H SAMPLE-64", "SAMPLE-m", {"m": 64})]
    prompt = render_textbook(cnf)
    params = {"n": cnf.n, "m": cnf.m, "alpha": cnf.m / cnf.n, "n_solutions": s, "log2_solutions": round(math.log2(s), 4),
              "solution_density": s / 2 ** cnf.n, "s_bin": b, "prompt_tokens": tokens.count(prompt),
              "tokenizer_proxy": tokens.PROXY_NAME,
              "controlled": "n = 20, alpha = 4.0, every variable used, satisfiable",
              "varied": "the solution count s (log2 bins)"}
    return make_item(vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"SAT/{b}", domain="SAT",
                     framing="CNF textbook", prompt=prompt, answer_format=A.SAT_FORMAT, task=task,
                     ground_truth={**truth(task), "n_solutions": s}, specs=specs, channel=A.SAT_CHANNEL, seed=bseed,
                     tier=tier, generator=__name__, base_hash=content_hash(task), source_hash=None, pair_id=set_id,
                     params=params,
                     notes=f"Solution-count dose: s = {s} of 2^{cnf.n}; SAMPLE-m: P(SAT) = 1 - (1 - s/2^n)^m.",
                     cell_note=f"Cell SAT/{b} (s = {s}).")


# --- generation ------------------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, domains: list[str] | None = None,
             prem_range: list[int] = (4, 5), set_tries: int = 400, per_level: int = 3, pool_factor: int = 5,
             max_pool_factor: int = 10,
             max_combos: int = 243, pair_tries: int = 2000, walk_runs: int = 30,
             max_attempts: int = 2000) -> tuple[list, dict]:
    """per_cell counts items per cell: per_cell rho-sets (one item in each rho cell); per_cell
    2x2 pairs per rho level; per_cell SAT formulas per solution-count bin."""
    per_cell = per_cell or TIERS[tier].default_per_cell
    prem_range = tuple(prem_range)
    stats = GenStats()
    extra: dict[str, Any] = {}
    items: list = []
    attempt = 0

    def next_seed() -> int:
        nonlocal attempt
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        return bseed

    for domain in (domains or DOMAINS):
        if domain == "ENT":
            pool: list[PremiseSet] = []
            tried = 0

            def grow(pool: list[PremiseSet], size: int) -> None:
                nonlocal tried
                while len(pool) < size:
                    tried += 1
                    if tried > max_attempts:
                        raise RuntimeError(f"A/H E6 ENT: pool {len(pool)}/{size} after {max_attempts} attempts")
                    bseed = next_seed()
                    ps = rho_set(rng_for(bseed, "AH-E6-RHO"), bseed, prem_range, set_tries, per_level)
                    if ps is None:
                        stats.reject("ENT: no premise set with all six rho levels in one FREQ band from this seed")
                        continue
                    pool.append(ps)

            grow(pool, pool_factor * per_cell)
            sel_rng = rng_for(base_seed(tier, seed, 0), "AH-E6-SELECT")
            while True:
                chosen, decor, stage = select_decorrelated(pool, per_cell, max_combos, sel_rng)
                bad = {v: decor[v] for v in ENFORCED if abs(decor[v]) >= MAX_ABS_CORR}
                if not bad or per_cell < ENFORCE_MIN_SETS or len(pool) >= max_pool_factor * per_cell:
                    break
                grow(pool, len(pool) + per_cell)  # the pool misses the target: draw per_cell more sets
            extra["decorrelation"] = {"pool": len(pool), "selected": len(chosen), "non_entailed_items": 5 * len(chosen),
                                      "corr_rho_with": decor, "enforced": list(ENFORCED), "max_abs": MAX_ABS_CORR,
                                      "selection_stage": stage, "met": not bad}
            if bad and per_cell >= ENFORCE_MIN_SETS:
                raise RuntimeError(f"A/H E6 ENT: selection left |corr(rho, x)| >= {MAX_ABS_CORR}: {bad} "
                                   f"(pool {len(pool)}); raise max_pool_factor or per_level")
            for ps, pick in chosen:
                set_items = rho_set_items(ps, pick, tier)
                problems = check_set(set_items) + [f"{it.cell} does not discriminate" for it in set_items if not A.discriminates(it)]
                if problems:
                    raise RuntimeError(f"A/H E6 ENT set {ps.bseed}: {problems}")
                items += set_items
                stats.accepted += 1
        elif domain == "ENT-2x2":
            for rho_name in K2_RHOS:
                made = tried = 0
                while made < per_cell:
                    tried += 1
                    if tried > max_attempts:
                        raise RuntimeError(f"A/H E6 2x2 {rho_name}: {made}/{per_cell} after {max_attempts} attempts")
                    bseed = next_seed()
                    found = kappa_pair(rng_for(bseed, "AH-E6-KAPPA"), bseed, rho_name, prem_range, pair_tries)
                    if found is None:
                        stats.reject(f"ENT-2x2 {rho_name}: no kappa-lo/hi pair from this seed")
                        continue
                    set_items = kappa_pair_items(found[0], rho_name, found[1], found[2], tier)
                    problems = check_set(set_items) + [f"{it.cell} does not discriminate" for it in set_items if not A.discriminates(it)]
                    if problems:
                        stats.reject(f"ENT-2x2: {problems[0][:70]}")
                        continue
                    items += set_items
                    made += 1
                    stats.accepted += 1
        elif domain == "SAT":
            need = {b: per_cell for b in SAT_BINS}
            names = tuple(fixed_width_names("x", SAT_N))
            tried = 0
            while any(need.values()):
                tried += 1
                if tried > max_attempts:
                    raise RuntimeError(f"A/H E6 SAT: bins still needed {need} after {max_attempts} attempts")
                bseed = next_seed()
                cnf = S.random_ksat(SAT_N, SAT_M, 3, rng_for(bseed, "AH-E6-SAT"), names)
                if len(cnf.used_vars()) != SAT_N:
                    stats.reject("SAT: an unused variable")
                    continue
                s = S.count_solutions(cnf)
                b = sat_bin(s) if s else None
                if b is None:
                    stats.reject("SAT: unsatisfiable")
                    continue
                if not need[b]:
                    stats.reject(f"SAT: bin {b} full")
                    continue
                it = sat_item(cnf, s, bseed, tier, walk_runs)
                problems = check_set([it]) + ([] if A.discriminates(it) else ["does not discriminate"])
                if problems:
                    stats.reject(f"SAT: {problems[0][:70]}")
                    continue
                items.append(it)
                need[b] -= 1
                stats.accepted += 1
        else:
            raise ValueError(f"unknown domain {domain!r}")
    return items, {**stats.to_json(), **extra}


# --- set invariants -------------------------------------------------------------------------------------


def _is_one_negated_disjunction(c) -> bool:
    if c[0] != "or" or len(c[1]) != 2 or any(g[0] != "lit" for g in c[1]):
        return False
    lits = F.literals(c)
    return lits[0][0] != lits[1][0] and sorted(s for _, s in lits) == [False, True]


def recompute(prem: tuple, c) -> dict[str, Any]:
    """rho, kappa and eta by the truth-table path (formula.models), independent of the numpy one."""
    order = F.atoms_of(prem)
    ms = F.models(list(prem), order)
    k = sum(1 for w in ms if not F.evaluate(c, w))
    flips = literal_flips(prem)
    hits = 0
    for i, j in flips:
        misread = [(_flip_nth(p, j) if q == i else p) for q, p in enumerate(prem)]
        ms2 = F.models(misread, order)
        hits += all(F.evaluate(c, w) for w in ms2)
    eta = run("entailment", "CASE-SPLIT", EntailmentTask(prem, c, "YN"), {"b": 2 ** N_ATOMS + 1}).trace_features.get("first_countermodel")
    return {"n_models": len(ms), "countermodels": k, "kappa": hits / len(flips), "eta": eta}


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    if items[0].domain == "SAT":
        if len(items) != 1:
            return [f"a SAT set is one formula, got {len(items)} items"]
        it = items[0]
        cnf = load_task(it.instance).cnf
        if (cnf.n, cnf.m) != (SAT_N, SAT_M) or len(cnf.used_vars()) != SAT_N:
            errs.append(f"n, m, used = {cnf.n}, {cnf.m}, {len(cnf.used_vars())}")
        s = it.ground_truth["n_solutions"]
        if not it.ground_truth["satisfiable"] or s < 1:
            errs.append("not satisfiable")
        elif it.cell != f"SAT/{sat_bin(s)}":
            errs.append(f"s = {s} is not in the bin of cell {it.cell}")
        return errs
    tasks = [load_task(it.instance) for it in items]
    prem = tasks[0].premises
    if any(t.premises != prem for t in tasks):
        return ["conclusions do not share one premise set"]
    if len(F.atoms_of(prem)) != N_ATOMS:
        errs.append(f"premises mention {len(F.atoms_of(prem))} atoms, not {N_ATOMS}")
    canon = {repr(F.canonical(p)) for p in prem}
    words = set()
    for it, t in zip(items, tasks):
        c = t.probe
        if not _is_one_negated_disjunction(c):
            errs.append(f"{it.cell}: the conclusion is not a two-literal disjunction with one negated literal")
            continue
        if repr(F.canonical(c)) in canon:
            errs.append(f"{it.cell}: the conclusion is a premise")
        words.add(len(F.render(c, False).split()))
        r = recompute(prem, c)
        if r["n_models"] not in MOD_SIZES or r["n_models"] != it.ground_truth["n_models"]:
            errs.append(f"{it.cell}: |Mod(P)| = {r['n_models']} (stored {it.ground_truth['n_models']})")
        if r["countermodels"] != it.ground_truth["countermodels"] or not math.isclose(it.params["rho"], r["countermodels"] / r["n_models"]):
            errs.append(f"{it.cell}: counter-models {r['countermodels']} != stored")
        if not math.isclose(r["kappa"], it.params["kappa"]):
            errs.append(f"{it.cell}: kappa {r['kappa']} != stored {it.params['kappa']}")
        if r["eta"] != it.params["eta_first_countermodel"]:
            errs.append(f"{it.cell}: eta {r['eta']} != stored {it.params['eta_first_countermodel']}")
        if it.ground_truth["follows"] != (r["countermodels"] == 0):
            errs.append(f"{it.cell}: ground truth disagrees with the counter-model count")
        level = level_of(it.params["rho"])
        if level != it.params["level"]:
            errs.append(f"{it.cell}: rho {it.params['rho']} is not level {it.params['level']}")
        etr = it.predictions.get("B4 ETR", {}).get("answer")
        if it.params["etr_endorses"] is not None and it.params["etr_endorses"] != (etr == "YES"):
            errs.append(f"{it.cell}: recorded ETR verdict differs from the B4 ETR row")
        if it.params["freq"] != freq_score(t, c):
            errs.append(f"{it.cell}: FREQ {it.params['freq']} != {freq_score(t, c)}")
    if len(words) > 1:
        errs.append(f"conclusion word counts differ: {sorted(words)}")
    kind = items[0].params["set_kind"]
    if kind == "rho":
        if [it.cell for it in items] != [f"ENT/{lv}" for lv in LEVELS]:
            errs.append(f"cells {[it.cell for it in items]}")
        freqs = [it.params["freq"] for it in items]
        if max(freqs) - min(freqs) > 1:
            errs.append(f"FREQ not matched within +-1: {freqs}")
    else:
        if len(items) != 2 or {it.params["kappa_cell"] for it in items} != {"lo", "hi"}:
            return errs + ["a 2x2 set is one kappa-lo and one kappa-hi conclusion"]
        if len({it.params["rho"] for it in items}) != 1 or not math.isclose(items[0].params["rho"], K2_RHOS[items[0].params["level"]]):
            errs.append("the two conclusions are not at the set's rho")
        for it in items:
            lo = it.params["kappa_cell"] == "lo"
            if (it.params["kappa"] > KAPPA_LO + 1e-12) if lo else (it.params["kappa"] < KAPPA_HI - 1e-12):
                errs.append(f"{it.cell}: kappa {it.params['kappa']} outside its cell")
    return errs
