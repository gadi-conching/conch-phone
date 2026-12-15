# conch-phone

Call a phone number and play a voice adventure.

[Conch](https://conch.ing) is a platform where anyone can create interactive adventures and play them by voice. conch-phone is a new way in: no app, no screen, no login. You call, a host asks what you feel like playing, and the characters answer you.

## Status

Just started. The first commit only sets up the repository, there is no working code yet. This project was started in December 2026 for the Twilio Voice AI Hackathon (Track 2, The Voice-First NPC).

## Planned design

```
caller's phone
      |  voice
Twilio number + Conversation Relay   speech to text, text to speech, interruptions
      |  text over a WebSocket
conch-phone (this repository)        answers the call, tracks the caller, streams replies
      |  text over HTTPS
Conch backend                        characters, game rules, saved games
```

The Conch backend is a separate, closed-source hosted service. This repository will include a small mock backend, so the phone agent can be run without access to it.

## License

MIT, see [LICENSE](LICENSE).
