"""Plays the mock adventures by simple word matching, with no AI and no network."""

import secrets
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace

from conch_phone.backend import AdventureInfo, Game, Line
from conch_phone.callers import Caller, player_key
from conch_phone.host import normalise
from conch_phone.mock.adventures import ADVENTURES, Adventure, Scene


@dataclass(frozen=True)
class State:
    adventure_id: str
    scene: str
    carrying: tuple[str, ...] = ()
    found: tuple[str, ...] = ()  # every item ever picked up or given


def _join(names: list[str]) -> str:
    return ", and ".join(names)


def play(state: State, text: str) -> tuple[State, list[Line]]:
    """One turn: the new state and what is said. Never changes ``state``."""
    adventure = ADVENTURES[state.adventure_id]
    scene = adventure.scenes[state.scene]
    said = normalise(text)
    words = set(said.split())
    asked = _answer_question(adventure, scene, state, said, words)
    if asked:
        return state, asked
    for action in (_give, _take, _go, _talk):
        result = action(adventure, scene, state, words)
        if result:
            return result
    if scene.character:
        return state, [Line(scene.character.small_talk, voice=scene.character.voice)]
    return state, [
        Line(
            "Nothing comes of it. You can ask what you see, where you can go, or for a hint."
        )
    ]


def _answer_question(
    adventure: Adventure, scene: Scene, state: State, said: str, words: set[str]
) -> list[Line] | None:
    if words & {"hint", "help", "stuck"}:
        hint = next(text for item, text in adventure.hints if item not in state.found)
        return [Line(hint)]
    if "where can" in said or "where do" in said:
        return [
            Line(
                f"From here you can go to {_join([adventure.scenes[e.to].name for e in scene.exits])}."
            )
        ]
    if (
        "have" in words
        and words & {"what", "do"}
        or "carrying" in words
        or "inventory" in words
    ):
        carried = _join([f"the {item}" for item in state.carrying]) or "nothing"
        return [Line(f"You are carrying {carried}.")]
    if "who" in words:
        return [
            Line(
                f"{scene.character.name.capitalize()} is here."
                if scene.character
                else "You are alone here."
            )
        ]
    if "look" in words or "see" in words or "where am i" in said:
        return [Line(f"You are at {scene.name}. {_describe(scene, state)}")]
    return None


def _describe(scene: Scene, state: State) -> str:
    if scene.item and scene.item not in state.found:
        return f"{scene.description} {scene.item_line}"
    return scene.description


def _give(adventure, scene, state, words):
    character = scene.character
    if not character or not words & {"give", "offer", "hand", "show"}:
        return None
    if character.wants not in state.carrying or character.wants not in words:
        return state, [Line(character.small_talk, voice=character.voice)]
    kept = tuple(item for item in state.carrying if item != character.wants)
    changed = replace(
        state, carrying=(*kept, character.gives), found=(*state.found, character.gives)
    )
    return changed, [
        Line(character.thanks, voice=character.voice),
        Line(f"You now have the {character.gives}."),
    ]


def _take(adventure, scene, state, words):
    if not words & {"take", "grab", "get", "pick"} or not scene.item:
        return None
    if scene.item in state.found:
        return state, [Line(f"You already took the {scene.item}.")]
    changed = replace(
        state, carrying=(*state.carrying, scene.item), found=(*state.found, scene.item)
    )
    return changed, [Line(f"You take the {scene.item}.")]


def _go(adventure, scene, state, words):
    for way in scene.exits[:1] if "back" in words else scene.exits:
        target = adventure.scenes[way.to]
        if not words & {"back", *target.words}:
            continue
        if way.needs and way.needs not in state.carrying:
            return state, [Line(way.blocked)]
        changed = replace(state, scene=way.to)
        if way.to == adventure.goal:
            return changed, [Line(adventure.ending, ends_game=True)]
        return changed, [Line(_describe(target, changed))]
    return None


def _talk(adventure, scene, state, words):
    character = scene.character
    if character and words & {"talk", "speak", "hello", "hi", "ask", *character.words}:
        return state, [Line(character.hello, voice=character.voice)]
    return None


class MockBackend:
    """Games live in memory, so restarting the server forgets them."""

    def __init__(self) -> None:
        self.states: dict[str, State] = {}
        self.saves: dict[str, str] = {}  # player key -> game id
        self.secret = secrets.token_hex()

    async def sign_in(self, caller: Caller) -> "MockPlayer":
        return MockPlayer(self, caller)


class MockPlayer:
    def __init__(self, backend: MockBackend, caller: Caller) -> None:
        self._backend = backend
        self._key = player_key(caller.number, backend.secret) if caller.number else None

    async def adventures(self) -> list[AdventureInfo]:
        return [adventure.info for adventure in ADVENTURES.values()]

    async def saved_game(self) -> Game | None:
        game_id = self._backend.saves.get(self._key) if self._key else None
        return self._game(game_id) if game_id else None

    async def new_game(self, adventure_id: str) -> Game:
        game_id = uuid.uuid4().hex
        self._backend.states[game_id] = State(
            adventure_id, ADVENTURES[adventure_id].start
        )
        if self._key:
            self._backend.states.pop(self._backend.saves.get(self._key, ""), None)
            self._backend.saves[self._key] = game_id
        return self._game(game_id)

    def names(self, game: Game) -> list[str]:
        state = self._backend.states.get(game.id)
        if state is None:
            return []
        scenes = ADVENTURES[state.adventure_id].scenes
        scene = scenes[state.scene]
        person = [scene.character.name] if scene.character else []
        lying = [scene.item] if scene.item and scene.item not in state.found else []
        ways = [scenes[way.to].name for way in scene.exits]
        return [*person, *lying, *state.carrying, *ways]

    async def forget(self) -> None:
        """The mock's characters remember nothing between calls."""

    async def opening(self, game: Game, *, resumed: bool) -> AsyncIterator[Line]:
        state = self._backend.states[game.id]
        scene = ADVENTURES[state.adventure_id].scenes[state.scene]
        yield Line(_describe(scene, state))

    async def turn(
        self, game: Game, text: str, *, heard: str | None
    ) -> AsyncIterator[Line]:
        # ``heard`` is ignored: every fact here can be asked for again.
        state, lines = play(self._backend.states[game.id], text)
        self._backend.states[game.id] = state
        if self._key and any(line.ends_game for line in lines):
            del self._backend.saves[self._key]
        for line in lines:
            yield line

    def _game(self, game_id: str) -> Game:
        state = self._backend.states[game_id]
        adventure = ADVENTURES[state.adventure_id]
        return Game(game_id, adventure.info, adventure.scenes[state.scene].name)
