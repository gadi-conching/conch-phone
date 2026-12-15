"""The web server Twilio talks to: /voice answers a call, /relay carries it."""

import asyncio
import hashlib
import hmac
import json
import logging

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Connect, ConversationRelay, VoiceResponse

from conch_phone.backend import GameBackend
from conch_phone.conch_backend import ConchBackend
from conch_phone.config import Settings, load_settings
from conch_phone.mock.backend import MockBackend
from conch_phone.session import CallSession
from conch_phone.speech import voice_name

logger = logging.getLogger(__name__)
_SETUP_TIMEOUT_SECONDS = 10
_POLICY_VIOLATION = 1008


def call_pass(auth_token: str, call_sid: str) -> str:
    """Proof that a relay connection belongs to a call /voice accepted."""
    return hmac.new(
        auth_token.encode(), f"relay:{call_sid}".encode(), hashlib.sha256
    ).hexdigest()


def answer_twiml(settings: Settings, call_sid: str) -> str:
    relay = ConversationRelay(
        url=settings.relay_url,
        voice=voice_name(settings.host_voice, settings.voice_model),
        tts_provider="ElevenLabs",
        # "Uh-huh" and "okay" while listening should not cut a character off.
        ignore_backchannel=True,
    )
    relay.parameter(name="pass", value=call_pass(settings.auth_token, call_sid))
    connect = Connect()
    connect.append(relay)
    response = VoiceResponse()
    response.append(connect)
    return str(response)


def busy_twiml() -> str:
    response = VoiceResponse()
    response.say(
        "All our lines are busy right now. Please call again in a few minutes."
    )
    response.hangup()
    return str(response)


def create_app(settings: Settings, backend: GameBackend) -> FastAPI:
    app = FastAPI(title="Conch Phone", docs_url=None, redoc_url=None, openapi_url=None)
    live_calls: set[str] = set()

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/voice")
    async def voice(request: Request) -> Response:
        form = {key: str(value) for key, value in (await request.form()).items()}
        if not settings.local_test:
            signature = request.headers.get("X-Twilio-Signature", "")
            url = f"{settings.public_url}/voice"
            if not RequestValidator(settings.auth_token).validate(url, form, signature):
                raise HTTPException(status_code=403, detail="Invalid signature")
        call_sid = form.get("CallSid")
        if not call_sid:
            raise HTTPException(status_code=400, detail="CallSid is missing")
        full = len(live_calls) >= settings.max_calls
        twiml = busy_twiml() if full else answer_twiml(settings, call_sid)
        return Response(twiml, media_type="application/xml")

    @app.websocket("/relay")
    async def relay(socket: WebSocket) -> None:
        await socket.accept()
        try:
            setup = await asyncio.wait_for(
                socket.receive_json(), _SETUP_TIMEOUT_SECONDS
            )
        except (TimeoutError, json.JSONDecodeError, KeyError, WebSocketDisconnect):
            setup = None
        call_sid = _accepted_call(setup, settings)
        if (
            call_sid is None
            or call_sid in live_calls
            or len(live_calls) >= settings.max_calls
        ):
            await _close(socket)
            return
        live_calls.add(call_sid)
        session = CallSession(
            socket.send_json,
            backend,
            host_voice=settings.host_voice,
            voice_model=settings.voice_model,
        )
        limit = asyncio.create_task(_limit(session, settings.max_call_minutes))
        try:
            await session.handle(setup)
            while True:
                await _handle_next(socket, session)
        except WebSocketDisconnect:
            logger.info("Call %s ended", call_sid)
        finally:
            limit.cancel()
            live_calls.discard(call_sid)
            await session.close()

    return app


async def _handle_next(socket: WebSocket, session: CallSession) -> None:
    try:
        message = await socket.receive_json()
    except (json.JSONDecodeError, KeyError):
        logger.warning("Ignored a message that is not JSON")
        return
    if isinstance(message, dict):
        await session.handle(message)


def _accepted_call(setup: object, settings: Settings) -> str | None:
    if not isinstance(setup, dict) or setup.get("type") != "setup":
        return None
    call_sid = setup.get("callSid")
    parameters = setup.get("customParameters")
    if not isinstance(call_sid, str) or not isinstance(parameters, dict):
        return None
    expected = call_pass(settings.auth_token, call_sid)
    given = str(parameters.get("pass", ""))
    return call_sid if hmac.compare_digest(expected.encode(), given.encode()) else None


async def _close(socket: WebSocket) -> None:
    try:
        await socket.close(code=_POLICY_VIOLATION)
    except RuntimeError:
        logger.debug("Socket was already closed")


async def _limit(session: CallSession, minutes: int) -> None:
    await asyncio.sleep(minutes * 60)
    await session.time_is_up()


def app_from_environment() -> FastAPI:
    """Entry point for ``uvicorn --factory``."""
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    if not settings.conch_api_url:
        return create_app(settings, MockBackend())
    conch = ConchBackend.at(
        settings.conch_api_url, settings.conch_secret, settings.conch_tts_provider
    )
    return create_app(settings, conch)
