#!/usr/bin/env python3
"""Safe, reproducible SQLite FTS5 dictionary builder for LinguaForge.

Modes:
  1. Default (seed): Builds `packs/hi/lexicon.sqlite` from the curated,
     hand-verified core Hindi<->English lexicon (fast, committed to git so
     clones work 100% offline immediately).
  2. `--full`: Safely downloads the official Kaikki.org Wiktionary Hindi JSONL
     dataset (CC BY-SA 3.0 / GFDL, Tatu Ylonen / Wiktextract) via HTTPS and
     compiles all Hindi entries into `packs/hi/lexicon_full.sqlite` with FTS5.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.transliterator import devanagari_to_latin

KAIKKI_HINDI_URL = "https://kaikki.org/dictionary/Hindi/kaikki.org-dictionary-Hindi.jsonl"

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

DROP TABLE IF EXISTS translations;
DROP TABLE IF EXISTS senses;
DROP TABLE IF EXISTS entries;
DROP TABLE IF EXISTS lexicon_fts;

CREATE TABLE entries (
  entry_id        TEXT PRIMARY KEY,
  lemma           TEXT NOT NULL,
  transliteration TEXT,
  ipa             TEXT,
  pos             TEXT NOT NULL,
  morph_json      TEXT,
  freq_rank       INTEGER,
  register        TEXT DEFAULT 'neutral'
);

CREATE TABLE senses (
  sense_id          TEXT PRIMARY KEY,
  entry_id          TEXT NOT NULL REFERENCES entries(entry_id) ON DELETE CASCADE,
  sense_index       INTEGER NOT NULL,
  domain            TEXT,
  definition_native TEXT,
  law_ids_json      TEXT
);

CREATE TABLE translations (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  sense_id    TEXT NOT NULL REFERENCES senses(sense_id) ON DELETE CASCADE,
  target_lang TEXT NOT NULL,
  gloss       TEXT NOT NULL,
  notes       TEXT,
  confidence  REAL DEFAULT 1.0
);

CREATE INDEX idx_entries_lemma ON entries(lemma);
CREATE INDEX idx_entries_translit ON entries(transliteration);
CREATE INDEX idx_trans_lang_gloss ON translations(target_lang, gloss);

CREATE VIRTUAL TABLE lexicon_fts USING fts5(
  entry_id UNINDEXED,
  lemma,
  transliteration,
  glosses,
  tokenize = 'unicode61 remove_diacritics 2'
);
"""

# Curated, high-accuracy core Hindi<->English seed lexicon:
# (lemma, transliteration, ipa, pos, morph_dict, [english_glosses], freq_rank)
CURATED_HINDI_SEED: list[tuple[str, str, str, str, dict, list[str], int]] = [
    # Pronouns & Core Function Words
    ("मैं", "main", "/mɛ̃ː/", "pronoun", {"person": 1, "number": "sg", "oblique": "मुझ"}, ["I", "me"], 1),
    ("तू", "tu", "/t̪uː/", "pronoun", {"person": 2, "number": "sg", "register": "intimate", "oblique": "तुझ"}, ["you (intimate)"], 12),
    ("तुम", "tum", "/t̪ʊm/", "pronoun", {"person": 2, "number": "pl", "register": "informal", "oblique": "तुम"}, ["you (informal)"], 5),
    ("आप", "aap", "/ɑːp/", "pronoun", {"person": 2, "number": "pl", "register": "formal", "oblique": "आप"}, ["you (formal/respectful)"], 4),
    ("हम", "hum", "/ɦəm/", "pronoun", {"person": 1, "number": "pl", "oblique": "हम"}, ["we", "us"], 6),
    ("वह", "vah", "/ʋəɦ/", "pronoun", {"person": 3, "number": "sg", "oblique": "उस"}, ["he", "she", "it", "that"], 3),
    ("यह", "yah", "/jəɦ/", "pronoun", {"person": 3, "number": "sg", "oblique": "इस"}, ["this", "he", "she", "it"], 7),
    ("वे", "ve", "/ʋeː/", "pronoun", {"person": 3, "number": "pl", "oblique": "उन"}, ["they", "those"], 14),
    ("ये", "ye", "/jeː/", "pronoun", {"person": 3, "number": "pl", "oblique": "इन"}, ["these", "they"], 15),
    ("मुझे", "mujhe", "/mʊ.dʒʱeː/", "pronoun", {"case": "dative", "base": "मैं"}, ["to me", "me"], 10),
    ("तुम्हें", "tumhein", "/t̪ʊm.ɦẽː/", "pronoun", {"case": "dative", "base": "तुम"}, ["to you (informal)"], 24),
    ("आपको", "aapko", "/ɑːp.koː/", "pronoun", {"case": "dative", "base": "आप"}, ["to you (formal)"], 22),
    ("मेरा", "mera", "/meː.ɾɑː/", "pronoun", {"gender": "m", "case": "genitive"}, ["my", "mine"], 11),
    ("मेरी", "meri", "/meː.ɾiː/", "pronoun", {"gender": "f", "case": "genitive"}, ["my", "mine (feminine)"], 13),
    ("मेरे", "mere", "/meː.ɾeː/", "pronoun", {"number": "pl", "case": "genitive"}, ["my", "mine (plural/oblique)"], 16),
    ("आपका", "aapka", "/ɑːp.kɑː/", "pronoun", {"gender": "m", "case": "genitive"}, ["your", "yours (formal)"], 18),
    ("आपकी", "aapki", "/ɑːp.kiː/", "pronoun", {"gender": "f", "case": "genitive"}, ["your", "yours (formal, feminine)"], 19),
    # Copula & Auxiliaries
    ("हूँ", "hoon", "/ɦũː/", "verb", {"base": "होना", "person": 1, "number": "sg", "tense": "present"}, ["am", "be (1st sg)"], 2),
    ("है", "hai", "/ɦɛː/", "verb", {"base": "होना", "person": 3, "number": "sg", "tense": "present"}, ["is", "be (3rd sg)"], 2),
    ("हैं", "hain", "/ɦɛ̃ː/", "verb", {"base": "होना", "number": "pl", "tense": "present"}, ["are", "be (plural/formal)"], 3),
    ("हो", "ho", "/ɦoː/", "verb", {"base": "होना", "person": 2, "tense": "present"}, ["are (with tum)"], 8),
    ("था", "tha", "/t̪ʰɑː/", "verb", {"base": "होना", "gender": "m", "number": "sg", "tense": "past"}, ["was (masculine)"], 17),
    ("थी", "thi", "/t̪ʰiː/", "verb", {"base": "होना", "gender": "f", "number": "sg", "tense": "past"}, ["was (feminine)"], 20),
    ("थे", "the", "/t̪ʰeː/", "verb", {"base": "होना", "gender": "m", "number": "pl", "tense": "past"}, ["were (masculine/formal)"], 21),
    ("थीं", "theen", "/t̪ʰĩː/", "verb", {"base": "होना", "gender": "f", "number": "pl", "tense": "past"}, ["were (feminine plural)"], 30),
    # Postpositions
    ("में", "mein", "/mẽː/", "postposition", {"requires_oblique": True}, ["in", "inside", "into"], 4),
    ("पर", "par", "/pəɾ/", "postposition", {"requires_oblique": True}, ["on", "at", "upon", "but"], 9),
    ("से", "se", "/seː/", "postposition", {"requires_oblique": True}, ["from", "with", "by", "since"], 6),
    ("को", "ko", "/koː/", "postposition", {"requires_oblique": True}, ["to", "for", "object marker"], 5),
    ("ने", "ne", "/neː/", "postposition", {"requires_oblique": True, "case": "ergative"}, ["ergative subject marker (past transitive)"], 8),
    ("का", "ka", "/kɑː/", "postposition", {"requires_oblique": True, "gender": "m"}, ["of", "'s (masculine)"], 7),
    ("की", "ki", "/kiː/", "postposition", {"requires_oblique": True, "gender": "f"}, ["of", "'s (feminine)"], 7),
    ("के", "ke", "/keː/", "postposition", {"requires_oblique": True, "number": "pl"}, ["of", "'s (plural/oblique)"], 7),
    ("तक", "tak", "/t̪ək/", "postposition", {"requires_oblique": True}, ["until", "up to", "as far as"], 35),
    ("के लिए", "ke liye", "/keː lɪ.jeː/", "postposition", {"requires_oblique": True}, ["for", "in order to"], 26),
    ("के साथ", "ke saath", "/keː sɑːt̪ʰ/", "postposition", {"requires_oblique": True}, ["with", "together with"], 28),
    ("के पास", "ke paas", "/keː pɑːs/", "postposition", {"requires_oblique": True}, ["near", "beside", "in possession of"], 32),
    # Question Words & Conjunctions
    ("क्या", "kya", "/kjɑː/", "pronoun", {"type": "interrogative"}, ["what", "yes/no question marker"], 9),
    ("कौन", "kaun", "/kɔːn/", "pronoun", {"type": "interrogative"}, ["who", "which person"], 25),
    ("कहाँ", "kahaan", "/kə.ɦɑ̃ː/", "adverb", {"type": "interrogative"}, ["where"], 23),
    ("कब", "kab", "/kəb/", "adverb", {"type": "interrogative"}, ["when"], 27),
    ("क्यों", "kyon", "/kjõː/", "adverb", {"type": "interrogative"}, ["why"], 29),
    ("कैसे", "kaise", "/kɛː.seː/", "adverb", {"type": "interrogative"}, ["how"], 22),
    ("कितना", "kitna", "/kɪt̪.nɑː/", "determiner", {"gender": "m"}, ["how much", "how many"], 36),
    ("हाँ", "haan", "/ɦɑ̃ː/", "interjection", {}, ["yes", "yeah"], 10),
    ("नहीं", "nahin", "/nə.ɦĩː/", "adverb", {"type": "negation"}, ["no", "not"], 8),
    ("मत", "mat", "/mət̪/", "adverb", {"type": "prohibitive"}, ["don't (imperative negation)"], 45),
    ("और", "aur", "/ɔːɾ/", "conjunction", {}, ["and", "more", "else"], 6),
    ("या", "ya", "/jɑː/", "conjunction", {}, ["or"], 19),
    ("लेकिन", "lekin", "/leː.kɪn/", "conjunction", {}, ["but", "however"], 21),
    ("क्योंकि", "kyonki", "/kjõː.kiː/", "conjunction", {}, ["because"], 33),
    ("अगर", "agar", "/ə.ɡəɾ/", "conjunction", {}, ["if"], 34),
    ("तो", "to", "/t̪oː/", "conjunction", {}, ["then", "so", "as for"], 15),
    # Greetings & Politeness
    ("नमस्ते", "namaste", "/nə.məs.t̪eː/", "interjection", {}, ["hello", "greetings", "goodbye"], 12),
    ("नमस्कार", "namaskaar", "/nə.məs.kɑːɾ/", "interjection", {"register": "formal"}, ["hello (formal)", "salutations"], 40),
    ("धन्यवाद", "dhanyavaad", "/d̪ʱən.jə.ʋɑːd̪/", "interjection", {}, ["thank you", "thanks"], 18),
    ("शुक्रिया", "shukriya", "/ʃʊk.ɾɪ.jɑː/", "interjection", {}, ["thank you", "thanks"], 20),
    ("कृपया", "kripya", "/kɾɪp.jɑː/", "adverb", {"register": "formal"}, ["please", "kindly"], 28),
    ("माफ़ कीजिए", "maaf kijiye", "/mɑːf kiː.dʒɪ.jeː/", "phrase", {}, ["excuse me", "sorry", "forgive me"], 31),
    ("स्वागत", "swaagat", "/sʋɑː.ɡət̪/", "noun", {"gender": "m"}, ["welcome"], 44),
    # Essential Verbs
    ("होना", "hona", "/ɦoː.nɑː/", "verb", {"stem": "हो", "transitivity": "intransitive"}, ["to be", "to become", "to happen"], 10),
    ("करना", "karna", "/kəɾ.nɑː/", "verb", {"stem": "कर", "transitivity": "transitive"}, ["to do", "to make"], 11),
    ("जाना", "jaana", "/dʒɑː.nɑː/", "verb", {"stem": "जा", "transitivity": "intransitive"}, ["to go"], 13),
    ("आना", "aana", "/ɑː.nɑː/", "verb", {"stem": "आ", "transitivity": "intransitive"}, ["to come"], 14),
    ("खाना", "khaana", "/kʰɑː.nɑː/", "verb", {"stem": "खा", "transitivity": "transitive"}, ["to eat", "food", "meal"], 16),
    ("पीना", "peena", "/piː.nɑː/", "verb", {"stem": "पी", "transitivity": "transitive"}, ["to drink"], 24),
    ("पढ़ना", "padhna", "/pəɽʱ.nɑː/", "verb", {"stem": "पढ़", "transitivity": "transitive"}, ["to read", "to study"], 22),
    ("लिखना", "likhna", "/lɪkʰ.nɑː/", "verb", {"stem": "लिख", "transitivity": "transitive"}, ["to write"], 25),
    ("बोलना", "bolna", "/boːl.nɑː/", "verb", {"stem": "बोल", "transitivity": "intransitive"}, ["to speak", "to say", "to talk"], 19),
    ("सुनना", "sunna", "/sʊn.nɑː/", "verb", {"stem": "सुन", "transitivity": "transitive"}, ["to listen", "to hear"], 27),
    ("देखना", "dekhna", "/d̪eːkʰ.nɑː/", "verb", {"stem": "देख", "transitivity": "transitive"}, ["to see", "to watch", "to look"], 17),
    ("समझना", "samajhna", "/sə.mədʒʱ.nɑː/", "verb", {"stem": "समझ", "transitivity": "transitive"}, ["to understand"], 26),
    ("सीखना", "seekhna", "/siːkʰ.nɑː/", "verb", {"stem": "सीख", "transitivity": "transitive"}, ["to learn"], 29),
    ("सिखाना", "sikhaana", "/sɪ.kʰɑː.nɑː/", "verb", {"stem": "सिखा", "transitivity": "transitive"}, ["to teach"], 42),
    ("चाहना", "chaahna", "/tʃɑːɦ.nɑː/", "verb", {"stem": "चाह", "transitivity": "transitive"}, ["to want", "to desire", "to love"], 23),
    ("चाहिए", "chaahiye", "/tʃɑː.ɦɪ.jeː/", "verb", {"type": "modal"}, ["needed", "want", "should", "ought to"], 21),
    ("सकना", "sakna", "/sək.nɑː/", "verb", {"stem": "सक", "type": "modal"}, ["can", "to be able to"], 20),
    ("देना", "dena", "/d̪eː.nɑː/", "verb", {"stem": "दे", "transitivity": "transitive"}, ["to give"], 18),
    ("लेना", "lena", "/leː.nɑː/", "verb", {"stem": "ले", "transitivity": "transitive"}, ["to take", "to buy"], 20),
    ("रहना", "rahna", "/ɾəɦ.nɑː/", "verb", {"stem": "रह", "transitivity": "intransitive"}, ["to live", "to stay", "to remain"], 25),
    ("मिलना", "milna", "/mɪl.nɑː/", "verb", {"stem": "मिल", "transitivity": "intransitive"}, ["to meet", "to receive", "to be found"], 28),
    ("चलना", "chalna", "/tʃəl.nɑː/", "verb", {"stem": "चल", "transitivity": "intransitive"}, ["to walk", "to move", "to work/run"], 30),
    ("बैठना", "baithna", "/bɛːʈʰ.nɑː/", "verb", {"stem": "बैठ", "transitivity": "intransitive"}, ["to sit"], 34),
    ("सोना", "sona", "/soː.nɑː/", "verb", {"stem": "सो", "transitivity": "intransitive"}, ["to sleep", "gold"], 35),
    ("जानना", "jaanna", "/dʒɑːn.nɑː/", "verb", {"stem": "जान", "transitivity": "transitive"}, ["to know (a fact/person)"], 23),
    ("बताना", "bataana", "/bə.t̪ɑː.nɑː/", "verb", {"stem": "बता", "transitivity": "transitive"}, ["to tell", "to explain"], 29),
    ("पूछना", "poochna", "/puːtʃʰ.nɑː/", "verb", {"stem": "पूछ", "transitivity": "transitive"}, ["to ask"], 31),
    ("खरीदना", "khareedna", "/kʰə.ɾiːd̪.nɑː/", "verb", {"stem": "खरीद", "transitivity": "transitive"}, ["to buy", "to purchase"], 41),
    ("प्यार करना", "pyaar karna", "/pjɑːɾ kəɾ.nɑː/", "verb", {}, ["to love"], 38),
    ("मदद करना", "madad karna", "/mə.d̪əd̪ kəɾ.nɑː/", "verb", {}, ["to help"], 37),
    # Everyday Nouns (with Gender & Oblique forms)
    ("पानी", "paani", "/pɑː.niː/", "noun", {"gender": "m", "oblique": "पानी"}, ["water"], 15),
    ("चाय", "chai", "/tʃɑːj/", "noun", {"gender": "f", "oblique": "चाय"}, ["tea", "chai"], 25),
    ("दूध", "doodh", "/d̪uːd̪ʱ/", "noun", {"gender": "m", "oblique": "दूध"}, ["milk"], 38),
    ("रोटी", "roti", "/ɾoː.ʈiː/", "noun", {"gender": "f", "plural": "रोटियाँ"}, ["bread", "flatbread", "roti"], 36),
    ("चावल", "chaawal", "/tʃɑː.ʋəl/", "noun", {"gender": "m"}, ["rice"], 42),
    ("फल", "phal", "/pʰəl/", "noun", {"gender": "m"}, ["fruit"], 48),
    ("किताब", "kitaab", "/kɪ.t̪ɑːb/", "noun", {"gender": "f", "plural": "किताबें", "oblique": "किताब"}, ["book"], 22),
    ("घर", "ghar", "/ɡʱəɾ/", "noun", {"gender": "m", "oblique": "घर"}, ["house", "home"], 14),
    ("कमरा", "kamra", "/kəm.ɾɑː/", "noun", {"gender": "m", "oblique": "कमरे", "plural": "कमरे"}, ["room"], 39),
    ("दरवाज़ा", "darwaaza", "/d̪əɾ.ʋɑː.zɑː/", "noun", {"gender": "m", "oblique": "दरवाज़े"}, ["door", "gate"], 46),
    ("दोस्त", "dost", "/d̪oːst̪/", "noun", {"gender": "m", "oblique": "दोस्त"}, ["friend"], 20),
    ("परिवार", "parivaar", "/pə.ɾɪ.ʋɑːɾ/", "noun", {"gender": "m"}, ["family"], 33),
    ("माँ", "maan", "/mɑ̃ː/", "noun", {"gender": "f"}, ["mother", "mom"], 21),
    ("पिता", "pita", "/pɪ.t̪ɑː/", "noun", {"gender": "m"}, ["father", "dad"], 26),
    ("भाई", "bhaai", "/bʱɑː.iː/", "noun", {"gender": "m"}, ["brother"], 27),
    ("बहन", "bahan", "/bə.ɦən/", "noun", {"gender": "f", "plural": "बहनें"}, ["sister"], 31),
    ("लड़का", "ladka", "/ləɽ.kɑː/", "noun", {"gender": "m", "oblique": "लड़के", "plural": "लड़के"}, ["boy", "son"], 24),
    ("लड़की", "ladki", "/ləɽ.kiː/", "noun", {"gender": "f", "plural": "लड़कियाँ", "oblique": "लड़की"}, ["girl", "daughter"], 25),
    ("आदमी", "aadmi", "/ɑːd̪.miː/", "noun", {"gender": "m"}, ["man", "person"], 23),
    ("औरत", "aurat", "/ɔː.ɾət̪/", "noun", {"gender": "f", "plural": "औरतें"}, ["woman"], 28),
    ("बच्चा", "bachcha", "/bətʃ.tʃɑː/", "noun", {"gender": "m", "oblique": "बच्चे", "plural": "बच्चे"}, ["child", "kid"], 29),
    ("नाम", "naam", "/nɑːm/", "noun", {"gender": "m"}, ["name"], 17),
    ("भाषा", "bhaasha", "/bʱɑː.ʂɑː/", "noun", {"gender": "f", "plural": "भाषाएँ"}, ["language"], 30),
    ("हिन्दी", "hindi", "/ɦɪn.d̪iː/", "noun", {"gender": "f"}, ["Hindi (language)"], 18),
    ("अंग्रेज़ी", "angrezi", "/əŋ.ɡɾeː.ziː/", "noun", {"gender": "f"}, ["English (language)"], 22),
    ("शब्द", "shabd", "/ʃəbd̪/", "noun", {"gender": "m"}, ["word"], 34),
    ("वाक्य", "vaakya", "/ʋɑːk.jə/", "noun", {"gender": "m"}, ["sentence"], 37),
    ("व्याकरण", "vyaakaran", "/ʋjɑː.kə.ɾəɳ/", "noun", {"gender": "m"}, ["grammar"], 45),
    ("समय", "samay", "/sə.məj/", "noun", {"gender": "m"}, ["time"], 21),
    ("दिन", "din", "/d̪ɪn/", "noun", {"gender": "m"}, ["day"], 19),
    ("रात", "raat", "/ɾɑːt̪/", "noun", {"gender": "f", "plural": "रातें"}, ["night"], 26),
    ("सुबह", "subah", "/sʊ.bəɦ/", "noun", {"gender": "f"}, ["morning"], 30),
    ("शाम", "shaam", "/ʃɑːm/", "noun", {"gender": "f"}, ["evening"], 33),
    ("साल", "saal", "/sɑːl/", "noun", {"gender": "m"}, ["year"], 24),
    ("काम", "kaam", "/kɑːm/", "noun", {"gender": "m"}, ["work", "job", "task"], 18),
    ("पैसा", "paisa", "/pɛː.sɑː/", "noun", {"gender": "m", "oblique": "पैसे", "plural": "पैसे"}, ["money", "coin"], 27),
    ("बाज़ार", "bazaar", "/bɑː.zɑːɾ/", "noun", {"gender": "m"}, ["market", "bazaar"], 35),
    ("शहर", "shahar", "/ʃə.ɦəɾ/", "noun", {"gender": "m"}, ["city", "town"], 32),
    ("देश", "desh", "/d̪eːʃ/", "noun", {"gender": "m"}, ["country", "nation"], 25),
    ("रास्ता", "raasta", "/ɾɑːs.t̪ɑː/", "noun", {"gender": "m", "oblique": "रास्ते"}, ["road", "way", "path"], 34),
    ("गाड़ी", "gaadi", "/ɡɑː.ɽiː/", "noun", {"gender": "f", "plural": "गाड़ियाँ"}, ["car", "vehicle", "train"], 36),
    ("मदद", "madad", "/mə.d̪əd̪/", "noun", {"gender": "f"}, ["help", "assistance"], 31),
    ("दिल", "dil", "/d̪ɪl/", "noun", {"gender": "m"}, ["heart"], 33),
    ("प्यार", "pyaar", "/pjɑːɾ/", "noun", {"gender": "m"}, ["love", "affection"], 29),
    ("शांति", "shaanti", "/ʃɑːn.t̪ɪ/", "noun", {"gender": "f"}, ["peace", "calm"], 43),
    ("खुशी", "khushi", "/kʰʊ.ʃiː/", "noun", {"gender": "f"}, ["happiness", "joy"], 37),
    ("सवाल", "sawaal", "/sə.ʋɑːl/", "noun", {"gender": "m"}, ["question"], 35),
    ("जवाब", "jawaab", "/dʒə.ʋɑːb/", "noun", {"gender": "m"}, ["answer", "reply"], 36),
    # Adjectives & Adverbs
    ("अच्छा", "achha", "/ətʃ.tʃʰɑː/", "adjective", {"gender": "m", "f": "अच्छी", "pl": "अच्छे"}, ["good", "nice", "okay"], 12),
    ("अच्छी", "achhi", "/ətʃ.tʃʰiː/", "adjective", {"gender": "f", "base": "अच्छा"}, ["good (feminine)"], 15),
    ("बुरा", "bura", "/bʊ.ɾɑː/", "adjective", {"gender": "m", "f": "बुरी", "pl": "बुरे"}, ["bad"], 34),
    ("ठीक", "theek", "/ʈʰiːk/", "adjective", {"invariable": True}, ["fine", "okay", "correct", "right"], 16),
    ("बड़ा", "bada", "/bə.ɽɑː/", "adjective", {"gender": "m", "f": "बड़ी", "pl": "बड़े"}, ["big", "large", "older"], 20),
    ("छोटा", "chhota", "/tʃʰoː.ʈɑː/", "adjective", {"gender": "m", "f": "छोटी", "pl": "छोटे"}, ["small", "little", "younger"], 24),
    ("नया", "naya", "/nə.jɑː/", "adjective", {"gender": "m", "f": "नई", "pl": "नए"}, ["new"], 23),
    ("पुराना", "puraana", "/pʊ.ɾɑː.nɑː/", "adjective", {"gender": "m", "f": "पुरानी", "pl": "पुराने"}, ["old (things)"], 31),
    ("गरम", "garam", "/ɡə.ɾəm/", "adjective", {"invariable": True}, ["hot", "warm"], 39),
    ("ठंडा", "thanda", "/ʈʰəɳ.ɖɑː/", "adjective", {"gender": "m", "f": "ठंडी", "pl": "ठंडे"}, ["cold", "cool"], 40),
    ("आसान", "aasaan", "/ɑː.sɑːn/", "adjective", {"invariable": True}, ["easy", "simple"], 38),
    ("मुश्किल", "mushkil", "/mʊʃ.kɪl/", "adjective", {"invariable": True}, ["difficult", "hard"], 39),
    ("सही", "sahi", "/sə.ɦiː/", "adjective", {"invariable": True}, ["correct", "true", "right"], 26),
    ("ग़लत", "galat", "/ɣə.lət̪/", "adjective", {"invariable": True}, ["wrong", "incorrect"], 32),
    ("बहुत", "bahut", "/bə.ɦʊt̪/", "adverb", {}, ["very", "much", "many", "a lot"], 13),
    ("थोड़ा", "thoda", "/t̪ʰoː.ɽɑː/", "adverb", {"gender": "m", "f": "थोड़ी"}, ["a little", "some", "few"], 27),
    ("अभी", "abhi", "/ə.bʱiː/", "adverb", {}, ["right now", "still", "yet"], 22),
    ("आज", "aaj", "/ɑːdʒ/", "adverb", {}, ["today"], 19),
    ("कल", "kal", "/kəl/", "adverb", {}, ["yesterday", "tomorrow"], 21),
    ("यहाँ", "yahaan", "/jə.ɦɑ̃ː/", "adverb", {}, ["here"], 18),
    ("वहाँ", "wahaan", "/ʋə.ɦɑ̃ː/", "adverb", {}, ["there"], 20),
    ("जल्दी", "jaldi", "/dʒəl.d̪iː/", "adverb", {}, ["quickly", "fast", "soon"], 34),
    ("धीरे", "dheere", "/d̪ʱiː.ɾeː/", "adverb", {}, ["slowly", "softly"], 36),
    ("हमेशा", "hamesha", "/ɦə.meː.ʃɑː/", "adverb", {}, ["always"], 33),
    # Numbers 1-10
    ("एक", "ek", "/eːk/", "numeral", {"value": 1}, ["one", "a", "an"], 8),
    ("दो", "do", "/d̪oː/", "numeral", {"value": 2}, ["two"], 14),
    ("तीन", "teen", "/t̪iːn/", "numeral", {"value": 3}, ["three"], 19),
    ("चार", "chaar", "/tʃɑːɾ/", "numeral", {"value": 4}, ["four"], 24),
    ("पाँच", "paanch", "/pɑ̃ːtʃ/", "numeral", {"value": 5}, ["five"], 26),
    ("छह", "chhah", "/tʃʰəɦ/", "numeral", {"value": 6}, ["six"], 31),
    ("सात", "saat", "/sɑːt̪/", "numeral", {"value": 7}, ["seven"], 32),
    ("आठ", "aath", "/ɑːʈʰ/", "numeral", {"value": 8}, ["eight"], 34),
    ("नौ", "nau", "/nɔː/", "numeral", {"value": 9}, ["nine"], 35),
    ("दस", "das", "/d̪əs/", "numeral", {"value": 10}, ["ten"], 30),
]


def _insert_entry(
    conn: sqlite3.Connection,
    entry_id: str,
    lemma: str,
    translit: str,
    ipa: str,
    pos: str,
    morph: dict,
    glosses: list[str],
    freq_rank: int | None,
) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO entries (entry_id, lemma, transliteration, ipa, pos, morph_json, freq_rank)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (entry_id, lemma, translit, ipa, pos, json.dumps(morph, ensure_ascii=False), freq_rank),
    )
    sense_id = f"{entry_id}:s1"
    conn.execute(
        """
        INSERT OR IGNORE INTO senses (sense_id, entry_id, sense_index, domain, definition_native, law_ids_json)
        VALUES (?, ?, 1, NULL, NULL, '[]')
        """,
        (sense_id, entry_id),
    )
    clean_glosses: list[str] = []
    for g in glosses:
        g_clean = g.strip()
        if g_clean and g_clean not in clean_glosses:
            clean_glosses.append(g_clean)
            conn.execute(
                "INSERT INTO translations (sense_id, target_lang, gloss, confidence) VALUES (?, 'en', ?, 1.0)",
                (sense_id, g_clean),
            )

    conn.execute(
        "INSERT INTO lexicon_fts (entry_id, lemma, transliteration, glosses) VALUES (?, ?, ?, ?)",
        (entry_id, lemma, translit, " ; ".join(clean_glosses)),
    )


def build_seed_db(output_path: Path) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(output_path)
    try:
        conn.executescript(SCHEMA_SQL)
        for idx, (lemma, translit, ipa, pos, morph, glosses, freq) in enumerate(CURATED_HINDI_SEED, start=1):
            eid = f"hi:seed:{idx}:{pos}"
            _insert_entry(conn, eid, lemma, translit, ipa, pos, morph, glosses, freq)
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        return count
    finally:
        conn.close()


def download_kaikki_hindi(dest_file: Path) -> Path:
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    if dest_file.exists() and dest_file.stat().st_size > 1_000_000:
        print(f"[INFO] Using cached Kaikki Hindi JSONL: {dest_file}")
        return dest_file

    print(f"[INFO] Downloading Kaikki.org Wiktionary Hindi JSONL from {KAIKKI_HINDI_URL} ...")
    req = urllib.request.Request(
        KAIKKI_HINDI_URL,
        headers={"User-Agent": "LinguaForge/0.1 (Open-Source Offline Dictionary Builder)"},
    )
    sha256 = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=120) as resp, dest_file.open("wb") as out:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
            sha256.update(chunk)
    print(f"[OK] Downloaded {dest_file.stat().st_size / (1024*1024):.1f} MB (SHA-256: {sha256.hexdigest()[:16]}...)")
    return dest_file


def build_full_db(jsonl_path: Path, output_path: Path, max_entries: int = 40000) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(output_path)
    try:
        conn.executescript(SCHEMA_SQL)
        seen_keys: set[tuple[str, str]] = set()

        # 1. Insert curated high-priority entries first
        for idx, (lemma, translit, ipa, pos, morph, glosses, freq) in enumerate(CURATED_HINDI_SEED, start=1):
            eid = f"hi:seed:{idx}:{pos}"
            _insert_entry(conn, eid, lemma, translit, ipa, pos, morph, glosses, freq)
            seen_keys.add((lemma, pos))

        # 2. Stream Kaikki Wiktionary JSONL safely line by line
        added = 0
        with jsonl_path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                if added >= max_entries:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue

                lemma = (obj.get("word") or "").strip()
                pos = (obj.get("pos") or "other").strip().lower()
                if not lemma or (lemma, pos) in seen_keys:
                    continue

                # Extract glosses
                glosses: list[str] = []
                for s in obj.get("senses", []):
                    for g in s.get("glosses", []):
                        if isinstance(g, str) and g.strip():
                            glosses.append(g.strip())
                if not glosses:
                    continue

                # Extract romanization from forms or fallback to our deterministic transliterator
                translit = ""
                for form in obj.get("forms", []):
                    if "romanization" in form.get("tags", []) and form.get("form"):
                        translit = form["form"].strip()
                        break
                if not translit:
                    translit = devanagari_to_latin(lemma)

                # Extract IPA if present
                ipa = ""
                for snd in obj.get("sounds", []):
                    if snd.get("ipa"):
                        ipa = snd["ipa"]
                        break

                # Extract gender tags if present
                morph: dict = {}
                head_tags = obj.get("head_templates", [])
                if head_tags and isinstance(head_tags, list):
                    args = head_tags[0].get("args", {})
                    if isinstance(args, dict) and "g" in args:
                        morph["gender"] = args["g"]

                eid = f"hi:wik:{line_no}:{pos}"
                _insert_entry(conn, eid, lemma, translit, ipa, pos, morph, glosses[:6], 1000 + added)
                seen_keys.add((lemma, pos))
                added += 1

                if added % 5000 == 0:
                    conn.commit()
                    print(f"[INFO] Indexed {added} Wiktionary entries...")

        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        print(f"[OK] Built full SQLite FTS5 dictionary at {output_path} ({total} entries)")
        return total
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build LinguaForge SQLite FTS5 dictionaries.")
    parser.add_argument("--full", action="store_true", help="Download Kaikki.org Wiktionary Hindi JSONL and build full dictionary.")
    parser.add_argument("--max-entries", type=int, default=40000, help="Max Wiktionary entries to index (default: 40000).")
    args = parser.parse_args()

    seed_out = ROOT / "packs" / "hi" / "lexicon.sqlite"
    seed_count = build_seed_db(seed_out)
    print(f"[OK] Built curated seed dictionary at {seed_out} ({seed_count} entries)")

    if args.full:
        jsonl_cache = ROOT / "data" / "downloads" / "kaikki-hindi.jsonl"
        download_kaikki_hindi(jsonl_cache)
        full_out = ROOT / "packs" / "hi" / "lexicon_full.sqlite"
        build_full_db(jsonl_cache, full_out, max_entries=args.max_entries)


if __name__ == "__main__":
    main()
