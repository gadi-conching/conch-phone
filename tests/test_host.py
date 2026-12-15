import pytest

from conch_phone.backend import Line
from conch_phone.callers import Caller
from conch_phone.host import normalise, pick
from conch_phone.mock.backend import MockBackend
from tests.helpers import Call, SlowBackend


async def _adventures():
    return await (await MockBackend().sign_in(Caller(None))).adventures()


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("The Last Lantern, please.", "last-lantern"),
        ("the train one", "night-train"),
        ("something scary", "last-lantern"),
        ("the second one", "night-train"),
        ("One.", "last-lantern"),
        ("you choose", "last-lantern"),
        ("what time is it", None),
        ("a spooky train", None),
    ],
)
async def test_pick(said, expected):
    chosen = pick(normalise(said), await _adventures())
    assert (chosen.id if chosen else None) == expected


async def test_calling_back_continues_the_saved_game():
    backend = MockBackend()
    first = Call(backend)
    await first.start()
    await first.say("the lantern")
    await first.say("take the rum")
    await first.say("go to the cottage")

    again = Call(backend)
    assert "We left The Last Lantern at the cottage" in await again.start()
    assert "old keeper" in await again.say("yes please")
    assert "the rum" in await again.say("what do I have?")


async def test_a_returning_caller_can_ask_for_another_adventure():
    backend = MockBackend()
    first = Call(backend)
    await first.start()
    await first.say("the lantern")
    again = Call(backend)
    await again.start()
    assert "moving train" in await again.say("ok, the train this time")


async def test_guests_are_told_there_is_no_save_and_nothing_is_kept():
    backend = MockBackend()
    call = Call(backend, number="anonymous")
    assert "won't be able to save" in await call.start()
    await call.say("the lantern")
    assert "Welcome to Conch" in await Call(backend, number="anonymous").start()


async def test_repeat_says_the_last_reply_again_without_playing_a_turn():
    call = Call(MockBackend())
    await call.start()
    await call.say("the lantern")
    reply = await call.say("take the rum")
    assert await call.say("Sorry, can you repeat that?") == reply
    assert await call.say("say that again") == reply


async def test_goodbye_to_a_character_does_not_end_the_call():
    call = Call(MockBackend())
    await call.start()
    await call.say("the lantern")
    await call.say("goodbye")
    assert {"type": "end"} not in call.sent
    assert "Your game is saved" in await call.say("Stop playing.")
    assert call.sent[-1] == {"type": "end"}


async def test_after_the_only_adventure_it_offers_to_play_it_again():
    backend = SlowBackend()

    async def last_turn(game, text, *, heard):
        yield Line("The end.", ends_game=True)

    backend.turn = last_turn
    call = Call(backend)
    await call.start()
    await call.say("yes")
    assert "Would you like to play it again?" in await call.say("open the door")
