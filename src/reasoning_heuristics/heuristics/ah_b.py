"""Open-format ("what follows?") entailment members for A/H E7, defined per A/H §1.5.

The zoo's cue and nuisance members for entailment answer yes/no and MC questions; E7's
ENT-OPEN items ask for every single-literal fact that must hold, so these are their OPEN
forms. Each answers with the sorted list of rendered literals (the scorer's form for
`ent_open_json`), or "NOTHING", and raises on any other format.

- ECHO (A1): the literals of the categorical premise (the last one if several); with no
  categorical premise, the literals of premise 1.
- FREQ-OPEN (A2): argmax over signed literals of their number of occurrences in the premises,
  all ties included; if a literal and its negation are both maximal, the first mentioned is kept.
- PRIMACY-OPEN / RECENCY-OPEN (A2): the literals occurring in premise 1 / the last premise
  (A/H §1.5: "OPEN: literal conjuncts of premise 1 / the last premise"; read as the literals the
  premise mentions, since a disjunctive premise has no literal conjuncts; a literal whose
  negation occurs earlier in the same premise is dropped, so the answer is consistent).
- NOISY-EXACT-OPEN (nuisance): the exact answer, then each entailed literal dropped w.p. p and
  each non-entailed literal (over the premises' atoms, both signs) added w.p. p, symmetric
  (A/H §1.5; contrast B1, omission only, and B4, commission only). The distribution puts
  (1 - p)^(2·atoms) on the exact answer ("_exact") and the rest on other.
- PERCEPTION-NOISE-OPEN (nuisance): exact on a misread instance, at most one event: a premise
  dropped (p_d each) or a literal occurrence's sign flipped (p_f each), renormalised over 0-1
  events, as the zoo's yes/no PERCEPTION-NOISE does. A misreading that makes the premises
  inconsistent entails every literal (`exact_answer`, the ground truth's reading).
- UP-k-OPEN (B1): the literals derived by k rounds of unit propagation from the stated facts
  over the premises' clause form, facts included.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.entailment import _flip_nth, cat_lits, effective_premises, exact_answer, is_categorical
from reasoning_heuristics.heuristics.tasks import EntailmentTask
from reasoning_heuristics.problems.entailment import formula as F

D = "entailment"


def _open(task: EntailmentTask) -> None:
    if task.fmt != "OPEN":
        raise ValueError(f"an OPEN-format member asked a {task.fmt} question")


def _render(lits) -> list[str] | str:
    out = sorted({F.render_lit(a, s) for a, s in lits})
    return out or "NOTHING"


def _consistent_first(lits: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """Keep each literal unless its negation was kept earlier."""
    kept: dict[str, bool] = {}
    for a, s in lits:
        kept.setdefault(a, s)
    return list(kept.items())


def answer_key_open(answer: list[str] | str) -> str:
    """The witness channel's key of an OPEN answer (`answers.answer_key` for entailment: str())."""
    return str(answer)


@member("ECHO", "A1", D, "the conclusion restates a premise (the stated fact) with no derivation")
def echo(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    _open(task)
    cats = [p for p in task.premises if is_categorical(p)]
    source = cats[-1] if cats else task.premises[0]
    lits = cat_lits(source) if cats else F.literals(source)
    return Prediction(_render(_consistent_first(lits)), {"echoed_premise": task.premises.index(source) + 1})


@member("FREQ-OPEN", "A2", D, "cites how often a literal is mentioned as the reason it holds")
def freq_open(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    _open(task)
    mentions = [l for p in task.premises for l in F.literals(p)]
    counts = Counter(mentions)
    top = max(counts.values())
    leaders = [l for l in dict.fromkeys(mentions) if counts[l] == top]
    return Prediction(_render(_consistent_first(leaders)), {"max_count": top})


@member("PRIMACY-OPEN", "A2", D, "no cases; the answer restates the first premise's terms")
def primacy_open(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    _open(task)
    return Prediction(_render(_consistent_first(F.literals(task.premises[0]))), {})


@member("RECENCY-OPEN", "A2", D, "no cases; the answer restates the last premise's terms")
def recency_open(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    _open(task)
    return Prediction(_render(_consistent_first(F.literals(task.premises[-1]))), {})


@member("NOISY-EXACT-OPEN", "nuisance", D, "the exact procedure with sporadic slips: an entailed fact left out or an unsupported one added", deterministic=False)
def noisy_exact_open(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    _open(task)
    p = params.get("p", 0.01)
    L = 2 * len(F.atoms_of(task.premises))
    q = (1 - p) ** L
    return Prediction(None, {"L": L, "P(exact)": round(q, 4)}, {"_exact": q, "_other": 1 - q})


@member("PERCEPTION-NOISE-OPEN", "nuisance", D, "a misquoted premise (dropped, or a sign flipped) that predicts which facts are wrong", deterministic=False)
def perception_noise_open(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    _open(task)
    p_d, p_f = params.get("p_d", 0.02), params.get("p_f", 0.01)
    prem = list(effective_premises(task))
    n_lits = sum(len(F.literals(x)) for x in prem)
    events: list[tuple[float, list]] = [((1 - p_d) ** len(prem) * (1 - p_f) ** n_lits, prem)]
    events += [(p_d, prem[:i] + prem[i + 1:]) for i in range(len(prem))]
    events += [(p_f, prem[:i] + [_flip_nth(x, j)] + prem[i + 1:]) for i, x in enumerate(prem) for j in range(len(F.literals(x)))]
    total = sum(w for w, _ in events)
    dist: Counter = Counter()
    for w, ps in events:
        # exact_answer ranges over the stated premises' atoms even when a dropped premise was an atom's only mention
        dist[answer_key_open(exact_answer(task, ps))] += w / total
    return Prediction(None, {"p_d": p_d, "p_f": p_f, "events": len(events)}, dict(dist))


@member("UP-k-OPEN", "B1", D, "a derivation chain by unit propagation from the stated facts; stops after k rounds; reports what it derived")
def up_k_open(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    _open(task)
    k = params["k"]
    clauses = [c for p in effective_premises(task) for c in F.clauses_of(p)]
    known: dict[str, bool] = {}
    for c in clauses:
        if len(c) == 1:
            (a, s), = c
            known.setdefault(a, s)
    rounds = 0
    for _ in range(k):
        new = {}
        for c in clauses:
            if any(known.get(a) == s for a, s in c):
                continue
            open_l = [(a, s) for a, s in c if a not in known]
            if len(open_l) == 1:
                new.setdefault(open_l[0][0], open_l[0][1])
        if not new:
            break
        known.update(new)
        rounds += 1
    return Prediction(_render(known.items()), {"derived": len(known), "rounds": rounds})
