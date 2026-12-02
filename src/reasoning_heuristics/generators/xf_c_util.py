"""Shared pieces of I E7 and I E8 (cross-formalism vertical, agent tag xf-c): base drawing,
the encodings' renderers, answer formats, and the independent checks the set validators use.

Kept apart from the other I-vertical generators (E1-E6 are built in parallel); a later pass
can fold this into an `i_common.py`.

E7 (SAT-native base, I §2.6 E7): random 3-SAT rendered as
    C        CNF over x1..xn                      ("CNF formula over 8 Boolean variables ...")
    L-SW     English switch rules                 ("At least one of these is true: switch 3 is on, ...")
    G-GROUP  Karp's group graph without triangle edges: one group of three vertices per clause,
             an edge between every two complementary literal occurrences, "pick exactly one
             vertex from each group, no two picked vertices joined by an edge".
E8 (logic-native gadget, I §2.6 E8): the B4/C4 E1 disjunction gadget (P = 1, order DC) as
    L-DNF    the B4/C4 E1 rendering ("Either the box is red and the box is heavy, or ...")
    L-CNF    the gadget premise as its four clauses in English ("The box is red or the jar is blue.")
    C        the same clauses as symbolic CNF over x1..x5, with an entailment question.

The prompts follow the library's renderers (`scripts/cross_formalism/cf_other_bases.py`), except that
L-SW's negative answer is IMPOSSIBLE (the library's L-SW said NO): as in I E1-E6, the English and graph
encodings share the negative word IMPOSSIBLE and the CNF keeps UNSAT, so the negative word does not
differ between the English and the graph rendering of one base (E7's readout is the false-NO rate by
encoding), and "ANSWER: none" (every switch off) cannot be confused with the negative answer.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from reasoning_heuristics.generators import b4_common as B
from reasoning_heuristics.heuristics.tasks import EntailmentTask
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.sat.cnf import CNF

# --- answer formats (parsed by evals/scoring.py: ans_true_vars, ans_switches_on, ans_group_picks) -----

E7_FORMATS = {
    "C": "After the line ANSWER:, UNSAT or the variables set to true",
    "L-SW": "After the line ANSWER:, IMPOSSIBLE or the numbers of the switches that are on",
    "G-GROUP": "After the line ANSWER:, IMPOSSIBLE or one line `group: vertex` per group",
}
E7_ENCODINGS = ("C", "L-SW", "G-GROUP")
E8_FORMS = ("L-DNF", "L-CNF", "C")

# =====================================================================================================
# E7: SAT-native bases
# =====================================================================================================


def draw_3sat(rng: np.random.Generator, n: int, m: int) -> CNF:
    """Random 3-SAT as the library draws it: three distinct variables per clause, signs fair,
    no clause repeated (as a literal set); variables x1..xn."""
    seen: set[tuple[int, ...]] = set()
    clauses: list[tuple[int, ...]] = []
    while len(clauses) < m:
        vs = rng.choice(n, size=3, replace=False) + 1
        signs = rng.integers(0, 2, size=3) * 2 - 1
        c = tuple(int(v * s) for v, s in zip(vs, signs))
        key = tuple(sorted(c))
        if key in seen:
            continue
        seen.add(key)
        clauses.append(c)
    return CNF(tuple(f"x{i}" for i in range(1, n + 1)), tuple(clauses))


def group_edges(clauses: list[list[int]] | tuple) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Edges of the group graph: vertex (i, j) is clause i's j-th literal; an edge joins two
    complementary occurrences, listed in lexicographic vertex order."""
    verts = [(i, j) for i, c in enumerate(clauses) for j in range(len(c))]
    lit = {(i, j): clauses[i][j] for (i, j) in verts}
    return [(a, b) for a, b in itertools.combinations(verts, 2) if lit[a] == -lit[b]]


def group_labels(rng: np.random.Generator, m: int, width: int = 3) -> list[list[str]]:
    """Three-digit vertex labels u100-u999 (3m can exceed 90), drawn without replacement, so the
    label order is unrelated to the groups."""
    nums = rng.choice(np.arange(100, 1000), size=width * m, replace=False)
    return [[f"u{int(nums[width * i + j])}" for j in range(width)] for i in range(m)]


def _lit_c(l: int) -> str:
    return ("¬" if l < 0 else "") + f"x{abs(l)}"


def _switch(l: int) -> str:
    return f"switch {abs(l)} is {'on' if l > 0 else 'off'}"


def render_e7(cnf: CNF, enc: str, labels: list[list[str]] | None = None) -> str:
    n, m = cnf.n, cnf.m
    if enc == "C":
        lines = [f"CNF formula over {n} Boolean variables (x1 to x{n}) with {m} clauses (in this order):"]
        lines += ["(" + " ∨ ".join(_lit_c(l) for l in c) + ")" for c in cnf.clauses]
        lines.append("Find an assignment of true/false to the variables that makes every clause true.")
        fmt = ('Think it through as carefully as you need. If no such assignment exists, finish with the line "ANSWER: UNSAT". '
               'Otherwise finish with the line "ANSWER:" followed by the variables you set to true, separated by spaces '
               "(every other variable is false).")
    elif enc == "L-SW":
        lines = [f"A panel has {n} switches, numbered 1 to {n}; each switch is either on or off. Here are some rules:"]
        lines += [f"{i}. At least one of these is true: " + ", ".join(_switch(l) for l in c) + "."
                  for i, c in enumerate(cnf.clauses, 1)]
        lines.append("Question: Can all of the rules hold at the same time? If they can, give a setting of the switches "
                     "that satisfies every rule.")
        fmt = ('Think it through as carefully as you need. If the rules cannot all hold, finish with the line '
               '"ANSWER: IMPOSSIBLE". Otherwise finish with the line "ANSWER:" followed by the numbers of the switches that '
               "are on, separated by spaces (every other switch is off).")
    elif enc == "G-GROUP":
        if labels is None:
            raise ValueError("G-GROUP needs vertex labels")
        edges = group_edges(cnf.clauses)
        lines = [f"A graph has {3 * m} vertices in {m} groups of three and {len(edges)} edges.", "Groups (in this order):"]
        lines += [f"Group {i + 1}: " + ", ".join(labels[i]) for i in range(m)]
        lines.append("Edges (in this order):")
        lines += [f"{labels[a[0]][a[1]]} - {labels[b[0]][b[1]]}" for a, b in edges]
        lines.append("Pick exactly one vertex from each group so that no two picked vertices are joined by an edge.")
        fmt = ('Think it through as carefully as you need. If this is impossible, finish with the line "ANSWER: IMPOSSIBLE". '
               'Otherwise finish with the line "ANSWER:" followed by one line `group: vertex` per group, in group order.')
    else:
        raise ValueError(enc)
    return "\n".join(lines) + "\n\n" + fmt


def statements(cnf: CNF, enc: str) -> int:
    """Statements per encoding (I §1.2): one per clause; G-GROUP lists 3m vertices and its edges."""
    return cnf.m if enc != "G-GROUP" else 3 * cnf.m + len(group_edges(cnf.clauses))


def pick_first_on_graph(groups: list[list[str]], edges: list[tuple[str, str]]) -> list[str] | None:
    """PICK-FIRST run natively on a rendered group graph (labels and edge pairs only, no literals):
    groups in order, the first vertex not adjacent to a picked one. None at a dead end."""
    adj: dict[str, set[str]] = {v: set() for g in groups for v in g}
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    picked: list[str] = []
    chosen: set[str] = set()
    for g in groups:
        v = next((u for u in g if not adj[u] & chosen), None)
        if v is None:
            return None
        picked.append(v)
        chosen.add(v)
    return picked


def parse_group_graph(prompt: str) -> tuple[list[list[str]], list[tuple[str, str]]]:
    """Read groups and edges back from a G-GROUP prompt (the check that the rendering states the
    reduction, independently of the generator's data structures)."""
    groups, edges = [], []
    for line in prompt.splitlines():
        if line.startswith("Group ") and ": " in line:
            groups.append(line.split(": ", 1)[1].split(", "))
        elif " - " in line and line.startswith("u"):
            a, b = line.split(" - ")
            edges.append((a, b))
    return groups, edges


# =====================================================================================================
# E8: the B4/C4 E1 disjunction gadget in three logical forms
# =====================================================================================================

E8_EXPECTED_G = {"M": "NO", "N": "YES", "U": "NO", "V": "NO"}


def gadget_atoms(frame: B.Frame) -> list[str]:
    """The five atoms in the natural numbering x1..x5: a is A, a is B, b is C, b is D, c is E."""
    return [frame.atom(0, 0), frame.atom(0, 1), frame.atom(1, 2), frame.atom(1, 3), frame.atom(2, 4)]


def gadget_task(frame: B.Frame, T: str, form: str) -> EntailmentTask:
    """L-DNF: B4/C4 E1's M1·DC (etc.) YN task. L-CNF and C: the disjunction distributed into its
    four clauses (a is A or b is C, a is A or b is D, a is B or b is C, a is B or b is D), in that
    order, then the same second premise. L-CNF and C are one task: they differ only in rendering."""
    from reasoning_heuristics.generators.b4_e1 import build_task

    base = build_task(frame, T, 1, "DC", "YN")
    if form == "L-DNF":
        return base
    if form not in ("L-CNF", "C"):
        raise ValueError(form)
    pd, second = base.premises
    (d1, d2) = pd[1]
    clauses = tuple(F.disj(x, y) for x in d1[1] for y in d2[1])
    return EntailmentTask(clauses + (second,), base.probe, "YN")


def _clause_sentence(f: F.Formula) -> str:
    """An L-CNF clause as the library writes it: "The box is red or the jar is blue." (no "either",
    no comma)."""
    if f[0] != "or" or any(g[0] != "lit" for g in f[1]):
        raise ValueError(f"not a clause of literals: {f}")
    text = " or ".join(F.render_lit(g[1], g[2]) for g in f[1])
    return text[0].upper() + text[1:] + "."


def render_e8(task: EntailmentTask, form: str, atoms: list[str]) -> str:
    """L-DNF uses B4/C4's template unchanged. L-CNF writes the four gadget clauses in the library's
    plain "or" form and the second premise exactly as L-DNF does. C writes every premise as a
    clause over x1..x5 (`atoms` gives the numbering)."""
    if form == "L-DNF":
        return B.render_prompt(task)
    if form == "L-CNF":
        prem = [_clause_sentence(p) for p in task.premises[:4]] + [F.sentence(task.premises[4])]
        body = "\n".join(f"{i}. {p}" for i, p in enumerate(prem, 1))
        return ("Here are some statements:\n" + body + "\n\n"
                f"Question: Does it follow that {F.render(task.probe, False)}?\n"
                "A conclusion follows only if it must be true whenever all of the statements are true.\n\n"
                'Think it through as carefully as you need. Finish with a final line that is exactly "ANSWER: YES" or "ANSWER: NO".')
    if form == "C":
        index = {a: i + 1 for i, a in enumerate(atoms)}
        cls = [clause_literals(p) for p in task.premises]
        lines = [f"CNF formula over {len(atoms)} Boolean variables (x1 to x{len(atoms)}) with {len(cls)} clauses (in this order):"]
        lines += ["(" + " ∨ ".join(("¬" if not pos else "") + f"x{index[a]}" for a, pos in c) + ")" for c in cls]
        probe = task.probe
        if probe[0] != "lit" or not probe[2]:
            raise ValueError("the C rendering asks about a positive atom")
        lines.append(f"Question: Is x{index[probe[1]]} true in every assignment that makes every clause true?")
        return ("\n".join(lines) + "\n\n"
                'Think it through as carefully as you need. Finish with a final line that is exactly "ANSWER: YES" or "ANSWER: NO".')
    raise ValueError(form)


def clause_literals(f: F.Formula) -> list[tuple[str, bool]]:
    if f[0] == "lit":
        return [(f[1], f[2])]
    if f[0] == "or" and all(g[0] == "lit" for g in f[1]):
        return [(g[1], g[2]) for g in f[1]]
    raise ValueError(f"not a clause: {f}")


def _holds(f: Any, w: dict[str, bool]) -> bool:
    """A truth-table evaluator of its own (the generator path uses formula.evaluate)."""
    op = f[0]
    if op == "lit":
        return w[f[1]] == f[2]
    if op == "and":
        return all(_holds(g, w) for g in f[1])
    if op == "or":
        return any(_holds(g, w) for g in f[1])
    raise ValueError(f"unexpected connective {op} in the gadget")


def model_set(premises: tuple, atoms: list[str]) -> frozenset[tuple[bool, ...]]:
    return frozenset(bits for bits in itertools.product((False, True), repeat=len(atoms))
                     if all(_holds(p, dict(zip(atoms, bits))) for p in premises))


def exclusive_or_answer(task: EntailmentTask, atoms: list[str]) -> str:
    """The ground truth if every English "or" (premise disjunctions) is read as exclusive."""
    def xor_holds(f: Any, w: dict[str, bool]) -> bool:
        if f[0] == "or":
            return sum(1 for g in f[1] if xor_holds(g, w)) == 1
        if f[0] == "and":
            return all(xor_holds(g, w) for g in f[1])
        return w[f[1]] == f[2]

    probe = task.probe
    ok = [dict(zip(atoms, bits)) for bits in itertools.product((False, True), repeat=len(atoms))]
    ok = [w for w in ok if all(xor_holds(p, w) for p in task.premises)]
    if not ok:
        return "INCONSISTENT"
    return "YES" if all(w[probe[1]] == probe[2] for w in ok) else "NO"
