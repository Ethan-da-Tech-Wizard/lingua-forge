use lingua_forge::dictionary::DictionaryEngine;
use lingua_forge::grammar::{build_sentence, validate_sentence};
use lingua_forge::packs::PackRegistry;
use lingua_forge::translate::translate;
use std::path::Path;

fn reg() -> PackRegistry {
    PackRegistry::load(Path::new("packs"))
}

#[test]
fn hindi_fixes() {
    let r = reg();
    let v = validate_sentence(&r, "मैं को पानी चाहिए।", "hi", "en");
    assert!(!v.valid);
    assert_eq!(v.suggested_fix, "मुझे पानी चाहिए।");
    let v = validate_sentence(&r, "मैं हूँ ठीक", "hi", "hi");
    assert_eq!(v.suggested_fix, "मैं ठीक हूँ।");
    assert!(validate_sentence(&r, "मैं पानी पीता हूँ।", "hi", "en").valid);
}

#[test]
fn english_fixes() {
    let r = reg();
    assert_eq!(validate_sentence(&r, "I is a apple.", "en", "hi").suggested_fix, "I am an apple.");
    assert_eq!(validate_sentence(&r, "He no go.", "en", "en").suggested_fix, "He does not go.");
}

#[test]
fn builder_and_laws_cross_language() {
    let r = reg();
    let b = build_sentence(&r, "hi", "मैं", "चाय", "पी", "present_habitual", "m", true, false, "en");
    assert_eq!(b.sentence, "मैं चाय नहीं पीता हूँ।");
    let hi_in_hi = r.list_laws("hi", "hi");
    let hi_in_en = r.list_laws("hi", "en");
    assert!(hi_in_en.len() >= 8 && hi_in_hi[0].title != hi_in_en[0].title);
    assert!(r.list_laws("en", "hi").iter().any(|l| l.title.contains("SVO")));
}

#[test]
fn dictionary_and_translate() {
    let d = DictionaryEngine::new(Path::new("packs"));
    assert!(d.entry_count("hi") >= 150);
    assert!(d.search("kitaab", "hi", 5).iter().any(|e| e.lemma == "किताब"));
    assert!(d.search("water", "hi", 10).iter().any(|e| e.lemma == "पानी"));
    assert_eq!(translate(&d, "How are you?", "en", "hi").text, "आप कैसे हैं?");
}
