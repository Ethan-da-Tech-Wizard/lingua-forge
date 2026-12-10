"""Deterministic bidirectional Devanagari <-> Phonetic Hinglish / IAST transliterator.

Self-built with zero external dependencies so both backend indexing and live
interactive typing produce identical, auditable results 100% offline.
"""

from __future__ import annotations

import re
import unicodedata

# Independent vowels (Devanagari -> Phonetic Latin)
INDEPENDENT_VOWELS: dict[str, str] = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ee",
    "उ": "u",
    "ऊ": "oo",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "ऑ": "o",
}

# Dependent vowel signs (matras)
MATRAS: dict[str, str] = {
    "ा": "aa",
    "ि": "i",
    "ी": "ee",
    "ु": "u",
    "ू": "oo",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
    "ॉ": "o",
}

# Consonants (including precomposed nukta forms)
CONSONANTS: dict[str, str] = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "ng",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "ny",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
    "क़": "q",
    "ख़": "kh",
    "ग़": "gh",
    "ज़": "z",
    "ड़": "r",
    "ढ़": "rh",
    "फ़": "f",
    "ळ": "l",
}

# Nukta base + \u093c normalization map
NUKTA_MAP: dict[str, str] = {
    "क\u093c": "q",
    "ख\u093c": "kh",
    "ग\u093c": "gh",
    "ज\u093c": "z",
    "ड\u093c": "r",
    "ढ\u093c": "rh",
    "फ\u093c": "f",
}

DIGITS_DEVA_TO_LATIN: dict[str, str] = {
    "०": "0",
    "१": "1",
    "२": "2",
    "३": "3",
    "४": "4",
    "५": "5",
    "६": "6",
    "७": "7",
    "८": "8",
    "९": "9",
}

HALANT = "\u094d"
ANUSVARA = "\u0902"
CHANDRABINDU = "\u0901"
VISARGA = "\u0903"
NUKTA = "\u093c"
DANDA = "।"

# Common high-frequency Hindi words with canonical conversational Hinglish spelling
CANONICAL_HINGLISH: dict[str, str] = {
    "मैं": "main",
    "हूँ": "hoon",
    "है": "hai",
    "हैं": "hain",
    "हो": "ho",
    "तुम": "tum",
    "आप": "aap",
    "हम": "hum",
    "वह": "vah",
    "यह": "yah",
    "वे": "ve",
    "ये": "ye",
    "क्या": "kya",
    "क्यों": "kyon",
    "कैसे": "kaise",
    "कहाँ": "kahaan",
    "कब": "kab",
    "कौन": "kaun",
    "नहीं": "nahin",
    "हाँ": "haan",
    "नमस्ते": "namaste",
    "धन्यवाद": "dhanyavaad",
    "शुक्रिया": "shukriya",
    "कृपया": "kripya",
    "अच्छा": "achha",
    "अच्छी": "achhi",
    "ठीक": "theek",
    "पानी": "paani",
    "खाना": "khaana",
    "किताब": "kitaab",
    "घर": "ghar",
    "दोस्त": "dost",
    "भारत": "bhaarat",
    "हिन्दी": "hindi",
    "हिंदी": "hindi",
    "अंग्रेज़ी": "angrezi",
    "मुझे": "mujhe",
    "तुम्हें": "tumhein",
    "आपको": "aapko",
    "मेरा": "mera",
    "मेरी": "meri",
    "मेरे": "mere",
    "आपका": "aapka",
    "आपकी": "aapki",
    "और": "aur",
    "या": "ya",
    "लेकिन": "lekin",
    "क्योंकि": "kyonki",
    "बहुत": "bahut",
    "थोड़ा": "thoda",
    "अभी": "abhi",
    "आज": "aaj",
    "कल": "kal",
    "यहाँ": "yahaan",
    "वहाँ": "wahaan",
}

# Reverse map for Latin -> Devanagari high-frequency words (exact ergonomic typing)
LATIN_WORD_OVERRIDES: dict[str, str] = {
    "main": "मैं",
    "mein": "में",
    "hoon": "हूँ",
    "hun": "हूँ",
    "hai": "है",
    "hain": "हैं",
    "ho": "हो",
    "tum": "तुम",
    "aap": "आप",
    "hum": "हम",
    "ham": "हम",
    "vah": "वह",
    "woh": "वह",
    "yah": "यह",
    "yeh": "यह",
    "ve": "वे",
    "ye": "ये",
    "kya": "क्या",
    "kyon": "क्यों",
    "kyun": "क्यों",
    "kaise": "कैसे",
    "kaisa": "कैसा",
    "kaisi": "कैसी",
    "kahan": "कहाँ",
    "kahaan": "कहाँ",
    "kab": "कब",
    "kaun": "कौन",
    "nahi": "नहीं",
    "nahin": "नहीं",
    "haan": "हाँ",
    "han": "हाँ",
    "namaste": "नमस्ते",
    "dhanyavaad": "धन्यवाद",
    "dhanyavad": "धन्यवाद",
    "shukriya": "शुक्रिया",
    "kripya": "कृपया",
    "achha": "अच्छा",
    "accha": "अच्छा",
    "achhi": "अच्छी",
    "theek": "ठीक",
    "thik": "ठीक",
    "paani": "पानी",
    "pani": "पानी",
    "khaana": "खाना",
    "khana": "खाना",
    "kitaab": "किताब",
    "kitab": "किताब",
    "ghar": "घर",
    "dost": "दोस्त",
    "hindi": "हिन्दी",
    "angrezi": "अंग्रेज़ी",
    "mujhe": "मुझे",
    "tumhe": "तुम्हें",
    "tumhein": "तुम्हें",
    "aapko": "आपको",
    "mera": "मेरा",
    "meri": "मेरी",
    "mere": "मेरे",
    "aapka": "आपका",
    "aapki": "आपकी",
    "aapke": "आपके",
    "aur": "और",
    "lekin": "लेकिन",
    "kyonki": "क्योंकि",
    "kyunki": "क्योंकि",
    "bahut": "बहुत",
    "thoda": "थोड़ा",
    "abhi": "अभी",
    "aaj": "आज",
    "kal": "कल",
    "yahan": "यहाँ",
    "yahaan": "यहाँ",
    "wahan": "वहाँ",
    "wahaan": "वहाँ",
    "chahta": "चाहता",
    "chahti": "चाहती",
    "chahiye": "चाहिए",
    "jaata": "जाता",
    "jata": "जाता",
    "jaati": "जाती",
    "jati": "जाती",
    "padhta": "पढ़ता",
    "padhti": "पढ़ती",
    "likhta": "लिखता",
    "bolta": "बोलता",
    "seekhna": "सीखना",
    "sikhna": "सीखना",
    "samajh": "समझ",
    "pyaar": "प्यार",
    "pyar": "प्यार",
    "madad": "मदद",
    "shanti": "शांति",
    "samay": "समय",
    "kaam": "काम",
    "naam": "नाम",
    "desh": "देश",
    "log": "लोग",
    "ladka": "लड़का",
    "ladki": "लड़की",
    "chay": "चाय",
    "chai": "चाय",
    "bazaar": "बाज़ार",
    "bazar": "बाज़ार",
}

# Ordered longest-match-first phonetic consonant & vowel tables for Latin -> Devanagari
LATIN_CONSONANTS: list[tuple[str, str]] = [
    ("chh", "छ"),
    ("kh", "ख"),
    ("gh", "घ"),
    ("ng", "ङ"),
    ("ch", "च"),
    ("jh", "झ"),
    ("ny", "ञ"),
    ("Th", "ठ"),
    ("Dh", "ढ"),
    ("th", "थ"),
    ("dh", "ध"),
    ("ph", "फ"),
    ("bh", "भ"),
    ("sh", "श"),
    ("Sh", "ष"),
    ("rh", "ढ़"),
    ("k", "क"),
    ("q", "क़"),
    ("g", "ग"),
    ("j", "ज"),
    ("z", "ज़"),
    ("T", "ट"),
    ("D", "ड"),
    ("N", "ण"),
    ("t", "त"),
    ("d", "द"),
    ("n", "न"),
    ("p", "प"),
    ("f", "फ़"),
    ("b", "ब"),
    ("m", "म"),
    ("y", "य"),
    ("r", "र"),
    ("l", "ल"),
    ("v", "व"),
    ("w", "व"),
    ("s", "स"),
    ("h", "ह"),
]

LATIN_INDEP_VOWELS: list[tuple[str, str]] = [
    ("aa", "आ"),
    ("ee", "ई"),
    ("ii", "ई"),
    ("oo", "ऊ"),
    ("uu", "ऊ"),
    ("ai", "ऐ"),
    ("au", "औ"),
    ("ri", "ऋ"),
    ("a", "अ"),
    ("i", "इ"),
    ("u", "उ"),
    ("e", "ए"),
    ("o", "ओ"),
]

LATIN_MATRAS: list[tuple[str, str]] = [
    ("aa", "ा"),
    ("ee", "ी"),
    ("ii", "ी"),
    ("oo", "ू"),
    ("uu", "ू"),
    ("ai", "ै"),
    ("au", "ौ"),
    ("a", ""),  # inherent schwa
    ("i", "ि"),
    ("u", "ु"),
    ("e", "े"),
    ("o", "ो"),
]


def has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def _deva_word_to_latin(word: str) -> str:
    norm = unicodedata.normalize("NFC", word)
    if norm in CANONICAL_HINGLISH:
        return CANONICAL_HINGLISH[norm]

    out: list[str] = []
    n = len(norm)
    i = 0
    while i < n:
        ch = norm[i]
        # Handle consonant + nukta sequences
        if i + 1 < n and norm[i : i + 2] in NUKTA_MAP:
            base_latin = NUKTA_MAP[norm[i : i + 2]]
            i += 2
            is_cons = True
        elif ch in CONSONANTS:
            base_latin = CONSONANTS[ch]
            i += 1
            is_cons = True
        else:
            is_cons = False
            base_latin = ""

        if is_cons:
            out.append(base_latin)
            if i < n and norm[i] == HALANT:
                i += 1  # suppress inherent 'a'
            elif i < n and norm[i] in MATRAS:
                out.append(MATRAS[norm[i]])
                i += 1
            else:
                # Hindi schwa deletion rule: drop word-final inherent 'a'
                # unless it's a single-consonant word or preceded by halant conjunct
                is_word_end = i == n or (i == n - 1 and norm[i] in (ANUSVARA, CHANDRABINDU))
                if not is_word_end or len(out) == 1:
                    out.append("a")
            continue

        if ch in INDEPENDENT_VOWELS:
            out.append(INDEPENDENT_VOWELS[ch])
        elif ch in MATRAS:
            out.append(MATRAS[ch])
        elif ch in (ANUSVARA, CHANDRABINDU):
            out.append("n")
        elif ch == VISARGA:
            out.append("h")
        elif ch in DIGITS_DEVA_TO_LATIN:
            out.append(DIGITS_DEVA_TO_LATIN[ch])
        elif ch == DANDA:
            out.append(".")
        else:
            out.append(ch)
        i += 1

    return "".join(out)


def devanagari_to_latin(text: str) -> str:
    """Convert Devanagari text to readable phonetic Hinglish/Latin."""
    if not text:
        return ""
    tokens = re.findall(r"[\u0900-\u097f]+|[^\u0900-\u097f]+", text)
    parts: list[str] = []
    for tok in tokens:
        if has_devanagari(tok):
            parts.append(_deva_word_to_latin(tok))
        else:
            parts.append(tok)
    return "".join(parts)


def _match_prefix(s: str, idx: int, table: list[tuple[str, str]]) -> tuple[str, int] | None:
    for key, val in table:
        if s.startswith(key, idx):
            return val, len(key)
    return None


def _latin_word_to_deva(word: str) -> str:
    low = word.lower()
    if low in LATIN_WORD_OVERRIDES:
        return LATIN_WORD_OVERRIDES[low]

    # Preserve capital T/D/N/S for retroflex if user typed them; otherwise lowercase
    s = "".join(ch if ch in ("T", "D", "N", "S") else ch.lower() for ch in word)
    out: list[str] = []
    n = len(s)
    i = 0

    while i < n:
        # Try consonant first
        cm = _match_prefix(s, i, LATIN_CONSONANTS)
        if cm:
            cons_deva, clen = cm
            i += clen
            # Check for nasalization shortcut 'n' before consonant at end? Keep simple & deterministic:
            vm = _match_prefix(s, i, LATIN_MATRAS)
            if vm:
                matra, vlen = vm
                out.append(cons_deva + matra)
                i += vlen
            else:
                # Consonant followed by another consonant -> conjunct via halant;
                # at end of word -> bare consonant (Hindi implicit schwa drop)
                if i < n and _match_prefix(s, i, LATIN_CONSONANTS):
                    out.append(cons_deva + HALANT)
                else:
                    out.append(cons_deva)
            continue

        # Try independent vowel
        vm_ind = _match_prefix(s, i, LATIN_INDEP_VOWELS)
        if vm_ind:
            vowel_deva, vlen = vm_ind
            out.append(vowel_deva)
            i += vlen
            continue

        # Pass through punctuation/numbers
        if s[i] == ".":
            out.append(DANDA)
        else:
            out.append(s[i])
        i += 1

    return "".join(out)


def latin_to_devanagari(text: str) -> str:
    """Convert phonetic Latin/Hinglish text to Devanagari script."""
    if not text:
        return ""
    tokens = re.findall(r"[A-Za-z]+|[^A-Za-z]+", text)
    parts: list[str] = []
    for tok in tokens:
        if tok[0].isalpha() and tok.isascii():
            parts.append(_latin_word_to_deva(tok))
        else:
            parts.append(tok.replace(".", DANDA))
    return "".join(parts)
