"""Check docs/heuristic_member_classes.csv and docs/heuristic_classes.csv against the zoo.

Lists every member in the heuristics registry and every member named in a committed item's predictions
(data/items/<tier>/*.jsonl.gz, every tier), and diffs that list against the member CSV's coded rows. Also
checks that heuristic_classes.csv counts the member CSV's coded rows per (family, class), and reports
"listed in" notes that no longer match the evals whose items list the member. No API calls.

    python analysis/member_class_check.py          # report; exits 1 if a member is missing, stale or miscounted
    python analysis/member_class_check.py --usage  # also print the evals whose items list each member

A member is keyed by (domain, name), as in the registry (`heuristics/base.py`). An item's domain is its task's
(`instance.kind`), the domain the validators recompute its predictions in. Every module under
`reasoning_heuristics.heuristics` is imported, because some register their members only on import (b1_a.py's
are registered when a B1/G generator imports it, not by `base._ensure_loaded`).
"""

from __future__ import annotations

import argparse
import collections
import csv
import gzip
import importlib
import json
import pkgutil
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

MEMBER_CSV = REPO / "docs" / "heuristic_member_classes.csv"
CLASS_CSV = REPO / "docs" / "heuristic_classes.csv"
ITEMS = REPO / "data" / "items"
KIND_DOMAIN = {"coloring_task": "coloring", "sat_task": "sat", "entailment_task": "entailment",
               "knapsack_task": "knapsack", "tsp_task": "tsp"}
# Vertical order of the "listed in" notes (the order of review/summary.md).
VERTICALS = ["A/H", "C", "B4/C4", "B1/G", "D/F", "E", "I"]


def registry_members() -> dict[tuple[str, str], str]:
    """(domain, name) -> registry family, with every heuristics module imported."""
    import reasoning_heuristics.heuristics as zoo
    from reasoning_heuristics.heuristics import base
    base._ensure_loaded()
    for mod in pkgutil.iter_modules(zoo.__path__):
        importlib.import_module(f"reasoning_heuristics.heuristics.{mod.name}")
    return {key: m.family for key, m in base.REGISTRY.items()}


def item_members(items_dir: Path = ITEMS) -> dict[tuple[str, str], set[tuple[str, str]]]:
    """(domain, name) -> the (vertical, eval) pairs whose committed items list the member, over every tier."""
    files = sorted(items_dir.glob("*/*.jsonl.gz"))
    if not files:
        raise FileNotFoundError(f"no item files under {items_dir}")
    used: dict[tuple[str, str], set[tuple[str, str]]] = collections.defaultdict(set)
    for path in files:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                item = json.loads(line)
                domain = KIND_DOMAIN[item["instance"]["kind"]]
                for rec in item["predictions"].values():
                    used[(domain, rec["member"])].add((item["vertical"], item["eval_id"]))
    return dict(used)


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def evals_text(evals: set[tuple[str, str]]) -> str:
    """{("A/H", "E4"), ("I", "E1"), ("I", "E2")} -> 'A/H E4; I E1, E2' (the CSV's "listed in" form)."""
    by: dict[str, list[str]] = {}
    for v, e in sorted(evals, key=lambda ve: (VERTICALS.index(ve[0]), int(ve[1][1:]))):
        by.setdefault(v, []).append(e)
    return "; ".join(f"{v} {', '.join(es)}" for v, es in by.items())


def check(items_dir: Path = ITEMS, member_csv: Path = MEMBER_CSV, class_csv: Path = CLASS_CSV) -> dict:
    """Every difference between the zoo and the two CSVs."""
    reg = registry_members()
    used = item_members(items_dir)
    rows = read_csv(member_csv)
    coded = [r for r in rows if r["status"] == "coded"]
    keys = [(r["domain"], r["member"]) for r in coded]
    dup = sorted(k for k, n in collections.Counter(keys).items() if n > 1)
    known = set(reg) | set(used)
    missing = sorted(known - set(keys))
    stale = sorted(set(keys) - known)
    not_registered = sorted(set(used) - set(reg))  # named on items but not in the registry
    # heuristic_classes.csv: its coded column against the member CSV's coded rows per (family, class)
    counts = collections.Counter((r["family_code"], r["class_code"]) for r in coded)
    class_rows = read_csv(class_csv)
    listed = {(r["family_code"], r["class_code"]): int(r["coded"]) for r in class_rows}
    miscounted = sorted((fc, listed.get(fc), counts.get(fc, 0)) for fc in set(listed) | set(counts)
                        if listed.get(fc) != counts.get(fc, 0))
    # "listed in" notes on the member CSV against the evals whose items list the member
    notes = []
    for r in coded:
        m = re.search(r"(?:^|; )listed in (.+)$", r["origin"])
        if m:
            actual = evals_text(used.get((r["domain"], r["member"]), set()))
            if m.group(1) != actual:
                notes.append((r["domain"], r["member"], m.group(1), actual or "no committed item"))
    return {"registry": reg, "used": used, "coded": coded, "duplicates": dup, "missing": missing, "stale": stale,
            "not_registered": not_registered, "miscounted": miscounted, "class_total": sum(listed.values()),
            "notes": notes}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--usage", action="store_true", help="print the evals whose items list each member")
    args = ap.parse_args(argv)
    r = check()
    reg, used, coded = r["registry"], r["used"], r["coded"]
    print(f"registry: {len(reg)} members; named on committed items: {len(used)}; both: {len(set(reg) & set(used))}; "
          f"registry only: {len(set(reg) - set(used))}")
    by_class = collections.Counter(row["class_code"] for row in coded)
    print(f"member CSV: {len(coded)} coded rows ({', '.join(f'{c} {n}' for c, n in sorted(by_class.items()))}); "
          f"class CSV total: {r['class_total']}")
    print(f"heuristics (coded rows less noise models N and exact references X): "
          f"{len(coded) - by_class['N'] - by_class['X']}")
    for title, rows in (("In the registry or on items, missing from the member CSV", r["missing"]),
                        ("Coded rows of the member CSV that are in neither the registry nor any item", r["stale"]),
                        ("Duplicate coded rows", r["duplicates"])):
        print(f"\n{title}: {len(rows)}")
        for key in rows:
            evals = evals_text(used.get(key, set())) or "no committed item"
            print(f"  {key[0]:<10} {key[1]:<28} registry family {reg.get(key, '-'):<9} listed in {evals}")
    print(f"\nNamed on items but not in the registry: {len(r['not_registered'])}")
    for key in r["not_registered"]:
        print(f"  {key[0]:<10} {key[1]}")
    print(f"\nheuristic_classes.csv counts that differ from the member CSV (family, class, listed, counted): "
          f"{len(r['miscounted'])}")
    for (fam, cls), listed, counted in r["miscounted"]:
        print(f"  {fam:<9} {cls}  {listed}  {counted}")
    print(f"\n'listed in' notes that differ from the committed items (domain, member, note, items): {len(r['notes'])}")
    for dom, name, note, actual in r["notes"]:
        print(f"  {dom:<10} {name:<28} note: {note}  |  items: {actual}")
    if args.usage:
        print("\nEvals whose committed items list each member:")
        for key in sorted(set(reg) | set(used)):
            print(f"  {key[0]:<10} {key[1]:<28} {evals_text(used.get(key, set())) or '-'}")
    return 1 if r["missing"] or r["stale"] or r["duplicates"] or r["miscounted"] else 0


if __name__ == "__main__":
    sys.exit(main())
