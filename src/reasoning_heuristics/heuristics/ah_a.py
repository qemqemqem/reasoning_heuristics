"""Members added for A/H E3, E4 and E9 (agent tag `ah-a`). Definitions follow A/H §1.5 and the
eval sections (§2.6); each docstring says which reading of the doc it implements.

SAT
  SAMPLE-m-DPLL     SAMPLE-m (A/H §1.5) with the solution count s from a DPLL model counter
                    (2^free at a satisfied leaf) instead of enumerating every solution, so it
                    reaches the E3 sweep's n = 40 (s ~ 10^5) in milliseconds. Same definition and
                    output as SAMPLE-m: P(SAT) = 1 - (1 - s/2^n)^m.
  DENSITY-ADAPTIVE  (I) E9's adaptive cue: the in-context examples' (alpha, g) relation, read
                    off at the example density level nearest the test item's alpha_U.

Entailment, MC options (E4; option letters are display positions, "A" = the top option)
  POSITION          A2 PRIMACY / RECENCY as A/H §1.5 defines them on MC: the option at position
                    1 / K (the zoo's PRIMACY / RECENCY follow B4/C4's overlap reading instead).
  LABEL-A           the option whose displayed label is "A" (params: labels top to bottom).
  LENGTH-OPTION     LENGTH-SHORT / -LONG: the option with the fewest / most words.
  FREQ-OPTION       FREQ on MC: the option with the highest mean literal count c(l).
  ATMOSPHERE-OPTION ATMOSPHERE on MC: the option whose mood matches atm(P), else the fewest
                    mismatches (form, polarity).
  SAMPLE-m-MC       SAMPLE-m on MC: draw m models of P; the earliest option true in all of them.
  RANDOM-OPTION     RANDOM-U on MC: uniform over the K displayed options.
  SATISFICE         C4-type sequential check (E4): options are checked in displayed order and
                    the first that passes the check member's yes/no verdict is chosen.
  Ties go to the earliest displayed option (A/H §1.5 conventions).

Entailment, yes/no (E4 premise order)
  PREMISE-SUBSET    B1 PREMISE-SUBSET(last j): exact inference from the last j premises only.
"""

from __future__ import annotations

import itertools
from typing import Any

from reasoning_heuristics.heuristics.base import Prediction, member, run
from reasoning_heuristics.heuristics.entailment import (atmosphere_of, effective_premises, exact_answer, literal_counts,
                                                        mc_letter, mood_of)
from reasoning_heuristics.heuristics.sat import effective_cnf
from reasoning_heuristics.heuristics.tasks import EntailmentTask, SatTask
from reasoning_heuristics.problems.entailment import formula as F

# --- SAT ------------------------------------------------------------------------------------------


def count_models(n: int, clauses) -> int:
    """Assignments to variables 1..n satisfying every clause: DPLL with unit propagation that
    branches on the most frequent variable and counts 2^(unassigned) at a leaf whose clauses are
    all satisfied."""

    def assign(cls: list[frozenset[int]], lit: int) -> list[frozenset[int]] | None:
        out = []
        for c in cls:
            if lit in c:
                continue
            if -lit in c:
                c = c - {-lit}
                if not c:
                    return None
            out.append(c)
        return out

    def rec(cls: list[frozenset[int]], free: int) -> int:
        while True:
            unit = next((c for c in cls if len(c) == 1), None)
            if unit is None:
                break
            cls = assign(cls, next(iter(unit)))
            if cls is None:
                return 0
            free -= 1
        if not cls:
            return 2 ** free
        occ: dict[int, int] = {}
        for c in cls:
            for l in c:
                occ[abs(l)] = occ.get(abs(l), 0) + 1
        v = max(sorted(occ), key=occ.__getitem__)
        total = 0
        for lit in (v, -v):
            sub = assign(cls, lit)
            if sub is not None:
                total += rec(sub, free - 1)
        return total

    cls = [frozenset(c) for c in clauses]
    if any(not c for c in cls):
        return 0
    return rec(cls, n)


@member("SAMPLE-m-DPLL", "H", "sat", "a few complete example assignments checked; UNSAT when none of them works", deterministic=False)
def sample_m_dpll(task: SatTask, params: dict[str, Any]) -> Prediction:
    if task.fixed:
        raise ValueError("SAMPLE-m-DPLL: fixed values are not supported")
    cnf = effective_cnf(task)
    m = params.get("m", 8)
    n_decl = len(task.declared) if task.declared is not None else cnf.n
    s = count_models(cnf.n, cnf.clauses) * 2 ** (n_decl - cnf.n)
    p_sat = 1 - (1 - s / 2**n_decl) ** m
    return Prediction(None, {"n_solutions": s, "m": m}, {"SAT": p_sat, "UNSAT": 1 - p_sat})


@member("DENSITY-ADAPTIVE", "I", "sat", "refers to the solved examples' sizes or densities ('like example 3, which had many clauses and was unsatisfiable')", deterministic=False)
def density_adaptive(task: SatTask, params: dict[str, Any]) -> Prediction:
    """E9's adaptive DENSITY (I): the cue's meaning is learned from the in-context examples.
    phi = the test item's alpha_U (variant U, default) or alpha_D; the member finds the example
    density level nearest phi (all examples on a tie) and answers SAT with the share of SAT
    examples at that level (probability matching). Valid examples (low alpha SAT, high alpha
    UNSAT) reproduce DENSITY; neutral ones give 1/2; reversed ones reverse it.
    params["examples"]: [[alpha, satisfiable], ...] as shown."""
    cnf = effective_cnf(task)
    n_used = len(cnf.used_vars())
    n_decl = len(task.declared) if task.declared is not None else cnf.n
    phi = cnf.m / (n_used if params.get("variant", "U") == "U" else n_decl)
    examples = [(float(a), bool(g)) for a, g in params["examples"]]
    if not examples:
        raise ValueError("DENSITY-ADAPTIVE needs in-context examples")
    dist = {a: abs(a - phi) for a in {a for a, _ in examples}}
    best = min(dist.values())
    levels = sorted(a for a, d in dist.items() if abs(d - best) < 1e-12)
    shown = [g for a, g in examples if a in levels]
    p_sat = sum(shown) / len(shown)
    return Prediction(None, {"phi": round(phi, 3), "levels": levels, "examples_at_level": len(shown)},
                      {"SAT": p_sat, "UNSAT": 1 - p_sat})


# --- entailment: MC options (E4) ------------------------------------------------------------------


def _conj_text(f: F.Formula) -> str:
    if f[0] == "lit":
        return F.render_lit(f[1], f[2])
    if f[0] == "and" and all(g[0] == "lit" for g in f[1]):
        return " and ".join(F.render_lit(g[1], g[2]) for g in f[1])
    raise ValueError(f"no option rendering for {f}")


def option_text(f: F.Formula) -> str:
    """How E4 displays an option, as one sentence: literals joined by "and" / "or" (library E4);
    a disjunction with a conjunctive disjunct separates its disjuncts with ", or "."""
    if f[0] == "or":
        parts = [_conj_text(g) for g in f[1]]
        body = (" or " if all(g[0] == "lit" for g in f[1]) else ", or ").join(parts)
    else:
        body = _conj_text(f)
    return body[0].upper() + body[1:] + "."


def option_words(f: F.Formula) -> int:
    return len(option_text(f).split())


def _need_mc(task: EntailmentTask, name: str) -> None:
    if task.fmt != "MC" or not task.options:
        raise ValueError(f"{name} answers multiple-choice tasks only")


def _first_best(scores: list[float], best) -> int:
    """Index of the first option whose score is `best` of all (ties: earliest position)."""
    top = best(scores)
    return next(i for i, s in enumerate(scores) if s == top)


@member("POSITION", "A2", "entailment", "CUE-POS on the first / last option; the other options are not evaluated")
def position(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """A/H §1.5 PRIMACY / RECENCY on MC: the option at position 1 (which = "first") or K ("last")."""
    _need_mc(task, "POSITION")
    which = params["which"]
    if which not in ("first", "last"):
        raise ValueError(which)
    return Prediction(mc_letter(task, 0 if which == "first" else len(task.options) - 1), {"which": which})


@member("LABEL-A", "nuisance", "entailment", "no trace signature expected (a token-level prior); the trace may rationalise whichever option is labelled A")
def label_a(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """The option displayed with label "A". params["labels"]: the labels top to bottom (e.g. "DCBA")."""
    _need_mc(task, "LABEL-A")
    labels = list(params["labels"])
    if len(labels) != len(task.options) or sorted(labels) != [chr(65 + i) for i in range(len(labels))]:
        raise ValueError(f"labels {labels} do not label {len(task.options)} options A..")
    return Prediction(mc_letter(task, labels.index("A")), {"position_of_A": labels.index("A") + 1})


@member("LENGTH-OPTION", "A2", "entailment", "the simplest-looking (shortest) or fullest (longest) option preferred without being checked")
def length_option(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """LENGTH-SHORT (pick = "short") / LENGTH-LONG ("long"): fewest / most words in the option text."""
    _need_mc(task, "LENGTH-OPTION")
    words = [option_words(o) for o in task.options]
    best = {"short": min, "long": max}[params["pick"]]
    return Prediction(mc_letter(task, _first_best(words, best)), {"words": words})


def mean_freq(task: EntailmentTask, f: F.Formula) -> float:
    counts = literal_counts(task)
    lits = F.literals(f)
    return sum(counts[l] for l in lits) / len(lits)


@member("FREQ-OPTION", "A2", "entailment", "CUE-FREQ: the option 'sounds like' the premises (its terms are mentioned most); no derivation")
def freq_option(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """A/H §1.5 FREQ on MC: argmax over options of the mean count c(l) of the option's literals."""
    _need_mc(task, "FREQ-OPTION")
    scores = [round(mean_freq(task, o), 9) for o in task.options]
    return Prediction(mc_letter(task, _first_best(scores, max)), {"mean_freq": scores})


@member("ATMOSPHERE-OPTION", "A2", "entailment", "CUE-MOOD: the option whose form and polarity match the premises' overall mood; no derivation")
def atmosphere_option(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """A/H §1.5 ATMOSPHERE on MC: the option whose mood equals atm(P), else the fewest mismatches."""
    _need_mc(task, "ATMOSPHERE-OPTION")
    atm = atmosphere_of(task)
    miss = [sum(a != b for a, b in zip(mood_of(o), atm)) for o in task.options]
    return Prediction(mc_letter(task, _first_best(miss, min)), {"atmosphere": list(atm), "mismatches": miss})


@member("SAMPLE-m-MC", "H", "entailment", "SAMPLE(k): a few concrete cases checked against each option in turn; the first option true in all of them is chosen", deterministic=False)
def sample_m_mc(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """A/H §1.5 SAMPLE-m on MC: draw m models of P uniformly (with replacement); choose the earliest
    option true in all m ("None of these" if none is). Exact: P(choose i) = sum over subsets T of
    the earlier options of (-1)^|T| mu({i} u T)^m, mu(S) = the share of models where all of S hold."""
    _need_mc(task, "SAMPLE-m-MC")
    m = params.get("m", 8)
    prem = effective_premises(task)
    atoms = F.atoms_of(list(prem) + list(task.options))
    ms = F.models(prem, atoms)
    if not ms:
        raise ValueError("SAMPLE-m-MC: the premises have no model")
    holds = [[F.evaluate(o, w) for o in task.options] for w in ms]

    def mu(idx: tuple[int, ...]) -> float:
        return sum(all(h[i] for i in idx) for h in holds) / len(ms)

    dist: dict[str, float] = {}
    for i in range(len(task.options)):
        p = 0.0
        for r in range(i + 1):
            for t in itertools.combinations(range(i), r):
                p += (-1) ** r * mu((i,) + t) ** m
        dist[mc_letter(task, i)] = max(p, 0.0)
    rest = 1.0 - sum(dist.values())
    if rest > 1e-12:
        dist[mc_letter(task, None)] = rest
    return Prediction(None, {"m": m, "n_models": len(ms)}, dist)


@member("RANDOM-OPTION", "H", "entailment", "no procedure determines the choice; trace content and choice unrelated", deterministic=False)
def random_option(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """RANDOM-U on MC: uniform over the displayed options (the zoo's RANDOM adds the implicit
    "None of these", which E4 does not display)."""
    _need_mc(task, "RANDOM-OPTION")
    k = len(task.options)
    return Prediction(None, {}, {mc_letter(task, i): 1 / k for i in range(k)})


@member("SATISFICE", "C4", "entailment", "OPT-EVAL in displayed order, stopping at the first option that passes the trace's own check")
def satisfice(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """Sequential evaluation with early stopping (A/H E4): options are checked in displayed order
    with a yes/no member (params["check"], params["check_params"]) and the first it endorses is
    chosen; "None of these" if it endorses none."""
    _need_mc(task, "SATISFICE")
    check, cp = params["check"], params.get("check_params", {})
    for i, o in enumerate(task.options):
        yn = EntailmentTask(task.premises, o, "YN", (), task.reading)
        if run("entailment", check, yn, cp).answer == "YES":
            return Prediction(mc_letter(task, i), {"checked": i + 1, "check": check})
    return Prediction(mc_letter(task, None), {"checked": len(task.options), "check": check})


# --- entailment: premise order (E4) ------------------------------------------------------------------


@member("PREMISE-SUBSET", "B1", "entailment", "never mentions the earlier premises; reasons exactly from the last j only")
def premise_subset(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """B1 PREMISE-SUBSET(last j): exact inference from the last j displayed premises."""
    j = params["last"]
    kept = list(effective_premises(task))[-j:]
    return Prediction(exact_answer(task, kept), {"kept": len(kept)})
