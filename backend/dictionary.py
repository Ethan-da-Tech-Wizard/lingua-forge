"""Offline SQLite FTS5 bidirectional dictionary search engine.

Supports instant search by:
- Native script (e.g. Devanagari: 'किताब')
- Phonetic Romanization / Hinglish (e.g. 'kitaab', 'namaste')
- Target language glosses (e.g. 'book', 'water', 'hello')
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from backend.transliterator import devanagari_to_latin, has_devanagari, latin_to_devanagari


class DictionaryEngine:
    def __init__(self, packs_dir: Path) -> None:
        self.packs_dir = packs_dir

    def _db_path(self, lang_code: str) -> Path:
        full_db = self.packs_dir / lang_code / "lexicon_full.sqlite"
        if full_db.exists():
            return full_db
        return self.packs_dir / lang_code / "lexicon.sqlite"

    def stats(self, lang_code: str = "hi") -> dict[str, Any]:
        db_path = self._db_path(lang_code)
        if not db_path.exists():
            return {"lang_code": lang_code, "entries": 0, "senses": 0, "translations": 0, "source": "none"}
        conn = sqlite3.connect(db_path)
        try:
            entries = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            senses = conn.execute("SELECT COUNT(*) FROM senses").fetchone()[0]
            translations = conn.execute("SELECT COUNT(*) FROM translations").fetchone()[0]
            return {
                "lang_code": lang_code,
                "entries": entries,
                "senses": senses,
                "translations": translations,
                "database": db_path.name,
            }
        finally:
            conn.close()

    def search(
        self,
        query: str,
        lang_code: str = "hi",
        target_lang: str = "en",
        limit: int = 25,
    ) -> dict[str, Any]:
        q = query.strip()
        if not q:
            return {"query": q, "results": [], "transliteration_hint": ""}

        db_path = self._db_path(lang_code)
        if not db_path.exists():
            return {"query": q, "results": [], "transliteration_hint": ""}

        # Generate helpful script hint for the user
        hint = devanagari_to_latin(q) if has_devanagari(q) else latin_to_devanagari(q)

        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            entry_ids: list[str] = []
            seen: set[str] = set()

            def add_ids(rows: list[sqlite3.Row]) -> None:
                for r in rows:
                    eid = r["entry_id"]
                    if eid not in seen:
                        seen.add(eid)
                        entry_ids.append(eid)

            # 1. Exact matches on lemma, transliteration, or gloss (highest accuracy priority)
            q_low = q.lower()
            exact_rows = conn.execute(
                """
                SELECT e.entry_id
                FROM entries e
                LEFT JOIN senses s ON s.entry_id = e.entry_id
                LEFT JOIN translations t ON t.sense_id = s.sense_id
                WHERE e.lemma = ?
                   OR lower(e.transliteration) = ?
                   OR lower(t.gloss) = ?
                   OR e.lemma = ?
                ORDER BY COALESCE(e.freq_rank, 999999) ASC
                LIMIT ?
                """,
                (q, q_low, q_low, hint if not has_devanagari(q) else q, limit),
            ).fetchall()
            add_ids(exact_rows)

            # 2. FTS5 prefix search across lemma, transliteration, and glosses
            if len(entry_ids) < limit:
                safe_tokens = [tok for tok in re.findall(r"[\w\u0900-\u097f]+", q) if tok]
                if safe_tokens:
                    fts_query = " OR ".join(f'"{tok}"*' for tok in safe_tokens)
                    try:
                        fts_rows = conn.execute(
                            """
                            SELECT entry_id
                            FROM lexicon_fts
                            WHERE lexicon_fts MATCH ?
                            ORDER BY bm25(lexicon_fts)
                            LIMIT ?
                            """,
                            (fts_query, limit * 2),
                        ).fetchall()
                        add_ids(fts_rows)
                    except sqlite3.OperationalError:
                        pass

            # 3. Substring fallback if FTS returned few matches
            if len(entry_ids) < limit:
                like_pat = f"%{q_low}%"
                sub_rows = conn.execute(
                    """
                    SELECT DISTINCT e.entry_id
                    FROM entries e
                    LEFT JOIN senses s ON s.entry_id = e.entry_id
                    LEFT JOIN translations t ON t.sense_id = s.sense_id
                    WHERE e.lemma LIKE ?
                       OR lower(e.transliteration) LIKE ?
                       OR lower(t.gloss) LIKE ?
                    ORDER BY COALESCE(e.freq_rank, 999999) ASC
                    LIMIT ?
                    """,
                    (f"%{q}%", like_pat, like_pat, limit),
                ).fetchall()
                add_ids(sub_rows)

            results = [self._hydrate_entry(conn, eid, target_lang) for eid in entry_ids[:limit]]
            return {
                "query": q,
                "lang_code": lang_code,
                "target_lang": target_lang,
                "transliteration_hint": hint,
                "results": [r for r in results if r is not None],
            }
        finally:
            conn.close()

    def lookup_word(self, word: str, lang_code: str = "hi") -> dict[str, Any] | None:
        res = self.search(word, lang_code=lang_code, limit=1)
        if res["results"]:
            return res["results"][0]
        return None

    def _hydrate_entry(self, conn: sqlite3.Connection, entry_id: str, target_lang: str) -> dict[str, Any] | None:
        row = conn.execute("SELECT * FROM entries WHERE entry_id = ?", (entry_id,)).fetchone()
        if not row:
            return None

        sense_rows = conn.execute(
            "SELECT * FROM senses WHERE entry_id = ? ORDER BY sense_index ASC",
            (entry_id,),
        ).fetchall()

        senses = []
        all_glosses: list[str] = []
        for s in sense_rows:
            trans_rows = conn.execute(
                "SELECT target_lang, gloss, notes FROM translations WHERE sense_id = ? ORDER BY confidence DESC",
                (s["sense_id"],),
            ).fetchall()
            glosses = [t["gloss"] for t in trans_rows if t["target_lang"] == target_lang] or [
                t["gloss"] for t in trans_rows
            ]
            all_glosses.extend(glosses)
            senses.append(
                {
                    "sense_index": s["sense_index"],
                    "domain": s["domain"],
                    "definition_native": s["definition_native"],
                    "glosses": glosses,
                    "law_ids": json.loads(s["law_ids_json"] or "[]"),
                }
            )

        return {
            "entry_id": row["entry_id"],
            "lemma": row["lemma"],
            "transliteration": row["transliteration"] or devanagari_to_latin(row["lemma"]),
            "ipa": row["ipa"] or "",
            "pos": row["pos"],
            "morph": json.loads(row["morph_json"] or "{}"),
            "register": row["register"] or "neutral",
            "freq_rank": row["freq_rank"],
            "glosses": list(dict.fromkeys(all_glosses))[:8],
            "senses": senses,
        }
