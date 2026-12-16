"""The voice that answers the phone: picks an adventure, then steps aside."""

import re
from collections.abc import AsyncIterator
from enum import Enum, auto

from conch_phone.backend import AdventureInfo, Game, GameBackend, Line, Player
from conch_phone.callers import Caller


class Stage(Enum):
    CHOOSING = auto()
    RESUMING = auto()
    PLAYING = auto()


# Whole-line matches only: "wait by the door" and "goodbye, captain" belong to the game.
_REPEAT = re.compile(
    r"(sorry )?(can you |could you |please )?(repeat( that)?|say (that|it) again|what did you say|pardon)( please)?"
)
_HOLD = re.compile(
    r"(hold on|hang on|one (moment|second|sec)|just a (moment|second|minute))( please)?"
)
_STOP = re.compile(
    r"(please )?(hang up|end (the |this )?call|stop playing|i want to stop( playing)?|quit( the game)?)( please)?"
)
_GOODBYE = re.compile(r"(ok |okay )?(good ?bye|bye( bye)?|no|no thanks?|no thank you)")
_SWITCH = re.compile(
    r"(i want to |can i |let me |let's )?(play (something else|another (one|adventure))|change (the )?adventure)"
)
_FORGET = re.compile(
    r"(please )?forget (me|who i am|about me|everything about me|everything i told you)( please)?"
)
_YES = re.compile(
    r"\b(yes|yeah|yep|sure|ok|okay|continue|carry on|keep going|resume|go on)\b"
)
_NEW = re.compile(
    r"\b(no|nope|new|another|different|something else|start over|restart)\b"
)
_ANY = re.compile(
    r"\b(any|anything|surprise|you (choose|pick|decide)|don't (mind|care)|whatever)\b"
)
# "the second one" must not count as "one", so bare numbers only count alone.
_ORDINALS = (
    r"\bfirst\b|\bnumber one\b|^one$",
    r"\bsecond\b|\bnumber two\b|^two$",
    r"\bthird\b|\bnumber three\b|^three$",
)
# A caller can only remember a few, so no more than these are read out.
_OPENERS = ("Tonight I have", "Or", "Or")
_SMALL_WORDS = frozenset({"the", "a", "an", "of", "and", "in", "on", "one"})


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", text.lower())).strip()


def named(said: str, adventures: list[AdventureInfo]) -> AdventureInfo | None:
    """The one adventure whose title or mood these words mention."""
    words = set(said.split())

    def score(adventure: AdventureInfo) -> int:
        title = set(normalise(adventure.title).split()) - _SMALL_WORDS
        return 2 * len(title & words) + len(set(adventure.moods) & words)

    scores = [score(adventure) for adventure in adventures]
    best = max(scores, default=0)
    return adventures[scores.index(best)] if best and scores.count(best) == 1 else None


def pick(said: str, adventures: list[AdventureInfo]) -> AdventureInfo | None:
    """The adventure asked for by name, mood, position or "you choose"."""
    by_name = named(said, adventures)
    if by_name:
        return by_name
    for adventure, ordinal in zip(adventures, _ORDINALS, strict=False):
        if re.search(ordinal, said):
            return adventure
    return adventures[0] if adventures and _ANY.search(said) else None


class Host:
    def __init__(self, backend: GameBackend, caller: Caller) -> None:
        self._backend = backend
        self._caller = caller
        self._player: Player | None = None
        self._stage = Stage.CHOOSING
        self._game: Game | None = None
        self._last_reply: tuple[Line, ...] = ()
        self._asked_to_forget = False

    @property
    def _signed_in(self) -> Player:
        assert self._player is not None
        return self._player

    async def names(self) -> list[str]:
        """What the caller may name next: the game's names, or the titles on offer."""
        if self._player is None:
            return []
        if self._stage is Stage.PLAYING and self._game:
            return self._player.names(self._game)
        return [adventure.title for adventure in await self._player.adventures()]

    async def greet(self) -> AsyncIterator[Line]:
        async for line in self._remember(self._greeting()):
            yield line

    async def reply(self, text: str, heard: str | None) -> AsyncIterator[Line]:
        if self._player is None:  # signing in failed when they called: try again
            async for line in self.greet():
                yield line
            return
        said = normalise(text)
        if _REPEAT.fullmatch(said):
            for line in self._last_reply:
                yield line
            return
        if _HOLD.fullmatch(said):
            yield Line("Take your time.")
            return
        async for line in self._remember(self._answer(text, said, heard)):
            yield line

    async def _remember(self, lines: AsyncIterator[Line]) -> AsyncIterator[Line]:
        spoken: tuple[Line, ...] = ()
        async for line in lines:
            spoken = (*spoken, line)
            self._last_reply = spoken
            yield line

    async def _greeting(self) -> AsyncIterator[Line]:
        self._player = await self._backend.sign_in(self._caller)
        self._game = await self._player.saved_game()
        if self._game:
            self._stage = Stage.RESUMING
            yield Line(
                f"Welcome back to Conch. We left {self._game.adventure.title} at {self._game.place}."
            )
            yield Line(await self._resume_question())
            return
        yield Line(
            "Welcome to Conch, where you step into an adventure just by talking."
        )
        if self._caller.is_guest:
            yield Line(
                "I can't see your number, so I won't be able to save your game. You can still play all of it."
            )
        async for line in self._offer():
            yield line

    async def _offer(self) -> AsyncIterator[Line]:
        self._stage = Stage.CHOOSING
        adventures = await self._signed_in.adventures()
        for opener, adventure in zip(_OPENERS, adventures, strict=False):
            yield Line(f"{opener} {adventure.title}. {adventure.pitch}")
        if len(adventures) == 1:
            yield Line("Shall we play?")
        else:
            yield Line("Which one would you like?")

    async def _resume_question(self) -> str:
        only_one = len(await self._signed_in.adventures()) == 1
        return f"Shall we carry on, or {'start over' if only_one else 'play something new'}?"

    async def _answer(
        self, text: str, said: str, heard: str | None
    ) -> AsyncIterator[Line]:
        playing = self._stage is Stage.PLAYING
        if self._asked_to_forget:
            self._asked_to_forget = False
            sure = bool(_YES.search(said)) and not re.search(r"\b(no|don't)\b", said)
            yield await self._forget(sure=sure)
        elif _FORGET.fullmatch(said):
            self._asked_to_forget = True
            yield Line(
                "Shall I make every character forget what they learned about you? Your saved game stays."
            )
        elif _STOP.fullmatch(said) or (not playing and _GOODBYE.fullmatch(said)):
            yield self._farewell()
        elif not playing:
            async for line in self._choose(said):
                yield line
        elif _SWITCH.fullmatch(said):
            async for line in self._offer():
                yield line
        else:
            async for line in self._play(text, heard):
                yield line

    async def _forget(self, *, sure: bool) -> Line:
        if not sure:
            return Line("All right, nothing is forgotten. Go on.")
        await self._signed_in.forget()
        return Line("Done. They won't remember you. Go on.")

    def _farewell(self) -> Line:
        saved = self._game is not None and not self._caller.is_guest
        ending = (
            " Your game is saved. Call again whenever you like."
            if saved
            else " Call again whenever you like."
        )
        return Line("Thanks for playing." + ending, hangs_up=True)

    async def _choose(self, said: str) -> AsyncIterator[Line]:
        adventures = await self._signed_in.adventures()
        if self._stage is Stage.RESUMING and self._game:
            chosen = named(said, adventures)
            if chosen is None and _NEW.search(said):
                async for line in self._offer():
                    yield line
                return
            if chosen == self._game.adventure or (chosen is None and _YES.search(said)):
                async for line in self._open(self._game, resumed=True):
                    yield line
                return
            if chosen is None:
                yield Line(
                    "Sorry, I didn't catch that. " + await self._resume_question()
                )
                return
        else:
            chosen = pick(said, adventures)
            if chosen is None and _YES.search(said):
                if len(adventures) > 1:
                    async for line in self._offer():
                        yield line
                    return
                chosen = adventures[0]
        if chosen is None:
            yield Line(
                "Sorry, I didn't catch which one. "
                + ", or ".join(a.title for a in adventures)
                + "?"
            )
            return
        # Said before the game exists, so the caller is not left in silence.
        yield Line(
            f"{chosen.title}. Say what you want to do, in your own words. To leave, say stop playing."
        )
        game = await self._signed_in.new_game(chosen.id)
        async for line in self._open(game, resumed=False):
            yield line

    async def _open(self, game: Game, *, resumed: bool) -> AsyncIterator[Line]:
        self._game = game
        self._stage = Stage.PLAYING
        async for line in self._signed_in.opening(game, resumed=resumed):
            yield line

    async def _play(self, text: str, heard: str | None) -> AsyncIterator[Line]:
        assert self._game is not None
        ended = False
        async for line in self._signed_in.turn(self._game, text, heard=heard):
            ended = ended or line.ends_game
            yield line
        if ended:
            self._game = None
            self._stage = Stage.CHOOSING
            only_one = len(await self._signed_in.adventures()) == 1
            again = "play it again" if only_one else "play another one"
            yield Line(f"That was the end of the adventure. Would you like to {again}?")
