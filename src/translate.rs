//! Offline translation: verified phrasebook first, then dictionary word-by-word.
//! (No neural MT in the Rust build yet; the output says which engine produced it.)

use crate::dictionary::DictionaryEngine;
use crate::transliterator::{devanagari_to_latin, has_devanagari, latin_to_devanagari};

const EN_HI: &[(&str, &str)] = &[
    ("hello", "नमस्ते"),
    ("hi", "नमस्ते"),
    ("good morning", "सुप्रभात"),
    ("good night", "शुभ रात्रि"),
    ("how are you", "आप कैसे हैं?"),
    ("i am fine", "मैं ठीक हूँ।"),
    ("thank you", "धन्यवाद।"),
    ("thanks", "धन्यवाद।"),
    ("please", "कृपया"),
    ("sorry", "माफ़ कीजिए।"),
    ("excuse me", "माफ़ कीजिए।"),
    ("yes", "हाँ"),
    ("no", "नहीं"),
    ("what is your name", "आपका नाम क्या है?"),
    ("nice to meet you", "आपसे मिलकर खुशी हुई।"),
    ("i don't understand", "मुझे समझ नहीं आया।"),
    ("please speak slowly", "कृपया धीरे बोलिए।"),
    ("where is the bathroom", "बाथरूम कहाँ है?"),
    ("how much does this cost", "यह कितने का है?"),
    ("i need help", "मुझे मदद चाहिए।"),
    ("i am learning hindi", "मैं हिन्दी सीख रहा हूँ।"),
    ("see you later", "फिर मिलेंगे।"),
];

pub struct Translation {
    pub text: String,
    pub phonetic: String,
    pub engine: &'static str,
}

fn norm_en(s: &str) -> String {
    s.trim()
        .trim_end_matches(|c| matches!(c, '?' | '.' | '!'))
        .to_lowercase()
}

pub fn translate(dict: &DictionaryEngine, text: &str, from: &str, to: &str) -> Translation {
    let raw = text.trim();
    let from_base = if from == "hi-Latn" { "hi" } else { from };
    let to_base = if to == "hi-Latn" { "hi" } else { to };

    let src = if from_base == "hi" && !has_devanagari(raw) {
        latin_to_devanagari(raw)
    } else {
        raw.to_string()
    };

    let (out, engine): (String, &'static str) = if from_base == to_base {
        (src.clone(), "same language")
    } else if from_base == "en" && to_base == "hi" {
        let key = norm_en(&src);
        if let Some((_, hi)) = EN_HI.iter().find(|(e, _)| *e == key) {
            (hi.to_string(), "phrasebook")
        } else {
            (word_by_word_en_hi(dict, &src), "dictionary word-by-word")
        }
    } else if from_base == "hi" && to_base == "en" {
        let key = src.trim().trim_end_matches(|c| matches!(c, '?' | '।' | '!'));
        if let Some((e, _)) = EN_HI.iter().find(|(_, h)| h.trim_end_matches(|c| matches!(c, '?' | '।' | '!')) == key) {
            let mut s = e.to_string();
            if let Some(f) = s.get_mut(0..1) {
                f.make_ascii_uppercase();
            }
            (s, "phrasebook")
        } else {
            (word_by_word_hi_en(dict, &src), "dictionary word-by-word")
        }
    } else {
        (src.clone(), "unsupported pair")
    };

    let shown = if to == "hi-Latn" && has_devanagari(&out) {
        devanagari_to_latin(&out)
    } else {
        out.clone()
    };
    let phonetic = if has_devanagari(&out) { devanagari_to_latin(&out) } else { String::new() };
    Translation { text: shown, phonetic, engine }
}

fn words(s: &str) -> Vec<String> {
    s.split_whitespace()
        .map(|w| w.trim_matches(|c: char| matches!(c, '?' | '.' | ',' | '!' | '।')).to_string())
        .filter(|w| !w.is_empty())
        .collect()
}

fn word_by_word_en_hi(dict: &DictionaryEngine, s: &str) -> String {
    words(s)
        .iter()
        .map(|w| {
            let lw = w.to_lowercase();
            dict.search(&lw, "hi", 8)
                .into_iter()
                .find(|e| e.glosses.to_lowercase().split("; ").any(|g| g == lw))
                .map(|e| e.lemma)
                .unwrap_or_else(|| format!("[{}]", w))
        })
        .collect::<Vec<_>>()
        .join(" ")
}

fn word_by_word_hi_en(dict: &DictionaryEngine, s: &str) -> String {
    words(s)
        .iter()
        .map(|w| {
            dict.search(w, "hi", 4)
                .into_iter()
                .find(|e| &e.lemma == w)
                .and_then(|e| e.glosses.split("; ").next().map(|g| g.to_string()))
                .unwrap_or_else(|| format!("[{}]", w))
        })
        .collect::<Vec<_>>()
        .join(" ")
}
