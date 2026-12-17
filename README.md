# conch-phone

Call a phone number and play a voice adventure.

[Conch](https://conch.ing) is a platform where anyone can create interactive adventures and play them by voice. conch-phone is a new way in: no app, no screen, no login. You call, a host asks what you feel like playing, and the characters answer you.

## Status

Early, and started in December 2026 for the Twilio Voice AI Hackathon (Track 2, The Voice-First NPC).

- **Works today:** the phone agent, the spoken host, saved games by phone number, cutting in, the connection to the hosted Conch backend, and two small adventures on a mock backend that needs no accounts.
- **Not done yet:** testing on a live Twilio number.

## How it works

```
caller's phone
      |  voice
Twilio number + Conversation Relay   speech to text, text to speech, interruptions
      |  text over a WebSocket
conch-phone (this repository)        answers the call, knows the caller, streams replies
      |
game backend                         characters, game rules, saved games
```

- **Voice only.** Nothing needs a screen, a keypad or a text message. You can ask what you see, where you can go, what you carry, or for a hint.
- **Your number is your saved game.** Call back and carry on. If your number is hidden you play as a guest: the whole adventure, but no save.
- **Characters remember you.** They keep what matters from your talks for the whole game, across calls: what to call you, what you told them, what you promised. A new game starts fresh. Say "forget me" to clear it.
- **Names are heard right.** After every turn, speech recognition is told the people, things and places around the caller, so an invented name is not mistaken for an everyday word.
- **You can cut in.** The reply stops, the turn still finishes so the game stays correct, and the next turn is told how much of the reply you heard.
- **Characters have their own voices.** The voice changes between lines, within one reply.

### Character memory

[`conch_phone/character`](conch_phone/character) holds the two pieces that make a character remember a phone call. They need no database or framework, so any engine can use them:

- **`memory`**: an AI model folds older talk into a short note the character keeps. You pass in the model.
- **`hearing`**: works out how much of a reply the caller heard before cutting in, and what to tell the character about it.

The hosted Conch backend installs this package, so this is the code that writes the characters' notes and works out what you heard on a live call. The mock adventures are scripted, so they don't use it.

## What was built when

Everything in this repository was written in December 2026, for this hackathon. Character memory, cut-in handling and the caller key were first written that month inside the Conch backend, as part of this project, and moved here.

Conch itself existed before December 2026: the platform, its adventures, the AI characters and the game rules. Its apps already gave speech recognition name hints. The hints here are new code for Conversation Relay, and they change during the call.

This repository runs on its own with two sample adventures. The Conch backend is a separate, closed-source hosted service. Any engine can take its place by implementing `GameBackend` in [`conch_phone/backend.py`](conch_phone/backend.py). The mock in [`conch_phone/mock`](conch_phone/mock) does, with no AI and no network.

## Try it without a phone

You need [uv](https://docs.astral.sh/uv/).

```
LOCAL_TEST=true uv run uvicorn --factory conch_phone.app:app_from_environment --port 8080
```

In a second terminal, call it by typing:

```
uv run python -m conch_phone.typed_caller --number +12025550123
```

Leave out `--number` to call as a guest. Start a line with `!` to cut in.

`LOCAL_TEST` turns off the check that calls come from Twilio. Never use it on a public server.

## Use a real phone number

1. Upgrade your Twilio account and accept the AI features addendum in the Voice settings. Conversation Relay needs both.
2. Give Twilio a way to reach your machine, for example `ngrok http 8080`.
3. Copy `.env.example` to `.env` and fill in `PUBLIC_URL` and `TWILIO_AUTH_TOKEN`.
4. Run `uv run uvicorn --factory conch_phone.app:app_from_environment --port 8080 --env-file .env`
5. In the Twilio Console, set your number's "A call comes in" webhook to `POST https://<your address>/voice`.

## Tests

```
uv run pytest
uv run ruff check .
```

## License

MIT, see [LICENSE](LICENSE).
