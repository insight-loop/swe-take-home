"""Small text utilities shared by validation and catalogue building."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

# Technicians type German both with and without umlauts ("Hauptschütz" / "Hauptschuetz").
# Fold both to the ASCII transliteration before comparing.
_TRANSLITERATE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "æ": "ae", "œ": "oe"})
_NON_WORD = re.compile(r"[^\w]+")


def fold(text: str) -> str:
    """Lowercase, transliterate umlauts, strip accents and punctuation, collapse whitespace."""
    text = text.lower().translate(_TRANSLITERATE)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(_NON_WORD.sub(" ", text).split())


def evidence_coverage(evidence: str, source: str) -> float:
    """Fraction of ``evidence`` that appears, in order, in ``source`` after folding.

    1.0 means the quote is verbatim. Used to catch an extractor that paraphrases or invents
    the sentence it claims to have read; a small typo or dropped article stays above 0.9.
    """
    needle, haystack = fold(evidence), fold(source)
    if not needle:
        return 0.0
    if needle in haystack:
        return 1.0
    matcher = SequenceMatcher(None, needle, haystack, autojunk=False)
    # Ignore 1-2 character blocks: scattered single letters always "match" somewhere and
    # would let an invented clause ride on a real one.
    matched = sum(block.size for block in matcher.get_matching_blocks() if block.size >= 3)
    return matched / len(needle)


def slug(text: str) -> str:
    return fold(text).replace(" ", "-")
