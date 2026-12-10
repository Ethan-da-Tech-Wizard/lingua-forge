//! Pure-Rust deterministic bidirectional Devanagari <-> Phonetic Hinglish transliterator.

pub fn has_devanagari(text: &str) -> bool {
    text.chars().any(|c| ('\u{0900}'..='\u{097F}').contains(&c))
}

fn canonical_deva_to_latin(word: &str) -> Option<&'static str> {
    match word {
        "मैं" => Some("main"),
        "हूँ" => Some("hoon"),
        "है" => Some("hai"),
        "हैं" => Some("hain"),
        "हो" => Some("ho"),
        "तुम" => Some("tum"),
        "आप" => Some("aap"),
        "हम" => Some("hum"),
        "वह" => Some("vah"),
        "यह" => Some("yah"),
        "वे" => Some("ve"),
        "ये" => Some("ye"),
        "क्या" => Some("kya"),
        "क्यों" => Some("kyon"),
        "कैसे" => Some("kaise"),
        "कहाँ" => Some("kahaan"),
        "कब" => Some("kab"),
        "कौन" => Some("kaun"),
        "नहीं" => Some("nahin"),
        "हाँ" => Some("haan"),
        "नमस्ते" => Some("namaste"),
        "धन्यवाद" => Some("dhanyavaad"),
        "शुक्रिया" => Some("shukriya"),
        "कृपया" => Some("kripya"),
        "अच्छा" => Some("achha"),
        "अच्छी" => Some("achhi"),
        "ठीक" => Some("theek"),
        "पानी" => Some("paani"),
        "खाना" => Some("khaana"),
        "किताब" => Some("kitaab"),
        "घर" => Some("ghar"),
        "दोस्त" => Some("dost"),
        "हिन्दी" | "हिंदी" => Some("hindi"),
        "अंग्रेज़ी" => Some("angrezi"),
        "मुझे" => Some("mujhe"),
        "तुम्हें" => Some("tumhein"),
        "आपको" => Some("aapko"),
        "मेरा" => Some("mera"),
        "मेरी" => Some("meri"),
        "मेरे" => Some("mere"),
        "आपका" => Some("aapka"),
        "आपकी" => Some("aapki"),
        "चाय" => Some("chai"),
        "चाहिए" => Some("chaahiye"),
        "मदद" => Some("madad"),
        _ => None,
    }
}

fn canonical_latin_to_deva(word_lower: &str) -> Option<&'static str> {
    match word_lower {
        "main" => Some("मैं"),
        "mein" => Some("में"),
        "hoon" | "hun" => Some("हूँ"),
        "hai" => Some("है"),
        "hain" => Some("हैं"),
        "ho" => Some("हो"),
        "tum" => Some("तुम"),
        "aap" => Some("आप"),
        "hum" | "ham" => Some("हम"),
        "vah" | "woh" => Some("वह"),
        "yah" | "yeh" => Some("यह"),
        "ve" => Some("वे"),
        "ye" => Some("ये"),
        "kya" => Some("क्या"),
        "kyon" | "kyun" => Some("क्यों"),
        "kaise" => Some("कैसे"),
        "kahaan" | "kahan" => Some("कहाँ"),
        "kab" => Some("कब"),
        "kaun" => Some("कौन"),
        "nahin" | "nahi" => Some("नहीं"),
        "haan" | "han" => Some("हाँ"),
        "namaste" => Some("नमस्ते"),
        "dhanyavaad" | "dhanyavad" => Some("धन्यवाद"),
        "shukriya" => Some("शुक्रिया"),
        "kripya" => Some("कृपया"),
        "achha" | "accha" => Some("अच्छा"),
        "achhi" => Some("अच्छी"),
        "theek" | "thik" => Some("ठीक"),
        "paani" | "pani" => Some("पानी"),
        "khaana" | "khana" => Some("खाना"),
        "kitaab" | "kitab" => Some("किताब"),
        "ghar" => Some("घर"),
        "dost" => Some("दोस्त"),
        "hindi" => Some("हिन्दी"),
        "angrezi" => Some("अंग्रेज़ी"),
        "mujhe" => Some("मुझे"),
        "tumhein" | "tumhe" => Some("तुम्हें"),
        "aapko" => Some("आपको"),
        "mera" => Some("मेरा"),
        "meri" => Some("मेरी"),
        "mere" => Some("मेरे"),
        "aapka" => Some("आपका"),
        "aapki" => Some("आपकी"),
        "chai" | "chay" => Some("चाय"),
        "chaahiye" | "chahiye" => Some("चाहिए"),
        "madad" => Some("मदद"),
        "peeta" | "pita" => Some("पीता"),
        "peeti" => Some("पीती"),
        "bolte" => Some("बोलते"),
        "bolta" => Some("बोलता"),
        "boliye" => Some("बोलिए"),
        "dheere" | "dhire" => Some("धीरे"),
        "ladka" => Some("लड़का"),
        "ladki" => Some("लड़की"),
        "ladke" => Some("लड़के"),
        "naam" => Some("नाम"),
        "samajh" => Some("समझ"),
        "seekhna" | "sikhna" => Some("सीखना"),
        "jaata" | "jata" => Some("जाता"),
        "jaati" | "jati" => Some("जाती"),
        "jaate" | "jate" => Some("जाते"),
        _ => None,
    }
}

fn deva_consonant(c: char) -> Option<&'static str> {
    match c {
        'क' => Some("k"), 'ख' => Some("kh"), 'ग' => Some("g"), 'घ' => Some("gh"), 'ङ' => Some("ng"),
        'च' => Some("ch"), 'छ' => Some("chh"), 'ज' => Some("j"), 'झ' => Some("jh"), 'ञ' => Some("ny"),
        'ट' => Some("t"), 'ठ' => Some("th"), 'ड' => Some("d"), 'ढ' => Some("dh"), 'ण' => Some("n"),
        'त' => Some("t"), 'थ' => Some("th"), 'द' => Some("d"), 'ध' => Some("dh"), 'न' => Some("n"),
        'प' => Some("p"), 'फ' => Some("ph"), 'ब' => Some("b"), 'भ' => Some("bh"), 'म' => Some("m"),
        'य' => Some("y"), 'र' => Some("r"), 'ल' => Some("l"), 'व' => Some("v"),
        'श' => Some("sh"), 'ष' => Some("sh"), 'स' => Some("s"), 'ह' => Some("h"),
        _ => None,
    }
}

fn deva_indep_vowel(c: char) -> Option<&'static str> {
    match c {
        'अ' => Some("a"), 'आ' => Some("aa"), 'इ' => Some("i"), 'ई' => Some("ee"),
        'उ' => Some("u"), 'ऊ' => Some("oo"), 'ऋ' => Some("ri"),
        'ए' => Some("e"), 'ऐ' => Some("ai"), 'ओ' => Some("o"), 'औ' => Some("au"),
        _ => None,
    }
}

fn deva_matra(c: char) -> Option<&'static str> {
    match c {
        'ा' => Some("aa"), 'ि' => Some("i"), 'ी' => Some("ee"), 'ु' => Some("u"),
        'ू' => Some("oo"), 'ृ' => Some("ri"), 'े' => Some("e"), 'ै' => Some("ai"),
        'ो' => Some("o"), 'ौ' => Some("au"),
        _ => None,
    }
}

fn deva_word_to_latin(word: &str) -> String {
    if let Some(c) = canonical_deva_to_latin(word) {
        return c.to_string();
    }
    let chars: Vec<char> = word.chars().collect();
    let n = chars.len();
    let mut out = String::new();
    let mut i = 0;

    while i < n {
        let ch = chars[i];
        if let Some(cons) = deva_consonant(ch) {
            // Check nukta
            let mut base = cons;
            if i + 1 < n && chars[i + 1] == '\u{093C}' {
                base = match ch {
                    'क' => "q", 'ज' => "z", 'फ' => "f", 'ड' => "r", 'ढ' => "rh", _ => cons,
                };
                i += 2;
            } else {
                i += 1;
            }
            out.push_str(base);
            if i < n && chars[i] == '\u{094D}' {
                i += 1; // halant
            } else if i < n {
                if let Some(m) = deva_matra(chars[i]) {
                    out.push_str(m);
                    i += 1;
                } else {
                    let word_end = i == n || (i == n - 1 && matches!(chars[i], '\u{0902}' | '\u{0901}'));
                    if !word_end || out.len() <= base.len() {
                        out.push('a');
                    }
                }
            }
            continue;
        }
        if let Some(v) = deva_indep_vowel(ch) {
            out.push_str(v);
        } else if let Some(m) = deva_matra(ch) {
            out.push_str(m);
        } else if matches!(ch, '\u{0902}' | '\u{0901}') {
            out.push('n');
        } else if ch == '\u{0903}' {
            out.push('h');
        } else if ch == '।' {
            out.push('.');
        } else {
            out.push(ch);
        }
        i += 1;
    }
    out
}

pub fn devanagari_to_latin(text: &str) -> String {
    let mut out = String::new();
    let mut buf = String::new();
    let mut in_deva = false;

    for ch in text.chars() {
        let is_d = ('\u{0900}'..='\u{097F}').contains(&ch);
        if is_d != in_deva {
            if !buf.is_empty() {
                if in_deva {
                    out.push_str(&deva_word_to_latin(&buf));
                } else {
                    out.push_str(&buf);
                }
                buf.clear();
            }
            in_deva = is_d;
        }
        buf.push(ch);
    }
    if !buf.is_empty() {
        if in_deva {
            out.push_str(&deva_word_to_latin(&buf));
        } else {
            out.push_str(&buf);
        }
    }
    out
}

const LATIN_CONSONANTS: &[(&str, &str)] = &[
    ("chh", "छ"), ("kh", "ख"), ("gh", "घ"), ("ng", "ङ"),
    ("ch", "च"), ("jh", "झ"), ("ny", "ञ"),
    ("Th", "ठ"), ("Dh", "ढ"), ("th", "थ"), ("dh", "ध"),
    ("ph", "फ"), ("bh", "भ"), ("sh", "श"), ("Sh", "ष"), ("rh", "ढ़"),
    ("k", "क"), ("q", "क़"), ("g", "ग"), ("j", "ज"), ("z", "ज़"),
    ("T", "ट"), ("D", "ड"), ("N", "ण"),
    ("t", "त"), ("d", "द"), ("n", "न"),
    ("p", "प"), ("f", "फ़"), ("b", "ब"), ("m", "म"),
    ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"),
    ("s", "स"), ("h", "ह"),
];

const LATIN_INDEP_VOWELS: &[(&str, &str)] = &[
    ("aa", "आ"), ("ee", "ई"), ("ii", "ई"), ("oo", "ऊ"), ("uu", "ऊ"),
    ("ai", "ऐ"), ("au", "औ"), ("ri", "ऋ"),
    ("a", "अ"), ("i", "इ"), ("u", "उ"), ("e", "ए"), ("o", "ओ"),
];

const LATIN_MATRAS: &[(&str, &str)] = &[
    ("aa", "ा"), ("ee", "ी"), ("ii", "ी"), ("oo", "ू"), ("uu", "ू"),
    ("ai", "ै"), ("au", "ौ"), ("a", ""),
    ("i", "ि"), ("u", "ु"), ("e", "े"), ("o", "ो"),
];

fn match_prefix<'a>(s: &str, table: &[(&str, &'a str)]) -> Option<(&'a str, usize)> {
    for (k, v) in table {
        if s.starts_with(k) {
            return Some((v, k.len()));
        }
    }
    None
}

fn latin_word_to_deva(word: &str) -> String {
    let low = word.to_lowercase();
    if let Some(c) = canonical_latin_to_deva(&low) {
        return c.to_string();
    }
    let norm: String = word
        .chars()
        .map(|c| if matches!(c, 'T' | 'D' | 'N' | 'S') { c } else { c.to_ascii_lowercase() })
        .collect();

    let mut out = String::new();
    let mut rest = norm.as_str();

    while !rest.is_empty() {
        if let Some((cons, clen)) = match_prefix(rest, LATIN_CONSONANTS) {
            rest = &rest[clen..];
            if let Some((matra, vlen)) = match_prefix(rest, LATIN_MATRAS) {
                out.push_str(cons);
                out.push_str(matra);
                rest = &rest[vlen..];
            } else {
                out.push_str(cons);
                if !rest.is_empty() && match_prefix(rest, LATIN_CONSONANTS).is_some() {
                    out.push('\u{094D}');
                }
            }
            continue;
        }
        if let Some((v, vlen)) = match_prefix(rest, LATIN_INDEP_VOWELS) {
            out.push_str(v);
            rest = &rest[vlen..];
            continue;
        }
        let ch = rest.chars().next().unwrap();
        out.push(ch);
        rest = &rest[ch.len_utf8()..];
    }
    out
}

pub fn latin_to_devanagari(text: &str) -> String {
    let mut out = String::new();
    let mut buf = String::new();
    let mut in_alpha = false;

    for ch in text.chars() {
        let is_a = ch.is_ascii_alphabetic();
        if is_a != in_alpha {
            if !buf.is_empty() {
                if in_alpha {
                    out.push_str(&latin_word_to_deva(&buf));
                } else {
                    out.push_str(&buf.replace('.', "।"));
                }
                buf.clear();
            }
            in_alpha = is_a;
        }
        buf.push(ch);
    }
    if !buf.is_empty() {
        if in_alpha {
            out.push_str(&latin_word_to_deva(&buf));
        } else {
            out.push_str(&buf.replace('.', "।"));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_roundtrip() {
        assert_eq!(latin_to_devanagari("namaste"), "नमस्ते");
        assert_eq!(latin_to_devanagari("main theek hoon."), "मैं ठीक हूँ।");
        assert_eq!(devanagari_to_latin("नमस्ते"), "namaste");
        assert_eq!(devanagari_to_latin("पानी"), "paani");
    }
}
