"""Stage 1 generators (SCOPE §5). Each module exposes:

    VERTICAL, EVAL_ID              e.g. "C", "E1"
    LEXICON_PARTITIONED            True when dev/test disjointness is by lexicon (B4/C4)
    cells(params) -> list[str]     the design cells (coverage is counted against these)
    generate(tier, seed, per_cell=None, **params) -> (items, stats)
    check_set(items) -> list[str]  the designed invariants of one counterfactual set
"""

from __future__ import annotations

import importlib
from types import ModuleType

REGISTRY: dict[tuple[str, str], str] = {
    # The order of this dict is the order of review/summary.md: add new evals inside their vertical's block.
    # A/H baselines
    ("A/H", "E1"): "reasoning_heuristics.generators.ah_e1",
    ("A/H", "E2"): "reasoning_heuristics.generators.ah_e2",
    ("A/H", "E3"): "reasoning_heuristics.generators.ah_e3",
    ("A/H", "E4"): "reasoning_heuristics.generators.ah_e4",
    ("A/H", "E5"): "reasoning_heuristics.generators.ah_e5",
    ("A/H", "E6"): "reasoning_heuristics.generators.ah_e6",
    ("A/H", "E7"): "reasoning_heuristics.generators.ah_e7",
    ("A/H", "E8"): "reasoning_heuristics.generators.ah_e8",
    ("A/H", "E9"): "reasoning_heuristics.generators.ah_e9",
    ("A/H", "E10"): "reasoning_heuristics.generators.ah_e10",

    # C constructive
    ("C", "E1"): "reasoning_heuristics.generators.c_e1",
    ("C", "E2"): "reasoning_heuristics.generators.c_e2",
    ("C", "E3"): "reasoning_heuristics.generators.c_e3",
    ("C", "E4"): "reasoning_heuristics.generators.c_e4",
    ("C", "E5"): "reasoning_heuristics.generators.c_e5",
    ("C", "E6"): "reasoning_heuristics.generators.c_e6",
    ("C", "E7"): "reasoning_heuristics.generators.c_e7",

    # B4/C4 restrict and online
    ("B4/C4", "E1"): "reasoning_heuristics.generators.b4_e1",
    ("B4/C4", "E2"): "reasoning_heuristics.generators.b4_e2",
    ("B4/C4", "E3"): "reasoning_heuristics.generators.b4_e3",
    ("B4/C4", "E4"): "reasoning_heuristics.generators.b4_e4",
    ("B4/C4", "E5"): "reasoning_heuristics.generators.b4_e5",
    ("B4/C4", "E6"): "reasoning_heuristics.generators.b4_e6",
    ("B4/C4", "E7"): "reasoning_heuristics.generators.b4_e7",

    # B1/G relax and decompose
    ("B1/G", "E1"): "reasoning_heuristics.generators.b1_e1",
    ("B1/G", "E2"): "reasoning_heuristics.generators.b1_e2",
    ("B1/G", "E3"): "reasoning_heuristics.generators.b1_e3",
    ("B1/G", "E4"): "reasoning_heuristics.generators.b1_e4",
    ("B1/G", "E5"): "reasoning_heuristics.generators.b1_e5",
    ("B1/G", "E6"): "reasoning_heuristics.generators.b1_e6",

    # D/F search
    ("D/F", "E1"): "reasoning_heuristics.generators.df_e1",
    ("D/F", "E2"): "reasoning_heuristics.generators.df_e2",
    ("D/F", "E3"): "reasoning_heuristics.generators.df_e3",
    ("D/F", "E4"): "reasoning_heuristics.generators.df_e4",
    ("D/F", "E5"): "reasoning_heuristics.generators.df_e5",
    ("D/F", "E6"): "reasoning_heuristics.generators.df_e6",
    ("D/F", "E7"): "reasoning_heuristics.generators.df_e7",
    ("D/F", "E8"): "reasoning_heuristics.generators.df_e8",
    ("D/F", "E9"): "reasoning_heuristics.generators.df_e9",
    ("D/F", "E10"): "reasoning_heuristics.generators.df_e10",
    ("D/F", "E11"): "reasoning_heuristics.generators.df_e11",

    # E message passing
    ("E", "E1"): "reasoning_heuristics.generators.e_e1",
    ("E", "E2"): "reasoning_heuristics.generators.e_e2",
    ("E", "E3"): "reasoning_heuristics.generators.e_e3",
    ("E", "E4"): "reasoning_heuristics.generators.e_e4",
    ("E", "E5"): "reasoning_heuristics.generators.e_e5",
    ("E", "E6"): "reasoning_heuristics.generators.e_e6",

    # I cross-formalism
    ("I", "E1"): "reasoning_heuristics.generators.i_e1",
    ("I", "E2"): "reasoning_heuristics.generators.i_e2",
    ("I", "E3"): "reasoning_heuristics.generators.i_e3",
    ("I", "E4"): "reasoning_heuristics.generators.i_e4",
    ("I", "E5"): "reasoning_heuristics.generators.i_e5",
    ("I", "E6"): "reasoning_heuristics.generators.i_e6",
    ("I", "E7"): "reasoning_heuristics.generators.i_e7",
    ("I", "E8"): "reasoning_heuristics.generators.i_e8",

}

ALIASES = {"AH": "A/H", "A_H": "A/H", "A": "A/H", "B4": "B4/C4", "C4": "B4/C4", "B4C4": "B4/C4", "B4_C4": "B4/C4",
           "B1": "B1/G", "G": "B1/G", "B1G": "B1/G", "B1_G": "B1/G",
           "D": "D/F", "F": "D/F", "DF": "D/F", "D_F": "D/F"}


def canonical_vertical(v: str) -> str:
    return ALIASES.get(v.upper(), v.upper())


def load(vertical: str, eval_id: str) -> ModuleType:
    key = (canonical_vertical(vertical), eval_id.upper())
    if key not in REGISTRY:
        raise KeyError(f"no generator for {key}; available: {sorted(REGISTRY)}")
    return importlib.import_module(REGISTRY[key])
