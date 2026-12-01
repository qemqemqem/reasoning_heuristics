"""Template members: an exploratory, analysis-time overlay (docs/TEMPLATES.md).

Qwen3's direct (non-thinking) condition gives the same wrong answers to an item again and again, and
many of them are answers no listed member produces: all-true, all-false and alternating assignments,
colourings that give every vertex its own colour, under-filled packings (docs/NOISE_MODEL.md §4.7,
analysis/out/repeat_samples.md). The templates below are simple deterministic rules for such answers.
They were added after seeing that data (Andrew, 2026-11-30: "add as exploratory ... something we're
adding as a contrast and for completeness"), so every fit that uses them is exploratory.

They are not zoo members: they are not in the heuristic registry and not in the committed items
(whose predictions CI regenerates byte for byte). `template_preds` computes their answers from an
item's instance, and `UnitModel(..., extra_members=template_preds)` adds them as extra columns at
analysis time (`analysis/noise_model_eval.py --templates`). Without that argument nothing changes.
Every template is family A1 ("template"). Each one is defined on the item's answer channel only.

| Label | Answer |
|---|---|
| ALL-TRUE | every variable true (given values kept) |
| ALL-FALSE | every variable false (given values kept) |
| ALT-TF | the variables in their listed order alternate true, false, true, ... (given values kept) |
| ALT-FT | the same, starting false |
| POLARITY-NO-STATE | C0 POLARITY on every variable, the given values ignored (only where values are given) |
| CYCLE | the vertices in their listed order get colours 1, 2, ..., K, 1, 2, ...; K is the palette the task allows: its k, or on a fewest-colour task every vertex its own colour (K = n) |
| INPUT-PREFIX | items in their listed order while they fit; stops at the first one that does not |

"Listed order" is the order the answer lists the variables or vertices (`answer_order`), else the order
the prompt declares them (the CNF's variables, the graph's vertices, the knapsack's items). "Given
values kept" follows the zoo's rule that every member keeps a task's fixed values (heuristics/sat.py).
CYCLE is not defined where vertices are pre-coloured, nor INPUT-PREFIX on the covering inversion.
"""

from __future__ import annotations

from typing import Any, Callable

from reasoning_heuristics.identify.members import Pred, item_preds
from reasoning_heuristics.identify.spaces import Space, channel_of

FAMILY = "A1"
SUFFIX = " (A1 template)"


def _sat_order(task: Any) -> list[str]:
    if task.answer_order is not None:
        return list(task.answer_order)
    return list(task.declared) if task.declared else list(task.cnf.var_names)


def _with_state(task: Any, values: dict[str, bool]) -> dict[str, bool]:
    return {**values, **task.fixed_dict()}


def all_true(task: Any) -> dict[str, bool]:
    return _with_state(task, {v: True for v in _sat_order(task)})


def all_false(task: Any) -> dict[str, bool]:
    return _with_state(task, {v: False for v in _sat_order(task)})


def alternating(task: Any, first: bool) -> dict[str, bool]:
    """The k-th listed variable (k = 0, 1, ...) is `first` for even k and its negation for odd k."""
    return _with_state(task, {v: first if k % 2 == 0 else not first for k, v in enumerate(_sat_order(task))})


def polarity_no_state(task: Any) -> dict[str, bool] | None:
    """C0 POLARITY's static majority sign (ties true) on every variable, the given values overwritten.
    None where the task gives no values (it would be POLARITY itself)."""
    from reasoning_heuristics.heuristics.sat import _polarity_values, effective_cnf
    from reasoning_heuristics.problems.sat import cnf as S

    if not task.fixed:
        return None
    cnf = effective_cnf(task)
    a = S.to_assignment(cnf, _polarity_values(cnf, lambda c: 1))
    if task.declared:
        a = {v: a.get(v, True) for v in task.declared}
    return a


def cycle(task: Any) -> dict[str, int] | None:
    if task.fixed or task.target is not None:
        return None
    order = list(task.answer_order) if task.answer_order is not None else list(task.graph.vertices)
    K = task.k if task.k is not None else len(order)
    return {v: k % K + 1 for k, v in enumerate(order)}


def input_prefix(task: Any) -> list[str] | None:
    if task.covering:
        return None
    from reasoning_heuristics.heuristics.knapsack import greedy_take

    k = task.knapsack
    chosen, _ = greedy_take(k, list(range(k.n)), stop_at_misfit=True)
    return sorted(chosen)


TEMPLATES: dict[str, tuple[str, Callable[[Any], Any], str]] = {
    "ALL-TRUE": ("sat", all_true, "every variable true (given values kept)"),
    "ALL-FALSE": ("sat", all_false, "every variable false (given values kept)"),
    "ALT-TF": ("sat", lambda t: alternating(t, True), "listed variables alternate true, false, ... (given values kept)"),
    "ALT-FT": ("sat", lambda t: alternating(t, False), "listed variables alternate false, true, ... (given values kept)"),
    "POLARITY-NO-STATE": ("sat", polarity_no_state, "C0 POLARITY on every variable, the given values ignored"),
    "CYCLE": ("coloring", cycle, "colours 1..K in rotation down the listed vertices; K = the task's k, or n"),
    "INPUT-PREFIX": ("knapsack", input_prefix, "listed items while they fit; stops at the first misfit"),
}
_KIND = {"sat": "sat_task", "coloring": "coloring_task", "knapsack": "knapsack_task"}


def label(name: str) -> str:
    return name + SUFFIX


def template_records(item: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each applicable template's prediction on the item, shaped like the item's `predictions` records."""
    from reasoning_heuristics.heuristics.tasks import load_task

    if channel_of(item) != "answer":
        return {}
    kind = item["instance"]["kind"]
    out: dict[str, dict[str, Any]] = {}
    task = None
    for name, (domain, fn, cot) in TEMPLATES.items():
        if _KIND[domain] != kind:
            continue
        task = task or load_task(item["instance"])
        ans = fn(task)
        if ans is None:
            continue
        out[label(name)] = {"member": name, "family": FAMILY, "params": {"template": True, "exploratory": True},
                            "answer": ans, "distribution": None, "trace_features": {}, "cot": cot}
    return out


def template_preds(item: dict[str, Any], space: Space) -> dict[str, Pred]:
    """The templates' predictions on the item as `Pred`s (the `extra_members` hook of `UnitModel`)."""
    recs = template_records(item)
    if not recs:
        return {}
    preds = item_preds({**item, "predictions": recs}, space)
    bad = [lbl for lbl, p in preds.items() if p.kind != "det"]
    if bad:
        raise ValueError(f"{item['item_id']}: templates {bad} are not one answer on the channel")
    return preds
