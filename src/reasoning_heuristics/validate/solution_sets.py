"""Recompute every stored solution set from scratch and compare it with the item.

    python -m reasoning_heuristics.validate.solution_sets                  # data/items/{smoke,dev,pc20,pc40}, test/ if present
    python -m reasoning_heuristics.validate.solution_sets FILE [FILE ...]  # given item files (.jsonl or .jsonl.gz)
    python -m reasoning_heuristics.validate.solution_sets --jobs 8         # items checked in parallel

An item's scoring channel (`extra.channel_spec`) stores, for each set-valued member, a membership
rule, the set's size (and its one element when the size is 1), the overlaps of pairs of sets, and,
on a channel other than the answer itself, how many elements fall in each outcome class. The
likelihood table and the scorer's unlisted-solution classes (`_in:...`) are built from these
numbers, so a wrong one mislabels responses, or stops the scorer when an unlisted answer lies in
sets that the item has no class for. This module recomputes them without the generator's code:

- Answer channel: each set is enumerated. Candidates come from this module's own search over the
  instance as `validate.independent` reads it: partitions into at most k classes with no edge of
  the rule's graph (or of its extra edges) inside a class; complete assignments that satisfy the
  rule's clauses, its extra clauses and the fixed values; every subset of the knapsack items. The
  search prunes only on conditions the rule also rejects, and a candidate is in the set when the
  scorer's membership rule (`SetSpec.contains`) accepts it. For subsets, the rule's verdict on
  every subset must also match the brute-force optima (`validate.independent._optimal_subsets`).
  Compared: every size, every unique solution, every declared overlap, and the unlisted-solution
  classes. Those are the combinations of sets that hold an answer no member lists, and they must
  be exactly the item's `_in:` classes, spelled as the scorer spells them (`common.region_key`).
- Target-bit channel (C E3, C E6): partitions into at most k classes are counted by variable
  elimination (`validate.independent_c`): in all, with the target joined to the reference vertex
  by an edge ("different"), and with the two merged ("same"). Compared with the set's size and
  class counts.
- Uniform fills (RANDOM) are not solution sets: their k and n are compared with the instance.

A set whose stored size exceeds `--max-enumerate` is counted instead (partitions by variable
elimination, models by `validate.independent._count_models`; a colouring with fixed colours is
always enumerated). When it is the item's only set, its unlisted-solution class is checked from
the count; otherwise the classes are not recomputed. Anything this module cannot recompute is
listed as unchecked, never passed silently. Exit status 1 if any item disagrees.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from typing import Any, Iterator

from reasoning_heuristics.generators.common import REGION, Channel, SetSpec, item_channel, region_key
from reasoning_heuristics.heuristics.answers import assignment_key, colouring_key
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.validate import independent as I
from reasoning_heuristics.validate.independent_c import count_partitions_at_most

ROOT = Path(__file__).resolve().parents[3]
ITEMS = ROOT / "data" / "items"
COMMITTED = ("smoke", "dev", "pc20", "pc40")
MAX_ENUMERATE = 50_000

Edges = set[frozenset[str]]


# --- candidates, searched from the raw instance -----------------------------------------------------


def _search_order(vertices: list[str], nb: dict[str, set[str]]) -> list[str]:
    """Next, always the vertex with the most neighbours already placed (then the highest degree)."""
    order: list[str] = []
    placed: set[str] = set()
    left = set(vertices)
    while left:
        v = max(sorted(left), key=lambda x: (len(nb[x] & placed), len(nb[x])))
        order.append(v)
        placed.add(v)
        left.discard(v)
    return order


def partitions(vertices: list[str], edges: Edges, k: int) -> Iterator[str]:
    """Every partition of the vertices into at most k classes with no edge inside a class, as an
    answer key. Each partition comes once: a class is opened by its first vertex in search order."""
    nb = I._neighbours(vertices, edges)
    order = _search_order(vertices, nb)
    pos = {v: i for i, v in enumerate(order)}
    conflicts = [sum(1 << pos[u] for u in nb[v]) for v in order]
    classes: list[int] = []

    def rec(i: int) -> Iterator[str]:
        if i == len(order):
            yield colouring_key({v: c for c, mask in enumerate(classes) for j, v in enumerate(order) if mask >> j & 1})
            return
        for c, mask in enumerate(classes):
            if not mask & conflicts[i]:
                classes[c] = mask | 1 << i
                yield from rec(i + 1)
                classes[c] = mask
        if len(classes) < k:
            classes.append(1 << i)
            yield from rec(i + 1)
            classes.pop()

    yield from rec(0)


def models(n: int, clauses: list[list[int]], fixed: list[int]) -> Iterator[dict[int, bool]]:
    """Every assignment to variables 1..n that satisfies the clauses and the fixed literals: DPLL
    with unit propagation, branching on a variable of a shortest clause; a branch with no clause
    left yields every completion of its free variables."""

    def assign(cls: list[frozenset[int]], lit: int) -> list[frozenset[int]] | None:
        out = []
        for c in cls:
            if lit in c:
                continue
            if -lit in c:
                c = c - {-lit}
                if not c:
                    return None
            out.append(c)
        return out

    def rec(cls: list[frozenset[int]], values: dict[int, bool]) -> Iterator[dict[int, bool]]:
        while True:
            unit = next((c for c in cls if len(c) == 1), None)
            if unit is None:
                break
            (lit,) = unit
            values = {**values, abs(lit): lit > 0}
            cls = assign(cls, lit)
            if cls is None:
                return
        if not cls:
            free = [v for v in range(1, n + 1) if v not in values]
            for bits in product((False, True), repeat=len(free)):
                yield {**values, **dict(zip(free, bits))}
            return
        v = abs(next(iter(min(cls, key=len))))
        for lit in (v, -v):
            sub = assign(cls, lit)
            if sub is not None:
                yield from rec(sub, {**values, v: lit > 0})

    start = [frozenset(c) for c in clauses] + [frozenset((lit,)) for lit in fixed]  # fixed values as unit clauses
    if all(start):
        yield from rec(start, {})


def _rule_graph(inst: dict[str, Any], params: dict[str, Any]) -> tuple[list[str], Edges]:
    vertices, edges = I._graph(inst, stated=params.get("graph", "stated") == "stated")
    return vertices, edges | {frozenset(e) for e in params.get("extra_edges", ())}


def _rule_clauses(inst: dict[str, Any], params: dict[str, Any]) -> tuple[int, list[list[int]], list[int], list[str]]:
    n, written, stated, fixed = I._cnf(inst)
    names = list(inst["cnf"]["var_names"])
    var = {name: i + 1 for i, name in enumerate(names)}
    extra = [[var[name] if value else -var[name] for name, value in cl] for cl in params.get("extra_clauses", ())]
    return n, (stated if params.get("cnf", "stated") == "stated" else written) + extra, fixed, names


def enumerate_set(spec: SetSpec, task: Any, inst: dict[str, Any]) -> tuple[set[str], list[str]]:
    """(the set's elements as answer keys, disagreements found on the way). Candidates come from
    the search above; the scorer's membership rule decides which belong."""
    bad: list[str] = []
    if spec.rule == "colouring":
        vertices, edges = _rule_graph(inst, spec.params)
        candidates: Iterator[str] = partitions(vertices, edges, spec.params["colours"])
    elif spec.rule == "assignment":
        n, clauses, fixed, names = _rule_clauses(inst, spec.params)
        candidates = (assignment_key({names[v - 1]: b for v, b in a.items()}) for a in models(n, clauses, fixed))
    elif spec.rule == "subset":
        names = I._knapsack(inst)[0]
        covering = bool(inst.get("covering")) if spec.params.get("objective", "stated") == "stated" else False
        optimal = {",".join(sorted(s)) for s in I._optimal_subsets(inst, covering)[1]}
        every = {",".join(sorted(names[i] for i in range(len(names)) if mask >> i & 1)) for mask in range(1 << len(names))}
        accepted = {key for key in every if spec.contains(task, key)}
        if accepted != optimal:
            bad.append(f"the subset rule accepts {sorted(accepted - optimal)[:3]} and rejects {sorted(optimal - accepted)[:3]} "
                       "against the brute-force optima")
        return optimal, bad
    else:
        raise ValueError(f"no enumerator for rule {spec.rule!r}")
    return {key for key in candidates if spec.contains(task, key)}, bad


def count_set(spec: SetSpec, inst: dict[str, Any]) -> int | None:
    """The size of a set too large to enumerate, or None when there is no counter for it (a
    colouring with fixed colours, whose classes are matched to them up to renaming)."""
    if spec.rule == "colouring":
        if inst.get("fixed"):
            return None
        vertices, edges = _rule_graph(inst, spec.params)
        k = spec.params["colours"]
        at_most = count_partitions_at_most(vertices, edges, k)
        return at_most - count_partitions_at_most(vertices, edges, k - 1) if spec.params.get("exactly") else at_most
    if spec.rule == "assignment":
        n, clauses, fixed, _ = _rule_clauses(inst, spec.params)
        return I._count_models(n, clauses, fixed)
    return None


# --- per item -----------------------------------------------------------------------------------------


def _check_fill(label: str, spec: SetSpec, inst: dict[str, Any]) -> list[str]:
    """A uniform colouring fill over k^n colourings: n is the vertex count, k the task's colours
    (the vertex count when the task asks for the fewest colours)."""
    p, out = spec.params, []
    if "graph" in inst and "n" in p:
        n = len(inst["graph"]["vertices"])
        k = inst.get("k") if inst.get("k") is not None else n
        if (p["n"], p.get("k", k)) != (n, k):
            out.append(f"{label}: uniform fill over {p.get('k')}^{p['n']} colourings, but the instance has n = {n}, k = {k}")
    return out


def listed_keys(item: dict[str, Any], channel: Channel) -> set[str]:
    """The answers that are outcome classes of their own: deterministic members' answers on the
    channel, unique solutions, and the channel's declared values (as `likelihood_table` lists them)."""
    out = set(channel.values)
    for label, rec in item["predictions"].items():
        spec = channel.set_valued.get(label)
        if spec is not None:
            if spec.class_counts is None and spec.size == 1:
                out.add(spec.solution)
            continue
        if rec["answer"] is not None:
            key = channel.key(rec["answer"])
            if key is not None:
                out.add(key)
    return out


def _check_answer_channel(item: dict[str, Any], channel: Channel, task: Any, inst: dict[str, Any],
                          max_enumerate: int) -> tuple[list[str], list[str], Counter]:
    bad: list[str] = []
    notes: list[str] = []
    done: Counter = Counter()
    elements: dict[str, set[str]] = {}  # enumerated sets
    counted: dict[str, int] = {}  # sets too large to enumerate: their recounted size
    for label, spec in sorted(channel.set_valued.items()):
        if spec.rule == "fill":
            bad += _check_fill(label, spec, inst)
            done["fills"] += 1
            continue
        if spec.class_counts is not None:
            notes.append(f"{label}: class counts on the answer channel, not recomputed")
            continue
        n = count_set(spec, inst) if spec.size > max_enumerate else None
        if n is not None:
            if n != spec.size:
                bad.append(f"{label}: stored size {spec.size} != counted {n}")
            counted[label] = n
            done["sets counted"] += 1
            continue
        els, problems = enumerate_set(spec, task, inst)
        bad += [f"{label}: {p}" for p in problems]
        if len(els) != spec.size:
            bad.append(f"{label}: stored size {spec.size} != recomputed {len(els)}")
        if spec.size == 1 and els != {spec.solution}:
            bad.append(f"{label}: stored unique solution {spec.solution!r} != recomputed {sorted(els)[:2]}")
        elements[label] = els
        done["sets enumerated"] += 1
    for pair, n in sorted(channel.overlaps.items(), key=lambda kv: sorted(kv[0])):
        a, b = sorted(pair)
        if a in elements and b in elements and len(elements[a] & elements[b]) != n:
            bad.append(f"overlap of {a} and {b}: stored {n} != recomputed {len(elements[a] & elements[b])}")
        elif a in counted or b in counted:
            notes.append(f"overlap of {a} and {b}: a set was counted, not enumerated; overlap not recomputed")
    # The unlisted-solution classes: the sets with more than one element (as stored), identical
    # ones merged, in canonical order (sorted labels, as `common._Sets` takes them).
    stored = {k for k in item["extra"]["outcome_classes"].values() if k.startswith(REGION)}
    listed = listed_keys(item, channel)
    real = {label: els for label, els in elements.items() if channel.set_valued[label].size > 1}
    big = {label: n for label, n in counted.items() if channel.set_valued[label].size > 1}
    if big:
        if len(big) == 1 and not real:  # one set: its class exists iff some element is unlisted
            (label, n), = big.items()
            spec = channel.set_valued[label]
            n_listed = sum(1 for key in listed if spec.contains(task, key))
            want = {region_key(((label,),))} if n > n_listed else set()
            if want != stored:
                bad.append(f"unlisted-solution classes: stored {sorted(stored)} != recomputed {sorted(want)}")
        else:
            notes.append("unlisted-solution classes not recomputed (a set was counted, not enumerated)")
        return bad, notes, done
    groups: list[list[str]] = []
    for label in sorted(real):
        for g in groups:
            if real[g[0]] == real[label]:
                g.append(label)
                break
        else:
            groups.append([label])
    sigs = [tuple(sorted(g)) for g in groups]
    unlisted: Counter = Counter()
    for key in set().union(*real.values()) if real else ():
        if key not in listed:
            unlisted[tuple(g for g in sigs if key in real[g[0]])] += 1
    want = {region_key(sig) for sig, n in unlisted.items() if n}
    if want != stored:
        bad.append(f"unlisted-solution classes: stored {sorted(stored)} != recomputed {sorted(want)}")
    return bad, notes, done


def _check_target_bit(label: str, spec: SetSpec, channel: Channel, inst: dict[str, Any]) -> list[str]:
    vertices, edges = _rule_graph(inst, spec.params)
    k, exactly = spec.params["colours"], spec.params.get("exactly", False)
    t, r = channel.spec["target"], channel.spec["reference"]

    def count(vs: list[str], es: Edges) -> int:
        at_most = count_partitions_at_most(vs, es, k)
        return at_most - count_partitions_at_most(vs, es, k - 1) if exactly else at_most

    total = count(vertices, edges)
    different = count(vertices, edges | {frozenset((t, r))})
    if frozenset((t, r)) in edges:
        same = 0
    else:
        same = count([v for v in vertices if v != r], {frozenset(t if x == r else x for x in e) for e in edges})
    bad = []
    if same + different != total:
        bad.append(f"{label}: recount inconsistent ({same} same + {different} different != {total})")
    if (spec.size, spec.class_counts) != (total, {"same": same, "different": different}):
        bad.append(f"{label}: stored size {spec.size}, class counts {spec.class_counts} != recomputed {total}, "
                   f"{{'same': {same}, 'different': {different}}}")
    return bad


def check_item(item: dict[str, Any], max_enumerate: int = MAX_ENUMERATE) -> tuple[list[str], list[str], Counter]:
    """(disagreements, what could not be recomputed, counts of what was checked) for one item."""
    if "channel_spec" not in (item.get("extra") or {}):
        return [], [], Counter({"items without a serialised channel": 1})
    inst = item["instance"]
    task = load_task(inst)
    channel = item_channel(item)
    if not channel.set_valued:
        return [], [], Counter({"items without solution sets": 1})
    if channel.name == "answer":
        bad, notes, done = _check_answer_channel(item, channel, task, inst, max_enumerate)
    else:
        bad, notes, done = [], [], Counter()
        for label, spec in sorted(channel.set_valued.items()):
            if spec.rule == "fill":
                bad += _check_fill(label, spec, inst)
                done["fills"] += 1
            elif channel.name == "target-bit" and spec.rule == "colouring" and spec.class_counts and not inst.get("fixed"):
                bad += _check_target_bit(label, spec, channel, inst)
                done["class counts recounted"] += 1
            else:
                notes.append(f"{label}: {spec.rule} set on the {channel.name} channel, not recomputed")
    done["items with solution sets"] += 1
    return bad, notes, done


# --- files ----------------------------------------------------------------------------------------------


def read_items(path: Path) -> list[dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def default_files() -> list[Path]:
    files = [p for tier in COMMITTED for p in sorted((ITEMS / tier).glob("*.jsonl.gz"))]
    return files + sorted((ITEMS / "test").glob("*.jsonl"))


def _job(args: tuple[dict[str, Any], int]) -> tuple[str, list[str], list[str], Counter]:
    item, max_enumerate = args
    try:
        bad, notes, done = check_item(item, max_enumerate)
    except Exception as exc:  # a recomputation that fails is a failure, loudly
        bad, notes, done = [f"recomputation raised {type(exc).__name__}: {exc}"], [], Counter()
    return item["item_id"], bad, notes, done


def check_files(files: list[Path], jobs: int = 1, max_enumerate: int = MAX_ENUMERATE,
                out=sys.stdout) -> int:
    """Check every item of the files; print one line per file and every disagreement. Returns the
    number of items that disagree."""
    failed = 0
    pool = ProcessPoolExecutor(jobs) if jobs > 1 else None
    try:
        for path in files:
            items = read_items(path)
            work = [(it, max_enumerate) for it in items]
            results = list(pool.map(_job, work, chunksize=2) if pool else map(_job, work))
            done: Counter = Counter()
            notes: Counter = Counter()
            bad_items = [(iid, bad) for iid, bad, _, _ in results if bad]
            for _, _, ns, d in results:
                done.update(d)
                notes.update(ns)
            name = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
            what = ", ".join(f"{n} {k}" for k, n in sorted(done.items()))
            print(f"{name}: {len(items)} items ({what}): {len(bad_items)} disagree", file=out, flush=True)
            for note, n in sorted(notes.items()):
                print(f"  unchecked x{n}: {note}", file=out)
            for iid, bad in bad_items:
                for msg in bad:
                    print(f"  {iid}: {msg}", file=out)
            failed += len(bad_items)
    finally:
        if pool:
            pool.shutdown()
    return failed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", type=Path, help="item files (default: every committed set, and test/ if present)")
    ap.add_argument("--jobs", type=int, default=1, help="processes (default 1)")
    ap.add_argument("--max-enumerate", type=int, default=MAX_ENUMERATE,
                    help=f"count, rather than enumerate, a set with more elements than this (default {MAX_ENUMERATE})")
    args = ap.parse_args(argv)
    files = [p.resolve() for p in args.files] or default_files()
    failed = check_files(files, args.jobs, args.max_enumerate)
    print(f"{failed} item(s) disagree" if failed else "every recomputed solution set agrees with its item")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
