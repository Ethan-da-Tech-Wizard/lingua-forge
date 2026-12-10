//! `cargo run --release --bin build_dictionary`
//! Downloads the Kaikki.org Wiktionary Hindi JSONL (CC BY-SA 3.0 / GFDL) with curl and
//! builds packs/hi/lexicon_full.sqlite on top of the committed curated seed lexicon.

use lingua_forge::transliterator::devanagari_to_latin;
use rusqlite::{params, Connection};
use std::collections::HashSet;
use std::fs::{self, File};
use std::io::{BufRead, BufReader};
use std::path::Path;
use std::process::Command;

const URL: &str = "https://kaikki.org/dictionary/Hindi/kaikki.org-dictionary-Hindi.jsonl";

fn main() {
    let seed = Path::new("packs/hi/lexicon.sqlite");
    let full = Path::new("packs/hi/lexicon_full.sqlite");
    let cache = Path::new("data/downloads/kaikki-hindi.jsonl");
    let max: usize = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(40_000);

    if !seed.exists() {
        eprintln!("missing {}", seed.display());
        std::process::exit(1);
    }
    if !cache.exists() {
        fs::create_dir_all(cache.parent().unwrap()).unwrap();
        println!("downloading {URL} ...");
        let ok = Command::new("curl").args(["-L", "--fail", "-o"]).arg(cache).arg(URL).status().map(|s| s.success()).unwrap_or(false);
        if !ok {
            eprintln!("download failed");
            std::process::exit(1);
        }
    }
    fs::copy(seed, full).unwrap();
    let conn = Connection::open(full).unwrap();
    let mut seen: HashSet<(String, String)> = conn
        .prepare("SELECT lemma, pos FROM entries")
        .unwrap()
        .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))
        .unwrap()
        .flatten()
        .collect();

    conn.execute_batch("BEGIN").unwrap();
    let mut added = 0usize;
    for (n, line) in BufReader::new(File::open(cache).unwrap()).lines().map_while(Result::ok).enumerate() {
        if added >= max {
            break;
        }
        let Ok(v) = serde_json::from_str::<serde_json::Value>(&line) else { continue };
        let lemma = v["word"].as_str().unwrap_or("").trim().to_string();
        let pos = v["pos"].as_str().unwrap_or("other").to_lowercase();
        if lemma.is_empty() || !seen.insert((lemma.clone(), pos.clone())) {
            continue;
        }
        let glosses: Vec<String> = v["senses"]
            .as_array()
            .map(|a| a.iter().flat_map(|s| s["glosses"].as_array().cloned().unwrap_or_default()).filter_map(|g| g.as_str().map(String::from)).take(6).collect())
            .unwrap_or_default();
        if glosses.is_empty() {
            continue;
        }
        let translit = v["forms"]
            .as_array()
            .and_then(|f| f.iter().find(|x| x["tags"].as_array().map(|t| t.iter().any(|y| y == "romanization")).unwrap_or(false)))
            .and_then(|x| x["form"].as_str().map(String::from))
            .unwrap_or_else(|| devanagari_to_latin(&lemma));
        let ipa = v["sounds"].as_array().and_then(|s| s.iter().find_map(|x| x["ipa"].as_str())).unwrap_or("").to_string();
        let eid = format!("hi:wik:{}:{}", n, pos);
        let sid = format!("{eid}:s1");
        conn.execute("INSERT OR IGNORE INTO entries (entry_id, lemma, transliteration, ipa, pos, morph_json, freq_rank) VALUES (?1,?2,?3,?4,?5,'{}',?6)", params![eid, lemma, translit, ipa, pos, 1000 + added as i64]).unwrap();
        conn.execute("INSERT OR IGNORE INTO senses (sense_id, entry_id, sense_index, law_ids_json) VALUES (?1,?2,1,'[]')", params![sid, eid]).unwrap();
        for g in &glosses {
            conn.execute("INSERT INTO translations (sense_id, target_lang, gloss, confidence) VALUES (?1,'en',?2,1.0)", params![sid, g]).unwrap();
        }
        conn.execute("INSERT INTO lexicon_fts (entry_id, lemma, transliteration, glosses) VALUES (?1,?2,?3,?4)", params![eid, lemma, translit, glosses.join(" ; ")]).unwrap();
        added += 1;
    }
    conn.execute_batch("COMMIT").unwrap();
    println!("added {added} Wiktionary entries -> {}", full.display());
}
