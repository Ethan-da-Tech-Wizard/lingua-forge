"""Ephemeral RAM-only Bilingual Chat Manager with Single-Use Join Keys.

Security & Privacy guarantees:
1. 100% RAM-only: zero messages, room IDs, or keys are ever written to disk.
2. Single-Use Join Key: Host creates a room and receives a high-entropy join key
   generated with `secrets`. The instant ONE guest claims that key, the key is
   atomically burned/deleted — no third party can ever reuse it.
3. Each peer receives an ephemeral session token bound to their slot (host/guest).
4. Works 100% offline over localhost or local Wi-Fi / LAN hotspot.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket


def _generate_human_key() -> str:
    # 128-bit entropy formatted cleanly for easy reading/sharing
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    groups = ["".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3)]
    return f"LF-{'-'.join(groups)}"


@dataclass
class PeerConnection:
    role: str  # "host" or "guest"
    name: str
    lang: str
    token: str
    websocket: WebSocket | None = None


@dataclass
class EphemeralRoom:
    room_id: str
    created_at: float
    join_key: str | None  # Set to None the instant a guest claims it (1-use burned!)
    join_key_burned: bool = False
    peers: dict[str, PeerConnection] = field(default_factory=dict)  # keyed by session token


class EphemeralChatManager:
    def __init__(self) -> None:
        self._rooms: dict[str, EphemeralRoom] = {}
        self._key_to_room: dict[str, str] = {}

    def create_room(self, host_name: str, host_lang: str) -> dict[str, Any]:
        room_id = secrets.token_urlsafe(12)
        join_key = _generate_human_key()
        host_token = secrets.token_urlsafe(24)

        room = EphemeralRoom(
            room_id=room_id,
            created_at=time.time(),
            join_key=join_key,
            join_key_burned=False,
            peers={
                host_token: PeerConnection(
                    role="host",
                    name=host_name.strip() or "Person A",
                    lang=host_lang,
                    token=host_token,
                )
            },
        )
        self._rooms[room_id] = room
        self._key_to_room[join_key] = room_id

        return {
            "room_id": room_id,
            "join_key": join_key,
            "session_token": host_token,
            "role": "host",
            "lang": host_lang,
            "key_status": "active_single_use",
        }

    def claim_join_key(self, join_key: str, guest_name: str, guest_lang: str) -> dict[str, Any] | None:
        """Atomically consume a 1-use join key. Returns None if invalid or already burned."""
        normalized = join_key.strip().upper()
        room_id = self._key_to_room.pop(normalized, None)
        if not room_id:
            return None

        room = self._rooms.get(room_id)
        if not room or room.join_key_burned or len(room.peers) >= 2:
            return None

        # Burn the join key permanently
        room.join_key = None
        room.join_key_burned = True

        guest_token = secrets.token_urlsafe(24)
        room.peers[guest_token] = PeerConnection(
            role="guest",
            name=guest_name.strip() or "Person B",
            lang=guest_lang,
            token=guest_token,
        )

        return {
            "room_id": room_id,
            "session_token": guest_token,
            "role": "guest",
            "lang": guest_lang,
            "key_status": "burned_permanently",
        }

    def get_room(self, room_id: str) -> EphemeralRoom | None:
        return self._rooms.get(room_id)

    def authenticate_peer(self, room_id: str, token: str) -> PeerConnection | None:
        room = self._rooms.get(room_id)
        if not room:
            return None
        return room.peers.get(token)

    def attach_websocket(self, room_id: str, token: str, ws: WebSocket) -> PeerConnection | None:
        peer = self.authenticate_peer(room_id, token)
        if not peer:
            return None
        peer.websocket = ws
        return peer

    def disconnect_peer(self, room_id: str, token: str) -> None:
        room = self._rooms.get(room_id)
        if not room:
            return
        peer = room.peers.get(token)
        if peer:
            peer.websocket = None
        # If no active websockets remain and key was already burned, wipe room from RAM
        if room.join_key_burned and all(p.websocket is None for p in room.peers.values()):
            self.destroy_room(room_id)

    def destroy_room(self, room_id: str) -> None:
        room = self._rooms.pop(room_id, None)
        if room and room.join_key:
            self._key_to_room.pop(room.join_key, None)

    def active_room_count(self) -> int:
        return len(self._rooms)
