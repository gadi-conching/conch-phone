"""How much of a reply the caller heard before they cut in.

The whole reply is in the talk, so a character would take it as said ("as I
told you, the key is under the mat") even when the caller cut in before that.
"""

import re

_WORD = re.compile(r"[\w']+")


def heard_part(reply: str, heard: str) -> str | None:
    """The start of ``reply`` that is in ``heard``, which may begin with earlier
    lines. None: all of it, or the two don't match, so nothing can be said."""
    words = list(_WORD.finditer(reply))
    reply_words = [word.group().lower() for word in words]
    heard_words = [word.lower() for word in _WORD.findall(heard)]
    if not words:
        return None
    if not heard_words:
        return ""
    longest = max(
        _words_in_common(reply_words, heard_words[start:])
        for start in range(len(heard_words))
    )
    if longest in (0, len(words)):
        return None
    return reply[: words[longest - 1].end()]


def _words_in_common(first: list[str], second: list[str]) -> int:
    count = 0
    for one, other in zip(first, second, strict=False):
        if one != other:
            break
        count += 1
    return count


def cut_off_note(heard: str) -> str:
    """What to write after the reply in the talk the AI reads."""
    return (
        f'(The player cut in. They only heard: "{heard}". If the rest still matters, '
        "work it in again as new; never say you already told them.)"
    )
