"""Settings, read once from environment variables."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

# Twilio's documented default ElevenLabs voice for Conversation Relay.
DEFAULT_HOST_VOICE = "UgBBYS2sOqTuMpoF3BR0"


@dataclass(frozen=True)
class Settings:
    public_url: str
    auth_token: str
    local_test: bool = False
    host_voice: str = DEFAULT_HOST_VOICE
    max_calls: int = 5
    max_call_minutes: int = 60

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
    return Settings(
        public_url=public_url,
        auth_token=auth_token,
        local_test=local_test,
        host_voice=env.get("HOST_VOICE") or DEFAULT_HOST_VOICE,
        max_calls=int(env.get("MAX_CALLS", "5")),
        max_call_minutes=int(env.get("MAX_CALL_MINUTES", "60")),
    )
