"""Plays real Conch adventures over the Conch API.

The whole contract, for anyone writing another backend:

- ``POST /api/phone/session`` signs a caller in by number (or as a guest) and
  returns a token, the adventures on offer and the caller's saved game.
- ``POST /api/adventure-states`` starts a game.
- ``DELETE /api/account/npc-memories`` makes the characters forget the caller.
- ``POST /api/adventures/logic/stream`` plays one turn and streams the reply
  as server-sent events, one sentence at a time, each with its speaker's voice.
"""

import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx

from conch_phone.backend import AdventureInfo, Game, Line
from conch_phone.callers import Caller

logger = logging.getLogger(__name__)

# The reply starts within seconds, but a turn may pause between sentences.
_TIMEOUT = httpx.Timeout(60, connect=10)
_DONE_FOR_TODAY = {"USAGE_LIMIT"}


async def read_events(lines: AsyncIterator[str]) -> AsyncIterator[tuple[str, Any]]:
    """Server-sent events as (name, data)."""
    name = ""
    async for line in lines:
        if line.startswith("event:"):
            name = line.removeprefix("event:").strip()
        elif line.startswith("data:") and name:
            yield name, json.loads(line.removeprefix("data:"))
            name = ""


def names_around(state: dict[str, Any]) -> list[str]:
    """People here, things here and in the bag, and the places open to the caller."""
    scenes = state.get("scenes") or []
    here = next((s for s in scenes if s["id"] == state.get("current_scene_id")), {})
    bag = (state.get("character_data") or {}).get("possessions") or []
    items = [*(here.get("possessions") or []), *bag]
    open_places = set(state.get("unlocked_scenes") or [])
    return [
        *(person["name"] for person in here.get("npcs") or []),
        *(item["name"] for item in items if not item.get("hidden")),
        *(scene["name"] for scene in scenes if scene["id"] in open_places),
    ]


class ConchBackend:
    def __init__(
        self, client: httpx.AsyncClient, secret: str, tts_provider: str
    ) -> None:
        self._client = client
        self._secret = secret
        self._tts_provider = tts_provider

    @classmethod
    def at(cls, url: str, secret: str, tts_provider: str) -> "ConchBackend":
        return cls(
            httpx.AsyncClient(base_url=url, timeout=_TIMEOUT), secret, tts_provider
        )

    async def sign_in(self, caller: Caller) -> "ConchPlayer":
        response = await self._client.post(
            "/api/phone/session",
            json={"number": caller.number},
            headers={"X-Phone-Secret": self._secret},
        )
        response.raise_for_status()
        return ConchPlayer(self._client, response.json(), self._tts_provider)


class ConchPlayer:
    """One signed-in caller, for the length of one call."""

    def __init__(
        self, client: httpx.AsyncClient, session: dict[str, Any], tts_provider: str
    ) -> None:
        self._client = client
        self._headers = {"Authorization": f"Bearer {session['access_token']}"}
        self._adventures = [
            AdventureInfo(
                a["id"],
                a["title"],
                a["pitch"],
                tuple(word.lower() for word in a["moods"]),
            )
            for a in session["adventures"]
        ]
        self._saved = session["saved_game"]
        self._providers = {"tts": tts_provider, "stt": "twilio"}
        self._names: list[str] = []
        self._held = ""  # words of a sentence the caller has not finished yet

    async def adventures(self) -> list[AdventureInfo]:
        return self._adventures

    async def saved_game(self) -> Game | None:
        if not self._saved:
            return None
        adventure = next(
            a for a in self._adventures if a.id == self._saved["adventure_id"]
        )
        return Game(self._saved["id"], adventure, self._saved["place"])

    async def new_game(self, adventure_id: str) -> Game:
        response = await self._client.post(
            "/api/adventure-states",
            json={"adventure_id": adventure_id},
            headers=self._headers,
        )
        response.raise_for_status()
        state = response.json()
        adventure = next(a for a in self._adventures if a.id == adventure_id)
        return Game(state["id"], adventure, state.get("current_scene_name") or "")

    async def opening(self, game: Game, *, resumed: bool) -> AsyncIterator[Line]:
        kind = "RESUME_ADVENTURE" if resumed else "START_ADVENTURE"
        async for line in self._stream(
            game, {"request_type": kind, "engine_prologue": True}
        ):
            yield line

    async def turn(
        self, game: Game, text: str, *, heard: str | None
    ) -> AsyncIterator[Line]:
        said = f"{self._held} {text}".strip()
        self._held = ""
        body: dict[str, Any] = {"text": said, "voice_input": True}
        if heard is not None:
            body["heard_reply"] = heard
        async for line in self._stream(game, body):
            yield line

    def names(self, game: Game) -> list[str]:
        return self._names

    async def forget(self) -> None:
        response = await self._client.delete(
            "/api/account/npc-memories", headers=self._headers
        )
        response.raise_for_status()

    async def _stream(self, game: Game, body: dict[str, Any]) -> AsyncIterator[Line]:
        request = {
            "adventure_state_id": game.id,
            "message_id": uuid.uuid4().hex,
            "client": "phone",
            "providers": self._providers,
            # Twilio speaks: Conch picks the voices and sends only text.
            "voiced_by_client": True,
            "server_handoff": True,
            **body,
        }
        async with self._client.stream(
            "POST", "/api/adventures/logic/stream", json=request, headers=self._headers
        ) as response:
            response.raise_for_status()
            async for name, data in read_events(response.aiter_lines()):
                line = self._line(name, data)
                if line:
                    yield line

    def _line(self, name: str, data: dict[str, Any]) -> Line | None:
        if name == "sentence":
            text = (data.get("text") or "").strip()
            return Line(text, voice=data.get("voice_id")) if text else None
        if name == "incomplete_input":
            self._held = data.get("text") or ""
        elif name == "state":
            self._names = names_around(data.get("updated_state") or {})
            if data.get("is_completed"):
                return Line("", ends_game=True)
        elif name == "error":
            if data.get("code") in _DONE_FOR_TODAY:
                return Line(
                    "That is all the playing we can do today. Please call again tomorrow.",
                    hangs_up=True,
                )
            raise RuntimeError(
                f"Conch refused the turn: {data.get('code') or data.get('message')}"
            )
        return None
