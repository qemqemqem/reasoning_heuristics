"""B4/C4 E3 (anchored disjunction chains): library reproduction, ground truth against brute force,
the set invariants, determinism, and the two shared speedups the generator relies on (pruned
model enumeration, PyETR verdicts memoised up to renaming)."""

import itertools
import random
import re

import pytest

from libparse import library
from reasoning_heuristics.generators import b4_e3 as G
from reasoning_heuristics.generators.common import predict_all
from reasoning_heuristics.heuristics.etr import _one_pass_yn, view_text, yn_verdict
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.validate.checks import check_leakage, run_checks

# Library columns that are deterministic members computed the same way here (the rate members,
# PERCEPTION-NOISE / NOISY-EXACT / SAMPLE-3, were scratch implementations in the library).
SAME = ["FIRST", "MATCH-L", "MATCH-A", "ETR-default", "ETR-1p", "MM-S1", "MM-G", "MM-elim", "BICOND", "CW-MIN",
        "CW-COMP", "ONL(1)", "ONL(2)", "ONL(8)", "ONL(32)", "ONL(128)", "PRIMACY", "RECENCY", "AFFIRM", "ALWAYS-YES",
        "NONE", "UP-1", "C1-GREEDY", "EXACT"]


def _lib():
    return [r for r in library("B4_C4_restrict_online") if r["eval_id"] == "E3"]


def _names(prompt):
    """The devices in chain order, from the chain sentences ("...: the X lamp, the Y lamp.")."""
    links = dict(re.findall(r"is on: the (\w+) lamp, the (\w+) lamp\.", prompt))
    first = (set(links) - set(links.values())).pop()
    out = [first]
    while out[-1] in links:
        out.append(links[out[-1]])
    return out


@pytest.mark.parametrize("rec", _lib(), ids=lambda r: r["cell"])
def test_reproduces_library(rec):
    p = rec["params"]
    task, statements, question = G.build("lamp", "on", _names(rec["prompt"]), p["W"], p["O"], p["side"])
    from reasoning_heuristics.generators import b4_a_util as U
    assert U.render_prompt(statements, question, contradictory=True) == rec["prompt"]
    preds = predict_all(task, G.specs(p["m"], p["W"]))
    for name in SAME:
        lib = rec["predictions"].get(name)
        if name not in preds:  # PyETR is not listed on exclusive chains with m > 8 (the library's n/c cells)
            assert name.startswith("ETR") and p["W"] == "excl" and p["m"] > G.ETR_MAX_EXCL, (rec["cell"], name)
            continue
        if lib in (None, "n/a", "n/c"):
            continue
        assert preds[name]["answer"] == lib, (rec["cell"], name, preds[name]["answer"], lib)


def _brute_models(premises, atoms):
    return [dict(zip(atoms, bits)) for bits in itertools.product((True, False), repeat=len(atoms))
            if all(F.evaluate(p, dict(zip(atoms, bits))) for p in premises)]


@pytest.mark.parametrize("m", [3, 5, 8])
def test_ground_truth_against_brute_force(m):
    names = sorted(G.NAMES[:m + 1])
    for W in G.WIDTHS:
        for O in G.ORDERS:
            for side in G.SIDES:
                task = G.build("door", "open", names, W, O, side)[0]
                atoms = F.atoms_of(list(task.premises))
                ms = _brute_models(list(task.premises), atoms)
                assert len(ms) == 1 and F.evaluate(task.probe, ms[0])


def test_chain_width_is_fibonacci():
    fib = [0, 1]
    while len(fib) < 25:
        fib.append(fib[-1] + fib[-2])
    for m in (3, 5, 8, 12, 16):
        atoms = G.atoms_of_chain("lamp", "on", sorted(G.NAMES[:m + 1]))
        assert len(F.models([G.chain_premise(atoms, i, "incl") for i in range(m)])) == fib[m + 3]
        assert len(F.models([G.chain_premise(atoms, i, "excl") for i in range(m)])) == 2


def test_pruned_models_match_enumeration():
    """formula.models switches to a pruned depth-first search above 8 atoms; it must return the
    truth-table list exactly (same worlds, same order, same key order)."""
    rng = random.Random(7)
    atoms = [f"a{i}" for i in range(11)]

    def rand_formula(depth):
        if depth == 0 or rng.random() < 0.3:
            return F.lit(rng.choice(atoms), rng.random() < 0.5)
        op = rng.choice(["and", "or", "nand", "nor", "if", "iff"])
        if op in ("if", "iff"):
            return (op, rand_formula(depth - 1), rand_formula(depth - 1))
        return (op, tuple(rand_formula(depth - 1) for _ in range(rng.randint(2, 3))))

    for _ in range(60):
        prem = [rand_formula(3) for _ in range(rng.randint(1, 6))]
        got = F.models(prem, atoms)
        want = [w for w in F.worlds(atoms) if all(F.evaluate(p, w) for p in prem)]
        assert got == want and [list(w) for w in got] == [list(w) for w in want]


def test_etr_verdicts_do_not_depend_on_names():
    """yn_verdict memoises PyETR up to renaming; check it against PyETR run on the original names."""
    from pyetr import View
    from pyetr.inference import default_procedure_does_it_follow

    for m in (3, 5):
        for names in (sorted(G.NAMES[:m + 1]), sorted(G.NAMES[-(m + 1):])):
            for W in G.WIDTHS:
                for O in G.ORDERS:
                    task = G.build("lamp", "on", names, W, O, "far")[0]
                    texts = tuple(view_text(p, "R1") for p in task.premises)
                    probe = view_text(task.probe, "R1")
                    vs, t = [View.from_str(x) for x in texts], View.from_str(probe)
                    assert yn_verdict("default", texts, probe) == bool(default_procedure_does_it_follow(vs, t))
                    assert yn_verdict("1p", texts, probe) == bool(_one_pass_yn(vs, t))


def test_smoke_validates_and_splits_do_not_leak():
    items, stats = G.generate("smoke", 3, sizes=[3, 5])
    assert stats["accepted"] == 1 and len(items) == len(G.cells({"sizes": [3, 5]})) == 24
    report = run_checks(items, G.check_set)
    assert report["failures"] == []
    test, _ = G.generate("test", 3, per_cell=1, sizes=[3])
    assert check_leakage(items + test, lexicon_partitioned=True) == []
    assert {it.params["state"] for it in test} <= {"lit", "up", "raised", "open"}


def test_largest_chain_set_validates():
    items, _ = G.generate("smoke", 4, sizes=[16])
    assert run_checks(items, G.check_set)["failures"] == []
    by = {it.cell: it for it in items}
    assert by["m16·incl·late·far"].params["chain_models"] == 4181
    assert "ETR-default" not in by["m16·excl·late·far"].predictions
    assert by["m16·incl·late·far"].predictions["ONL(128)"]["answer"] == "NO"
    assert by["m16·incl·early·far"].predictions["ONL(1)"]["answer"] == "YES"
    assert by["m16·incl·late·near"].predictions["ONL(32)-rec"]["answer"] == "NO"
    assert by["m16·incl·late·near"].predictions["ONL(128)-rec"]["answer"] == "YES"
    assert by["m16·excl·late·near"].predictions["ONL(2)-rec"]["answer"] == "YES"


def test_deterministic():
    a, _ = G.generate("smoke", 5, sizes=[3])
    b, _ = G.generate("smoke", 5, sizes=[3])
    assert [it.to_json() for it in a] == [it.to_json() for it in b]
    assert all(load_task(it.instance).probe is not None for it in a)
