"""B1/G E1-E3 generators (tag b1-a): the three-way members against brute force, the library's
renderings and computed predictions, the scorer's three-way format, and the generated sets."""

import itertools
import json
from collections import Counter

import numpy as np
import pytest

from libparse import library
from reasoning_heuristics.evals import scoring
from reasoning_heuristics.generators import b1_a_util as U
from reasoning_heuristics.generators import b1_e1
from reasoning_heuristics.heuristics import b1_a as M
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.validate.checks import check_leakage, run_checks
from reasoning_heuristics.validate.independent import independent_truth

ATOMS = [U.atom(c, o) for c, o in zip(U.COLOURS, list(U.OBJECTS))][:7]


def _random_task(rng, n_atoms=5, n_prem=6, horn=False):
    atoms = ATOMS[:n_atoms]
    prem = []
    for _ in range(n_prem):
        kind = rng.integers(4)
        a, b, c = (atoms[i] for i in rng.choice(n_atoms, 3, replace=False))
        if kind == 0:
            prem.append(U.lit(a, bool(rng.integers(2))))
        elif kind == 1:
            prem.append(U.rule([U.lit(a)], U.lit(b, bool(rng.integers(2)))))
        elif kind == 2:
            prem.append(U.rule([U.lit(a), U.lit(b)], U.lit(c, bool(rng.integers(2)))))
        elif horn:
            prem.append(("nand", (U.lit(a), U.lit(b))))
        else:
            prem.append(U.disj(U.lit(a), U.lit(b)))
    return U.task_of(prem, atoms[int(rng.integers(n_atoms))])


def _truth_table(task):
    q = M.query(task)
    atoms = F.atoms_of(list(task.premises) + [task.probe])
    models = F.models(list(task.premises), atoms)
    if not models:
        return "X"
    vals = {w[q[0]] == q[1] for w in models}
    return M.TRUE if vals == {True} else M.FALSE if vals == {False} else M.UND


def _consistent_tasks(n, horn=False, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < n:
        t = _random_task(rng, horn=horn)
        if _truth_table(t) != "X":
            out.append(t)
    return out


# --- members against brute force -------------------------------------------------------------------


@pytest.mark.parametrize("task", _consistent_tasks(60), ids=lambda t: str(abs(hash(t)) % 10_000))
def test_exact_and_soundness_against_truth_table(task):
    g = _truth_table(task)
    assert M.exact3(task) == g
    assert independent_truth(task.to_json())["answer"] == g
    # B1 members are sound: a determinate answer is the truth
    for name, params in [("UP-k/R", {"k": None}), ("UP-k/R", {"k": 1}), ("UP-k/R", {"k": None, "R": ["MP"]}),
                         ("UP-PASS-p", {"p": 1}), ("UP-REFUTE-k", {"k": None}), ("RES-w,k", {"w": 2, "k": None}),
                         ("RES-w,k", {"w": 3, "k": 2}), ("PREMISE-SUBSET/TFU", {"sel": "SHORT", "m": 2}),
                         ("BC-b", {"b": 20}), ("FC-budget-b", {"b": 3}), ("DPLL-b", {"b": 2})]:
        ans = run("entailment", name, task, params).answer
        assert ans in (M.UND, g), (name, params, ans, g)
    # DPLL to full depth is exact
    assert run("entailment", "DPLL-b", task, {"b": 8}).answer == g


def _p_brute(task):
    q = M.query(task)
    atoms = F.atoms_of(list(task.premises) + [task.probe])
    models = F.models(list(task.premises), atoms)
    return sum(w[q[0]] == q[1] for w in models) / len(models)


@pytest.mark.parametrize("task", _consistent_tasks(40, seed=1), ids=lambda t: str(abs(hash(t)) % 10_000))
def test_p_true_against_enumeration(task):
    assert M.p_true(task.premises, M.query(task)) == pytest.approx(_p_brute(task))


@pytest.mark.parametrize("task", _consistent_tasks(25, seed=2), ids=lambda t: str(abs(hash(t)) % 10_000))
@pytest.mark.parametrize("facts", [False, True])
def test_keep_probability_against_enumeration(task, facts):
    g = M.exact3(task)
    if g == M.UND:
        return
    q = M.query(task)
    lit = q if g == M.TRUE else M.neg(q)
    eps = 0.1
    prem = task.premises
    drop = [i for i, p in enumerate(prem) if facts or p[0] != "lit"]
    total = 0.0
    for kept in itertools.product((True, False), repeat=len(drop)):
        keep = {i for i, k in zip(drop, kept) if k} | {i for i in range(len(prem)) if i not in drop}
        sub = U.task_of([prem[i] for i in sorted(keep)], q[0])
        if _truth_table(sub) == g:
            total += np.prod([(1 - eps) if k else eps for k in kept])
    assert M.keep_probability(prem, lit, eps, facts)[0] == pytest.approx(total)


@pytest.mark.parametrize("m", [1, 2, 3, 4])
def test_complete_clause_gadget_has_b_star_m_minus_1(m):
    h = ATOMS[0]
    ys = ATOMS[1:1 + m]
    prem = [U.clause_premise([(h, True)] + [(y, bool(s)) for y, s in zip(ys, signs)])
            for signs in itertools.product((True, False), repeat=m)]
    task = U.task_of(prem, h)
    assert M.exact3(task) == M.TRUE
    assert M.dpll_depths(task.premises, M.query(task), 6)[0] == m - 1
    assert run("entailment", "DPLL-b", task, {"b": m - 1}).answer == M.TRUE
    if m >= 2:
        assert run("entailment", "DPLL-b", task, {"b": m - 2}).answer == M.UND
        assert run("entailment", "UP-k/R", task, {"k": None}).answer == M.UND


def test_up_rounds_on_a_chain_and_refutation():
    a = ATOMS
    chain = [U.lit(a[0])] + [U.rule([U.lit(a[i])], U.lit(a[i + 1])) for i in range(4)]
    t = U.task_of(chain[::-1], a[4])
    assert [run("entailment", "UP-k/R", t, {"k": k}).answer for k in (3, 4)] == [M.UND, M.TRUE]
    # reversed presentation: one Gauss-Seidel pass per link (facts known first)
    assert [run("entailment", "UP-PASS-p", t, {"p": p}).answer for p in (3, 4)] == [M.UND, M.TRUE]
    assert run("entailment", "UP-PASS-p", U.task_of(chain, a[4]), {"p": 1}).answer == M.TRUE
    # 2-way dilemma: reductio (b* = 0) and RES-2, but not forward UP or FC
    dil = [U.disj(U.lit(a[0]), U.lit(a[1])), U.rule([U.lit(a[0])], U.lit(a[2])), U.rule([U.lit(a[1])], U.lit(a[2]))]
    t = U.task_of(dil, a[2])
    assert run("entailment", "UP-k/R", t, {"k": None}).answer == M.UND
    assert run("entailment", "UP-REFUTE-k", t, {"k": 1}).answer == M.UND
    assert run("entailment", "UP-REFUTE-k", t, {"k": 2}).answer == M.TRUE
    assert run("entailment", "RES-w,k", t, {"w": 2, "k": None}).answer == M.TRUE
    assert run("entailment", "RES-w,k", t, {"w": 1, "k": None}).answer == M.UND
    assert run("entailment", "CLOSED-WORLD", t, {}).answer == M.FALSE


# --- the question library --------------------------------------------------------------------------

LIB_MEMBERS = {"UP-2": ("UP-k/R", {"k": 2}), "UP-4": ("UP-k/R", {"k": 4}), "UP-inf": ("UP-k/R", {"k": None}),
               "FC-inf (MP only)": ("UP-k/R", {"k": None, "R": ["MP"]}),
               "RES-2 (3 rounds)": ("RES-w,k", {"w": 2, "k": 3}), "UP-PASS-1": ("UP-PASS-p", {"p": 1}),
               "UP-REFUTE-inf": ("UP-REFUTE-k", {"k": None}), "PS(SHORT,2)": ("PREMISE-SUBSET/TFU", {"sel": "SHORT", "m": 2}),
               "PS(TYPE:disjunction)": ("PREMISE-SUBSET/TFU", {"sel": "TYPE", "T": "disjunction"}),
               "BC-10": ("BC-b", {"b": 10}), "BICONDITIONAL": ("BICOND/TFU", {}), "DROP-CONJUNCT": ("DROP-CONJUNCT", {}),
               "CLOSED-WORLD": ("CLOSED-WORLD", {}), "FIRST": ("FIRST/TFU", {}), "FREQ": ("FREQ/TFU", {"theta": 1}),
               "NONE": ("NONE/TFU", {}), "EXACT": ("EXACT/TFU", {}), "FC-budget-8": ("FC-budget-b", {"b": 8}),
               "ETR (PyETR)": ("ETR/TFU", {})}
# Documented readings (module docstrings): the zoo's FIRST rewrites every disjunction, the library's only
# binary ones; the zoo's ETR view of "not all of" differs from the library's.
LIB_EXCEPTIONS = {("E2-d", "FIRST"), ("E2-d", "ETR (PyETR)")}


def _lib_items():
    return [r for r in library("B1_G_relax_decompose") if r["eval_id"] in ("E1", "E2", "E3") and "bare" not in r["cell"]]


@pytest.mark.parametrize("rec", _lib_items(), ids=lambda r: r["item_id"])
def test_library_renderings_and_predictions(rec):
    prem, probe, query_first = U.parse_prompt(rec["prompt"])
    task = U.task_of(prem, probe[1])
    assert U.render_prompt(task, query_first=query_first) == rec["prompt"]
    assert independent_truth(task.to_json())["answer"] == rec["ground_truth"] == M.exact3(task)
    for label, lib in rec["predictions"].items():
        if (rec["item_id"], label) in LIB_EXCEPTIONS:
            continue
        if label.startswith(("PS(RECENT", "PS(FIRST")):
            sel, j = label[3:-1].split(",")
            name, params = "PREMISE-SUBSET/TFU", {"sel": sel, "j": int(j)}
        elif label in LIB_MEMBERS:
            name, params = LIB_MEMBERS[label]
        else:
            continue
        assert run("entailment", name, task, params).answer == lib.split(" ")[0], label


# --- the scorer's three-way format ------------------------------------------------------------------------


def _scored(text, gt="TRUE"):
    task = U.task_of([U.lit(ATOMS[0])], ATOMS[0])
    item = {"item_id": "x", "answer_format": U.ANSWER_FORMAT, "instance": task.to_json(), "ground_truth": {"answer": gt},
            "predictions": {}, "extra": {"outcome_classes": {"answer = TRUE": "TRUE", "answer = FALSE": "FALSE",
                                                             "answer = UNDETERMINED": "UNDETERMINED", "answer = other": "_other"},
                                         "channel": "answer", "channel_spec": U.channel().to_json()},
            "content_hash": "c", "presentation_hash": "p", "base_hash": "c", "set_id": "s", "vertical": "B1/G",
            "eval_id": "E1", "cell": "x", "domain": "entailment"}
    return scoring.score_response(item, scoring.ResponseView(text, None, "stop"))


@pytest.mark.parametrize("text,cat,ans", [
    ("Reasoning...\nANSWER: TRUE", "ok", "TRUE"),
    ("so it follows.\n**ANSWER: FALSE**", "ok", "FALSE"),
    ("cannot be settled\nANSWER: UNDETERMINED", "ok", "UNDETERMINED"),
    ("undetermined", "ok", "UNDETERMINED"),
    ("ANSWER: unknown", "ok", "UNDETERMINED"),  # scorer-1.11.0: an open phrase is the third answer
    ("ANSWER: too complex", "declared_impossible", None),
    ("ANSWER: maybe", "parse_fail", None),
])
def test_scorer_three_way(text, cat, ans):
    rec = _scored(text)
    assert rec["category"] == cat
    assert rec["parsed"] == ans
    if ans is not None:
        assert rec["outcome_class"] == f"answer = {ans}"
        assert rec["correct"] is (ans == "TRUE")


# --- E1 -----------------------------------------------------------------------------------------------------


def test_e1_smoke_validates_and_is_deterministic():
    items, stats = b1_e1.generate("smoke", 3)
    assert stats["accepted"] == len(b1_e1.CONFIGS) and len(items) == len(b1_e1.cells({}))
    assert {it.cell for it in items} == set(b1_e1.cells({}))
    report = run_checks(items, b1_e1.check_set)
    assert report["failures"] == []
    again, _ = b1_e1.generate("smoke", 3)
    assert [json.dumps(i.to_json(), sort_keys=True) for i in items] == [json.dumps(i.to_json(), sort_keys=True) for i in again]
    test, _ = b1_e1.generate("test", 3, per_cell=1, configs=b1_e1.CONFIGS[:4])
    assert check_leakage(items + test) == []


def test_e1_depth_is_d_by_independent_forward_chaining():
    items, _ = b1_e1.generate("smoke", 5, configs=[("chain", 4, 12, 112), ("ladder", 4, 12, 112), ("tree", 3, 12, 112)])
    for it in items:
        if it.params["version"] != "det":
            continue
        prem = [F.from_json(p) for p in it.instance["premises"]]
        known = {(p[1], p[2]) for p in prem if p[0] == "lit"}
        q = it.instance["probe"][1]
        rounds = 0
        while not any(a == q for a, _ in known):
            new = set()
            for p in prem:
                if p[0] == "if":
                    body = [p[1]] if p[1][0] == "lit" else list(p[1][1])
                    if all((b[1], b[2]) in known for b in body):
                        new.add((p[2][1], p[2][2]))
            assert new - known, "forward chaining stalled"
            known |= new
            rounds += 1
        assert rounds == it.params["d"]


def test_e1_split_colours_are_disjoint():
    dev, _ = b1_e1.generate("smoke", 2, configs=b1_e1.CONFIGS[:2])
    test, _ = b1_e1.generate("test", 2, per_cell=1, configs=b1_e1.CONFIGS[:2])
    words = lambda its: {U.atom_parts(a)[0] for it in its for a in F.atoms_of([F.from_json(p) for p in it.instance["premises"]])}
    assert words(dev) <= set(U.colours_for("dev")) and words(test) <= set(U.colours_for("test"))


# --- E2 -----------------------------------------------------------------------------------------------------

from reasoning_heuristics.generators import b1_e2  # noqa: E402


def test_e2_smoke_validates_and_is_deterministic():
    items, stats = b1_e2.generate("smoke", 3)
    assert {it.cell for it in items} == set(b1_e2.cells({}))
    assert run_checks(items, b1_e2.check_set)["failures"] == []
    again, _ = b1_e2.generate("smoke", 3)
    assert [json.dumps(i.to_json(), sort_keys=True) for i in items] == [json.dumps(i.to_json(), sort_keys=True) for i in again]
    test, _ = b1_e2.generate("test", 3, per_cell=1, units=["T1", "T4", "T5-p75"])
    assert check_leakage(items + test, lexicon_partitioned=True) == []


def _brute_bstar(task, max_b=4):
    """b* by brute force over DPLL trees on the whole formula (no component decomposition)."""
    idx, cnf = M._cnf(task.premises)
    q = M.query(task)
    v = idx[q[0]] if q[1] else -idx[q[0]]

    def refutable(cls, t):
        cls, _ = M.simplify(cls, []) if cls is not None else (None, None)
        if cls is None:
            return True
        if t == 0:
            return False
        return any(refutable(M.simplify(cls, [x])[0], t - 1) and refutable(M.simplify(cls, [-x])[0], t - 1)
                   for x in sorted(M.variables(cls)))

    base = M.simplify(frozenset(frozenset(c) for c in cnf), [-v])[0]
    return next((b for b in range(max_b + 1) if refutable(base, b)), None)


def test_e2_t2_b_star_by_brute_force():
    items, _ = b1_e2.generate("smoke", 4, units=["T2-b0", "T2-b1", "T2-b2"])
    for it in items:
        if it.cell.endswith("·x"):
            assert _brute_bstar(U.task_of([F.from_json(p) for p in it.instance["premises"]], it.instance["probe"][1])) \
                == it.params["b_star"] == int(it.params["unit"][-1])


def test_e2_t5_probabilities_by_enumeration():
    items, _ = b1_e2.generate("smoke", 4, units=["T5-p50", "T5-p75", "T5-p90", "T5-p97"])
    for it in items:
        task = U.task_of([F.from_json(p) for p in it.instance["premises"]], it.instance["probe"][1])
        assert _p_brute(task) == pytest.approx(it.params["P_q"])
        if it.cell.endswith("·x"):
            assert it.params["P_q"] == pytest.approx(b1_e2.P_BINS[it.params["p_bin"]])


# --- E3 -----------------------------------------------------------------------------------------------------

from reasoning_heuristics.generators import b1_e3  # noqa: E402


def test_e3_smoke_and_dev_validate_and_are_deterministic():
    items, stats = b1_e3.generate("smoke", 3)
    assert {it.cell for it in items} == set(b1_e3.cells({}))
    assert run_checks(items, b1_e3.check_set)["failures"] == []
    again, _ = b1_e3.generate("smoke", 3)
    assert [json.dumps(i.to_json(), sort_keys=True) for i in items] == [json.dumps(i.to_json(), sort_keys=True) for i in again]
    dev, _ = b1_e3.generate("dev", 3, per_cell=2)
    assert run_checks(dev, b1_e3.check_set)["failures"] == []
    test, _ = b1_e3.generate("test", 3, per_cell=1)
    assert check_leakage(items + dev + test) == []


def test_e3_overlap_strings_are_permuted_not_new():
    items, _ = b1_e3.generate("smoke", 5, units=["O"])
    by = {it.cell: it for it in items}
    atoms = lambda c: set(F.atoms_of([F.from_json(p) for p in by[c].instance["premises"]]))
    assert atoms("O·cond·hi") == atoms("O·cond·lo") == atoms("O·disj·hi") == atoms("O·disj·lo")
    q = by["O·cond·hi"].instance["probe"][1]
    # outside the chain, nothing shares a content word with the query
    lemmas_q = M.lemmas(q)
    hi = [F.from_json(p) for p in by["O·cond·hi"].instance["premises"]]
    overlapping = [p for p in hi if M.overlap_score(p, q) > 0]
    assert len(overlapping) == 8 + 1 + 1  # the fact and 8 links, and q's dead mention
    assert all(lemmas_q & M.lemmas(a) for p in overlapping for a in F.atoms(p) if p[0] == "lit")


def test_e3_position_cells_keep_every_other_slot():
    items, _ = b1_e3.generate("smoke", 6, units=["P-d4"])
    by = {it.cell: it for it in items}
    slots = {c: [json.dumps(p) for p in by[c].instance["premises"]] for c in by if "catch" not in c}
    swap = set(by["P-d4·late·fwd"].params["cone_positions"]) | set(by["P-d4·early·fwd"].params["cone_positions"])
    for i in range(b1_e3.N):
        if i + 1 not in swap:
            assert len({s[i] for s in slots.values()}) == 1


def test_e3_polarity_alternates_and_balances_the_answers():
    """Determined items are TRUE or FALSE by skeleton (alternating within and across sub-designs), with one
    UNDETERMINED catch each, so no constant answer scores well (all-TRUE scored 78% before)."""
    items, _ = b1_e3.generate("dev", 3)
    assert run_checks(items, b1_e3.check_set)["failures"] == []
    answers = Counter(it.ground_truth["answer"] for it in items)
    assert answers == {"TRUE": 36, "FALSE": 34, "UNDETERMINED": 20}
    assert max(answers.values()) / len(items) <= 0.4
    sets: dict[str, list] = {}
    for it in items:
        sets.setdefault(it.set_id, []).append(it)
    for ui, unit in enumerate(b1_e3.UNITS):
        pols = [s[0].params["polarity"] for s in sets.values() if s[0].params["unit"] == unit]
        assert pols == ["TRUE" if (i + ui) % 2 == 0 else "FALSE" for i in range(5)], (unit, pols)
    for s in sets.values():
        pol = s[0].params["polarity"]
        for it in s:
            prem = [F.from_json(p) for p in it.instance["premises"]]
            q = it.instance["probe"][1]
            heads = [p[2] for p in prem if p[0] == "if" and p[2][0] == "lit" and p[2][1] == q]
            assert len(heads) == 2 and all(h[2] == (pol == "TRUE") for h in heads)  # q's two mentions carry the polarity
            if "catch" in it.params:
                assert it.ground_truth["answer"] == "UNDETERMINED" and it.predictions["BICONDITIONAL"]["answer"] == pol
            else:
                assert it.ground_truth["answer"] == pol == it.predictions["EXACT"]["answer"]


def test_generation_does_not_depend_on_the_hash_seed():
    import os
    import subprocess
    import sys

    code = ("import json, hashlib\n"
            "from reasoning_heuristics.generators import b1_e1, b1_e2\n"
            "a, _ = b1_e1.generate('smoke', 1, configs=[('chain', 8, 12, 112), ('ladder', 4, 12, 112)])\n"
            "b, _ = b1_e2.generate('smoke', 1, units=['T2-b0', 'T2-b2', 'T3'])\n"
            "print(hashlib.sha256(json.dumps([i.to_json() for i in a + b], sort_keys=True).encode()).hexdigest())\n")
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": seed}).stdout for seed in ("1", "2")}
    assert len(outs) == 1
