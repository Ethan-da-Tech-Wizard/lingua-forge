# Engineering & Safety Decisions Log

This document records every major architectural, tooling, security, and data-sourcing decision made while building **LinguaForge**, along with the rationale.

---

### D-001: Python 3.12 Isolated Virtual Environment (`uv`) + FastAPI Backend
- **Decision:** Use `uv` with managed Python 3.12.15 for the backend (`fastapi`, `uvicorn`, `websockets`, `cryptography`, `argostranslate`).
- **Why:** System Python on Arch Linux is 3.14.10, which is newer than pre-built wheels for `ctranslate2`/`argostranslate`. Using `uv` with Python 3.12 guarantees reproducible, verified binary wheels without compiling C++ toolchains or polluting system Python.

### D-002: Zero-Build Vanilla HTML/CSS/JS Frontend
- **Decision:** Build the frontend with clean, self-contained HTML5, CSS3, and ES6 Vanilla JavaScript served directly by FastAPI.
- **Why:**
  1. Zero `npm` supply-chain risk (no `node_modules` with hundreds of transitive packages).
  2. Works 100% offline with zero bundler or build step.
  3. Instant startup and trivial auditability for open-source contributors.

### D-003: High-Contrast, Low-Eye-Strain Accessibility Default
- **Decision:** Default to a spacious, high-contrast dark theme (WCAG AAA contrast ratios, 18px+ base font size, generous line height, clear visual hierarchy, large touch/click targets, zero cramped dashboards) with a one-click High-Contrast Light toggle.
- **Why:** Designed specifically to minimize eye strain while reading unfamiliar scripts like Devanagari alongside Latin transliteration.

### D-004: Safe Open-Source Dictionary Sourcing (Curated Seed + Kaikki.org Wiktionary JSONL)
- **Decision:**
  1. Ship a curated, hand-verified core Hindi↔English seed lexicon (~350+ high-frequency words with gender, oblique forms, verb stems, IPA, and Hinglish) directly in the repo so the app works immediately offline after `git clone`.
  2. Provide `scripts/build_dictionary.py` to safely download and index the official **Kaikki.org Wiktionary Hindi JSONL** dataset (`CC BY-SA 3.0 / GFDL`) into SQLite FTS5 (~20,000+ entries).
- **Why:** Kaikki.org is maintained by Tatu Ylonen (`wiktextract`, LREC 2022), uses strict JSONL (no executable code, no scraping fragile HTML), has clear open-content licensing, and includes Devanagari, romanizations, IPA, POS, and English glosses.

### D-005: Offline Neural Translation via Argos Translate (MIT) + Deterministic Fallback
- **Decision:** Use **Argos Translate** (`argostranslate`, MIT License) with local `en->hi` and `hi->en` `.argosmodel` packages, backed by a deterministic dictionary/phrase translator fallback.
- **Why:** Argos Translate runs 100% offline with no API keys, no telemetry, and permissive MIT licensing. The deterministic fallback guarantees the app never crashes even in environments where the ~200MB neural models haven't been downloaded yet.

### D-006: Self-Built Deterministic Devanagari Transliterator & Phonetic IME
- **Decision:** Implement our own bidirectional Devanagari ↔ Phonetic Hinglish / IAST engine in both Python and JavaScript rather than pulling third-party IME scripts.
- **Why:** Full control over typing ergonomics for English speakers (e.g., `namaste` → `नमस्ते`, `kya` → `क्या`, `main` → `मैं`, `sh`/`ch`/`th`/`dh`/`bh`/`kh`/`gh`/`ph` aspirated pairs), zero external dependency risk, and identical behavior in backend indexing and live browser typing.

### D-007: Deterministic Rule-Based Grammar Engine (Not Probabilistic LLM Guessing)
- **Decision:** Implement grammar validation and sentence construction as a deterministic, rule-based morphosyntactic engine backed by canonical `law_id` registries.
- **Why:** Learners need trustworthy, repeatable, explainable verdicts (`VALID` vs `INVALID`) tied to explicit grammar laws readable in *any* UI language (`en`, `hi`, `hi-Latn`, or any future pack), with deterministic structural corrections rather than non-deterministic guesses.

### D-008: Ephemeral 1-Use-Key Chat Security Model
- **Decision:**
  1. Room creation generates a 128-bit cryptographically random single-use join key (`secrets`) plus an ephemeral room ID.
  2. The join key is **immediately invalidated (burned)** as soon as the single peer connects, preventing eavesdroppers or latecomers from joining even if they shoulder-surf the code afterward.
  3. Room state and messages exist strictly in volatile RAM with zero database or disk logging; closing the session wipes all state immediately.
  4. Designed for LAN / local Wi-Fi hotspot operation with zero internet dependency.
- **Why:** Allows two strangers speaking different languages to have a fluid, private bilingual conversation offline with minimal trust surface.

### D-009: Universal Multi-Language Pack Schema (`packs/<bcp47>/`)
- **Decision:** Separate `ui_lang` (operational interface language) from `target_lang` (translation/learning language) and store all language assets in self-contained `packs/<bcp47>/` directories.
- **Why:** Adding Spanish, Japanese, Arabic, French, or any other language requires zero core engine rewrites—just dropping a new pack folder with `manifest.json`, `ui_strings.json`, `grammar_laws.json`, `sentence_rules.json`, `lexicon.sqlite`, and optional `courses/<src>_to_<dst>/`.

---
## v0.2 rewrite decisions (supersede D-001, D-002, D-005, D-006 above)

### D-010: Native desktop, not localhost web
User rejected the FastAPI + HTML/CSS design. The app is now a single native binary. Old Python backend, frontend and scripts were deleted.

### D-011: Rust + Slint
Chosen for native GPU rendering, declarative UI, and mature text shaping (Devanagari). Alternatives considered from a web search and crates.io versions only (not prototyped): GPUI, Floem, Xilem, Freya, Makepad. Revisit if the look is not good enough.

### D-012: Argos neural MT dropped for now
It is Python/CTranslate2. Rather than ship a Python dependency, v0.2 uses a phrasebook plus dictionary word-by-word translation and labels the engine in the UI. Re-adding offline neural MT in Rust is the top item in HANDOFF.md.

### D-013: One-use key = listener is closed after first valid join
Stronger than a flag: after the first guest succeeds the TCP listener is dropped. Traffic is not encrypted yet.
