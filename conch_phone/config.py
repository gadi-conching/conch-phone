"""Settings, read once from environment variables."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from conch_phone.speech import DEFAULT_MODEL

# Twilio's documented default ElevenLabs voice for Conversation Relay.
DEFAULT_HOST_VOICE = "UgBBYS2sOqTuMpoF3BR0"


@dataclass(frozen=True)
class Settings:
    public_url: str
    auth_token: str
    local_test: bool = False
    host_voice: str = DEFAULT_HOST_VOICE
    # ElevenLabs model for every voice. Empty: Twilio's default.
    voice_model: str = DEFAULT_MODEL
    max_calls: int = 5
    # Below an hour on purpose: a Conch sign-in lasts an hour.
    max_call_minutes: int = 55
    # No address: play the mock adventures.
    conch_api_url: str = ""
    conch_secret: str = ""
    # Whose voices Conch should cast. Twilio speaks ElevenLabs voices.
    conch_tts_provider: str = "elevenlabs_v4_full"

    @property
    def relay_url(self) -> str:
        return self.public_url.replace("http", "ws", 1) + "/relay"


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    local_test = env.get("LOCAL_TEST", "").lower() == "true"
    auth_token = env.get("TWILIO_AUTH_TOKEN", "")
    public_url = env.get("PUBLIC_URL", "").rstrip("/")
    if local_test:
        auth_token = auth_token or "local-test"
        public_url = public_url or "http://localhost:8080"
    elif not auth_token:
        raise ValueError("TWILIO_AUTH_TOKEN is missing (or set LOCAL_TEST=true)")
    elif not public_url.startswith("https://"):
        raise ValueError("PUBLIC_URL must be the https:// address Twilio calls")
    conch_api_url = env.get("CONCH_API_URL", "").rstrip("/")
    conch_secret = env.get("CONCH_PHONE_SECRET", "")
    if conch_api_url and not conch_secret:
        raise ValueError("CONCH_PHONE_SECRET is missing")
    return Settings(
        public_url=public_url,
        auth_token=auth_token,
        local_test=local_test,
        host_voice=env.get("HOST_VOICE") or DEFAULT_HOST_VOICE,
        voice_model=env.get("VOICE_MODEL", DEFAULT_MODEL).strip(),
        max_calls=int(env.get("MAX_CALLS", "5")),
        max_call_minutes=int(env.get("MAX_CALL_MINUTES", "55")),
        conch_api_url=conch_api_url,
        conch_secret=conch_secret,
        conch_tts_provider=env.get("CONCH_TTS_PROVIDER") or "elevenlabs_v4_full",
    )
