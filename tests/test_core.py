"""End-to-end automated verification suite for LinguaForge."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app import app
from backend.transliterator import devanagari_to_latin, latin_to_devanagari

client = TestClient(app)


def test_transliterator_bidirectional() -> None:
    assert latin_to_devanagari("namaste") == "नमस्ते"
    assert latin_to_devanagari("main theek hoon.") == "मैं ठीक हूँ।"
    assert devanagari_to_latin("नमस्ते") == "namaste"
    assert "paani" in devanagari_to_latin("पानी")


def test_meta_and_universal_ui_switching() -> None:
    res_en = client.get("/api/meta?ui_lang=en")
    assert res_en.status_code == 200
    data_en = res_en.json()
    assert data_en["dictionary_stats"]["entries"] >= 150
    assert data_en["ui_strings"]["nav.course"] == "1-Hour Crash Course"

    res_hi = client.get("/api/meta?ui_lang=hi")
    assert res_hi.status_code == 200
    assert "क्रैश कोर्स" in res_hi.json()["ui_strings"]["nav.course"]

    res_hinglish = client.get("/api/meta?ui_lang=hi-Latn")
    assert res_hinglish.status_code == 200
    assert res_hinglish.json()["ui_strings"]["nav.dictionary"] == "Shabdkosh & Translate"


def test_dictionary_search_all_scripts() -> None:
    # English query
    r_en = client.get("/api/dictionary/search?q=water").json()
    assert any(e["lemma"] == "पानी" for e in r_en["results"])

    # Hinglish query
    r_lat = client.get("/api/dictionary/search?q=kitaab").json()
    assert any(e["lemma"] == "किताब" for e in r_lat["results"])

    # Devanagari query
    r_deva = client.get("/api/dictionary/search?q=नमस्ते").json()
    assert any(e["lemma"] == "नमस्ते" for e in r_deva["results"])


def test_offline_translation_both_directions() -> None:
    r1 = client.post("/api/translate", json={"text": "How are you?", "source_lang": "en", "target_lang": "hi"}).json()
    assert "आप" in r1["translated_text"]
    assert r1["transliteration"]

    r2 = client.post(
        "/api/translate",
        json={"text": "मैं किताब पढ़ता हूँ।", "source_lang": "hi", "target_lang": "en"},
    ).json()
    assert "book" in r2["translated_text"].lower() or "read" in r2["translated_text"].lower()


def test_bilingual_grammar_laws_cross_localization() -> None:
    # Hindi laws in English, Hindi, and Hinglish
    hi_in_en = client.get("/api/grammar/laws?target_lang=hi&ui_lang=en").json()["laws"]
    hi_in_hi = client.get("/api/grammar/laws?target_lang=hi&ui_lang=hi").json()["laws"]
    hi_in_latn = client.get("/api/grammar/laws?target_lang=hi&ui_lang=hi-Latn").json()["laws"]
    assert len(hi_in_en) >= 8
    assert hi_in_en[0]["title"] != hi_in_hi[0]["title"]
    assert hi_in_latn[0]["resolved_locale"] == "hi-Latn"

    # English laws in Hindi!
    en_in_hi = client.get("/api/grammar/laws?target_lang=en&ui_lang=hi").json()["laws"]
    assert len(en_in_hi) >= 5
    assert any("SVO" in law["title"] for law in en_in_hi)


def test_deterministic_grammar_validator_hindi() -> None:
    # Valid Hindi
    ok = client.post("/api/grammar/validate", json={"text": "मैं पानी पीता हूँ।", "lang_code": "hi", "ui_lang": "en"}).json()
    assert ok["valid"] is True

    # Broken oblique pronoun ("मैं को" -> "मुझे")
    bad_obl = client.post("/api/grammar/validate", json={"text": "मैं को पानी चाहिए।", "lang_code": "hi", "ui_lang": "en"}).json()
    assert bad_obl["valid"] is False
    assert bad_obl["suggested_fix"] == "मुझे पानी चाहिए।"
    assert any(d["law_id"] == "hi.case.oblique_before_postposition" for d in bad_obl["diagnostics"])

    # Broken SOV + Copula ("मैं हूँ ठीक" -> "मैं ठीक हूँ।")
    bad_sov = client.post("/api/grammar/validate", json={"text": "मैं हूँ ठीक", "lang_code": "hi", "ui_lang": "hi"}).json()
    assert bad_sov["valid"] is False
    assert bad_sov["suggested_fix"] == "मैं ठीक हूँ।"
    assert any(d["law_id"] == "hi.syntax.sov_order" for d in bad_sov["diagnostics"])


def test_deterministic_grammar_validator_english() -> None:
    bad = client.post("/api/grammar/validate", json={"text": "I is a apple.", "lang_code": "en", "ui_lang": "hi"}).json()
    assert bad["valid"] is False
    assert bad["suggested_fix"] == "I am an apple."
    law_ids = {d["law_id"] for d in bad["diagnostics"]}
    assert "en.agreement.subject_verb" in law_ids
    assert "en.determiner.a_vs_an" in law_ids

    bad_do = client.post("/api/grammar/validate", json={"text": "He no go.", "lang_code": "en", "ui_lang": "en"}).json()
    assert bad_do["valid"] is False
    assert bad_do["suggested_fix"] == "He does not go."


def test_deterministic_sentence_builder() -> None:
    res = client.post(
        "/api/grammar/build",
        json={
            "lang_code": "hi",
            "subject": "मैं",
            "obj": "चाय",
            "verb_stem": "पी",
            "tense": "present_habitual",
            "gender": "m",
            "polarity": "negative",
            "is_question": False,
            "ui_lang": "en",
        },
    ).json()
    assert res["valid"] is True
    assert res["sentence"] == "मैं चाय नहीं पीता हूँ।"


def test_crash_course_en_to_hi() -> None:
    course = client.get("/api/courses/en_to_hi").json()
    assert course["source_lang"] == "en"
    assert course["target_lang"] == "hi"
    assert "English Speakers" in course["audience_label"]
    assert len(course["modules"]) == 4


def test_ephemeral_one_use_key_chat_burns_key() -> None:
    created = client.post("/api/chat/rooms", json={"host_name": "Ethan", "host_lang": "en"}).json()
    join_key = created["join_key"]
    assert join_key.startswith("LF-")

    # First guest joins successfully
    joined = client.post(
        "/api/chat/rooms/join",
        json={"join_key": join_key, "guest_name": "Aarav", "guest_lang": "hi"},
    )
    assert joined.status_code == 200
    assert joined.json()["key_status"] == "burned_permanently"

    # Second attempt with the SAME 1-use key MUST be rejected with 403!
    replay = client.post(
        "/api/chat/rooms/join",
        json={"join_key": join_key, "guest_name": "Intruder", "guest_lang": "en"},
    )
    assert replay.status_code == 403

    # Verify live WebSocket bilingual translation between Host (en) and Guest (hi)
    room_id = created["room_id"]
    with client.websocket_connect(f"/ws/chat/{room_id}?token={created['session_token']}") as ws_host:
        _ = ws_host.receive_json()  # system join msg
        with client.websocket_connect(f"/ws/chat/{room_id}?token={joined.json()['session_token']}") as ws_guest:
            _ = ws_host.receive_json()  # guest joined system msg
            _ = ws_guest.receive_json()  # guest joined system msg

            ws_host.send_json({"text": "How are you?", "lang": "en"})
            host_echo = ws_host.receive_json()
            guest_recv = ws_guest.receive_json()
            assert host_echo["from_self"] is True
            assert guest_recv["from_self"] is False
            assert "आप" in guest_recv["translated_text"]
