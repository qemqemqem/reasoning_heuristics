"""docs/heuristic_member_classes.csv has one coded row per member of the zoo, and docs/heuristic_classes.csv counts
those rows (analysis/member_class_check.py). A member registered in heuristics/ or named on a committed item without
a row fails here, as does a row for a member that no longer exists."""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def load_script():
    spec = importlib.util.spec_from_file_location("member_class_check", REPO / "analysis" / "member_class_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_member_csv_matches_the_zoo():
    r = load_script().check()
    assert not r["missing"], f"members with no coded row in docs/heuristic_member_classes.csv: {r['missing']}"
    assert not r["stale"], f"coded rows for members in neither the registry nor any item: {r['stale']}"
    assert not r["duplicates"], f"duplicate coded rows: {r['duplicates']}"
    assert not r["miscounted"], f"docs/heuristic_classes.csv counts (family, class, listed, counted): {r['miscounted']}"
