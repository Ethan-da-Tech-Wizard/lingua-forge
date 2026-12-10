//! Universal multi-language pack loader & deterministic grammar-law localizer.

use serde::Deserialize;
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Deserialize)]
pub struct PackManifest {
    pub lang_code: String,
    pub name_native: String,
    pub name_en: String,
    #[serde(default)]
    pub fallback_chain: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct UiStringsFile {
    #[serde(default)]
    pub strings: HashMap<String, String>,
    #[serde(default)]
    pub law_l10n: HashMap<String, LawLocale>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct LawLocale {
    pub title: String,
    #[serde(default)]
    pub summary: String,
    #[serde(default)]
    pub explanation: String,
    #[serde(default)]
    pub example_translations: HashMap<String, String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct LawExample {
    pub id: String,
    pub surface: String,
    #[serde(default)]
    pub transliteration: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RawGrammarLaw {
    pub id: String,
    pub owner_lang: String,
    pub domain: String,
    #[serde(default)]
    pub pattern: String,
    #[serde(default)]
    pub examples: Vec<LawExample>,
    #[serde(default)]
    pub l10n: HashMap<String, LawLocale>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct GrammarLawsFile {
    pub owner_lang: String,
    #[serde(default = "default_en")]
    pub default_l10n: String,
    #[serde(default)]
    pub laws: HashMap<String, RawGrammarLaw>,
}

fn default_en() -> String {
    "en".to_string()
}

#[derive(Debug, Clone)]
pub struct ResolvedLaw {
    pub id: String,
    pub owner_lang: String,
    pub domain: String,
    pub pattern: String,
    pub title: String,
    pub summary: String,
    pub explanation: String,
    pub example_line: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CourseDrill {
    pub prompt: String,
    pub hint_latin: String,
    pub expected_deva: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CourseSection {
    pub heading: String,
    pub body: String,
    #[serde(default)]
    pub table: Vec<Vec<String>>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CourseModule {
    pub id: String,
    pub time_range: String,
    pub title: String,
    pub goal: String,
    #[serde(default)]
    pub sections: Vec<CourseSection>,
    #[serde(default)]
    pub drills: Vec<CourseDrill>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Course {
    pub course_id: String,
    pub source_lang: String,
    pub target_lang: String,
    pub audience_label: String,
    pub title: String,
    pub subtitle: String,
    pub modules: Vec<CourseModule>,
}

pub struct PackRegistry {
    pub packs_dir: PathBuf,
    pub manifests: HashMap<String, PackManifest>,
    pub ui_strings: HashMap<String, UiStringsFile>,
    pub grammar_laws: HashMap<String, GrammarLawsFile>,
    pub courses: HashMap<String, Course>,
}

impl PackRegistry {
    pub fn load(packs_dir: &Path) -> Self {
        let mut reg = Self {
            packs_dir: packs_dir.to_path_buf(),
            manifests: HashMap::new(),
            ui_strings: HashMap::new(),
            grammar_laws: HashMap::new(),
            courses: HashMap::new(),
        };

        let Ok(entries) = fs::read_dir(packs_dir) else {
            return reg;
        };

        for entry in entries.flatten() {
            let path = entry.path();
            if !path.is_dir() {
                continue;
            }
            let manifest_path = path.join("manifest.json");
            if let Ok(raw) = fs::read_to_string(&manifest_path) {
                if let Ok(manifest) = serde_json::from_str::<PackManifest>(&raw) {
                    let code = manifest.lang_code.clone();
                    reg.manifests.insert(code.clone(), manifest);

                    if let Ok(u_raw) = fs::read_to_string(path.join("ui_strings.json")) {
                        if let Ok(u) = serde_json::from_str::<UiStringsFile>(&u_raw) {
                            reg.ui_strings.insert(code.clone(), u);
                        }
                    }
                    if let Ok(g_raw) = fs::read_to_string(path.join("grammar_laws.json")) {
                        if let Ok(g) = serde_json::from_str::<GrammarLawsFile>(&g_raw) {
                            reg.grammar_laws.insert(code.clone(), g);
                        }
                    }
                    let courses_dir = path.join("courses");
                    if let Ok(c_entries) = fs::read_dir(courses_dir) {
                        for ce in c_entries.flatten() {
                            let cfile = ce.path().join("course.json");
                            if let Ok(c_raw) = fs::read_to_string(cfile) {
                                if let Ok(course) = serde_json::from_str::<Course>(&c_raw) {
                                    reg.courses.insert(course.course_id.clone(), course);
                                }
                            }
                        }
                    }
                }
            }
        }
        reg
    }

    pub fn ui_string(&self, ui_lang: &str, key: &str, default: &str) -> String {
        if let Some(pack) = self.ui_strings.get(ui_lang) {
            if let Some(v) = pack.strings.get(key) {
                return v.clone();
            }
        }
        if let Some(en) = self.ui_strings.get("en") {
            if let Some(v) = en.strings.get(key) {
                return v.clone();
            }
        }
        default.to_string()
    }

    pub fn resolve_law(&self, law_id: &str, ui_lang: &str) -> Option<ResolvedLaw> {
        let owner_lang = law_id.split('.').next()?;
        let owner_pack = self.grammar_laws.get(owner_lang)?;
        let raw = owner_pack.laws.get(law_id)?;

        // 1. Check UI pack external l10n
        let mut loc: Option<&LawLocale> = self
            .ui_strings
            .get(ui_lang)
            .and_then(|u| u.law_l10n.get(law_id));

        // 2. Walk inline l10n with fallback chain
        if loc.is_none() {
            let mut chain = vec![ui_lang.to_string()];
            if let Some(m) = self.manifests.get(ui_lang) {
                chain.extend(m.fallback_chain.clone());
            }
            for cand in [owner_pack.default_l10n.as_str(), owner_lang, "en"] {
                if !chain.iter().any(|c| c == cand) {
                    chain.push(cand.to_string());
                }
            }
            for cand in &chain {
                if let Some(found) = raw.l10n.get(cand) {
                    loc = Some(found);
                    break;
                }
            }
        }

        let loc = loc.or_else(|| raw.l10n.values().next())?;
        let example_line = raw
            .examples
            .first()
            .map(|ex| {
                let tr = loc
                    .example_translations
                    .get(&ex.id)
                    .map(|s| format!("  →  {}", s))
                    .unwrap_or_default();
                if ex.transliteration.is_empty() {
                    format!("{}{}", ex.surface, tr)
                } else {
                    format!("{} ({}){}", ex.surface, ex.transliteration, tr)
                }
            })
            .unwrap_or_default();

        Some(ResolvedLaw {
            id: raw.id.clone(),
            owner_lang: raw.owner_lang.clone(),
            domain: raw.domain.clone(),
            pattern: raw.pattern.clone(),
            title: loc.title.clone(),
            summary: loc.summary.clone(),
            explanation: loc.explanation.clone(),
            example_line,
        })
    }

    pub fn list_laws(&self, target_lang: &str, ui_lang: &str) -> Vec<ResolvedLaw> {
        let Some(owner) = self.grammar_laws.get(target_lang) else {
            return vec![];
        };
        let mut keys: Vec<&String> = owner.laws.keys().collect();
        keys.sort();
        keys.into_iter()
            .filter_map(|id| self.resolve_law(id, ui_lang))
            .collect()
    }
}
