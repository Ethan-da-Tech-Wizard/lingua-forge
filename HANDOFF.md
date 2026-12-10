# Handoff

## State
Native Rust/Slint rewrite is done and builds. `cargo test --release`: 6 tests pass (transliteration, one-use key, Hindi/English grammar fixes, sentence builder, cross-language laws, dictionary, translate). The window opens (launch smoke-tested for 6 s). I have **not** clicked through every screen by eye, so expect visual rough edges.

## Not done / known gaps (be honest with yourself)
1. **No neural translation.** The old Python build used Argos Translate. The Rust build has phrasebook + word-by-word only. Next: run Argos/CTranslate2 or an ONNX model from Rust (`ct2rs` / `ort`), keeping models offline.
2. **LAN chat is plain TCP**, no encryption. Add a Noise/ChaCha20 handshake keyed from the one-use key. Not safe on untrusted Wi-Fi.
3. **Design is a first pass.** Warm dark theme, std-widgets. Needs real iteration by looking at it.
4. **Grammar rules are hand-written and small.** `src/grammar.rs` hard-codes Hindi/English rules; `grammar_laws.json` holds the explanations. Generalizing to "any language" means moving rules into data (`sentence_rules.json`), not yet done.
5. **Transliteration** is heuristic (hand-tuned word list + schwa rules); `src/transliterator.rs` drops nukta forms ख़/ग़ in the char table. Needs a proper test corpus.
6. Hinglish/Hindi UI strings cover only the main labels; the window chrome itself is English-only.
7. Only Hindi + English packs exist.
8. The frameworks comparison ("top 5 + next 20") was a quick search plus crates.io check, not a deep scrape. I picked Slint for Devanagari shaping and maturity; GPUI/Floem/Xilem/Freya/Makepad were not prototyped.

## Layout
`src/{transliterator,packs,dictionary,grammar,translate,chat}.rs` core · `src/main.rs` wiring · `ui/app.slint` UI · `src/bin/build_dictionary.rs` data tool · `packs/` data · `tests/engine.rs`.
