"""Offline-first neural translation engine (Argos Translate) with deterministic fallback.

Every translation returns:
- `translated_text`: Native script output
- `transliteration`: Readable phonetic Hinglish (when Devanagari is involved)
- `engine`: "argos-offline-neural" or "dictionary-fallback"
- `word_breakdown`: Token-level dictionary glosses for active learning
"""

from __future__ import annotations

import re
from typing import Any

from backend.dictionary import DictionaryEngine
from backend.transliterator import devanagari_to_latin, has_devanagari, latin_to_devanagari

try:
    import argostranslate.translate as argos_translate  # type: ignore

    ARGOS_AVAILABLE = True
except Exception:
    argos_translate = None
    ARGOS_AVAILABLE = False


# High-accuracy conversational phrasebook for instant, fluid offline fallback & idiom accuracy
CONVERSATIONAL_PHRASES_EN_HI: dict[str, str] = {
    "hello": "नमस्ते",
    "hi": "नमस्ते",
    "good morning": "सुप्रभात",
    "good night": "शुभ रात्रि",
    "how are you": "आप कैसे हैं?",
    "how are you?": "आप कैसे हैं?",
    "i am fine": "मैं ठीक हूँ।",
    "i am good": "मैं ठीक हूँ।",
    "thank you": "धन्यवाद।",
    "thanks": "धन्यवाद।",
    "please": "कृपया",
    "sorry": "माफ़ कीजिए।",
    "excuse me": "माफ़ कीजिए।",
    "yes": "हाँ",
    "no": "नहीं",
    "what is your name": "आपका नाम क्या है?",
    "what is your name?": "आपका नाम क्या है?",
    "my name is": "मेरा नाम ... है",
    "nice to meet you": "आपसे मिलकर खुशी हुई।",
    "i don't understand": "मुझे समझ नहीं आया।",
    "please speak slowly": "कृपया धीरे बोलिए।",
    "where is the bathroom": "बाथरूम कहाँ है?",
    "how much does this cost": "यह कितने का है?",
    "i need help": "मुझे मदद चाहिए।",
    "i am learning hindi": "मैं हिन्दी सीख रहा हूँ।",
    "see you later": "फिर मिलेंगे।",
}

CONVERSATIONAL_PHRASES_HI_EN: dict[str, str] = {
    "नमस्ते": "Hello / Greetings",
    "आप कैसे हैं": "How are you?",
    "आप कैसे हैं?": "How are you?",
    "मैं ठीक हूँ": "I am fine.",
    "मैं ठीक हूँ।": "I am fine.",
    "धन्यवाद": "Thank you.",
    "शुक्रिया": "Thank you.",
    "माफ़ कीजिए": "Excuse me / Sorry.",
    "आपका नाम क्या है?": "What is your name?",
    "मुझे समझ नहीं आया": "I did not understand.",
    "कृपया धीरे बोलिए": "Please speak slowly.",
    "मुझे मदद चाहिए": "I need help.",
    "फिर मिलेंगे": "See you later.",
}


class TranslationEngine:
    def __init__(self, dictionary: DictionaryEngine) -> None:
        self.dictionary = dictionary

    def installed_pairs(self) -> list[dict[str, str]]:
        if not ARGOS_AVAILABLE or argos_translate is None:
            return []
        try:
            langs = argos_translate.get_installed_languages()
            pairs = []
            for src in langs:
                for dst in langs:
                    if src.code != dst.code and src.get_translation(dst):
                        pairs.append({"from": src.code, "to": dst.code})
            return pairs
        except Exception:
            return []

    def _normalize_lang(self, lang: str) -> str:
        # Map script variants (e.g. hi-Latn) to base language code for MT
        if lang == "hi-Latn":
            return "hi"
        return lang.split("-")[0].lower()

    def translate(self, text: str, source_lang: str, target_lang: str) -> dict[str, Any]:
        raw = text.strip()
        if not raw:
            return {
                "source_text": "",
                "source_lang": source_lang,
                "target_lang": target_lang,
                "translated_text": "",
                "transliteration": "",
                "engine": "noop",
                "word_breakdown": [],
            }

        src_base = self._normalize_lang(source_lang)
        dst_base = self._normalize_lang(target_lang)

        # If source is Hinglish (hi-Latn) or user typed Latin Hindi while source_lang == 'hi'
        working_text = raw
        input_converted_from_latin = False
        if src_base == "hi" and not has_devanagari(raw):
            working_text = latin_to_devanagari(raw)
            input_converted_from_latin = True

        if src_base == dst_base:
            out_text = devanagari_to_latin(working_text) if target_lang == "hi-Latn" else working_text
            return {
                "source_text": raw,
                "normalized_source": working_text,
                "source_lang": source_lang,
                "target_lang": target_lang,
                "translated_text": out_text,
                "transliteration": devanagari_to_latin(working_text) if has_devanagari(working_text) else "",
                "engine": "transliteration",
                "word_breakdown": self._word_breakdown(working_text, src_base),
            }

        translated: str | None = None
        engine_used = "dictionary-fallback"

        # 1. Exact conversational idiom match (more fluid than literal MT for common greetings)
        key = working_text.strip().lower()
        if src_base == "en" and dst_base == "hi" and key in CONVERSATIONAL_PHRASES_EN_HI:
            translated = CONVERSATIONAL_PHRASES_EN_HI[key]
            engine_used = "idiom-verified"
        elif src_base == "hi" and dst_base == "en" and working_text.strip() in CONVERSATIONAL_PHRASES_HI_EN:
            translated = CONVERSATIONAL_PHRASES_HI_EN[working_text.strip()]
            engine_used = "idiom-verified"

        # 2. Offline Argos Translate neural MT
        if translated is None and ARGOS_AVAILABLE and argos_translate is not None:
            try:
                langs = argos_translate.get_installed_languages()
                src_obj = next((l for l in langs if l.code == src_base), None)
                dst_obj = next((l for l in langs if l.code == dst_base), None)
                if src_obj and dst_obj:
                    tx = src_obj.get_translation(dst_obj)
                    if tx:
                        translated = tx.translate(working_text)
                        engine_used = "argos-offline-neural"
            except Exception:
                translated = None

        # 3. Deterministic dictionary word-by-word fallback (never crashes offline)
        if translated is None:
            translated = self._dictionary_fallback(working_text, src_base, dst_base)
            engine_used = "dictionary-fallback"

        if target_lang == "hi-Latn" and has_devanagari(translated):
            display_text = devanagari_to_latin(translated)
            translit = display_text
        else:
            display_text = translated
            translit = devanagari_to_latin(translated) if has_devanagari(translated) else ""

        return {
            "source_text": raw,
            "normalized_source": working_text if input_converted_from_latin else raw,
            "source_lang": source_lang,
            "target_lang": target_lang,
            "translated_text": display_text,
            "transliteration": translit,
            "engine": engine_used,
            "word_breakdown": self._word_breakdown(working_text, src_base),
        }

    def _dictionary_fallback(self, text: str, src_base: str, dst_base: str) -> str:
        tokens = re.findall(r"[\w\u0900-\u097f]+|[^\w\u0900-\u097f]+", text)
        out: list[str] = []
        for tok in tokens:
            if not re.match(r"[\w\u0900-\u097f]+", tok):
                out.append(tok)
                continue
            entry = self.dictionary.lookup_word(tok, lang_code="hi")
            if entry:
                if src_base == "en" and dst_base == "hi":
                    out.append(entry["lemma"])
                elif src_base == "hi" and dst_base == "en" and entry["glosses"]:
                    out.append(entry["glosses"][0])
                else:
                    out.append(tok)
            else:
                out.append(tok)
        return "".join(out)

    def _word_breakdown(self, text: str, src_base: str) -> list[dict[str, Any]]:
        tokens = re.findall(r"[\w\u0900-\u097f]+", text)[:20]
        breakdown = []
        for tok in tokens:
            entry = self.dictionary.lookup_word(tok, lang_code="hi")
            if entry:
                breakdown.append(
                    {
                        "token": tok,
                        "lemma": entry["lemma"],
                        "transliteration": entry["transliteration"],
                        "pos": entry["pos"],
                        "glosses": entry["glosses"][:3],
                    }
                )
            else:
                breakdown.append(
                    {
                        "token": tok,
                        "lemma": tok,
                        "transliteration": devanagari_to_latin(tok) if has_devanagari(tok) else "",
                        "pos": "unknown",
                        "glosses": [],
                    }
                )
        return breakdown
