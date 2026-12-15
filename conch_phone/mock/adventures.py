"""Two small adventures for the mock backend."""

from dataclasses import dataclass

from conch_phone.backend import AdventureInfo

# An ElevenLabs voice from Twilio's documentation, so characters sound unlike the host.
CHARACTER_VOICE = "21m00Tcm4TlvDq8ikWAM"


@dataclass(frozen=True)
class Character:
    name: str
    words: tuple[str, ...]
    hello: str
    wants: str
    thanks: str
    gives: str
    small_talk: str
    voice: str = CHARACTER_VOICE


@dataclass(frozen=True)
class Exit:
    to: str
    needs: str | None = None
    blocked: str = ""


@dataclass(frozen=True)
class Scene:
    name: str
    words: tuple[str, ...]
    description: str
    exits: tuple[Exit, ...]
    item: str | None = None
    item_line: str = ""  # said only while the item is still there
    character: Character | None = None


@dataclass(frozen=True)
class Adventure:
    info: AdventureInfo
    start: str
    goal: str
    ending: str
    scenes: dict[str, Scene]
    hints: tuple[tuple[str, str], ...]  # (item still missing, what to say)


LAST_LANTERN = Adventure(
    info=AdventureInfo(
        "last-lantern", "The Last Lantern", "It is a stormy night on an island, and the light has gone out.",
        ("spooky", "scary", "storm", "sea", "island", "mystery"),
    ),
    start="pier",
    goal="lamp",
    ending="You pour the oil and strike a light. The great lamp wakes, and far out on the water a ship turns away from the rocks.",
    scenes={
        "pier": Scene(
            "the pier", ("pier", "dock", "boat"),
            "Rain drums on a wooden pier. Your boat knocks against the posts. "
            "A path leads to a cottage, and the dark tower stands behind it.",
            (Exit("cottage"), Exit("lamp", "oil", "The tower is open, but a lamp with no oil is no use to anyone.")),
            item="rum", item_line="A bottle of rum rolls on the boards.",
        ),
        "cottage": Scene(
            "the cottage", ("cottage", "house", "cabin"),
            "A low fire, a smell of wet wool. An old keeper sits with a tin of lamp oil held tight in her lap. The pier is back outside.",
            (Exit("pier"),),
            character=Character(
                "the keeper", ("keeper", "woman", "her", "lady"),
                "Forty years I climbed those stairs. Tonight my hands shake too much. Something warm to drink would steady them.",
                "rum", "Ah. That's better. Take the oil, and hurry. There's a ship out there.", "oil",
                "Less talk, dear. I'm frozen through, and that ship won't wait.",
            ),
        ),
        "lamp": Scene("the lamp room", ("tower", "lamp", "lighthouse", "stairs", "upstairs"), "", ()),
    },
    hints=(("rum", "Something on the pier might warm a cold keeper."), ("oil", "The keeper is cold, and you have something warming."),
           ("", "You have the oil. The tower is waiting.")),
)  # fmt: skip

NIGHT_TRAIN = Adventure(
    info=AdventureInfo(
        "night-train", "The Sleeper to Vell", "A train that will not stop until someone finds the right ticket.",
        ("train", "strange", "funny", "light", "puzzle", "travel"),
    ),
    start="compartment",
    goal="platform",
    ending="The brakes sigh. A door opens onto a small bright station, and the sign says your own name. You step down, home at last.",
    scenes={
        "compartment": Scene(
            "your compartment", ("compartment", "room", "seat", "cabin"),
            "You wake on a moving train. A corridor runs outside the door.",
            (Exit("corridor"),),
            item="watch", item_line="A silver watch ticks on the seat beside you.",
        ),
        "corridor": Scene(
            "the corridor", ("corridor", "hall", "hallway", "outside"),
            "Lamps sway along a narrow corridor. A conductor stands by the last door, patting his empty pockets. Your compartment is behind you.",
            (Exit("compartment"), Exit("platform", "ticket", "The conductor steps in front of the door. No ticket, no stop.")),
            character=Character(
                "the conductor", ("conductor", "man", "him", "guard"),
                "We are late, or early. I can't tell. I've lost my watch, you see, and a train without the time never arrives.",
                "watch", "My watch! Then it's exactly now. Here, this ticket must be yours.", "ticket",
                "Can't stop, can't say when. Not without my watch.",
            ),
        ),
        "platform": Scene("the platform", ("platform", "door", "station", "off"), "", ()),
    },
    hints=(("watch", "Have you looked at what's lying on your seat?"), ("ticket", "The conductor has lost something that you have."),
           ("", "You have a ticket now. Try the last door.")),
)  # fmt: skip

ADVENTURES = {adventure.info.id: adventure for adventure in (LAST_LANTERN, NIGHT_TRAIN)}
