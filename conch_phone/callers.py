"""Who is calling. A visible number finds a saved game; everyone else is a guest."""

import hashlib
import hmac
import re
from dataclasses import dataclass

_E164 = re.compile(r"^\+[1-9]\d{7,14}$")
_KEYPAD = {
    letter: digit
    for digit, letters in {
        "2": "ABC", "3": "DEF", "4": "GHI", "5": "JKL",
        "6": "MNO", "7": "PQRS", "8": "TUV", "9": "WXYZ",
    }.items()
    for letter in letters
}  # fmt: skip
# A hidden number can arrive as one of these words spelled on a phone keypad,
# which looks like a real number. Treating it as one would hand every hidden
# caller the same saved game.
_HIDDEN_WORDS = ("ANONYMOUS", "RESTRICTED", "BLOCKED", "UNKNOWN", "UNAVAILABLE")
_HIDDEN_NUMBERS = frozenset(
    "+" + "".join(_KEYPAD[letter] for letter in word) for word in _HIDDEN_WORDS
)


@dataclass(frozen=True)
class Caller:
    number: str | None

    @property
    def is_guest(self) -> bool:
        return self.number is None


def player_key(number: str, secret: str) -> str:
    """The same code for the same number every time, so saves never hold the
    number itself. Keyed: without the secret, trying every number finds nobody."""
    return hmac.new(secret.encode(), number.encode(), hashlib.sha256).hexdigest()


def identify(raw: str | None) -> Caller:
    value = (raw or "").strip()
    if value in _HIDDEN_NUMBERS or not _E164.match(value):
        return Caller(number=None)
    return Caller(number=value)
