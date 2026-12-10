//! Pure-Rust Deterministic Grammar-Law Validator & Sentence Structure Builder.

use crate::packs::PackRegistry;
use crate::transliterator::{devanagari_to_latin, has_devanagari, latin_to_devanagari};

#[derive(Debug, Clone)]
pub struct Diagnostic {
    pub law_id: String,
    pub severity: String,
    pub law_title: String,
    pub issue: String,
    pub fix_hint: String,
    pub law_explanation: String,
}

#[derive(Debug, Clone)]
pub struct ValidationResult {
    pub valid: bool,
    pub normalized_input: String,
    pub transliteration: String,
    pub suggested_fix: String,
    pub suggested_fix_transliteration: String,
    pub diagnostics: Vec<Diagnostic>,
}

#[derive(Debug, Clone)]
pub struct BuiltSentence {
    pub sentence: String,
    pub transliteration: String,
    pub slots_summary: String,
    pub laws_summary: String,
}

fn is_hindi_copula(t: &str) -> bool {
    matches!(t, "हूँ" | "है" | "हैं" | "हो")
}

fn is_hindi_postposition(t: &str) -> bool {
    matches!(t, "में" | "पर" | "से" | "को" | "ने" | "का" | "की" | "के" | "तक")
}

fn hindi_pronoun_oblique(p: &str, post: &str) -> Option<&'static str> {
    match (p, post) {
        ("मैं", "को") => Some("मुझे"),
        ("मैं", "ने") => Some("मैंने"),
        ("तुम", "को") => Some("तुम्हें"),
        ("तुम", "ने") => Some("तुमने"),
        ("आप", "ने") => Some("आपने"),
        ("हम", "को") => Some("हमें"),
        ("हम", "ने") => Some("हमने"),
        ("वह", "ने") => Some("उसने"),
        ("वह", "को") => Some("उसे"),
        ("वह", "में") => Some("उसमें"),
        ("यह", "ने") => Some("इसने"),
        ("यह", "को") => Some("इसे"),
        ("वे", "ने") => Some("उन्होंने"),
        _ => None,
    }
}

fn hindi_aa_noun_oblique(n: &str) -> Option<&'static str> {
    match n {
        "लड़का" => Some("लड़के"),
        "कमरा" => Some("कमरे"),
        "बच्चा" => Some("बच्चे"),
        "दरवाज़ा" => Some("दरवाज़े"),
        "रास्ता" => Some("रास्ते"),
        "पैसा" => Some("पैसे"),
        "बेटा" => Some("बेटे"),
        _ => None,
    }
}

fn hindi_subject_copula(s: &str) -> Option<&'static str> {
    match s {
        "मैं" => Some("हूँ"),
        "तुम" => Some("हो"),
        "आप" | "हम" | "वे" | "ये" => Some("हैं"),
        "वह" | "यह" | "तू" => Some("है"),
        _ => None,
    }
}

fn english_3sg(v: &str) -> Option<&'static str> {
    match v {
        "go" => Some("goes"), "do" => Some("does"), "have" => Some("has"),
        "eat" => Some("eats"), "drink" => Some("drinks"), "read" => Some("reads"),
        "write" => Some("writes"), "speak" => Some("speaks"), "like" => Some("likes"),
        "want" => Some("wants"), "know" => Some("knows"), "live" => Some("lives"),
        "work" => Some("works"), "learn" => Some("learns"), "see" => Some("sees"),
        _ => None,
    }
}

fn make_diag(reg: &PackRegistry, law_id: &str, ui_lang: &str, severity: &str, issue: String, fix_hint: String) -> Diagnostic {
    let resolved = reg.resolve_law(law_id, ui_lang);
    Diagnostic {
        law_id: law_id.to_string(),
        severity: severity.to_string(),
        law_title: resolved.as_ref().map(|l| l.title.clone()).unwrap_or_else(|| law_id.to_string()),
        issue,
        fix_hint,
        law_explanation: resolved.map(|l| l.explanation).unwrap_or_default(),
    }
}

pub fn validate_sentence(reg: &PackRegistry, text: &str, lang_code: &str, ui_lang: &str) -> ValidationResult {
    let raw = text.trim();
    if raw.is_empty() {
        return ValidationResult {
            valid: false,
            normalized_input: String::new(),
            transliteration: String::new(),
            suggested_fix: String::new(),
            suggested_fix_transliteration: String::new(),
            diagnostics: vec![],
        };
    }
    if lang_code == "en" {
        validate_english(reg, raw, ui_lang)
    } else {
        validate_hindi(reg, raw, ui_lang)
    }
}

fn validate_hindi(reg: &PackRegistry, raw: &str, ui_lang: &str) -> ValidationResult {
    let working = if has_devanagari(raw) {
        raw.to_string()
    } else {
        latin_to_devanagari(raw)
    };

    let mut diagnostics: Vec<Diagnostic> = Vec::new();
    let mut end_punct = '\0';
    let mut body = working.trim().to_string();
    if let Some(last) = body.chars().last() {
        if matches!(last, '।' | '.' | '?' | '!') {
            end_punct = last;
            body.pop();
            body = body.trim().to_string();
        }
    }

    let mut fixed: Vec<String> = body.split_whitespace().map(|s| s.to_string()).collect();

    // 1. Postposition at index 0
    if fixed.len() >= 2 && is_hindi_postposition(&fixed[0]) {
        let p = fixed[0].clone();
        let n = fixed[1].clone();
        diagnostics.push(make_diag(
            reg,
            "hi.syntax.postpositions",
            ui_lang,
            "error",
            format!("Postposition '{}' cannot come before '{}'.", p, n),
            format!("Reorder to '{} {}'.", n, p),
        ));
        fixed.swap(0, 1);
    }

    // 2. Oblique case before postpositions
    let mut next_fixed: Vec<String> = Vec::new();
    let mut i = 0;
    while i < fixed.len() {
        let tok = &fixed[i];
        let nxt = fixed.get(i + 1).map(|s| s.as_str()).unwrap_or("");
        if let Some(fused) = hindi_pronoun_oblique(tok, nxt) {
            diagnostics.push(make_diag(
                reg,
                "hi.case.oblique_before_postposition",
                ui_lang,
                "error",
                format!("'{} {}' must fuse into oblique form '{}'.", tok, nxt, fused),
                format!("Replace '{} {}' with '{}'.", tok, nxt, fused),
            ));
            next_fixed.push(fused.to_string());
            i += 2;
            continue;
        }
        if is_hindi_postposition(nxt) {
            if let Some(obl) = hindi_aa_noun_oblique(tok) {
                diagnostics.push(make_diag(
                    reg,
                    "hi.case.oblique_before_postposition",
                    ui_lang,
                    "error",
                    format!("Masculine -आ noun '{}' becomes '{}' before '{}'.", tok, obl, nxt),
                    format!("Change '{} {}' to '{} {}'.", tok, nxt, obl, nxt),
                ));
                next_fixed.push(obl.to_string());
                i += 1;
                continue;
            }
        }
        next_fixed.push(tok.clone());
        i += 1;
    }
    fixed = next_fixed;

    // 3. Negation 'नहीं' at very end
    if fixed.len() >= 2 && fixed.last().map(|s| s.as_str()) == Some("नहीं") {
        diagnostics.push(make_diag(
            reg,
            "hi.syntax.negation_placement",
            ui_lang,
            "error",
            "'नहीं' must sit before the verb, not at the very end.".to_string(),
            "Move 'नहीं' immediately before the verb/copula.".to_string(),
        ));
        fixed.pop();
        let pos = if fixed.last().map(|s| is_hindi_copula(s)).unwrap_or(false) {
            fixed.len().saturating_sub(2).max(1)
        } else {
            fixed.len().saturating_sub(1).max(1)
        };
        fixed.insert(pos, "नहीं".to_string());
    }

    // 4. SOV Word Order — copula stuck in middle
    if let Some(c_idx) = fixed.iter().rposition(|t| is_hindi_copula(t)) {
        if c_idx + 1 < fixed.len() {
            let cop = fixed[c_idx].clone();
            let reordered: Vec<String> = if c_idx >= 2
                && (fixed[c_idx - 1].ends_with("ता")
                    || fixed[c_idx - 1].ends_with("ती")
                    || fixed[c_idx - 1].ends_with("ते"))
            {
                let mut r = fixed[..c_idx - 1].to_vec();
                r.extend_from_slice(&fixed[c_idx + 1..]);
                r.push(fixed[c_idx - 1].clone());
                r.push(cop.clone());
                r
            } else {
                let mut r = fixed[..c_idx].to_vec();
                r.extend_from_slice(&fixed[c_idx + 1..]);
                r.push(cop.clone());
                r
            };
            diagnostics.push(make_diag(
                reg,
                "hi.syntax.sov_order",
                ui_lang,
                "error",
                format!("Copula '{}' is in the middle instead of the end (SOV).", cop),
                format!("Move verb/copula to the end: '{}'.", reordered.join(" ")),
            ));
            fixed = reordered;
        }
    }

    // 5. Copula Agreement
    if let Some(last) = fixed.last().cloned() {
        if is_hindi_copula(&last) && !fixed.is_empty() {
            let subj = if fixed[0] == "क्या" && fixed.len() > 1 {
                &fixed[1]
            } else {
                &fixed[0]
            };
            if let Some(expected) = hindi_subject_copula(subj) {
                if last != expected {
                    diagnostics.push(make_diag(
                        reg,
                        "hi.verb.copula_agreement",
                        ui_lang,
                        "error",
                        format!("Subject '{}' requires copula '{}', not '{}'.", subj, expected, last),
                        format!("Replace '{}' with '{}'.", last, expected),
                    ));
                    if let Some(slot) = fixed.last_mut() {
                        *slot = expected.to_string();
                    }
                }
            }
        }
    }

    // 6. Gender / Number agreement
    for idx in 0..fixed.len().saturating_sub(1) {
        let w1 = fixed[idx].clone();
        let w2 = fixed[idx + 1].clone();
        if w1 == "लड़का" && matches!(w2.as_str(), "अच्छी" | "बड़ी" | "छोटी" | "बुरी") {
            let masc = format!("{}ा", w2.trim_end_matches('ी'));
            diagnostics.push(make_diag(
                reg,
                "hi.agreement.gender_number",
                ui_lang,
                "error",
                format!("Masculine 'लड़का' cannot pair with feminine '{}'.", w2),
                format!("Change '{}' to '{}'.", w2, masc),
            ));
            fixed[idx + 1] = masc;
        } else if w1 == "लड़की" && matches!(w2.as_str(), "अच्छा" | "बड़ा" | "छोटा" | "बुरा") {
            let fem = format!("{}ी", w2.trim_end_matches('ा'));
            diagnostics.push(make_diag(
                reg,
                "hi.agreement.gender_number",
                ui_lang,
                "error",
                format!("Feminine 'लड़की' cannot pair with masculine '{}'.", w2),
                format!("Change '{}' to '{}'.", w2, fem),
            ));
            fixed[idx + 1] = fem;
        }
    }

    // 7. Punctuation
    let is_q = end_punct == '?'
        || fixed.iter().any(|t| matches!(t.as_str(), "क्या" | "कहाँ" | "कब" | "क्यों" | "कैसे" | "कौन"));
    let final_punct = if is_q { '?' } else { '।' };
    if end_punct == '.' && !is_q {
        diagnostics.push(make_diag(
            reg,
            "hi.script.danda_punctuation",
            ui_lang,
            "warning",
            "Hindi statements end with Purn Viram '।' instead of '.'.".to_string(),
            "Replace '.' with '।'.".to_string(),
        ));
    }

    let suggested = format!("{}{}", fixed.join(" "), final_punct);
    let has_errors = diagnostics.iter().any(|d| d.severity == "error");

    ValidationResult {
        valid: !has_errors,
        transliteration: devanagari_to_latin(&working),
        normalized_input: working,
        suggested_fix_transliteration: devanagari_to_latin(&suggested),
        suggested_fix: suggested,
        diagnostics,
    }
}

fn validate_english(reg: &PackRegistry, raw: &str, ui_lang: &str) -> ValidationResult {
    let mut diagnostics: Vec<Diagnostic> = Vec::new();
    let end_punct = raw.chars().last().filter(|c| matches!(c, '.' | '?' | '!')).unwrap_or('.');
    let body = raw.trim_end_matches(|c| matches!(c, '.' | '?' | '!')).trim();
    let mut fixed: Vec<String> = body.split_whitespace().map(|s| s.to_string()).collect();

    if fixed.len() >= 2 {
        let s0 = fixed[0].to_lowercase();
        let v1 = fixed[1].to_lowercase();

        if s0 == "i" && matches!(v1.as_str(), "is" | "are") {
            diagnostics.push(make_diag(
                reg, "en.agreement.subject_verb", ui_lang, "error",
                format!("Subject 'I' requires 'am', not '{}'.", fixed[1]),
                "Replace with 'I am'.".to_string(),
            ));
            fixed[1] = "am".to_string();
        } else if matches!(s0.as_str(), "he" | "she" | "it") && matches!(v1.as_str(), "am" | "are") {
            diagnostics.push(make_diag(
                reg, "en.agreement.subject_verb", ui_lang, "error",
                format!("'{}' requires 'is', not '{}'.", fixed[0], fixed[1]),
                format!("Replace with '{} is'.", fixed[0]),
            ));
            fixed[1] = "is".to_string();
        } else if matches!(s0.as_str(), "we" | "you" | "they") && matches!(v1.as_str(), "is" | "am") {
            diagnostics.push(make_diag(
                reg, "en.agreement.subject_verb", ui_lang, "error",
                format!("'{}' requires 'are', not '{}'.", fixed[0], fixed[1]),
                format!("Replace with '{} are'.", fixed[0]),
            ));
            fixed[1] = "are".to_string();
        } else if matches!(s0.as_str(), "he" | "she" | "it") {
            if let Some(inf) = english_3sg(&v1) {
                diagnostics.push(make_diag(
                    reg, "en.agreement.subject_verb", ui_lang, "error",
                    format!("3rd-person singular '{}' requires '{}', not '{}'.", fixed[0], inf, fixed[1]),
                    format!("Change '{}' to '{}'.", fixed[1], inf),
                ));
                fixed[1] = inf.to_string();
            }
        }

        // Do-support
        if v1 == "no" && fixed.len() >= 3 && english_3sg(&fixed[2].to_lowercase()).is_some() {
            let aux = if matches!(s0.as_str(), "he" | "she" | "it") { "does not" } else { "do not" };
            diagnostics.push(make_diag(
                reg, "en.syntax.do_support", ui_lang, "error",
                "English verbs require 'do not / does not' instead of bare 'no'.".to_string(),
                format!("Replace 'no' with '{}'.", aux),
            ));
            fixed[1] = aux.to_string();
        } else if fixed.len() == 3
            && english_3sg(&fixed[2].to_lowercase()).is_some()
            && english_3sg(&v1).is_none()
            && !matches!(v1.as_str(), "am" | "is" | "are" | "do" | "does" | "did" | "can" | "will" | "not" | "no")
        {
            let v_fix = if matches!(s0.as_str(), "he" | "she" | "it") {
                english_3sg(&fixed[2].to_lowercase()).unwrap_or(&fixed[2]).to_string()
            } else {
                fixed[2].clone()
            };
            diagnostics.push(make_diag(
                reg, "en.syntax.svo_order", ui_lang, "error",
                format!("English uses Subject-Verb-Object (SVO), not SOV ('{} {}').", fixed[1], fixed[2]),
                format!("Reorder to '{} {} {}'.", fixed[0], v_fix, fixed[1]),
            ));
            fixed = vec![fixed[0].clone(), v_fix, fixed[1].clone()];
        }
    }

    // a vs an
    for idx in 0..fixed.len().saturating_sub(1) {
        let art = fixed[idx].to_lowercase();
        let nxt = fixed[idx + 1].to_lowercase();
        let vowel = nxt.starts_with(['a', 'e', 'i', 'o', 'u']) && !nxt.starts_with("uni") && !nxt.starts_with("one");
        if art == "a" && vowel {
            diagnostics.push(make_diag(
                reg, "en.determiner.a_vs_an", ui_lang, "error",
                format!("Use 'an' before vowel-sound '{}'.", fixed[idx + 1]),
                format!("Change to 'an {}'.", fixed[idx + 1]),
            ));
            fixed[idx] = if fixed[idx].starts_with('A') { "An".to_string() } else { "an".to_string() };
        } else if art == "an" && !vowel && !matches!(nxt.as_str(), "hour" | "honest" | "honor") {
            diagnostics.push(make_diag(
                reg, "en.determiner.a_vs_an", ui_lang, "error",
                format!("Use 'a' before consonant-sound '{}'.", fixed[idx + 1]),
                format!("Change to 'a {}'.", fixed[idx + 1]),
            ));
            fixed[idx] = if fixed[idx].starts_with('A') { "A".to_string() } else { "a".to_string() };
        }
    }

    let suggested = format!("{}{}", fixed.join(" "), end_punct);
    let has_errors = diagnostics.iter().any(|d| d.severity == "error");

    ValidationResult {
        valid: !has_errors,
        normalized_input: raw.to_string(),
        transliteration: String::new(),
        suggested_fix: suggested,
        suggested_fix_transliteration: String::new(),
        diagnostics,
    }
}

pub fn build_sentence(
    reg: &PackRegistry,
    lang_code: &str,
    subject: &str,
    obj: &str,
    verb_stem: &str,
    tense: &str,
    gender: &str,
    negative: bool,
    question: bool,
    ui_lang: &str,
) -> BuiltSentence {
    if lang_code == "en" {
        let is_3sg = matches!(subject.to_lowercase().as_str(), "he" | "she" | "it");
        let aux = if is_3sg { "does" } else { "do" };
        let mut laws = vec!["en.syntax.svo_order", "en.agreement.subject_verb"];
        if negative || question {
            laws.push("en.syntax.do_support");
        }
        let sentence = if question {
            let vp = if negative { format!("not {}", verb_stem) } else { verb_stem.to_string() };
            let cap_aux = format!("{}{}", &aux[..1].to_uppercase(), &aux[1..]);
            format!("{} {} {} {}?", cap_aux, if subject == "I" { "I".to_string() } else { subject.to_lowercase() }, vp, obj.trim())
        } else if negative {
            format!("{} {} not {} {}.", subject, aux, verb_stem, obj.trim())
        } else {
            let v = if is_3sg {
                english_3sg(&verb_stem.to_lowercase()).map(|s| s.to_string()).unwrap_or_else(|| format!("{}s", verb_stem))
            } else {
                verb_stem.to_string()
            };
            format!("{} {} {}.", subject, v, obj.trim())
        };
        let laws_summary = laws
            .into_iter()
            .filter_map(|id| reg.resolve_law(id, ui_lang).map(|l| l.title))
            .collect::<Vec<_>>()
            .join("  •  ");
        return BuiltSentence {
            sentence,
            transliteration: String::new(),
            slots_summary: format!("Subject: {}  |  Verb: {}  |  Object: {}", subject, verb_stem, obj),
            laws_summary,
        };
    }

    // Hindi deterministic builder
    let mut laws = vec!["hi.syntax.sov_order", "hi.verb.copula_agreement", "hi.agreement.gender_number"];
    let mut copula = hindi_subject_copula(subject).unwrap_or("है");
    let pl_or_formal = matches!(subject, "आप" | "हम" | "वे" | "ये");

    let verb_phrase = match tense {
        "present_continuous" => {
            let prog = if gender == "f" { "रही" } else if pl_or_formal { "रहे" } else { "रहा" };
            format!("{} {}", verb_stem, prog)
        }
        "future" => {
            copula = "";
            if subject == "मैं" {
                format!("{}{}", verb_stem, if gender == "f" { "ऊँगी" } else { "ऊँगा" })
            } else if pl_or_formal {
                format!("{}{}", verb_stem, if gender == "f" { "एँगी" } else { "एँगे" })
            } else {
                format!("{}{}", verb_stem, if gender == "f" { "एगी" } else { "एगा" })
            }
        }
        _ => {
            let suf = if gender == "f" { "ती" } else if pl_or_formal { "ते" } else { "ता" };
            format!("{}{}", verb_stem, suf)
        }
    };

    let mut parts: Vec<String> = Vec::new();
    let mut slots: Vec<String> = Vec::new();
    if question {
        parts.push("क्या".to_string());
        slots.push("Q: क्या".to_string());
        laws.push("hi.syntax.question_formation");
    }
    parts.push(subject.to_string());
    slots.push(format!("Subj: {}", subject));
    if !obj.trim().is_empty() {
        parts.push(obj.trim().to_string());
        slots.push(format!("Obj: {}", obj.trim()));
    }
    if negative {
        parts.push("नहीं".to_string());
        slots.push("Neg: नहीं".to_string());
        laws.push("hi.syntax.negation_placement");
    }
    parts.push(verb_phrase.clone());
    slots.push(format!("Verb: {}", verb_phrase));
    if !copula.is_empty() {
        parts.push(copula.to_string());
        slots.push(format!("Aux: {}", copula));
    }
    laws.push("hi.script.danda_punctuation");

    let punct = if question { '?' } else { '।' };
    let sentence = format!("{}{}", parts.join(" "), punct);
    let laws_summary = laws
        .into_iter()
        .filter_map(|id| reg.resolve_law(id, ui_lang).map(|l| l.title))
        .collect::<Vec<_>>()
        .join("  •  ");

    BuiltSentence {
        transliteration: devanagari_to_latin(&sentence),
        sentence,
        slots_summary: slots.join("  |  "),
        laws_summary,
    }
}
