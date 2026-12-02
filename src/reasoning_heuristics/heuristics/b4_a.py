"""B4/C4 members for the monadic fragment of E4 (issue-structure minimal pairs).

E4's quantified premises are stored as propositional groundings, so the validators' and the
zoo's exact machinery reads them unchanged (`EntailmentTask`):

    "Some of the A are B"          ("or", (and(n@A, n@B), and(w@A, w@B)))   restrictor A listed first
    "There is an A and there is a B"  ("and", (or(n@A, w@A), or(n@B, w@B)))
    "n is one of the A"            lit(n@A)

where n is the named individual (the subject of the categorical premise and of the probe) and w
is an anonymous witness. A domain of {n, w} decides every E4 question exactly (monadic, one
constant: a counter-model needs at most n plus one witness), and the tests check the grounding
against a brute force over every monadic structure on up to four individuals.

Members that need the quantified sentences read them back from that grounding
(`monadic_sentences`), and raise on any other premise shape:

    ETR-MONADIC  PyETR 1.0.0 on the quantified views. params: procedure "default"
                 (default_procedure_does_it_follow) or "1p" (one pass, no reversed retry, as
                 heuristics/etr.py's ETR-1p); issue "mapped" (B4/C4 §2.5 E4's pre-registered map:
                 the restrictor of the "some" sentence and the predicate of the categorical
                 sentence are at issue, `x*`) or "none" (v1's effective setting, ETR-noissue).
                 The control sentence "there is an A and there is a B" has no restrictor and no
                 marks. The probe carries no marks.
    CW-DCA       closed world with domain closure (the doc's "CW + domain closure", listed under
                 the label CW-MIN so its weight pools with CW-MIN's, as the library does): only the
                 named individuals exist, so every witness atom is false; exact entailment from there (X if that
                 is contradictory).
"""

from __future__ import annotations

import re
from typing import Any

from reasoning_heuristics.heuristics.base import Prediction, member
from reasoning_heuristics.heuristics.entailment import answer_from_premises
from reasoning_heuristics.heuristics.etr import yn_verdict
from reasoning_heuristics.heuristics.tasks import EntailmentTask
from reasoning_heuristics.problems.entailment import formula as F

D = "entailment"


def _split(atom: str) -> tuple[str, str]:
    if "@" not in atom:
        raise ValueError(f"not a monadic atom (individual@noun): {atom!r}")
    ind, noun = atom.split("@", 1)
    return ind, noun


def _lit(f: F.Formula) -> tuple[str, str]:
    if f[0] != "lit" or not f[2]:
        raise ValueError(f"expected a positive monadic literal, got {f!r}")
    return _split(f[1])


def named_individuals(task: EntailmentTask) -> set[str]:
    """Subjects of categorical premises and of the probe."""
    out = {_lit(p)[0] for p in task.premises if p[0] == "lit"}
    if task.probe is not None:
        out.add(_lit(task.probe)[0])
    if len(out) != 1:
        raise ValueError(f"E4 groundings name exactly one individual, found {sorted(out)}")
    return out


def monadic_sentences(task: EntailmentTask) -> list[tuple[str, str, str]]:
    """The quantified sentences behind a grounded E4 premise list, in presentation order:
    ("cat", individual, noun), ("some", restrictor, predicate) or ("exist2", noun1, noun2)."""
    (named,) = named_individuals(task)
    out = []
    for p in task.premises:
        if p[0] == "lit":
            out.append(("cat", *_lit(p)))
        elif p[0] == "or" and len(p[1]) == 2 and all(d[0] == "and" and len(d[1]) == 2 for d in p[1]):
            (i1, r1), (i1b, q1) = (_lit(x) for x in p[1][0][1])
            (i2, r2), (i2b, q2) = (_lit(x) for x in p[1][1][1])
            if not (i1 == i1b == named and i2 == i2b != named and (r1, q1) == (r2, q2) and r1 != q1):
                raise ValueError(f"not a grounded 'some' sentence: {p!r}")
            out.append(("some", r1, q1))
        elif p[0] == "and" and len(p[1]) == 2 and all(d[0] == "or" and len(d[1]) == 2 for d in p[1]):
            nouns = []
            for d in p[1]:
                (ia, na), (ib, nb) = (_lit(x) for x in d[1])
                if not (ia == named and ib != named and na == nb):
                    raise ValueError(f"not a grounded 'there is' sentence: {p!r}")
                nouns.append(na)
            out.append(("exist2", *nouns))
        else:
            raise ValueError(f"no monadic reading of premise {p!r}")
    return out


def _ident(word: str) -> str:
    out = re.sub(r"[^a-z0-9]", "", word.lower())
    if not out or not out[0].isalpha() or out in ("do",):
        raise ValueError(f"no PyETR identifier for {word!r}")
    return out


def monadic_views(task: EntailmentTask, issue: str) -> tuple[tuple[str, ...], str]:
    """PyETR view texts of the premises (with the issue map) and of the probe."""
    if issue not in ("mapped", "none"):
        raise ValueError(issue)
    star = "*" if issue == "mapped" else ""
    texts = []
    for kind, a, b in monadic_sentences(task):
        if kind == "cat":
            texts.append(f"{{{_ident(b)}({_ident(a)}(){star})}}")
        elif kind == "some":
            texts.append(f"∃x {{{_ident(a)}(x{star}){_ident(b)}(x)}}")
        else:
            texts.append(f"∃x ∃y {{{_ident(a)}(x){_ident(b)}(y)}}")
    ind, noun = _lit(task.probe)
    return tuple(texts), f"{{{_ident(noun)}({_ident(ind)}())}}"


@member("ETR-MONADIC", "B4/C4", D, "K15 WITNESS-ID: identifies the named individual with the 'some' witness when its predicate is the sentence's restrictor (issue-driven)")
def etr_monadic(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    if task.fmt != "YN":
        raise ValueError("ETR-MONADIC answers yes/no items only")
    procedure, issue = params["procedure"], params["issue"]
    premises, probe = monadic_views(task, issue)
    ok = yn_verdict(procedure, premises, probe)
    return Prediction("YES" if ok else "NO", {"procedure": procedure, "issue": issue, "views": list(premises)})


@member("CW-DCA", "B4", D, "K6 ABSENCE->FALSE over individuals: nobody but the named individual exists, so 'some A are B' is about them")
def cw_dca(task: EntailmentTask, params: dict[str, Any]) -> Prediction:
    named = named_individuals(task)
    atoms = F.atoms_of(list(task.premises) + [task.probe])
    witness = [a for a in atoms if _split(a)[0] not in named]
    prem = list(task.premises) + [F.lit(a, False) for a in witness]
    return Prediction(answer_from_premises(task, prem), {"absent": witness})
