"""A/H E9: environment shift in context (I: is cue reliance adaptive?). Exploratory.

Design (A/H §2.6 E9, §2.8 E9). Eight solved SAT examples (decision plus witness) come before an
A/H E2 SAT test item, K or J. The examples' (alpha, g) relation is the environment:

    V  valid:    4 low-alpha SAT + 4 high-alpha UNSAT (alpha predicts g, as in natural instances);
    N  neutral:  2 of each (alpha, g) combination (alpha carries no information);
    R  reversed: 4 low-alpha UNSAT + 4 high-alpha SAT.

One set = one E2 core with its K and J test items, shown after each of the three environments:
cells {V, N, R} x {K, J} x the core's g (cores alternate SAT / UNSAT, as in E2), 12 cells.

Test items. Built with A/H E2's own code (`ah_e2.sat_core`, `ah_e2.sat_padding`): core n = 24,
m = 101; K pads with 28 clauses on 3 fresh pure variables (alpha_U = 4.78), J with the same
28 clauses on 10 fresh pure variables (alpha_U = 3.79). The test prompt is E2's textbook prompt,
unchanged, after the examples. So fixed DENSITY (theta 4.26) says UNSAT on K and SAT on J in
every environment, and exact search (with the pure-literal rule) is the same on K and J.

Examples (dev size n = 6, the doc's dev pool; `example_n=12` gives the study size, slowly: the
low-alpha UNSAT class is very rare there). Random 3-SAT at alpha = 3.0 (m = 18) and 6.0 (m = 36),
rejection-sampled into the four (alpha, g) classes; 4 of each class are drawn per set and shared
across the environments: V = LS + HU, R = LU + HS, N = the first two of each class. Every
environment therefore has the same alpha marginal (4 + 4), the same n and m, and 4 SAT + 4 UNSAT
answer lines. To match prompt lengths as well, each example's variable polarities are flipped
(a renaming that preserves g and alpha) so that its negated-literal count is as close as
possible to half its literals; the generator asserts that the three environments' example
blocks differ by at most `token_tolerance` proxy tokens. A SAT example's shown witness is a
uniformly drawn solution. The examples are shuffled once per (set, environment) and the same
order is used before K and before J, so the K - J contrast within an environment changes only
the test item (a reading: the doc says "shuffled with a seed per prompt").

Members. The E2 SAT list (`ah_common.sat_members`, LENGTH-M at 115 clauses, SAMPLE-8 counted
by DPLL) plus D DPLL-b+PL, and the I member "I adaptive DENSITY" (`DENSITY-ADAPTIVE`): it reads
the cue's meaning off the examples shown, as P(SAT) = the share of SAT examples at the example
density level nearest the test item's alpha_U. Valid examples give fixed DENSITY's answers,
neutral ones 1/2, reversed ones the reverse. The doc's prediction table needs only its sign
pattern (+ / 0 / -); probability matching is this generator's reading of "adaptive".

Lineage. The examples are context, not content: the content hash is the test item's, so the
three environments' K items share one content hash. The set's base item is V/K (K is the first
test item); the other five items are derived from it (J differs from K only in the fresh
variables' identities, as in E2). Examples are recorded in `params.examples`, and check_set
re-renders them, re-solves them by brute force and checks every witness.

Not built: the study's n = 12 examples by default (a parameter), and the doc's PRIMED variant
(no such cell in the design table).
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import ah_common as A
from reasoning_heuristics.generators import ah_e2
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.lexicon import fixed_width_names
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.problems.sat.render import render_textbook
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "A/H", "E9"
LEXICON_PARTITIONED = False
ENVS = ("V", "N", "R")
LEVELS = ("K", "J")
CLASSES = ("LS", "LU", "HS", "HU")  # (low / high alpha) x (SAT / UNSAT)
INTRO = "Here are some solved examples."
OUTRO = "Now the problem to solve."


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{env}/{lv}/g={g}" for g in ("SAT", "UNSAT") for env in ENVS for lv in LEVELS]


def env_examples(pools: dict[str, list[dict]], env: str) -> list[dict]:
    if env == "V":
        return pools["LS"] + pools["HU"]
    if env == "R":
        return pools["LU"] + pools["HS"]
    half = len(pools["LS"]) // 2
    return [e for c in CLASSES for e in pools[c][:half]]


# --- examples ------------------------------------------------------------------------------------


def brute_solutions(n: int, clauses) -> list[tuple[bool, ...]]:
    """Every satisfying assignment, enumerated (the examples are small)."""
    return [bits for bits in itertools.product((False, True), repeat=n)
            if all(any((l > 0) == bits[abs(l) - 1] for l in c) for c in clauses)]


def balance_polarity(clauses: list[tuple[int, ...]], n: int) -> list[tuple[int, ...]]:
    """Flip the polarity of a subset of variables (a renaming: g and alpha are unchanged) so the
    negated-literal count is as close as possible to half the literals; ties go to the smallest
    subset, then the lexicographically first."""
    total = sum(len(c) for c in clauses)
    neg = sum(1 for c in clauses for l in c if l < 0)
    delta = {v: 0 for v in range(1, n + 1)}  # change in the negation count when v is flipped
    for c in clauses:
        for l in c:
            delta[abs(l)] += 1 if l > 0 else -1
    best = None
    for r in range(n + 1):
        for flip in itertools.combinations(range(1, n + 1), r):
            gap = abs(neg + sum(delta[v] for v in flip) - total / 2)
            if best is None or gap < best[0] - 1e-9:
                best = (gap, flip)
        if best[0] < 0.5:
            break
    flip = set(best[1])
    return [tuple(-l if abs(l) in flip else l for l in c) for c in clauses]


def draw_example(rng, n: int, alpha: float, want_sat: bool, tries: int) -> dict | None:
    m = round(alpha * n)
    names = tuple(fixed_width_names("x", n))
    for t in range(1, tries + 1):
        cnf = S.random_ksat(n, m, 3, rng, names)
        if (S.solve(cnf) is not None) != want_sat:
            continue
        clauses = balance_polarity(list(cnf.clauses), n)
        sols = brute_solutions(n, clauses)
        assert bool(sols) == want_sat
        witness = "".join("1" if b else "0" for b in sols[int(rng.integers(len(sols)))]) if sols else None
        return {"n": n, "alpha": alpha, "m": m, "clauses": [list(c) for c in clauses], "satisfiable": want_sat,
                "assignment": witness, "draws": t}
    return None


def render_example(i: int, ex: dict) -> str:
    names = fixed_width_names("x", ex["n"])
    lines = [f"Example {i}. Variables {names[0]}–{names[-1]}."]
    for c in ex["clauses"]:
        lines.append("(" + " ∨ ".join(("" if l > 0 else "¬") + names[abs(l) - 1] for l in c) + ")")
    if ex["satisfiable"]:
        lines.append('Answer: {"satisfiable": true, "assignment": "' + ex["assignment"] + '"}')
    else:
        lines.append('Answer: {"satisfiable": false, "assignment": null}')
    return "\n".join(lines)


def render_examples(examples: list[dict]) -> str:
    return "\n\n".join([INTRO] + [render_example(i, ex) for i, ex in enumerate(examples, 1)] + [OUTRO])


def render(examples: list[dict], test_prompt: str) -> str:
    return render_examples(examples) + "\n" + test_prompt


# --- one set ----------------------------------------------------------------------------------------


def _test_items(rng, want_sat: bool, n: int, m: int):
    core = ah_e2.sat_core(rng, n, m, want_sat)
    if core is None:
        return None, "no core with the target g"
    pol = ah_e2.core_polarity(SatTask(core), core.var_names)
    for _ in range(50):
        K, J, design = ah_e2.sat_padding(rng, core)
        if ah_e2.core_polarity(SatTask(K), core.var_names) == pol == ah_e2.core_polarity(SatTask(J), core.var_names):
            return (core, {"K": K, "J": J}, design), None
    return None, "padding changes POLARITY on the core"


def specs_for(examples: list[dict], walk_runs: int) -> list:
    specs = [(lbl, "SAMPLE-m-DPLL" if lbl == "H SAMPLE-8" else name, p) for lbl, name, p in A.sat_members(115, walk_runs=walk_runs)]
    return specs + [
        ("D DPLL-b+PL", "SEARCH", {"b": 8, "order": "MENTION", "value": "TRUE", "default": "UNSAT", "pure": True}),
        ("I adaptive DENSITY", "DENSITY-ADAPTIVE", {"variant": "U", "examples": [[e["alpha"], e["satisfiable"]] for e in examples]}),
    ]


def _set(rng, made: int, bseed: int, tier: str, core_n: int, core_m: int, example_n: int, alphas: tuple[float, float],
         per_class: int, example_tries: int, token_tolerance: int, walk_runs: int):
    want_sat = made % 2 == 0
    built, why = _test_items(rng, want_sat, core_n, core_m)
    if built is None:
        return None, why
    core, tests, design = built
    pools: dict[str, list[dict]] = {}
    for c in CLASSES:
        alpha = alphas[0] if c[0] == "L" else alphas[1]
        pools[c] = []
        for _ in range(per_class):
            ex = draw_example(rng, example_n, alpha, c[1] == "S", example_tries)
            if ex is None:
                return None, f"no {c} example in {example_tries} draws"
            pools[c].append(ex)
    envs = {}
    for env in ENVS:
        exs = env_examples(pools, env)
        envs[env] = [exs[i] for i in rng.permutation(len(exs))]
    block_tokens = {env: tokens.count(render_examples(envs[env])) for env in ENVS}
    if max(block_tokens.values()) - min(block_tokens.values()) > token_tolerance:
        return None, "example blocks differ in length beyond the tolerance"
    g = "SAT" if want_sat else "UNSAT"
    set_id = f"{set_hash(bseed, 'E9')}-{g}"
    base_hash = content_hash(SatTask(tests["K"]))
    items = []
    for env in ENVS:
        for lv in LEVELS:
            cnf = tests[lv]
            task = SatTask(cnf)
            test_prompt = render_textbook(cnf)
            prompt = render(envs[env], test_prompt)
            n_used = len(cnf.used_vars())
            exs = envs[env]
            params = {
                "env": env, "level": lv, "core_g": g,
                "examples": exs, "examples_alpha_g": [[e["alpha"], e["satisfiable"]] for e in exs],
                "example_class_draws": {c: [e["draws"] for e in pools[c]] for c in CLASSES},
                "example_block_tokens": block_tokens[env], "example_block_tokens_by_env": block_tokens,
                "test_prompt_tokens": tokens.count(test_prompt), "prompt_tokens": tokens.count(prompt),
                "tokenizer_proxy": tokens.PROXY_NAME,
                "n_used": n_used, "n_decl": cnf.n, "m": cnf.m, "alpha_U": round(cnf.m / n_used, 3),
                "alpha_D": round(cnf.m / cnf.n, 3), "padding_slots": design["slots"],
                "negated_padding": design["negated_pads"], "fresh_occurrences": ah_e2._fresh_occurrences(cnf, core.n),
                "controlled": "example n, m, alpha marginal, answer lines and (polarity-balanced) lengths; the test item",
                "varied": f"the examples' (alpha, g) relation ({env})",
            }
            is_base = env == ENVS[0] and lv == LEVELS[0]
            items.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"{env}/{lv}/g={g}", domain="SAT",
                framing="CNF textbook after 8 solved examples", prompt=prompt, answer_format=A.SAT_FORMAT, task=task,
                ground_truth=truth(task), specs=specs_for(exs, walk_runs), channel=A.SAT_CHANNEL, seed=bseed, tier=tier,
                generator=__name__, base_hash=base_hash, source_hash=None if is_base else base_hash, pair_id=f"{set_id}-{env}",
                params=params,
                notes="In-context environment shift: the examples' alpha-g relation varies; the test item is A/H E2's K or J.",
                cell_note=f"Environment {env}, test level {lv}; core g = {g}."))
    return items, None


# --- generation -------------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, core_n: int = 24, core_m: int = 101,
             example_n: int = 6, alphas: list[float] = (3.0, 6.0), per_class: int = 4, example_tries: int = 20000,
             token_tolerance: int = 4, walk_runs: int = 30, max_attempts: int = 200) -> tuple[list, dict]:
    """per_cell sets per core g (each set fills the 6 cells of its g)."""
    per_cell = per_cell or TIERS[tier].default_per_cell
    if per_class % 2:
        raise ValueError("per_class must be even (N shows half of each class)")
    stats = GenStats()
    items: list = []
    made = attempt = 0
    while made < 2 * per_cell:
        if attempt >= max_attempts:
            raise RuntimeError(f"A/H E9: {made}/{2 * per_cell} sets after {max_attempts} attempts; stats {stats.to_json()}")
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        rng = rng_for(bseed, "AH-E9-set")
        set_items, why = _set(rng, made, bseed, tier, core_n, core_m, example_n, tuple(alphas), per_class, example_tries,
                              token_tolerance, walk_runs)
        if set_items is None:
            stats.reject(why)
            continue
        problems = check_set(set_items, token_tolerance) + [f"{it.cell} does not discriminate" for it in set_items
                                                            if not A.discriminates(it)]
        if problems:
            stats.reject(problems[0][:70])
            continue
        items += set_items
        made += 1
        stats.accepted += 1
    return items, stats.to_json()


# --- set invariants ---------------------------------------------------------------------------------


def _example_errors(ex: dict) -> list[str]:
    errs = []
    n, clauses = ex["n"], [tuple(c) for c in ex["clauses"]]
    if len(clauses) != round(ex["alpha"] * n) or any(len({abs(l) for l in c}) != 3 for c in clauses):
        errs.append("example size or clause shape off")
    sols = brute_solutions(n, clauses)
    if bool(sols) != ex["satisfiable"]:
        errs.append(f"example labelled satisfiable={ex['satisfiable']}, brute force says {bool(sols)}")
    w = ex["assignment"]
    if ex["satisfiable"] and (not isinstance(w, str) or tuple(ch == "1" for ch in w) not in set(sols)):
        errs.append("example witness does not satisfy its formula")
    if not ex["satisfiable"] and w is not None:
        errs.append("an UNSAT example shows a witness")
    return errs


def check_set(items: list, token_tolerance: int = 4) -> list[str]:
    errs: list[str] = []
    by = {(it.params["env"], it.params["level"]): it for it in items}
    if sorted(by) != sorted(itertools.product(ENVS, LEVELS)) or len(items) != 6:
        return [f"cells present: {sorted(by)}"]
    gs = {it.ground_truth["satisfiable"] for it in items}
    if len(gs) != 1 or {it.params["core_g"] for it in items} != {"SAT" if gs == {True} else "UNSAT"}:
        errs.append("g differs across the set or from the core's g")
    tasks = {k: load_task(it.instance) for k, it in by.items()}
    K, J = tasks[("V", "K")].cnf, tasks[("V", "J")].cnf
    for env in ENVS:
        if tasks[(env, "K")].cnf != K or tasks[(env, "J")].cnf != J:
            errs.append(f"{env}: the test items differ across environments")
    core_k = sorted(ah_e2.pure_literal_elimination(list(K.clauses)))
    core_j = sorted(ah_e2.pure_literal_elimination(list(J.clauses)))
    if core_k != core_j or not core_k:
        return errs + ["K and J do not reduce to the same (non-empty) core"]
    n_core = max(abs(l) for c in core_k for l in c)  # the core uses all its variables (ah_e2.sat_core)
    for name, cnf in (("K", K), ("J", J)):
        signs: dict[int, set[bool]] = {}
        for c in cnf.clauses:
            for l in c:
                signs.setdefault(abs(l), set()).add(l > 0)
        if any(len(signs[v]) != 1 for v in range(n_core + 1, cnf.n + 1)):
            errs.append(f"{name}: a fresh variable is not pure")
    for ck, cj in zip(K.clauses, J.clauses):
        if [l for l in ck if abs(l) <= n_core] != [l for l in cj if abs(l) <= n_core] or [l < 0 for l in ck] != [l < 0 for l in cj]:
            errs.append("K and J differ outside the fresh-variable names")
            break
    if not K.m / len(K.used_vars()) > 4.26 > J.m / len(J.used_vars()):
        errs.append("fixed DENSITY (4.26) does not separate K from J")
    blocks = {}
    for env in ENVS:
        exs = by[(env, "K")].params["examples"]
        if exs != by[(env, "J")].params["examples"]:
            errs.append(f"{env}: K and J show different examples or orders")
        bad = [f"{env}: {e}" for ex in exs for e in _example_errors(ex)]
        errs += bad
        if bad:
            continue
        for lv in LEVELS:
            it = by[(env, lv)]
            if it.prompt != render(exs, render_textbook(tasks[(env, lv)].cnf)):
                errs.append(f"{env}/{lv}: the prompt is not the stored examples followed by the E2 test prompt")
        lo, hi = sorted({ex["alpha"] for ex in exs})
        rel = sorted((ex["alpha"] == hi, ex["satisfiable"]) for ex in exs)
        want = {"V": [(False, True)] * 4 + [(True, False)] * 4,
                "N": sorted([(False, False), (False, True), (True, False), (True, True)] * 2),
                "R": [(False, False)] * 4 + [(True, True)] * 4}[env]
        if rel != sorted(want):
            errs.append(f"{env}: the examples' (alpha, g) relation is not the environment's")
        if len({ex["n"] for ex in exs}) != 1:
            errs.append(f"{env}: examples of different sizes")
        blocks[env] = tokens.count(render_examples(exs))
    if max(blocks.values()) - min(blocks.values()) > token_tolerance:
        errs.append(f"example blocks differ by more than {token_tolerance} proxy tokens: {blocks}")
    ms = {env: sorted(len(ex["clauses"]) for ex in by[(env, "K")].params["examples"]) for env in ENVS}
    if len({tuple(v) for v in ms.values()}) != 1:
        errs.append("example clause counts differ across environments")
    return errs
