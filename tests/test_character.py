import pytest

from conch_phone.character.hearing import cut_off_note, heard_part
from conch_phone.character.memory import (
    MAX_CHARS,
    MAX_LINES,
    Memory,
    UnusableNote,
    clean_note,
    fold,
    for_prompt,
)

REPLY = "The guard nods. The key is under the mat."


def _talk(*pairs):
    return [
        message
        for said, reply in pairs
        for message in (
            {"role": "user", "content": said},
            {"role": "assistant", "content": reply},
        )
    ]


class Model:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.asked: list[tuple[str, str]] = []

    async def __call__(self, instructions: str, talk: str) -> str:
        self.asked.append((instructions, talk))
        return self.answer


async def test_a_full_window_of_talk_becomes_a_note():
    model = Model("- Call them Sam")
    talk = _talk(("I'm Sam", "Evening, Sam."), ("Cold night", "Sure is."))
    memory = await fold(Memory("- Likes tea"), talk, window=2, ask=model)
    assert memory == Memory("- Call them Sam", read=4)
    instructions, transcript = model.asked[0]
    assert "- Likes tea" in instructions
    assert transcript.startswith("Player: I'm Sam\nCharacter: Evening, Sam.")


async def test_the_model_is_not_asked_while_the_prompt_still_holds_the_talk():
    model = Model("- x")
    read = Memory("- Call them Sam", read=2)
    talk = _talk(("I'm Sam", "Hi."), ("Cold", "Yes."))
    assert await fold(read, talk, window=2, ask=model) is read
    assert model.asked == []


async def test_a_caller_who_said_nothing_teaches_nothing():
    model = Model("- x")
    assert await fold(Memory(), _talk(("", "Hello?")), window=1, ask=model) == Memory()


async def test_nothing_new_keeps_the_note_and_moves_on():
    old = Memory("- Call them Sam")
    assert await fold(
        old, _talk(("Hm", "Yes.")), window=1, ask=Model("SAME")
    ) == Memory("- Call them Sam", read=2)


async def test_an_answer_that_is_no_note_is_an_error_so_the_talk_is_read_again():
    with pytest.raises(UnusableNote):
        await fold(Memory(), _talk(("Hi", "Hi.")), window=1, ask=Model("Sure! Here"))


def test_a_note_stays_short():
    assert len(clean_note("- a\n" * 30).splitlines()) == MAX_LINES
    assert len(clean_note(f"- {'x' * 600}\n" * 3)) <= MAX_CHARS


def test_only_a_character_with_a_memory_gets_the_section():
    assert for_prompt(Memory()) == ""
    assert "- Call them Sam" in for_prompt(Memory("- Call them Sam"))


@pytest.mark.parametrize(
    ("heard", "expected"),
    [
        ("the guard nods the KEY is", "The guard nods. The key is"),
        ("", ""),
        (REPLY, None),
        ("Earlier line. The guard nods.", "The guard nods"),
        ("Something else entirely", None),
    ],
)
def test_how_much_was_heard(heard, expected):
    assert heard_part(REPLY, heard) == expected


def test_the_character_is_told_where_it_was_cut_off():
    assert 'only heard: "The guard nods"' in cut_off_note("The guard nods")
