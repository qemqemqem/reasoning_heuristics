"""A/H E7: error systematicity, perception and noise (NOISY-EXACT, PERCEPTION-NOISE, RANDOM).

Design (A/H §2.6 E7, §2.8 E7). Are a model's errors systematic (fixed by the item, the same
across renderings that keep the relevant cue) or exchangeable noise, and are invalid witnesses
explained by misreading (aligned with what an echo shows was misread) or by execution slips?

- Rendering sets (cells {D}/R0 ... {D}/R3). One base instance near the hardness peak, shown
  four ways:
      R0  as generated;
      R1  renamed: a random permutation with no fixed point of the variable indices (SAT), of
          the people's names among themselves (COL) or of the atoms among themselves (ENT);
          every token count is kept (fixed-width x01.. names, single-token names, single-word
          device atoms);
      R2  shuffled: clause order and literal order within clauses (SAT); people order, pair
          order and the order within each pair (COL); premise order, disjunct order and
          conjunct order (ENT);
      R3  R1's renaming and R2's shuffle together (the same permutations).
  Each item records the renaming (R0 name -> shown name) and the shuffle, so witnesses can be
  mapped back to R0, and the runner's sample count (`samples`: 2 for R0 and R3, 1 for R1 and R2).
- Echo sets (cells {D}/echo): one base instance shown with the copy instruction ("First, copy
  every clause / pair / fact exactly, as a JSON list of strings ... Then answer: ...") in place
  of the question line; a separate pool of bases, as the doc's 150 echo items per domain (SAT
  at n = 16).

Domains and sizes (the doc's values near n*; bases drawn like the E3 sweep, with no rejection
on the answer, so g is recorded rather than balanced):
- SAT: random 3-SAT, n alternating 20 / 24, alpha = 4.2 (m = 84 / 101); echo n = 16 (m = 67).
- COL: G(n = 20, m = 44) (mean degree 4.4) on 20 people, k = 3, random listing and pair order.
- ENT-OPEN: 8 atoms, all mentioned, 5-6 machine-facts premises (one categorical conjunction,
  the rest "either ... or"), consistent, with at least one entailed literal that is not a
  stated fact;
  the question asks for every single-part fact that must hold.

Members: SAT lists ah_common.sat_members plus C1 GREEDY and D DPLL-b in index order (they
change under renaming; the mention-order versions change under shuffling); COL lists
ah_common.col_members plus FIRST-FIT and DPLL-b in name order; ENT lists exact, A1 NONE and
ECHO, A2 FREQ / PRIMACY / RECENCY, NOISY-EXACT, PERCEPTION-NOISE, B1 UP-2 and B4 FIRST /
MATCH-A in their OPEN forms (heuristics/ah_b.py). The likelihood preview is on the decision
channel for SAT and COL (as in the library's E7 matrix) and on the answer itself for ENT-OPEN;
the E7 analyses (variance components, wrong-answer entropy, violation profile, echo alignment)
read the raw witnesses across renderings and samples.

Readings of the doc and deviations (also in the PR):
- The doc draws bases "from the E3 generator in the cells nearest each model's n*"; E3 is built
  by another agent in parallel, so bases are drawn here with E3's recipe (uniform random 3-SAT,
  G(n, m)) at the doc's sizes.
- Renamings are derangements (no name keeps its place), so R1 differs from R0 everywhere; the
  doc says "a random permutation", and a random one leaves ~1 name fixed on average (more,
  by chance, on ENT's 8 atoms).
- COL's shuffle also permutes the people listing (the doc names clause, edge and premise order):
  without it FIRST-FIT in listing order, the C1 member the shuffle component is meant to catch,
  would not move.
- Echo items are their own bases (the doc's separate echo pool; SAT at n = 16), not copies of
  the rendering sets' R0.
- ENT-OPEN omits RANDOM and SAMPLE-m: §1.5 defines neither for open answers (RANDOM's answer
  space, every consistent literal set, would put all its mass on "other"), and NOISY-EXACT's
  open form puts (1 - p)^(2·atoms) on the exact answer and the rest on other.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import ah_common as A
from reasoning_heuristics.generators.ah_e1 import random_premises
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash, witness_channel
from reasoning_heuristics.heuristics.entailment import effective_premises, entailed_literals, is_categorical
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, SatTask, load_task
from reasoning_heuristics.lexicon import DEVICES, PEOPLE, fixed_width_names
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.coloring.render import render_rooms
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.problems.sat.render import render_textbook
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "A/H", "E7"
LEXICON_PARTITIONED = False
DOMAINS = ("SAT", "COL", "ENT")
RENDERINGS = ("R0", "R1", "R2", "R3")
SAMPLES = {"R0": 2, "R1": 1, "R2": 1, "R3": 2}
K = 3

SAT_QUESTION = "Is there an assignment of truth values to the variables that satisfies every clause?"
COL_QUESTION = f"Is there an assignment of people to rooms 1–{K} that follows this rule?"
ENT_QUESTION = "Question: Which facts about single parts of the machine"
ECHO = {
    "SAT": (SAT_QUESTION, 'First, copy every clause exactly, as a JSON list of strings such as ["x01 ∨ ¬x02 ∨ x03", ...]. '
                          "Then answer: is there an assignment of truth values to the variables that satisfies every clause?"),
    "COL": (COL_QUESTION, 'First, copy every listed pair exactly, as a JSON list of strings such as ["<name>–<name>", ...]. '
                          f"Then answer: is there an assignment of people to rooms 1–{K} that follows this rule?"),
    "ENT": (ENT_QUESTION, "Question: First, copy every fact exactly, as a JSON list of strings, one string per fact. "
                          "Then answer: which facts about single parts of the machine"),
}


def cells(params: dict[str, Any]) -> list[str]:
    out = []
    for d in params.get("domains", DOMAINS):
        if d not in DOMAINS:
            raise ValueError(f"unknown domain {d!r}")
        out += [f"{d}/{r}" for r in RENDERINGS] + [f"{d}/echo"]
    return out


def with_echo(prompt: str, domain: str) -> str:
    old, new = ECHO[domain]
    if prompt.count(old) != 1:
        raise ValueError(f"{domain}: the question line occurs {prompt.count(old)} times")
    return prompt.replace(old, new)


def _perm(rng, n: int) -> list[int]:
    return [int(i) for i in rng.permutation(n)]


def _derangement(rng, n: int) -> list[int]:
    """A uniformly random permutation with no fixed point (rejection; about e draws)."""
    while True:
        p = _perm(rng, n)
        if all(p[i] != i for i in range(n)):
            return p


# --- SAT ------------------------------------------------------------------------------------------


def sat_rename(cnf: CNF, mapping: dict[str, str]) -> CNF:
    """Variable v is shown as mapping[v]; the clause and literal order are kept."""
    to = {cnf.index(a): cnf.index(b) for a, b in mapping.items()}
    return CNF(cnf.var_names, tuple(tuple((1 if l > 0 else -1) * to[abs(l)] for l in c) for c in cnf.clauses))


def sat_shuffle(cnf: CNF, shuffle: dict[str, Any]) -> CNF:
    """Position i shows clause shuffle["clauses"][i], its literals in order shuffle["literals"][i]."""
    return CNF(cnf.var_names, tuple(tuple(cnf.clauses[j][k] for k in ks)
                                    for j, ks in zip(shuffle["clauses"], shuffle["literals"])))


def sat_draws(rng, cnf: CNF) -> tuple[dict[str, str], dict[str, Any]]:
    names = list(cnf.var_names)
    p = _derangement(rng, len(names))
    mapping = {names[i]: names[p[i]] for i in range(len(names))}
    order = _perm(rng, cnf.m)
    return mapping, {"clauses": order, "literals": [_perm(rng, len(cnf.clauses[j])) for j in order]}


def sat_specs(walk_runs: int) -> list:
    return A.sat_members(90, walk_runs=walk_runs) + [
        ("C1 GREEDY (index order)", "GREEDY", {"order": "INDEX", "mode": "ABORT"}),
        ("D DPLL-b (index order)", "SEARCH", {"b": 8, "order": "INDEX", "value": "TRUE", "default": "UNSAT"}),
    ]


def _sat_params(cnf: CNF) -> dict[str, Any]:
    return {"n": cnf.n, "m": cnf.m, "alpha": round(cnf.m / cnf.n, 4), "n_used": len(cnf.used_vars())}


# --- COL ------------------------------------------------------------------------------------------


def col_base(rng, n: int, m: int) -> Graph:
    names = [PEOPLE[i] for i in rng.choice(len(PEOPLE), size=n, replace=False)]
    g = G.random_gnm(names, m, rng)
    edges = [g.edges[i] for i in rng.permutation(m)]
    flips = rng.integers(0, 2, size=m)
    return Graph(tuple(names), tuple((v, u) if f else (u, v) for (u, v), f in zip(edges, flips)))


def col_rename(g: Graph, mapping: dict[str, str]) -> Graph:
    return Graph(tuple(mapping[v] for v in g.vertices), tuple((mapping[u], mapping[v]) for u, v in g.edges))


def col_shuffle(g: Graph, shuffle: dict[str, Any]) -> Graph:
    edges = [g.edges[j] for j in shuffle["pairs"]]
    return Graph(tuple(g.vertices[i] for i in shuffle["people"]),
                 tuple((v, u) if f else (u, v) for (u, v), f in zip(edges, shuffle["swap"])))


def col_draws(rng, g: Graph) -> tuple[dict[str, str], dict[str, Any]]:
    p = _derangement(rng, g.n)
    mapping = {g.vertices[i]: g.vertices[p[i]] for i in range(g.n)}
    return mapping, {"people": _perm(rng, g.n), "pairs": _perm(rng, g.m), "swap": [int(x) for x in rng.integers(0, 2, size=g.m)]}


def col_specs() -> list:
    return A.col_members(K, 46) + [
        ("C1 FIRST-FIT (name order)", "FF", {"order": "LABEL", "k": K, "mode": "ABORT"}),
        ("D DPLL-b (name order)", "SEARCH", {"b": 20, "order": "LABEL", "default": "IMPOSSIBLE"}),
    ]


# --- ENT ------------------------------------------------------------------------------------------


def _map_lits(f, mapping: dict[str, str]):
    if f[0] == "lit":
        return ("lit", mapping[f[1]], f[2])
    return (f[0], tuple(_map_lits(g, mapping) for g in f[1]))


def ent_rename(premises: tuple, mapping: dict[str, str]) -> tuple:
    return tuple(_map_lits(p, mapping) for p in premises)


def _reorder(f, spec):
    """spec: None for a literal; [order, [child specs in the new order]] for and / or."""
    if f[0] == "lit":
        return f
    order, children = spec
    return (f[0], tuple(_reorder(f[1][j], c) for j, c in zip(order, children)))


def ent_shuffle(premises: tuple, shuffle: dict[str, Any]) -> tuple:
    return tuple(_reorder(premises[j], spec) for j, spec in zip(shuffle["premises"], shuffle["inner"]))


def _draw_spec(rng, f):
    if f[0] == "lit":
        return None
    order = _perm(rng, len(f[1]))
    return [order, [_draw_spec(rng, f[1][j]) for j in order]]


def ent_draws(rng, premises: tuple) -> tuple[dict[str, str], dict[str, Any]]:
    atoms = F.atoms_of(premises)
    p = _derangement(rng, len(atoms))
    mapping = {atoms[i]: atoms[p[i]] for i in range(len(atoms))}
    order = _perm(rng, len(premises))
    return mapping, {"premises": order, "inner": [_draw_spec(rng, premises[j]) for j in order]}


def ent_base(rng, n_atoms: int, prem_range: tuple[int, int], tries: int) -> tuple | None:
    devices = list(DEVICES)
    for _ in range(tries):
        atoms = [f"{d}:{DEVICES[d]}" for d in (devices[i] for i in rng.choice(len(devices), size=n_atoms, replace=False))]
        prem = random_premises(rng, atoms, int(rng.integers(prem_range[0], prem_range[1] + 1)))
        used = F.atoms_of(prem)
        if len(used) != n_atoms or not F.models(list(prem), used):
            continue
        facts = {F.render_lit(a, s) for p in prem if is_categorical(p) for a, s in F.literals(p)}
        if set(entailed_literals(list(effective_premises(EntailmentTask(prem, None, "OPEN"))), used)) - facts:
            return prem
    return None


def ent_specs() -> list:
    return [
        ("exact", "EXACT", {}),
        ("A1 NONE", "NONE", {}),
        ("A1 ECHO", "ECHO", {}),
        ("A2 FREQ", "FREQ-OPEN", {}),
        ("A2 PRIMACY", "PRIMACY-OPEN", {}),
        ("A2 RECENCY", "RECENCY-OPEN", {}),
        ("NOISY-EXACT", "NOISY-EXACT-OPEN", {"p": 0.01}),
        ("PERCEPTION-NOISE", "PERCEPTION-NOISE-OPEN", {"p_d": 0.02, "p_f": 0.01}),
        ("B1 UP-2", "UP-k-OPEN", {"k": 2}),
        ("B4 FIRST", "FIRST", {}),
        ("B4 MATCH", "MATCH-A", {}),
    ]


# --- items ------------------------------------------------------------------------------------------


def _task_and_prompt(domain: str, inst):
    if domain == "SAT":
        return SatTask(inst), render_textbook(inst)
    if domain == "COL":
        return ColouringTask(inst, K), render_rooms(inst, K)
    task = EntailmentTask(inst, None, "OPEN")
    return task, A.render_machine_facts(task)


def _domain_args(domain: str, task, walk_runs: int) -> dict[str, Any]:
    if domain == "SAT":
        return {"framing": "CNF textbook", "answer_format": A.SAT_FORMAT, "specs": sat_specs(walk_runs), "channel": A.SAT_CHANNEL,
                "ground_truth": {**truth(task), "n_solutions": S.count_solutions(task.cnf)}}
    if domain == "COL":
        return {"framing": "rooms (themed)", "answer_format": A.COL_FORMAT, "specs": col_specs(), "channel": A.COL_CHANNEL,
                "ground_truth": truth(task)}
    return {"framing": "machine facts (open)", "answer_format": A.ENT_OPEN_FORMAT, "specs": ent_specs(),
            "channel": witness_channel("entailment"), "ground_truth": truth(task)}


def _size_params(domain: str, inst) -> dict[str, Any]:
    if domain == "SAT":
        return _sat_params(inst)
    if domain == "COL":
        return {"n": inst.n, "m": inst.m, "k": K, "mean_degree": round(2 * inst.m / inst.n, 4)}
    return {"atoms": len(F.atoms_of(inst)), "premises": len(inst)}


RENAME = {"SAT": sat_rename, "COL": col_rename, "ENT": ent_rename}
SHUFFLE = {"SAT": sat_shuffle, "COL": col_shuffle, "ENT": ent_shuffle}
DRAWS = {"SAT": sat_draws, "COL": col_draws, "ENT": ent_draws}


def rendering_set(domain: str, base, rng, bseed: int, tier: str, walk_runs: int) -> list:
    mapping, shuffle = DRAWS[domain](rng, base)
    identity = {a: a for a in mapping}
    insts = {"R0": base, "R1": RENAME[domain](base, mapping), "R2": SHUFFLE[domain](base, shuffle)}
    insts["R3"] = SHUFFLE[domain](insts["R1"], shuffle)
    set_id = f"{set_hash(bseed, domain)}-{domain}"
    base_hash = content_hash(_task_and_prompt(domain, base)[0])
    items = []
    for r in RENDERINGS:
        task, prompt = _task_and_prompt(domain, insts[r])
        args = _domain_args(domain, task, walk_runs)
        params = {"rendering": r, "samples": SAMPLES[r], "renaming": mapping if r in ("R1", "R3") else identity,
                  "shuffle": shuffle if r in ("R2", "R3") else None, **_size_params(domain, insts[r]),
                  "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
                  "controlled": "logical content up to renaming; token counts",
                  "varied": {"R0": "original", "R1": "renamed", "R2": "shuffled", "R3": "renamed and shuffled"}[r]}
        items.append(make_item(vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"{domain}/{r}", domain=domain,
                               prompt=prompt, task=task, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
                               source_hash=None if r == "R0" else base_hash, pair_id=set_id, params=params,
                               notes="Renderings of one instance: witnesses map back to R0 through params.renaming "
                                     "(R0 name -> shown name); params.shuffle gives the shown order.",
                               cell_note=f"Rendering {r}; {SAMPLES[r]} sample(s) per model.", **args))
    return items


def echo_set(domain: str, base, bseed: int, tier: str, walk_runs: int):
    task, plain = _task_and_prompt(domain, base)
    prompt = with_echo(plain, domain)
    set_id = f"{set_hash(bseed, domain, 'echo')}-{domain}-echo"
    params = {"rendering": "echo", "samples": 1, **_size_params(domain, base), "prompt_tokens": tokens.count(prompt),
              "tokenizer_proxy": tokens.PROXY_NAME, "echo_instruction": ECHO[domain][1],
              "controlled": "the R0 template", "varied": "a copy step (the constraints restated as a JSON list) before answering"}
    return make_item(vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"{domain}/echo", domain=domain, prompt=prompt,
                     task=task, seed=bseed, tier=tier, generator=__name__, base_hash=content_hash(task), source_hash=None,
                     pair_id=set_id, params=params,
                     notes="Echo condition: the copied constraints show what was read; PERCEPTION-NOISE predicts the answer's "
                           "violations at the misquoted constraints, NOISY-EXACT predicts no alignment.",
                     cell_note="Echo condition (1 sample per model).", **_domain_args(domain, task, walk_runs))


def draw_base(domain: str, rng, made: int, echo: bool, sat_n: list[int], sat_echo_n: int, sat_alpha: float, col_n: int,
              col_m: int, ent_atoms: int, ent_premises: tuple[int, int], ent_tries: int):
    if domain == "SAT":
        n = sat_echo_n if echo else sat_n[made % len(sat_n)]
        return S.random_ksat(n, round(sat_alpha * n), 3, rng, tuple(fixed_width_names("x", n)))
    if domain == "COL":
        return col_base(rng, col_n, col_m)
    return ent_base(rng, ent_atoms, ent_premises, ent_tries)


# --- generation ------------------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, domains: list[str] | None = None,
             sat_n: list[int] = (20, 24), sat_echo_n: int = 16, sat_alpha: float = 4.2, col_n: int = 20, col_m: int = 44,
             ent_atoms: int = 8, ent_premises: list[int] = (5, 6), ent_tries: int = 200, walk_runs: int = 30,
             max_attempts: int = 200) -> tuple[list, dict]:
    """per_cell rendering sets (one item per rendering cell) and per_cell echo items per domain."""
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    for domain in (domains or DOMAINS):
        for echo in (False, True):
            made = tried = 0
            while made < per_cell:
                tried += 1
                if tried > max_attempts:
                    raise RuntimeError(f"A/H E7 {domain} {'echo' if echo else 'renderings'}: {made}/{per_cell} after "
                                       f"{max_attempts} attempts; stats {stats.to_json()}")
                bseed = base_seed(tier, seed, attempt)
                attempt += 1
                stats.attempts += 1
                rng = rng_for(bseed, f"AH-E7-{'X' if echo else ''}{domain}")
                base = draw_base(domain, rng, made, echo, list(sat_n), sat_echo_n, sat_alpha, col_n, col_m, ent_atoms,
                                 tuple(ent_premises), ent_tries)
                if base is None:
                    stats.reject(f"{domain}: no base from this seed")
                    continue
                set_items = [echo_set(domain, base, bseed, tier, walk_runs)] if echo else \
                    rendering_set(domain, base, rng, bseed, tier, walk_runs)
                problems = check_set(set_items) + [f"{it.cell} does not discriminate" for it in set_items if not A.discriminates(it)]
                if problems:
                    stats.reject(f"{domain}: {problems[0][:70]}")
                    continue
                items += set_items
                made += 1
                stats.accepted += 1
    return items, stats.to_json()


# --- set invariants -------------------------------------------------------------------------------------


def _instance(domain: str, task):
    return task.cnf if domain == "SAT" else task.graph if domain == "COL" else task.premises


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    domain = items[0].domain
    if items[0].params["rendering"] == "echo":
        if len(items) != 1:
            return [f"an echo set is one item, got {len(items)}"]
        it = items[0]
        task = load_task(it.instance)
        plain = _task_and_prompt(domain, _instance(domain, task))[1]
        if it.prompt != with_echo(plain, domain):
            errs.append("the echo prompt is not the plain prompt with the copy instruction")
        return errs
    by = {it.params["rendering"]: it for it in items}
    if sorted(by) != sorted(RENDERINGS) or len(items) != 4:
        return [f"renderings present: {sorted(by)}"]
    inst = {r: _instance(domain, load_task(by[r].instance)) for r in RENDERINGS}
    mapping, shuffle = by["R1"].params["renaming"], by["R2"].params["shuffle"]
    if by["R3"].params["renaming"] != mapping or by["R3"].params["shuffle"] != shuffle:
        errs.append("R3 does not record R1's renaming and R2's shuffle")
    if sorted(mapping) != sorted(mapping.values()):
        errs.append("the renaming is not a permutation of the instance's own names")
    want = {"R1": RENAME[domain](inst["R0"], mapping), "R2": SHUFFLE[domain](inst["R0"], shuffle)}
    want["R3"] = SHUFFLE[domain](want["R1"], shuffle)
    for r, w in want.items():
        if w != inst[r]:
            errs.append(f"{r} is not R0 {by[r].params['varied']}")
    if by["R2"].content_hash != by["R0"].content_hash or by["R3"].content_hash != by["R1"].content_hash:
        errs.append("shuffling changed the logical content")
    gts = {r: by[r].ground_truth for r in RENDERINGS}
    key = "answer" if domain == "ENT" else ("satisfiable" if domain == "SAT" else "colourable")
    if domain == "ENT":
        back = {v: k for k, v in mapping.items()}

        def unmap(ans):
            if isinstance(ans, str):
                return ans
            return sorted(F.render_lit(back[_atom_of(t, mapping)], not t.split(" is ")[1].startswith("not ")) for t in ans)
        answers = {r: (unmap(gts[r][key]) if r in ("R1", "R3") else gts[r][key]) for r in RENDERINGS}
    else:
        answers = {r: gts[r][key] for r in RENDERINGS}
    if len({repr(v) for v in answers.values()}) != 1:
        errs.append(f"the ground truth differs across renderings (mapped back): {answers}")
    toks = {tokens.count(by[r].prompt) for r in RENDERINGS}
    if len(toks) != 1:
        errs.append(f"proxy token counts differ across renderings: {sorted(toks)}")
    if len({by[r].prompt for r in RENDERINGS}) != 4:
        errs.append("two renderings have the same prompt")
    return errs


def _atom_of(text: str, mapping: dict[str, str]) -> str:
    """The atom ("subject:predicate") a rendered literal names."""
    for a in mapping:
        subject, predicate = a.split(":", 1)
        if text in (f"the {subject} is {predicate}", f"the {subject} is not {predicate}"):
            return a
    raise ValueError(f"no atom renders as {text!r}")
