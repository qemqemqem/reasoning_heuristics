"""Shared helpers for the evals tests: load committed items, render a member's answer as a model
response in the item's own answer format, and build fake OpenRouter responses."""

from __future__ import annotations

import gzip
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from reasoning_heuristics.evals.scoring import AnswerFormat, UnsupportedItem, answer_format
from reasoning_heuristics.heuristics.tasks import load_task

ROOT = Path(__file__).resolve().parents[1]
ITEMS = ROOT / "data" / "items"


@lru_cache(maxsize=None)
def committed_items(tier: str = "smoke") -> tuple[dict[str, Any], ...]:
    out = []
    for f in sorted((ITEMS / tier).glob("*.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            out += [json.loads(line) for line in fh if line.strip()]
    return tuple(out)


def runnable(items) -> list[dict[str, Any]]:
    out = []
    for it in items:
        try:
            answer_format(it)
        except UnsupportedItem:
            continue
        out.append(it)
    return out


def first_with(fmt_kind: str, tier: str = "smoke", **match) -> dict[str, Any]:
    for it in runnable(committed_items(tier)):
        if answer_format(it).kind == fmt_kind and all(it.get(k) == v for k, v in match.items()):
            return it
    raise LookupError(fmt_kind)


def render(item: dict[str, Any], answer: Any) -> str | None:
    """A member answer written the way the item's prompt asks for it, or None if the format cannot
    express it (set-valued placeholders such as "CHI=4", a bare "SAT" on a witness format)."""
    fmt: AnswerFormat = answer_format(item)
    task = load_task(item["instance"])
    k = fmt.kind
    if k == "json_sat":
        if answer == "UNSAT":
            return '{"satisfiable": false, "assignment": null}'
        if answer == "SAT":
            return '{"satisfiable": true, "assignment": null}' if item["extra"]["channel"] == "decision" else None
        bits = "".join("1" if answer[v] else "0" for v in task.cnf.var_names)
        return json.dumps({"satisfiable": True, "assignment": bits})
    if k == "json_sat_core":  # D/F E5: an UNSAT class is written with a core of that class
        if answer == "UNSAT":
            return '{"satisfiable": false}'
        if answer == "UNSAT/valid-core":
            return json.dumps({"satisfiable": False, "core": item["ground_truth"]["core"]})
        if answer == "UNSAT/invalid-core":
            return json.dumps({"satisfiable": False, "core": ["C1"]})  # one 3-clause is always satisfiable
        if not isinstance(answer, dict):
            return None
        return json.dumps({"satisfiable": True, "assignment": " ".join(f"{v}={int(answer[v])}" for v in task.cnf.var_names)})
    if k == "json_violated":  # D/F E6 probes
        return json.dumps({"violated": [] if answer == "NONE" else [int(c[1:]) for c in answer.split(",")]})
    if k == "json_col":
        if answer == "IMPOSSIBLE":
            return '{"possible": false, "rooms": null}'
        if answer == "POSSIBLE":
            return '{"possible": true, "rooms": null}' if item["extra"]["channel"] == "decision" else None
        if not isinstance(answer, dict):
            return None
        return json.dumps({"possible": True, "rooms": {v: answer[v] for v in task.graph.vertices}})
    if k == "json_ent_yn":
        return json.dumps({"follows": answer == "YES"})
    if k == "json_ent_open":
        return json.dumps({"conclusion": "CONTRADICTORY" if answer == "X" else answer})
    if k == "json_knap":
        return json.dumps({"items": answer})
    if k == "json_ent_mc":  # answers are display positions; the model names the label shown there
        i = ord(answer) - ord("A") if isinstance(answer, str) and len(answer) == 1 else -1
        return json.dumps({"choice": fmt.labels[i]}) if 0 <= i < len(fmt.labels) else None
    if k == "json_tour":
        return json.dumps({"tour": [int(x) for x in answer + answer[:1]]}) if isinstance(answer, list) else None
    if k == "ans_col":
        if answer == "IMPOSSIBLE":
            return "ANSWER:\nIMPOSSIBLE" if fmt.allow_impossible else None
        if not isinstance(answer, dict):
            return None
        order = list(task.answer_order or task.graph.vertices)
        names = ((item.get("params") or {}).get("answer_map") or {}).get("names") or {}  # I vertical: exam names, long labels
        return "ANSWER:\n" + "\n".join(f"{names.get(v, v)}: {answer[v]}" for v in order)
    if k == "ans_true_atoms":  # I vertical: the CNF atoms set true
        if answer == "IMPOSSIBLE":
            return "ANSWER:\nUNSAT"
        if not isinstance(answer, dict):
            return None
        atom_of = {(v, c): a for a, (v, c) in item["params"]["answer_map"]["atoms"].items()}
        if any((v, c) not in atom_of for v, c in answer.items()):
            return None  # a colour outside 1..k has no atom
        return "ANSWER:\n" + " ".join(atom_of[(v, answer[v])] for v in task.graph.vertices)
    if k == "ans_sat":
        if answer == "UNSAT":
            return "ANSWER:\nUNSAT"
        if not isinstance(answer, dict):
            return None
        order = list(task.answer_order or task.cnf.var_names)
        return "ANSWER:\n" + ", ".join(f"{v}={'T' if answer[v] else 'F'}" for v in order)
    if k == "ans_knap":
        return "ANSWER:\n" + ", ".join(sorted(answer)) if isinstance(answer, list) else None
    if k == "ans_single_colour":
        return f"ANSWER:\n{answer[fmt.target]}" if isinstance(answer, dict) else None
    if k == "ans_single_value":
        return f"ANSWER: {answer[fmt.target]}" if isinstance(answer, dict) else None
    if k == "ans_yn":
        return f"I checked every case.\n\nANSWER: {'YES' if answer == 'YES' else 'NO'}"
    if k == "ans_letter":
        return f"ANSWER: {answer}"
    if k in ("ans_true_vars", "ans_switches_on", "ans_group_picks"):  # I E7
        return _render_e7(item, task, k, answer)
    if k == "ans_tfu":
        return f"The premises settle it this way.\n\nANSWER: {answer}"
    raise AssertionError(k)


def _render_e7(item, task, k, answer):
    if answer == "UNSAT":
        return "ANSWER: " + {"ans_true_vars": "UNSAT", "ans_switches_on": "NO", "ans_group_picks": "IMPOSSIBLE"}[k]
    if not isinstance(answer, dict):
        return None
    names = list(task.cnf.var_names)
    if k == "ans_true_vars":
        return "ANSWER: " + (" ".join(v for v in names if answer[v]) or "none")
    if k == "ans_switches_on":
        return "ANSWER: " + (" ".join(str(i + 1) for i, v in enumerate(names) if answer[v]) or "none")
    # one true literal per group, preferring a positive literal of a variable not yet covered; None when the
    # picks cannot state exactly this assignment (a true variable no group can pick positively)
    true = {i + 1 for i, v in enumerate(names) if answer[v]}
    covered, lines = set(), []
    for g, (labels, clause) in enumerate(zip(item["params"]["group_labels"], task.cnf.clauses), 1):
        ok = [(j, l) for j, l in enumerate(clause) if (l > 0) == (abs(l) in true)]
        if not ok:
            return None
        j, l = min(ok, key=lambda jl: (not (jl[1] > 0 and jl[1] not in covered), not jl[1] > 0, jl[0]))
        if l > 0:
            covered.add(l)
        lines.append(f"{g}: {labels[j]}")
    return "ANSWER:\n" + "\n".join(lines) if covered == true else None


def api_response(content: str | None, *, reasoning: str | None = "thinking...", finish: str = "stop",
                 completion_tokens: int = 1200, reasoning_tokens: int = 1000, prompt_tokens: int = 900,
                 cost: float = 0.0002, model: str = "openai/gpt-oss-20b", provider: str = "TestProvider",
                 gen_id: str = "gen-test") -> dict[str, Any]:
    """An OpenRouter-shaped chat completion."""
    return {
        "id": gen_id, "provider": provider, "model": model, "object": "chat.completion", "created": 1763400000,
        "choices": [{"index": 0, "finish_reason": finish, "native_finish_reason": finish,
                     "message": {"role": "assistant", "content": content, "reasoning": reasoning}}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                  "total_tokens": prompt_tokens + completion_tokens,
                  "completion_tokens_details": {"reasoning_tokens": reasoning_tokens}, "cost": cost},
    }
