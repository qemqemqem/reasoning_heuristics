"""Shared pieces of the E E4-E6 generators (tag mp-b): the E vertical's name pool and prompt,
formula builders (random k-SAT, factor-graph trees, mixed-length loopy formulas, random 2-lifts),
exact marginals, and the validator-side cross-checks.

E §2.13 conventions used here:

- **Names.** Single-word variable names from a 256-word pool. Dev uses a fixed 64-word sub-pool
  and test the other 192 (the 64 words whose SHA-256 is smallest form the dev pool), so dev and
  test prompts never share a name. Within a formula the variables are listed alphabetically,
  which is also the answer order the prompt asks for (BP-DEC-OUT's order).
- **Prompt.** The library's CNF wording ("Below is a Boolean formula ... Clauses: 1. (a or not
  b)"), ending in the repo's `sat_json` answer form, with the assignment written as a JSON object
  that lists every variable in alphabetical order (scoring.py parses it; the flag
  `assignment_as_object` is cosmetic).

The exact marginals are computed twice: by model counting on the generator path
(`c_common.count_models`, which this module only calls), and on the validator side by brute-force
enumeration (numpy, n <= 20) or, above that, by the independent validator's own counter
(`validate.independent._count_models`).
"""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np

from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.problems.coloring.graph import label_key
from reasoning_heuristics.problems.sat.cnf import CNF

SAT_FORMAT = "sat_json"

POOL = tuple(sorted(set("""
apple arch axe badge bag ball band bank barn bead beak bean bear bed bee bell belt bench bird
boat bolt bone book boot bowl box brick bridge broom brush bucket bud bulb bun cake calf camp
cane cap card cart cave chain chair chalk cheek chess chin clay cliff clock cloud coat coin
comb cone cord corn couch cow crab crane crow crown cub cup curb dart deer desk dial dish dock
doll dome door dove drum duck dust eagle ear egg elbow elk fan farm feather fence fern fig
film fish flag flame flask flute foam fork fox frog fur gate gem ghost gift glove glue goat
gold gown grape grass gull hall ham hammer harp hat hawk hay hen hill hive hoof hook horn
horse hose hut ink iron jar jaw jeep jet jug kettle key kite knee knot lace ladder lake lamb
lamp leaf lemon lid lily lime lion lock loom map mask mast mat melon mill mint mole moon moss
moth mouse mule nail neck nest net nut oak oar olive owl pail palm pan pear pearl pen pig pine
pipe plum pond pony pot quilt rack raft rail rake ram rat reed ribbon ring river robe rock
roof rope rose rug sack sail salt sand scarf seal seed shed sheep shell ship shoe silk sink
skirt sled slug snail snow soap sock sofa spoon star stem stone stool straw swan table tent
thorn tiger toad tooth torch towel tower toy tray tree trout tulip tusk twig vase vest vine
violin wagon wall wand wasp web whale wheel whip wig willow wing wolf wool worm yak yarn zebra
""".split())))
if len(POOL) < 256:
    raise RuntimeError(f"name pool has {len(POOL)} words; the design needs 256")
POOL = POOL[:256]
DEV_POOL = tuple(sorted(sorted(POOL, key=lambda w: hashlib.sha256(w.encode()).hexdigest())[:64]))
TEST_POOL = tuple(w for w in POOL if w not in set(DEV_POOL))


def names_for(n: int, split: str, rng: np.random.Generator) -> list[str]:
    """n distinct names from the split's pool, sorted alphabetically."""
    pool = DEV_POOL if split == "dev" else TEST_POOL
    if n > len(pool):
        raise ValueError(f"{n} names asked from the {split} pool of {len(pool)}")
    return sorted((pool[int(i)] for i in rng.choice(len(pool), size=n, replace=False)), key=label_key)


# --- prompts -----------------------------------------------------------------------------------------


def literal(cnf: CNF, lit: int) -> str:
    return cnf.name(lit) if lit > 0 else "not " + cnf.name(lit)


def render(cnf: CNF, *, allow_unsat: bool, fixed: dict[str, bool] | None = None) -> str:
    """The E library's CNF prompt, with the `sat_json` answer lines. Variables are answered in
    alphabetical order (= `cnf.var_names`, which the builders keep sorted)."""
    order = sorted(cnf.var_names, key=label_key)
    lines = [
        "Below is a Boolean formula in conjunctive normal form. Each numbered line is a clause; a clause is satisfied "
        'when at least one of its literals is true, and "not x" is the negation of variable x.',
        "",
        "Clauses:",
    ]
    lines += [f"{i}. (" + " or ".join(literal(cnf, l) for l in c) + ")" for i, c in enumerate(cnf.clauses, 1)]
    lines.append("")
    if fixed:
        vals = ", ".join(f"{k} = {'true' if v else 'false'}" for k, v in fixed.items())
        lines += [f"These values are already fixed and must be kept: {vals}.", ""]
    task = "Find an assignment of true/false values to all variables that satisfies every clause"
    task += " (keeping the fixed values)" if fixed else ""
    lines.append(task + (", or state that none exists." if allow_unsat else "."))
    lines.append("Think as carefully as you need. Then end your reply with your final answer as JSON on its own line"
                 + (", in exactly one of these forms:" if allow_unsat else ", in this form:"))
    lines.append('{"satisfiable": true, "assignment": {"<variable>": <true or false>, ...}}')
    if allow_unsat:
        lines.append('{"satisfiable": false, "assignment": null}')
    lines.append("The assignment lists every variable, in this order: " + ", ".join(order) + ".")
    return "\n".join(lines)


# --- formula builders ----------------------------------------------------------------------------------


def named(clauses: list[tuple[int, ...]], names: list[str], perm: np.ndarray | None = None) -> CNF:
    """A CNF over `names` (sorted); variable k of the raw clauses becomes names[perm[k-1]]."""
    n = len(names)
    perm = np.arange(n) if perm is None else perm
    return CNF(tuple(names), tuple(tuple(int(np.sign(l)) * (int(perm[abs(l) - 1]) + 1) for l in c) for c in clauses))


def random_clauses(n: int, m: int, lengths: list[int], rng: np.random.Generator) -> list[tuple[int, ...]]:
    """m clauses over variables 1..n; clause i has length lengths[i % len(lengths)] (distinct
    variables, uniform signs)."""
    out = []
    for i in range(m):
        k = lengths[i % len(lengths)]
        vs = rng.choice(n, size=k, replace=False) + 1
        signs = rng.integers(0, 2, size=k) * 2 - 1
        out.append(tuple(int(v * s) for v, s in zip(vs, signs)))
    return out


def tree_clauses(n: int, rng: np.random.Generator, lengths: tuple[int, ...] = (2, 3)) -> list[tuple[int, ...]]:
    """A factor-graph tree on variables 1..n: each new clause joins one existing variable to
    len - 1 new ones (length uniform over `lengths`, shortened at the end); uniform signs."""
    clauses = []
    have = 1
    while have < n:
        k = int(lengths[int(rng.integers(len(lengths)))])
        k = min(k, n - have + 1)
        anchor = int(rng.integers(have)) + 1
        vs = [anchor] + list(range(have + 1, have + k))
        have += k - 1
        order = rng.permutation(k)
        signs = rng.integers(0, 2, size=k) * 2 - 1
        clauses.append(tuple(int(vs[j] * s) for j, s in zip(order, signs)))
    return clauses


def is_forest(cnf: CNF) -> bool:
    """The factor graph (variables + clauses) has no cycle."""
    parent = list(range(cnf.n + cnf.m))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, c in enumerate(cnf.clauses):
        for l in c:
            x, y = find(abs(l) - 1), find(cnf.n + a)
            if x == y:
                return False
            parent[x] = y
    return True


def connected(cnf: CNF) -> bool:
    """Every variable lies in one connected component of the factor graph."""
    parent = list(range(cnf.n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in cnf.clauses:
        vs = [abs(l) - 1 for l in c]
        for v in vs[1:]:
            parent[find(v)] = find(vs[0])
    return len({find(v) for v in range(cnf.n)}) == 1


def two_lift(clauses: list[tuple[int, ...]], n: int, rng: np.random.Generator) -> tuple[list[tuple[int, ...]], np.ndarray]:
    """A random 2-lift: variable v has copies v (copy 0) and v + n (copy 1); each clause a gets
    copies a_0, a_1, and each edge (a, v) a random swap bit s: a_c uses copy c XOR s of v.
    Returns (lifted clauses, the swap bits per clause slot)."""
    out0, out1, bits = [], [], []
    for c in clauses:
        s = rng.integers(0, 2, size=len(c))
        bits.append(s)
        out0.append(tuple(int(np.sign(l)) * (abs(l) + (n if b else 0)) for l, b in zip(c, s)))
        out1.append(tuple(int(np.sign(l)) * (abs(l) + (0 if b else n)) for l, b in zip(c, s)))
    return out0 + out1, bits


# --- exact marginals -----------------------------------------------------------------------------------


def exact_marginals(cnf: CNF, fixed: dict[str, bool] | None = None) -> tuple[int, dict[str, float]]:
    """(model count, P(v = True) over the satisfying assignments extending `fixed`), by model
    counting (generator path)."""
    fixed = dict(fixed or {})
    total = CC.count_models(cnf, fixed)
    if total == 0:
        return 0, {}
    out = {}
    for v in cnf.var_names:
        if v in fixed:
            out[v] = 1.0 if fixed[v] else 0.0
            continue
        out[v] = CC.count_models(cnf, {**fixed, v: True}) / total
    return total, out


def brute_marginals(cnf: CNF, fixed: dict[str, bool] | None = None) -> tuple[int, dict[str, float]]:
    """The same by enumeration (validator side, independent code; n <= 20), or by the independent
    validator's counter above that."""
    n = cnf.n
    fixed = dict(fixed or {})
    if n > 20:
        from reasoning_heuristics.validate.independent import _count_models

        lits = [cnf.index(k) * (1 if v else -1) for k, v in fixed.items()]
        clauses = [list(c) for c in cnf.clauses]
        total = _count_models(n, clauses, lits)
        if total == 0:
            return 0, {}
        out = {}
        for i, name in enumerate(cnf.var_names, 1):
            out[name] = (1.0 if fixed[name] else 0.0) if name in fixed else _count_models(n, clauses, lits + [i]) / total
        return total, out
    idx = np.arange(2 ** n, dtype=np.int32)
    bits = [((idx >> i) & 1).astype(bool) for i in range(n)]
    nbits = [~b for b in bits]
    ok = np.ones(2 ** n, dtype=bool)
    for k, v in fixed.items():
        ok &= bits[cnf.index(k) - 1] if v else nbits[cnf.index(k) - 1]
    for c in cnf.clauses:
        lits = [bits[l - 1] if l > 0 else nbits[-l - 1] for l in c]
        sat = lits[0].copy()
        for x in lits[1:]:
            sat |= x
        ok &= sat
    total = int(ok.sum())
    if total == 0:
        return 0, {}
    return total, {name: int((bits[i] & ok).sum()) / total for i, name in enumerate(cnf.var_names)}


class SolutionTable:
    """Validator side: every solution of a formula by enumeration (n <= 20), so conditional counts
    cost one pass over the solutions; above n = 20 the independent validator's counter."""

    def __init__(self, cnf: CNF):
        self.cnf = cnf
        if cnf.n <= 20:
            idx = np.arange(2 ** cnf.n, dtype=np.int32)
            ok = np.ones(2 ** cnf.n, dtype=bool)
            for c in cnf.clauses:
                sat = np.zeros(2 ** cnf.n, dtype=bool)
                for l in c:
                    bit = ((idx >> (abs(l) - 1)) & 1).astype(bool)
                    sat |= bit if l > 0 else ~bit
                ok &= sat
            self.sols = idx[ok]

    def count(self, cnf: CNF, fixed: dict[str, bool]) -> int:
        if cnf != self.cnf:
            raise ValueError("a SolutionTable counts only its own formula")
        if cnf.n > 20:
            from reasoning_heuristics.validate.independent import _count_models

            return _count_models(cnf.n, [list(c) for c in cnf.clauses],
                                 [cnf.index(k) * (1 if v else -1) for k, v in fixed.items()])
        keep = np.ones(len(self.sols), dtype=bool)
        for k, v in fixed.items():
            keep &= ((self.sols >> (cnf.index(k) - 1)) & 1).astype(bool) == v
        return int(keep.sum())


def close(a: dict[str, float], b: dict[str, float], tol: float = 1e-9) -> bool:
    return a.keys() == b.keys() and all(abs(a[k] - b[k]) <= tol for k in a)


def r6(x: float) -> float:
    """Rounded to 6 decimals; -0.0 becomes 0.0 (never written to JSON)."""
    return round(float(x), 6) + 0.0


def guard(attempt: int, limit: int, stats: Any, what: str) -> None:
    if attempt > limit:
        raise RuntimeError(f"{what}: no acceptance after {attempt - 1} attempts; rejections {stats.rejections}")
