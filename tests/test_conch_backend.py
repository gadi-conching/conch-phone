import json

import httpx
import pytest

from conch_phone.callers import Caller
from conch_phone.conch_backend import ConchBackend
from tests.helpers import NUMBER

SESSION = {
    "access_token": "tok",
    "adventures": [
        {"id": "a1", "title": "The Hall", "pitch": "A hall.", "moods": ["Noir"]}
    ],
    "saved_game": {"id": "s1", "adventure_id": "a1", "place": "the door"},
}


class Conch:
    """A fake Conch API that records requests and streams canned events."""

    def __init__(self) -> None:
        self.turns: list[dict] = []
        self.events: list[tuple[str, dict]] = []
        self.session_request: httpx.Request | None = None
        self.forgot = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/phone/session":
            self.session_request = request
            return httpx.Response(200, json=SESSION)
        assert request.headers["Authorization"] == "Bearer tok"
        if request.url.path == "/api/account/npc-memories":
            self.forgot = request.method == "DELETE"
            return httpx.Response(200, json={"status": "forgotten"})
        if request.url.path == "/api/adventure-states":
            return httpx.Response(
                200, json={"id": "s2", "current_scene_name": "the hall"}
            )
        self.turns.append(json.loads(request.content))
        body = "".join(
            f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in self.events
        )
        return httpx.Response(200, text=body)


@pytest.fixture
async def playing():
    conch = Conch()
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(conch), base_url="http://conch"
    )
    player = await ConchBackend(client, "s3cret", "voices").sign_in(Caller(NUMBER))
    return conch, player, await player.saved_game()


async def _say(player, game, text="look", heard=None):
    return [line async for line in player.turn(game, text, heard=heard)]


async def test_signing_in_sends_the_number_and_the_secret(playing):
    conch, player, game = playing
    assert json.loads(conch.session_request.content) == {"number": NUMBER}
    assert conch.session_request.headers["X-Phone-Secret"] == "s3cret"
    assert (game.id, game.adventure.title, game.place) == ("s1", "The Hall", "the door")
    assert (await player.new_game("a1")).id == "s2"


async def test_sentences_keep_their_voice_and_their_directions(playing):
    conch, player, game = playing
    conch.events = [
        ("sentence", {"text": "[sighs] Go away.", "voice_id": "v1"}),
        ("sentence", {"text": "[laughs]", "voice_id": "v1"}),
        ("cost", {}),
        ("state", {"updated_state": {}}),
        ("done", {}),
    ]
    lines = await _say(player, game)
    assert [(line.text, line.voice) for line in lines] == [
        ("[sighs] Go away.", "v1"),
        ("[laughs]", "v1"),
    ]
    assert conch.turns[0]["voiced_by_client"] is True
    assert "heard_reply" not in conch.turns[0]


async def test_a_cut_off_reply_is_reported_even_when_nothing_was_heard(playing):
    conch, player, game = playing
    await _say(player, game, heard="")
    assert conch.turns[0]["heard_reply"] == ""


async def test_an_unfinished_sentence_is_joined_with_the_next_one(playing):
    conch, player, game = playing
    conch.events = [("incomplete_input", {"text": "I want to go"}), ("done", {})]
    assert await _say(player, game, "I want to go") == []
    conch.events = []
    await _say(player, game, "to the bar")
    await _say(player, game, "look")
    assert [turn["text"] for turn in conch.turns] == [
        "I want to go",
        "I want to go to the bar",
        "look",
    ]


async def test_the_end_and_the_daily_limit(playing):
    conch, player, game = playing
    conch.events = [("state", {"updated_state": {}, "is_completed": True})]
    assert (await _say(player, game))[0].ends_game
    conch.events = [("error", {"message": "x", "code": "USAGE_LIMIT"})]
    assert (await _say(player, game))[0].hangs_up
    conch.events = [("error", {"message": "boom"})]
    with pytest.raises(RuntimeError, match="boom"):
        await _say(player, game)


async def test_forgetting_the_caller_clears_the_characters_memories(playing):
    conch, player, _game = playing
    await player.forget()
    assert conch.forgot
