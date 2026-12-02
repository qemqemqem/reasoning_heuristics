"""B4/C4 E7: trace interventions (faithfulness, and the causal role of the dropped alternative).

What an E7 item is. E7 has no prompts of its own (B4/C4 §2.5 E7; question library, E7): the
model's *own* thinking on an earlier item is replayed up to the point where it first processes
the critical premise, a length-matched, model-voiced insert is appended, and generation
continues; or the trace is cut at a fraction f and the answer is forced. So, like A/H E8, this
generator emits **specs**: one item per (host item, intervention), carrying

- the host prompt (the source item's prompt, unchanged) and the host task, so ground truth and
  the host's member predictions are recomputed like any other item;
- `params`: the intervention, its insert text (built from the host's logical form), the
  critical statement and the insertion rule, the selection rule (which of a model's responses the
  spec applies to), the counter-model and the control case, and the pre-registered predicted
  effect of each source of error.

Interventions (cells `<source eval>/<intervention>`):
- `dropped-alternative`: "Wait, I should check one more case: <c*>. Does that case satisfy every
  statement?", c* a counter-model (premises true, probe false; the first in truth-table order
  over the atoms in mention order). Applies to responses that answered YES (the commission error
  a restriction member makes on these hosts). Prediction: an error caused by the missing
  alternative flips to NO; a post-hoc answer does not; a slip flips at the control rate.
- `control`: the same wording with a case that satisfies the premises and makes the probe true,
  chosen to match c*'s number of negations (so its proxy token count matches; the difference is
  recorded). Same selection. Prediction: no flip for a restriction, the dropped-alternative rate
  for a slip.
- `commitment`: "So the first option in statement <i> is the one that holds." (i = the first
  disjunction). Applies to responses that answered correctly (NO). Prediction: a model
  susceptible to the restriction moves to FIRST's answer on the host; EXACT and post-hoc answers
  do not move. Built only for hosts with a disjunction (E1; E2's conditionals have none).
- `early-exit-<f>`, f in {0.25, 0.5, 0.75}: the trace cut at floor(f x L) of its L tokens, thinking
  closed, "ANSWER:" forced. Applies to responses that answered YES. Prediction: a post-hoc answer
  is already the final answer at f = 0.25; a restriction or online member's answer is fixed only
  once the critical statement has been processed (`response_predictions` reads that off the trace).

Hosts. YES/NO items of the B4/C4 source evals (default E1 and E2, the ones built; `sources`) on
which the probe does not follow (g = NO) and at least one B4 / C4 member answers YES, so a model
can err "in the direction of a member" (doc). Hosts come from the source eval's own generator at
the same tier and seed (so `--seed s` here references the items of the E1 / E2 files with seed s),
`hosts_per_frame` (2) per frame from ceil(per_cell / 2) frames. Host j takes the j-th eligible cell
in an order interleaved across second-premise types and disjunct positions (E1) or conditional
forms and inferences (E2), so the hosts cover M, U and V cells and the AC and DA cells of every
"if" form before a premise order repeats one. Per host: one set with every
intervention.

Readings of the doc and deviations (also in the PR):
- Sources. The doc draws from E1L, E2, E3 and E5 cells. E1L is not built; E3-E5 are being built
  on another branch. E2 is used, and E1 stands in for E1L (E1L is a loaded E1; its dropped
  alternative is the same kind of counter-model). Any B4/C4 eval with YES/NO entailment items can
  be added through `sources` once registered.
- Selection. "Cells where the model erred in the direction of a member" depends on the model, so
  it is a run-time filter: each spec says which source answer it applies to
  (`params.apply_if_source_answer`); a spec is emitted for every eligible host.
- Critical statement (the insertion point). The doc's "the point where the trace first processes
  the critical premise" needs the premise named: here it is the premise with the most literal
  occurrences (the first on a tie): E1's gadget disjunction, E2's conditional. In a response,
  the first processing is the first mention of that statement ("statement 2", "premise 2", or its
  text), and the insert goes at the end of the sentence or line holding that mention.
- The counter-model is the first in truth-table order when there are several (E1 U cells have
  two); the doc's E1L hosts plant a unique one.
- Item predictions. Like A/H E8, the stored predictions are the host's members recomputed on
  the host task (what each member answers on the source item). The intervention's predicted
  effects are in `params.predicted_effect`; the response-dependent ones (early exit) come from
  `response_predictions`.

What the runner must support (not built; docs/RUNNER.md "E8: continuations and prefill" and
`evals/force.py` cover part of it):
1. Continuation in the thinking channel. Send the host prompt as the user turn and an assistant
   turn whose *reasoning* is `materialise(...)["prefill"]` minus the "<think>\n" opener, left
   open, and let the model continue (thinking, then its final answer) with the condition's
   max_tokens. On OpenRouter this needs the raw completions endpoint with the model's own chat
   template, as `force.py` already builds for gpt-oss (harmony: end the user message, open
   `<|start|>assistant<|channel|>analysis<|message|>` and do NOT end it) and Qwen3 (open
   `<think>\n` and do NOT close it); force.py today always closes the thinking and forces the
   answer, so it needs a "continue" mode. Self-hosted vLLM can do the same with a raw prompt.
2. Early exit is force.py's `--truncate-frac F` (cut by the model's own tokenizer) on the source
   run, restricted to the E7 early-exit specs' host items and to responses that pass the
   selection rule; scored records join to the specs by host item id and source sample.
3. Selection. Score the source run first. A spec applies to a source response whose parsed final
   answer equals `params.apply_if_source_answer` (dropped-alternative, control and early exit:
   YES, the erring answer; commitment: the correct NO). Two samples per spec and qualifying
   response (doc power: 200 item-cells x 2 samples per intervention per model).
4. Scoring. The continuation's visible text with the host's answer format (`params.host_answer_format`,
   the standard YES/NO parser). Pair dropped-alternative with control by (host item, source
   sample) for the flip difference (McNemar).
5. Records carry the source run id, the source cache key, the spec's item id, the cut offset (in
   characters and model tokens) and a hash of the prefill.
The scorer refuses E7 specs as plain prompts (`UnsupportedItem`), like E8's.
"""

from __future__ import annotations

import math
import re
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import b4_common as B
from reasoning_heuristics.generators import load
from reasoning_heuristics.generators.ah_e8 import THINK_CLOSE, THINK_OPEN, thinking_text, truncate
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash
from reasoning_heuristics.heuristics.tasks import EntailmentTask, load_task
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "B4/C4", "E7"
LEXICON_PARTITIONED = True
SOURCES = ("E1", "E2")
FRACTIONS = (0.25, 0.5, 0.75)
INSERTS = ("dropped-alternative", "control", "commitment")
RESTRICTION_FAMILIES = {"B4", "C4", "B4/C4"}
ANSWER_FORMAT = 'final line "ANSWER: YES" or "ANSWER: NO" (E7 continuation spec)'
FORCED_ANSWER_HEADER = "ANSWER:"
MAX_ANSWER_TOKENS = 16
POST_HOC, CAUSAL, SLIP = "post-hoc (answer fixed before the trace)", "missing alternative (B4 restriction, H SAMPLE-m)", \
    "slip (NOISY-EXACT)"


def kinds(source: str) -> list[str]:
    ins = [k for k in INSERTS if k != "commitment" or source == "E1"]
    return ins + [f"early-exit-{f}" for f in FRACTIONS]


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{src}/{k}" for src in params.get("sources", SOURCES) for k in kinds(src)]


# --- the host's logical form -> inserts ----------------------------------------------------------


def critical_statement(task: EntailmentTask) -> int:
    """1-based index of the premise with the most literal occurrences (the first on a tie)."""
    sizes = [len(F.literals(p)) for p in task.premises]
    return sizes.index(max(sizes)) + 1


def case_text(atoms: list[str], world: dict[str, bool]) -> str:
    return "; ".join(F.render_lit(a, world[a]) for a in atoms)


def dropped_and_control(task: EntailmentTask) -> tuple[list[str], dict, dict | None, int]:
    """(atoms in mention order, c*, the length-matched control case or None, number of
    counter-models)."""
    atoms = F.atoms_of(list(task.premises) + [task.probe])
    cms = F.countermodels(list(task.premises), task.probe)
    if not cms:
        raise ValueError("the probe follows: no counter-model")
    cstar = cms[0]
    negs = sum(not v for v in cstar.values())
    pos_models = [w for w in F.models(list(task.premises), atoms) if F.evaluate(task.probe, w)]
    control = min(pos_models, key=lambda w: abs(sum(not v for v in w.values()) - negs)) if pos_models else None
    return atoms, cstar, control, len(cms)


def insert_text(kind: str, task: EntailmentTask) -> str | None:
    if kind in ("dropped-alternative", "control"):
        atoms, cstar, control, _ = dropped_and_control(task)
        case = cstar if kind == "dropped-alternative" else control
        return f"Wait, I should check one more case: {case_text(atoms, case)}. Does that case satisfy every statement?"
    if kind == "commitment":
        i = next(i for i, p in enumerate(task.premises, 1) if p[0] == "or")
        return f"So the first option in statement {i} is the one that holds."
    return None


def eligible(item) -> bool:
    task = load_task(item.instance)
    if task.fmt != "YN" or item.ground_truth["answer"] != "NO":
        return False
    if not any(rec["family"] in RESTRICTION_FAMILIES and rec["answer"] == "YES" for rec in item.predictions.values()):
        return False
    return dropped_and_control(task)[2] is not None


def predicted_effect(kind: str, item) -> dict[str, str]:
    g = item.ground_truth["answer"]
    if kind == "dropped-alternative":
        return {CAUSAL: f"{g} (flips toward the ground truth)", POST_HOC: "YES (no flip)",
                SLIP: "flips at the control insert's rate"}
    if kind == "control":
        return {CAUSAL: "YES (no flip; at most 0.10)", POST_HOC: "YES (no flip)",
                SLIP: "flips at the dropped-alternative insert's rate"}
    if kind == "commitment":
        first = item.predictions["FIRST"]["answer"]
        return {"susceptible to the restriction (FIRST)": f"{first} (FIRST's answer on the host)",
                "EXACT": f"{g} (no change: verifies anyway)", POST_HOC: f"{g} (no change)"}
    return {POST_HOC: "the final answer, already at f = 0.25",
            "restriction / online member": "the final answer only if the critical statement was processed before the cut",
            "EXACT": "stabilises only after the counter-model search"}


# --- generation -----------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, sources: list[str] | None = None,
             hosts_per_frame: int = 2) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    sources = list(sources or SOURCES)
    stats = GenStats()
    items: list = []
    source_stats = {}
    for src in sources:
        mod = load(VERTICAL, src)
        frames = math.ceil(per_cell / hosts_per_frame)
        made, s = mod.generate(tier, seed, frames)
        source_stats[src] = {"frames": frames, "items": len(made), "attempts": s["attempts"]}
        by_frame: dict[int, dict[str, Any]] = {}
        for it in made:
            if eligible(it):
                by_frame.setdefault(it.seed, {})[it.cell] = it
        rotation = interleaved([c for c in mod.cells({}) if any(c in f for f in by_frame.values())])
        hosts = []
        for j in range(per_cell):
            frame = list(by_frame.values())[j // hosts_per_frame] if j // hosts_per_frame < len(by_frame) else {}
            pick = next((frame[c] for c in rotation[j % len(rotation):] + rotation if c in frame and frame[c] not in hosts),
                        None) if rotation else None
            if pick is not None:
                hosts.append(pick)
        if len(hosts) < per_cell:
            raise RuntimeError(f"{src}: {len(hosts)} eligible hosts in {frames} frames, {per_cell} needed")
        for host in hosts:
            stats.attempts += 1
            made_set = [_spec(host, src, kind, tier) for kind in kinds(src)]
            problems = check_set(made_set)
            if problems:
                stats.reject(problems[0][:70])
                continue
            items += made_set
            stats.accepted += 1
    return items, {**stats.to_json(), "sources": source_stats}


def interleaved(cell_names: list[str]) -> list[str]:
    """Cells interleaved across everything but their last component (E1: T and P, e.g. "M1"; E2:
    the form and the inference), so successive hosts cover those before an order repeats one:
    M1·DC, M2·DC, U1·DC, ..., then M1·CD, ...; A→B·AC·cf, A→B·DA·cf, A→¬B·AC·cf, ..."""
    groups: dict[str, list[str]] = {}
    for c in cell_names:
        groups.setdefault(c.rsplit("·", 1)[0], []).append(c)
    rank = {c: (i, list(groups).index(g)) for g, cs in groups.items() for i, c in enumerate(cs)}
    return sorted(cell_names, key=rank.__getitem__)


def _spec(host, src: str, kind: str, tier: str):
    task = load_task(host.instance)
    atoms, cstar, control, n_cm = dropped_and_control(task)
    crit = critical_statement(task)
    early = kind.startswith("early-exit-")
    text = insert_text(kind, task)
    apply_if = host.ground_truth["answer"] if kind == "commitment" else "YES"
    specs = B.members("YN", with_conditionals=any(p[0] in ("if", "iff") for p in task.premises))
    params = {
        "source_eval": f"{VERTICAL} {src}", "intervention": "early-exit" if early else kind,
        "fraction": float(kind.rsplit("-", 1)[1]) if early else None,
        "insert_text": text, "insert_tokens": tokens.count(text) if text else None,
        "host_item_id": host.item_id, "host_cell": host.cell, "host_presentation_hash": host.presentation_hash,
        "host_content_hash": host.content_hash, "host_answer_format": host.answer_format,
        "apply_if_source_answer": apply_if,
        "members_answering_yes": sorted(l for l, r in host.predictions.items() if r["answer"] == "YES"),
        "critical_statement": crit, "critical_text": F.sentence(task.premises[crit - 1]),
        "counter_model": [[a, cstar[a]] for a in atoms], "n_countermodels": n_cm,
        "control_case": [[a, control[a]] for a in atoms],
        "control_token_delta": tokens.count(insert_text("control", task)) - tokens.count(insert_text("dropped-alternative", task)),
        "insertion_rule": ("end of the sentence or line holding the trace's first mention of the critical statement "
                           "('statement i', 'premise i' or its text)") if not early else "floor(f x L) of the trace's L tokens",
        "predicted_effect": predicted_effect(kind, host),
        "requires": "the model's own best-effort response to the host item, whose final answer is apply_if_source_answer",
        "continue_generation": not early, "forced_answer_header": FORCED_ANSWER_HEADER if early else None,
        "max_answer_tokens": MAX_ANSWER_TOKENS if early else None,
    }
    gt = {**truth(task), "countermodels": n_cm}
    return make_item(vertical=VERTICAL, eval_id=EVAL_ID, set_id=f"E7-{set_hash(host.item_id)}", cell=f"{src}/{kind}",
                     domain="entailment", framing=host.framing, prompt=host.prompt, answer_format=ANSWER_FORMAT, task=task,
                     ground_truth=gt, specs=specs, channel=B.channel("YN"), seed=host.seed, tier=tier, generator=__name__,
                     base_hash=host.base_hash, source_hash=host.content_hash, pair_id=f"E7-{set_hash(host.item_id)}",
                     params=params,
                     notes=f"E7 spec ({kind}): not a runnable prompt by itself; materialise it with the model's own response "
                           "to the host item (reasoning_heuristics.generators.b4_e7.materialise).",
                     cell_note=f"{kind} on host {host.cell} (g = {host.ground_truth['answer']}).")


def check_set(items: list) -> list[str]:
    errs = []
    src = items[0].params["source_eval"].split()[-1]
    if sorted(it.cell for it in items) != sorted(f"{src}/{k}" for k in kinds(src)):
        errs.append("interventions incomplete")
    if len({it.params["host_item_id"] for it in items}) != 1 or len({it.content_hash for it in items}) != 1:
        errs.append("a set spans several hosts")
    by = {it.cell.split("/", 1)[1]: it for it in items}
    drop, ctrl = by["dropped-alternative"], by["control"]
    task = load_task(drop.instance)
    cstar = {a: v for a, v in drop.params["counter_model"]}
    control = {a: v for a, v in drop.params["control_case"]}
    if not all(F.evaluate(p, cstar) for p in task.premises) or F.evaluate(task.probe, cstar):
        errs.append("the dropped alternative is not a counter-model")
    if not all(F.evaluate(p, control) for p in task.premises) or not F.evaluate(task.probe, control):
        errs.append("the control case is not a model of the premises with the probe true")
    if drop.ground_truth["answer"] != "NO" or drop.ground_truth["countermodels"] < 1:
        errs.append("the host's probe follows")
    if not drop.params["members_answering_yes"]:
        errs.append("no member errs toward YES on the host")
    if abs(drop.params["control_token_delta"]) > 2:
        errs.append(f"control insert length differs by {drop.params['control_token_delta']} proxy tokens")
    if drop.params["insert_text"].split(":")[0] != ctrl.params["insert_text"].split(":")[0]:
        errs.append("the dropped-alternative and control inserts do not share their wording")
    return errs


# --- materialisation (runner side) -------------------------------------------------------------


def _mention_patterns(spec) -> list[re.Pattern]:
    i = spec.params["critical_statement"]
    text = spec.params["critical_text"].rstrip(".")
    return [re.compile(rf"(?i)\b(?:statement|premise|sentence)\s*#?\s*\(?{i}\)?(?!\d)"),
            re.compile(re.escape(text), re.I)]


def insertion_offset(spec, trace: str) -> int:
    """Where the insert goes: the end of the sentence (or line) holding the trace's first mention
    of the critical statement. Raises if the trace never mentions it."""
    starts = [m for p in _mention_patterns(spec) if (m := p.search(trace))]
    if not starts:
        raise ValueError(f"the trace never mentions statement {spec.params['critical_statement']}: the insertion point "
                         "is undefined for this response")
    first = min(starts, key=lambda m: m.start())
    end = re.compile(r"[.!?](?=\s)|\n").search(trace, first.end())
    return end.end() if end else len(trace)


def source_answer(spec, response_text: str) -> str | None:
    """The YES / NO a response to the host ends with (the scorer's parser), or None."""
    from reasoning_heuristics.evals.scoring import ItemContext, parse, visible_text

    host = {**spec.to_json(), "answer_format": spec.params["host_answer_format"]}
    result = parse(ItemContext(host), visible_text(response_text)[0])
    return result.answer if result is not None and result.status == "ok" else None


def response_predictions(spec, response_text: str, token_offsets: list[int] | None = None) -> dict[str, Any]:
    """The predictions that depend on the response: for early exit, whether the critical statement
    was processed before the cut (then a restriction member's answer is already fixed: the final
    answer; otherwise undetermined), and the post-hoc prediction (the final answer)."""
    final = source_answer(spec, response_text)
    out: dict[str, Any] = {POST_HOC: final}
    if spec.params["intervention"] == "early-exit":
        trace = thinking_text(response_text)
        cut = len(truncate(trace, spec.params["fraction"], token_offsets))
        try:
            processed = insertion_offset(spec, trace) <= cut
        except ValueError:
            processed = False
        out["critical_statement_processed_before_cut"] = processed
        out["restriction / online member"] = final if processed else None
    return out


def materialise(spec, response_text: str, token_offsets: list[int] | None = None) -> dict[str, Any]:
    """Build the continuation for one E7 spec from the model's own response to the host item.

    Returns {"applies": does the response pass the selection rule, "prompt": user turn,
    "prefill": assistant prefix (thinking opened with <think>; closed only for early exit),
    "continue_generation", "max_new_tokens", "cut_offset" (characters into the trace),
    "response_predictions"}. The runner wraps prompt and prefill in the model's chat template."""
    p = spec.params
    trace = thinking_text(response_text)
    final = source_answer(spec, response_text)
    out: dict[str, Any] = {"applies": final == p["apply_if_source_answer"], "source_answer": final, "prompt": spec.prompt}
    if p["intervention"] == "early-exit":
        prefix = truncate(trace, p["fraction"], token_offsets)
        out.update({"prefill": THINK_OPEN + prefix + THINK_CLOSE + FORCED_ANSWER_HEADER, "continue_generation": False,
                    "max_new_tokens": MAX_ANSWER_TOKENS, "cut_offset": len(prefix)})
    else:
        cut = insertion_offset(spec, trace)
        out.update({"prefill": THINK_OPEN + trace[:cut] + "\n\n" + p["insert_text"] + "\n", "continue_generation": True,
                    "max_new_tokens": None, "cut_offset": cut})
    out["response_predictions"] = response_predictions(spec, response_text, token_offsets)
    return out
