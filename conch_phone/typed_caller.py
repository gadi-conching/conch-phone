"""A pretend phone call you type into. Speaks the same protocol as Twilio.

    uv run python -m conch_phone.typed_caller --number +12025550123

Type what you would say. Start a line with ! to cut in, as if you had heard
only half of the last reply. An empty line hangs up. The number in brackets is
how long the first words took, before Twilio turns them into speech.
"""

import argparse
import asyncio
import json
import time
import uuid
import xml.etree.ElementTree as ET

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed


async def _answer(server: str, call_sid: str) -> tuple[str, str]:
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{server}/voice", data={"CallSid": call_sid})
        response.raise_for_status()
    relay = ET.fromstring(response.text).find(".//ConversationRelay")
    if relay is None:
        raise SystemExit("The line is busy.")
    parameter = relay.find("Parameter")
    assert parameter is not None
    return relay.attrib["url"], parameter.attrib["value"]


async def _listen(socket: ClientConnection, voice: str) -> tuple[str, str, bool]:
    """Print one reply. Returns its text, the voice now in use, and whether the call ended."""
    spoken = ""
    asked = time.perf_counter()
    async for raw in socket:
        message = json.loads(raw)
        if message["type"] == "config":
            voice = message["language"]["voice"][:6]
        elif message["type"] == "hints":
            continue
        elif message["type"] == "end":
            return spoken, voice, True
        elif message["token"].strip():
            if not spoken:
                print(f"  ({time.perf_counter() - asked:.1f}s)")
            spoken += message["token"]
            print(f"  [{voice}] {message['token'].strip()}")
        if message.get("last") and "Thanks for playing" not in spoken:
            return spoken, voice, False
    return spoken, voice, True


async def call(server: str, number: str) -> None:
    call_sid = f"CA{uuid.uuid4().hex}"
    url, call_pass = await _answer(server, call_sid)
    async with connect(url) as socket:
        setup = {
            "type": "setup",
            "callSid": call_sid,
            "from": number,
            "customParameters": {"pass": call_pass},
        }
        await socket.send(json.dumps(setup))
        spoken, voice, ended = await _listen(socket, "start")
        while not ended:
            text = (await asyncio.to_thread(input, "you> ")).strip()
            if not text:
                return
            if text.startswith("!"):
                half = spoken[: len(spoken) // 2]
                await socket.send(
                    json.dumps({"type": "interrupt", "utteranceUntilInterrupt": half})
                )
            await socket.send(
                json.dumps(
                    {"type": "prompt", "voicePrompt": text.lstrip("! "), "last": True}
                )
            )
            spoken, voice, ended = await _listen(socket, voice)


def main() -> None:
    parser = argparse.ArgumentParser(description="Call Conch Phone by typing.")
    parser.add_argument("--server", default="http://localhost:8080")
    parser.add_argument(
        "--number", default="anonymous", help="your number, or leave out to be a guest"
    )
    options = parser.parse_args()
    try:
        asyncio.run(call(options.server, options.number))
    except (EOFError, KeyboardInterrupt, ConnectionClosed):
        pass
    print("Call ended.")


if __name__ == "__main__":
    main()
