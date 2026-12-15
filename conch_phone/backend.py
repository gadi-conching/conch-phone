"""What the phone agent needs from a game engine.

The mock in ``conch_phone.mock`` implements this, so the agent runs on its own.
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


class GameBackend(Protocol):
    async def adventures(self) -> list[AdventureInfo]: ...

    async def saved_game(self, caller: Caller) -> Game | None:
        """The caller's unfinished game. Always None for a guest."""
        ...

    async def new_game(self, caller: Caller, adventure_id: str) -> Game: ...

    def opening(self, game: Game, *, resumed: bool) -> AsyncIterator[Line]: ...

    def turn(self, game: Game, text: str, *, heard: str | None) -> AsyncIterator[Line]:
        """Play one turn.

        ``heard`` is None when the caller heard the whole previous reply.
        Otherwise they cut in, and it is the part that was spoken before that.
        """
        ...
