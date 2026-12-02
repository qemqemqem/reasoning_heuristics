"""Agreement between hand codes and the automatic trace codes.

    python analysis/validation/check.py      # writes analysis/out/trace_validation.json

- trace_parser_dev_sample.json + hand_dev.py: 36 traces read in full and coded by hand before the parser was tuned on
  them (30 colourings and 6 give-ups; development set: the parser was fixed after comparing on these).
- trace_parser_fresh_sample.json + hand_fresh.py: 20 more colouring traces drawn after the fixes, never used for tuning
  (index 1 excluded: read during development; index 18 not coded).
- giveup_sample.json + hand_giveup.py: 30 IMPOSSIBLE traces whose stated reason was coded by hand before the LLM coder
  (analysis/giveup_coder.py) was run.

The codes compared: whether the first pass follows the listing order and the answer order (Kendall tau >= 0.8,
computed on the hand-written sequence and on the parser's), whether every first-pass assignment is first fit, whether
the trace revises or restarts, whether the answer is a complete colouring the trace reached, the parser's give-up
category, and the LLM coder's reason and states-impossible codes.
"""

from __future__ import annotations

import gzip
import importlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from trace_coding import code_colouring, give_up_category, kendall_tau, load_items  # noqa: E402
from trace_parse import parse_colouring_trace  # noqa: E402


def _raw(run: str, item_id: str, sample: int, cache: dict) -> tuple[dict, dict]:
    if run not in cache:
        cache[run] = ({(json.loads(l)["item_id"], json.loads(l)["sample"]): json.loads(l) for l in gzip.open(REPO / "data" / "runs" / run / "raw.jsonl.gz", "rt")},
                      {(json.loads(l)["item_id"], json.loads(l)["sample"]): json.loads(l) for l in gzip.open(REPO / "data" / "runs" / run / "scored.jsonl.gz", "rt")})
    return cache[run][0][(item_id, sample)], cache[run][1][(item_id, sample)]


def first_pass_order(text: str, vs: list[str]) -> list[str]:
    p = parse_colouring_trace(text, vs)
    order, state, last = [], {}, -1
    for e in p.events:
        if order and any(last < q <= e.pos for q in p.restarts):
            break
        if order and e.vertex == order[0] and state.get(e.vertex) != e.colour and len(order) >= 3:
            break
        last = e.pos
        if e.vertex not in state:
            order.append(e.vertex)
        state[e.vertex] = e.colour
    return order


def parser_agreement(sample_file: str, hand_module: str, items: dict, cache: dict) -> dict:
    S = json.loads((HERE / sample_file).read_text())
    H = importlib.import_module(hand_module).HAND
    agree = {k: [0, 0] for k in ("sequence_tau_ge_0.8", "follows_list", "follows_out", "all_first_fit", "revision_or_restart",
                                 "answer_reached_in_trace", "give_up_category")}
    disagreements = []
    for i, s in enumerate(S):
        h = H.get(i)
        if h is None:
            continue
        x, r = _raw(s["run"], s["item_id"], s["sample"], cache)
        it = items[s["item_id"]]
        msg = x["response"]["choices"][0]["message"]
        text = msg.get("reasoning") or ""
        c = code_colouring(text, it, r["parsed"], msg.get("content") or "")
        vs = it["instance"]["graph"]["vertices"]
        out = it["instance"].get("answer_order")
        pairs = {}
        if "seq" in h:
            hs = h["seq"].split()
            pairs["sequence_tau_ge_0.8"] = (True, (kendall_tau(first_pass_order(text, vs), hs) or -1) >= 0.8)
            pairs["follows_list"] = ((kendall_tau(hs, vs) or -1) >= 0.8, (c["first_pass"]["tau"].get("LIST") or -1) >= 0.8)
            if out and out != vs:
                pairs["follows_out"] = ((kendall_tau(hs, out) or -1) >= 0.8, (c["first_pass"]["tau"].get("OUT") or -1) >= 0.8)
        if h.get("allff") is not None:
            pairs["all_first_fit"] = (h["allff"], c["first_pass"]["ff"] == c["first_pass"]["assigned"])
        if "rev" in h:
            pairs["revision_or_restart"] = (h["rev"], c["revisions"] > 0 or c["passes"] >= 2)
        if "final" in h:
            pairs["answer_reached_in_trace"] = (h["final"], c["answer_reached_in_trace"])
        if "cat" in h:
            pairs["give_up_category"] = (h["cat"], give_up_category(c))
        for k, (hv, pv) in pairs.items():
            agree[k][1] += 1
            agree[k][0] += hv == pv
            if hv != pv:
                disagreements.append({"index": i, "code": k, "hand": hv, "parser": pv})
    return {"agree_of": {k: f"{a}/{n}" for k, (a, n) in agree.items() if n}, "disagreements": disagreements}


def llm_agreement() -> dict:
    S = json.loads((HERE / "giveup_sample.json").read_text())
    H = importlib.import_module("hand_giveup").H
    L = {(d["run"], d["item_id"], d["sample"]): d for d in map(json.loads, (REPO / "analysis" / "out" / "giveup_coder.jsonl").read_text().splitlines())}
    reason = states = 0
    confusion: dict[str, int] = {}
    for i, s in enumerate(S):
        d = L[(s["run"], s["item_id"], s["sample"])]
        hr, hs = H[i]
        reason += d["reason"] == hr
        states += d["states_impossible"] == hs
        key = f"{hr} -> {d['reason']}"
        confusion[key] = confusion.get(key, 0) + 1
    return {"reason": f"{reason}/{len(S)}", "states_impossible": f"{states}/{len(S)}", "reason_confusion_hand_to_llm": dict(sorted(confusion.items()))}


def main() -> int:
    items = load_items()
    cache: dict = {}
    res = {"description": "hand codes against automatic codes; see analysis/validation/check.py",
           "parser_dev_after_fixes": parser_agreement("trace_parser_dev_sample.json", "hand_dev", items, cache),
           "parser_fresh": parser_agreement("trace_parser_fresh_sample.json", "hand_fresh", items, cache),
           "llm_coder": llm_agreement()}
    out = REPO / "analysis" / "out" / "trace_validation.json"
    out.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: v.get("agree_of", v) for k, v in res.items() if k != "description"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
