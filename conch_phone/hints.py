"""Names to listen for, so speech recognition gets them right.

Invented names are what a phone line mishears most. Conversation Relay takes a
list of hints and lets us change it during the call, so it follows the game:
the people, things and places around the caller right now, not the whole world.
"""

from collections.abc import Iterable

# Conversation Relay documents no limit. These are the ones Twilio documents
# for hints on <Gather>.
MAX_HINTS = 500
MAX_HINT_CHARS = 100


def as_hints(names: Iterable[str]) -> str:
    """Comma-separated, each name once, in the order given."""
    cleaned = (" ".join(name.replace(",", " ").split()) for name in names)
    once: dict[str, str] = {}
    for name in cleaned:
        if 0 < len(name) <= MAX_HINT_CHARS:
            once.setdefault(name.lower(), name)
    return ",".join(list(once.values())[:MAX_HINTS])
