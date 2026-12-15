import pytest

from conch_phone.mock.backend import MockBackend
from tests.helpers import HOST_VOICE, Call

WINS = {
    "the lantern": [
        "take the rum",
        "go to the cottage",
        "talk to her",
        "give her the rum",
        "go back",
        "climb the tower",
    ],
    "the train": [
        "take the watch",
        "go to the corridor",
        "talk to him",
        "give him the watch",
        "go through the door",
    ],
}


@pytest.mark.parametrize("choice", WINS)
async def test_each_adventure_can_be_won_by_voice_alone(choice):
    backend = MockBackend()
    call = Call(backend)
    await call.start()
    await call.say(choice)
    for line in WINS[choice]:
        reply = await call.say(line)
    assert "That was the end of the adventure" in reply
    assert "Welcome to Conch" in await Call(backend).start()  # nothing left to resume


async def test_a_locked_way_says_why():
    call = Call(MockBackend())
    await call.start()
    await call.say("the train")
    await call.say("go to the corridor")
    assert "No ticket, no stop" in await call.say("go through the door")


async def test_questions_are_answered_aloud():
    call = Call(MockBackend())
    await call.start()
    await call.say("the lantern")
    assert "the cottage, and the lamp room" in await call.say("Where can I go?")
    assert "nothing" in await call.say("What do I have?")
    assert "alone" in await call.say("Who is here?")
    assert "Rain drums" in await call.say("What can I see?")
    assert "warm a cold keeper" in await call.say("Give me a hint")


async def test_characters_speak_in_their_own_voice_and_the_host_comes_back():
    call = Call(MockBackend())
    await call.start()
    await call.say("the lantern")
    await call.say("take the rum")
    await call.say("go to the cottage")
    call.sent.clear()
    await call.say("give her the rum")
    voices = [m["language"]["voice"] for m in call.sent if m["type"] == "config"]
    assert len(voices) == 2 and voices[0] != HOST_VOICE and voices[1] == HOST_VOICE
    assert [m["type"] for m in call.sent[:2]] == ["config", "text"]


async def test_a_taken_item_is_no_longer_described():
    call = Call(MockBackend())
    await call.start()
    assert "bottle of rum" in await call.say("the lantern")
    await call.say("take the rum")
    assert "bottle of rum" not in await call.say("look around")
