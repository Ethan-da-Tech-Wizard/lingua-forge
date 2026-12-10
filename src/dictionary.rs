//! Offline SQLite FTS5 bidirectional dictionary search engine in pure Rust (`rusqlite`).

use crate::transliterator::{devanagari_to_latin, has_devanagari, latin_to_devanagari};
use rusqlite::{params, Connection};
use std::collections::HashSet;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone)]
pub struct DictEntry {
    pub entry_id: String,
    pub lemma: String,
    pub transliteration: String,
    pub ipa: String,
    pub pos: String,
    pub glosses: String,
    pub morph_summary: String,
}

pub struct DictionaryEngine {
    packs_dir: PathBuf,
}

impl DictionaryEngine {
    pub fn new(packs_dir: &Path) -> Self {
        Self {
            packs_dir: packs_dir.to_path_buf(),
        }
    }

    fn db_path(&self, lang_code: &str) -> PathBuf {
        let full = self.packs_dir.join(lang_code).join("lexicon_full.sqlite");
        if full.exists() {
            return full;
        }
        self.packs_dir.join(lang_code).join("lexicon.sqlite")
    }

    pub fn entry_count(&self, lang_code: &str) -> i64 {
        let path = self.db_path(lang_code);
        let Ok(conn) = Connection::open(path) else {
            return 0;
        };
        conn.query_row("SELECT COUNT(*) FROM entries", [], |r| r.get(0))
            .unwrap_or(0)
    }

    pub fn search(&self, query: &str, lang_code: &str, limit: usize) -> Vec<DictEntry> {
        let q = query.trim();
        if q.is_empty() {
            return vec![];
        }
        let path = self.db_path(lang_code);
        let Ok(conn) = Connection::open(path) else {
            return vec![];
        };

        let hint = if has_devanagari(q) {
            devanagari_to_latin(q)
        } else {
            latin_to_devanagari(q)
        };

        let mut ids: Vec<String> = Vec::new();
        let mut seen: HashSet<String> = HashSet::new();

        // 1. Exact matches first (highest accuracy)
        let q_low = q.to_lowercase();
        if let Ok(mut stmt) = conn.prepare(
            "SELECT e.entry_id
             FROM entries e
             LEFT JOIN senses s ON s.entry_id = e.entry_id
             LEFT JOIN translations t ON t.sense_id = s.sense_id
             WHERE e.lemma = ?1
                OR lower(e.transliteration) = ?2
                OR lower(t.gloss) = ?2
                OR e.lemma = ?3
             ORDER BY COALESCE(e.freq_rank, 999999) ASC
             LIMIT ?4",
        ) {
            if let Ok(rows) = stmt.query_map(params![q, q_low, hint, limit as i64], |r| r.get::<_, String>(0)) {
                for id in rows.flatten() {
                    if seen.insert(id.clone()) {
                        ids.push(id);
                    }
                }
            }
        }

        // 2. FTS5 prefix search
        if ids.len() < limit {
            let safe_terms: Vec<String> = q
                .split_whitespace()
                .map(|t| t.trim_matches(|c: char| !c.is_alphanumeric() && !('\u{0900}'..='\u{097F}').contains(&c)))
                .filter(|t| !t.is_empty())
                .map(|t| format!("\"{}\"*", t))
                .collect();

            if !safe_terms.is_empty() {
                let fts_q = safe_terms.join(" OR ");
                if let Ok(mut stmt) = conn.prepare(
                    "SELECT entry_id FROM lexicon_fts WHERE lexicon_fts MATCH ?1 ORDER BY bm25(lexicon_fts) LIMIT ?2",
                ) {
                    if let Ok(rows) = stmt.query_map(params![fts_q, (limit * 2) as i64], |r| r.get::<_, String>(0)) {
                        for id in rows.flatten() {
                            if seen.insert(id.clone()) {
                                ids.push(id);
                            }
                        }
                    }
                }
            }
        }

        // 3. Hydrate entries
        ids.truncate(limit);
        ids.into_iter()
            .filter_map(|eid| Self::hydrate(&conn, &eid))
            .collect()
    }

    pub fn lookup_first(&self, word: &str, lang_code: &str) -> Option<DictEntry> {
        self.search(word, lang_code, 1).into_iter().next()
    }

    fn hydrate(conn: &Connection, entry_id: &str) -> Option<DictEntry> {
        let (lemma, translit, ipa, pos, morph_json): (String, Option<String>, Option<String>, String, Option<String>) = conn
            .query_row(
                "SELECT lemma, transliteration, ipa, pos, morph_json FROM entries WHERE entry_id = ?1",
                params![entry_id],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)),
            )
            .ok()?;

        let mut gloss_list: Vec<String> = Vec::new();
        if let Ok(mut stmt) = conn.prepare(
            "SELECT t.gloss FROM senses s
             JOIN translations t ON t.sense_id = s.sense_id
             WHERE s.entry_id = ?1
             ORDER BY s.sense_index ASC, t.confidence DESC",
        ) {
            if let Ok(rows) = stmt.query_map(params![entry_id], |r| r.get::<_, String>(0)) {
                for g in rows.flatten() {
                    if !gloss_list.contains(&g) && gloss_list.len() < 6 {
                        gloss_list.push(g);
                    }
                }
            }
        }

        let morph_summary = morph_json
            .as_deref()
            .and_then(|j| serde_json::from_str::<serde_json::Value>(j).ok())
            .and_then(|v| v.as_object().cloned())
            .map(|map| {
                map.into_iter()
                    .map(|(k, v)| format!("{}: {}", k, v.to_string().trim_matches('"')))
                    .collect::<Vec<_>>()
                    .join(" · ")
            })
            .unwrap_or_default();

        Some(DictEntry {
            entry_id: entry_id.to_string(),
            transliteration: translit.unwrap_or_else(|| devanagari_to_latin(&lemma)),
            lemma,
            ipa: ipa.unwrap_or_default(),
            pos,
            glosses: gloss_list.join("; "),
            morph_summary,
        })
    }
}
