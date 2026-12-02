"""ETR members, wrapping PyETR 1.0.0 (pinned in pyproject.toml).

    ETR-default  dif for yes/no: pyetr.inference.default_procedure_does_it_follow
                 dip for MC: pyetr.inference.default_inference_procedure, mapped to the
              MC option that is logically equivalent to PyETR's output ("None of these"
              if no option is)
    ETR-1p    one pass only: yes/no = step (1) of dif with no reversed retry; MC = step (1)
              of dip with no retry

Views (B4/C4 §1.1): atoms "subject:predicate" become unary predicates over constants,
`predicate(subject())`; other atoms become nullary predicates. No issue marks (nothing
in the English marks issue). Conditionals use rendering R1 `{B}^{A}` or R2 `{A B}^{A}`
(params["rendering"]); "iff" is `{A B, ~A ~B}`.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from pyetr import View
from pyetr.inference import basic_step, default_inference_procedure, default_procedure_does_it_follow
from pyetr.stateset import SetOfStates, State

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.entailment import cat_lits, is_categorical, mc_letter
from reasoning_heuristics.heuristics.tasks import EntailmentTask
from reasoning_heuristics.problems.entailment import formula as F

D = "entailment"
_IDENT = re.compile(r"^[a-z][a-z0-9]*$")


def pred_subj(atom: str) -> tuple[str, str | None]:
    """PyETR predicate and constant names for one of our atoms."""
    if "@" in atom:
        name, phrase = atom.split("@", 1)
        pred, subj = re.sub(r"[^a-z0-9]", "", phrase.lower()), re.sub(r"[^a-z0-9]", "", name.lower())
    elif ":" in atom:
        subj, pred = atom.split(":", 1)
    else:
        return f"p{atom}", None
    assert _IDENT.match(subj) and _IDENT.match(pred), atom
    return pred, subj


def atom_text(atom: str, positive: bool) -> str:
    pred, subj = pred_subj(atom)
    core = f"{pred}({subj}())" if subj else f"{pred}()"
    return core if positive else "~" + core


def _state(lits) -> str:
    return "".join(atom_text(a, s) for a, s in lits)


def view_text(f: F.Formula, rendering: str) -> str:
    if is_categorical(f):
        return "{" + _state(cat_lits(f)) + "}"
    op = f[0]
    if op == "or":
        return "{" + ",".join(_state(cat_lits(d)) for d in f[1]) + "}"
    if op == "if":
        a = cat_lits(f[1])
        # A disjunctive consequent ("E only if A or B", B4/C4 E5's closure) gives one state per disjunct.
        heads = [cat_lits(d) for d in f[2][1]] if f[2][0] == "or" else [cat_lits(f[2])]
        if rendering == "R1":
            return "{" + ",".join(_state(b) for b in heads) + "}^{" + _state(a) + "}"
        if rendering == "R2":
            return "{" + ",".join(_state(a + b) for b in heads) + "}^{" + _state(a) + "}"
        raise ValueError(rendering)
    if op == "iff":
        a, b = cat_lits(f[1]), cat_lits(f[2])
        return "{" + _state(a + b) + "," + _state([(x, not s) for x, s in a + b]) + "}"
    if op == "nand":
        return "{" + ",".join(_state([(x, not s)]) for d in f[1] for x, s in cat_lits(d)) + "}"
    raise ValueError(f"no ETR view for {op}")


def views(task: EntailmentTask, rendering: str) -> list[View]:
    return [View.from_str(view_text(p, rendering)) for p in task.premises]


def view_to_formula(v: View, atom_names: dict[str, str]) -> F.Formula | None:
    """A view's stage as a DNF formula over our atoms (None for verum/falsum).

    PyETR keeps states and atoms in frozensets, whose iteration order depends on the hash seed,
    so the literals of each state and the states themselves are put in canonical order (by atom
    label, positive first; states by their sorted literals)."""
    if v.is_verum or v.is_falsum:
        return None
    states = []
    for state in v.stage:
        lits = []
        for a in state:
            key = f"{a.predicate.name}({','.join(str(t) for t in a.terms)})"
            lits.append((atom_names[key], bool(a.predicate.verifier)))
        states.append(sorted(lits, key=lambda l: (l[0], not l[1])))
    if any(not s for s in states):
        return None
    states.sort(key=lambda s: [(a, not p) for a, p in s])
    disjuncts = [F.conj(*[F.lit(a, p) for a, p in s]) for s in states]
    return disjuncts[0] if len(disjuncts) == 1 else F.disj(*disjuncts)


def _atom_names(task: EntailmentTask) -> dict[str, str]:
    names = {}
    for a in F.atoms_of(list(task.premises) + ([task.probe] if task.probe else []) + list(task.options)):
        pred, subj = pred_subj(a)
        key = f"{pred}({subj})" if subj else f"{pred}()"
        if key in names and names[key] != a:
            raise ValueError(f"two atoms map to the same PyETR atom {key}")
        names[key] = a
    return names


def _one_pass_yn(vs: list[View], target: View) -> bool:
    g = basic_step(vs)
    out = g.suppose(
        View.with_restriction(stage=target.supposition, supposition=SetOfStates({State({})}),
                              dependency_relation=target.dependency_relation,
                              issue_structure=target.issue_structure, weights=None)
    ).query(target)
    return out == target


_CALLED = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?=\()")  # a predicate or constant name in view text


def _canonical_names(texts: tuple[str, ...]) -> tuple[str, ...]:
    """Rename predicates and constants bijectively, in order of first appearance across the texts."""
    names: dict[str, str] = {}
    return tuple(_CALLED.sub(lambda m: names.setdefault(m.group(0), f"n{len(names)}"), t) for t in texts)


def yn_verdict(procedure: str, premises: tuple[str, ...], probe: str) -> bool:
    """A yes/no verdict from view texts: "default" = default_procedure_does_it_follow, "1p" = one
    pass. Memoised on the problem up to renaming, so isomorphic items (B4/C4 E3's chains in every
    frame) run PyETR once; the verdicts do not depend on names."""
    return _yn_cached(procedure, _canonical_names(premises + (probe,)))


@lru_cache(maxsize=4096)
def _yn_cached(procedure: str, texts: tuple[str, ...]) -> bool:
    vs, target = [View.from_str(t) for t in texts[:-1]], View.from_str(texts[-1])
    if procedure == "default":
        return bool(default_procedure_does_it_follow(vs, target))
    if procedure == "1p":
        return bool(_one_pass_yn(vs, target))
    raise ValueError(procedure)


def _one_pass_dip(vs: list[View]) -> View:
    g = basic_step(vs)
    for i, v in enumerate(vs):
        g = g.factor(v.depose() if i == 0 else v)
    return View.get_verum() if (g.is_verum or g.is_falsum) else g


def _mc_from_view(task: EntailmentTask, out: View) -> tuple[str, str]:
    f = view_to_formula(out, _atom_names(task))
    if f is None:
        return mc_letter(task, None), "verum"
    for i, o in enumerate(task.options):
        if F.entails([f], o) and F.entails([o], f):
            return mc_letter(task, i), F.render(f)
    return mc_letter(task, None), F.render(f)


@member("ETR-default", "B4/C4", D, "premise-by-premise processing; keeps the cases sharing most literals with each premise; contradicted cases kept until the end; a second pass from the other end if the first is inconclusive")
def etr_default(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    """The default PyETR procedure for the task's format (dif for YN, dip for MC)."""
    rendering = params.get("rendering", "R1")
    if task.fmt == "YN":
        ok = yn_verdict("default", tuple(view_text(p, rendering) for p in task.premises), view_text(task.probe, rendering))
        return Prediction("YES" if ok else "NO", {"procedure": "default_procedure_does_it_follow", "rendering": rendering})
    if task.fmt == "MC":
        letter, text = _mc_from_view(task, default_inference_procedure(views(task, rendering)))
        return Prediction(letter, {"procedure": "default_inference_procedure", "output": text, "rendering": rendering})
    raise ValueError(task.fmt)


@member("ETR-1p", "B4/C4", D, "premise-by-premise processing in a single pass; no second pass")
def etr_one_pass(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    rendering = params.get("rendering", "R1")
    if task.fmt == "YN":
        ok = yn_verdict("1p", tuple(view_text(p, rendering) for p in task.premises), view_text(task.probe, rendering))
        return Prediction("YES" if ok else "NO", {"procedure": "one pass", "rendering": rendering})
    if task.fmt == "MC":
        letter, text = _mc_from_view(task, _one_pass_dip(views(task, rendering)))
        return Prediction(letter, {"procedure": "one pass", "output": text, "rendering": rendering})
    raise ValueError(task.fmt)
