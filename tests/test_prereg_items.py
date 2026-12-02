"""The frozen item files of the 2026-12-02 pre-registration (data/items/prereg-2026-12-02/) hash to their manifest.

Any edit to a frozen file, to ITEMS.tsv or to the manifest fails here: after the tag prereg-2026-12-02 a change to the
items is a deviation (docs/preregistration/2026-12-02-rerun.md §7), made in a new directory, not in place."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "data" / "items" / "prereg-2026-12-02"


def load():
    spec = importlib.util.spec_from_file_location("build_items", REPO / "scripts" / "prereg" / "build_items.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(not (OUT / "MANIFEST.json").exists(), reason="the frozen item files are not committed yet")
def test_frozen_items_match_their_manifest():
    b = load()
    assert b.verify() == []
    m = json.loads((OUT / "MANIFEST.json").read_text())
    assert m["seed"] == 20261202 and m["tier"] == "dev" and m["freshness"]["passed"]
    assert set(m["sets"]) == set(b.SETS)
    for name, e in m["sets"].items():
        assert e["per_cell"] == b.SETS[name]["per_cell"] and e["params"] == b.SETS[name]["params"]
        assert e["generated"]["validation"]["pass_rate"] == 1.0
