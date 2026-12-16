"""How a character remembers a caller, for any game engine.

``memory`` keeps a short note of what the caller told a character.
``hearing`` works out how much of a reply the caller heard before cutting in.
No database, no framework: the engine passes in the talk and an AI model.
"""
