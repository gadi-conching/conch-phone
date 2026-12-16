import asyncio
from collections.abc import AsyncIterator

from conch_phone.backend import AdventureInfo, Game, Line
from conch_phone.callers import Caller
from conch_phone.session import CallSession

NUMBER = "+12025550123"
HOST_VOICE = "host-voice"


async def no_sleep(_seconds: float) -> None:
    return None


class Call:
    """Drives a CallSession and records what Twilio would receive."""

    def __init__(self, backend, number: str = NUMBER) -> None:
        self.sent: list[dict] = []
        self.number = number
        self.session = CallSession(
            self._send, backend, host_voice=HOST_VOICE, sleep=no_sleep
        )

    async def _send(self, message: dict) -> None:
        self.sent.append(message)

    async def start(self) -> str:
        return await self._exchange(
            {"type": "setup", "callSid": "CA1", "from": self.number}
        )

    async def say(self, text: str) -> str:
        return await self._exchange(
            {"type": "prompt", "voicePrompt": text, "last": True}
        )

    async def _exchange(self, message: dict) -> str:
        before = len(self.sent)
        await self.session.handle(message)
        await self.session.settled()
        return spoken(self.sent[before:])


def spoken(messages: list[dict]) -> str:
    return "".join(m["token"] for m in messages if m["type"] == "text").strip()


class SlowBackend:
    """Waits between two lines of each turn, so a test can cut in."""

    info = AdventureInfo("slow", "The Slow Door", "a door that takes its time")

    def __init__(self) -> None:
        self.go_on = asyncio.Event()
        self.heard: list[str | None] = []
        self.finished: list[str] = []
        self.fail = False
        self.forgotten = 0

    async def sign_in(self, caller: Caller) -> "SlowBackend":
        if self.fail:
            raise RuntimeError("backend is down")
        return self

    async def adventures(self) -> list[AdventureInfo]:
        return [self.info]

    async def saved_game(self) -> Game | None:
        return None

    async def new_game(self, adventure_id: str) -> Game:
        return Game("g", self.info, "the door")

    def names(self, game: Game) -> list[str]:
        return ["the Slow Door", "Ilse"]

    async def forget(self) -> None:
        self.forgotten += 1

    async def opening(self, game: Game, *, resumed: bool) -> AsyncIterator[Line]:
        yield Line("A door.")

    async def turn(
        self, game: Game, text: str, *, heard: str | None
    ) -> AsyncIterator[Line]:
        if self.fail:
            raise RuntimeError("backend is down")
        self.heard.append(heard)
        yield Line(f"First {text}.")
        await self.go_on.wait()
        self.finished.append(text)
        yield Line(f"Second {text}.")
