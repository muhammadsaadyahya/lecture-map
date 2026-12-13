"""Question language: "ur" for Urdu/Hindi script or Roman Urdu, else "en"."""
from __future__ import annotations

import re

_ROMAN_URDU_HINTS = {"kya", "hai", "hain", "kaise", "kyun", "kyon", "mein", "ka", "ki", "ke", "aur", "se",
                     "karte", "karta", "hota", "hoti", "batao", "samjhao", "farq", "kab", "kahan", "nahi"}


def question_language(q: str) -> str:
    if re.search(r"[ऀ-ॿ؀-ۿ]", q):
        return "ur"
    words = set(re.findall(r"[a-z]+", q.lower()))
    return "ur" if len(words & _ROMAN_URDU_HINTS) >= 2 else "en"
