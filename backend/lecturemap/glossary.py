"""Fix technical terms that YouTube's auto-translation consistently gets wrong.

Applied to English caption text at load time; the saved caption files stay untouched.
Only unambiguous fixes, found by counting spellings across all 21 videos
(e.g. "Lang Chan" 195x, "Olama" 258x). Order matters: longer phrases first.
"""
from __future__ import annotations

import re

FIXES: list[tuple[str, str, int]] = [
    (r"\bLang\s*(?:Chan|Chen|Chain)s?\b", "LangChain", re.I),
    (r"\blanguage chain\b", "LangChain", re.I),
    (r"\bLang\s*graph\b", "LangGraph", re.I),
    (r"\bLama\s+Index\b", "LlamaIndex", re.I),
    (r"\b(?:O+l+|U)lama\b", "Ollama", re.I),
    (r"\bLama\b", "Llama", 0),
    (r"\bR[Aa]gg?\b|\bragg?\b", "RAG", 0),
    (r"\bp[ey]dantic\b", "Pydantic", re.I),
    (r"\bhugging\s*face\b", "Hugging Face", re.I),
    (r"\bopen\s*eye\b", "OpenAI", re.I),
    (r"\bentropic\b", "Anthropic", re.I),  # 7x, always the company / ChatAnthropic
    (r"\bjson\b", "JSON", re.I),
    (r"\bchroma\b", "Chroma", re.I),
]
_COMPILED = [(re.compile(p, f), r) for p, r, f in FIXES]


def fix_terms(text: str) -> str:
    for pat, rep in _COMPILED:
        text = pat.sub(rep, text)
    return text
