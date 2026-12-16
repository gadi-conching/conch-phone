import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from conch_phone.app import call_pass, create_app
from conch_phone.config import Settings, load_settings
from conch_phone.mock.backend import MockBackend

SETTINGS = Settings(
    public_url="https://phone.example", auth_token="secret", max_calls=1
)
FORM = {"CallSid": "CA1", "From": "+12025550123"}


@pytest.fixture
def client():
    return TestClient(create_app(SETTINGS, MockBackend()))


def _signed() -> dict[str, str]:
    signature = RequestValidator("secret").compute_signature(
        "https://phone.example/voice", FORM
    )
    return {"X-Twilio-Signature": signature}


def _setup(call_sid: str = "CA1", given: str | None = None) -> dict:
    return {
        "type": "setup",
        "callSid": call_sid,
        "from": "+12025550123",
        "customParameters": {"pass": given or call_pass("secret", call_sid)},
    }


def test_a_signed_call_is_connected_to_the_relay(client):
    response = client.post("/voice", data=FORM, headers=_signed())
    relay = ET.fromstring(response.text).find(".//ConversationRelay")
    assert relay.attrib["url"] == "wss://phone.example/relay"
    assert relay.find("Parameter").attrib["value"] == call_pass("secret", "CA1")


def test_an_unsigned_call_is_refused(client):
    assert client.post("/voice", data=FORM).status_code == 403


def test_a_call_plays_and_survives_junk_messages(client):
    with client.websocket_connect("/relay") as socket:
        socket.send_json(_setup())
        assert "Welcome to Conch" in socket.receive_json()["token"]
        socket.send_text("not json")
        socket.send_json(["not", "an", "object"])
        socket.send_json({"type": "prompt", "voicePrompt": "the train", "last": True})
        tokens = [socket.receive_json().get("token", "") for _ in range(8)]
        assert any("moving train" in token for token in tokens)


@pytest.mark.parametrize(
    "first",
    [
        _setup(given="wrong"),
        {"type": "prompt", "voicePrompt": "hi"},
        {"type": "setup"},
        ["x"],
    ],
)
def test_the_relay_refuses_anyone_without_a_call_pass(client, first):
    with client.websocket_connect("/relay") as socket:
        socket.send_json(first)
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
        assert closed.value.code == 1008


def test_when_the_lines_are_full_the_caller_is_told(client):
    with client.websocket_connect("/relay") as socket:
        socket.send_json(_setup("CA0"))
        socket.receive_json()
        assert "busy" in client.post("/voice", data=FORM, headers=_signed()).text
    assert (
        "ConversationRelay" in client.post("/voice", data=FORM, headers=_signed()).text
    )


def test_settings_refuse_to_start_unprotected():
    with pytest.raises(ValueError, match="TWILIO_AUTH_TOKEN"):
        load_settings({"PUBLIC_URL": "https://x.example"})
    with pytest.raises(ValueError, match="PUBLIC_URL"):
        load_settings({"TWILIO_AUTH_TOKEN": "t", "PUBLIC_URL": "http://x.example"})
    assert (
        load_settings({"LOCAL_TEST": "true"}).relay_url == "ws://localhost:8080/relay"
    )
