"""Trace coding for colouring: in what order do the reasoning traces colour, is each step first fit, do they
revise, and what precedes an IMPOSSIBLE answer.

    python analysis/trace_coding.py      # writes analysis/out/trace_coding.{json,md} (about two minutes)

Reads the committed item sets (data/items/{pc20,pc40,dev}) and the raw and scored runs (data/runs/*), nothing else,
and makes no API calls. The parser is analysis/trace_parse.py; docs/TRACES.md says what was coded, how it was
checked, and what the numbers mean.

Units coded: C E2 colouring (pc20), C E1 colouring (pc20), C E5 colouring with k = 3 (pc40), in every run whose
responses carry reasoning (gpt-oss-20b and -120b at low effort, Qwen3-14B and -32B in the thinking condition,
the repeat runs of gpt-oss at low effort, and the dev runs at high effort). A repeat run's sample 0 is the original
response served from the cache, so it is skipped (`duplicate`).

Per trace (one response):
- events: the committed colour assignments, from trace_parse;
- passes: a pass ends at a restart cue ("start again", "try a different colouring", ...) or when the pass's first
  vertex is given a different colour; each pass starts from an empty colouring;
- per new assignment in a pass: first fit (the lowest colour not on an already-coloured neighbour in this pass),
  proper (no coloured neighbour has it), and the chance that a uniformly random proper colour from
  1..(highest colour used so far in the pass + 1) is the first-fit one;
- commit order: the order in which vertices first receive a colour, for the first pass (reported) and for the whole
  trace, and its Kendall tau with the listing order, the label order, the requested answer order, the emitted answer
  order (c5, where the prompt lets the model choose), breadth-first order from the first listed vertex and, for C E5,
  the order of first mention in the edge list;
- revisions (a vertex given a different colour within a pass) and restart cues;
- the final answer: whether it is a complete colouring the trace reaches at some point, whether it equals the last
  complete colouring, and whether it equals the first pass;
- references: the trace's own parenthetical restatements of colours ("v44(1)") checked against the parsed colouring;
- C E5: a give-up category (give_up_category) and, merged from analysis/out/giveup_coder.jsonl, the LLM coder's reason.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_parse import _Patterns, normalise, parse_colouring_trace  # noqa: E402

from reasoning_heuristics.heuristics.answers import colouring_key  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
OUT_JSON = REPO / "analysis" / "out" / "trace_coding.json"
OUT_MD = REPO / "analysis" / "out" / "trace_coding.md"
LLM_CODES = REPO / "analysis" / "out" / "giveup_coder.jsonl"
TAU_FOLLOW = 0.8  # the design's trace criterion for "follows order σ" (C_constructive.md, E1 cell predictions)

# --- small helpers ------------------------------------------------------------------------------------------------


def kendall_tau(seq: list[str], ref: list[str]) -> float | None:
    """Kendall tau-a between the order of `seq` and the order of the same elements in `ref` (None if < 3 shared)."""
    pos = {v: i for i, v in enumerate(ref)}
    xs = [pos[v] for v in seq if v in pos]
    n = len(xs)
    if n < 3:
        return None
    s = 0
    for i in range(n):
        for j in range(i + 1, n):
            s += 1 if xs[j] > xs[i] else -1
    return s / (n * (n - 1) / 2)


def adjacency(edges: list[list[str]]) -> dict[str, set[str]]:
    adj: dict[str, set[str]] = defaultdict(set)
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    return adj


def first_fit(order: list[str], adj: dict[str, set[str]]) -> dict[str, int]:
    col: dict[str, int] = {}
    for v in order:
        used = {col[u] for u in adj[v] if u in col}
        c = 1
        while c in used:
            c += 1
        col[v] = c
    return col


def label_order(vs: list[str]) -> list[str]:
    return sorted(vs, key=lambda s: int(re.sub(r"\D", "", s) or 0))


def edge_mention_order(vs: list[str], edges: list[list[str]]) -> list[str]:
    seen: list[str] = []
    for u, v in edges:
        for x in (u, v):
            if x not in seen:
                seen.append(x)
    return seen + [v for v in vs if v not in seen]


def bfs_order(vs: list[str], adj: dict[str, set[str]]) -> list[str]:
    """Breadth-first from the first listed vertex, neighbours in listing order; other components in listing order."""
    pos = {v: i for i, v in enumerate(vs)}
    seen: list[str] = []
    for root in vs:
        if root in seen:
            continue
        queue = [root]
        seen.append(root)
        while queue:
            u = queue.pop(0)
            for w in sorted(adj[u], key=pos.__getitem__):
                if w not in seen:
                    seen.append(w)
                    queue.append(w)
    return seen


def emitted_order(content: str, vs: list[str]) -> list[str]:
    tail = content.split("ANSWER:")[-1]
    vset = set(vs)
    out: list[str] = []
    for m in re.finditer(r"^\s*\**(v\d+)\**\s*:", tail, re.M):
        if m.group(1) in vset and m.group(1) not in out:
            out.append(m.group(1))
    return out


# --- coding one trace -----------------------------------------------------------------------------------------------


def code_colouring(text: str, item: dict[str, Any], answer: Any, content: str = "") -> dict[str, Any]:
    """Codes for one colouring trace. `answer` is the scored answer (a dict, 'IMPOSSIBLE', or None)."""
    g = item["instance"]["graph"]
    vs: list[str] = list(g["vertices"])
    n = len(vs)
    adj = adjacency(g["edges"])
    k = item["instance"].get("k")
    parsed = parse_colouring_trace(text, vs)
    restarts = parsed.restarts

    orders = {"LIST": vs, "LABEL": label_order(vs)}
    if item["instance"].get("answer_order"):
        orders["OUT"] = list(item["instance"]["answer_order"])
    elif content:
        em = emitted_order(content, vs)
        if len(em) == n:
            orders["EMITTED"] = em
    if item["eval_id"] == "E5":
        orders["EDGE"] = edge_mention_order(vs, g["edges"])
    orders["BFS"] = bfs_order(vs, adj)

    # the trace's own references to colours it has given ("v44(1)", "44 (c1)"): checked against the parsed state
    norm, _ = normalise(text)
    P = _Patterns(vs)
    refs = [(m.start(), P.vertex(m.group(1)), int(m.group(2)))
            for m in re.finditer(P.V.pattern + r"\s*\(\s*(?:c|colou?r\s*)?([1-9])\s*\)", norm, re.I)]
    ref_checked = ref_agree = 0
    ri = 0

    passes: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    last_pos = -1
    commit_order: list[str] = []
    last_complete: dict[str, int] | None = None
    complete_keys: set[str] = set()   # every complete colouring the trace reaches
    revisions = 0
    for e in parsed.events + [None]:
        # references that come before this event are checked against the state so far
        while ri < len(refs) and (e is None or refs[ri][0] < e.pos):
            rp, rv, rc = refs[ri]
            ri += 1
            if cur is not None and rv in cur["state"] and not any(last_pos < r <= rp for r in restarts):
                ref_checked += 1
                ref_agree += cur["state"][rv] == rc
        if e is None:
            break
        boundary = cur is None or any(last_pos < r <= e.pos for r in restarts)
        if not boundary and cur["order"] and e.vertex == cur["order"][0] and cur["state"].get(e.vertex) != e.colour and len(cur["order"]) >= 3:
            boundary = True
        if boundary:
            cur = {"state": {}, "order": [], "ff": 0, "new": 0, "proper": 0, "p_ff_chance": 0.0, "revisions": 0, "new_colour_jumps": 0}
            passes.append(cur)
        last_pos = e.pos
        st = cur["state"]
        if e.vertex in st:
            if st[e.vertex] != e.colour:
                cur["revisions"] += 1
                revisions += 1
                st[e.vertex] = e.colour
        else:
            used = {st[u] for u in adj[e.vertex] if u in st}
            ffc = 1
            while ffc in used:
                ffc += 1
            top = max(st.values(), default=0)
            options = [c for c in range(1, top + 2) if c not in used]
            cur["new"] += 1
            cur["ff"] += e.colour == ffc
            cur["proper"] += e.colour not in used
            cur["p_ff_chance"] += 1 / len(options)
            cur["new_colour_jumps"] += e.colour > top + 1
            st[e.vertex] = e.colour
            cur["order"].append(e.vertex)
        if e.vertex not in commit_order:
            commit_order.append(e.vertex)
        if len(st) == n:
            last_complete = dict(st)
            complete_keys.add(colouring_key(st))

    first = passes[0] if passes else None
    ans_key = colouring_key(answer) if isinstance(answer, dict) else answer
    res: dict[str, Any] = {
        "n": n,
        "events": len(parsed.events),
        "coverage": len(commit_order) / n,
        "passes": len(passes),
        "restart_cues": len(restarts),
        "revisions": revisions,
        "tau": {name: kendall_tau(commit_order, o) for name, o in orders.items()},
        "first_pass": None,
        "last_complete_equals_answer": None if last_complete is None or not isinstance(answer, dict) else colouring_key(last_complete) == ans_key,
        "has_complete": last_complete is not None,
        "answer_reached_in_trace": None if last_complete is None or not isinstance(answer, dict) else ans_key in complete_keys,
        "ref_checked": ref_checked,
        "ref_agree": ref_agree,
    }
    if first:
        st = first["state"]
        res["first_pass"] = {
            "assigned": first["new"],
            "complete": len(st) == n,
            "ff": first["ff"],
            "proper": first["proper"],
            "p_ff_chance": round(first["p_ff_chance"], 4),
            "new_colour_jumps": first["new_colour_jumps"],
            "revisions": first["revisions"],
            "tau": {name: kendall_tau(first["order"], o) for name, o in orders.items()},
            "equals_answer": (colouring_key(st) == ans_key) if (len(st) == n and isinstance(answer, dict)) else None,
            "equals_ff_of_own_order": colouring_key(st) == colouring_key(first_fit(first["order"], adj)) if len(st) == n else None,
        }
        if k:
            blocked = [v for v in vs if v not in st and len({st[u] for u in adj[v] if u in st}) >= k]
            res["first_pass"]["blocked"] = blocked
            res["first_pass"]["colours_over_k"] = sum(c > k for c in st.values())
    if k and passes:
        st = passes[-1]["state"]
        res["last_pass_blocked"] = [v for v in vs if v not in st and len({st[u] for u in adj[v] if u in st}) >= k]
    # the start vertex of the trace's colouring, and which order it heads
    res["start"] = commit_order[0] if commit_order else None
    res["start_heads"] = sorted(name for name, o in orders.items() if commit_order and o[0] == commit_order[0])
    return res


# --- collecting and aggregating ----------------------------------------------------------------------------------

SETTINGS: dict[str, list[str]] = {
    "gpt-oss-20b low": ["2026-11-18-pc20-gpt-oss-20b-thinking-low", "2026-11-18-pc40-gpt-oss-20b-thinking-low",
                        "2026-11-19-repeat-pc20-gpt-oss-20b-thinking-low", "2026-11-19-repeat-pc40-gpt-oss-20b-thinking-low"],
    "gpt-oss-120b low": ["2026-11-18-pc20-gpt-oss-120b-thinking-low", "2026-11-18-pc40-gpt-oss-120b-thinking-low",
                         "2026-11-19-repeat-pc20-gpt-oss-120b-thinking-low", "2026-11-19-repeat-pc40-gpt-oss-120b-thinking-low"],
    "Qwen3-14B thinking": ["2026-11-18-pc20-qwen3-14b-thinking-high", "2026-11-18-pc40-qwen3-14b-thinking-high"],
    "Qwen3-32B thinking": ["2026-11-18-pc20-qwen3-32b-thinking-high", "2026-11-18-pc40-qwen3-32b-thinking-high"],
    "gpt-oss-20b high (dev)": ["2026-11-18-dev-gpt-oss-20b-thinking-high"],
    "gpt-oss-120b high (dev)": ["2026-11-18-dev-gpt-oss-120b-thinking-high"],
}
ORDERS = ("LIST", "LABEL", "OUT", "EMITTED", "EDGE", "BFS")


def duplicate(run: str, sample: int) -> bool:
    """A repeat run's sample 0 is the original run's response served from the cache (LEDGER.md, 2026-11-19): skip it."""
    return run.startswith("2026-11-19-repeat-") and sample == 0


def unit_of(item: dict[str, Any]) -> tuple[str, str] | None:
    """(unit, cell) for the colouring items coded here, else None."""
    if item["vertical"] != "C" or not item["domain"].startswith("colouring") or "partial" in item["domain"]:
        return None
    cell = item["cell"]
    if item["eval_id"] == "E2":
        return "C E2", cell.split("/")[2] if cell.count("/") >= 2 else cell
    if item["eval_id"] == "E1":
        return "C E1", cell.split("/")[1][:2]
    if item["eval_id"] == "E5":
        return "C E5", cell.split("/")[1]
    return None


def load_items(sets: tuple[str, ...] = ("pc20", "pc40", "dev")) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for s in sets:
        for p in sorted((REPO / "data" / "items" / s).glob("*.jsonl.gz")):
            for line in gzip.open(p, "rt", encoding="utf-8"):
                if line.strip():
                    it = json.loads(line)
                    if unit_of(it):
                        out[it["item_id"]] = it
    return out


def member_key(item: dict[str, Any], member: str) -> str | None:
    p = item["predictions"].get(member)
    return colouring_key(p["answer"]) if p and p.get("answer") is not None else None


def code_run(run: str, items: dict[str, dict[str, Any]], runs_root: Path) -> list[dict[str, Any]]:
    d = runs_root / run
    scored = {}
    for line in gzip.open(d / "scored.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(line)
        scored[(r["item_id"], r["sample"])] = r
    out = []
    for line in gzip.open(d / "raw.jsonl.gz", "rt", encoding="utf-8"):
        x = json.loads(line)
        it = items.get(x["item_id"])
        if it is None:
            continue
        r = scored.get((x["item_id"], x["sample"]))
        if r is None or r["category"] != "ok" or duplicate(run, x["sample"]):
            continue
        msg = ((x.get("response") or {}).get("choices") or [{}])[0].get("message") or {}
        text = msg.get("reasoning") or ""
        unit, cell = unit_of(it)
        ans = r["parsed"]
        akey = colouring_key(ans) if isinstance(ans, dict) else ans
        c = code_colouring(text, it, ans, msg.get("content") or "")
        rec = {
            "run": run, "item_id": x["item_id"], "sample": x["sample"], "first_run": run.startswith("2026-11-18"),
            "unit": unit, "cell": cell, "correct": r["correct"], "valid": r["valid"],
            "answer": "IMPOSSIBLE" if ans == "IMPOSSIBLE" else ("colouring" if isinstance(ans, dict) else str(ans)),
            "eq_ff_list": akey is not None and akey == member_key(it, "FF-LIST"),
            "reasoning_chars": len(text),
            **c,
        }
        if unit == "C E5":
            rec["ff_list_stuck_vertex"] = it["params"].get("stuck_vertex")
        out.append(rec)
    return out


def _frac(a: int, b: int) -> str:
    return f"{a}/{b}"


def summarise(recs: list[dict[str, Any]]) -> dict[str, Any]:
    """Order, first-fit and revision statistics for a group of coded traces."""
    coded = [r for r in recs if r["first_pass"] and r["first_pass"]["assigned"] >= 3]
    out: dict[str, Any] = {"responses": len(recs), "coded": len(coded)}
    order = {}
    for name in ORDERS:
        taus = [r["first_pass"]["tau"].get(name) for r in coded if r["first_pass"]["tau"].get(name) is not None]
        if taus:
            taus.sort()
            order[name] = {"n": len(taus), "median_tau": round(taus[len(taus) // 2] if len(taus) % 2 else (taus[len(taus) // 2 - 1] + taus[len(taus) // 2]) / 2, 3),
                           "tau_ge_0.8": sum(t >= TAU_FOLLOW for t in taus)}
    out["first_pass_order"] = order
    new = sum(r["first_pass"]["assigned"] for r in coded)
    out["first_fit"] = {
        "assignments": new,
        "first_fit": sum(r["first_pass"]["ff"] for r in coded),
        "expected_if_random_proper": round(sum(r["first_pass"]["p_ff_chance"] for r in coded), 1),
        "proper": sum(r["first_pass"]["proper"] for r in coded),
        "traces_all_first_fit": sum(r["first_pass"]["ff"] == r["first_pass"]["assigned"] for r in coded),
        "traces_first_pass_complete": sum(r["first_pass"]["complete"] for r in coded),
    }
    out["revision"] = {
        "traces_with_revision": sum(r["revisions"] > 0 for r in coded),
        "traces_with_two_or_more_passes": sum(r["passes"] >= 2 for r in coded),
        "traces_with_restart_cue": sum(r["restart_cues"] > 0 for r in coded),
    }
    col = [r for r in coded if r["answer"] == "colouring"]
    out["final_answer"] = {
        "colouring_answers": len(col),
        "trace_has_complete_colouring": sum(r["has_complete"] for r in col),
        "answer_equals_last_complete": sum(bool(r["last_complete_equals_answer"]) for r in col),
        "answer_reached_in_trace": sum(bool(r["answer_reached_in_trace"]) for r in col),
        "first_pass_complete": sum(r["first_pass"]["complete"] for r in col),
        "answer_equals_first_pass": sum(bool(r["first_pass"]["equals_answer"]) for r in col),
    }
    out["parser"] = {
        "mean_coverage": round(sum(r["coverage"] for r in recs) / len(recs), 3) if recs else None,
        "references_checked": sum(r["ref_checked"] for r in recs),
        "references_agreeing": sum(r["ref_agree"] for r in recs),
    }
    return out


def claim1_decomposition(recs: list[dict[str, Any]]) -> dict[str, Any]:
    """C E2: the wrong colourings, split by whether they equal FF-LIST, and what the trace's first pass did."""
    wrong = [r for r in recs if r["correct"] is False and r["answer"] == "colouring"]
    out = {}
    for name, grp in (("equal_ff_list", [r for r in wrong if r["eq_ff_list"]]), ("other_wrong", [r for r in wrong if not r["eq_ff_list"]])):
        coded = [r for r in grp if r["first_pass"] and r["first_pass"]["assigned"] >= 3]
        lst = [r for r in coded if (r["first_pass"]["tau"].get("LIST") or -1) >= TAU_FOLLOW]
        allff = [r for r in coded if r["first_pass"]["ff"] == r["first_pass"]["assigned"]]
        both = [r for r in lst if r in allff]
        out[name] = {
            "responses": len(grp), "coded": len(coded),
            "first_pass_list_order": len(lst),
            "first_pass_all_first_fit": len(allff),
            "list_order_and_all_first_fit": len(both),
            "answer_is_first_pass": sum(bool(r["first_pass"]["equals_answer"]) for r in coded),
            "with_revision_or_restart": sum(r["revisions"] > 0 or r["passes"] >= 2 for r in coded),
        }
    return out


def give_up_category(r: dict[str, Any]) -> str:
    """What a trace did before IMPOSSIBLE, from its parsed assignments (C E5)."""
    fp = r["first_pass"]
    if fp is None or fp["assigned"] < 3:
        return "no_attempt"
    if r["revisions"] > 0 or r["passes"] >= 2:
        return "attempt_with_repair_or_restart"
    if r.get("last_pass_blocked") or fp.get("blocked"):
        return "single_attempt_dead_end"
    return "attempt_no_dead_end_found"


def give_up_summary(recs: list[dict[str, Any]]) -> dict[str, Any]:
    """C E5 3-colouring: what the traces do before IMPOSSIBLE, by cell kind (STUCK vs CONTROL)."""
    out = {}
    for kind in ("STUCK", "CONTROL"):
        grp = [r for r in recs if r["cell"] == kind]
        imp = [r for r in grp if r["answer"] == "IMPOSSIBLE"]
        att = [r for r in imp if r["first_pass"] and r["first_pass"]["assigned"] >= 3]
        llm = [r for r in imp if r.get("llm_reason")]
        out[kind] = {
            "responses": len(grp),
            "impossible": len(imp),
            "categories": dict(sorted(Counter(give_up_category(r) for r in imp).items())),
            "attempts": len(att),
            "attempt_first_fit": _frac(sum(r["first_pass"]["ff"] for r in att), sum(r["first_pass"]["assigned"] for r in att)),
            "attempt_first_fit_expected_if_random_proper": round(sum(r["first_pass"]["p_ff_chance"] for r in att), 1),
            "attempt_first_pass_all_first_fit": sum(r["first_pass"]["ff"] == r["first_pass"]["assigned"] for r in att),
            "attempt_order_tau_ge_0.8": {name: sum((r["first_pass"]["tau"].get(name) or -1) >= TAU_FOLLOW for r in att) for name in ("LIST", "EDGE", "BFS")},
            "attempt_used_colour_over_3": sum(bool(r["first_pass"].get("colours_over_k")) for r in att),
            "stuck_ff_list_vertex_blocked_in_first_pass": (sum(r["ff_list_stuck_vertex"] in (r["first_pass"].get("blocked") or []) for r in att)
                                                          if kind == "STUCK" else None),
            "llm_coded": len(llm),
            "llm_reason": dict(sorted(Counter(r["llm_reason"] for r in llm).items())),
            "llm_states_impossible": dict(sorted(Counter(r["llm_states_impossible"] for r in llm).items())),
            "median_reasoning_chars": sorted(r["reasoning_chars"] for r in imp)[len(imp) // 2] if imp else None,
        }
    return out


def collect(runs_root: Path) -> list[dict[str, Any]]:
    items = load_items()
    llm = {}
    if LLM_CODES.exists():  # written by analysis/giveup_coder.py (paid; committed)
        for line in LLM_CODES.read_text().splitlines():
            d = json.loads(line)
            if d["parsed"]:
                llm[(d["run"], d["item_id"], d["sample"])] = d
    recs = []
    for setting, runs in SETTINGS.items():
        for run in runs:
            for r in code_run(run, items, runs_root):
                r["setting"] = setting
                d = llm.get((r["run"], r["item_id"], r["sample"]))
                if d:
                    r["llm_reason"], r["llm_states_impossible"] = d["reason"], d["states_impossible"]
                recs.append(r)
    return recs


def build(recs: list[dict[str, Any]]) -> dict[str, Any]:
    res: dict[str, Any] = {
        "description": "Trace coding for colouring; see the docstring of analysis/trace_coding.py and docs/TRACES.md",
        "settings": SETTINGS,
        "tau_follow": TAU_FOLLOW,
        "by_setting": {},
    }
    for setting in SETTINGS:
        S = [r for r in recs if r["setting"] == setting]
        block: dict[str, Any] = {}
        for unit in ("C E2", "C E1", "C E5"):
            U = [r for r in S if r["unit"] == unit]
            if not U:
                continue
            ub: dict[str, Any] = {"all": summarise(U), "wrong": summarise([r for r in U if r["correct"] is False])}
            if unit == "C E2":
                ub["claim1_sample0"] = claim1_decomposition([r for r in U if r["first_run"]])
                ub["claim1_all_samples"] = claim1_decomposition(U)
            if unit == "C E1":
                ub["by_cell"] = {c: summarise([r for r in U if r["cell"] == c]) for c in ("c1", "c2", "c3", "c4", "c5", "c6")}
                ub["by_cell_wrong"] = {c: summarise([r for r in U if r["cell"] == c and r["correct"] is False]) for c in ("c3", "c4")}
            if unit == "C E5":
                ub["give_ups"] = give_up_summary(U)
                ub["give_ups_sample0"] = give_up_summary([r for r in U if r["first_run"]])
            block[unit] = ub
        res["by_setting"][setting] = block
    return res


def _o(x: dict[str, Any], name: str) -> str:
    o = x["first_pass_order"].get(name)
    return f"{o['tau_ge_0.8']}/{o['n']}" if o else "–"


def markdown(res: dict[str, Any]) -> str:
    """The tables docs/TRACES.md quotes."""
    B = res["by_setting"]
    L = ["# Trace coding: colouring", "", "Generated by `analysis/trace_coding.py` (parser: `analysis/trace_parse.py`); see docs/TRACES.md.",
         "A trace's first pass runs to its first restart; 'follows σ' means Kendall τ ≥ 0.8 between the order in which the",
         "first pass assigns vertices and order σ (coded traces: at least 3 assignments in the first pass).", "",
         "## Parser checks", "", "| setting | unit | responses | mean coverage | references agreeing / checked |", "|---|---|---|---|---|"]
    for s, b in B.items():
        for u, ub in b.items():
            p = ub["all"]["parser"]
            L.append(f"| {s} | {u} | {ub['all']['responses']} | {p['mean_coverage']} | {p['references_agreeing']}/{p['references_checked']} |")
    L += ["", "## First-pass order (traces whose first pass follows each order)", "",
          "| setting | unit | subset | coded | LIST | OUT | LABEL | BFS | EDGE |", "|---|---|---|---|---|---|---|---|---|"]
    for s, b in B.items():
        for u in ("C E2", "C E5"):
            if u in b:
                for sub in ("all", "wrong"):
                    x = b[u][sub]
                    L.append(f"| {s} | {u} | {sub} | {x['coded']} | {_o(x, 'LIST')} | {_o(x, 'OUT')} | {_o(x, 'LABEL')} | {_o(x, 'BFS')} | {_o(x, 'EDGE')} |")
    L += ["", "C E1 by copy (LIST = OUT on c1, c2, c6; OUT = LABEL on c3; c5 lets the model choose, EMITTED = the order it wrote):", "",
          "| setting | copy | coded | LIST | OUT | LABEL | EMITTED |", "|---|---|---|---|---|---|---|"]
    for s, b in B.items():
        if "C E1" in b:
            for c, x in b["C E1"]["by_cell"].items():
                L.append(f"| {s} | {c} | {x['coded']} | {_o(x, 'LIST')} | {_o(x, 'OUT')} | {_o(x, 'LABEL')} | {_o(x, 'EMITTED')} |")
    L += ["", "## First fit in the first pass", "",
          "| setting | unit | first-fit / new assignments | expected if a random proper colour | traces all first fit / coded |", "|---|---|---|---|---|"]
    for s, b in B.items():
        for u, ub in b.items():
            f = ub["all"]["first_fit"]
            L.append(f"| {s} | {u} | {f['first_fit']}/{f['assignments']} | {f['expected_if_random_proper']} | {f['traces_all_first_fit']}/{ub['all']['coded']} |")
    L += ["", "## Revisions, restarts and the final answer (C E2 and C E1, colouring answers)", "",
          "| setting | unit | coded | with a revision | two or more passes | answer reached in trace / has a complete colouring | answer = first pass / first pass complete |",
          "|---|---|---|---|---|---|---|"]
    for s, b in B.items():
        for u in ("C E2", "C E1"):
            if u in b:
                x = b[u]["all"]
                r, fa = x["revision"], x["final_answer"]
                L.append(f"| {s} | {u} | {x['coded']} | {r['traces_with_revision']} | {r['traces_with_two_or_more_passes']} | "
                         f"{fa['answer_reached_in_trace']}/{fa['trace_has_complete_colouring']} | {fa['answer_equals_first_pass']}/{fa['first_pass_complete']} |")
    L += ["", "## C E2 wrong colourings: equal to FF-LIST or not, and what the first pass did (sample 0, the runs in findings claim 1)", "",
          "| setting | group | responses | coded | first pass in list order | first pass all first fit | both | answer = first pass | revised or restarted |",
          "|---|---|---|---|---|---|---|---|---|"]
    for s, b in B.items():
        if "C E2" in b:
            for g, x in b["C E2"]["claim1_sample0"].items():
                L.append(f"| {s} | {g} | {x['responses']} | {x['coded']} | {x['first_pass_list_order']} | {x['first_pass_all_first_fit']} | "
                         f"{x['list_order_and_all_first_fit']} | {x['answer_is_first_pass']} | {x['with_revision_or_restart']} |")
    L += ["", "## C E5 give-ups (IMPOSSIBLE on 3-colourable graphs), all samples", "",
          "| setting | cell | responses | IMPOSSIBLE | no attempt | attempt, dead end | attempt, repair/restart | attempt, no dead end | "
          "LLM: stuck search | LLM: guess | LLM: structural | LLM: counting | LLM: other |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, b in B.items():
        if "C E5" in b:
            for kind, x in b["C E5"]["give_ups"].items():
                c, r = x["categories"], x["llm_reason"]
                L.append(f"| {s} | {kind} | {x['responses']} | {x['impossible']} | {c.get('no_attempt', 0)} | {c.get('single_attempt_dead_end', 0)} | "
                         f"{c.get('attempt_with_repair_or_restart', 0)} | {c.get('attempt_no_dead_end_found', 0)} | {r.get('stuck_search', 0)} | "
                         f"{r.get('guess', 0)} | {r.get('structural_claim', 0)} | {r.get('counting_claim', 0)} | {r.get('other', 0)} |")
    L += ["", "Attempts before IMPOSSIBLE (first pass has at least 3 assignments):", "",
          "| setting | cell | attempts | first-fit / new assignments | expected if random proper | all first fit | follows LIST | follows EDGE | "
          "FF-LIST's stuck vertex blocked in the first pass |", "|---|---|---|---|---|---|---|---|---|"]
    for s, b in B.items():
        if "C E5" in b:
            for kind, x in b["C E5"]["give_ups"].items():
                o = x["attempt_order_tau_ge_0.8"]
                stuck = x["stuck_ff_list_vertex_blocked_in_first_pass"]
                L.append(f"| {s} | {kind} | {x['attempts']} | {x['attempt_first_fit']} | {x['attempt_first_fit_expected_if_random_proper']} | "
                         f"{x['attempt_first_pass_all_first_fit']} | {o['LIST']} | {o['EDGE']} | {'–' if stuck is None else stuck} |")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs-root", type=Path, default=REPO / "data" / "runs")
    ap.add_argument("--out", type=Path, default=OUT_JSON)
    ap.add_argument("--traces-out", type=Path, default=REPO / "analysis" / "out" / "trace_coding_traces.jsonl.gz")
    args = ap.parse_args(argv)
    recs = collect(args.runs_root)
    res = build(recs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    OUT_MD.write_text(markdown(res))
    with gzip.open(args.traces_out, "wt", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    print(f"wrote {args.out} and {args.traces_out} ({len(recs)} traces)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
