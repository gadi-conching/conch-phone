"""One phone call: turns Conversation Relay messages into game turns and back.

The caller can cut in at any time. The reply then goes silent at once, but the
game still finishes that turn in the background, so its state stays correct.
The next turn waits for that and is told how much the caller actually heard.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from conch_phone.backend import GameBackend, Line
from conch_phone.callers import identify
from conch_phone.hints import as_hints
from conch_phone.host import Host
from conch_phone.speech import DEFAULT_MODEL, for_voice, voice_name, without_directions

logger = logging.getLogger(__name__)

Message = dict[str, Any]
Send = Callable[[Message], Awaitable[None]]

# Twilio does not document whether queued speech finishes before "end" closes
# the call, so the goodbye gets time to play first.
_SPOKEN_CHARS_PER_SECOND = 13
_TROUBLE = "Sorry, I lost the thread for a moment. Could you say that again?"


@dataclass
class _Reply:
    muted: bool = False
    sent: list[str] = field(default_factory=list)


def heard_so_far(sent: list[str], utterance: str) -> str:
    """Everything of this reply that was spoken before the caller cut in.

    Twilio reports the utterance it was speaking, which may be only the latest
    piece, so what was sent before that piece counts as heard too.
    """
    reply = " ".join(sent)
    utterance = without_directions(utterance)
    start = reply.find(utterance) if utterance else -1
    return reply[: start + len(utterance)] if start >= 0 else utterance


class CallSession:
    def __init__(
        self,
        send: Send,
        backend: GameBackend,
        *,
        host_voice: str,
        voice_model: str = DEFAULT_MODEL,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._send = send
        self._backend = backend
        self._host_voice = host_voice
        self._voice = host_voice
        self._model = voice_model
        self._sleep = sleep
        self._host: Host | None = None
        self._reply = _Reply()
        self._task: asyncio.Task[None] | None = None
        self._heard: str | None = None
        self._hints = ""

    async def handle(self, message: Message) -> None:
        kind = message.get("type")
        if kind == "setup" and self._host is None:
            host = self._host = Host(self._backend, identify(message.get("from")))
            self._speak_next(lambda _heard: host.greet())
        elif kind == "interrupt":
            self._reply.muted = True
            self._heard = heard_so_far(
                self._reply.sent, str(message.get("utteranceUntilInterrupt") or "")
            )
        elif kind == "prompt":
            self._on_prompt(message)
        elif kind == "error":
            logger.error("Conversation Relay error: %s", message.get("description"))

    async def time_is_up(self) -> None:
        self._speak_next(
            lambda _heard: _once(
                Line("We have to stop here for now. Thanks for playing.", hangs_up=True)
            )
        )
        await self.settled()

    async def settled(self) -> None:
        """Wait until the current reply is finished."""
        if self._task:
            await self._task

    async def close(self) -> None:
        """The caller hung up: say nothing more, but let the turn finish and save."""
        self._reply.muted = True
        await self.settled()

    def _on_prompt(self, message: Message) -> None:
        text = str(message.get("voicePrompt") or "").strip()
        host = self._host
        if host is None or not text or not message.get("last", True):
            return
        if self._task and not self._task.done() and not self._reply.muted:
            # They spoke again before the reply was complete, with no interrupt
            # message: what we already sent is all they will hear of it.
            self._heard = " ".join(self._reply.sent)
        self._speak_next(lambda heard: host.reply(text, heard))

    def _speak_next(self, lines_for: Callable[[str | None], Any]) -> None:
        self._reply.muted = True
        heard, self._heard = self._heard, None
        self._reply = _Reply()
        self._task = asyncio.create_task(
            self._run(self._task, self._reply, lambda: lines_for(heard))
        )

    async def _run(
        self,
        previous: asyncio.Task[None] | None,
        reply: _Reply,
        lines: Callable[[], Any],
    ) -> None:
        if previous:
            await previous
        hang_up_after: Line | None = None
        try:
            async for line in lines():
                await self._say(line, reply)
                if line.hangs_up:
                    hang_up_after = line
        except Exception:
            logger.exception("Turn failed")
            await self._say(Line(_TROUBLE), reply)
        await self._listen_for_names()
        if reply.muted:
            return
        await self._emit({"type": "text", "token": "", "last": True})
        if hang_up_after:
            await self._sleep(1 + len(hang_up_after.text) / _SPOKEN_CHARS_PER_SECOND)
            if not reply.muted:
                await self._emit({"type": "end"})

    async def _listen_for_names(self) -> None:
        try:
            hints = as_hints(await self._host.names()) if self._host else ""
        except Exception:  # only helps recognition: the call goes on without it
            logger.exception("Could not work out the hints")
            return
        if hints != self._hints:
            self._hints = hints
            await self._emit({"type": "hints", "hints": hints})

    async def _say(self, line: Line, reply: _Reply) -> None:
        text = for_voice(line.text, self._model)
        if reply.muted or not text:
            return
        voice = line.voice or self._host_voice
        if voice != self._voice:
            await self._emit(
                {
                    "type": "config",
                    "language": {
                        "code": "current",
                        "voice": voice_name(voice, self._model),
                    },
                }
            )
            self._voice = voice
        reply.sent.append(without_directions(line.text))
        await self._emit({"type": "text", "token": text + " ", "last": False})

    async def _emit(self, message: Message) -> None:
        try:
            await self._send(message)
        except Exception as error:  # the caller is gone; the turn itself goes on
            logger.info("Could not send to the call: %s", type(error).__name__)
            self._reply.muted = True


async def _once(line: Line):
    yield line
