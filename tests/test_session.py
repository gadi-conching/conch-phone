import asyncio

from conch_phone.session import heard_so_far
from tests.helpers import Call, SlowBackend, spoken


async def _in_game() -> tuple[Call, SlowBackend]:
    backend = SlowBackend()
    call = Call(backend)
    await call.start()
    await call.say("the slow door")
    call.sent.clear()
    return call, backend


async def _until_first_line(call: Call) -> None:
    async with asyncio.timeout(1):
        while not spoken(call.sent):
            await asyncio.sleep(0)


async def test_cutting_in_silences_the_reply_but_the_turn_still_finishes():
    call, backend = await _in_game()
    await call.session.handle({"type": "prompt", "voicePrompt": "knock", "last": True})
    await _until_first_line(call)
    await call.session.handle({"type": "interrupt", "utteranceUntilInterrupt": "First"})
    await call.session.handle({"type": "prompt", "voicePrompt": "push", "last": True})
    backend.go_on.set()
    await call.session.settled()

    assert backend.finished == ["knock", "push"]
    assert backend.heard == [None, "First"]
    assert spoken(call.sent) == "First knock. First push. Second push."


async def test_cutting_in_after_everything_was_sent_still_reports_what_was_heard():
    call, backend = await _in_game()
    backend.go_on.set()
    await call.say("knock")
    await call.session.handle(
        {"type": "interrupt", "utteranceUntilInterrupt": "First kn"}
    )
    await call.say("push")
    await call.say("pull")
    assert backend.heard == [None, "First kn", None]


async def test_a_backend_failure_is_spoken_and_the_call_goes_on():
    call, backend = await _in_game()
    backend.fail = True
    assert "Could you say that again" in await call.say("knock")
    backend.fail = False
    backend.go_on.set()
    assert await call.say("knock") == "First knock. Second knock."


async def test_hanging_up_mid_reply_lets_the_turn_finish():
    call, backend = await _in_game()
    await call.session.handle({"type": "prompt", "voicePrompt": "knock", "last": True})
    await _until_first_line(call)
    backend.go_on.set()
    await call.session.close()
    assert backend.finished == ["knock"]
    assert spoken(call.sent) == "First knock."


async def test_unfinished_and_empty_prompts_are_ignored():
    call, backend = await _in_game()
    await call.session.handle({"type": "prompt", "voicePrompt": "kno", "last": False})
    await call.session.handle({"type": "prompt", "voicePrompt": "  ", "last": True})
    await call.session.settled()
    assert call.sent == [] and backend.heard == []


async def test_the_time_limit_says_so_then_ends_the_call():
    call, _ = await _in_game()
    await call.session.time_is_up()
    assert "stop here" in spoken(call.sent)
    assert call.sent[-1] == {"type": "end"}


async def test_a_failed_sign_in_is_tried_again_when_the_caller_speaks():
    backend = SlowBackend()
    backend.fail = True
    call = Call(backend)
    assert "Could you say that again" in await call.start()
    backend.fail = False
    assert "The Slow Door" in await call.say("hello?")
    assert "A door" in await call.say("yes")


def test_heard_so_far_counts_the_lines_before_the_one_that_was_cut():
    sent = ["A hall.", "The key is under the mat."]
    assert heard_so_far(sent, "The key is") == "A hall. The key is"
    assert heard_so_far(sent, "A hall") == "A hall"
    assert heard_so_far(sent, "") == ""
