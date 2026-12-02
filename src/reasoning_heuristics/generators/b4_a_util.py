"""Helpers shared by the B4/C4 E3, E4 and E5 generators (agent b4-a): the prompt template with
statements rendered by the caller, and lexicon pools filtered by the dev/test partition.

The template is the example library's (B4/C4 §2.4), as in `b4_common.render_prompt`: a numbered
statement list, the question, the definition of "follows" and the final ANSWER line. E3's
prompt also offers "ANSWER: CONTRADICTORY" (B4/C4 §2.4: "E3: YES|NO|CONTRADICTORY"); the
scorer parses these items with the YES/NO format, so CONTRADICTORY is the separate
`declared_impossible` category (§2.4: "contradictory" is a category of its own), and members
whose state is contradictory (X) map to NO on the channel as in every two-way format.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from reasoning_heuristics.lexicon import partition_of_word

ENDING_YN = 'Think it through as carefully as you need. Finish with a final line that is exactly "ANSWER: YES" or "ANSWER: NO".'
ENDING_YNC = ('Think it through as carefully as you need. If the statements contradict each other, finish with '
              '"ANSWER: CONTRADICTORY". Otherwise finish with a final line that is exactly "ANSWER: YES" or "ANSWER: NO".')


def render_prompt(statements: Sequence[str], question: str, contradictory: bool = False, repeat_prompt: bool = False) -> str:
    """`statements` are full sentences; `question` is the clause after "Does it follow that"."""
    listing = "\n".join(f"{i}. {s}" for i, s in enumerate(statements, 1))
    head = "Here are some statements:\n" + listing + "\n\n"
    if repeat_prompt:
        head += "Here are the same statements again:\n" + listing + "\n\n"
    return (head + f"Question: Does it follow that {question}?\n"
            "A conclusion follows only if it must be true whenever all of the statements are true.\n\n"
            + (ENDING_YNC if contradictory else ENDING_YN))


def capitalise(text: str) -> str:
    return text[0].upper() + text[1:]


def in_split(words: Sequence[str], split: str) -> list[str]:
    """The words of the split's lexicon partition, in pool order (duplicates dropped)."""
    return [w for w in dict.fromkeys(words) if partition_of_word(w) == split]


def first_in_split(words: Sequence[str], split: str) -> str | None:
    pool = in_split(words, split)
    return pool[0] if pool else None


def draw(rng: np.random.Generator, pool: Sequence[str], k: int, what: str) -> list[str]:
    if len(pool) < k:
        raise ValueError(f"lexicon partition too small: {k} {what} needed, {len(pool)} available")
    return [pool[i] for i in rng.choice(len(pool), k, replace=False)]
