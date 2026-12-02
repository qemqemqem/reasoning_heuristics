"""Shared pieces of the mp-a generators (E E1, E2, E3): names, the clause renderer, answer
instructions, the formula builders, and the member lists read on one variable's value.

Kept apart from any `e_common.py` while another pass builds E4-E6 at the same time; a later pass
may merge the two.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pysat.solvers import Minisat22

from reasoning_heuristics.problems.sat.cnf import CNF

# Short common English nouns (one letter run each, so one token under the repo's proxy; E §2.4
# asks for single tokens under the panel tokenizers, which the runner checks before a pilot).
WORDS = tuple(dict.fromkeys((
    "ant apple arm bag ball band bank barn bat bay beam bean bear bed bee bell belt bench bike bird boat bone book boot "
    "bowl box bread brick bridge brush bus cake camp cap car card cart cat cave chair chalk cheese chest clock cloud coat "
    "coin cone cook cord corn cow crab cup deer desk dish dog door dot dove drum duck dust egg elk fan farm fence fern "
    "field fig film fish flag flute fog fork fox frog gate gem gift glass glove goat gold grape grass hall hat hawk hay "
    "hill hive hook horn horse house ink iron jam jar jet key king kite lake lamp leaf lime lion lock log map mask milk "
    "mill mint moon moss mouse mug nail nest net nut oak oar owl pan park pear pen pig pin pipe plum pond pot quilt "
    "rain rake ring road rock roof rope rose rug sail salt sand seal seed shed sheep shell ship shoe silk sink sky "
    "snail snow sock soup spoon star stone stove sun swan table tent tile toad tower toy train tree truck tub vase "
    "vine wall wand wave web well whale wheat wheel wind wing wolf wood yard yarn zoo"
).split()))

CNF_HEAD = ("Below is a Boolean formula in conjunctive normal form. Each numbered line is a clause; a clause is "
            "satisfied when at least one of its literals is true, and \"not x\" is the negation of variable x.")
THINK = "Think it through as carefully as you need."


def value_format(target: str) -> str:
    """The answer format string the scorer parses as one variable's truth value."""
    return f"After the line ANSWER:, only the value of {target}: True or False"


VALUE_INSTRUCTION = f'{THINK} Finish with a final line that is exactly "ANSWER: True" or "ANSWER: False".'
SAT_DECISION_FORMAT = "sat_json"
COL_DECISION_FORMAT = "col_json"
SAT_DECISION_INSTRUCTION = (f"{THINK} Finish with your answer as JSON on its own final line, exactly "
                            '{"satisfiable": true} or {"satisfiable": false}.')
COL_DECISION_INSTRUCTION = (f"{THINK} Finish with your answer as JSON on its own final line, exactly "
                            '{"possible": true} or {"possible": false}.')


def names(k: int, rng: np.random.Generator, pool: tuple[str, ...] = WORDS) -> list[str]:
    """k distinct names in a random order (a fresh random mapping per item, E §2.4.5)."""
    if k > len(pool):
        raise ValueError(f"{k} names asked from a pool of {len(pool)}")
    return [pool[int(i)] for i in rng.choice(len(pool), size=k, replace=False)]


def render_literal(cnf: CNF, lit: int) -> str:
    return cnf.name(lit) if lit > 0 else "not " + cnf.name(lit)


def render_clauses(cnf: CNF) -> str:
    return "\n".join(f"{i}. (" + " or ".join(render_literal(cnf, l) for l in c) + ")" for i, c in enumerate(cnf.clauses, 1))


def render_cnf(cnf: CNF, question: str, instruction: str) -> str:
    return f"{CNF_HEAD}\n\nClauses:\n{render_clauses(cnf)}\n\n{question}\n{instruction}"


def random_3sat(rng: np.random.Generator, variables: list[int], m: int) -> list[tuple[int, ...]]:
    """m clauses of 3 distinct variables from `variables` (1-based indices), uniform signs."""
    out = []
    for _ in range(m):
        vs = rng.choice(len(variables), size=3, replace=False)
        out.append(tuple(int(variables[int(i)]) * (1 if rng.integers(2) else -1) for i in vs))
    return out


def exact_sat(clauses) -> bool:
    with Minisat22(bootstrap_with=[list(c) for c in clauses]) as s:
        return bool(s.solve())


def shuffle_literals(clauses: list[tuple[int, ...]], rng: np.random.Generator) -> list[tuple[int, ...]]:
    return [tuple(c[int(i)] for i in rng.permutation(len(c))) for c in clauses]


def value_members(*, bp_ts: tuple, causal_ts: tuple = (2,), local_rs: tuple = (1, 3), wp_ts: tuple = (1, 3),
                  up_ks: tuple = (2, 4, 7), walk_flips: int = 60, walk_runs: int = 30, noise_runs: int = 30,
                  search_budget: int | None = None, e_in_d_budgets: tuple = (None,),
                  search_complete: bool = True) -> list[tuple[str, str, dict[str, Any]]]:
    """The members read on the target's value (E §2.3's competitor table)."""
    specs: list[tuple[str, str, dict[str, Any]]] = [("exact", "EXACT/value", {})]
    specs += [(f"E BP-{'∞' if t is None else t}", "BP-t/value", {"t": t}) for t in bp_ts]
    specs += [(f"E BP-{t}-CAUSAL", "BP-t-CAUSAL/value", {"t": t}) for t in causal_ts]
    specs += [(f"E LOCAL-EXACT-{r}", "LOCAL-EXACT-r/value", {"r": r}) for r in local_rs]
    specs += [(f"E/B1 WP-{t}", "WP-t/value", {"t": t}) for t in wp_ts]
    specs += [(f"B1 UP-{k}", "UP-k/value", {"k": k}) for k in up_ks]
    specs += [(f"E∘D E-in-D (BP-2 values{'' if b is None else f', b={b}'})", "E-in-D/value",
               {"t": 2} if b is None else {"t": 2, "b": b}) for b in e_in_d_budgets]
    specs += [
        ("B1∘C0 EQ-CONTRACT+POL", "EQ-CONTRACT+POL/value", {}),
        ("C0 POLARITY", "POLARITY", {}),
        ("C1 GREEDY", "GREEDY", {"order": "MENTION", "mode": "INFEAS"}),
    ]
    if search_complete:
        specs.append(("D DPLL-POL (complete)", "SEARCH", {"b": None, "order": "MENTION", "value": "POLARITY"}))
    specs.append(("D DPLL-POL (b=0: UP + polarity)", "SEARCH", {"b": 0, "order": "MENTION", "value": "POLARITY", "default": "SAT-FILL"}))
    if search_budget is not None:
        specs.append((f"D DPLL-POL (b={search_budget})", "SEARCH",
                      {"b": search_budget, "order": "MENTION", "value": "POLARITY", "default": "SAT-FILL"}))
    specs += [
        (f"F WALK-{walk_flips}", "WALK-k/value", {"flips": walk_flips, "runs": walk_runs, "p": 0.5, "seed": 0}),
        ("H SAMPLER", "SAMPLER/value", {}),
        ("A1 ALWAYS-TRUE", "ALWAYS-TRUE/value", {}),
        ("A2 PRIMACY", "PRIMACY/value", {}),
        ("A2 RECENCY", "RECENCY/value", {}),
        ("NOISY-EXACT", "NOISY-EXACT/value", {"p": 0.01}),
        ("PERCEPTION-NOISE", "PERCEPTION-NOISE/value", {"runs": noise_runs, "seed": 0}),
        ("H RANDOM", "RANDOM/value", {}),
    ]
    return specs


# --- building formulas from named parts -------------------------------------------------------------


class Builder:
    """Variables by symbolic key (1-based indices in creation order) and clauses with a tag each."""

    def __init__(self) -> None:
        self.index: dict[Any, int] = {}
        self.clauses: list[tuple[int, ...]] = []
        self.tags: list[str] = []

    def var(self, key: Any) -> int:
        if key not in self.index:
            self.index[key] = len(self.index) + 1
        return self.index[key]

    def lit(self, key: Any, positive: bool = True) -> int:
        v = self.var(key)
        return v if positive else -v

    def add(self, tag: str, *lits: int) -> int:
        self.clauses.append(tuple(lits))
        self.tags.append(tag)
        return len(self.clauses) - 1

    def equivalence(self, tag: str, a: Any, b: Any, anti: bool = False) -> list[int]:
        """a ≡ b as (a ∨ ¬b), (¬a ∨ b); a ≡ ¬b as (a ∨ b), (¬a ∨ ¬b)."""
        return [self.add(tag, self.lit(a), self.lit(b, anti)), self.add(tag, self.lit(a, False), self.lit(b, not anti))]

    @property
    def n(self) -> int:
        return len(self.index)


def backbone(clauses: list[tuple[int, ...]], n: int) -> dict[int, bool] | None:
    """Every backbone variable's value (incremental MiniSat: one solution, then one call per
    variable with the opposite value assumed), or None if unsatisfiable."""
    with Minisat22(bootstrap_with=[list(c) for c in clauses]) as s:
        if not s.solve():
            return None
        sol = {abs(l): l > 0 for l in s.get_model()}
        out = {}
        for v in range(1, n + 1):
            if v in sol and not s.solve(assumptions=[-v if sol[v] else v]):
                out[v] = sol[v]
        return out


def sample_core(rng: np.random.Generator, n: int, alpha: tuple[float, float], max_bias: float, min_backbone: float,
                ts: tuple = tuple(range(9)) + (None,)) -> tuple[dict[str, Any] | None, str]:
    """E §2.13 core: random 3-SAT on n variables at α ~ U[alpha], accepted when satisfiable, the
    backbone covers >= min_backbone of the variables, and some backbone variable has
    max_t |β_t| < max_bias over BP-t, t in `ts` (None = the fixed point); c* is the least-biased
    one. Returns (core, "") or (None, rejection reason)."""
    from reasoning_heuristics.heuristics.mp_a import bp_run

    a = float(rng.uniform(*alpha))
    m = int(round(a * n))
    clauses = random_3sat(rng, list(range(1, n + 1)), m)
    bb = backbone(clauses, n)
    if bb is None:
        return None, "core UNSAT"
    if len(bb) < min_backbone * n:
        return None, "core backbone too small"
    cnf = CNF(tuple(f"k{i}" for i in range(1, n + 1)), tuple(clauses))
    runs = {t: bp_run(cnf, t)["beta"] for t in ts}
    bias = {v: max(abs(runs[t][v - 1]) for t in ts) for v in bb}
    c_star = min(bias, key=lambda v: (bias[v], v))
    if bias[c_star] >= max_bias:
        return None, "no BP-uninformative backbone variable"
    return {"clauses": clauses, "n": n, "alpha": round(a, 4), "c_star": c_star, "c_star_value": bb[c_star],
            "c_star_bias": round(bias[c_star], 6) + 0.0, "backbone_size": len(bb)}, ""


def place(order: list[int], block: list[int], positions: list[int]) -> list[int]:
    """Remove the clause ids in `block` from `order`, then insert them at the given final positions
    (ascending), in block order."""
    rest = [c for c in order if c not in set(block)]
    out: list[int] = []
    it = iter(rest)
    want = dict(zip(positions, block))
    for p in range(len(order)):
        out.append(want[p] if p in want else next(it))
    return out


def cyclomatic(clauses: list[tuple[int, ...]]) -> int:
    """Independent cycles of a factor graph (edges - nodes + components)."""
    import networkx as nx

    g = nx.Graph()
    for i, c in enumerate(clauses):
        for l in c:
            g.add_edge(("c", i), ("v", abs(l)))
    return g.number_of_edges() - g.number_of_nodes() + nx.number_connected_components(g)
