"""Shared pieces of the B1/G E1-E3 generators (tag b1-a): atom pools, the renderer and its parser,
the prompt template, the three-way channel, member lists and small statistics.

The vertical has no `b1_common.py` yet (another agent builds B1/G E4-E6 at the same time), so
these helpers live here; a later pass can consolidate.

Atoms are "the <colour> <object> is <state>" (B1/G §0.3), drawn from closed pools. The colours
are split in two halves by position: the dev split (smoke and dev tiers) draws from one half, the
test split from the other, so no atom string is shared between splits. Objects and their states
are shared. Every colour and object is one proxy token, so swapping atoms keeps token counts.

The prompt is the question library's (B1/G questions file): a preamble, the numbered premises,
the question, and the three-way instruction with a final `ANSWER:` line. The query can come first
(E3 Q cells), with the same text moved.
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from reasoning_heuristics.evals.scoring import TFU_FORMAT
from reasoning_heuristics.generators.common import Channel, witness_channel
from reasoning_heuristics.heuristics import b1_a as M  # noqa: F401  (registers the three-way members)
from reasoning_heuristics.heuristics.tasks import EntailmentTask
from reasoning_heuristics.problems.entailment import formula as F

ANSWER_FORMAT = TFU_FORMAT
ANSWERS = M.ANSWERS

COLOURS = ("red blue green gold purple black silver white orange pink brown grey yellow violet amber cyan "
           "teal navy olive maroon beige ivory coral crimson indigo khaki lilac mauve ochre plum rust tan").split()
OBJECTS = {
    "fan": "running", "door": "open", "tap": "dripping", "bell": "ringing", "clock": "stopped", "flag": "raised",
    "valve": "shut", "box": "full", "alarm": "armed", "pump": "working", "lamp": "on", "gate": "locked",
    "light": "flashing", "motor": "humming", "kettle": "boiling", "window": "cracked", "drawer": "jammed",
    "screen": "glowing", "switch": "flipped", "heater": "warm", "hatch": "sealed", "siren": "wailing",
    "kite": "flying", "drum": "beating",
}

# Template items (E2) are isomorphic across splits by design, so their split is by lexicon (B4/C4's
# mechanism): an atom is used in a split only if its subject ("<colour> <object>") and its state both
# lie in that split's partition of `lexicon.partition_of_word` (20/80 dev/test).
LEXICON_PAIRS = list(OBJECTS.items()) + [
    ("box", "covered"), ("crate", "marked"), ("jar", "labelled"), ("barrel", "full"), ("tank", "full"),
    ("lamp", "on"), ("screen", "on"), ("rope", "tied"), ("sack", "tied"), ("sail", "wet"), ("towel", "dry"),
    ("radio", "silent"), ("wheel", "spinning"), ("beacon", "blinking"), ("battery", "charged"), ("tent", "striped"),
    ("bottle", "upright"), ("post", "upright"), ("lid", "tight"), ("table", "shaking"), ("shutter", "ajar"),
    ("cart", "covered"), ("tape", "sticky"), ("rug", "rolled"), ("ladder", "straight"), ("mat", "dry"),
]


def lexicon_atoms(split: str) -> list[str]:
    from reasoning_heuristics.lexicon import partition_of_word

    out = []
    for obj, state in LEXICON_PAIRS:
        if partition_of_word(state) != split:
            continue
        for c in COLOURS:
            if partition_of_word(f"{c} {obj}") == split:
                out.append(f"{c} {obj}:{state}")
    return sorted(set(out))


PREAMBLE = "Below are some facts and rules. Assume they are all true and that nothing else is known."
INSTRUCTION = ("Answer TRUE if the premises guarantee it, FALSE if the premises guarantee that it is not the case, "
               "or UNDETERMINED if the premises do not settle it. Think as carefully as you need to, then end your "
               "response with a final line of the form `ANSWER: TRUE`, `ANSWER: FALSE` or `ANSWER: UNDETERMINED`.")


def colours_for(split: str) -> list[str]:
    if split == "dev":
        return COLOURS[0::2]
    if split == "test":
        return COLOURS[1::2]
    raise ValueError(split)


def atom(colour: str, obj: str) -> str:
    return f"{colour} {obj}:{OBJECTS[obj]}"


def atom_parts(a: str) -> tuple[str, str]:  # noqa: D401  (colour, object)
    subject = a.split(":", 1)[0]
    colour, obj = subject.split(" ", 1)
    return colour, obj


class AtomPool:
    """Fresh atoms in a random order from one split's colours x every object (or a subset), or from
    the split's lexicon partition (`lexicon=True`). No two atoms of one pool share a subject."""

    def __init__(self, rng: np.random.Generator, split: str, objects: list[str] | None = None,
                 colours: list[str] | None = None, lexicon: bool = False):
        if lexicon:
            self.atoms = lexicon_atoms(split)
        else:
            cols = colours if colours is not None else colours_for(split)
            objs = objects if objects is not None else list(OBJECTS)
            self.atoms = [atom(c, o) for c in cols for o in objs]
        rng.shuffle(self.atoms)
        self.used: set[str] = set()
        self.subjects: set[str] = set()

    def take(self, avoid: set[str] | None = None) -> str:
        for a in self.atoms:
            subject = a.split(":", 1)[0]
            if a not in self.used and subject not in self.subjects and (avoid is None or a not in avoid):
                self.used.add(a)
                self.subjects.add(subject)
                return a
        raise ValueError("atom pool exhausted")

    def reserve(self, a: str) -> str:
        if a in self.used:
            raise ValueError(f"atom {a} already used")
        self.used.add(a)
        return a


# --- formulas for the premise forms (B1/G §0.2) --------------------------------------------------------


def lit(a: str, positive: bool = True) -> F.Formula:
    return ("lit", a, positive)


def rule(body: list[F.Formula], head: F.Formula) -> F.Formula:
    """'If B1 (and B2 ...), then H.' (H a literal or a disjunction of literals)."""
    return ("if", body[0] if len(body) == 1 else ("and", tuple(body)), head)


def disj(*ds: F.Formula) -> F.Formula:
    return ("or", tuple(ds))


def xor(c1: F.Formula, c2: F.Formula) -> F.Formula:
    """'Either C1, or else C2 (but not both).'"""
    return ("and", (("or", (c1, c2)), ("nand", (c1, c2))))


def clause_premise(lits: list[tuple[str, bool]]) -> F.Formula:
    """A clause in the library's surface forms: all positive -> a disjunction; all negative ->
    'it is not the case that ... are all true'; mixed -> 'if <negated atoms>, then <positives>'."""
    pos = [lit(a, True) for a, s in lits if s]
    negs = [lit(a, True) for a, s in lits if not s]
    if not negs:
        return ("or", tuple(pos))
    if not pos:
        return ("nand", tuple(negs))
    head = pos[0] if len(pos) == 1 else ("or", tuple(pos))
    return rule(negs, head)


# --- rendering ------------------------------------------------------------------------------------------


def render_lit(l: F.Formula) -> str:
    return F.render_lit(l[1], l[2])


def _cap(s: str) -> str:
    return s[0].upper() + s[1:]


def _conj(fs: tuple) -> str:
    return " and ".join(render_lit(f) for f in fs)


def sentence(p: F.Formula) -> str:
    """One premise as a sentence, in the question library's wording."""
    op = p[0]
    if op == "lit":
        return _cap(render_lit(p)) + "."
    if op == "if":
        body = render_lit(p[1]) if p[1][0] == "lit" else _conj(p[1][1])
        head = p[2]
        if head[0] == "lit":
            tail = render_lit(head)
        elif head[0] == "or" and len(head[1]) == 2:
            tail = f"{render_lit(head[1][0])} or {render_lit(head[1][1])} (or both)"
        elif head[0] == "or":
            tail = "at least one of these is true: " + ", ".join(render_lit(h) for h in head[1])
        else:
            raise ValueError(f"no rendering for head {head}")
        return f"If {body}, then {tail}."
    if op == "or" and all(d[0] == "lit" for d in p[1]):
        ds = p[1]
        if len(ds) == 2 and not ds[0][2] and ds[1][2]:  # the disjunctive phrasing of a conditional
            return f"Either it is not the case that {render_lit(lit(ds[0][1]))}, or {render_lit(ds[1])}."
        if len(ds) == 2:
            return f"{_cap(render_lit(ds[0]))}, or {render_lit(ds[1])} (or both)."
        return "At least one of these is true: " + ", ".join(render_lit(d) for d in ds) + "."
    if op == "nand" and all(d[0] == "lit" for d in p[1]):
        if len(p[1]) == 2:
            return f"It is not the case that {render_lit(p[1][0])} and {render_lit(p[1][1])} are both true."
        return f"It is not the case that {_conj(p[1])} are all true."
    if op == "and" and len(p[1]) == 2 and p[1][0][0] == "or" and p[1][1][0] == "nand" and p[1][0][1] == p[1][1][1]:
        c1, c2 = p[1][0][1]
        side = (lambda c: render_lit(c) if c[0] == "lit" else _conj(c[1]))
        return f"Either {side(c1)}, or else {side(c2)} (but not both)."
    raise ValueError(f"no rendering for premise {p}")


def render_prompt(task: EntailmentTask, query_first: bool = False) -> str:
    premises = "Premises:\n" + "\n".join(f"{i}. {sentence(p)}" for i, p in enumerate(task.premises, 1))
    question = f"Question: Is it true that {render_lit(task.probe)}?"
    parts = [PREAMBLE, question, premises, INSTRUCTION] if query_first else [PREAMBLE, premises, question, INSTRUCTION]
    return "\n\n".join(parts)


# --- parsing the library's sentences back (tests) ----------------------------------------------------------

_LIT = re.compile(r"^the (\w+) (\w+) is (not )?(\w+)$")


def parse_lit(text: str) -> F.Formula:
    m = _LIT.match(text.strip())
    if not m:
        raise ValueError(f"not a literal: {text!r}")
    colour, obj, neg, state = m.groups()
    return lit(f"{colour} {obj}:{state}", neg is None)


def parse_sentence(s: str) -> F.Formula:
    s = s.strip()
    assert s.endswith("."), s
    s = s[:-1]
    low = s[0].lower() + s[1:]
    m = re.match(r"^Either it is not the case that (.+), or (.+)$", s)
    if m:
        return ("or", (lit(parse_lit(m.group(1))[1], False), parse_lit(m.group(2))))
    m = re.match(r"^Either (.+), or else (.+) \(but not both\)$", s)
    if m:
        side = [tuple(parse_lit(x) for x in part.split(" and ")) for part in (m.group(1), m.group(2))]
        cs = [c[0] if len(c) == 1 else ("and", c) for c in side]
        return xor(cs[0], cs[1])
    m = re.match(r"^If (.+?), then (.+)$", s)
    if m:
        body = [parse_lit(x) for x in m.group(1).split(" and ")]
        tail = m.group(2)
        if tail.startswith("at least one of these is true: "):
            head = ("or", tuple(parse_lit(x) for x in tail[len("at least one of these is true: "):].split(", ")))
        elif tail.endswith(" (or both)"):
            a, b = tail[: -len(" (or both)")].split(" or ")
            head = ("or", (parse_lit(a), parse_lit(b)))
        else:
            head = parse_lit(tail)
        return rule(body, head)
    if s.startswith("At least one of these is true: "):
        return ("or", tuple(parse_lit(x) for x in s[len("At least one of these is true: "):].split(", ")))
    m = re.match(r"^It is not the case that (.+) are (?:both|all) true$", s)
    if m:
        return ("nand", tuple(parse_lit(x) for x in m.group(1).split(" and ")))
    if s.endswith(" (or both)"):
        a, b = s[: -len(" (or both)")].split(", or ")
        return ("or", (parse_lit(a[0].lower() + a[1:]), parse_lit(b)))
    return parse_lit(low)


def parse_prompt(prompt: str) -> tuple[list[F.Formula], F.Formula, bool]:
    """(premises, probe, query_first) of a prompt in the library's format."""
    lines = prompt.splitlines()
    prem = [parse_sentence(re.sub(r"^\d+\. ", "", ln)) for ln in lines if re.match(r"^\d+\. ", ln)]
    qline = next(ln for ln in lines if ln.startswith("Question: Is it true that "))
    probe = parse_lit(qline[len("Question: Is it true that "):-1])
    return prem, probe, lines.index(qline) < lines.index("Premises:")


# --- channel, members, statistics ---------------------------------------------------------------------------


def channel() -> Channel:
    """The three-way verdict: every answer is its own outcome class, plus other."""
    return witness_channel("entailment", values=ANSWERS)


def task_of(premises, q_atom: str) -> EntailmentTask:
    return EntailmentTask(tuple(premises), lit(q_atom, True), M.TFU)


def kendall_tau_b(x: list[float], y: list[float]) -> float:
    """Kendall's tau-b (ties corrected); 0 when either variable is constant."""
    n = len(x)
    conc = disc = tx = ty = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx, dy = x[i] - x[j], y[i] - y[j]
            if dx == 0 and dy == 0:
                continue
            if dx == 0:
                tx += 1
            elif dy == 0:
                ty += 1
            elif (dx > 0) == (dy > 0):
                conc += 1
            else:
                disc += 1
    denom = math.sqrt((conc + disc + tx) * (conc + disc + ty))
    return 0.0 if denom == 0 else (conc - disc) / denom


def negations(premises) -> int:
    return sum(1 for p in premises for _, s in F.literals(p) if not s)


def type_counts(premises) -> dict[str, int]:
    out: dict[str, int] = {}
    for p in premises:
        t = M.surface_type(p)
        out[t] = out.get(t, 0) + 1
    return out


def roles_text(cells: dict[str, str]) -> str:
    return "; ".join(f"{k}: {v}" for k, v in cells.items())


def mention_count(premises, a: str) -> int:
    return sum(1 for p in premises for x, _ in F.literals(p) if x == a)


def spec(label: str, name: str, **params: Any) -> tuple[str, str, dict[str, Any]]:
    return (label, name, params)


NULLS = [
    spec("NONE", "NONE/TFU"),
    spec("FREQ", "FREQ/TFU", theta=1),
    spec("EXACT", "EXACT/TFU"),
    spec("NOISY-EXACT(eps=0.05)", "NOISY-EXACT/omit", eps=0.05),
    spec("PERCEPTION-NOISE(rho=0.03)", "PERCEPTION-NOISE/drop", rho=0.03),
    spec("RANDOM", "RANDOM/TFU"),
]
