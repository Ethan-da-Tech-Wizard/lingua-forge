"""LinguaForge FastAPI + WebSocket server.

Serves:
- REST API for universal language packs, SQLite FTS5 dictionary, offline Argos
  translation, deterministic grammar-law validator & sentence builder, and courses.
- WebSocket server for ephemeral 1-use-key offline bilingual chat.
- Static zero-build accessible frontend (`frontend/`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.chat_manager import EphemeralChatManager
from backend.dictionary import DictionaryEngine
from backend.grammar_engine import GrammarEngine
from backend.pack_loader import PackRegistry
from backend.translator import TranslationEngine
from backend.transliterator import devanagari_to_latin, has_devanagari, latin_to_devanagari

ROOT = Path(__file__).resolve().parents[1]
PACKS_DIR = ROOT / "packs"
FRONTEND_DIR = ROOT / "frontend"

registry = PackRegistry(PACKS_DIR)
dictionary = DictionaryEngine(PACKS_DIR)
translator = TranslationEngine(dictionary)
grammar = GrammarEngine(registry)
chat_manager = EphemeralChatManager()

app = FastAPI(
    title="LinguaForge",
    description="Universal offline-first language engine, dictionary, deterministic grammar validator, crash courses, and ephemeral bilingual chat.",
    version="0.1.0",
)


class TranslateRequest(BaseModel):
    text: str
    source_lang: str = "en"
    target_lang: str = "hi"


class TransliterateRequest(BaseModel):
    text: str
    direction: str = "auto"  # "auto", "latin_to_deva", "deva_to_latin"


class GrammarValidateRequest(BaseModel):
    text: str
    lang_code: str = "hi"
    ui_lang: str = "en"


class SentenceBuildRequest(BaseModel):
    lang_code: str = "hi"
    subject: str
    obj: str = ""
    verb_stem: str
    tense: str = "present_habitual"
    gender: str = "m"
    polarity: str = "affirmative"
    is_question: bool = False
    ui_lang: str = "en"


class CreateRoomRequest(BaseModel):
    host_name: str = "Person A"
    host_lang: str = "en"


class JoinRoomRequest(BaseModel):
    join_key: str
    guest_name: str = "Person B"
    guest_lang: str = "hi"


@app.get("/api/meta")
def get_meta(ui_lang: str = Query(default="en")) -> dict[str, Any]:
    return {
        "app": "LinguaForge",
        "version": "0.1.0",
        "offline_first": True,
        "languages": registry.list_languages(),
        "ui_strings": registry.get_ui_strings(ui_lang),
        "dictionary_stats": dictionary.stats("hi"),
        "translation_pairs": translator.installed_pairs(),
        "courses": registry.list_courses(),
        "active_ephemeral_rooms": chat_manager.active_room_count(),
    }


@app.get("/api/dictionary/search")
def search_dictionary(
    q: str = Query(..., min_length=1),
    lang_code: str = Query(default="hi"),
    target_lang: str = Query(default="en"),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    return dictionary.search(q, lang_code=lang_code, target_lang=target_lang, limit=limit)


@app.post("/api/translate")
def translate_text(req: TranslateRequest) -> dict[str, Any]:
    return translator.translate(req.text, source_lang=req.source_lang, target_lang=req.target_lang)


@app.post("/api/transliterate")
def transliterate_text(req: TransliterateRequest) -> dict[str, str]:
    text = req.text
    if req.direction == "latin_to_deva":
        out = latin_to_devanagari(text)
    elif req.direction == "deva_to_latin":
        out = devanagari_to_latin(text)
    else:
        out = devanagari_to_latin(text) if has_devanagari(text) else latin_to_devanagari(text)
    return {"input": text, "output": out}


@app.get("/api/grammar/laws")
def list_grammar_laws(
    target_lang: str = Query(default="hi"),
    ui_lang: str = Query(default="en"),
    domain: str | None = Query(default=None),
) -> dict[str, Any]:
    return {
        "target_lang": target_lang,
        "ui_lang": ui_lang,
        "laws": registry.list_laws(target_lang=target_lang, ui_lang=ui_lang, domain=domain),
    }


@app.post("/api/grammar/validate")
def validate_grammar(req: GrammarValidateRequest) -> dict[str, Any]:
    return grammar.validate(req.text, lang_code=req.lang_code, ui_lang=req.ui_lang)


@app.post("/api/grammar/build")
def build_sentence(req: SentenceBuildRequest) -> dict[str, Any]:
    result = grammar.build_sentence(
        lang_code=req.lang_code,
        subject=req.subject,
        obj=req.obj,
        verb_stem=req.verb_stem,
        tense=req.tense,
        gender=req.gender,
        polarity=req.polarity,
        is_question=req.is_question,
        ui_lang=req.ui_lang,
    )
    # Also attach an offline translation into the opposite language for clarity
    other_lang = "en" if req.lang_code == "hi" else "hi"
    tx = translator.translate(result["sentence"], source_lang=req.lang_code, target_lang=other_lang)
    result["translation"] = tx["translated_text"]
    result["translation_transliteration"] = tx["transliteration"]
    return result


@app.get("/api/courses")
def get_courses() -> dict[str, Any]:
    return {"courses": registry.list_courses()}


@app.get("/api/courses/{course_id}")
def get_course(course_id: str) -> dict[str, Any]:
    course = registry.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail=f"Course '{course_id}' not found.")
    return course


@app.post("/api/chat/rooms")
def create_chat_room(req: CreateRoomRequest) -> dict[str, Any]:
    return chat_manager.create_room(host_name=req.host_name, host_lang=req.host_lang)


@app.post("/api/chat/rooms/join")
def join_chat_room(req: JoinRoomRequest) -> dict[str, Any]:
    joined = chat_manager.claim_join_key(
        join_key=req.join_key,
        guest_name=req.guest_name,
        guest_lang=req.guest_lang,
    )
    if not joined:
        raise HTTPException(
            status_code=403,
            detail="Join key is invalid, expired, or has already been used and burned.",
        )
    return joined


@app.websocket("/ws/chat/{room_id}")
async def chat_websocket(websocket: WebSocket, room_id: str, token: str = Query(...)) -> None:
    peer = chat_manager.authenticate_peer(room_id, token)
    if not peer:
        await websocket.close(code=4003)
        return

    await websocket.accept()
    chat_manager.attach_websocket(room_id, token, websocket)
    room = chat_manager.get_room(room_id)

    # Notify everyone in the room about peer join / key burn state
    if room:
        for p in room.peers.values():
            if p.websocket:
                await p.websocket.send_json(
                    {
                        "type": "system",
                        "message": f"{peer.name} ({peer.lang}) joined. 1-use key burned: {room.join_key_burned}.",
                        "key_burned": room.join_key_burned,
                        "peer_count": len(room.peers),
                    }
                )

    try:
        while True:
            payload = await websocket.receive_json()
            text = (payload.get("text") or "").strip()
            if not text:
                continue
            sender_lang = payload.get("lang") or peer.lang
            peer.lang = sender_lang

            room = chat_manager.get_room(room_id)
            if not room:
                break

            for other in room.peers.values():
                if not other.websocket:
                    continue
                if other.token == token:
                    # Echo back to sender in their own language + transliteration
                    await other.websocket.send_json(
                        {
                            "type": "message",
                            "from_self": True,
                            "sender_name": peer.name,
                            "sender_lang": sender_lang,
                            "original_text": text,
                            "translated_text": text,
                            "transliteration": devanagari_to_latin(text) if has_devanagari(text) else "",
                        }
                    )
                else:
                    tx = translator.translate(text, source_lang=sender_lang, target_lang=other.lang)
                    await other.websocket.send_json(
                        {
                            "type": "message",
                            "from_self": False,
                            "sender_name": peer.name,
                            "sender_lang": sender_lang,
                            "original_text": text,
                            "translated_text": tx["translated_text"],
                            "transliteration": tx["transliteration"],
                            "engine": tx["engine"],
                        }
                    )
    except WebSocketDisconnect:
        chat_manager.disconnect_peer(room_id, token)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")
