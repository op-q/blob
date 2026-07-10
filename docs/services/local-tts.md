# Local TTS (piper)

Last checked: 2026-07-07 (server-side live proof: piper-tts 1.4.2 +
`en_US-lessac-medium` in `~/.local/share/blob/tts/`; the real turn seam
returned `status=ready`, `provider=local_tts`, playable `audio/wav`)

## Official Docs

- https://github.com/OHF-Voice/piper1-gpl
- https://github.com/rhasspy/piper (original project and voice list)

## Env Vars

- `BLOB_TTS_PROVIDER`: optional server TTS provider override: `local`
  (piper), `elevenlabs`, or `off`. Unset means keyless-local-first: piper when
  installed and configured, else elevenlabs when keyed.
- `BLOB_LOCAL_TTS_MODEL`: path to a piper voice model (`.onnx`). Required for
  the local provider; without it `local_tts` reports `needs_config` and the
  provider order falls through.
- `ELEVENLABS_ROBOT_FILTER` / `ELEVENLABS_ROBOT_FILTER_CHAIN`: the optional
  ffmpeg robot filter applies to local audio the same way it applies to
  ElevenLabs output.

## Install

```bash
python3 -m pip install -e ".[local-tts]"
# then download a voice, e.g. en_US-lessac-medium.onnx (+ .json), and set
# BLOB_LOCAL_TTS_MODEL=/path/to/en_US-lessac-medium.onnx
```

## Boundaries

- Blob owns the assistant response contract, the `speech` text, provider
  selection (`speech_audio_provider` in `server/assistant_api/http.py`), and
  client playback fallback.
- `server/reasoning/local_tts.py` owns lazy piper voice loading (singleton,
  thread-locked, like local STT).
- `server/connectors/local_tts.py` exposes one `synthesize_speech` action
  behind the same `ConnectorExecutor` boundary as elevenlabs, returning
  `audio_bytes` + `mime_type` (`audio/wav`).
- No key, no account, no network: this is the default-credentials-policy
  keyless-local path for Blob's voice.

## Tool Parameters

- `local_tts.synthesize_speech`: required Blob-authored `text`. Model paths and
  voice-engine configuration never come from model parameters.

## Security Rules

- Internal service: users never connect or disconnect it; there is no
  credential to store.
- The voice model path is server configuration, never client-supplied.

## Failure Modes

- piper not installed or `BLOB_LOCAL_TTS_MODEL` unset: `needs_config` result;
  provider order falls to elevenlabs, clients fall back to device voice with
  no error pill.
- Voice model missing/corrupt or synthesis crash: `failed` result with the
  error detail; clients fall back to device voice and may show a status pill.
- Empty audio: `failed` result (`empty_audio`).

## Validation

- `python3 -m unittest tests.test_local_tts`
- Live: install the extra, set `BLOB_LOCAL_TTS_MODEL`, run the API, send a
  message, and confirm `speech_audio.provider == "local_tts"` with a playable
  `audio/wav` URL.
