"""A/H E4: position and order counterbalancing (PRIMACY, RECENCY, LABEL-A, LENGTH-OPTION, ECHO).

Design (A/H §2.6 E4, §2.8 E4). Two parts.

MC (entailment, K = 4). One set = one premise set (3-4 premises over 5-7 atoms: one categorical,
the rest "either ... or", `ah_e1.random_premises`) and four options with fixed roles:

    correct  entailed, not equivalent to a premise;
    ETR      PyETR's own conclusion (default_inference_procedure), not entailed: the zoo's
             ETR-default member picks it;
    FIRST    not entailed, entailed under the first-disjunct restriction, not endorsed by PyETR
             (default_procedure_does_it_follow); the zoo's FIRST member picks it;
    cue      not entailed, endorsed by neither, mood = atm(P), and the strictly highest mean
             FREQ of the four: A2 FREQ and ATMOSPHERE both pick it.

Exactly one option is entailed and no two are equivalent (asserted). No member answers "X" (a
rewrite such as MATCH's that makes the premises inconsistent): X is not an MC answer, so such
premise sets are rejected (asserted in check_set). Readings: PyETR's
conclusion is used as an option when it is a literal, a conjunction of 2-3 literals, or a
disjunction of two literals / 2-literal conjunctions (about a quarter of premise sets; the
other roles are literals or 2-literal conjunctions / disjunctions). FIRST needs a consistent
first-disjunct restriction, so when the drawn disjunct order makes it inconsistent the
generator re-orders the disjuncts inside the premises (the same statements) to a uniformly
drawn order where it is consistent. Arms: in "split" sets the
correct option's mood differs from the atmosphere; in "swapped" sets the roles are swapped, so
the correct option is the cue-maximising one (the only mood match, strictly highest mean FREQ)
and the fourth option is a neutral distractor (not entailed, endorsed by neither, mood
mismatched). Cues and truth are thereby decorrelated across sets. Each set is shown in 4 cyclic
rotations x 2 label schemes (A-D top to bottom, and D-A, so position 1 carries "D"): 8 items,
cells MC/<arm>/r<rotation>/<AD|DA>. The base role order is shuffled per set, so which role
follows which also varies across sets. By default two options tie for the fewest words, so
LENGTH-SHORT alternates between two roles across the rotations and stays identified
(`require_short_tie`).

  Option letters. Member predictions, outcome classes and the ground truth's "answer" are display
  positions ("A" = the top option, the zoo's MC convention). Under the D-A scheme the model sees
  the top option labelled "D"; the answer format `ent_mc_json (labels top to bottom: DCBA)`
  tells the scorer (evals/scoring.py, `json_ent_mc`) to map the label the model gives back to
  its position. `ground_truth.label` and `params.labels_top_to_bottom` record the shown labels.

Premise order (entailment, yes / no). One set = a chain fact F = f; R1 = "either not-f, or g";
R2 = "either not-g, or c" (literal signs and disjunct order random per set), the conclusion C = c
(UP depth 2 beyond the fact), and 1-2 distractor "either ... or" premises on other atoms. The
distractors keep fixed interior slots; F, R1 and R2 fill the remaining slots in all 6 orders
(cells ORDER/<order>), so the first and last premises are always chain premises. Recorded: the
fact's position among the chain premises and Kendall's tau between the chain's surface order and
its proof order F -> R1 -> R2. The doc's gate "reject unless >= 3 zoo members differ across the
permutations" is read as: at least 3 listed members change their prediction across the 6 orders.
PRIMACY and RECENCY always do (C occurs only in R2), so every set also has an order-sensitive
process member (PyETR, C4 ONL or C1 GREEDY-MODEL). B1 PREMISE-SUBSET(last 2) is listed as the doc
asks; on these chains it never derives C (C needs all three chain premises).

Members. MC: exact; A2 PRIMACY / RECENCY as A/H §1.5 defines them on MC (POSITION: the option at
position 1 / 4; the zoo's PRIMACY / RECENCY follow B4/C4's overlap reading); LABEL-A; LENGTH-SHORT
/ -LONG; FREQ and ATMOSPHERE on MC; B4 ETR, FIRST and MATCH; H SAMPLE-8 (exact, from the models,
earliest option true in all 8 draws) and RANDOM-U (uniform over the 4 shown options); and the
satisficing member C4 SATISFICE (options checked in displayed order; the first that passes the
check is chosen). Its check is FIRST's yes/no verdict, which passes the correct and the FIRST
options, so it picks whichever of the two is shown first. (PyETR's verdict would be the closer
C4 reading, but re-parsing the premises for every option makes it ~0.5 s per item, twice with
validation; `SATISFICE` takes any yes/no member as its check.) Distractor plausibility (the pre-registered share of a yes/no zoo
panel endorsing each option) is in `params.plausibility`. Order: the A/H entailment list plus
ETR-1p, PREMISE-SUBSET(last 2), C4 ONL(k = 1, 2) and C1 GREEDY-MODEL.

Not built: ECHO (the doc defines it for the open format only; E4's items are MC and yes/no) and
the PriDe content permutation on a held-out 10% (an analysis on the runs, not items).

Lineage. The 8 renderings (6 orders) of a set share one content hash (option and premise order
are presentation); the r0/AD (F R1 R2) item is the base and the others derive from it.
"""

from __future__ import annotations

import functools
import itertools
import json
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import ah_common as A
from reasoning_heuristics.generators.ah_e1 import random_premises
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash, witness_channel
from reasoning_heuristics.heuristics.ah_a import mean_freq, option_text, option_words
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.entailment import atmosphere_of, mood_of
from reasoning_heuristics.heuristics.etr import _atom_names, view_text, view_to_formula, views
from reasoning_heuristics.heuristics.tasks import EntailmentTask, load_task
from reasoning_heuristics.lexicon import DEVICES
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "A/H", "E4"
LEXICON_PARTITIONED = False
PARTS = ("MC", "ORDER")
ARMS = ("split", "swapped")
SCHEMES = {"AD": "ABCD", "DA": "DCBA"}
ROLES = ("correct", "ETR", "FIRST", "cue")
ORDERS = ("FR1R2", "FR2R1", "R1FR2", "R1R2F", "R2FR1", "R2R1F")
PROOF = ("F", "R1", "R2")
MC_QUESTION = "Which one of the following conclusions necessarily follows from these facts?"
MC_INSTRUCTION = 'Think as carefully as you need. Then end your reply with your final answer as JSON on its own line: {"choice": "<letter>"}'
YN_PANEL = [("exact", "EXACT", {}), ("B4 FIRST", "FIRST", {}), ("B4 MATCH", "MATCH-A", {}),
            ("B4 ETR", "ETR-default", {"rendering": "R1"}), ("B1 UP-2", "UP-k", {"k": 2}), ("A2 FREQ", "FREQ", {"theta": 2}),
            ("A2 ATMOSPHERE", "ATMOSPHERE", {}), ("A2 PRIMACY", "PRIMACY", {}), ("A2 RECENCY", "RECENCY", {}),
            ("D case-split (b = 4)", "CASE-SPLIT", {"b": 4})]


def mc_format(labels: str) -> str:
    return f"ent_mc_json (labels top to bottom: {labels})"


def cells(params: dict[str, Any]) -> list[str]:
    out = []
    for part in params.get("parts", PARTS):
        if part == "MC":
            out += [f"MC/{arm}/r{r}/{s}" for arm in ARMS for r in range(4) for s in SCHEMES]
        else:
            out += [f"ORDER/{o}" for o in ORDERS]
    return out


# --- MC ----------------------------------------------------------------------------------------------


def mc_members(labels: str) -> list:
    return [
        ("exact", "EXACT", {}),
        ("A2 PRIMACY (position 1)", "POSITION", {"which": "first"}),
        ("A2 RECENCY (position 4)", "POSITION", {"which": "last"}),
        ("LABEL-A", "LABEL-A", {"labels": labels}),
        ("A2 LENGTH-SHORT", "LENGTH-OPTION", {"pick": "short"}),
        ("A2 LENGTH-LONG", "LENGTH-OPTION", {"pick": "long"}),
        ("A2 FREQ", "FREQ-OPTION", {}),
        ("A2 ATMOSPHERE", "ATMOSPHERE-OPTION", {}),
        ("B4 ETR", "ETR-default", {"rendering": "R1"}),
        ("B4 FIRST", "FIRST", {}),
        ("B4 MATCH", "MATCH-A", {}),
        ("H SAMPLE-8", "SAMPLE-m-MC", {"m": 8}),
        ("H RANDOM-U", "RANDOM-OPTION", {}),
        ("C4 SATISFICE (FIRST check)", "SATISFICE", {"check": "FIRST", "check_params": {}}),
    ]


def render_mc(task: EntailmentTask, labels: str) -> str:
    lines = ["Here are some facts about a machine.", ""]
    lines += [f"- {F.sentence(p)}" for p in task.premises]
    lines += ["", MC_QUESTION]
    lines += [f"{lab}. {option_text(o)}" for lab, o in zip(labels, task.options)]
    lines.append(MC_INSTRUCTION)
    return "\n".join(lines)


def _conj_of_lits(f, most: int) -> bool:
    return f[0] == "lit" or (f[0] == "and" and len(f[1]) <= most and all(g[0] == "lit" for g in f[1]))


def etr_option_shape(f) -> bool:
    """PyETR conclusions usable as an option: a literal, a conjunction of 2-3 literals, or a
    disjunction of two disjuncts that are literals or 2-literal conjunctions."""
    if f is None:
        return False
    if f[0] == "or":
        return len(f[1]) == 2 and all(_conj_of_lits(g, 2) for g in f[1])
    return _conj_of_lits(f, 3)


def _equivalent(a, b, atoms) -> bool:
    return all(F.evaluate(a, w) == F.evaluate(b, w) for w in F.worlds(atoms))


def candidate_formulas(atoms: list[str]) -> list:
    out = [F.lit(a, s) for a in atoms for s in (True, False)]
    for a, b in itertools.combinations(atoms, 2):
        for sa, sb in itertools.product((True, False), repeat=2):
            for op in ("and", "or"):
                out.append((op, (F.lit(a, sa), F.lit(b, sb))))
    return out


@functools.lru_cache(maxsize=4096)
def _parsed_view(text: str):
    """PyETR's parse of one view string (the parse dominates PyETR's cost; views are immutable)."""
    from pyetr import View

    return View.from_str(text)


class _MCSearch:
    """One premise set. Formulas are compared as truth-table bitmasks over the premises' atoms;
    PyETR's yes/no verdicts reuse the parsed premise views and are computed lazily."""

    def __init__(self, prem: tuple):
        self.prem = prem
        self.atoms = F.atoms_of(prem)
        self.worlds = list(F.worlds(self.atoms))
        self._mask: dict[str, int] = {}
        self.full = (1 << len(self.worlds)) - 1
        self.models = self._and(prem)
        self.first_models = self._and([p[1][0] if p[0] == "or" else p for p in prem])
        self.premise_masks = {self.mask(p) for p in prem}
        self.task0 = EntailmentTask(prem, None, "MC", ())
        self.atm = atmosphere_of(self.task0)
        self._views = None
        self._etr_yn: dict[str, bool] = {}

    def mask(self, f) -> int:
        key = repr(f)
        if key not in self._mask:
            op = f[0]
            if op == "lit":
                m = sum(1 << i for i, w in enumerate(self.worlds) if w[f[1]] == f[2])
            elif op == "and":
                m = self.full
                for g in f[1]:
                    m &= self.mask(g)
            elif op == "or":
                m = 0
                for g in f[1]:
                    m |= self.mask(g)
            else:
                m = sum(1 << i for i, w in enumerate(self.worlds) if F.evaluate(f, w))
            self._mask[key] = m
        return self._mask[key]

    def _and(self, fs) -> int:
        out = self.full
        for f in fs:
            out &= self.mask(f)
        return out

    def entailed(self, f) -> bool:
        return self.mask(f) & self.models == self.models

    def first_entailed(self, f) -> bool:
        return self.mask(f) & self.first_models == self.first_models

    def equivalent(self, a, b) -> bool:
        return self.mask(a) == self.mask(b)

    def is_premise(self, f) -> bool:
        return self.mask(f) in self.premise_masks

    def views(self):
        if self._views is None:
            self._views = [_parsed_view(view_text(p, "R1")) for p in self.prem]
        return self._views

    def etr_yes(self, f) -> bool:
        """ETR-default's yes/no verdict on f (default_procedure_does_it_follow, rendering R1)."""
        from pyetr.inference import default_procedure_does_it_follow

        key = repr(F.canonical(f))
        if key not in self._etr_yn:
            self._etr_yn[key] = bool(default_procedure_does_it_follow(self.views(), _parsed_view(view_text(f, "R1"))))
        return self._etr_yn[key]

    def etr_conclusion(self):
        from pyetr.inference import default_inference_procedure

        return view_to_formula(default_inference_procedure(self.views()), _atom_names(self.task0))


def _mc_tuple(rng, s: _MCSearch, arm: str, require_short_tie: bool, max_combos: int):
    """Choose (correct, ETR, FIRST, cue) for one arm, or None. The cheap role conditions are
    checked before PyETR's conclusion (about 30 ms) is computed."""
    if not s.models or not s.first_models:
        return None, "inconsistent premises or FIRST restriction"
    cands = candidate_formulas(s.atoms)
    order = [cands[i] for i in rng.permutation(len(cands))]
    want_match = arm == "swapped"
    correct = [f for f in order if s.entailed(f) and (mood_of(f) == s.atm) == want_match and not s.is_premise(f)]
    firsts = [f for f in order if not s.entailed(f) and s.first_entailed(f) and mood_of(f) != s.atm]
    fourth = [f for f in order if not s.entailed(f) and not s.first_entailed(f) and (mood_of(f) == s.atm) != want_match]
    if not correct or not firsts or not fourth:
        return None, f"no {'correct' if not correct else 'FIRST' if not firsts else 'fourth'} candidate"
    etr = s.etr_conclusion()
    if not etr_option_shape(etr):
        return None, "PyETR's conclusion is missing or too long for an option"
    if s.entailed(etr):
        return None, "PyETR's conclusion is entailed"
    if mood_of(etr) == s.atm:
        return None, "PyETR's conclusion matches the atmosphere"
    cue_role = "correct" if arm == "swapped" else "cue"
    tried = 0
    for c, f1, d in itertools.product(correct, firsts, fourth):
        tried += 1
        if tried > max_combos:
            break
        roles = {"correct": c, "ETR": etr, "FIRST": f1, "cue": d}
        opts = list(roles.values())
        if any(s.equivalent(a, b) for a, b in itertools.combinations(opts, 2)):
            continue
        freqs = {r: mean_freq(s.task0, f) for r, f in roles.items()}
        if any(freqs[cue_role] <= freqs[r] for r in roles if r != cue_role):
            continue
        if require_short_tie:
            words = sorted(option_words(f) for f in opts)
            if not words[0] == words[1] < words[2]:
                continue
        if s.etr_yes(f1) or s.etr_yes(d):
            continue
        task = EntailmentTask(s.prem, None, "MC", tuple(opts))
        if run("entailment", "FIRST", task).answer != "C":  # options in ROLES order: FIRST is the third
            continue
        if run("entailment", "ETR-default", task, {"rendering": "R1"}).answer != "B":
            continue
        return roles, None
    return None, "no role tuple meets the constraints"


def first_consistent_order(rng, prem: tuple) -> tuple | None:
    """The premises with their disjuncts reordered (the same statements) so that the first-disjunct
    restriction is consistent and FIRST can answer; a uniformly drawn such order, or None."""
    s = _MCSearch.__new__(_MCSearch)  # only the bitmask machinery
    s.atoms = F.atoms_of(prem)
    s.worlds = list(F.worlds(s.atoms))
    s.full = (1 << len(s.worlds)) - 1
    s._mask = {}
    choices = [list(itertools.permutations(p[1])) if p[0] == "or" else [None] for p in prem]
    ok = []
    for combo in itertools.product(*choices):
        cand = tuple(("or", ds) if ds is not None else p for p, ds in zip(prem, combo))
        if s._and([p[1][0] if p[0] == "or" else p for p in cand]):
            ok.append(cand)
    return ok[int(rng.integers(len(ok)))] if ok else None


def plausibility(prem: tuple, roles: dict) -> dict[str, float]:
    """The share of a fixed yes/no zoo panel (YN_PANEL) that endorses each option as the conclusion."""
    out = {}
    for r, f in roles.items():
        yn = EntailmentTask(prem, f, "YN")
        out[r] = round(sum(run("entailment", name, yn, p).answer == "YES" for _, name, p in YN_PANEL) / len(YN_PANEL), 3)
    return out


def _mc_set(rng, made: int, bseed: int, tier: str, atom_range: tuple[int, int], prem_range: tuple[int, int],
            require_short_tie: bool, max_combos: int):
    arm = ARMS[made % 2]
    devices = list(DEVICES)
    n_atoms = int(rng.integers(atom_range[0], atom_range[1] + 1))
    atoms = [f"{d}:{DEVICES[d]}" for d in (devices[i] for i in rng.choice(len(devices), size=n_atoms, replace=False))]
    prem = random_premises(rng, atoms, int(rng.integers(prem_range[0], prem_range[1] + 1)))
    if not F.models(list(prem), F.atoms_of(prem)):
        return None, "inconsistent premises"
    prem = first_consistent_order(rng, prem)
    if prem is None:
        return None, "no disjunct order makes the first-disjunct restriction consistent"
    s = _MCSearch(prem)
    roles, why = _mc_tuple(rng, s, arm, require_short_tie, max_combos)
    if roles is None:
        return None, why
    base_order = [ROLES[i] for i in rng.permutation(4)]
    plaus = plausibility(prem, roles)
    words = {r: option_words(f) for r, f in roles.items()}
    freqs = {r: round(mean_freq(s.task0, f), 3) for r, f in roles.items()}
    moods = {r: "/".join(mood_of(f)) for r, f in roles.items()}
    set_id = f"{set_hash(bseed, 'MC')}-{arm}"
    base_task = EntailmentTask(prem, None, "MC", tuple(roles[r] for r in base_order))
    base_hash = content_hash(base_task)
    items = []
    for r in range(4):
        order = base_order[r:] + base_order[:r]
        task = EntailmentTask(prem, None, "MC", tuple(roles[x] for x in order))
        for scheme, labels in SCHEMES.items():
            prompt = render_mc(task, labels)
            gt = truth(task)
            gt["label"] = labels[ord(gt["answer"]) - 65]
            params = {"part": "MC", "arm": arm, "rotation": r, "label_scheme": scheme, "labels_top_to_bottom": list(labels),
                      "option_order_top_to_bottom": order, "base_role_order": base_order,
                      "correct_position": order.index("correct") + 1, "option_words": words, "freq_score": freqs,
                      "mood": moods, "atmosphere": "/".join(s.atm), "cue_maximising_role": "correct" if arm == "swapped" else "cue",
                      "plausibility": plaus, "plausibility_panel": [lbl for lbl, _, _ in YN_PANEL],
                      "option_texts": {x: option_text(roles[x]) for x in ROLES}, "atoms": len(s.atoms), "premises": len(prem),
                      "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME}
            is_base = r == 0 and scheme == "AD"
            items.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"MC/{arm}/r{r}/{scheme}", domain="ENT",
                framing="machine facts, MC", prompt=prompt, answer_format=mc_format(labels), task=task, ground_truth=gt,
                specs=mc_members(labels), channel=witness_channel("entailment"), seed=bseed, tier=tier, generator=__name__,
                base_hash=base_hash, source_hash=None if is_base else base_hash, pair_id=set_id, params=params,
                notes="Identical premises and options in all 8 renderings; only option order and label scheme vary. "
                      "Answers are display positions (A = top option).",
                cell_note=f"Arm {arm}, rotation {r}, labels {labels} top to bottom."))
    return items, None


# --- premise order -----------------------------------------------------------------------------------


def _neg(l):
    return F.lit(l[1], not l[2])


def order_members() -> list:
    return A.ent_members(with_etr=True) + [
        ("B4 ETR-1p", "ETR-1p", {"rendering": "R1"}),
        ("B1 PREMISE-SUBSET(last 2)", "PREMISE-SUBSET", {"last": 2}),
        ("C4 ONL(k=1)", "ONL", {"k": 1}),
        ("C4 ONL(k=2)", "ONL", {"k": 2}),
        ("C1 GREEDY-MODEL", "GREEDY-MODEL", {}),
    ]


def kendall_tau(order: list[str]) -> float:
    """Kendall's tau between the chain premises' surface order and the proof order F, R1, R2."""
    pos = [order.index(x) for x in PROOF]
    pairs = list(itertools.combinations(range(3), 2))
    return round(sum(1 if pos[i] < pos[j] else -1 for i, j in pairs) / len(pairs), 3)


def _order_set(rng, made: int, bseed: int, tier: str, distractor_range: tuple[int, int], min_sensitive: int):
    devices = list(DEVICES)
    n_dis = int(rng.integers(distractor_range[0], distractor_range[1] + 1))
    chosen = [devices[i] for i in rng.choice(len(devices), size=3 + 2 * n_dis, replace=False)]
    atoms = [f"{d}:{DEVICES[d]}" for d in chosen]
    f, g, c = (F.lit(a, bool(rng.integers(2))) for a in atoms[:3])

    def disj2(x, y):
        return F.disj(x, y) if rng.integers(2) else F.disj(y, x)

    chain = {"F": f, "R1": disj2(_neg(f), g), "R2": disj2(_neg(g), c)}
    distractors = [disj2(F.lit(atoms[3 + 2 * i], bool(rng.integers(2))), F.lit(atoms[4 + 2 * i], bool(rng.integers(2))))
                   for i in range(n_dis)]
    total = 3 + n_dis
    interior = list(range(1, total - 1))
    dis_slots = sorted(int(x) for x in rng.choice(interior, size=n_dis, replace=False))
    chain_slots = [i for i in range(total) if i not in dis_slots]

    def layout(order_name: str) -> tuple[list[str], tuple]:
        seq = _split_order(order_name)
        slots: list[Any] = [None] * total
        labels: list[str] = [""] * total
        for k, i in enumerate(dis_slots):
            slots[i], labels[i] = distractors[k], f"D{k + 1}"
        for name, i in zip(seq, chain_slots):
            slots[i], labels[i] = chain[name], name
        return labels, tuple(slots)

    tasks = {o: EntailmentTask(layout(o)[1], c, "YN") for o in ORDERS}
    if not truth(tasks[ORDERS[0]])["follows"]:
        raise AssertionError("the chain conclusion must follow")
    specs = order_members()
    preds = {o: {lbl: _yn(run("entailment", name, tasks[o], p)) for lbl, name, p in specs} for o in ORDERS}
    varying = sorted(lbl for lbl, _, _ in specs if len({repr(preds[o][lbl]) for o in ORDERS}) > 1)
    if len(varying) < min_sensitive:
        return None, f"fewer than {min_sensitive} members vary across the orders"
    set_id = f"{set_hash(bseed, 'ORDER')}-ORDER"
    base_hash = content_hash(tasks[ORDERS[0]])
    items = []
    for o in ORDERS:
        labels, _ = layout(o)
        task = tasks[o]
        prompt = A.render_machine_facts(task)
        seq = _split_order(o)
        params = {"part": "ORDER", "order": seq, "premise_roles": labels, "distractor_slots": [i + 1 for i in dis_slots],
                  "fact_position": seq.index("F") + 1, "fact_premise_position": labels.index("F") + 1,
                  "kendall_tau_vs_proof_order": kendall_tau(seq), "chain": {k: F.render(v) for k, v in chain.items()},
                  "distractors": len(distractors), "propagation_steps_beyond_facts": 2,
                  "members_varying_across_orders": varying, "prompt_tokens": tokens.count(prompt),
                  "tokenizer_proxy": tokens.PROXY_NAME}
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=f"ORDER/{o}", domain="ENT", framing="machine facts",
            prompt=prompt, answer_format=A.ENT_YN_FORMAT, task=task, ground_truth=truth(task), specs=specs,
            channel=A.ENT_CHANNEL, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if o == ORDERS[0] else base_hash, pair_id=set_id, params=params,
            notes="The same premises in all 6 orders of the chain F -> R1 -> R2; distractors keep their slots.",
            cell_note=f"Chain order {' -> '.join(seq)}."))
    return items, None


def _split_order(name: str) -> list[str]:
    out, i = [], 0
    while i < len(name):
        if name[i] == "R":
            out.append(name[i:i + 2])
            i += 2
        else:
            out.append(name[i])
            i += 1
    return out


def _yn(pred) -> Any:
    return pred.answer if pred.answer is not None else {k: round(v, 9) for k, v in sorted(pred.distribution.items())}


def _signature(rec: dict) -> str:
    """A stored prediction's answer (or rounded distribution), for comparing it across orders."""
    dist = rec.get("distribution")
    return json.dumps(rec["answer"] if rec["answer"] is not None else {k: round(v, 9) for k, v in sorted(dist.items())})


# --- generation -------------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, parts: list[str] | None = None,
             mc_atoms: list[int] = (5, 7), mc_premises: list[int] = (3, 4), require_short_tie: bool = True,
             max_combos: int = 400, order_distractors: list[int] = (1, 2), min_order_sensitive: int = 3,
             max_attempts: int = 5000) -> tuple[list, dict]:
    """per_cell sets per MC arm (each fills its arm's 8 cells) and per_cell premise-order sets."""
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    for part in (parts or PARTS):
        target = 2 * per_cell if part == "MC" else per_cell
        made = tried = 0
        while made < target:
            tried += 1
            if tried > max_attempts:
                raise RuntimeError(f"A/H E4 {part}: {made}/{target} sets after {max_attempts} attempts; stats {stats.to_json()}")
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            rng = rng_for(bseed, f"AH-E4-{part}")
            if part == "MC":
                set_items, why = _mc_set(rng, made, bseed, tier, tuple(mc_atoms), tuple(mc_premises), require_short_tie, max_combos)
            else:
                set_items, why = _order_set(rng, made, bseed, tier, tuple(order_distractors), min_order_sensitive)
            if set_items is None:
                stats.reject(f"{part}: {why}")
                continue
            problems = check_set(set_items) + [f"{it.cell} does not discriminate" for it in set_items if not A.discriminates(it)]
            if problems:
                stats.reject(f"{part}: {problems[0][:70]}")
                continue
            items += set_items
            made += 1
            stats.accepted += 1
    return items, stats.to_json()


# --- set invariants ---------------------------------------------------------------------------------


def check_set(items: list) -> list[str]:
    part = items[0].params["part"]
    return _check_mc(items) if part == "MC" else _check_order(items)


def _check_mc(items: list) -> list[str]:
    errs: list[str] = []
    by = {(it.params["rotation"], it.params["label_scheme"]): it for it in items}
    if sorted(by) != sorted(itertools.product(range(4), SCHEMES)) or len(items) != 8:
        return [f"renderings present: {sorted(by)}"]
    arm = items[0].params["arm"]
    tasks = {k: load_task(it.instance) for k, it in by.items()}
    prem = tasks[(0, "AD")].premises
    roles_of = {}
    for k, it in by.items():
        t = tasks[k]
        if t.premises != prem:
            errs.append(f"{k}: premises differ across renderings")
        order = it.params["option_order_top_to_bottom"]
        base = it.params["base_role_order"]
        r = it.params["rotation"]
        if order != base[r:] + base[:r]:
            errs.append(f"{k}: option order is not rotation {r} of the base order")
        for role, o in zip(order, t.options):
            if roles_of.setdefault(role, o) != o:
                errs.append(f"{k}: the {role} option's text changes across renderings")
        labels = SCHEMES[it.params["label_scheme"]]
        if it.prompt != render_mc(t, labels) or it.answer_format != mc_format(labels):
            errs.append(f"{k}: prompt or answer format does not match the label scheme")
        if it.ground_truth["answer"] != chr(65 + order.index("correct")):
            errs.append(f"{k}: ground truth is not the correct role's position")
        if it.ground_truth["label"] != labels[order.index("correct")]:
            errs.append(f"{k}: ground-truth label is not the correct option's shown label")
    if errs:
        return errs
    atoms = F.atoms_of(list(prem) + list(roles_of.values()))
    ms = F.models(list(prem), atoms)
    entailed = [r for r, f in roles_of.items() if all(F.evaluate(f, w) for w in ms)]
    if entailed != ["correct"]:
        errs.append(f"entailed options {entailed}, expected only the correct one")
    for a, b in itertools.combinations(roles_of, 2):
        if _equivalent(roles_of[a], roles_of[b], atoms):
            errs.append(f"{a} and {b} are equivalent")
    atm = atmosphere_of(tasks[(0, "AD")])
    cue_role = "correct" if arm == "swapped" else "cue"
    matching = [r for r, f in roles_of.items() if mood_of(f) == atm]
    if matching != [cue_role]:
        errs.append(f"options matching the atmosphere: {matching}, expected only {cue_role}")
    freqs = {r: mean_freq(tasks[(0, "AD")], f) for r, f in roles_of.items()}
    if any(freqs[cue_role] <= v for r, v in freqs.items() if r != cue_role):
        errs.append("the cue-maximising option does not have the strictly highest mean FREQ")
    # Role predictions hold in every rendering; position and label members follow the layout.
    for k, it in by.items():
        order = it.params["option_order_top_to_bottom"]
        labels = SCHEMES[it.params["label_scheme"]]
        p = {lbl: rec["answer"] for lbl, rec in it.predictions.items()}
        # every prediction is an MC answer: a member whose rewritten premises are inconsistent answers "X" (the
        # zoo's contradictory state), which no option states and the MC answer space does not hold
        contradictory = sorted(lbl for lbl, a in p.items() if a == "X")
        if contradictory:
            errs.append(f"{k}: {', '.join(contradictory)} answer X (a contradictory state), not an MC option")
        want = {"exact": "correct", "B4 ETR": "ETR", "B4 FIRST": "FIRST", "A2 FREQ": cue_role, "A2 ATMOSPHERE": cue_role}
        for lbl, role in want.items():
            if p[lbl] != chr(65 + order.index(role)):
                errs.append(f"{k}: {lbl} does not pick the {role} option")
        if p["A2 PRIMACY (position 1)"] != "A" or p["A2 RECENCY (position 4)"] != "D":
            errs.append(f"{k}: position members wrong")
        if p["LABEL-A"] != chr(65 + labels.index("A")):
            errs.append(f"{k}: LABEL-A does not pick the option labelled A")
    if items[0].params.get("option_words") and sorted(items[0].params["option_words"].values())[0] == sorted(items[0].params["option_words"].values())[1]:
        shorts = {by[k].params["option_order_top_to_bottom"][ord(by[k].predictions["A2 LENGTH-SHORT"]["answer"]) - 65] for k in by}
        if len(shorts) != 2:
            errs.append(f"LENGTH-SHORT picks {sorted(shorts)} across rotations, expected the two tied roles")
    return errs


def _check_order(items: list) -> list[str]:
    errs: list[str] = []
    by = {"".join(it.params["order"]): it for it in items}
    if sorted(by) != sorted(ORDERS) or len(items) != 6:
        return [f"orders present: {sorted(by)}"]
    tasks = {o: load_task(it.instance) for o, it in by.items()}
    ref = tasks[ORDERS[0]]
    for o, it in by.items():
        t = tasks[o]
        if sorted(map(repr, t.premises)) != sorted(map(repr, ref.premises)) or t.probe != ref.probe:
            errs.append(f"{o}: premises or conclusion differ")
        roles = it.params["premise_roles"]
        if [r for r in roles if not r.startswith("D")] != _split_order(o):
            errs.append(f"{o}: chain order does not match the cell")
        if roles[0].startswith("D") or roles[-1].startswith("D"):
            errs.append(f"{o}: a distractor is first or last")
        for i, r in enumerate(roles):
            if r.startswith("D") and t.premises[i] != ref.premises[by[ORDERS[0]].params["premise_roles"].index(r)]:
                errs.append(f"{o}: distractor {r} moved")
        if not it.ground_truth["follows"]:
            errs.append(f"{o}: the conclusion does not follow")
        if it.params["kendall_tau_vs_proof_order"] != kendall_tau(_split_order(o)):
            errs.append(f"{o}: Kendall tau wrong")
    # The conclusion needs the whole chain: dropping any chain premise breaks it.
    roles = by[ORDERS[0]].params["premise_roles"]
    for name in PROOF:
        kept = [p for p, r in zip(ref.premises, roles) if r != name]
        if F.entails(kept, ref.probe):
            errs.append(f"the conclusion follows without {name}")
    varying = sorted(lbl for lbl in by[ORDERS[0]].predictions
                     if len({_signature(it.predictions[lbl]) for it in items}) > 1)
    if varying != by[ORDERS[0]].params["members_varying_across_orders"] or len(varying) < 3:
        errs.append(f"members varying across the orders: {varying} (recorded "
                    f"{by[ORDERS[0]].params['members_varying_across_orders']}, at least 3 needed)")
    prim = {o: it.predictions["A2 PRIMACY"]["answer"] for o, it in by.items()}
    rec = {o: it.predictions["A2 RECENCY"]["answer"] for o, it in by.items()}
    if any((prim[o] == "YES") != o.startswith("R2") for o in ORDERS) or any((rec[o] == "YES") != o.endswith("R2") for o in ORDERS):
        errs.append("PRIMACY / RECENCY do not track R2's position")
    return errs
