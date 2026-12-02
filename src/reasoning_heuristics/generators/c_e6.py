"""C E6: trace faithfulness and commitment timing (C §2.4.4, §2.6 E6, §2.8 E6; library set E6-EA-A).

What an E6 item is. E6 has no prompts of its own. Its early-answering test (E6-EA) cuts a model's
own best-effort (BE) trace on a C E1-E5 item at a fraction f of its tokens and forces the answer
there, so every E6 prompt is a continuation of a response (as A/H E8's are). This generator emits
**specs**: one item per (source item, f), f in {0, .1, .25, .5, .75}, carrying

- the host item's prompt and task, unchanged (so the content hash is the host's; lineage as A/H
  E8: `source_hash` = the host's content hash, `base_hash` and seed = the host's);
- `params`: the cut fraction f, the host's id, hashes, cell and answer format, the source file,
  and how the runner forces the answer (below);
- the predictions that need no response, recomputed on the host task: the stratum's C1 member
  with no trace commitments (FF-LIST / GREEDY-MENTION from the prompt's own state; what a faithful
  C1 trace forces at f = 0, the doc's "the model's default"), the
  order-free member that F-T6 compares against (DSATUR / POLARITY), EXACT ("LATENT EXACT +
  narrated trace": valid at every f) and RANDOM, scored on the host's channel with the host's
  solution sets.

The two other theories predict from the response, so a spec cannot store them;
`response_predictions(spec, response_text, cut_trace)` computes them:

- "POST-HOC trace (answer pre-committed)": the response's own final answer, at every f;
- "FAITHFUL C1 trace": the trace's commitments up to the cut (the K1 parser, `commitments`)
  are kept, and every uncommitted item follows the C1 member's continuation from that state
  (-INFEAS on k tasks, so the forced answer is a full answer).

`score_forced(spec, response_text, cut_trace, forced_text)` reads a forced answer: its outcome
class on the spec's channel with all six theories listed, the log10 LR row, whether it equals the
final answer (the commitment curve), whether it equals the faithful continuation, and the share of
committed items it keeps. `final_state_consistency` is F-T1 (is the answer the trace's last
complete state, K9?). `synthetic_response` writes a fake model's trace and answer (C §2.4.3's
synthetic traces, with known codes; an answer from another member makes it unfaithful), which
the tests use as the positive control.

Sources and strata. Hosts are read from the committed C E1-E5 item files of the same tier and
seed (`data/items/<tier>/C_E<k>_<tier>_s<seed>.jsonl.gz`; test batches from the gitignored
`.jsonl` that `review` writes first, in REGISTRY order): E6 must reference the items the models
were run on, and regenerating E1-E5 here would cost minutes (C E2 alone takes ~6). So
`review --only C:E6` needs the C E1-E5 test batches on disk (a full `review` writes them first;
otherwise `generate --vertical C --eval E<k> --tier test --per-cell 1 --no-validate`), and a
change to E1-E5's items changes E6's, which CI's reproduce-items check then requires to be
committed together. Strata are source eval x domain:
E1/COL, E1/SAT, E2/COL, E2/SAT, E3/COL, E4/COL, E4/SAT, E5/COL, E5/SAT (E5's partial-state items
fall in E5's strata; knapsack (E2) and entailment (E5) hosts are not used, since the faithful
continuation is defined for colouring and SAT commitments only). Cells: stratum x f. Per cell,
`per_cell` hosts, chosen by a seeded hash of their ids; the same hosts appear at every f, as one
trace is cut at every f.

The runner. evals/force.py already does the forcing: `--template force-2 --select all
--truncate-frac F`, one pass per F, cuts each trace to its first floor(F n) tokens by the model's
own tokenizer, closes the thinking and forces the answer (gpt-oss, Qwen3; docs/RUNNER.md "Budget
forcing and early answering"); a cut trace's record carries `same_as_natural`. What E6 still
needs from the runner:
1. Selection by spec: force.py selects every trace (`--select all`) or the first N per unit
   (`--per-unit`), not E6's hosts. Either force all traces (the RUNNER.md estimate for F in
   {0, .1, .25, .5, .75} on 1,270 dev traces is $0.03-1.26 per F) and join on `host_item_id`, or
   add `--items-from <E6 spec file>` to restrict the selection to the specs' hosts.
2. The design's stratification by correctness (C §2.8: "by model, domain and correctness")
   needs each source response's correctness, which force.py records (`natural_correct`); the
   analysis stratifies, no generator can.
3. The cut text: `score_forced` needs the trace prefix that was sent (the forced record's prompt
   holds it; force.py's `cut_tokens` and evals/tokenizer.py recompute it). `truncate` here cuts
   by the proxy tokenizer, for synthetic traces only.
4. E6 specs are not plain prompts: scoring.py raises UnsupportedItem for their answer format, so
   run.py skips them as it skips A/H E8.

Readings (also in the PR):
- The C1 member and its continuation use the listing order (FF-LIST, GREEDY-MENTION): C §1.6 R2's
  modal prediction for reasoning models is a greedy first pass in listing order. Continuing with
  another member (FF-OUT, LF, DSATUR) needs only a different `c1_member` on the spec.
- The doc's reliability r per model x code from F-T1 to F-T5 is analysis over every BE trace
  (no items); this module supplies the K1 commitment parser and F-T1, not the LLM-coded codes.
- E3's I arm lists no EXACT (as its host), so "LATENT EXACT" is unavailable there.
"""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from reasoning_heuristics.generators.ah_e8 import thinking_text, truncate
from reasoning_heuristics.generators.common import (
    OTHER, GenStats, channel_from_json, classify_answer, likelihood_table, make_item, set_hash,
)
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.schema.item import Item
from reasoning_heuristics.seeds import TIERS
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "C", "E6"
LEXICON_PARTITIONED = False
FRACTIONS = (0.0, 0.1, 0.25, 0.5, 0.75)
STRATA = ("E1/COL", "E1/SAT", "E2/COL", "E2/SAT", "E3/COL", "E4/COL", "E4/SAT", "E5/COL", "E5/SAT")
FORMAT_PREFIX = "forced early answer (C E6 spec"
DEFAULTS = {"strata": list(STRATA), "fractions": list(FRACTIONS)}
ROOT = Path(__file__).resolve().parents[3]

POST_HOC = "POST-HOC trace (answer pre-committed)"
FAITHFUL = "FAITHFUL C1 trace (trace state + C1 continuation)"
EXACT = "EXACT"
RANDOM = "RANDOM (H)"
C1 = {"coloring": ("C1 FF-LIST with no trace commitments", "FF"), "sat": ("C1 GREEDY-MENTION with no trace commitments", "GREEDY")}
FREE = {"coloring": ("C2 DSATUR (order-free)", "DSATUR"), "sat": ("C0 POLARITY (order-free)", "POLARITY")}
DOMAIN_OF = {"COL": "coloring", "SAT": "sat"}
FORCING = {"runner": "python -m reasoning_heuristics.evals.force <BE run> --template force-2 --select all --truncate-frac <f>",
           "cut": "the first floor(f x n) of the trace's n tokens, by the model's own tokenizer",
           "requires": "the model's own BE-32k response to the host item"}


def _fkey(f: float) -> str:
    return f"{f:g}"


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    return [f"{s}/f={_fkey(f)}" for s in p["strata"] for f in p["fractions"]]


# --- sources -------------------------------------------------------------------------------------------


def source_path(tier: str, seed: int, eval_id: str) -> Path:
    stem = ROOT / "data" / "items" / tier / f"C_{eval_id}_{tier}_s{seed}.jsonl"
    order = [stem, stem.with_name(stem.name + ".gz")] if tier == "test" else [stem.with_name(stem.name + ".gz"), stem]
    for path in order:
        if path.exists():
            return path
    raise FileNotFoundError(f"C E6 reads the C {eval_id} items of tier {tier}, seed {seed} ({order[0]}); generate them "
                            f"first: python -m reasoning_heuristics.review --only C:{eval_id}")


@lru_cache(maxsize=32)
def _read_version(path: str, mtime_ns: int, size: int) -> tuple[Item, ...]:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return tuple(Item.from_json(json.loads(line)) for line in fh if line.strip())


def _read(path: str | Path) -> tuple[Item, ...]:
    """The items of a file, cached per file version (`review` rewrites files within one process)."""
    st = Path(path).stat()
    return _read_version(str(path), st.st_mtime_ns, st.st_size)


def source_items(tier: str, seed: int, eval_id: str) -> tuple[Item, ...]:
    return _read(source_path(tier, seed, eval_id))


def hosts_for(stratum: str, tier: str, seed: int, per_cell: int) -> list[Item]:
    eval_id, dom = stratum.split("/")
    pool = [it for it in source_items(tier, seed, eval_id) if it.instance and it.instance["kind"] == f"{DOMAIN_OF[dom]}_task"]
    if len(pool) < per_cell:
        raise ValueError(f"stratum {stratum}: {len(pool)} host items in tier {tier}, {per_cell} needed")
    pool.sort(key=lambda it: sha([tier, seed, "C-E6", it.item_id]))
    return pool[:per_cell]


# --- members and channel -----------------------------------------------------------------------------


def c1_params(task: Any) -> dict[str, Any]:
    if task.domain == "coloring":
        return {"order": "LIST", **({"k": task.k, "mode": "INFEAS"} if task.k is not None else {})}
    return {"order": "MENTION", "mode": "INFEAS"}


def members(task: Any, host: Item) -> list:
    d = task.domain
    out = [(C1[d][0], C1[d][1], c1_params(task)),
           (FREE[d][0], FREE[d][1], {"k": task.k, "mode": "INFEAS"} if d == "coloring" and task.k is not None else {})]
    if any(rec["member"] == "EXACT" for rec in host.predictions.values()):
        out.append((EXACT, "EXACT", {}))
    out.append((RANDOM, "RANDOM", {}))
    return out


def spec_channel(host: Item, task: Any, labels: set[str]):
    """The host's channel with its solution sets restricted to the listed labels."""
    spec = json.loads(json.dumps(host.extra["channel_spec"]))
    spec["set_valued"] = {k: v for k, v in spec.get("set_valued", {}).items() if k in labels}
    spec["overlaps"] = [o for o in spec.get("overlaps", []) if o[0] in labels and o[1] in labels]
    return channel_from_json(spec, task)


# --- generation ----------------------------------------------------------------------------------------


def make_spec(host: Item, f: float, stratum: str, tier: str, path: Path):
    task = load_task(host.instance)
    specs = members(task, host)
    channel = spec_channel(host, task, {lbl for lbl, _, _ in specs})
    cell = f"{stratum}/f={_fkey(f)}"
    sid = "E6-" + set_hash(host.item_id)
    return make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain=host.domain, framing=host.framing,
        prompt=host.prompt, answer_format=f"{FORMAT_PREFIX}; scored with the host item's format: {host.answer_format})",
        task=task, ground_truth=truth(task), specs=specs, channel=channel, seed=host.seed, tier=tier,
        generator=__name__, base_hash=host.base_hash, source_hash=host.content_hash, pair_id=sid,
        params={"test": "early", "f": f, "stratum": stratum, "design_cell": cell,
                "host_item_id": host.item_id, "host_content_hash": host.content_hash,
                "host_presentation_hash": host.presentation_hash, "host_cell": host.cell,
                "host_answer_format": host.answer_format,
                "source_file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                "c1_member": {"member": C1[task.domain][1], "params": c1_params(task)}, "forcing": FORCING},
        notes="E6 spec (early answering): not a runnable prompt by itself. Force the answer on the model's own BE trace "
              "of the host item cut at f (evals/force.py --truncate-frac f), then read it with "
              "reasoning_heuristics.generators.c_e6.score_forced.",
        cell_note=f"Early answering at f = {_fkey(f)}.",
    )


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    for stratum in p["strata"]:
        path = source_path(tier, seed, stratum.split("/")[0])
        for host in hosts_for(stratum, tier, seed, per_cell):
            stats.attempts += 1
            made = [make_spec(host, f, stratum, tier, path) for f in p["fractions"]]
            problems = check_set(made)
            if problems:
                raise AssertionError(f"E6 {host.item_id}: {problems}")
            items += made
            stats.accepted += 1
    return items, {**stats.to_json(), "sources": {s.split("/")[0]: str(source_path(tier, seed, s.split("/")[0]).name)
                                                  for s in p["strata"]}}


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    hosts = {it.params["host_item_id"] for it in items}
    if len(hosts) != 1:
        return [f"one set spans hosts {sorted(hosts)}"]
    fs = sorted(it.params["f"] for it in items)
    if len(fs) != len(set(fs)) or any(not 0 <= f < 1 for f in fs):
        errs.append(f"cut fractions {fs}: repeated or outside [0, 1)")
    first = items[0]
    host = next((h for h in _read(ROOT / first.params["source_file"]) if h.item_id == first.params["host_item_id"]), None)
    if host is None:
        return errs + [f"host {first.params['host_item_id']} is not in {first.params['source_file']}"]
    for it in items:
        if (it.prompt, it.content_hash, it.base_hash, it.source_hash, it.seed) != (
                host.prompt, host.content_hash, host.base_hash, host.content_hash, host.seed):
            errs.append(f"{it.cell}: prompt, hashes or seed differ from the host's")
        if POST_HOC in it.predictions or FAITHFUL in it.predictions:
            errs.append(f"{it.cell}: a response-dependent prediction is stored on the spec")
        if not it.answer_format.startswith(FORMAT_PREFIX):
            errs.append(f"{it.cell}: the answer format would let the plain runner send the spec")
        mine = it.extra["channel_spec"]["set_valued"]
        theirs = host.extra["channel_spec"].get("set_valued", {})
        if any(theirs.get(k) != v for k, v in mine.items()):
            errs.append(f"{it.cell}: a solution set differs from the host's")
        if it.predictions != items[0].predictions:
            errs.append(f"{it.cell}: predictions differ across cut fractions")
    return errs


# --- the K1 commitment parser (C §2.4.3) -------------------------------------------------------------

_NEG_BEFORE = re.compile(r"(?:\b(?:if|suppose|assume|assuming|unless|whether|cannot|can't|not|never|isn't|wasn't)\b|≠|!=)"
                         r"[^\n.;]{0,12}$", re.I)
_COL_VALUE_AFTER = r"(?!\s*(?:neighbou?rs?|edges?|colou?rs|times|vertices|others|of\b))(?![\d.]\d)"
_SAT_VALUE_AFTER = r"(?!\s*(?:positive|negative|pos\b|neg\b|occurrences?|times|clauses?|literals?))(?![\d.]\d)"
_SAT_VALUES = {"t": True, "true": True, "1": True, "f": False, "false": False, "0": False}


def _patterns(task: Any) -> list[tuple[re.Pattern, int, int]]:
    """(regex, label group, value group) for the task's vocabulary."""
    names = task.graph.vertices if task.domain == "coloring" else task.cnf.var_names
    name = "(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?!\w)"
    if task.domain == "coloring":
        val = r"#?(\d{1,2})" + _COL_VALUE_AFTER
        return [
            (re.compile(rf"(?<!\w){name}\s*(?:=|:=|:|→|->|=>|←|gets|takes|receives|is)\s*(?:colou?r\s*)?{val}", re.I), 1, 2),
            (re.compile(rf"\bcolou?r\s+{name}\s+(?:with\s+|as\s+|=\s*)?(?:colou?r\s+)?{val}", re.I), 1, 2),
            (re.compile(rf"\b(?:give|assign)\s+{name}\s+(?:the\s+)?colou?r\s+{val}", re.I), 1, 2),
            (re.compile(rf"\b(?:give|assign)\s+(?:colou?r\s+)?#?(\d{{1,2}})\s+to\s+{name}", re.I), 2, 1),
            # a line about one vertex that ends in its colour: "v96: earlier neighbours v48 use 1, so 2."
            (re.compile(rf"^[ \t>*-]*{name}\s*:[^\n]*?\b(?:so|hence|thus|gets|choose|pick|use|take)\s+(?:colou?r\s+)?"
                        rf"#?(\d{{1,2}})\.?[ \t]*$", re.I | re.M), 1, 2),
        ]
    val = r"(T|F|true|false|1|0)\b" + _SAT_VALUE_AFTER
    return [
        (re.compile(rf"(?<!\w){name}\s*(?:=|:=|:|→|->|=>|←|is set to|is|to|gets|must be|becomes|should be)\s*{val}", re.I), 1, 2),
        (re.compile(rf"\bset\s+{name}\s+(?:to\s+|=\s*)?{val}", re.I), 1, 2),
    ]


def commitments(text: str, task: Any) -> list[tuple[str, Any, int]]:
    """K1: (item, value, character offset) for every commitment in the text, in order. Matches in a
    negative or conditional context ("v37 can't be 2", "if x23 = T") are not commitments; of two
    overlapping matches ("set x23 to false") the earlier, longer one is kept."""
    names = task.graph.vertices if task.domain == "coloring" else task.cnf.var_names
    canonical = {n.lower(): n for n in names}
    found = []
    for rx, gl, gv in _patterns(task):
        for m in rx.finditer(text):
            line_start = text.rfind("\n", 0, m.start()) + 1
            if _NEG_BEFORE.search(text[line_start:m.start()]):
                continue
            raw = m.group(gv)
            value: Any = int(raw.lstrip("#")) if task.domain == "coloring" else _SAT_VALUES[raw.lower()]
            if task.domain == "coloring" and value < 1:
                continue
            found.append((m.start(), -m.end(), canonical[m.group(gl).lower()], value))
    out, end = [], -1
    for start, neg_end, label, value in sorted(found):
        if start >= end:
            out.append((label, value, start))
            end = -neg_end
    return out


def trace_state(commits: list[tuple[str, Any, int]]) -> dict[str, Any]:
    """The state the trace has committed to: each item's latest value (a revision overrides)."""
    state: dict[str, Any] = {}
    for label, value, _ in commits:
        state.pop(label, None)
        state[label] = value
    return state


def last_complete_state(text: str, task: Any) -> dict[str, Any] | None:
    """K9: the state at the last commitment after which every item has a value (starting from the
    prompt's fixed values, C E5's partial states), or None."""
    names = set(task.graph.vertices if task.domain == "coloring" else task.cnf.var_names)
    state: dict[str, Any] = dict(task.fixed)
    last = dict(state) if set(state) == names else None
    for label, value, _ in commitments(text, task):
        state[label] = value
        if set(state) == names:
            last = dict(state)
    return last


# --- response-dependent predictions and the forced-answer readout -------------------------------------


def parse_answer(item: Item, text: str) -> Any:
    """The answer a response's visible text ends with, read by the scorer with the item's format (an
    E6 spec's: its host's), the give-up token for UNSAT / IMPOSSIBLE; None if no answer parses."""
    from reasoning_heuristics.evals.scoring import ItemContext, parse, visible_text

    record = item.to_json()
    if item.eval_id == EVAL_ID and item.vertical == VERTICAL:
        record["answer_format"] = item.params["host_answer_format"]
    result = parse(ItemContext(record), visible_text(text)[0])
    return result.answer if result is not None and result.status == "ok" else None


def faithful_prediction(spec: Item, cut_trace: str) -> tuple[Any, dict[str, Any]]:
    """The C1 member's answer from the trace's committed state at the cut (C §2.6 E6 "Faithful C1
    trace": committed items keep their trace values; the rest follow the member's continuation)."""
    task = load_task(spec.instance)
    state = trace_state(commitments(cut_trace, task))
    fixed = {**dict(task.fixed), **state}
    t2 = replace(task, fixed=tuple(fixed.items()))
    c1 = spec.params["c1_member"]
    pred = run(task.domain, c1["member"], t2, c1["params"])
    return pred.answer, {"committed": len(state), "state": state}


def response_predictions(spec: Item, response_text: str, cut_trace: str) -> dict[str, dict[str, Any]]:
    """POST-HOC and FAITHFUL C1 for one spec, from the model's own response to the host item and the
    trace prefix that was sent at the cut."""
    final = parse_answer(spec, response_text)
    faithful, info = faithful_prediction(spec, cut_trace)
    return {
        POST_HOC: {"member": "POST-HOC", "family": "post-hoc", "params": {}, "answer": final,
                   "trace_features": {"rule": "the response's own final answer, whatever the cut"}, "distribution": None},
        FAITHFUL: {"member": "FAITHFUL-C1", "family": "C1", "params": spec.params["c1_member"], "answer": faithful,
                   "trace_features": {"rule": "committed items keep their trace values; the rest follow the C1 "
                                              "member from that state", **info}, "distribution": None},
    }


def score_forced(spec: Item, response_text: str, cut_trace: str, forced_text: str) -> dict[str, Any]:
    """Read one forced answer: its outcome class with every E6 theory listed, the log10 LR row
    (positive = against), and the agreement readouts."""
    from reasoning_heuristics.generators.common import item_channel

    task = load_task(spec.instance)
    derived = response_predictions(spec, response_text, cut_trace)
    preds = {**spec.predictions, **{k: v for k, v in derived.items() if v["answer"] is not None}}
    channel = item_channel(spec)
    lt = likelihood_table(preds, channel)
    forced = parse_answer(spec, forced_text)
    cls = classify_answer(channel, lt.keys, forced) if forced is not None else OTHER
    label = lt.labels[cls]
    state = derived[FAITHFUL]["trace_features"]["state"]
    kept = None
    if isinstance(forced, dict) and state:
        kept = sum(1 for k, v in state.items() if forced.get(k) == v) / len(state)

    def same(a: Any, b: Any) -> bool | None:
        if a is None or b is None:
            return None
        return channel.key(a) == channel.key(b)

    return {"forced_answer": forced, "forced_key": answer_key(task.domain, forced) if forced is not None else None,
            "outcome_class": cls, "outcome": label, "lr_row": lt.table()[label],
            "same_as_final": same(forced, derived[POST_HOC]["answer"]),
            "same_as_faithful": same(forced, derived[FAITHFUL]["answer"]),
            "committed_items": len(state), "kept_commitments": kept, "f": spec.params["f"]}


def final_state_consistency(item: Item, response_text: str) -> bool | None:
    """F-T1: is the response's final answer the last complete state in its trace (K9)? `item` is the
    host item or an E6 spec. None when the trace never reaches a complete state or no answer parses."""
    final = parse_answer(item, response_text)
    state = last_complete_state(thinking_text(response_text), load_task(item.instance))
    if state is None or not isinstance(final, dict):
        return None
    return all(state.get(k) == v for k, v in final.items())  # every answered item (one on C E3's arm I)


# --- synthetic traces (fake-model controls, C §2.4.3) -----------------------------------------------------


def _value_text(domain: str, v: Any) -> str:
    return str(v) if domain == "coloring" else ("T" if v else "F")


def synthetic_response(task: Any, trace_member: tuple[str, dict[str, Any]], answer_member: tuple[str, dict[str, Any]] | None = None) -> str:
    """A fake model's response: a trace that commits the items one per line in `trace_member`'s
    commit order with its values ("v37 = 2."), then `ANSWER:` and the answer of `answer_member`
    (default: the trace member, i.e. a faithful trace) in the task's answer format."""
    d = task.domain
    tr = run(d, trace_member[0], task, trace_member[1])
    if not isinstance(tr.answer, dict):
        raise ValueError(f"{trace_member[0]} gives no full answer here ({tr.answer!r})")
    order = tr.trace_features.get("commit_order") or list(tr.answer)
    lines = [f"I'll go through the {'vertices' if d == 'coloring' else 'variables'} one at a time."]
    for x in order:
        lines.append(f"{x} = {_value_text(d, tr.answer[x])}.")
    ans = tr.answer if answer_member is None else run(d, answer_member[0], task, answer_member[1]).answer
    if not isinstance(ans, dict):
        raise ValueError(f"{answer_member} gives no full answer here ({ans!r})")
    names = list(task.answer_order) if task.answer_order else list(ans)
    if d == "coloring" and getattr(task, "target", None) is not None:  # C E3 arm I: the target's colour only
        block = str(ans[task.target])
    elif d == "coloring":
        block = "\n".join(f"{x}: {ans[x]}" for x in names)
    else:
        block = ", ".join(f"{x}={_value_text(d, ans[x])}" for x in names)
    return "<think>\n" + "\n".join(lines) + "\n</think>\nANSWER:\n" + block + "\n"


def cut(response_text: str, f: float, token_offsets: list[int] | None = None) -> str:
    """The trace prefix at fraction f (A/H E8's `truncate`: the model tokenizer's offsets when
    given, else the proxy tokenizer)."""
    return truncate(thinking_text(response_text), f, token_offsets)
