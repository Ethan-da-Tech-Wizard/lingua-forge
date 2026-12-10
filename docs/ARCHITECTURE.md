# LinguaForge Architecture

LinguaForge is an **offline-first, universal multi-language learning, dictionary, deterministic grammar-law, and ephemeral bilingual chat platform**.

It is engineered from day one so **no single language is privileged**:
- **`ui_lang`** (Operational / Interface language) and **`target_lang`** (Translation / Learning language) are completely decoupled.
- Any language pack in `packs/<bcp47>/` can serve as the UI language, the target language, or both.
- Courses are explicitly scoped to directed pairs: `packs/<target_lang>/courses/<source_lang>_to_<target_lang>/` (starting with `en_to_hi`: Hindi for English speakers).

## Directory Layout

```text
lingua-forge/
├── backend/
│   ├── app.py                 # FastAPI + WebSocket server (REST API + Static UI + Ephemeral Chat)
│   ├── pack_loader.py         # Universal language pack loader & deterministic law l10n resolver
│   ├── dictionary.py          # SQLite FTS5 bidirectional dictionary search & indexing
│   ├── transliterator.py      # Deterministic Devanagari <-> Phonetic Hinglish / IAST engine
│   ├── translator.py          # Offline Argos Translate neural MT + dictionary/phrase fallback
│   ├── grammar_engine.py      # Deterministic grammar validator, explainer & sentence builder
│   └── chat_manager.py        # Ephemeral RAM-only 1-use-key bilingual chat rooms
├── frontend/
│   ├── index.html             # High-contrast, accessible, zero-clutter single-page app
│   ├── styles.css             # Eye-strain-friendly dark high-contrast theme, large typography
│   └── app.js                 # Vanilla JS client (no build step, 100% offline, live IME)
├── packs/
│   ├── en/                    # English language pack (UI strings, grammar laws, rules, lexicon)
│   ├── hi/                    # Hindi language pack (Devanagari UI, grammar laws, rules, lexicon, en_to_hi crash course)
│   └── hi-Latn/               # Hinglish (Romanized Hindi) UI & law localization pack
├── scripts/
│   ├── setup_offline.py       # Downloads Argos hi<->en offline models & builds full dictionary
│   └── build_dictionary.py    # Safely fetches Kaikki.org Wiktionary Hindi JSONL -> SQLite FTS5
├── docs/
│   ├── ARCHITECTURE.md
│   └── DECISIONS.md
├── tests/
│   └── test_core.py           # Automated test suite for all subsystems
└── pyproject.toml
```

## Core Subsystems

### 1. Universal Language Pack System (`packs/<lang_code>/`)
Every language pack contains:
- `manifest.json` — BCP-47 code, script, direction (`ltr`/`rtl`), capabilities, fallback chain.
- `ui_strings.json` — All UI chrome strings + optional `law_l10n` overrides for explaining other languages' grammar laws in this UI language.
- `grammar_laws.json` — Canonical grammar laws keyed by `<owner_lang>.<domain>.<slug>` with multilingual explanations (`en`, `hi`, `hi-Latn`, etc.).
- `sentence_rules.json` — Declarative typological and morphosyntactic validation rules linked to canonical `law_id`s.
- `lexicon.sqlite` — Offline SQLite FTS5 database indexing native script, transliteration, IPA, POS, morphology, and cross-lingual glosses.
- `courses/<src>_to_<dst>/` — Directed crash courses (e.g., `packs/hi/courses/en_to_hi/`).

### 2. Deterministic Grammar-Law & Sentence Structure Engine
Rather than relying on a probabilistic black box that can hallucinate grammar feedback, LinguaForge validates sentences deterministically:
1. Tokenizes and normalizes input (Unicode NFC).
2. Matches structural & morphological rules for the target language (e.g., Hindi SOV order, postposition oblique inflection, copula person/number agreement, gender agreement, negation placement; English SVO order, subject-verb agreement, `a/an` article rule, auxiliary do-support).
3. Outputs:
   - `valid` (`true` / `false`)
   - Detailed `diagnostics[]`, each citing a canonical `law_id` localized into the user's current `ui_lang`
   - `suggested_fix` — a deterministic corrected sentence with diff explanation
4. Includes a **Sentence Structure Builder** where users assemble Subject + Object/Complement + Postposition + Polarity + Verb + Tense/Gender slots and see the exact grammar laws applied in real time.

### 3. Offline Translation & Bidirectional Dictionary
- **Primary MT**: Argos Translate (`en -> hi` and `hi -> en`) running 100% locally via CTranslate2.
- **Fallback & Enrichment**: SQLite FTS5 dictionary (seed lexicon + full Wiktionary/Kaikki Hindi JSONL) provides instant word-by-word glosses, IPA, gender, and transliteration even if neural models are not yet installed.

### 4. Ephemeral Bilingual Chat (Zero Internet Required)
- **Same-Device Mode**: Split dual-pane UI where Person A and Person B each write and read in their own language on one screen.
- **1-Use Shared Key Mode**: Over local Wi-Fi/LAN (or self-hosted server), Host creates a room and receives a cryptographically random single-use key (`secrets.token_urlsafe`). Once one guest joins, the key is **immediately burned** (cannot be reused). All messages stay strictly in volatile RAM and are wiped when either peer leaves or closes the room.
