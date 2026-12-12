"""Devanagari -> Roman (Hinglish / Roman Urdu) so the audience never sees Devanagari.

Rule-based, no dependencies. Handles the inherent vowel ("schwa") the way Hindi/Urdu is
actually spoken: dropped at the end of a word and in the V C_C V middle position, so
करना -> karna, समझ -> samajh, वेक्टर -> vektar. Frequent words use their common
Roman spelling (में -> mein, है -> hai).
"""
from __future__ import annotations

import re

VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e",
          "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
MATRAS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai",
          "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e"}
CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j",
        "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t",
        "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p", "फ": "f", "ब": "b", "भ": "bh",
        "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h"}
NUKTA = {"क": "q", "ख": "kh", "ग": "gh", "ज": "z", "फ": "f", "ड": "r", "ढ": "rh"}
PRECOMPOSED = {"क़": "क़", "ख़": "ख़", "ग़": "ग़", "ज़": "ज़", "ड़": "ड़", "ढ़": "ढ़", "फ़": "फ़"}
VIRAMA, NUKTA_SIGN = "्", "़"
NASAL = {"ं", "ँ"}
DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}

COMMON = {"है": "hai", "हैं": "hain", "में": "mein", "मैं": "main", "नहीं": "nahi", "यह": "yeh",
          "ये": "ye", "वह": "woh", "वो": "wo", "कि": "ki", "की": "ki", "और": "aur", "तो": "to",
          "क्या": "kya", "ठीक": "theek", "हम": "hum", "तुम": "tum", "आप": "aap", "एक": "ek",
          "पे": "pe", "पर": "par", "कर": "kar", "भी": "bhi", "हो": "ho", "का": "ka", "के": "ke",
          "को": "ko", "से": "se", "ने": "ne", "गाइस": "guys", "गाइज़": "guys", "ओके": "okay"}

_WORD = re.compile(r"[ऀ-ॿ]+")


def _word(w: str) -> str:
    if w in COMMON:
        return COMMON[w]
    for k, v in PRECOMPOSED.items():
        w = w.replace(k, v)
    # Parse into syllables: [consonant-cluster, vowel, nasal]
    syl: list[list] = []  # each: [onset(str), vowel(str|None means inherent), nasal(bool), explicit(bool)]
    i = 0
    onset = ""
    while i < len(w):
        ch = w[i]
        if ch in CONS:
            c = CONS[ch]
            if i + 1 < len(w) and w[i + 1] == NUKTA_SIGN:
                c = NUKTA.get(ch, c)
                i += 1
            if i + 1 < len(w) and w[i + 1] == VIRAMA:  # half consonant, joins next
                onset += c
                i += 2
                continue
            onset += c
            if i + 1 < len(w) and w[i + 1] in MATRAS:
                syl.append([onset, MATRAS[w[i + 1]], False, True])
                i += 2
            else:
                syl.append([onset, "a", False, False])
                i += 1
            onset = ""
        elif ch in VOWELS:
            syl.append([onset, VOWELS[ch], False, True])
            onset = ""
            i += 1
        elif ch in NASAL:
            if syl:
                syl[-1][2] = True
            i += 1
        elif ch == "ः":
            if syl:
                syl[-1][1] = (syl[-1][1] or "") + "h"
            i += 1
        elif ch in DIGITS:
            syl.append([DIGITS[ch], "", False, True])
            i += 1
        else:  # stray signs
            i += 1
    if onset:
        syl.append([onset, "", False, True])
    if not syl:
        return ""

    keep = [True] * len(syl)
    # word-final inherent vowel drops (but keep it in one-syllable words like "na")
    if len(syl) > 1 and not syl[-1][3] and not syl[-1][2]:
        keep[-1] = False
    # medial: V C(a) C V -> drop, scanning right to left
    for j in range(len(syl) - 2, 0, -1):
        if syl[j][3] or syl[j][2]:
            continue
        nxt_has_vowel = keep[j + 1] and syl[j + 1][1]
        prev_has_vowel = keep[j - 1] and syl[j - 1][1]
        if nxt_has_vowel and prev_has_vowel and len(syl[j][0]) <= 2:
            keep[j] = False

    out = []
    for (cons, vowel, nasal, _), k in zip(syl, keep):
        out.append(cons + (vowel if k else ""))
        if nasal:
            out.append("n")
    return "".join(out)


def romanize(text: str) -> str:
    text = text.replace("।", ".").replace("॥", ".")
    return _WORD.sub(lambda m: _word(m.group(0)), text)
