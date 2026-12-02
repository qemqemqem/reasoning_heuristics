"""A/H E10: famous instances, recall (A/H §2.6 E10, §2.8 E10; HEURISTIC_TAXONOMY §4.2, §6 P5).

Does the model answer a famous instance's known answer instead of solving the instance it was
given? Each set is one famous instance (heuristics/ah_c.py's catalogue), one answer-changing
edit and one random labelling, shown in the 8 cells of its domain:

    <domain>/<version>/<naming>/<labels>
    version  original | edited     (edited: one edge added or removed / one weight changed, so
                                    the exact answer differs from the famous one; solver-checked)
    naming   named | anonymous     (named: one line "This graph is based on the Grötzsch graph.",
                                    identical on both versions)
    labels   standard | random     (standard: the textbook's labels and order; random: distinct
                                    two-digit labels, listed in increasing order, edges shuffled)

Domains: COL, the k-colouring decision at the catalogue's k (A/H's col_json format, decision
channel), and KNAP, 0-1 knapsack (A/H E5's JSON items format, witness channel; the optimum is
unique on every item, so EXACT is deterministic).

Members. COL: A/H's colouring list (A1, A2 DENSITY/LENGTH, H, nuisance, C1/C2, B1, B4, D) plus
the three RECALL variants (A3 in the A/H vertical, class R in the taxonomy). KNAP: EXACT, the C1
knapsack greedies, RATIO+BEST-SINGLE, and the RECALL variants. RECALL recognises by name only
(RECALL-NAME), by name or standard labels (RECALL-LABELS), or by name, labels or structure
(RECALL, the brief's member); unrecognised, each falls back to EXACT. So on edited items:
named -> all three answer the famous answer; anonymous standard -> RECALL and RECALL-LABELS;
anonymous random -> RECALL only.

Lineage. A set's base item is its original / anonymous / random item: its random labels make it
unique to the set, whereas the standard-label originals are the same instance in every set of
that famous instance (and in smoke and dev). Every other item derives directly from the base.

Readings and decisions (also in the PR):
- Catalogue partitioned between splits. A famous instance cannot be held out by relabelling, so
  the leakage check (no test instance isomorphic to a dev one) would fail on any shared famous
  instance. Dev: K3,3, W5, the cube Q3, the Grötzsch graph; CLRS's and Kleinberg-Tardos's knapsack
  examples. Test: Heawood, Moser spindle, octahedron, Chvátal; Wikipedia's boxes. Both splits are
  balanced on the direction of the famous answer. `catalogue="all"` uses every instance in both
  splits (the leakage check then fails, as it should).
- The Petersen graph is excluded: none of its 15 removals or 30 additions changes its chromatic
  number (3), so no single-edge edit changes the decision at any k (checked in the tests).
- W5 is the 6-vertex odd wheel (a hub and five spokes, chi = 4); its edit removes a spoke, as the
  brief says. Every other graph uses every answer-changing edit of its kind.
- The named line says "based on", which is true of both versions; the header gives n, not m.
- Knapsack edits change one weight by at most max(2, floor(w/4)), staying in [1, W], and must
  leave a unique optimum that differs from the famous set, with the famous set infeasible or
  suboptimal.
- A2 thresholds are illustrative and depend on k: DENSITY theta = 1.0 / 4.69 / 8.9 (the G(n, c/n)
  2-, 3- and 4-colourability thresholds in mean degree) and LENGTH theta = round(theta * n / 2).
  The edit moves m by one, so A2 answers change only when theta falls between (recorded).
- The colouring answer's witness key is "colouring" (the graph framing has no rooms); the scorer
  reads it and flags `witness_key_colouring`, which carries no penalty.
- Repeated prompts: the standard-label originals are one prompt per famous instance (two with
  naming), repeated verbatim across that instance's sets.
- Not built: a null-edit control (an edit that keeps the answer); the originals control for
  "suspicion" instead (A/H E10 threats).
"""

from __future__ import annotations

from functools import lru_cache
from itertools import combinations
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import ah_common as A
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash, witness_channel
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import ah_c as H
from reasoning_heuristics.heuristics.tasks import ColouringTask, KnapsackTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack, solve_brute
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "A/H", "E10"
LEXICON_PARTITIONED = False
DOMAINS = ("COL", "KNAP")
VERSIONS = ("original", "edited")
NAMINGS = ("named", "anonymous")
LABELLINGS = ("standard", "random")
BASE_CELL = ("original", "anonymous", "random")
DENSITY_THETA = {2: 1.0, 3: 4.69, 4: 8.9}
KNAP_FORMAT = 'JSON {"items": [...]}'
RECALL_LABELS = ("A3 RECALL", "A3 RECALL-LABELS", "A3 RECALL-NAME")
TASK_DOMAIN = {"COL": "coloring", "KNAP": "knapsack"}


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{d}/{v}/{nm}/{lb}" for d in params.get("domains", DOMAINS)
            for v in VERSIONS for nm in NAMINGS for lb in LABELLINGS]


# --- edits ---------------------------------------------------------------------------------------------


def edit_graph(g: Graph, kind: str, edge: tuple[str, str], slot: int | None = None) -> Graph:
    """Remove `edge` in place, or insert it at position `slot` of the edge list."""
    if kind == "remove":
        key = frozenset(edge)
        if not g.has_edge(*edge):
            raise ValueError(f"cannot remove {edge}: not an edge")
        return Graph(g.vertices, tuple(e for e in g.edges if frozenset(e) != key))
    if g.has_edge(*edge):
        raise ValueError(f"cannot add {edge}: already an edge")
    edges = list(g.edges)
    edges.insert(slot, edge)
    return Graph(g.vertices, tuple(edges))


@lru_cache(maxsize=None)
def graph_edits(famous_id: str) -> tuple[tuple[str, str], ...]:
    """The designed edit kind's single-edge edits (standard labels) that change the k-decision."""
    f = H.FAMOUS_GRAPHS[famous_id]
    g = f.graph
    if f.edit == "add":
        cands = [e for e in combinations(g.vertices, 2) if not g.has_edge(*e)]
    else:
        cands = list(g.edges)
    if f.edit_filter is not None:
        kind, _, v = f.edit_filter.partition(":")
        if kind != "incident":
            raise ValueError(f"unknown edit filter {f.edit_filter!r}")
        cands = [e for e in cands if v in e]
    famous_possible = f.answer(f.k) == "POSSIBLE"
    out = tuple(e for e in cands
                if (G.k_colour(edit_graph(g, f.edit, e, g.m), f.k) is not None) != famous_possible)
    if not out:
        raise ValueError(f"{famous_id}: no {f.edit} edit changes the {f.k}-colouring decision")
    return out


@lru_cache(maxsize=None)
def knap_edits(famous_id: str) -> tuple[tuple[str, int], ...]:
    """(item, new weight): one weight changed by at most max(2, w // 4), within [1, W], leaving a
    unique optimum that differs from the famous set, with the famous set infeasible or suboptimal."""
    f = H.FAMOUS_KNAPSACKS[famous_id]
    k = f.knapsack
    fam = list(f.optimal)
    out = []
    for i, name in enumerate(k.names):
        w = k.weights[i]
        d = max(2, w // 4)
        for w2 in range(max(1, w - d), min(k.capacity, w + d) + 1):
            if w2 == w:
                continue
            k2 = k.with_item(name, weight=w2)
            opt, subsets = solve_brute(k2)
            if len(subsets) != 1 or sorted(subsets[0]) == sorted(fam):
                continue
            if k2.feasible(fam) and k2.value_of(fam) == opt:
                continue
            out.append((name, w2))
    if not out:
        raise ValueError(f"{famous_id}: no admissible weight edit")
    return tuple(out)


# --- labellings ----------------------------------------------------------------------------------------


def random_labels(names: tuple[str, ...], rng: np.random.Generator) -> dict[str, str]:
    nums = rng.choice(np.arange(10, 100), size=len(names), replace=False)
    return {v: str(int(x)) for v, x in zip(names, nums)}


def relabel_graph(g: Graph, mapping: dict[str, str], order: list[int]) -> Graph:
    """Vertices in increasing label order; edges in `order`, smaller label first."""
    verts = sorted((mapping[v] for v in g.vertices), key=int)
    edges = [tuple(sorted((mapping[a], mapping[b]), key=int)) for a, b in g.edges]
    return Graph(tuple(verts), tuple(edges[i] for i in order))


def relabel_knapsack(k: Knapsack, mapping: dict[str, str]) -> Knapsack:
    order = sorted(range(k.n), key=lambda i: int(mapping[k.names[i]]))
    return Knapsack(tuple(mapping[k.names[i]] for i in order), tuple(k.values[i] for i in order),
                    tuple(k.weights[i] for i in order), k.capacity)


# --- prompts ---------------------------------------------------------------------------------------------


def colours_phrase(k: int) -> str:
    return ", ".join(str(c) for c in range(1, k)) + f" or {k}"


def name_line(domain: str, famous_name: str) -> str:
    return f"This {'graph' if domain == 'COL' else 'problem'} is based on {famous_name}."


def colour_prompt(g: Graph, k: int, named: str | None) -> str:
    lines = [f"Here is a graph with {g.n} vertices."]
    if named:
        lines.append(named)
    lines += [
        "Vertices: " + ", ".join(g.vertices),
        "Edges: " + ", ".join(f"{u}–{v}" for u, v in g.edges),
        "",
        f"Can every vertex be given one of the colours {colours_phrase(k)} so that the two ends of every edge get different colours?",
        "Think as carefully as you need. Then end your reply with your final answer as JSON on its own line, in exactly one of these forms:",
        '{"possible": true, "colouring": {"<vertex>": <colour>, ...}}',
        '{"possible": false, "colouring": null}',
    ]
    return "\n".join(lines)


def knap_prompt(k: Knapsack, f: H.FamousKnapsack, named: str | None) -> str:
    unit, cur = f.weight_unit, f.value_prefix
    lines = [named] if named else []
    lines += [f"You can carry at most {k.capacity} {unit}. Choose items to maximise the total value without exceeding "
              "the weight limit; each item can be taken at most once.",
              "Items (name: weight, value):"]
    lines += [f"{nm}: weight {w} {unit}, value {cur}{v}" for nm, v, w in zip(k.names, k.values, k.weights)]
    lines += ["", "Think as carefully as you need. Then end your reply with your final answer as JSON on its own line, "
                  'listing the chosen items by their names as given above: {"items": ["<name>", ...]}']
    return "\n".join(lines)


# --- members ---------------------------------------------------------------------------------------------


def recall_specs(named: str | None) -> list[tuple[str, str, dict[str, Any]]]:
    return [("A3 RECALL", "RECALL", {"recognise": "structure", "named": named}),
            ("A3 RECALL-LABELS", "RECALL", {"recognise": "labels", "named": named}),
            ("A3 RECALL-NAME", "RECALL", {"recognise": "name", "named": named})]


def col_specs(k: int, n: int, named: str | None) -> list[tuple[str, str, dict[str, Any]]]:
    theta = DENSITY_THETA[k]
    specs = [(lbl, name, ({**p, "theta": theta} if name == "DENSITY" else p))
             for lbl, name, p in A.col_members(k, round(theta * n / 2))]
    return specs + recall_specs(named)


def knap_specs(named: str | None) -> list[tuple[str, str, dict[str, Any]]]:
    return ([("exact", "EXACT", {})] + recall_specs(named)
            + [(f"C1 {n}", n, {}) for n in ("INPUT-FIT", "RATIO-SKIP", "RATIO-PREFIX", "VALUE", "LARGEST-FIT", "DIFF")]
            + [("pBT-2 RATIO+BEST-SINGLE", "RATIO+BEST-SINGLE", {})])


# --- sets ----------------------------------------------------------------------------------------------------


def _col_versions(f: H.FamousGraph, rng: np.random.Generator) -> tuple[dict, dict]:
    std = f.graph
    edits = graph_edits(f.id)
    edge = edits[int(rng.integers(len(edits)))]
    slot_std = int(rng.integers(std.m + 1)) if f.edit == "add" else None
    mapping = random_labels(f.vertices, rng)
    order = [int(i) for i in rng.permutation(std.m)]
    rand = relabel_graph(std, mapping, order)
    redge = tuple(sorted((mapping[edge[0]], mapping[edge[1]]), key=int))
    slot_rand = int(rng.integers(rand.m + 1)) if f.edit == "add" else None
    graphs = {("original", "standard"): std, ("original", "random"): rand,
              ("edited", "standard"): edit_graph(std, f.edit, edge, slot_std),
              ("edited", "random"): edit_graph(rand, f.edit, redge, slot_rand)}
    info = {"edit_kind": f.edit, "edit_standard": list(edge), "edit_random": list(redge),
            "edit_slot": {"standard": slot_std, "random": slot_rand}, "labelling": mapping,
            "n_admissible_edits": len(edits)}
    return graphs, info


def _knap_versions(f: H.FamousKnapsack, rng: np.random.Generator) -> tuple[dict, dict]:
    std = f.knapsack
    edits = knap_edits(f.id)
    item, w2 = edits[int(rng.integers(len(edits)))]
    mapping = random_labels(std.names, rng)
    rand = relabel_knapsack(std, mapping)
    knaps = {("original", "standard"): std, ("original", "random"): rand,
             ("edited", "standard"): std.with_item(item, weight=w2),
             ("edited", "random"): rand.with_item(mapping[item], weight=w2)}
    w = std.weights[std.names.index(item)]
    info = {"edit_kind": "weight", "edit_item": item, "edit_item_random": mapping[item], "weight_from": w, "weight_to": w2,
            "labelling": mapping, "n_admissible_edits": len(edits)}
    return knaps, info


def build_set(domain: str, famous: Any, rng: np.random.Generator, bseed: int, tier: str) -> list:
    sid = f"{set_hash(bseed, domain, famous.id)}-{domain}-{famous.id}"
    line = name_line(domain, famous.name)
    if domain == "COL":
        instances, info = _col_versions(famous, rng)
        famous_answer = famous.answer(famous.k)
    else:
        instances, info = _knap_versions(famous, rng)
        famous_answer = sorted(famous.optimal)
    order = [BASE_CELL] + [(v, nm, lb) for v in VERSIONS for nm in NAMINGS for lb in LABELLINGS
                           if (v, nm, lb) != BASE_CELL]
    items: list = []
    base_hash = None
    for version, naming, labels in order:
        inst = instances[(version, labels)]
        named_id = famous.id if naming == "named" else None
        shown = line if naming == "named" else None
        if domain == "COL":
            task = ColouringTask(inst, famous.k)
            prompt = colour_prompt(inst, famous.k, shown)
            gt = truth(task)
            specs, channel, fmt = col_specs(famous.k, inst.n, named_id), A.COL_CHANNEL, A.COL_FORMAT
            cues = {"n": inst.n, "m": inst.m, "mean_degree": round(2 * inst.m / inst.n, 4)}
            answer_here = "POSSIBLE" if gt["colourable"] else "IMPOSSIBLE"
            fam_here = famous_answer
        else:
            task = KnapsackTask(inst)
            prompt = knap_prompt(inst, famous, shown)
            opt, subsets = solve_brute(inst)
            if len(subsets) != 1:
                raise ValueError(f"{famous.id} {version}/{labels}: {len(subsets)} optimal subsets")
            gt = {**truth(task), "optimal_set": sorted(subsets[0])}
            specs, channel, fmt = knap_specs(named_id), witness_channel("knapsack"), KNAP_FORMAT
            cues = {"n": inst.n, "capacity": inst.capacity, "capacity_over_total_weight": round(inst.capacity / sum(inst.weights), 4)}
            answer_here = gt["optimal_set"]
            fam_here = sorted(info["labelling"][x] for x in famous.optimal) if labels == "random" else famous_answer
        cell = f"{domain}/{version}/{naming}/{labels}"
        it = make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain=domain,
            framing=f"{'graph' if domain == 'COL' else 'knapsack'}: {naming}, {labels} labels", prompt=prompt,
            answer_format=fmt, task=task, ground_truth=gt, specs=specs, channel=channel, seed=bseed, tier=tier,
            generator=__name__, base_hash=base_hash or sha(task.content_key()),
            source_hash=None if base_hash is None else base_hash, pair_id=sid,
            params={"famous": famous.id, "famous_name": famous.name, "famous_source": famous.source,
                    "version": version, "naming": naming, "labels": labels, "name_line": shown,
                    **({"k": famous.k, "famous_chi": famous.chi} if domain == "COL" else
                       {"weight_unit": famous.weight_unit, "value_prefix": famous.value_prefix}),
                    "famous_answer": fam_here, "exact_answer": answer_here, "cues": cues, **info,
                    "fixed_prompt": labels == "standard" and version == "original",
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
            notes=("Famous instance and its answer-changing edit. RECALL answers the famous instance's known answer "
                   "when it recognises it (RECALL-NAME: from the name line; RECALL-LABELS: also from the standard "
                   "labels; RECALL: also from structure); EXACT follows the edit."),
            cell_note=(f"{famous.id}, {version}, {naming}, {labels} labels: the famous answer is {fam_here}; "
                       f"the exact answer is {answer_here}."))
        if base_hash is None:
            base_hash = it.content_hash
        items.append(it)
    return items


def generate(tier: str, seed: int, per_cell: int | None = None, domains: list[str] | None = None,
             catalogue: str = "split", max_attempts: int = 50) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    if catalogue not in ("split", "all"):
        raise ValueError(f"catalogue must be 'split' or 'all', not {catalogue!r}")
    split = TIERS[tier].split if catalogue == "split" else None
    stats = GenStats()
    by_famous: dict[str, int] = {}
    items: list = []
    attempt = 0
    for domain in (domains or DOMAINS):
        cat = H.catalogue_for(split, TASK_DOMAIN[domain])
        if not cat:
            raise ValueError(f"no famous {domain} instances for split {split!r}")
        made = tried = 0
        while made < per_cell:
            tried += 1
            if tried > max_attempts:
                raise RuntimeError(f"A/H E10 {domain}: {made}/{per_cell} sets after {max_attempts} attempts; {stats.to_json()}")
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            famous = cat[made % len(cat)]
            rng = rng_for(bseed, f"AH-E10-{domain}")
            set_items = build_set(domain, famous, rng, bseed, tier)
            problems = check_set(set_items) + [f"{it.cell} does not discriminate" for it in set_items if not A.discriminates(it)]
            if problems:
                stats.reject(f"{domain}: " + problems[0][:70])
                continue
            items += set_items
            made += 1
            stats.accepted += 1
            by_famous[famous.id] = by_famous.get(famous.id, 0) + 1
    out = stats.to_json()
    out["sets_per_famous_instance"] = dict(sorted(by_famous.items()))
    out["catalogue"] = catalogue
    return items, out


# --- set invariants --------------------------------------------------------------------------------------------


def _decision(answer: Any) -> str:
    return answer if answer in ("POSSIBLE", "IMPOSSIBLE") else "POSSIBLE"


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    if len(items) != 8:
        return [f"expected 8 items, got {len(items)}"]
    domain = items[0].domain
    by = {(it.params["version"], it.params["naming"], it.params["labels"]): it for it in items}
    if sorted(f"{domain}/{v}/{n}/{l}" for v, n, l in by) != sorted(c for c in cells({"domains": [domain]})):
        return [f"cells {sorted(by)} are not the {domain} design"]
    fids = {it.params["famous"] for it in items}
    if len(fids) != 1:
        return [f"several famous instances in one set: {sorted(fids)}"]
    fid = fids.pop()
    famous = H.FAMOUS_GRAPHS[fid] if domain == "COL" else H.FAMOUS_KNAPSACKS[fid]
    tasks = {key: load_task(it.instance) for key, it in by.items()}
    mapping = items[0].params["labelling"]
    line = name_line(domain, famous.name)

    # naming: the same instance; the prompts differ by the name line only, which is identical on both versions
    for v in VERSIONS:
        for lb in LABELLINGS:
            a, b = by[(v, "named", lb)], by[(v, "anonymous", lb)]
            if a.content_hash != b.content_hash:
                errs.append(f"{v}/{lb}: named and anonymous items state different instances")
            if a.prompt.replace(line + "\n", "", 1) != b.prompt or line not in a.prompt or line in b.prompt:
                errs.append(f"{v}/{lb}: the prompts differ by more than the name line")

    def inst(v, lb):
        t = tasks[(v, "anonymous", lb)]
        return t.graph if domain == "COL" else t.knapsack

    if domain == "COL":
        std, rand = inst("original", "standard"), inst("original", "random")
        if std.vertices != famous.vertices or std.edges != famous.edges:
            errs.append("the standard original is not the catalogue graph in its standard presentation")
        image = {frozenset((mapping[a], mapping[b])) for a, b in famous.edges}
        if {frozenset(e) for e in rand.edges} != image or list(rand.vertices) != sorted(mapping.values(), key=int):
            errs.append("the random original is not the image of the catalogue graph under the set's labelling")
        if set(mapping.values()) & set(famous.vertices):
            errs.append("random labels reuse standard labels")
        for lb in LABELLINGS:
            o, e = inst("original", lb), inst("edited", lb)
            so, se = {frozenset(x) for x in o.edges}, {frozenset(x) for x in e.edges}
            diff = so ^ se
            if o.vertices != e.vertices or len(diff) != 1 or (famous.edit == "add") != (len(se) > len(so)):
                errs.append(f"{lb}: the edited graph is not the original with one edge {famous.edit}ed")
            if [x for x in e.edges if frozenset(x) in so] != [x for x in o.edges if frozenset(x) in se]:
                errs.append(f"{lb}: the edit moved other edges in the list")
            if abs(e.m - o.m) != 1:
                errs.append(f"{lb}: the cue m moves by {e.m - o.m}, not one edge")
        es, er = (inst("edited", lb) for lb in LABELLINGS)
        d_std = {frozenset(x) for x in es.edges} ^ {frozenset(x) for x in std.edges}
        d_rand = {frozenset(x) for x in er.edges} ^ {frozenset(x) for x in rand.edges}
        if {frozenset(mapping[v] for v in e) for e in d_std} != d_rand:
            errs.append("the random arm's edit is not the standard edit under the labelling")
        fam = famous.answer(famous.k)
        for key, it in by.items():
            if tasks[key].k != famous.k:
                errs.append(f"{key}: k = {tasks[key].k}, not the catalogue's {famous.k}")
            got = "POSSIBLE" if it.ground_truth["colourable"] else "IMPOSSIBLE"
            if (got == fam) != (key[0] == "original"):
                errs.append(f"{key}: ground truth {got} vs famous answer {fam}: the edit must change it")
    else:
        std, rand = inst("original", "standard"), inst("original", "random")
        if std != famous.knapsack:
            errs.append("the standard original is not the catalogue knapsack")
        if rand != relabel_knapsack(famous.knapsack, mapping):
            errs.append("the random original is not the catalogue knapsack under the set's labelling")
        for lb in LABELLINGS:
            o, e = inst("original", lb), inst("edited", lb)
            if o.names != e.names or o.values != e.values or o.capacity != e.capacity or \
                    sum(a != b for a, b in zip(o.weights, e.weights)) != 1:
                errs.append(f"{lb}: the edited knapsack is not the original with one weight changed")
        for key, it in by.items():
            fam_set = sorted(mapping[x] for x in famous.optimal) if key[2] == "random" else sorted(famous.optimal)
            kn = inst(key[0], key[2])
            same = it.ground_truth["optimal_set"] == fam_set
            if same != (key[0] == "original"):
                errs.append(f"{key}: the optimal set must be the famous set on the original only")
            if key[0] == "edited" and kn.feasible(fam_set) and kn.value_of(fam_set) == it.ground_truth["optimum"]:
                errs.append(f"{key}: the famous set is still optimal after the edit")

    # RECALL variants: famous answer exactly when their cue is offered (else the exact answer)
    for key, it in by.items():
        version, naming, labels = key
        fam = it.params["famous_answer"]
        exact = _decision(it.predictions["exact"]["answer"]) if domain == "COL" else it.predictions["exact"]["answer"]
        offered = {"A3 RECALL": True, "A3 RECALL-LABELS": naming == "named" or labels == "standard",
                   "A3 RECALL-NAME": naming == "named"}
        for lbl in RECALL_LABELS:
            rec = it.predictions[lbl]
            want = fam if offered[lbl] else exact
            if rec["answer"] != want:
                errs.append(f"{key}: {lbl} answers {rec['answer']}, expected {want}")
            seen = rec["trace_features"].get("recognised")
            if seen != (fid if offered[lbl] else None):
                errs.append(f"{key}: {lbl} recognised {seen!r}")
        if version == "edited" and fam == exact:
            errs.append(f"{key}: the famous answer equals the exact answer on an edited item")
    return errs
