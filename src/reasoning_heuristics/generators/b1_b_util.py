"""Shared pieces of the B1/G E4-E6 generators (tag b1-b): renderers for the people / slots
colouring framing and the switches SAT framing of the B1/G question library, names, the member
lists, and the per-constraint features the E4 edge-choice analysis reads.

Renderers follow the question library's prompts (B1_G_relax_decompose_questions.md E4, E5),
with the repo's answer line in place of the library's `ANSWER: {"Eli": 1, ...}` (which the
scorer does not parse): "After the line ANSWER:, write IMPOSSIBLE, or one line `<person>:
<slot>` per person, in this order: ..." (answer format `CC.COLOUR_K_FORMAT`), and for SAT
"... UNSAT, or one `<switch>=T` (on) or `<switch>=F` (off) per switch ..." (`CC.SAT_FORMAT`).
The requested answer order is the introduction order.

`sections` groups the numbered constraint list under headings (E5's clustered rendering): a
list of (heading, number of constraints) in list order; numbering runs on across headings.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.lexicon import PEOPLE
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF

COL_FORMAT = CC.COLOUR_K_FORMAT
SAT_FORMAT = CC.SAT_FORMAT
SLOT_WORDS = {2: "shifts", 3: "meeting slots"}


def people(n: int, rng: np.random.Generator, exclude: set[str] = frozenset()) -> list[str]:
    """n distinct names from the people pool (in random order)."""
    pool = [p for p in PEOPLE if p not in exclude]
    if n > len(pool):
        raise ValueError(f"only {len(pool)} names available, {n} asked for")
    return [pool[int(i)] for i in rng.choice(len(pool), size=n, replace=False)]


def switches(n: int, rng: np.random.Generator, exclude: set[str] = frozenset()) -> list[str]:
    """n distinct switch labels s10..s99 (in random order)."""
    pool = [f"s{i}" for i in range(10, 100) if f"s{i}" not in exclude]
    return [pool[int(i)] for i in rng.choice(len(pool), size=n, replace=False)]


def _numbered(lines: list[str], sections: list[tuple[str, int]] | None) -> list[str]:
    out = []
    if sections is None:
        return [f"{i}. {t}" for i, t in enumerate(lines, 1)]
    if sum(n for _, n in sections) != len(lines):
        raise ValueError("sections do not cover the constraint list")
    i = 0
    for heading, n in sections:
        out.append(heading)
        for t in lines[i:i + n]:
            i += 1
            out.append(f"{i}. {t}")
    return out


def render_people(g: Graph, k: int, sections: list[tuple[str, int]] | None = None) -> str:
    """The library's people / slots colouring prompt; people listed in g.vertices order (the
    introduction order), conflicts in g.edges order, as written."""
    word = SLOT_WORDS.get(k, f"{k} slots")
    head = [f"{g.n} people must each be given one of {k} {word}, numbered 1 to {k}. Some pairs of people are in "
            "conflict and must not share a slot.", "", "People: " + ", ".join(g.vertices), "", "Conflicts:"]
    body = _numbered([f"{u} and {v}" for u, v in g.edges], sections)
    tail = ["", "Give every person a slot so that no two people in conflict share a slot. If that is impossible, say so. "
            "Think as carefully as you need to. After the line ANSWER:, write IMPOSSIBLE, or one line "
            "`<person>: <slot>` per person, in this order: " + ", ".join(g.vertices) + "."]
    return "\n".join(head + body + tail)


def render_switches(cnf: CNF, intro: list[str], sections: list[tuple[str, int]] | None = None) -> str:
    """Switches framing: variables introduced in a list, then rules "At least one of: s14 is on,
    s27 is off, s33 is on." in clause order."""
    def lit(l: int) -> str:
        return f"{cnf.name(l)} is {'on' if l > 0 else 'off'}"

    head = [f"A control panel has {cnf.n} switches, each either on or off.", "", "Switches: " + ", ".join(intro), "",
            "Every rule below must hold:"]
    body = _numbered(["At least one of: " + ", ".join(lit(l) for l in c) + "." for c in cnf.clauses], sections)
    tail = ["", "Find a setting of every switch that satisfies all the rules, or say UNSAT if none exists. Think as "
            "carefully as you need to. After the line ANSWER:, write UNSAT, or one `<switch>=T` (on) or "
            "`<switch>=F` (off) per switch, comma-separated, in this order: " + ", ".join(intro) + "."]
    return "\n".join(head + body + tail)


# --- per-constraint features (E4 conditional logit, doc §2.9 metric 2) ------------------------------------


def edge_features(g: Graph) -> list[dict[str, Any]]:
    pos = g.position
    m = g.m
    return [{"constraint": f"{u}-{v}", "list_rank": i + 1, "is_first": i == 0, "is_last": i == m - 1,
             "intro_distance": abs(pos[u] - pos[v]), "max_endpoint_intro": max(pos[u], pos[v]) + 1,
             "degree": g.degree(u) + g.degree(v)} for i, (u, v) in enumerate(g.edges)]


def clause_features(cnf: CNF, intro: list[str]) -> list[dict[str, Any]]:
    rank = {v: i for i, v in enumerate(intro)}
    freq: dict[str, int] = {}
    for c in cnf.clauses:
        for l in c:
            freq[cnf.name(l)] = freq.get(cnf.name(l), 0) + 1
    m = cnf.m
    out = []
    for i, c in enumerate(cnf.clauses):
        r = [rank[cnf.name(l)] for l in c]
        out.append({"constraint": f"C{i + 1}", "list_rank": i + 1, "is_first": i == 0, "is_last": i == m - 1,
                    "intro_distance": max(r) - min(r), "max_endpoint_intro": max(r) + 1,
                    "degree": sum(freq[cnf.name(l)] for l in c), "width": len(c), "all_negative": all(l < 0 for l in c)})
    return out


def decorrelation(features: list[dict[str, Any]]) -> float:
    """Mean squared pairwise Pearson correlation of (list rank, intro distance, max endpoint intro
    index, degree) across the constraints: 0 is the D-optimal ideal for the edge-choice model."""
    keys = ("list_rank", "intro_distance", "max_endpoint_intro", "degree")
    X = np.array([[f[k] for k in keys] for f in features], dtype=float)
    sd = X.std(axis=0)
    X = X[:, sd > 0]
    if X.shape[1] < 2:
        return 1.0
    C = np.corrcoef(X, rowvar=False)
    off = C[~np.eye(len(C), dtype=bool)]
    return float(np.mean(off ** 2))


# --- member lists ------------------------------------------------------------------------------------------


def col_members(budget: int = 20, extra: list | None = None) -> list:
    """Every colouring item's members (E4, E5); `extra` adds eval-specific ones after DROP."""
    return ([("EXACT", "EXACT", {}),
             ("DROP(LAST)", "DROP", {"sel": "LAST", "m": 1}),
             ("DROP(FIRST)", "DROP", {"sel": "FIRST", "m": 1}),
             ("DROP(LONG)", "DROP", {"sel": "LONG", "m": 1})]
            + list(extra or [])
            + [("FIRST-FIT-cap (C)", "FF", {"order": "LIST", "mode": "INFEAS"}),
               ("DSATUR-cap (C)", "DSATUR", {"mode": "INFEAS"}),
               ("DPLL-b (D)", "SEARCH", {"order": "LIST", "b": budget, "default": "FF-INFEAS"}),
               ("CYCLIC (A)", "CYCLIC", {}),
               ("DENSITY (A2)", "DENSITY", {}),
               ("ALWAYS-IMPOSSIBLE (A1 give-up)", "ALWAYS-IMPOSSIBLE", {}),
               ("ADD-CONSTRAINT (B4)", "PHANTOM", {"pairs": "adjacent-listed"}),
               ("MIN-CONFLICTS (F)", "MIN-CONFLICTS-VP", {"seed": 0}),
               ("PERCEPTION-NOISE", "PERCEPTION-VP", {"rho": 0.02}),
               ("NOISY-EXACT", "NOISY-EXACT", {"p": 0.01}),
               ("RANDOM (H)", "RANDOM-VP", {"seed": 0})])


def sat_members(budget: int = 20, extra: list | None = None) -> list:
    return ([("EXACT", "EXACT", {}),
             ("DROP(LAST)", "DROP", {"sel": "LAST", "m": 1}),
             ("DROP(FIRST)", "DROP", {"sel": "FIRST", "m": 1}),
             ("DROP(NEG)", "DROP", {"sel": "NEG"}),
             ("DROP(RARE)", "DROP", {"sel": "RARE"})]
            + list(extra or [])
            + [("GREEDY-cap (C)", "GREEDY", {"order": "OUT", "mode": "INFEAS"}),
               ("DPLL-b (D)", "SEARCH", {"order": "MENTION", "value": "FALSE", "b": budget, "default": "SAT-FILL"}),
               ("DENSITY (A2)", "DENSITY", {}),
               ("ALWAYS-UNSAT (A1 give-up)", "ALWAYS-UNSAT", {}),
               ("MIN-CONFLICTS (F)", "MIN-CONFLICTS-VP", {"seed": 0}),
               ("PERCEPTION-NOISE", "PERCEPTION-VP", {"rho": 0.02}),
               ("NOISY-EXACT", "NOISY-EXACT", {}),
               ("RANDOM (H)", "RANDOM-VP", {"seed": 0})])
