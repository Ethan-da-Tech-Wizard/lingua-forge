# LinguaForge

A native desktop app (Rust + Slint, GPU-rendered, no browser, no localhost, no Electron) for learning and translating languages offline.

## What works today

| Area | Status |
|---|---|
| Native window, 5 sections, app language switch (English / हिन्दी / Hinglish) | working |
| 1-hour Hindi crash course for English speakers + live phonetic Hindi typing box | working |
| Offline dictionary, 39k+ entries (Wiktionary via Kaikki.org + curated core), search by Devanagari / Hinglish / English | working |
| Translate en ⇄ hi ⇄ Hinglish | **limited**: verified phrasebook + word-by-word dictionary only. No neural MT yet |
| Grammar laws readable in English / हिन्दी / Hinglish (Hindi laws and English laws) | working |
| Deterministic grammar checker + fixer (Hindi, English) | working, small rule set (see `src/grammar.rs`) |
| Hindi sentence builder | working |
| Same-device two-person chat | working |
| LAN chat with a one-use key | working, **not encrypted yet** |

## Run

```bash
cargo run --release            # needs a Rust toolchain
cargo run --release --bin build_dictionary   # optional: rebuild the 39k dictionary (uses curl)
cargo test --release
```

The app finds `packs/` in the current directory, or set `LINGUA_PACKS=/path/to/packs`.

## Adding a language

Drop a folder in `packs/<bcp47>/` with `manifest.json`, `ui_strings.json`, `grammar_laws.json`, `lexicon.sqlite`, and optional `courses/<src>_to_<dst>/course.json`. See `docs/ARCHITECTURE.md`. Hindi-specific code lives in `transliterator.rs`/`grammar.rs`; a new language needs its own rule module (see HANDOFF).

## Licenses

Code: MIT. Dictionary data: Wiktionary via Kaikki.org (CC BY-SA 3.0 / GFDL).
