"""Rule-based parser for colouring reasoning traces: the sequence of colour assignments a trace makes.

Used by analysis/trace_coding.py; unit tests on real trace snippets are in tests/test_trace_coding.py.

The parser reads a trace clause by clause (a clause ends at a newline or at '. ', '? ', '! ', '; ').
It keeps a *subject*: the vertex the trace is currently deciding. A clause that starts with a vertex
("v31 adjacent to ...", "3. v52: neighbors are ...", "Now v99 ...", "Assign v18 = 2") or says
"v33 can't ..." makes that vertex the subject.

An assignment is either explicit (vertex and colour in one phrase: "v68=2", "v42 color2", "assign color 1
to v55", "v55: 1" on its own line) or implicit (a decision verb with a colour and no vertex, attributed to the
subject: "assign 2", "choose color3", "pick 1", "need color4", "So c2", "so 1 works").

Deliberation is collapsed: the candidate colours a trace states for its subject ("choose 2? ... cannot 2.
choose 3") count once, as the last candidate, committed when the subject changes. Explicit assignments of
other vertices are committed at once. References are never assignments: "v44(1)", "v44 (1)", anything shortly
after "not", "cannot", "can't", "except", "if", and a colour followed by "or N" ("choose 1 or 3").

Notation handled: colours 1-9, written "1", "color1", "colour 1", "c1", or as letters A-F when the trace
declares letter colours ("colors A,B,C"; A = 1, B = 2, ...); vertices written "v37" or, as gpt-oss often does,
"37" when 37 is the number of a vertex label (two-digit labels only, so a bare number is never a colour).
Not handled: colour names (red, green), hypotheticals phrased as assignments. Coverage (the share of the
graph's vertices the parser saw assigned) is reported per trace, and the parser was checked by hand
against traces read in full (docs/TRACES.md).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

COLX = r"(?:colou?r(?:ed)?\s*#?\s*|col\s*|c(?=[1-9]))"   # an optional colour word before the number
NUM = r"([1-9])(?!\d)"
# a colour number is not followed by "or <n>", ", <n>", a range, "colors", "-color", an ordinal suffix or "="
NOT_ALT_X = (r"(?!\s*(?:or|/|,|and)\s*(?:colou?r\s*|c)?\d)(?!\s*(?:-|–)\s*\d)(?!\s*-?\s*colou?r)(?!(?:st|nd|rd|th)\b)(?!\s*=)"
             r"(?!\s*(?:or\b|\?\s*or))")
# and a bare number after a verb is not a count ("use 3 colours", "has 4 neighbours", "need 5 more")
NOT_ALT = NOT_ALT_X + r"(?!\s*(?:different|distinct|vertices|nodes|neighbou?rs|times|edges|clique|of\b|more|fewer|less|used|in total))"
NEG = re.compile(r"(?:\bnot|n't|\bcannot|\bcan not|\bno\b|≠|!=|\bexcept|\bbesides|\bother than|\bexcluding|\bavoid|\bforbidden|"
                 r"\bwithout|\bunless|\bif\b|\bwere\b|\bwould\b|\binstead of|\brather than)[^.;\n\d]{0,14}$", re.I)  # no digit in between

RESTART = re.compile(
    r"\b(?:start(?:ing)? (?:again|over|fresh|from scratch)|restart|from scratch|try again|retry|let'?s redo|redo (?:the|it|this)"
    r"|new attempt|another attempt|second attempt|attempt\s+(?:#\d+|\d+(?![-\w])(?!\s*colou?r)|two|three)"
    r"|re-?assign (?:all|everything|from)|re-?colou?r (?:the (?:whole )?graph|everything|all|from)"
    r"|try (?:a )?(?:different|another|new) (?:order|ordering|colou?ring|assignment|approach|start))\b",
    re.I,
)
LETTER_MODE = re.compile(r"colou?rs?\s*(?:as\s*|:\s*)?A\s*,\s*B|\bA\s*,\s*B\s*,\s*C\b|\bA/B/C\b")
LETTER_SUB = re.compile(r"((?i:\b(?:choose|chose|pick|assign|set|use|be|colou?r|is|so|with|gets?|get|try|keep|then|give|take|"
                        r"need|needs|must be|left|only|cannot|can't|not)\s*)|[=:>(→]\s*|(?i:\bv\d+)\s+)([A-F])(?![\w'])")
CLAUSE_SPLIT = re.compile(r"(\n\s*|(?<=[.?!;])[ \t]+)")
CHECK_ANSWER = re.compile(r"\s*(?:no|not|yes|none|nope|isn't|is not|nah)\b", re.I)   # "v73? no." is a check, not a decision
DEGREE_HEAD = re.compile(r"\bdegrees?\b|neighbou?r counts?|\bdeg\b", re.I)
CONTINUE = re.compile(r"\s*(?:wait|but|hmm|actually|however|oh|no,|hold on|so\b)", re.I)
REJECT = re.compile(r"\bconflict|^\W*(?:but\s+)?(?:cannot|can't|not allowed|invalid|impossible|no good|bad)\b", re.I)
NO_CONFLICT = re.compile(r"\b(?:no|without|not|any)\s+conflicts?\b|conflict-free", re.I)


@dataclass
class Event:
    pos: int          # character offset in the (normalised) trace
    vertex: str
    colour: int
    how: str          # "explicit" or "implicit"


@dataclass
class Parsed:
    events: list[Event] = field(default_factory=list)       # committed assignments (restatements included), in order
    restarts: list[int] = field(default_factory=list)       # character offsets of restart cues
    letter_mode: bool = False


def normalise(text: str) -> tuple[str, bool]:
    """Strip markdown emphasis and map declared letter colours to numbers (same length, so offsets survive)."""
    text = text.replace("**", "  ").replace("\u2011", "-")
    letters = bool(LETTER_MODE.search(text))
    if letters:
        text = LETTER_SUB.sub(lambda m: m.group(1) + str(ord(m.group(2)) - 64), text)
    return text, letters


class _Patterns:
    def __init__(self, vertices: list[str]):
        names = sorted(vertices, key=len, reverse=True)
        self.bare: dict[str, str] = {}
        if all(re.fullmatch(r"v\d\d", v) for v in vertices):
            self.bare = {v[1:]: v for v in vertices}
        alts = [re.escape(v) for v in names] + [re.escape(b) for b in sorted(self.bare, reverse=True)]
        V = r"(?<![\w.])(" + "|".join(alts) + r")(?![\w])"
        self.V = re.compile(V, re.I)
        ref = r"(?!\s*\(\s*(?:c|colou?r\s*)?\d)(?!'s)"  # "v44 (1)" is a reference; "v75's neighbours" is not a decision
        self.explicit = [
            # assign color 1 to v55 / use 3 for v19 / give colour 2 to v7
            re.compile(rf"\b(?:assign(?:ed|ing)?|give|giving|use|using|put|apply|try|trying|keep|set|choose|pick|make)\s+{COLX}?{NUM}{NOT_ALT_X}\s+(?:to|for)\s+{V}", re.I),
            # inline "v76:1,v55:1" lists
            re.compile(rf"{V}{ref}\s*:\s*{COLX}?{NUM}{NOT_ALT_X}(?=\s*(?:[,;]|\.\s|\.$|$))", re.I),
            # color2 to v94 (a colour word is required here)
            re.compile(rf"\b(?:colou?r\s*|c(?=[1-9])){NUM}\s+(?:to|for)\s+{V}", re.I),
            # assign v68=2 / set v41: color2 / choose v48 color3 / color v55 with 1 / give v55 color 1 / let v15 = 1
            re.compile(rf"\b(?:assign|set|give|colou?r|put|make|choose|pick|select|let|mark|label|try|keep|fix)\s+(?:the\s+)?(?:vertex\s+)?{V}\s*(?:=|:|to|as|with|->|=>|→|be)?\s*{COLX}?(?:=|:)?\s*{NUM}{NOT_ALT_X}", re.I),
            # v68=2 / v91 -> 1 / v40 := 3
            re.compile(rf"{V}{ref}\s*(?:(?<![!<>])=(?!=)|:=|->|=>|→)\s*{COLX}?{NUM}{NOT_ALT_X}", re.I),
            # v42 color2 / v13: color1 / v38 is color 1 / v29 colored 2 / v53 gets color 3 / v55: already colored 1 / v61 c2
            re.compile(rf"{V}{ref}\s*(?::|,)?\s*(?:is|was|=|now|then|stays|remains|already|gets?|got|takes?|receives?|assigned|given|becomes?|will be|should be|must be|can be|could be|has|with|in|as)?\s*(?:now|still|already|assigned|given)?\s*(?:colou?r(?:ed)?\s*#?\s*|col\s*|c(?=[1-9]))(?:=|:|is)?\s*{NUM}{NOT_ALT_X}", re.I),
            # v44 is 1 / v63 could 2 / v63 must be 3 / v12 gets 2 / v77 can be 1
            re.compile(rf"{V}{ref}\s+(?:is|gets?|takes?|becomes?|could(?: be)?|can be|must(?: be)?|should(?: be)?|will be|would be|stays|remains|now|->)\s+{NUM}{NOT_ALT_X}", re.I),
            # "v96 1, v66 2, ..." summaries
            re.compile(rf"{V}{ref}\s+{NUM}(?=\s*(?:[,;]|$|\.\s|\.$))", re.I),
            # "v55: 1" / "- v55: 1" / "3. v55 = 2" / "v56 1" as a whole line (a trailing note after "(", "," or a dash is allowed)
            re.compile(rf"^\s*(?:[-*•]\s*|\d+[.)]\s+)?{V}{ref}\s*(?::|=|->|→|\s)\s*{COLX}?{NUM}{NOT_ALT_X}\s*(?:$|[.,;(]|—|-\s|\s\()", re.I | re.M),
        ]
        # a decision with a colour and no vertex: attributed to the subject
        self.implicit = re.compile(
            rf"(?:\b(?:assign(?:ed|ing)?|choose|chose|choosing|pick(?:ed|ing)?|set|use|using|give|giving|take|select|keep|go with|try|let it be|make it|so it'?s|gets?|got)|=>|->|→)(?:\s+|(?=[1-9]))(?:it\s+)?(?:to\s+|as\s+|with\s+)?(?:a\s+|the\s+)?(?:new\s+)?{COLX}?(?:#|=)?\s*{NUM}{NOT_ALT}"
            rf"|\b(?:needs?|requires?)\s+(?:a\s+)?(?:new\s+|fourth\s+|fifth\s+)?(?:colou?r\s*|c(?=[1-9])){NUM}{NOT_ALT}"
            rf"|\b(?:must (?:use|be|get|take)|only option(?: is)?|only choice(?: is)?|only colou?r left(?: is)?|can only be)\s+{COLX}?{NUM}{NOT_ALT}"
            rf"|^\s*(?:so\s+|thus\s+)?colou?r\s*{NUM}\s*[.!]?\s*$"
            rf"|\b(?:so|thus|hence|therefore|ok|okay|fine|then|use)\s+(?:colou?r\s*|c(?=[1-9])){NUM}{NOT_ALT}"
            rf"|\b(?:so|thus|hence|->|=>|→)\s+{NUM}\s*[.!]?\s*$"
            rf"|(?:^|\b(?:so|thus|then)\s+)(?:colou?r\s*|c(?=[1-9]))?{NUM}\s+(?:works|okay|ok|fine|is fine|is ok|possible|is possible|it is|available|is available)\b",
            re.I,
        )
        lead = (r"^\s*(?:[-*•#>]+\s*|\d+[.)]\s+|step\s*\d+[:.]?\s*)?(?:(?:(?:now|next|then)(?:,)?\s+(?:(?:the\s+)?vertex\s+)?(?:is|comes|we have|up)|now|next|then|start(?: with)?|starting with|for|vertex|consider|take|"
                r"finally|lastly|and|also|move to|moving to|process|let me check|check|checking|let'?s do|let'?s colou?r|colou?r|assign|set|"
                r"give|let|okay|ok|so|but|now,|next,|then,|remaining:?)[,:]?\s+)*")
        # a clause-initial vertex is a subject unless it heads a list ("v26, v27 are ...") or a stated colour ("v75 is color 2")
        not_after = (r"(?!\s*(?:,|and\b|or\b|are\b|were\b|is (?:not )?(?:colou?r|c?\d)|was\b|\d|vertices|nodes|edges|colou?rs|"
                     r"\?\s*(?:no|not|yes|none|nope)\b|not\b(?!\s*\d)|isn't|unknown|uncolou?red|none\b|yet\b|also\b|too\b|-\s*v?\d|"
                     r"(?:colou?r(?:ed)?|c)\s*[1-9]\b))")  # "13 color1 so ..." states a colour
        self.subject_lead = re.compile(lead + rf"{V}{ref}{not_after}", re.I)
        self.subject_any = re.compile(rf"{V}{ref}\s*(?::|cannot|can't|can not|can|must|needs?|has (?:neighbou?rs|edges)|neighbou?rs|neighbou?r of|adjacen(?:t|cy)|is adjacent|connect(?:s|ed)|is connected|options)", re.I)

        self.degree_line = re.compile(rf"^\s*(?:[-*•]\s*)?{V}\s*[:=]?\s*\d+\s*(?:\(|$)", re.I)

    def vertex(self, g: str) -> str:
        return self.bare.get(g, g.lower())


CHECKED = re.compile(r"(?:neighbou?rs?|adjacent to|adj to|with|to|than|by|of|and|,)\s*$", re.I)


def _negated(text: str, start: int) -> bool:
    return bool(NEG.search(text[max(0, start - 30):start]))


def parse_colouring_trace(text: str, vertices: list[str]) -> Parsed:
    """The committed colour assignments in a trace, in order, and the positions of its restart cues."""
    text, letters = normalise(text)
    P = _Patterns(vertices)
    out = Parsed(letter_mode=letters)
    out.restarts = [m.start() for m in RESTART.finditer(text)]
    state: dict[str, int] = {}
    subject: str | None = None
    pending: tuple[int, str, int, str] | None = None  # the subject's latest candidate

    def commit() -> None:
        nonlocal pending
        if pending is not None:
            pos, v, c, how = pending
            out.events.append(Event(pos, v, c, how))
            state[v] = c
            pending = None

    pos = 0
    pieces = CLAUSE_SPLIT.split(text)  # clauses at even indices, separators at odd ones
    tentative = False                  # the pending candidate was posed as a question ("set v68=1?")
    degree_list = False                # inside a "v62: 8 / v42: 1 ..." list of degrees
    for i, clause in enumerate(pieces):
        start = pos
        pos += len(clause)
        if i % 2 == 1:
            if "\n" in clause and clause.count("\n") >= 2:
                # a paragraph break ends the deliberation; the subject carries over only into "Wait, ..." paragraphs
                nxt = pieces[i + 1] if i + 1 < len(pieces) else ""
                commit()
                if not CONTINUE.match(nxt):
                    subject = None
            continue
        if not clause.strip():
            continue
        if DEGREE_HEAD.search(clause) and not re.search(r"colou?r\s*\d|assign", clause, re.I):
            degree_list = True
            continue
        if degree_list:
            if P.degree_line.match(clause):
                continue
            degree_list = False
        if pending is not None and tentative and REJECT.search(clause) and not NO_CONFLICT.search(clause):
            pending = None  # "set v68=1? neighbor v59(1) conflict." proposes and rejects
        tentative = False
        found: list[tuple[int, str, int]] = []
        taken: list[tuple[int, int]] = []
        for pat in P.explicit:
            for m in pat.finditer(clause):
                groups = [g for g in m.groups() if g is not None]
                v = P.vertex(next(g for g in groups if len(g) > 1 or not g.isdigit()))
                c = int(next(g for g in groups if len(g) == 1 and g.isdigit()))
                s, e = m.start(), m.end()
                if any(a < e and s < b for a, b in taken) or _negated(clause, s):
                    continue
                taken.append((s, e))
                found.append((s, v, c))
        found.sort()
        new_subject = None
        switch_at = 0      # where in the clause the new subject is named; implicit decisions before it belong to the old one
        m = P.subject_lead.match(clause)
        if m:
            new_subject = P.vertex(m.group(m.lastindex))
            restate = [f for f in found if f[1] == new_subject]
            if restate and all(state.get(new_subject) == c for _, _, c in restate) and new_subject != subject:
                new_subject = None
            nxt = pieces[i + 2] if i + 2 < len(pieces) else ""
            if new_subject and clause[m.end():].strip() == "?" and CHECK_ANSWER.match(nxt):
                new_subject = None
        else:
            m2 = None   # the last vertex in the clause that a decision is made about ("v76:1,v55:1,v62: neighbors 1 so choose2")
            for mm in P.subject_any.finditer(clause):
                if not _negated(clause, mm.start()) and not CHECKED.search(clause[max(0, mm.start() - 16):mm.start()]):
                    m2 = mm
            if m2:
                new_subject = P.vertex(m2.group(1))
                switch_at = m2.start()
        if new_subject and new_subject != subject:
            if switch_at and subject is not None:
                # "assign 3 but check neighbour v18 ..." : the decision before the mention is the old subject's
                for mi in P.implicit.finditer(clause[:switch_at]):
                    if not any(a < mi.end() and mi.start() < b for a, b in taken) and not _negated(clause, mi.start()):
                        pending = (start + mi.start(), subject, int(next(g for g in mi.groups() if g is not None)), "implicit")
            commit()
            subject = new_subject
        if RESTART.search(clause):
            commit()
            subject = new_subject
            state.clear()
        for s, v, c in found:
            if v == subject:
                pending = (start + s, v, c, "explicit")
                tentative = clause.rstrip().endswith("?")
            else:
                out.events.append(Event(start + s, v, c, "explicit"))
                state[v] = c
        if subject is not None:
            for mi in P.implicit.finditer(clause, switch_at):
                s, e = mi.start(), mi.end()
                if any(a < e and s < b for a, b in taken) or _negated(clause, s):
                    continue
                c = int(next(g for g in mi.groups() if g is not None))
                pending = (start + s, subject, c, "implicit")
                tentative = clause.rstrip().endswith("?")
    commit()
    return out
