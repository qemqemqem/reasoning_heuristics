"""B1/G E1: the propagation-depth ladder (B1/G §2.6). Depth x cone shape x fan-out x N, with catch
siblings, in the three-way entailment format.

Cells (23 configurations x {det, catch} = 46 cells). Tier L (N = 112 premises):
- chain d in {2, 4, 8, 16, 24, 32}; ladder d in {2, 4, 8, 12, 16}; tree d in {2, 3, 4, 5};
- the fan-out block: chain d in {8, 16} x F in {0, 24} (every other cell has F = 12);
- Tier XL (N = 224): chain 8 and 16, ladder 8, tree 4.
Cell names: "<shape>-d<d>[-F<F>][-N224]·det" / "·catch".

One skeleton is one set: the determined item (the base; g = TRUE or FALSE, alternating across a
cell's skeletons) and its catch sibling (g = UNDETERMINED), one edit away (`source_hash` = the
determined item's content hash, a shared `pair_id`).

Construction (doc "Generator spec"):
1. The cone, with fresh atoms. chain(d): a fact a0 and links a(i-1) -> a(i), a(d) = q. ladder(d):
   facts x0, y0; levels i = 1..d-1 hold x(i), y(i), each by an AND-rule from x(i-1) and y(i-1); q by an
   AND-rule from x(d-1), y(d-1). tree(d): a complete binary AND-tree, 2^d leaf facts. A FALSE target
   ends "then not q".
2. Live distractors: F fan-out rules whose heads are fresh atoms derivable at depths 1..d (evenly
   spread), from a cone literal, a distractor fact or an earlier fan-out head one level down.
3. Dead distractors fill the quota: rules whose first antecedent is a "sink" (an atom that is never
   a fact nor the head of a live rule, so never derivable), with sink heads; q's second mention is a
   dead rule with a private sink ("if s then q" / "then not q", the cone head's polarity).
4. Negations: exactly 12 (24 at XL) negative literals per determined item: the FALSE head, then
   negated heads of fan-out leaves and negated facts on sinks. Dead rules keep positive heads:
   BICOND's reading of a negated dead head beside a positive one on the same sinks is contradictory,
   which would turn BICOND into an omission member on determined items.
Quota per item, as the doc's tier L: 36 facts, 40 one-antecedent rules, 36 AND-rules (x2 at XL).
Every clause is Horn (negations only in facts and consequents), so UP refutation decides entailment
for the nuisance members; the ground truth is SAT (MiniSat here, CaDiCaL in the validator).

Catches (single edit of the determined item, same premise order): chains alternate between a
reversed link (a random link with a positive head; BICOND commits TRUE) and a negated start fact
(BICOND commits FALSE); fan-in-2 shapes replace the second antecedent of a random cone AND-rule
with a fresh sink (DROP-CONJUNCT commits).

Rejection: inconsistent premises; UP conflict; q's UP depth != d; for a catch, g != U or the
designated B4 member does not commit; the pair more than 3 proxy tokens apart; premise order with
|tau_proof| > 0.2 (0.34 for cones of <= 4 premises, where 0.2 is unreachable) or mean cone position
more than 15% of N from the middle (resampled, up to 200 shuffles).

Not built / deferred (and why):
- The surface gate (a logistic classifier on 15 surface features, AUC <= 0.6) needs the full set
  and a classifier; the quotas, the fixed q-mention count and the tau / position constraints are
  enforced instead, and recorded per item.
- The bare-logic rendering (10% of skeletons) and the realistic themes: only the natural rendering.
- Token matching uses the repo's proxy tokenizer, not the three panel tokenizers.
- "RES-2 depth < d" rejection for fan-in-2 items: not applied (the RES-2,4 prediction is recorded on
  every item instead); AND-rules give width-3 resolvents, which RES-2 cannot shortcut.
- WP-t / BP-t: declared equal to UP-t on these items (§1.5), so not listed separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import b1_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import b1_a as M
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "B1/G", "E1"
LEXICON_PARTITIONED = False

CONFIGS: list[tuple[str, int, int, int]] = (
    [("chain", d, 12, 112) for d in (2, 4, 8, 16, 24, 32)]
    + [("ladder", d, 12, 112) for d in (2, 4, 8, 12, 16)]
    + [("tree", d, 12, 112) for d in (2, 3, 4, 5)]
    + [("chain", d, f, 112) for d in (8, 16) for f in (0, 24)]
    + [("chain", 8, 12, 224), ("chain", 16, 12, 224), ("ladder", 8, 12, 224), ("tree", 4, 12, 224)]
)
VERSIONS = ("det", "catch")
MAX_ATTEMPTS = 200
UP_KS = (2, 4, 8, 12, 16, 24)


def config_name(shape: str, d: int, f: int, n: int) -> str:
    return f"{shape}-d{d}" + (f"-F{f}" if f != 12 else "") + (f"-N{n}" if n != 112 else "")


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{config_name(*c)}·{v}" for c in CONFIGS for v in VERSIONS]


def quota(n: int) -> dict[str, int]:
    scale = n // 112
    if n % 112:
        raise ValueError("N must be a multiple of 112")
    return {"fact": 36 * scale, "rule": 40 * scale, "AND-rule": 36 * scale, "neg": 12 * scale}


def specs(n: int) -> list:
    out = [U.spec(f"UP-{k}", "UP-k/R", k=k) for k in UP_KS]
    out += [
        U.spec("UP-inf", "UP-k/R", k=None),
        U.spec("FC-inf (MP only)", "UP-k/R", k=None, R=["MP"]),
        U.spec("RES-2 (4 rounds)", "RES-w,k", w=2, k=4),
        U.spec("PS(SHORT,2)", "PREMISE-SUBSET/TFU", sel="SHORT", m=2),
        U.spec(f"PS(RECENT,{n // 2})", "PREMISE-SUBSET/TFU", sel="RECENT", j=n // 2),
        U.spec(f"PS(FIRST,{n // 2})", "PREMISE-SUBSET/TFU", sel="FIRST", j=n // 2),
        U.spec("UP-PASS-1", "UP-PASS-p", p=1),
        U.spec("BC-10", "BC-b", b=10),
        U.spec("BC-40", "BC-b", b=40),
        U.spec("FC-budget-8", "FC-budget-b", b=8),
        U.spec("FC-budget-32", "FC-budget-b", b=32),
        U.spec("BICONDITIONAL", "BICOND/TFU"),
        U.spec("DROP-CONJUNCT", "DROP-CONJUNCT"),
        U.spec("CLOSED-WORLD", "CLOSED-WORLD"),
        U.spec("SAMPLE-3", "SAMPLE-m/TFU", m=3),
    ]
    return out + U.NULLS


@dataclass
class Skeleton:
    premises: list  # in presentation order
    roles: list[str]  # per premise
    cone: list[int]  # premise indices of the cone (fact(s) and rules)
    cone_depth: dict[int, int]  # premise index -> depth of what it asserts
    q: str
    polarity: bool
    sinks: list[str]
    info: dict = field(default_factory=dict)


class _Builder:
    def __init__(self, rng: np.random.Generator, split: str, shape: str, d: int, f: int, n: int, polarity: bool):
        self.rng, self.shape, self.d, self.f, self.n, self.polarity = rng, shape, d, f, n, polarity
        self.pool = U.AtomPool(rng, split)
        self.prem: list = []
        self.roles: list[str] = []
        self.depth: dict[int, int] = {}
        self.q = ""
        self.quota = quota(n)
        self.left = dict(self.quota)

    def add(self, p, role: str, depth: int | None = None) -> int:
        t = M.surface_type(p)
        key = "fact" if t in ("fact", "negated-fact") else t
        self.left[key] -= 1
        self.left["neg"] -= U.negations([p])
        if self.left[key] < 0:
            raise _Reject(f"quota exceeded: {key}")
        self.prem.append(p)
        self.roles.append(role)
        if depth is not None:
            self.depth[len(self.prem) - 1] = depth
        return len(self.prem) - 1

    def cone(self) -> list[tuple[str, int]]:
        """Build the cone; return its derivable literals (atom, depth) below q, for fan-out roots."""
        d, lit = self.d, U.lit
        if self.shape == "chain":
            atoms = [self.pool.take() for _ in range(d + 1)]
            self.add(lit(atoms[0]), "cone", 0)
            for i in range(1, d + 1):
                self.add(U.rule([lit(atoms[i - 1])], lit(atoms[i], self.polarity if i == d else True)), "cone", i)
            self.q = atoms[d]
            return [(atoms[i], i) for i in range(d)]
        if self.shape == "ladder":
            xs = [self.pool.take() for _ in range(d)]
            ys = [self.pool.take() for _ in range(d)]
            self.add(lit(xs[0]), "cone", 0)
            self.add(lit(ys[0]), "cone", 0)
            for i in range(1, d):
                self.add(U.rule([lit(xs[i - 1]), lit(ys[i - 1])], lit(xs[i])), "cone", i)
                self.add(U.rule([lit(xs[i - 1]), lit(ys[i - 1])], lit(ys[i])), "cone", i)
            self.q = self.pool.take()
            self.add(U.rule([lit(xs[d - 1]), lit(ys[d - 1])], lit(self.q, self.polarity)), "cone", d)
            return [(a, i) for i in range(d) for a in (xs[i], ys[i])]
        if self.shape == "tree":
            levels = [[self.pool.take() for _ in range(2 ** (d - i))] for i in range(d)]  # level 0 = leaves
            for a in levels[0]:
                self.add(lit(a), "cone", 0)
            for i in range(1, d):
                for j, a in enumerate(levels[i]):
                    self.add(U.rule([lit(levels[i - 1][2 * j]), lit(levels[i - 1][2 * j + 1])], lit(a)), "cone", i)
            self.q = self.pool.take()
            self.add(U.rule([lit(levels[d - 1][0]), lit(levels[d - 1][1])], lit(self.q, self.polarity)), "cone", d)
            return [(a, i) for i in range(d) for a in levels[i]]
        raise ValueError(self.shape)

    def build(self) -> Skeleton:
        lit = U.lit
        roots = self.cone()
        cone_idx = list(range(len(self.prem)))
        # negations: negated facts on sinks and negated heads of fan-out leaves (never in dead rules:
        # BICOND's reading of "if s1 then not s2" next to "if s1 then s2" would be contradictory)
        n_neg = self.left["neg"] - (0 if self.polarity else 1)  # q's dead mention repeats a negated head
        fan_neg = min(self.f // 2, n_neg)
        neg_facts = n_neg - fan_neg
        if neg_facts > self.left["fact"]:
            fan_neg += neg_facts - self.left["fact"]
            neg_facts = self.left["fact"]
        if fan_neg > self.f:
            raise _Reject("negation quota cannot be placed")
        dfacts = [self.pool.take() for _ in range(self.left["fact"] - neg_facts)]
        for a in dfacts:
            self.add(lit(a), "fact")
        # fan-out: F derivable non-ancestor literals at depths spread over 1..d
        sources: dict[int, list[str]] = {0: list(dfacts[:6])}
        for a, dep in roots:
            sources.setdefault(dep, []).append(a)
        fan_depths = sorted(1 + (j * self.d) // self.f for j in range(self.f)) if self.f else []
        neg_slots = set(self.rng.choice(len(fan_depths), size=fan_neg, replace=False).tolist()) if fan_neg else set()
        for j, t in enumerate(fan_depths):
            head = self.pool.take()
            positive = j not in neg_slots
            ant = sources[t - 1][int(self.rng.integers(len(sources[t - 1])))]
            if self.left["rule"] > 0:
                p = U.rule([lit(ant)], lit(head, positive))
            else:
                other = [a for dep in range(t) for a in sources.get(dep, []) if a != ant]
                ant2 = other[int(self.rng.integers(len(other)))]
                p = U.rule([lit(ant), lit(ant2)], lit(head, positive))
            self.add(p, "fanout", t)
            if positive:
                sources.setdefault(t, []).append(head)
        # q's dead mention: a private sink, the cone head's polarity
        s_q = self.pool.take()
        if self.left["rule"] > 0:
            self.add(U.rule([lit(s_q)], lit(self.q, self.polarity)), "dead-q")
        else:
            s_q2 = self.pool.take()
            self.add(U.rule([lit(s_q), lit(s_q2)], lit(self.q, self.polarity)), "dead-q")
        # sinks, negated facts on sinks, dead rules (positive sink heads)
        n_dead = self.left["rule"] + self.left["AND-rule"]
        n_sinks = max(6, n_dead // 3, neg_facts)
        sinks = [self.pool.take() for _ in range(n_sinks)]
        for k in range(neg_facts):
            self.add(lit(sinks[k], False), "neg-fact")
        while self.left["rule"] > 0 or self.left["AND-rule"] > 0:
            s1, s2 = (sinks[int(i)] for i in self.rng.choice(n_sinks, size=2, replace=False))
            if self.left["rule"] > 0 and (self.left["AND-rule"] == 0 or self.rng.random() < 0.5):
                p = U.rule([lit(s1)], lit(s2))
            else:
                x = dfacts[int(self.rng.integers(len(dfacts)))] if dfacts and self.rng.random() < 0.5 else \
                    sinks[int(self.rng.integers(n_sinks))]
                if x in (s1, s2):
                    continue
                p = U.rule([lit(s1), lit(x)], lit(s2))
            self.add(p, "dead")
        if any(v != 0 for v in self.left.values()):
            raise _Reject(f"quota not met: {self.left}")
        return Skeleton(list(self.prem), list(self.roles), cone_idx, {i: self.depth[i] for i in cone_idx},
                        self.q, self.polarity, sinks)


class _Reject(Exception):
    pass


def order(sk: Skeleton, rng: np.random.Generator) -> tuple[Skeleton, float, float]:
    """A random presentation order with |tau_proof| and the mean cone position within bounds."""
    n = len(sk.premises)
    cone_n = len(sk.cone)
    tau_max = 0.2 if cone_n > 4 else 0.34
    for _ in range(200):
        perm = rng.permutation(n).tolist()
        pos = {old: new for new, old in enumerate(perm)}
        cone_pos = [pos[i] for i in sk.cone]
        tau = U.kendall_tau_b(cone_pos, [sk.cone_depth[i] for i in sk.cone])
        mean = (sum(cone_pos) / cone_n + 1) / n
        if abs(tau) <= tau_max and abs(mean - 0.5) <= 0.15:
            new_prem = [sk.premises[i] for i in perm]
            new_roles = [sk.roles[i] for i in perm]
            new_cone = sorted(pos[i] for i in sk.cone)
            new_depth = {pos[i]: sk.cone_depth[i] for i in sk.cone}
            return Skeleton(new_prem, new_roles, new_cone, new_depth, sk.q, sk.polarity, sk.sinks, sk.info), tau, mean
    raise _Reject("no presentation order meets the tau / position bounds")


def catch_of(sk: Skeleton, shape: str, kind: str, rng: np.random.Generator, pool_avoid: set[str]) -> tuple[list, dict]:
    """The catch sibling: one edit of the determined item, same order."""
    prem = list(sk.premises)
    if kind == "reversed":
        cands = [i for i in sk.cone if prem[i][0] == "if" and prem[i][2][2]]
        i = cands[int(rng.integers(len(cands)))]
        body, head = prem[i][1], prem[i][2]
        prem[i] = ("if", head, body)
        return prem, {"catch": "reversed-link", "edited_premise": i + 1, "link_depth": sk.cone_depth[i]}
    if kind == "negfact":
        i = next(i for i in sk.cone if prem[i][0] == "lit")
        prem[i] = ("lit", prem[i][1], False)
        return prem, {"catch": "negated-start-fact", "edited_premise": i + 1}
    if kind == "missing":
        cands = [i for i in sk.cone if prem[i][0] == "if" and prem[i][1][0] == "and"]
        i = cands[int(rng.integers(len(cands)))]
        a1, a2 = prem[i][1][1]
        colour, obj = U.atom_parts(a2[1])
        sink = next(U.atom(c, o) for c in U.COLOURS for o in U.OBJECTS if U.atom(c, o) not in pool_avoid
                    and c in sk.info["colours"])
        prem[i] = ("if", ("and", (a1, U.lit(sink))), prem[i][2])
        return prem, {"catch": "missing-antecedent", "edited_premise": i + 1, "rule_depth": sk.cone_depth[i],
                      "sink": sink}
    raise ValueError(kind)


DESIGNATED = {"reversed-link": "BICONDITIONAL", "negated-start-fact": "BICONDITIONAL", "missing-antecedent": "DROP-CONJUNCT"}


def generate(tier: str, seed: int, per_cell: int | None = None, configs: list | None = None) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    stats = GenStats()
    items = []
    attempt = 0
    channel = U.channel()
    for ci, (shape, d, f, n) in enumerate([tuple(c) for c in (configs or CONFIGS)]):
        cname = config_name(shape, d, f, n)
        accepted = 0
        cell_attempts = 0
        while accepted < per_cell:
            cell_attempts += 1
            if cell_attempts > MAX_ATTEMPTS:
                raise RuntimeError(f"{cname}: no skeleton accepted in {MAX_ATTEMPTS} attempts; rejections {stats.rejections}")
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            rng = rng_for(bseed, "B1G-E1")
            polarity = (accepted + ci) % 2 == 0  # balanced within a cell and across cells (smoke has one per cell)
            try:
                sk = _Builder(rng, split, shape, d, f, n, polarity).build()
                sk.info["colours"] = U.colours_for(split)
                sk, tau, mean = order(sk, rng)
                catch_kind = ("reversed" if (accepted + ci // 2) % 2 == 0 else "negfact") if shape == "chain" else "missing"
                used = {a for p in sk.premises for a in F.atoms(p)}
                catch_prem, catch_info = catch_of(sk, shape, catch_kind, rng, used)
                pair = _build_pair(sk, catch_prem, catch_info, cname, shape, d, f, n, tau, mean, bseed, tier, channel)
            except _Reject as exc:
                stats.reject(str(exc)[:60])
                continue
            problems = check_set(pair)
            if problems:
                stats.reject("set invariant: " + problems[0][:60])
                continue
            items += pair
            accepted += 1
            stats.accepted += 1
    return items, stats.to_json()


def _build_pair(sk: Skeleton, catch_prem: list, catch_info: dict, cname: str, shape: str, d: int, f: int, n: int,
                tau: float, mean: float, bseed: int, tier: str, channel) -> list:
    det_task = U.task_of(sk.premises, sk.q)
    catch_task = U.task_of(catch_prem, sk.q)
    g = M.exact3(det_task) if M.sat_answer(det_task.premises, M.query(det_task)) != "X" else None
    if g is None:
        raise _Reject("inconsistent premises")
    want = M.TRUE if sk.polarity else M.FALSE
    if g != want:
        raise _Reject(f"determined item has g = {g}")
    value, res = M.up_value(det_task, None)
    if res.depth.get(sk.q) != d:
        raise _Reject(f"UP depth {res.depth.get(sk.q)} != {d}")
    if M.sat_answer(catch_task.premises, M.query(catch_task)) != M.UND:
        raise _Reject("catch is not undetermined (or inconsistent)")
    designated = DESIGNATED[catch_info["catch"]]
    dprompt = U.render_prompt(det_task)
    cprompt = U.render_prompt(catch_task)
    if abs(tokens.count(dprompt) - tokens.count(cprompt)) > 3:
        raise _Reject("pair token delta > 3")
    base = content_hash(det_task)
    set_id = set_hash(bseed, cname)
    pair_id = sha({"skeleton": set_id, "cell": cname})
    common = {"shape": shape, "d": d, "F": f, "N": n, "polarity": "TRUE" if sk.polarity else "FALSE",
              "cone_size_s": sum(1 for i in sk.cone if sk.premises[i][0] != "lit"),
              "unfolding_u": {"chain": d, "ladder": 2 ** d - 1, "tree": 2 ** d - 1}[shape],
              "cone_facts": sum(1 for i in sk.cone if sk.premises[i][0] == "lit"),
              "cone_positions": [i + 1 for i in sk.cone], "tau_proof": round(tau, 4), "mean_cone_position": round(mean, 4),
              "quota": quota(n), "q_mentions": U.mention_count(sk.premises, sk.q)}
    out = []
    for version, task, prompt, extra in (("det", det_task, dprompt, {}), ("catch", catch_task, cprompt, catch_info)):
        gt = {"answer": M.exact3(task)}
        if version == "det":
            gt["q_up_depth"] = d
        params = {**common, "version": version, **extra, "designated_b4": designated if version == "catch" else None,
                  "negations": U.negations(task.premises), "types": U.type_counts(task.premises),
                  "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME}
        cell = f"{cname}·{version}"
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="entailment", framing="natural",
            prompt=prompt, answer_format=U.ANSWER_FORMAT, task=task, ground_truth=gt, specs=specs(n), channel=channel,
            seed=bseed, tier=tier, generator=__name__, base_hash=base, source_hash=None if version == "det" else base,
            pair_id=pair_id, params=params,
            notes=("Propagation-depth ladder: the cone needs exactly d parallel UP rounds. " +
                   ("Determined item (base)." if version == "det" else
                    f"Catch sibling ({extra['catch']}): one edit of the determined item; {designated} commits.")),
            roles={"UP-inf": "B1 target (fixpoint)", designated: "designated B4 commission on the catch"},
            cell_note=f"Cell {cell}: g = {gt['answer']}; UP-k answers correctly on determined items iff k >= d = {d}.",
        ))
    return out


def check_set(items: list) -> list[str]:
    errs = []
    by = {it.params["version"]: it for it in items}
    if set(by) != set(VERSIONS):
        return [f"set has versions {sorted(by)}"]
    det, catch = by["det"], by["catch"]
    d = det.params["d"]
    want = det.params["polarity"]
    if det.ground_truth["answer"] != want:
        errs.append(f"det: g = {det.ground_truth['answer']}, designed {want}")
    if catch.ground_truth["answer"] != M.UND:
        errs.append(f"catch: g = {catch.ground_truth['answer']}")
    dp = det.predictions
    if dp["UP-inf"]["trace_features"]["q_depth"] != d:
        errs.append(f"q's UP depth {dp['UP-inf']['trace_features']['q_depth']} != d = {d}")
    for k in UP_KS:
        expect = want if k >= d else M.UND
        if dp[f"UP-{k}"]["answer"] != expect:
            errs.append(f"UP-{k} answers {dp[f'UP-{k}']['answer']} on the determined item (expected {expect})")
    for it in (det, catch):
        if it.predictions["EXACT"]["answer"] != it.ground_truth["answer"]:
            errs.append(f"{it.cell}: EXACT differs from the ground truth")
        if it.params["q_mentions"] != 2:
            errs.append(f"{it.cell}: q mentioned {it.params['q_mentions']} times")
    designated = catch.params["designated_b4"]
    if catch.predictions[designated]["answer"] not in (M.TRUE, M.FALSE):
        errs.append(f"catch: the designated member {designated} does not commit")
    q = quota(det.params["N"])
    types = det.params["types"]
    counts = {"fact": types.get("fact", 0) + types.get("negated-fact", 0), "rule": types.get("rule", 0),
              "AND-rule": types.get("AND-rule", 0)}
    if counts != {k: q[k] for k in counts}:
        errs.append(f"type quota {counts} != {q}")
    if det.params["negations"] != q["neg"]:
        errs.append(f"negations {det.params['negations']} != {q['neg']}")
    if abs(det.params["negations"] - catch.params["negations"]) > 1:
        errs.append("the catch edit changes more than one negation")
    if abs(det.params["prompt_tokens"] - catch.params["prompt_tokens"]) > 3:
        errs.append("pair token delta > 3")
    if det.base_hash != det.content_hash or catch.source_hash != det.content_hash:
        errs.append("lineage: the catch is not derived from the determined item")
    return errs
