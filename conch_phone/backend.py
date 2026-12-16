"""What the phone agent needs from a game engine.

``conch_phone.conch_backend`` is the real one. The mock in ``conch_phone.mock``
needs no network, so the agent runs on its own.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from conch_phone.callers import Caller


@dataclass(frozen=True)
class Line:
    """One spoken line. ``voice`` is a TTS voice ID, None for the host/narrator."""

    text: str
    voice: str | None = None
    ends_game: bool = False
    hangs_up: bool = False


@dataclass(frozen=True)
class AdventureInfo:
    id: str
    title: str
    pitch: str
    moods: tuple[str, ...] = ()


@dataclass(frozen=True)
class Game:
    id: str
    adventure: AdventureInfo
    place: str


class Player(Protocol):
    """One caller, signed in for the length of one call."""

    async def adventures(self) -> list[AdventureInfo]: ...

    async def saved_game(self) -> Game | None:
        """The caller's unfinished game. Always None for a guest."""
        ...

    async def new_game(self, adventure_id: str) -> Game: ...

    def opening(self, game: Game, *, resumed: bool) -> AsyncIterator[Line]: ...

    def turn(self, game: Game, text: str, *, heard: str | None) -> AsyncIterator[Line]:
        """Play one turn.

        ``heard`` is None when the caller heard the whole previous reply.
        Otherwise they cut in, and it is the part that was spoken before that.
        No lines at all means the words were not for the game: stay silent.
        """
        ...

    def names(self, game: Game) -> list[str]:
        """People, things and places the caller may name right now."""
        ...

    async def forget(self) -> None:
        """Clear what the characters remember about this caller. Saves stay."""
        ...


class GameBackend(Protocol):
    async def sign_in(self, caller: Caller) -> Player: ...
