"""How words are handed to Twilio's ElevenLabs voices.

Text may hold directions in square brackets, like "[sighs]". ElevenLabs v3 and
v4 act them out; older models can read them aloud, so there they are removed.
"""

import re

DEFAULT_MODEL = "v4"
_DIRECTION = re.compile(r"\[[^\]]*\]\s*")


def without_directions(text: str) -> str:
    return _DIRECTION.sub("", text).strip()


def for_voice(text: str, model: str) -> str:
    return text if model.startswith(("v3", "v4")) else without_directions(text)


def voice_name(voice_id: str, model: str) -> str:
    """Twilio's name for a voice: "<voice id>-<model>". No model: Twilio's own
    default, a faster and flatter one."""
    return f"{voice_id}-{model}" if model else voice_id
