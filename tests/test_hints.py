from conch_phone.conch_backend import names_around
from conch_phone.hints import MAX_HINT_CHARS, MAX_HINTS, as_hints
from conch_phone.mock.backend import MockBackend
from tests.helpers import Call, SlowBackend

STATE = {
    "current_scene_id": "bar",
    "unlocked_scenes": ["bar", "alley"],
    "scenes": [
        {
            "id": "bar",
            "name": "The Bar",
            "npcs": [{"name": "Ilse Varga"}],
            "possessions": [
                {"name": "Whisky"},
                {"name": "Secret Letter", "hidden": True},
            ],
        },
        {"id": "alley", "name": "The Alley", "npcs": [{"name": "Nobody Near"}]},
        {"id": "vault", "name": "The Vault"},
    ],
    "character_data": {"possessions": [{"name": "Badge"}]},
}


def _hints(call: Call) -> list[str]:
    return [m["hints"] for m in call.sent if m["type"] == "hints"]


def test_hints_are_clean_and_within_twilios_limits():
    assert as_hints(["Ilse Varga", "ilse varga", " The  Bar ", "", "Vell, Old"]) == (
        "Ilse Varga,The Bar,Vell Old"
    )
    assert as_hints(["x" * (MAX_HINT_CHARS + 1)]) == ""
    assert as_hints(f"n{i}" for i in range(MAX_HINTS + 9)).count(",") == MAX_HINTS - 1


def test_only_what_is_around_the_caller_is_listened_for():
    assert names_around(STATE) == [
        "Ilse Varga",
        "Whisky",
        "Badge",
        "The Bar",
        "The Alley",
    ]
    assert names_around({}) == []


async def test_hints_follow_the_game_and_are_sent_only_when_they_change():
    call = Call(MockBackend())
    await call.start()
    assert _hints(call) == ["The Last Lantern,The Sleeper to Vell"]
    await call.say("the lantern")
    await call.say("what do I see")
    await call.say("go to the cottage")
    assert _hints(call)[1:] == [
        "rum,the cottage,the lamp room",
        "the keeper,the pier",
    ]


async def test_a_call_goes_on_when_the_names_cannot_be_read():
    backend = SlowBackend()
    backend.names = lambda game: [None]
    backend.go_on.set()
    call = Call(backend)
    await call.start()
    await call.say("slow")
    assert await call.say("knock") == "First knock. Second knock."


async def test_a_turn_the_caller_cut_off_still_updates_the_hints():
    backend = SlowBackend()
    call = Call(backend)
    await call.start()
    call.sent.clear()
    await call.session.handle({"type": "prompt", "voicePrompt": "slow", "last": True})
    await call.session.handle({"type": "interrupt", "utteranceUntilInterrupt": ""})
    await call.session.settled()
    assert _hints(call) == ["the Slow Door,Ilse"]
