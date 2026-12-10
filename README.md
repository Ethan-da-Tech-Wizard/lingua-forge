# LinguaForge

**Universal Offline-First Language Engine: Bidirectional FTS5 Dictionary, Deterministic Grammar Laws & Sentence Validator, 1-Hour Crash Courses, Live Phonetic Typing, and Ephemeral 1-Use-Key Bilingual Chat.**

LinguaForge is built from day one so **no single language is privileged**:
- **App Language (`ui_lang`)** and **Translate-To Language (`target_lang`)** are completely decoupled.
- Read **Hindi grammar laws** in English, हिन्दी, or Hinglish — and read **English grammar laws** in हिन्दी, Hinglish, or English.
- Add any new language by dropping a self-contained folder into `packs/<bcp47>/`.

---

## Features

1. **1-Hour Practical Hindi Crash Course (`en → hi`)**
   - Labeled explicitly for English speakers learning Hindi (`packs/hi/courses/en_to_hi/`).
   - Zero school fluff: 4 × 15-minute modules covering the 5×5 Devanagari mouth-position map, vowel matras, halant conjuncts, live phonetic typing drills, the 8 core sentence skeletons, and survival fluency.
2. **Offline Bidirectional Dictionary (SQLite FTS5) & Neural Translator**
   - Instant search in **Devanagari**, **Hinglish**, or **English**.
   - Ships with a curated high-frequency seed lexicon (works right after `git clone`) and a safe builder script (`scripts/build_dictionary.py --full`) that indexes **~39,000+ Wiktionary Hindi↔English entries** from Kaikki.org (`CC BY-SA 3.0 / GFDL`).
   - 100% offline neural translation via **Argos Translate (`en ↔ hi`, MIT)** with deterministic dictionary fallback and word-by-word glossary cards.
3. **Deterministic Grammar-Law Validator & Sentence Structure Builder**
   - Rule-based morphosyntactic engine (not probabilistic guesswork) that declares sentences `VALID` or `INVALID`, cites canonical `law_id`s localized into your `ui_lang`, and provides deterministic structural fixes.
   - Interactive **Sentence Builder** that assembles guaranteed valid Hindi or English sentences from grammatical slots.
4. **Ephemeral Offline Bilingual Chat**
   - **Same-Device Split Mode**: Two people on one screen speaking different languages with instant offline translation.
   - **1-Use Shared Key Room (LAN / Local Wi-Fi)**: Host generates a cryptographically random single-use key (`LF-XXXX-XXXX-XXXX`). The moment one peer joins, the key is **permanently burned**. Messages stay strictly in RAM with zero disk logs.
5. **High-Contrast, Low-Eye-Strain Accessibility**
   - Clean dark high-contrast default (with 1-click Light High-Contrast toggle), 18px+ typography, large Devanagari rendering, and zero cluttered dashboards.

---

## Quick Start (Arch Linux / Linux / macOS)

```bash
git clone https://github.com/Ethan-da-Tech-Wizard/lingua-forge.git
cd lingua-forge

# 1. Create isolated Python 3.12 venv & install dependencies
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .

# 2. Download offline Argos hi<->en neural models & build 39,000+ Wiktionary FTS5 dictionary
.venv/bin/python scripts/setup_offline.py

# 3. Launch (100% offline after setup!)
./run.sh
```

Open **http://127.0.0.1:8765** in your browser.
To share over local Wi-Fi (for 2-device offline 1-use-key chat), run:
```bash
HOST=0.0.0.0 PORT=8765 ./run.sh
```

---

## Adding New Languages

Create `packs/<bcp47>/` with:
- `manifest.json` — BCP-47 tag, script, direction, fallback chain
- `ui_strings.json` — UI labels + optional `law_l10n` translations for other languages' grammar laws
- `grammar_laws.json` — Canonical grammar laws (`<lang>.<domain>.<slug>`)
- `lexicon.sqlite` — SQLite FTS5 dictionary
- `courses/<src>_to_<dst>/course.json` — Directed crash courses

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DECISIONS.md](docs/DECISIONS.md) for full technical documentation.

---

## Open-Source Licenses & Attribution

- **LinguaForge Source Code**: [MIT License](LICENSE)
- **Offline Neural Models**: Argos Translate (Argos Open Tech) — MIT License
- **Full Hindi Dictionary Data**: Wiktionary via Kaikki.org (`Tatu Ylonen: Wiktextract, LREC 2022`) — CC BY-SA 3.0 / GFDL
