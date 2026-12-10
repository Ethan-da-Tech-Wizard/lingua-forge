"""Deterministic Grammar-Law Validator & Sentence Structure Builder.

Validates Hindi and English sentences deterministically using explicit rules
linked to canonical grammar law IDs (`packs/<lang>/grammar_laws.json`), and
generates exact structural fixes + localized explanations in ANY `ui_lang`.
"""

from __future__ import annotations

import re
from typing import Any

from backend.pack_loader import PackRegistry
from backend.transliterator import devanagari_to_latin, has_devanagari, latin_to_devanagari

HINDI_COPULAS = {"हूँ", "है", "हैं", "हो"}
HINDI_POSTPOSITIONS = {"में", "पर", "से", "को", "ने", "का", "की", "के", "तक"}

# Exact oblique substitutions before postpositions
HINDI_PRONOUN_OBLIQUE_FIXES: dict[tuple[str, str], str] = {
    ("मैं", "को"): "मुझे",
    ("मैं", "ने"): "मैंने",
    ("तुम", "को"): "तुम्हें",
    ("तुम", "ने"): "तुमने",
    ("आप", "ने"): "आपने",
    ("हम", "को"): "हमें",
    ("हम", "ने"): "हमने",
    ("वह", "ने"): "उसने",
    ("वह", "को"): "उसे",
    ("वह", "में"): "उसमें",
    ("वह", "पर"): "उसपर",
    ("वह", "से"): "उससे",
    ("यह", "ने"): "इसने",
    ("यह", "को"): "इसे",
    ("यह", "में"): "इसमें",
    ("यह", "पर"): "इसपर",
    ("वे", "ने"): "उन्होंने",
    ("वे", "को"): "उन्हें",
}

HINDI_AA_NOUN_OBLIQUE: dict[str, str] = {
    "लड़का": "लड़के",
    "कमरा": "कमरे",
    "बच्चा": "बच्चे",
    "दरवाज़ा": "दरवाज़े",
    "रास्ता": "रास्ते",
    "पैसा": "पैसे",
    "कपड़ा": "कपड़े",
    "कुत्ता": "कुत्ते",
    "बेटा": "बेटे",
}

HINDI_SUBJECT_COPULA: dict[str, str] = {
    "मैं": "हूँ",
    "तुम": "हो",
    "आप": "हैं",
    "हम": "हैं",
    "वे": "हैं",
    "ये": "हैं",
    "वह": "है",
    "यह": "है",
    "तू": "है",
}

ENGLISH_3SG_VERBS: dict[str, str] = {
    "go": "goes",
    "do": "does",
    "have": "has",
    "eat": "eats",
    "drink": "drinks",
    "read": "reads",
    "write": "writes",
    "speak": "speaks",
    "like": "likes",
    "want": "wants",
    "know": "knows",
    "live": "lives",
    "work": "works",
    "learn": "learns",
    "play": "plays",
    "see": "sees",
    "make": "makes",
}


class GrammarEngine:
    def __init__(self, registry: PackRegistry) -> None:
        self.registry = registry

    def _make_diag(
        self,
        law_id: str,
        ui_lang: str,
        severity: str,
        issue: str,
        fix_hint: str,
    ) -> dict[str, Any]:
        law = self.registry.resolve_law(law_id, ui_lang=ui_lang)
        return {
            "law_id": law_id,
            "severity": severity,
            "issue": issue,
            "fix_hint": fix_hint,
            "law_title": law["title"] if law else law_id,
            "law_summary": law["summary"] if law else "",
            "law_explanation": law["explanation"] if law else "",
            "law_pattern": law["pattern"] if law else "",
        }

    def validate(self, text: str, lang_code: str = "hi", ui_lang: str = "en") -> dict[str, Any]:
        raw = text.strip()
        if not raw:
            return {
                "valid": False,
                "lang_code": lang_code,
                "ui_lang": ui_lang,
                "input": raw,
                "normalized_input": raw,
                "transliteration": "",
                "suggested_fix": "",
                "suggested_fix_transliteration": "",
                "diagnostics": [],
            }

        if lang_code in ("hi", "hi-Latn"):
            return self._validate_hindi(raw, ui_lang)
        if lang_code == "en":
            return self._validate_english(raw, ui_lang)

        return {
            "valid": True,
            "lang_code": lang_code,
            "ui_lang": ui_lang,
            "input": raw,
            "normalized_input": raw,
            "transliteration": "",
            "suggested_fix": raw,
            "suggested_fix_transliteration": "",
            "diagnostics": [],
        }

    def _validate_hindi(self, raw: str, ui_lang: str) -> dict[str, Any]:
        working = raw if has_devanagari(raw) else latin_to_devanagari(raw)
        diagnostics: list[dict[str, Any]] = []

        # Track trailing punctuation
        end_punct = ""
        body = working.strip()
        if body and body[-1] in ("।", ".", "?", "!"):
            end_punct = body[-1]
            body = body[:-1].strip()

        tokens = body.split()
        fixed_tokens = list(tokens)

        # Rule 1: Postposition cannot appear at index 0
        if fixed_tokens and fixed_tokens[0] in HINDI_POSTPOSITIONS:
            diagnostics.append(
                self._make_diag(
                    "hi.syntax.postpositions",
                    ui_lang,
                    "error",
                    f"Postposition '{fixed_tokens[0]}' cannot come before the noun.",
                    f"Move '{fixed_tokens[0]}' after its noun (e.g., '{fixed_tokens[1]} {fixed_tokens[0]}')."
                    if len(fixed_tokens) > 1
                    else "Place the postposition after a noun.",
                )
            )
            if len(fixed_tokens) >= 2:
                fixed_tokens[0], fixed_tokens[1] = fixed_tokens[1], fixed_tokens[0]

        # Rule 2: Oblique case before postpositions (pronouns & -aa masculine nouns)
        i = 0
        new_tokens: list[str] = []
        while i < len(fixed_tokens):
            tok = fixed_tokens[i]
            nxt = fixed_tokens[i + 1] if i + 1 < len(fixed_tokens) else ""
            if (tok, nxt) in HINDI_PRONOUN_OBLIQUE_FIXES:
                fused = HINDI_PRONOUN_OBLIQUE_FIXES[(tok, nxt)]
                diagnostics.append(
                    self._make_diag(
                        "hi.case.oblique_before_postposition",
                        ui_lang,
                        "error",
                        f"'{tok} {nxt}' must fuse into the oblique pronoun form '{fused}'.",
                        f"Replace '{tok} {nxt}' with '{fused}'.",
                    )
                )
                new_tokens.append(fused)
                i += 2
                continue
            if tok in HINDI_AA_NOUN_OBLIQUE and nxt in HINDI_POSTPOSITIONS:
                obl = HINDI_AA_NOUN_OBLIQUE[tok]
                diagnostics.append(
                    self._make_diag(
                        "hi.case.oblique_before_postposition",
                        ui_lang,
                        "error",
                        f"Masculine -आ noun '{tok}' must take oblique form '{obl}' before postposition '{nxt}'.",
                        f"Change '{tok} {nxt}' to '{obl} {nxt}'.",
                    )
                )
                new_tokens.append(obl)
                i += 1
                continue
            new_tokens.append(tok)
            i += 1
        fixed_tokens = new_tokens

        # Rule 3: Negation 'नहीं' placed at very end after copula
        if len(fixed_tokens) >= 2 and fixed_tokens[-1] == "नहीं":
            diagnostics.append(
                self._make_diag(
                    "hi.syntax.negation_placement",
                    ui_lang,
                    "error",
                    "'नहीं' should come immediately before the verb, not at the very end.",
                    "Move 'नहीं' before the verb/copula.",
                )
            )
            fixed_tokens.pop()
            insert_pos = max(1, len(fixed_tokens) - 2) if fixed_tokens[-1] in HINDI_COPULAS else max(1, len(fixed_tokens) - 1)
            fixed_tokens.insert(insert_pos, "नहीं")

        # Rule 4: SOV Word Order — copula stuck in middle of sentence (e.g., "मैं हूँ ठीक" or "मैं पीता हूँ पानी")
        copula_indices = [idx for idx, t in enumerate(fixed_tokens) if t in HINDI_COPULAS]
        if copula_indices and copula_indices[-1] < len(fixed_tokens) - 1:
            c_idx = copula_indices[-1]
            # Check if verb+copula preceded an object (e.g. "मैं पीता हूँ पानी")
            if c_idx >= 2 and re.search(r"(ता|ती|ते|रहा|रही|रहे)$", fixed_tokens[c_idx - 1]):
                verb_chunk = fixed_tokens[c_idx - 1 : c_idx + 1]
                tail = fixed_tokens[c_idx + 1 :]
                reordered = fixed_tokens[: c_idx - 1] + tail + verb_chunk
            else:
                cop = fixed_tokens[c_idx]
                reordered = fixed_tokens[:c_idx] + fixed_tokens[c_idx + 1 :] + [cop]
            diagnostics.append(
                self._make_diag(
                    "hi.syntax.sov_order",
                    ui_lang,
                    "error",
                    f"Copula '{fixed_tokens[c_idx]}' is in the middle of the clause instead of the end (SOV).",
                    f"Move the verb/copula to the end: '{' '.join(reordered)}'.",
                )
            )
            fixed_tokens = reordered

        # Rule 5: Copula Agreement with Subject Pronoun
        if fixed_tokens and fixed_tokens[-1] in HINDI_COPULAS:
            subj = fixed_tokens[0]
            if subj == "क्या" and len(fixed_tokens) > 1:
                subj = fixed_tokens[1]
            expected = HINDI_SUBJECT_COPULA.get(subj)
            actual = fixed_tokens[-1]
            if expected and actual != expected:
                diagnostics.append(
                    self._make_diag(
                        "hi.verb.copula_agreement",
                        ui_lang,
                        "error",
                        f"Subject '{subj}' requires copula '{expected}', not '{actual}'.",
                        f"Replace '{actual}' with '{expected}'.",
                    )
                )
                fixed_tokens[-1] = expected

        # Rule 6: Gender & Number Agreement (common high-impact checks)
        for idx in range(len(fixed_tokens) - 1):
            w1, w2 = fixed_tokens[idx], fixed_tokens[idx + 1]
            if w1 == "लड़का" and w2.endswith("ी") and w2 in ("अच्छी", "बड़ी", "छोटी", "बुरी"):
                masc = w2[:-1] + "ा"
                diagnostics.append(
                    self._make_diag(
                        "hi.agreement.gender_number",
                        ui_lang,
                        "error",
                        f"Masculine noun 'लड़का' cannot pair with feminine adjective '{w2}'.",
                        f"Change '{w2}' to '{masc}'.",
                    )
                )
                fixed_tokens[idx + 1] = masc
            elif w1 == "लड़की" and w2 in ("अच्छा", "बड़ा", "छोटा", "बुरा"):
                fem = w2[:-1] + "ी"
                diagnostics.append(
                    self._make_diag(
                        "hi.agreement.gender_number",
                        ui_lang,
                        "error",
                        f"Feminine noun 'लड़की' cannot pair with masculine adjective '{w2}'.",
                        f"Change '{w2}' to '{fem}'.",
                    )
                )
                fixed_tokens[idx + 1] = fem

        # Respectful 'आप' or plural 'हम/वे' with singular '-ता' participle
        subj_first = fixed_tokens[1] if (len(fixed_tokens) > 1 and fixed_tokens[0] == "क्या") else (fixed_tokens[0] if fixed_tokens else "")
        if subj_first in ("आप", "हम", "वे", "ये"):
            for idx, tok in enumerate(fixed_tokens):
                if tok.endswith("ता") and len(tok) >= 3:
                    pl_form = tok[:-2] + "ते"
                    diagnostics.append(
                        self._make_diag(
                            "hi.agreement.gender_number",
                            ui_lang,
                            "error",
                            f"Subject '{subj_first}' takes plural/respectful '-ते' verb ending, not singular '{tok}'.",
                            f"Change '{tok}' to '{pl_form}'.",
                        )
                    )
                    fixed_tokens[idx] = pl_form

        # Rule 7: Devanagari Purn Viram (।) instead of ASCII period (.)
        is_question = (
            end_punct == "?"
            or any(q in fixed_tokens for q in ("क्या", "कहाँ", "कब", "क्यों", "कैसे", "कौन"))
        )
        final_punct = "?" if is_question else "।"
        if end_punct == "." and not is_question:
            diagnostics.append(
                self._make_diag(
                    "hi.script.danda_punctuation",
                    ui_lang,
                    "warning",
                    "Devanagari statements use Purn Viram '।' instead of an English period '.'.",
                    "Replace '.' with '।'.",
                )
            )

        suggested = " ".join(fixed_tokens) + final_punct
        errors_only = [d for d in diagnostics if d["severity"] == "error"]
        return {
            "valid": len(errors_only) == 0,
            "lang_code": "hi",
            "ui_lang": ui_lang,
            "input": raw,
            "normalized_input": working,
            "transliteration": devanagari_to_latin(working),
            "suggested_fix": suggested,
            "suggested_fix_transliteration": devanagari_to_latin(suggested),
            "diagnostics": diagnostics,
        }

    def _validate_english(self, raw: str, ui_lang: str) -> dict[str, Any]:
        diagnostics: list[dict[str, Any]] = []
        end_punct = raw[-1] if raw[-1] in (".", "?", "!") else "."
        body = raw[:-1].strip() if raw[-1] in (".", "?", "!") else raw.strip()
        tokens = body.split()
        fixed = list(tokens)

        if len(fixed) >= 2:
            s0 = fixed[0].lower()
            v1 = fixed[1].lower()

            # Rule 1: Copula Subject-Verb Agreement
            if s0 == "i" and v1 in ("is", "are"):
                diagnostics.append(
                    self._make_diag(
                        "en.agreement.subject_verb",
                        ui_lang,
                        "error",
                        f"Subject 'I' requires 'am', not '{fixed[1]}'.",
                        "Replace with 'I am'.",
                    )
                )
                fixed[1] = "am"
            elif s0 in ("he", "she", "it") and v1 in ("am", "are"):
                diagnostics.append(
                    self._make_diag(
                        "en.agreement.subject_verb",
                        ui_lang,
                        "error",
                        f"3rd-person singular '{fixed[0]}' requires 'is', not '{fixed[1]}'.",
                        f"Replace with '{fixed[0]} is'.",
                    )
                )
                fixed[1] = "is"
            elif s0 in ("we", "you", "they") and v1 in ("is", "am"):
                diagnostics.append(
                    self._make_diag(
                        "en.agreement.subject_verb",
                        ui_lang,
                        "error",
                        f"Subject '{fixed[0]}' requires 'are', not '{fixed[1]}'.",
                        f"Replace with '{fixed[0]} are'.",
                    )
                )
                fixed[1] = "are"
            elif s0 in ("he", "she", "it") and v1 in ENGLISH_3SG_VERBS:
                inflected = ENGLISH_3SG_VERBS[v1]
                diagnostics.append(
                    self._make_diag(
                        "en.agreement.subject_verb",
                        ui_lang,
                        "error",
                        f"3rd-person singular '{fixed[0]}' requires '{inflected}', not '{fixed[1]}'.",
                        f"Change '{fixed[1]}' to '{inflected}'.",
                    )
                )
                fixed[1] = inflected

            # Rule 2: Do-support ("I no go" / "He no like")
            if v1 == "no" and len(fixed) >= 3 and fixed[2].lower() in ENGLISH_3SG_VERBS:
                aux = "does not" if s0 in ("he", "she", "it") else "do not"
                diagnostics.append(
                    self._make_diag(
                        "en.syntax.do_support",
                        ui_lang,
                        "error",
                        "English verbs require 'do not / does not' rather than bare 'no'.",
                        f"Replace 'no' with '{aux}'.",
                    )
                )
                fixed[1] = aux
            # Rule 3: SOV transfer error ("I water drink" -> "I drink water")
            elif len(fixed) == 3 and fixed[2].lower() in ENGLISH_3SG_VERBS and v1 not in ENGLISH_3SG_VERBS and v1 not in ("am", "is", "are", "do", "does", "did", "can", "will", "not", "no"):
                verb_fixed = ENGLISH_3SG_VERBS[fixed[2].lower()] if s0 in ("he", "she", "it") else fixed[2]
                diagnostics.append(
                    self._make_diag(
                        "en.syntax.svo_order",
                        ui_lang,
                        "error",
                        f"English uses Subject-Verb-Object (SVO), not SOV ('{fixed[1]} {fixed[2]}').",
                        f"Place the verb before the object: '{fixed[0]} {verb_fixed} {fixed[1]}'.",
                    )
                )
                fixed = [fixed[0], verb_fixed, fixed[1]]

        # Rule 4: a vs an
        for idx in range(len(fixed) - 1):
            art = fixed[idx].lower()
            nxt = fixed[idx + 1].lower()
            starts_vowel = bool(re.match(r"^[aeiou]", nxt)) and not nxt.startswith(("uni", "use", "one"))
            if art == "a" and starts_vowel:
                diagnostics.append(
                    self._make_diag(
                        "en.determiner.a_vs_an",
                        ui_lang,
                        "error",
                        f"Use 'an' before vowel-sound word '{fixed[idx + 1]}', not 'a'.",
                        f"Change 'a {fixed[idx + 1]}' to 'an {fixed[idx + 1]}'.",
                    )
                )
                fixed[idx] = "An" if fixed[idx][0].isupper() else "an"
            elif art == "an" and not starts_vowel and nxt not in ("hour", "honest", "honor"):
                diagnostics.append(
                    self._make_diag(
                        "en.determiner.a_vs_an",
                        ui_lang,
                        "error",
                        f"Use 'a' before consonant-sound word '{fixed[idx + 1]}', not 'an'.",
                        f"Change 'an {fixed[idx + 1]}' to 'a {fixed[idx + 1]}'.",
                    )
                )
                fixed[idx] = "A" if fixed[idx][0].isupper() else "a"

        # Rule 5: Double negative
        low_text = " ".join(t.lower() for t in fixed)
        if re.search(r"\b(don't|doesn't|do not|does not|didn't)\b.*\bnothing\b", low_text):
            diagnostics.append(
                self._make_diag(
                    "en.syntax.no_double_negative",
                    ui_lang,
                    "error",
                    "Avoid combining a negative auxiliary with 'nothing'.",
                    "Replace 'nothing' with 'anything'.",
                )
            )
            fixed = ["anything" if t.lower() == "nothing" else t for t in fixed]

        suggested = " ".join(fixed) + end_punct
        errors_only = [d for d in diagnostics if d["severity"] == "error"]
        return {
            "valid": len(errors_only) == 0,
            "lang_code": "en",
            "ui_lang": ui_lang,
            "input": raw,
            "normalized_input": raw,
            "transliteration": "",
            "suggested_fix": suggested,
            "suggested_fix_transliteration": "",
            "diagnostics": diagnostics,
        }

    def build_sentence(
        self,
        lang_code: str,
        subject: str,
        obj: str,
        verb_stem: str,
        tense: str = "present_habitual",
        gender: str = "m",
        polarity: str = "affirmative",
        is_question: bool = False,
        ui_lang: str = "en",
    ) -> dict[str, Any]:
        """Deterministically assemble a guaranteed grammatically valid sentence from slots."""
        if lang_code == "hi":
            return self._build_hindi_sentence(subject, obj, verb_stem, tense, gender, polarity, is_question, ui_lang)
        return self._build_english_sentence(subject, obj, verb_stem, tense, polarity, is_question, ui_lang)

    def _build_hindi_sentence(
        self,
        subject: str,
        obj: str,
        verb_stem: str,
        tense: str,
        gender: str,
        polarity: str,
        is_question: bool,
        ui_lang: str,
    ) -> dict[str, Any]:
        applied_laws = ["hi.syntax.sov_order", "hi.verb.copula_agreement", "hi.agreement.gender_number"]
        copula = HINDI_SUBJECT_COPULA.get(subject, "है")
        is_plural_or_formal = subject in ("आप", "हम", "वे", "ये")

        if tense == "present_continuous":
            prog = "रही" if gender == "f" else ("रहे" if is_plural_or_formal else "रहा")
            verb_phrase = f"{verb_stem} {prog}"
        elif tense == "future":
            if subject == "मैं":
                verb_phrase = f"{verb_stem}ऊँगी" if gender == "f" else f"{verb_stem}ऊँगा"
            elif is_plural_or_formal:
                verb_phrase = f"{verb_stem}एँगी" if gender == "f" else f"{verb_stem}एँगे"
            else:
                verb_phrase = f"{verb_stem}एगी" if gender == "f" else f"{verb_stem}एगा"
            copula = ""
        else:  # present_habitual
            suffix = "ती" if gender == "f" else ("ते" if is_plural_or_formal else "ता")
            verb_phrase = f"{verb_stem}{suffix}"

        parts: list[str] = []
        slots: list[dict[str, str]] = []
        if is_question:
            parts.append("क्या")
            slots.append({"role": "Question Marker", "value": "क्या"})
            applied_laws.append("hi.syntax.question_formation")

        parts.append(subject)
        slots.append({"role": "Subject", "value": subject})

        if obj.strip():
            parts.append(obj.strip())
            slots.append({"role": "Object", "value": obj.strip()})

        if polarity == "negative":
            parts.append("नहीं")
            slots.append({"role": "Negation", "value": "नहीं"})
            applied_laws.append("hi.syntax.negation_placement")

        parts.append(verb_phrase)
        slots.append({"role": "Verb", "value": verb_phrase})

        if copula:
            parts.append(copula)
            slots.append({"role": "Auxiliary / Copula", "value": copula})

        punct = "?" if is_question else "।"
        applied_laws.append("hi.script.danda_punctuation")
        sentence = " ".join(parts) + punct

        return {
            "lang_code": "hi",
            "sentence": sentence,
            "transliteration": devanagari_to_latin(sentence),
            "slots": slots,
            "valid": True,
            "laws_applied": [self.registry.resolve_law(lid, ui_lang=ui_lang) for lid in dict.fromkeys(applied_laws)],
        }

    def _build_english_sentence(
        self,
        subject: str,
        obj: str,
        verb_base: str,
        tense: str,
        polarity: str,
        is_question: bool,
        ui_lang: str,
    ) -> dict[str, Any]:
        applied_laws = ["en.syntax.svo_order", "en.agreement.subject_verb"]
        s_low = subject.lower()
        is_3sg = s_low in ("he", "she", "it")
        slots: list[dict[str, str]] = []

        if polarity == "negative" or is_question:
            applied_laws.append("en.syntax.do_support")

        aux = "does" if is_3sg else "do"
        if is_question:
            verb_part = f"not {verb_base}" if polarity == "negative" else verb_base
            sentence = f"{aux.capitalize()} {subject.lower() if subject != 'I' else 'I'} {verb_part} {obj}".strip() + "?"
            slots = [
                {"role": "Auxiliary", "value": aux.capitalize()},
                {"role": "Subject", "value": subject},
                {"role": "Verb", "value": verb_part},
                {"role": "Object", "value": obj},
            ]
        elif polarity == "negative":
            sentence = f"{subject} {aux} not {verb_base} {obj}".strip() + "."
            slots = [
                {"role": "Subject", "value": subject},
                {"role": "Auxiliary + Negation", "value": f"{aux} not"},
                {"role": "Verb", "value": verb_base},
                {"role": "Object", "value": obj},
            ]
        else:
            v_surface = ENGLISH_3SG_VERBS.get(verb_base.lower(), f"{verb_base}s") if is_3sg else verb_base
            sentence = f"{subject} {v_surface} {obj}".strip() + "."
            slots = [
                {"role": "Subject", "value": subject},
                {"role": "Verb", "value": v_surface},
                {"role": "Object", "value": obj},
            ]

        return {
            "lang_code": "en",
            "sentence": sentence,
            "transliteration": "",
            "slots": slots,
            "valid": True,
            "laws_applied": [self.registry.resolve_law(lid, ui_lang=ui_lang) for lid in dict.fromkeys(applied_laws)],
        }
