"""C E1 (order source): which order's first fit do the models' colourings equal, when the listing order, the label
order and the requested answer order are pulled apart?

    python analysis/order_source.py      # writes analysis/out/order_source.{json,md} (under a minute)

Reads data/items/pc20/C_E1_dev_s1.jsonl.gz (colouring items only) and the scored runs; no API calls.

The pc20 C E1 colouring set has 20 base graphs, each in six isomorphic copies (docs/verticals/C_constructive.md, E1):

| copy | listing | labels | requested answer order |
|---|---|---|---|
| c1 NAT | π_L | ascending along π_L | listing (all orders coincide) |
| c2 RELABEL | π_L | relabelled | listing |
| c3 ANS-LABEL | π_L | as c2 | label order (ascending) |
| c4 ANS-RAND | π_L | as c2 | a random order |
| c5 ANS-FREE | π_L | as c2 | "any order you like" |
| c6 RELIST | π_L' (new) | as c2 | listing (π_L') |

c2 to c5 are the same labelled graph listed the same way; they differ only in the order the answer must be written in.
So on c3 and c4, first fit in the listing order (FF-LIST) and first fit in the answer order (FF-OUT) predict different
colourings (the generator requires the four first-fit partitions to differ), and a model that colours in the listing
order but writes in the answer order gives FF-LIST's colouring there.

For each response we compare the answer's partition (colour names ignored) with first fit in:
- LIST: the listing order; LABEL: ascending labels; OUT: the requested answer order (c1-c4, c6); EMITTED: the order the
  answer was written in (c5, read from the response); REV: the reversed listing;
- control orders: first fit in an order that another copy of the same base presents but this prompt does not (c4's
  random answer order, c6's relisting, c2's listing, as applicable). Same graph, same rule, an order the model never saw:
  a structure-matched chance level.
- the stored random-order first fit distribution (RO-FF, 10,000 samples): the expected number of matches for a model that
  does first fit in a uniformly random order.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_coding import adjacency, duplicate, emitted_order, first_fit, label_order  # noqa: E402

from reasoning_heuristics.heuristics.answers import colouring_key  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
OUT_JSON = REPO / "analysis" / "out" / "order_source.json"
OUT_MD = REPO / "analysis" / "out" / "order_source.md"
SETTINGS = {
    "gpt-oss-20b low": ["2026-11-18-pc20-gpt-oss-20b-thinking-low", "2026-11-19-repeat-pc20-gpt-oss-20b-thinking-low"],
    "gpt-oss-120b low": ["2026-11-18-pc20-gpt-oss-120b-thinking-low", "2026-11-19-repeat-pc20-gpt-oss-120b-thinking-low"],
    "Qwen3-14B thinking": ["2026-11-18-pc20-qwen3-14b-thinking-high"],
    "Qwen3-32B thinking": ["2026-11-18-pc20-qwen3-32b-thinking-high"],
    "Qwen3-14B direct": ["2026-11-18-pc20-qwen3-14b-direct", "2026-11-19-repeat-pc20-qwen3-14b-direct"],
    "Qwen3-32B direct": ["2026-11-18-pc20-qwen3-32b-direct", "2026-11-19-repeat-pc20-qwen3-32b-direct"],
    "gpt-oss-20b high (dev)": ["2026-11-18-dev-gpt-oss-20b-thinking-high"],
    "gpt-oss-120b high (dev)": ["2026-11-18-dev-gpt-oss-120b-thinking-high"],
}
CELLS = ("c1", "c2", "c3", "c4", "c5", "c6")
NAMED = ("LIST", "LABEL", "OUT", "EMITTED", "REV")


def load_items() -> dict[str, dict[str, Any]]:
    items = {}
    for line in gzip.open(REPO / "data" / "items" / "pc20" / "C_E1_dev_s1.jsonl.gz", "rt", encoding="utf-8"):
        it = json.loads(line)
        if it["domain"] == "colouring":
            items[it["item_id"]] = it
    return items


def cell_of(it: dict[str, Any]) -> str:
    return it["cell"].split("/")[1][:2]


def item_orders(items: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per item: the named orders and the control (foreign) orders, as vertex lists."""
    by_base: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for it in items.values():
        by_base[it["base_hash"]][cell_of(it)] = it
    out = {}
    for iid, it in items.items():
        vs = list(it["instance"]["graph"]["vertices"])
        c = cell_of(it)
        sib = by_base[it["base_hash"]]
        named = {"LIST": vs, "LABEL": label_order(vs), "REV": vs[::-1]}
        if it["instance"].get("answer_order"):
            named["OUT"] = list(it["instance"]["answer_order"])
        rand = list(sib["c4"]["instance"]["answer_order"])
        relist = list(sib["c6"]["instance"]["graph"]["vertices"])
        plist = list(sib["c2"]["instance"]["graph"]["vertices"])
        foreign = {"c2": [rand, relist], "c3": [rand, relist], "c4": [relist], "c5": [rand, relist], "c6": [plist, rand]}.get(c, [])
        out[iid] = {"named": named, "foreign": foreign}
    return out


def run_records(run: str, runs_root: Path, items: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    d = runs_root / run
    if not (d / "scored.jsonl.gz").exists():
        return []
    contents = {}
    for line in gzip.open(d / "raw.jsonl.gz", "rt", encoding="utf-8"):
        x = json.loads(line)
        if x["item_id"] in items:
            msg = ((x.get("response") or {}).get("choices") or [{}])[0].get("message") or {}
            contents[(x["item_id"], x["sample"])] = msg.get("content") or ""
    recs = []
    for line in gzip.open(d / "scored.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(line)
        if r["item_id"] in items and r["category"] == "ok" and isinstance(r["parsed"], dict) and not duplicate(run, r["sample"]):
            r["_content"] = contents.get((r["item_id"], r["sample"]), "")
            recs.append(r)
    return recs


def tally(recs: list[dict[str, Any]], items: dict[str, dict[str, Any]], orders: dict[str, dict[str, Any]]) -> dict[str, Any]:
    t: dict[str, Any] = {"responses": 0, "correct": 0, "matches": {k: 0 for k in NAMED}, "eligible": {k: 0 for k in NAMED},
                         "control_matches": 0.0, "control_eligible": 0, "ro_ff_expected": {k: 0.0 for k in NAMED},
                         "emitted_equals": {"LIST": 0, "LABEL": 0, "other": 0, "incomplete": 0}}
    for r in recs:
        it = items[r["item_id"]]
        adj = adjacency(it["instance"]["graph"]["edges"])
        key = colouring_key(r["parsed"])
        dist = it["predictions"]["RO-FF (C3)"]["distribution"]
        o = dict(orders[r["item_id"]]["named"])
        if cell_of(it) == "c5":
            em = emitted_order(r["_content"], o["LIST"])
            if len(em) == len(o["LIST"]):
                o["EMITTED"] = em
                t["emitted_equals"]["LIST" if em == o["LIST"] else "LABEL" if em == o["LABEL"] else "other"] += 1
            else:
                t["emitted_equals"]["incomplete"] += 1
        t["responses"] += 1
        t["correct"] += r["correct"] is True
        for name in NAMED:
            if name in o:
                fk = colouring_key(first_fit(o[name], adj))
                t["eligible"][name] += 1
                t["matches"][name] += key == fk
                t["ro_ff_expected"][name] += dist.get(fk, 0.0)
        for f in orders[r["item_id"]]["foreign"]:
            t["control_eligible"] += 1
            t["control_matches"] += key == colouring_key(first_fit(f, adj))
    t["ro_ff_expected"] = {k: round(v, 2) for k, v in t["ro_ff_expected"].items()}
    # the control rate, as an expected count on this many responses (mean over the foreign orders)
    t["control_expected"] = round(t["control_matches"] / t["control_eligible"] * t["responses"], 2) if t["control_eligible"] else None
    return t


def build(runs_root: Path) -> dict[str, Any]:
    items = load_items()
    orders = item_orders(items)
    res: dict[str, Any] = {"description": "C E1 colouring answers against first fit in each order; see analysis/order_source.py",
                           "settings": SETTINGS, "by_setting": {}}
    for setting, runs in SETTINGS.items():
        recs = [r for run in runs for r in run_records(run, runs_root, items)]
        if not recs:
            continue
        block: dict[str, Any] = {"runs": runs, "by_cell": {}, "by_cell_wrong": {}}
        for c in CELLS:
            rc = [r for r in recs if cell_of(items[r["item_id"]]) == c]
            block["by_cell"][c] = tally(rc, items, orders)
            block["by_cell_wrong"][c] = tally([r for r in rc if r["correct"] is False], items, orders)
        dec = [r for r in recs if cell_of(items[r["item_id"]]) in ("c3", "c4")]
        block["c3_c4"] = tally(dec, items, orders)
        block["c3_c4_wrong"] = tally([r for r in dec if r["correct"] is False], items, orders)
        res["by_setting"][setting] = block
    return res


def markdown(res: dict[str, Any]) -> str:
    L = ["# C E1 order source: answers", "",
         "Generated by `analysis/order_source.py`; see its docstring. Counts are responses whose colouring (as a partition) "
         "equals first fit in the named order. Control: the same count for first fit in orders that other copies of the "
         "same graph present but this prompt does not (expected count at the control rate). RO-FF: expected count under "
         "random-order first fit.", "",
         "## c3 and c4 pooled (answer order differs from listing order)", "",
         "| setting | responses | correct | = FF-LIST | = FF-OUT | = FF-LABEL | control (expected) | RO-FF exp. (OUT) |",
         "|---|---|---|---|---|---|---|---|"]
    for s, b in res["by_setting"].items():
        t = b["c3_c4"]
        L.append(f"| {s} | {t['responses']} | {t['correct']} | {t['matches']['LIST']} | {t['matches']['OUT']} | {t['matches']['LABEL']} | "
                 f"{t['control_expected']} | {t['ro_ff_expected']['OUT']} |")
    L += ["", "Of which wrong answers:", "", "| setting | wrong | = FF-LIST | = FF-OUT | = FF-LABEL | control (expected) |", "|---|---|---|---|---|---|"]
    for s, b in res["by_setting"].items():
        t = b["c3_c4_wrong"]
        L.append(f"| {s} | {t['responses']} | {t['matches']['LIST']} | {t['matches']['OUT']} | {t['matches']['LABEL']} | {t['control_expected']} |")
    L += ["", "## By copy (all answers)", "", "| setting | copy | responses | correct | = FF-LIST | = FF-OUT | = FF-LABEL | = FF-EMITTED | control (expected) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for s, b in res["by_setting"].items():
        for c, t in b["by_cell"].items():
            out = t["matches"]["OUT"] if t["eligible"]["OUT"] else "–"
            em = t["matches"]["EMITTED"] if t["eligible"]["EMITTED"] else "–"
            L.append(f"| {s} | {c} | {t['responses']} | {t['correct']} | {t['matches']['LIST']} | {out} | {t['matches']['LABEL']} | {em} | {t['control_expected']} |")
    L += ["", "c5 (free order): the order the answer was written in.", "", "| setting | = listing | = label order | other | incomplete |", "|---|---|---|---|---|"]
    for s, b in res["by_setting"].items():
        e = b["by_cell"]["c5"]["emitted_equals"]
        L.append(f"| {s} | {e['LIST']} | {e['LABEL']} | {e['other']} | {e['incomplete']} |")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs-root", type=Path, default=REPO / "data" / "runs")
    args = ap.parse_args(argv)
    res = build(args.runs_root)
    OUT_JSON.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    OUT_MD.write_text(markdown(res))
    print(f"wrote {OUT_JSON} and {OUT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
