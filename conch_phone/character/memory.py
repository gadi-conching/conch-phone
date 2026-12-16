"""What one character remembers about one caller.

A prompt only has room for the latest exchanges. Just before older ones drop
out of it, an AI model folds them into a short note that stays in the
character's prompt, across calls. Run ``fold`` in the background after each
exchange, so the caller never waits for it.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

MAX_LINES = 12
MAX_CHARS = 1000
_NOTHING_NEW = "SAME"
_SPEAKERS = {"user": "Player", "assistant": "Character"}

Message = dict[str, Any]  # {"role": "user" | "assistant", "content": str}
AskModel = Callable[[str, str], Awaitable[str]]  # (instructions, talk) -> answer


@dataclass(frozen=True)
class Memory:
    note: str = ""
    read: int = 0  # how many messages of the talk the note covers


class UnusableNote(ValueError):
    """The model answered with something that is not a note."""


def _prompt(name: str) -> str:
    return (files(__package__) / "prompts" / f"{name}.md").read_text("utf-8")


def for_prompt(memory: Memory) -> str:
    """The section to add to the character's prompt. "" with nothing to recall."""
    return _prompt("recall").format(note=memory.note) if memory.note else ""


async def fold(
    memory: Memory, talk: list[Message], *, window: int, ask: AskModel
) -> Memory:
    """The memory after reading the talk, or the same one while ``window``
    exchanges (what the character's prompt still shows) hold all of it.

    Raises ``UnusableNote`` on a bad answer. Keep the old memory then: the same
    talk is read again after the next exchange.
    """
    transcript = unread_talk(talk[memory.read :], window)
    if not transcript:
        return memory
    answer = await ask(
        _prompt("remember").format(
            old_note=memory.note or "(nothing yet)",
            nothing_new=_NOTHING_NEW,
            max_lines=MAX_LINES,
        ),
        transcript,
    )
    note = clean_note(answer)
    if not note and answer.strip() != _NOTHING_NEW:
        raise UnusableNote("no note in the model's answer")
    return Memory(note or memory.note, len(talk))


def unread_talk(unread: list[Message], window: int) -> str:
    """A transcript. "" while it is too short, or the caller said nothing in it."""
    if len(unread) < 2 * window:
        return ""
    spoken = [m for m in unread if m["role"] in _SPEAKERS and m["content"].strip()]
    if not any(m["role"] == "user" for m in spoken):
        return ""
    return "\n".join(f"{_SPEAKERS[m['role']]}: {m['content'].strip()}" for m in spoken)


def clean_note(answer: str) -> str:
    """Only the "- " lines of the answer, as many as fit."""
    lines = [line.strip() for line in answer.splitlines()]
    note = ""
    for line in [line for line in lines if line.startswith("- ")][:MAX_LINES]:
        longer = f"{note}\n{line}".strip()
        if len(longer) > MAX_CHARS:
            break
        note = longer
    return note
