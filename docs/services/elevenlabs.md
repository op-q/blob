# ElevenLabs

Last checked: 2026-07-10

## Official Docs

- https://elevenlabs.io/docs/api-reference/text-to-speech/convert
- https://elevenlabs.io/docs/eleven-api/quickstart

## Env Vars

- `ELEVENLABS_API_KEY`: server-only key for Blob's own ElevenLabs account.
- `ELEVENLABS_VOICE_ID`: server-only voice ID for Blob's custom TTS voice.
- `ELEVENLABS_MODEL_ID`: optional server-only model override; defaults to `eleven_multilingual_v2`.
- `ELEVENLABS_OUTPUT_FORMAT`: optional server-only audio format override; defaults to `mp3_44100_128`.
- `ELEVENLABS_ROBOT_FILTER`: optional post-TTS robot effect toggle; set to `1`
  to run generated MP3 through server-side `ffmpeg`.
- `ELEVENLABS_ROBOT_FILTER_CHAIN`: optional `ffmpeg -af` filter chain override
  for tuning Blob's synthetic texture.

## Boundaries

- Blob owns the assistant response contract, the `speech` text, server-side voice configuration, and mobile playback fallback.
- ElevenLabs owns text-to-speech generation for Blob's configured service account and custom voice.
- Optional robot filtering is Blob-owned post-processing. It should make a warm
  voice more synthetic without requiring ElevenLabs to generate a creepy robot
  voice directly.

## Tool Parameters

- `elevenlabs.synthesize_speech`: required Blob-authored `text`. Credentials,
  voice ids, model ids, and output formats never come from model parameters.

## Security Rules

- Store the ElevenLabs API key only in the server environment.
- Never expose the API key to mobile, web, logs, or assistant speech.
- Do not emit credential- or voice-derived fingerprints in health responses,
  connector results, or diagnostics.
- Users do not connect ElevenLabs themselves; it is Blob-owned infrastructure like the reasoning provider.
- `synthesize_speech` is read/generation work and does not require per-call approval.

## Failure Modes

- Missing server key: return no generated audio; mobile uses local fallback speech.
- Missing `ELEVENLABS_VOICE_ID`: return no generated audio and keep the normal Blob response.
- Provider/network/rate-limit failure: record the connector failure and fall back to local speech.
- Empty or invalid provider audio: treat as failed TTS, not as a failed assistant turn.
- Robot filter enabled but `ffmpeg` missing or failing: keep the original
  ElevenLabs audio and report filter metadata; do not fail the assistant turn.

## Validation

- Connector unit tests cover missing server key, missing voice ID, request shape, and returned MP3 bytes.
- Audio effect tests cover optional robot filtering without needing real
  ElevenLabs calls or local `ffmpeg`.
- HTTP/mobile validation path: speak to Blob, verify `/v1/audio/message` returns Blob `speech` plus optional `speech_audio.url`, and verify the mic reopens after playback.

## Status

- Prototype connector for the MVP mobile voice loop.
